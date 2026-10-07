package com.chris.hello;

import android.content.Context;
import android.content.SharedPreferences;
import android.os.Handler;
import android.os.HandlerThread;
import android.util.Log;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.InputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.util.Locale;

/**
 * Weather for the clock face: fetches Open-Meteo (no account or key), keeps the last good answer on disk and hands the page a compact JSON.
 * Location: SharedPreferences "weather" (lat, lon, name), set from a shell with
 *   adb shell am broadcast -n com.chris.hello/.WeatherReceiver --es lat 50.99 --es lon -1.50 --es name Home
 * (the receiver needs the DUMP permission, which only the shell holds), or "weather":{lat,lon,name} in config.json as a fallback.
 * Refresh every 15 minutes, retry after 2 minutes on a failure. The page hides the weather when the data is older than 3 hours.
 */
final class Weather {
    private static final String TAG = "ClockWeather";
    private static final long EVERY_MS = 15 * 60 * 1000L, RETRY_MS = 2 * 60 * 1000L;
    private static volatile Weather current;

    interface Sink { void data(String json); }

    private final Context ctx;
    private final JSONObject cfg;
    private final Sink sink;
    private final File cacheFile;
    private final HandlerThread thread = new HandlerThread("weather");
    private Handler h;
    private volatile String cached = "";
    private volatile String status = "not started";

    Weather(Context ctx, JSONObject config, Sink sink) {
        this.ctx = ctx.getApplicationContext();
        this.cfg = config == null ? new JSONObject() : config;
        this.sink = sink;
        this.cacheFile = new File(this.ctx.getFilesDir(), "weather.json");
    }

    void start() {
        current = this;
        try {
            if (cacheFile.exists()) {
                InputStream in = new FileInputStream(cacheFile);
                ByteArrayOutputStream bo = new ByteArrayOutputStream();
                byte[] b = new byte[4096]; int n;
                while ((n = in.read(b)) > 0) bo.write(b, 0, n);
                in.close();
                cached = bo.toString("UTF-8");
            }
        } catch (Exception e) { Log.w(TAG, "cache read: " + e); }
        thread.start();
        h = new Handler(thread.getLooper());
        h.postDelayed(refresh, 20000);                      // let Wi-Fi come up first
        status = "waiting for Wi-Fi";
    }

    String cached() { return cached; }
    String status() { return "WEATHER " + status; }

    /** Called by WeatherReceiver after the location changed. */
    static void poke() { Weather w = current; if (w != null && w.h != null) { w.h.removeCallbacks(w.refresh); w.h.post(w.refresh); } }

    static void saveLocation(Context c, String lat, String lon, String name) {
        c.getApplicationContext().getSharedPreferences("weather", Context.MODE_PRIVATE).edit()
                .putString("lat", lat).putString("lon", lon).putString("name", name == null ? "" : name).commit();
    }

    private final Runnable refresh = new Runnable() {
        @Override public void run() {
            long next = EVERY_MS;
            try {
                SharedPreferences sp = ctx.getSharedPreferences("weather", Context.MODE_PRIVATE);
                String lat = sp.getString("lat", cfg.optString("lat", "")), lon = sp.getString("lon", cfg.optString("lon", ""));
                String name = sp.getString("name", cfg.optString("name", ""));
                if (lat.length() == 0 || lon.length() == 0) { status = "no location set"; next = EVERY_MS; }
                else {
                    String json = parse(get(url(lat, lon)), name, System.currentTimeMillis());
                    cached = json;
                    try { FileOutputStream o = new FileOutputStream(cacheFile); o.write(json.getBytes("UTF-8")); o.close(); } catch (Exception e) { Log.w(TAG, "cache write: " + e); }
                    status = "ok " + name;
                    sink.data(json);
                }
            } catch (Throwable e) {
                status = "failed: " + e.getClass().getSimpleName() + " " + e.getMessage();
                Log.w(TAG, status);
                next = RETRY_MS;
            }
            h.postDelayed(this, next);
        }
    };

    static String url(String lat, String lon) {
        return "https://api.open-meteo.com/v1/forecast?latitude=" + lat + "&longitude=" + lon
                + "&current=temperature_2m,apparent_temperature,weather_code,is_day,wind_speed_10m,wind_direction_10m"
                + "&daily=weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max"
                + "&hourly=precipitation_probability"
                + "&temperature_unit=celsius&wind_speed_unit=mph&timezone=auto&forecast_days=6";
    }

    private static String get(String u) throws Exception {
        HttpURLConnection c = (HttpURLConnection) new URL(u).openConnection();
        c.setConnectTimeout(15000); c.setReadTimeout(20000);
        try {
            int code = c.getResponseCode();
            if (code != 200) throw new Exception("HTTP " + code);
            InputStream in = c.getInputStream();
            ByteArrayOutputStream bo = new ByteArrayOutputStream();
            byte[] b = new byte[8192]; int n;
            while ((n = in.read(b)) > 0) bo.write(b, 0, n);
            return bo.toString("UTF-8");
        } finally { c.disconnect(); }
    }

    private static final String[] COMPASS = {"N", "NE", "E", "SE", "S", "SW", "W", "NW"};

    /** Open-Meteo response -> the compact object the page uses. Pure function (tested on a desktop JVM). */
    static String parse(String body, String place, long nowMs) throws Exception {
        JSONObject r = new JSONObject(body);
        JSONObject cur = r.getJSONObject("current"), daily = r.getJSONObject("daily");
        JSONObject o = new JSONObject();
        o.put("at", nowMs);
        o.put("place", place == null ? "" : place);
        o.put("t", cur.getDouble("temperature_2m"));
        o.put("feels", cur.optDouble("apparent_temperature", cur.getDouble("temperature_2m")));
        o.put("code", cur.getInt("weather_code"));
        o.put("day", cur.optInt("is_day", 1) == 1);
        o.put("wind", Math.round(cur.optDouble("wind_speed_10m", 0)));
        o.put("dir", COMPASS[(int) (Math.round(cur.optDouble("wind_direction_10m", 0) / 45.0) % 8 + 8) % 8]);
        JSONArray dt = daily.getJSONArray("time"), dc = daily.getJSONArray("weather_code"),
                dh = daily.getJSONArray("temperature_2m_max"), dl = daily.getJSONArray("temperature_2m_min"),
                dp = daily.optJSONArray("precipitation_probability_max");
        JSONArray days = new JSONArray();
        for (int i = 0; i < dt.length(); i++) {
            JSONObject d = new JSONObject();
            d.put("date", dt.getString(i)); d.put("code", dc.getInt(i));
            d.put("hi", dh.getDouble(i)); d.put("lo", dl.getDouble(i));
            d.put("rain", dp == null || dp.isNull(i) ? 0 : dp.getInt(i));
            days.put(d);
        }
        o.put("days", days);
        // first hour in the next 12 with a rain chance of 50% or more ("rain at 4 pm"); skipped when it is already raining
        o.put("rainAt", "");
        JSONObject hourly = r.optJSONObject("hourly");
        String ct = cur.optString("time", "");
        if (hourly != null && ct.length() >= 13 && !isWet(cur.getInt("weather_code"))) {
            JSONArray ht = hourly.getJSONArray("time"), hp = hourly.getJSONArray("precipitation_probability");
            for (int i = 0; i < ht.length(); i++) {
                String t = ht.getString(i);
                if (t.compareTo(ct.substring(0, 13)) <= 0) continue;              // only hours after the current one
                if (i >= ht.length() || hp.isNull(i)) continue;
                if (hoursBetween(ct, t) > 12) break;
                if (hp.getInt(i) >= 50) { o.put("rainAt", hourLabel(Integer.parseInt(t.substring(11, 13)))); break; }
            }
        }
        return o.toString();
    }

    static boolean isWet(int code) { return (code >= 51 && code <= 67) || (code >= 80 && code <= 82) || code >= 95; }

    static String hourLabel(int h) {
        return String.format(Locale.UK, "%d %s", h % 12 == 0 ? 12 : h % 12, h < 12 ? "am" : "pm");
    }

    /** Whole hours from "YYYY-MM-DDTHH:MM" a to b, which may fall on the next day. */
    static int hoursBetween(String a, String b) {
        int da = Integer.parseInt(a.substring(8, 10)), db = Integer.parseInt(b.substring(8, 10));
        int ha = Integer.parseInt(a.substring(11, 13)), hb = Integer.parseInt(b.substring(11, 13));
        int dd = db - da; if (dd < 0) dd = 1;                                   // month rollover: b is on the following day
        return dd * 24 + hb - ha;
    }
}

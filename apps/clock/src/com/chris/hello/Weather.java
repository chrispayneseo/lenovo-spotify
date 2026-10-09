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
 * Refresh every 15 minutes (every 5 while rain is coming or falling), retry after 2 minutes on a failure. The page hides the weather when the data is older than 3 hours.
 */
final class Weather {
    private static final String TAG = "ClockWeather";
    private static final long EVERY_MS = 15 * 60 * 1000L, RETRY_MS = 2 * 60 * 1000L, RAIN_EVERY_MS = 5 * 60 * 1000L;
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

    /** Ends the refresh thread (the Activity is going away; a new Weather starts its own). */
    void stop() {
        if (current == this) current = null;
        try { if (h != null) h.removeCallbacksAndMessages(null); thread.quit(); } catch (Exception e) { Log.w(TAG, "stop: " + e); }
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
                    JSONObject jo = new JSONObject(parse(get(url(lat, lon)), name, System.currentTimeMillis()));
                    try { jo.put("air", airParse(get(airUrl(lat, lon)))); }                 // separate API: its failure must not lose the weather
                    catch (Exception e) {
                        Log.w(TAG, "air: " + e);
                        try { JSONObject old = new JSONObject(cached); if (old.has("air")) jo.put("air", old.getJSONObject("air")); } catch (Exception ignore) { }
                    }
                    String json = jo.toString();
                    cached = json;
                    if (!"none".equals(new JSONObject(json).getJSONObject("rain").optString("state", "none"))) next = RAIN_EVERY_MS;
                    try { FileOutputStream o = new FileOutputStream(cacheFile); o.write(json.getBytes("UTF-8")); o.close(); } catch (Exception e) { Log.w(TAG, "cache write: " + e); }
                    status = "ok " + name;
                    sink.data(json);
                }
            } catch (Throwable e) {
                status = "failed: " + e.getClass().getSimpleName() + " " + e.getMessage();
                Log.w(TAG, status);
                next = RETRY_MS;
            }
            if (current == Weather.this) h.postDelayed(this, next);
        }
    };

    static String url(String lat, String lon) {
        return "https://api.open-meteo.com/v1/forecast?latitude=" + lat + "&longitude=" + lon
                + "&current=temperature_2m,apparent_temperature,weather_code,is_day,wind_speed_10m,wind_direction_10m,uv_index"
                + "&daily=weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max,sunrise,sunset,uv_index_max"
                + "&hourly=temperature_2m,precipitation_probability,precipitation"
                + "&minutely_15=precipitation&forecast_minutely_15=24"
                + "&temperature_unit=celsius&wind_speed_unit=mph&timezone=auto&forecast_days=8";
    }

    static String airUrl(String lat, String lon) {
        return "https://air-quality-api.open-meteo.com/v1/air-quality?latitude=" + lat + "&longitude=" + lon
                + "&current=european_aqi,pm2_5,pm10,alder_pollen,birch_pollen,grass_pollen,mugwort_pollen,olive_pollen,ragweed_pollen&timezone=auto";
    }

    /** Air-quality response -> {aqi, pm25, pm10, pollen:{name:grains/m3}} (aqi absent when the model has no value; pollen empty out of season or outside Europe). */
    static JSONObject airParse(String body) throws Exception {
        JSONObject cur = new JSONObject(body).getJSONObject("current");
        JSONObject a = new JSONObject();
        if (!cur.isNull("european_aqi") && cur.has("european_aqi")) a.put("aqi", Math.round(cur.getDouble("european_aqi")));
        if (cur.has("pm2_5") && !cur.isNull("pm2_5")) a.put("pm25", Math.round(cur.getDouble("pm2_5")));
        if (cur.has("pm10") && !cur.isNull("pm10")) a.put("pm10", Math.round(cur.getDouble("pm10")));
        JSONObject p = new JSONObject();
        String[] names = {"alder", "birch", "grass", "mugwort", "olive", "ragweed"};
        for (String n : names) {
            String k = n + "_pollen";
            if (cur.has(k) && !cur.isNull(k)) p.put(n, Math.round(cur.getDouble(k)));
        }
        a.put("pollen", p);
        return a;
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
            while ((n = in.read(b)) > 0) { bo.write(b, 0, n); if (bo.size() > 1024 * 1024) throw new Exception("response too large"); }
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
        int code = cur.getInt("weather_code");
        o.put("code", code);
        o.put("day", cur.optInt("is_day", 1) == 1);
        o.put("wind", Math.round(cur.optDouble("wind_speed_10m", 0)));
        if (cur.has("uv_index") && !cur.isNull("uv_index")) o.put("uv", Math.round(cur.getDouble("uv_index") * 10) / 10.0);
        o.put("dir", COMPASS[(int) (Math.round(cur.optDouble("wind_direction_10m", 0) / 45.0) % 8 + 8) % 8]);
        JSONArray dt = daily.getJSONArray("time"), dc = daily.getJSONArray("weather_code"),
                dh = daily.getJSONArray("temperature_2m_max"), dl = daily.getJSONArray("temperature_2m_min"),
                dp = daily.optJSONArray("precipitation_probability_max");
        JSONArray duv = daily.optJSONArray("uv_index_max");
        JSONArray days = new JSONArray();
        for (int i = 0; i < dt.length(); i++) {
            JSONObject d = new JSONObject();
            d.put("date", dt.getString(i)); d.put("code", dc.getInt(i));
            d.put("hi", dh.getDouble(i)); d.put("lo", dl.getDouble(i));
            d.put("rain", dp == null || dp.isNull(i) ? 0 : dp.getInt(i));
            if (duv != null && !duv.isNull(i)) d.put("uv", Math.round(duv.getDouble(i) * 10) / 10.0);
            days.put(d);
        }
        o.put("days", days);
        JSONArray sr = daily.optJSONArray("sunrise"), ss = daily.optJSONArray("sunset");
        if (sr != null && ss != null && sr.length() > 0 && ss.length() > 0 && sr.optString(0).length() >= 16 && ss.optString(0).length() >= 16)
            o.put("sun", new JSONObject().put("rise", sr.getString(0).substring(11, 16)).put("set", ss.getString(0).substring(11, 16)));

        // next 12 whole hours after the current one: hour of day, temperature, rain chance
        String ct = cur.optString("time", "");
        JSONObject hourly = r.optJSONObject("hourly");
        JSONArray hours = new JSONArray();
        JSONArray ht = null, htemp = null, hprob = null, hmm = null;
        if (hourly != null && ct.length() >= 16) {
            ht = hourly.optJSONArray("time"); htemp = hourly.optJSONArray("temperature_2m");
            hprob = hourly.optJSONArray("precipitation_probability"); hmm = hourly.optJSONArray("precipitation");
            long hourStart = isoMinutes(ct) / 60 * 60;
            for (int i = 0; ht != null && i < ht.length() && hours.length() < 12; i++) {
                if (isoMinutes(ht.getString(i)) <= hourStart || htemp == null || htemp.isNull(i)) continue;
                hours.put(new JSONObject().put("h", Integer.parseInt(ht.getString(i).substring(11, 13))).put("t", htemp.getDouble(i))
                        .put("p", hprob == null || hprob.isNull(i) ? 0 : hprob.getInt(i)));
            }
        }
        o.put("hours", hours);
        o.put("rain", rain(r, cur, code, ct, ht, hprob, hmm));
        return o.toString();
    }

    /** Is rain close? {state: none | soon | now, startMin, word, peakAt, peakP, endsAt}. See the rules in the scope page. */
    private static JSONObject rain(JSONObject r, JSONObject cur, int code, String ct, JSONArray ht, JSONArray hprob, JSONArray hmm) throws Exception {
        JSONObject none = new JSONObject().put("state", "none");
        if (ct.length() < 16) return none;
        final double WET = 0.1;                                                    // mm in 15 minutes, about 0.4 mm an hour
        long now = isoMinutes(ct);
        // 15-minute rain amounts: Open-Meteo's own series, else one made from the hourly amounts
        java.util.ArrayList<long[]> times = new java.util.ArrayList<long[]>();    // {minutes}
        java.util.ArrayList<Double> mm = new java.util.ArrayList<Double>();
        JSONObject m15 = r.optJSONObject("minutely_15");
        JSONArray mt = m15 == null ? null : m15.optJSONArray("time"), mp = m15 == null ? null : m15.optJSONArray("precipitation");
        if (mt != null && mp != null && mt.length() > 0) {
            for (int i = 0; i < mt.length(); i++) { times.add(new long[]{isoMinutes(mt.getString(i))}); mm.add(mp.isNull(i) ? 0.0 : mp.getDouble(i)); }
        } else if (ht != null && hmm != null) {
            for (int i = 0; i < ht.length(); i++) {
                double perHour = hmm.isNull(i) ? 0.0 : hmm.getDouble(i);
                for (int k = 0; k < 4; k++) { times.add(new long[]{isoMinutes(ht.getString(i)) + 15 * k}); mm.add(perHour / 4); }
            }
        }
        int idxNow = -1;
        for (int i = 0; i < times.size(); i++) if (times.get(i)[0] <= now) idxNow = i;
        boolean wetNow = isWet(code) || (idxNow >= 0 && mm.get(idxNow) >= WET);
        JSONObject out = new JSONObject();
        if (wetNow) {
            out.put("state", "now");
            String ends = "";
            for (int j = idxNow + 1; j < times.size(); j++) {
                boolean dry = mm.get(j) < WET && (j + 1 >= times.size() || mm.get(j + 1) < WET);
                if (dry) { ends = hourLabel((int) ((times.get(j)[0] + 30) / 60 % 24)); break; }
            }
            out.put("endsAt", ends);
        } else {
            for (int j = idxNow + 1; j < times.size() && times.get(j)[0] - now <= 60; j++) {
                if (mm.get(j) < WET) continue;
                if (probAt(ht, hprob, times.get(j)[0]) >= 50) { out.put("state", "soon"); out.put("startMin", times.get(j)[0] - now); }
                break;                                                              // only the first wet quarter-hour decides
            }
            if (!out.has("state")) return none;
        }
        // heaviest hour from now to 12 hours ahead: Heavy >= 2.5 mm/h, Moderate >= 0.5, else Light
        double best = 0; long bestAt = -1;
        for (int i = 0; ht != null && hmm != null && i < ht.length(); i++) {
            long t = isoMinutes(ht.getString(i));
            if (t < now / 60 * 60 || t > now + 12 * 60 || hmm.isNull(i)) continue;
            if (hmm.getDouble(i) > best) { best = hmm.getDouble(i); bestAt = t; }
        }
        if (bestAt >= 0 && best >= WET) {
            out.put("word", best >= 2.5 ? "Heavy" : best >= 0.5 ? "Moderate" : "Light");
            out.put("peakAt", hourLabel((int) (bestAt / 60 % 24)));
            out.put("peakP", probAt(ht, hprob, bestAt));
        }
        return out;
    }

    /** Rain chance (%) of the hour that contains the given minute, 0 when unknown. */
    private static int probAt(JSONArray ht, JSONArray hprob, long minute) throws Exception {
        if (ht == null || hprob == null) return 0;
        for (int i = 0; i < ht.length(); i++) if (isoMinutes(ht.getString(i)) / 60 == minute / 60) return hprob.isNull(i) ? 0 : hprob.getInt(i);
        return 0;
    }

    static boolean isWet(int code) { return (code >= 51 && code <= 67) || (code >= 80 && code <= 82) || code >= 95; }

    static String hourLabel(int h) {
        return String.format(Locale.UK, "%d %s", h % 12 == 0 ? 12 : h % 12, h < 12 ? "am" : "pm");
    }

    /** "YYYY-MM-DDTHH:MM" (local time, as Open-Meteo gives it) -> minutes on a continuous scale, so differences work across midnight and months. */
    static long isoMinutes(String s) {
        int y = Integer.parseInt(s.substring(0, 4)), m = Integer.parseInt(s.substring(5, 7)), d = Integer.parseInt(s.substring(8, 10));
        int h = Integer.parseInt(s.substring(11, 13)), mi = s.length() >= 16 ? Integer.parseInt(s.substring(14, 16)) : 0;
        y -= m <= 2 ? 1 : 0;
        long era = (y >= 0 ? y : y - 399) / 400, yoe = y - era * 400;
        long doy = (153L * (m + (m > 2 ? -3 : 9)) + 2) / 5 + d - 1, doe = yoe * 365 + yoe / 4 - yoe / 100 + doy;
        return (era * 146097 + doe - 719468) * 1440L + h * 60L + mi;
    }
}

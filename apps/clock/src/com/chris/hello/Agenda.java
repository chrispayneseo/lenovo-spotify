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

/**
 * Agenda page: downloads up to four calendars from their private iCal addresses (Google Calendar: Settings > Integrate calendar > "Secret
 * address in iCal format"), keeps the last good copy of each on disk and hands the page the RAW .ics text; the page parses it (index.html,
 * agParse), so a format surprise is fixed in the page. The addresses are secrets: they live only in SharedPreferences "agenda", are set from a
 * shell (the receiver needs the DUMP permission, which only adb's shell holds), are never logged and never leave the app except to the calendar host:
 *   adb shell am broadcast -n com.chris.hello/.AgendaReceiver --es name Personal --es url 'https://calendar.google.com/calendar/ical/.../basic.ics' [--es colour blue] [--ez hide true]
 *   adb shell am broadcast -n com.chris.hello/.AgendaReceiver --es name Personal --es remove 1      (one calendar)
 *   adb shell am broadcast -n com.chris.hello/.AgendaReceiver --es clear 1                           (all)
 * Refresh every 10 minutes, retry after 2 minutes on a failure. The page shows "out of date" when the data is older than 2 hours.
 */
final class Agenda {
    private static final String TAG = "ClockAgenda";
    private static final long EVERY_MS = 10 * 60 * 1000L, RETRY_MS = 2 * 60 * 1000L;
    private static final int MAX_CALS = 4, MAX_BYTES = 4 * 1024 * 1024;
    private static volatile Agenda current;

    interface Sink { void data(String json); }

    private final Context ctx;
    private final Sink sink;
    private final File cacheFile;
    private final HandlerThread thread = new HandlerThread("agenda");
    private Handler h;
    private volatile String cached = "";
    private volatile String status = "not started";
    private final String[] ics = new String[MAX_CALS];
    private final long[] icsAt = new long[MAX_CALS];
    private final String[] icsKey = new String[MAX_CALS];     // the address a copy was fetched from, so a changed address drops the old copy

    Agenda(Context ctx, Sink sink) {
        this.ctx = ctx.getApplicationContext();
        this.sink = sink;
        this.cacheFile = new File(this.ctx.getFilesDir(), "agenda.json");
    }

    void start() {
        current = this;
        try {
            if (cacheFile.exists()) {
                InputStream in = new FileInputStream(cacheFile);
                ByteArrayOutputStream bo = new ByteArrayOutputStream();
                byte[] b = new byte[8192]; int n;
                while ((n = in.read(b)) > 0) bo.write(b, 0, n);
                in.close();
                cached = bo.toString("UTF-8");
                JSONArray cs = new JSONObject(cached).getJSONArray("cals");
                for (int i = 0; i < cs.length() && i < MAX_CALS; i++) { ics[i] = cs.getJSONObject(i).optString("ics", null); icsAt[i] = cs.getJSONObject(i).optLong("at", 0); icsKey[i] = cs.getJSONObject(i).optString("key", null); }
            }
        } catch (Exception e) { Log.w(TAG, "cache read: " + e); }
        thread.start();
        h = new Handler(thread.getLooper());
        h.postDelayed(refresh, 30000);                      // let Wi-Fi and the others come first
        status = "waiting for Wi-Fi";
    }

    String cached() { return cached; }
    String status() { return "AGENDA " + status; }

    /** Ends the refresh thread (the Activity is going away). */
    void stop() {
        try { if (current == this) current = null; if (h != null) h.removeCallbacksAndMessages(null); thread.quit(); } catch (Exception e) { Log.w(TAG, "stop: " + e); }
    }

    static void poke() { Agenda a = current; if (a != null && a.h != null) { a.h.removeCallbacks(a.refresh); a.h.post(a.refresh); } }

    private static JSONArray load(Context c) {
        try { return new JSONArray(c.getApplicationContext().getSharedPreferences("agenda", Context.MODE_PRIVATE).getString("cals", "[]")); } catch (Exception e) { return new JSONArray(); }
    }

    /** Adds or replaces (by name) one calendar. */
    static void save(Context c, String name, String url, String colour, boolean hide) throws Exception {
        if (name == null || name.trim().length() == 0 || name.length() > 24) throw new Exception("bad name");
        if (url == null || !url.startsWith("https://") || url.length() > 500) throw new Exception("the address must be https");
        JSONArray all = load(c), out = new JSONArray();
        boolean replaced = false;
        for (int i = 0; i < all.length(); i++) {
            JSONObject o = all.getJSONObject(i);
            if (name.equals(o.optString("name"))) { out.put(entry(name, url, colour, hide)); replaced = true; } else out.put(o);
        }
        if (!replaced) { if (out.length() >= MAX_CALS) throw new Exception("at most " + MAX_CALS + " calendars"); out.put(entry(name, url, colour, hide)); }
        c.getApplicationContext().getSharedPreferences("agenda", Context.MODE_PRIVATE).edit().putString("cals", out.toString()).commit();
    }

    private static JSONObject entry(String name, String url, String colour, boolean hide) throws Exception {
        JSONObject o = new JSONObject();
        o.put("name", name); o.put("url", url); o.put("colour", colour == null ? "" : colour); o.put("hide", hide);
        return o;
    }

    static void remove(Context c, String name) throws Exception {
        JSONArray all = load(c), out = new JSONArray();
        for (int i = 0; i < all.length(); i++) if (!all.getJSONObject(i).optString("name").equals(name)) out.put(all.getJSONObject(i));
        c.getApplicationContext().getSharedPreferences("agenda", Context.MODE_PRIVATE).edit().putString("cals", out.toString()).commit();
    }

    static void clear(Context c) { c.getApplicationContext().getSharedPreferences("agenda", Context.MODE_PRIVATE).edit().remove("cals").commit(); }

    private final Runnable refresh = new Runnable() {
        @Override public void run() {
            long next = EVERY_MS;
            try {
                JSONArray cals = load(ctx);
                if (cals.length() == 0) { status = "no calendars set"; cached = ""; try { cacheFile.delete(); } catch (Exception e) { } sink.data("{\"at\":" + System.currentTimeMillis() + ",\"cals\":[]}"); }
                else {
                    StringBuilder st = new StringBuilder();
                    boolean anyFail = false;
                    long now = System.currentTimeMillis();
                    JSONArray out = new JSONArray();
                    for (int i = 0; i < cals.length() && i < MAX_CALS; i++) {
                        JSONObject c = cals.getJSONObject(i);
                        String url = c.getString("url");
                        if (!url.equals(icsKey[i])) { ics[i] = null; icsAt[i] = 0; icsKey[i] = url; }
                        try { ics[i] = get(url); icsAt[i] = now; st.append(c.getString("name")).append(" ok "); }
                        catch (Throwable e) { anyFail = true; st.append(c.getString("name")).append(' ').append(e.getClass().getSimpleName()).append(' ').append(redact(String.valueOf(e.getMessage()))).append(' '); }
                        JSONObject o = new JSONObject();
                        o.put("name", c.getString("name")); o.put("colour", c.optString("colour", "")); o.put("hide", c.optBoolean("hide", false));
                        o.put("ics", ics[i] == null ? "" : ics[i]); o.put("at", icsAt[i]); o.put("key", url);
                        out.put(o);
                    }
                    JSONObject all = new JSONObject();
                    all.put("at", now); all.put("cals", out);
                    String json = all.toString();
                    cached = json;
                    try { FileOutputStream f = new FileOutputStream(cacheFile); f.write(json.getBytes("UTF-8")); f.close(); } catch (Exception e) { Log.w(TAG, "cache write: " + e); }
                    // the page does not need the addresses
                    JSONArray lean = new JSONArray();
                    for (int i = 0; i < out.length(); i++) { JSONObject o = new JSONObject(out.getJSONObject(i).toString()); o.remove("key"); lean.put(o); }
                    JSONObject pageObj = new JSONObject(); pageObj.put("at", now); pageObj.put("cals", lean);
                    sink.data(pageObj.toString());
                    status = st.toString().trim();
                    if (anyFail) next = RETRY_MS;
                }
            } catch (Throwable e) {
                status = "failed: " + e.getClass().getSimpleName();
                Log.w(TAG, status);
                next = RETRY_MS;
            }
            h.postDelayed(this, next);
        }
    };

    /** What the page may see: the cache without the secret addresses. */
    String pageJson() {
        try {
            if (cached.length() == 0) return "";
            JSONObject all = new JSONObject(cached);
            JSONArray cs = all.getJSONArray("cals");
            for (int i = 0; i < cs.length(); i++) cs.getJSONObject(i).remove("key");
            return all.toString();
        } catch (Exception e) { return ""; }
    }

    private static String redact(String s) { return s.replaceAll("https?://\\S+", "<address>"); }

    private static String get(String u) throws Exception {
        HttpURLConnection c = (HttpURLConnection) new URL(u).openConnection();
        c.setConnectTimeout(15000); c.setReadTimeout(25000);
        c.setRequestProperty("User-Agent", "Mozilla/5.0 (Linux; Android 8.1) ClockDisplay");
        try {
            int code = c.getResponseCode();
            if (code != 200) throw new Exception("HTTP " + code);
            InputStream in = c.getInputStream();
            ByteArrayOutputStream bo = new ByteArrayOutputStream();
            byte[] b = new byte[16384]; int n;
            while ((n = in.read(b)) > 0) { bo.write(b, 0, n); if (bo.size() > MAX_BYTES) throw new Exception("calendar too big"); }
            String s = bo.toString("UTF-8");
            if (!s.contains("BEGIN:VCALENDAR")) throw new Exception("not a calendar");
            return s;
        } finally { c.disconnect(); }
    }
}

package com.chris.hello;

import android.content.Context;
import android.os.Handler;
import android.os.HandlerThread;
import android.util.Log;

import org.json.JSONObject;

import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.InputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.net.URLEncoder;
import java.util.regex.Pattern;

/**
 * Football page (Leeds United by default): fetches ESPN's public JSON (results, fixtures, league table) and a Google News RSS search
 * (no accounts or keys) and hands the page the RAW answers; the page does the parsing (index.html, fbParse), so a format change is fixed in
 * the page, not here. Keeps the last good answer of each part on disk. Refresh every 30 minutes, every minute while a match is live,
 * retry after 3 minutes on a failure. config.json: "football":{"team":"357","league":"eng.1","name":"Leeds United","news":"Leeds United"}.
 * tools/football/probe.sh fetches the same URLs from a desktop so the real formats can be checked.
 */
final class Football {
    private static final String TAG = "ClockFootball";
    private static final long EVERY_MS = 30 * 60 * 1000L, LIVE_MS = 60 * 1000L, RETRY_MS = 3 * 60 * 1000L, TABLE_MS = 3 * 3600 * 1000L, NEWS_MS = 30 * 60 * 1000L;
    private static final Pattern LIVE = Pattern.compile("\"state\"\\s*:\\s*\"in\"");

    interface Sink { void data(String json); }

    private final Context ctx;
    private final JSONObject cfg;
    private final Sink sink;
    private final File cacheFile;
    private final HandlerThread thread = new HandlerThread("football");
    private Handler h;
    private volatile String cached = "";
    private volatile String status = "not started";
    private String sched = "", fixt = "", table = "", news = "";
    private long schedAt, tableAt, newsAt, savedAt;

    Football(Context ctx, JSONObject config, Sink sink) {
        this.ctx = ctx.getApplicationContext();
        this.cfg = config == null ? new JSONObject() : config;
        this.sink = sink;
        this.cacheFile = new File(this.ctx.getFilesDir(), "football.json");
    }

    boolean enabled() { return cfg.optBoolean("enabled", true); }

    void start() {
        try {
            if (cacheFile.exists()) {
                InputStream in = new FileInputStream(cacheFile);
                ByteArrayOutputStream bo = new ByteArrayOutputStream();
                byte[] b = new byte[8192]; int n;
                while ((n = in.read(b)) > 0) bo.write(b, 0, n);
                in.close();
                cached = bo.toString("UTF-8");
                JSONObject o = new JSONObject(cached);
                sched = o.optString("sched"); fixt = o.optString("fixt"); table = o.optString("table"); news = o.optString("news");
            }
        } catch (Exception e) { Log.w(TAG, "cache read: " + e); }
        if (!enabled()) { status = "off"; return; }
        thread.start();
        h = new Handler(thread.getLooper());
        h.postDelayed(refresh, 25000);                      // let Wi-Fi and the weather come first
        status = "waiting for Wi-Fi";
    }

    /** Ends the refresh thread (the Activity is going away). */
    void stop() {
        try { if (h != null) h.removeCallbacksAndMessages(null); thread.quit(); } catch (Exception e) { Log.w(TAG, "stop: " + e); }
    }

    String cached() { return cached; }
    String status() { return "FOOTBALL " + status; }

    private String team() { return cfg.optString("team", "357"); }
    private String league() { return cfg.optString("league", "eng.1"); }
    private String name() { return cfg.optString("name", "Leeds United"); }

    static String scheduleUrl(String league, String team, boolean fixtures) {
        return "https://site.api.espn.com/apis/site/v2/sports/soccer/" + league + "/teams/" + team + "/schedule" + (fixtures ? "?fixture=true" : "");
    }
    static String tableUrl(String league) { return "https://site.api.espn.com/apis/v2/sports/soccer/" + league + "/standings"; }
    static String newsUrl(String query) throws Exception {
        return "https://news.google.com/rss/search?q=" + URLEncoder.encode(query, "UTF-8") + "&hl=en-GB&gl=GB&ceid=GB:en";
    }

    private final Runnable refresh = new Runnable() {
        @Override public void run() {
            long next = EVERY_MS;
            StringBuilder st = new StringBuilder();
            boolean anyFail = false, changed = false;
            long now = System.currentTimeMillis();
            try {
                try { String a = get(scheduleUrl(league(), team(), false)), b = get(scheduleUrl(league(), team(), true)); sched = a; fixt = b; schedAt = now; changed = true; st.append("matches ok "); }
                catch (Throwable e) { anyFail = true; st.append("matches ").append(msg(e)).append(' '); }
                if (now - tableAt > TABLE_MS || table.length() == 0) {
                    try { table = get(tableUrl(league())); tableAt = now; changed = true; st.append("table ok "); }
                    catch (Throwable e) { anyFail = true; st.append("table ").append(msg(e)).append(' '); }
                }
                if (now - newsAt > NEWS_MS || news.length() == 0) {
                    try { news = get(newsUrl(cfg.optString("news", name()))); newsAt = now; changed = true; st.append("news ok"); }
                    catch (Throwable e) { anyFail = true; st.append("news ").append(msg(e)); }
                }
                if (changed) {
                    JSONObject o = new JSONObject();
                    o.put("at", now);
                    JSONObject c = new JSONObject(); c.put("team", team()); c.put("league", league()); c.put("name", name());
                    o.put("cfg", c); o.put("sched", sched); o.put("fixt", fixt); o.put("table", table); o.put("news", news);
                    cached = o.toString();
                    try { FileOutputStream f = new FileOutputStream(cacheFile); f.write(cached.getBytes("UTF-8")); f.close(); } catch (Exception e) { Log.w(TAG, "cache write: " + e); }
                    sink.data(cached);
                }
                if (LIVE.matcher(sched).find()) next = LIVE_MS;
                if (anyFail && next > RETRY_MS) next = RETRY_MS;
                status = st.toString().trim() + (next == LIVE_MS ? " (live)" : "");
            } catch (Throwable e) {
                status = "failed: " + msg(e);
                Log.w(TAG, status);
                next = RETRY_MS;
            }
            h.postDelayed(this, next);
        }
    };

    private static String msg(Throwable e) { return e.getClass().getSimpleName() + (e.getMessage() == null ? "" : " " + e.getMessage()); }

    private static String get(String u) throws Exception {
        HttpURLConnection c = (HttpURLConnection) new URL(u).openConnection();
        c.setConnectTimeout(15000); c.setReadTimeout(25000);
        c.setRequestProperty("User-Agent", "Mozilla/5.0 (Linux; Android 8.1) ClockDisplay");
        try {
            int code = c.getResponseCode();
            if (code != 200) throw new Exception("HTTP " + code);
            InputStream in = c.getInputStream();
            ByteArrayOutputStream bo = new ByteArrayOutputStream();
            byte[] b = new byte[8192]; int n;
            while ((n = in.read(b)) > 0) { bo.write(b, 0, n); if (bo.size() > 3 * 1024 * 1024) throw new Exception("too big"); }
            return bo.toString("UTF-8");
        } finally { c.disconnect(); }
    }
}

package com.chris.hello;

import android.content.Context;
import android.content.SharedPreferences;
import android.util.Log;

import org.json.JSONObject;

import java.io.File;
import java.io.FileOutputStream;
import java.io.FileInputStream;
import java.io.ByteArrayOutputStream;

/**
 * Aircraft near the clock, for the Flights map page. The Dell fetches and enriches the data (tools/voice/flights.py) and serves
 * GET /flights with the same address and token as the voice service; the clock only asks, over the home network, and keeps the
 * last good answer so the map still shows something when the Dell is off. The page asks every 10 s while it is the page on
 * screen (Android.flightsRefresh()); this class never polls by itself, apart from an occasional check that decides whether the
 * page exists at all (the Dell answers 404 when flights are not set up there).
 * The map centre comes from the Dell's answer; no position is stored in the source.
 */
final class Flights {
    private static final String TAG = "ClockFlights";
    interface Sink { void push(String json); void map(String json); }

    private final Context ctx;
    private final Sink sink;
    private volatile boolean busy;
    private volatile long lastTry;
    private volatile String status = "not tried";
    private volatile boolean mapBusy;
    private volatile long mapTry, mapOk;
    private volatile String mapStatus = "not tried";

    Flights(Context ctx, Sink sink) { this.ctx = ctx; this.sink = sink; }

    private SharedPreferences prefs() { return ctx.getSharedPreferences("flights", Context.MODE_PRIVATE); }
    String cached() { return prefs().getString("json", ""); }
    String status() { return "FLIGHTS " + status + " | map: " + mapStatus; }

    // ----- basemap: coast, roads, rail, runways and town names drawn under the rings (tools/voice/basemap.py on the Dell) -----
    private File mapFile() { return new File(ctx.getFilesDir(), "flights-basemap.json"); }

    /** The last basemap received ("" when none); kept in a file because it is a few hundred KB. */
    String cachedMap() {
        try {
            File f = mapFile();
            if (!f.exists() || f.length() > 3 * 1024 * 1024) return "";
            FileInputStream in = new FileInputStream(f);
            try { ByteArrayOutputStream all = new ByteArrayOutputStream(); byte[] b = new byte[8192]; int n; while ((n = in.read(b)) > 0) all.write(b, 0, n); return new String(all.toByteArray(), "UTF-8"); }
            finally { in.close(); }
        } catch (Throwable e) { return ""; }
    }

    /** Fetches the basemap in the background: at most every 6 hours after a success, every 10 minutes after a failure. */
    void refreshMap(final boolean force) {
        long now = System.currentTimeMillis();
        if (mapBusy || (!force && (now - mapOk < 6 * 3600000L || now - mapTry < 600000L))) return;
        mapBusy = true; mapTry = now;
        Thread t = new Thread(new Runnable() { @Override public void run() {
            try {
                byte[] r = DellVoice.request("GET", ctx, "/flights/basemap", "application/json", null, 60000, 3 * 1024 * 1024);
                String json = new String(r, "UTF-8");
                JSONObject o = new JSONObject(json);
                if (o.optJSONArray("coast") == null) throw new Exception("not a basemap");
                File tmp = new File(ctx.getFilesDir(), "flights-basemap.tmp");
                FileOutputStream out = new FileOutputStream(tmp);
                try { out.write(r); } finally { out.close(); }
                if (!tmp.renameTo(mapFile())) { mapFile().delete(); tmp.renameTo(mapFile()); }
                mapOk = System.currentTimeMillis();
                mapStatus = "ok, " + (r.length / 1024) + " KB";
                sink.map(json);
            } catch (DellVoice.HttpFail e) {
                if (e.code == 404) { mapStatus = "none built on the Dell"; mapFile().delete(); sink.map("{}"); mapOk = System.currentTimeMillis() - 6 * 3600000L + 1800000L; }       // check again in 30 min
                else mapStatus = "Dell said " + e.code + ": " + e.getMessage();
            } catch (Throwable e) { mapStatus = "failed: " + e; Log.w(TAG, "basemap: " + e); }
            finally { mapBusy = false; }
        } }, "flights-map");
        t.setDaemon(true); t.start();
    }

    /** Fetches in the background (at most once every 5 s) and pushes the answer to the page. */
    void refresh(final boolean force) {
        long now = System.currentTimeMillis();
        if (busy || now - lastTry < (force ? 2000 : 5000)) return;
        if (DellVoice.parseHost(DellVoice.prefs(ctx).getString("url", "")) == null) { status = "voice service address not set"; return; }
        busy = true; lastTry = now;
        Thread t = new Thread(new Runnable() { @Override public void run() {
            try {
                byte[] r = DellVoice.request("GET", ctx, "/flights", "application/json", null, 20000);
                String json = new String(r, "UTF-8");
                JSONObject o = new JSONObject(json);
                prefs().edit().putString("json", json).commit();
                status = "ok, " + o.optJSONArray("ac").length() + " aircraft" + (o.optBoolean("stale") ? " (stale: " + o.optString("error") + ")" : "");
                sink.push(json);
                refreshMap(false);
            } catch (DellVoice.HttpFail e) {
                if (e.code == 404) { status = "not set up on the Dell"; prefs().edit().remove("json").commit(); sink.push("{\"off\":true}"); }
                else { status = "Dell said " + e.code + ": " + e.getMessage(); sink.push("{\"down\":true}"); }
            } catch (Throwable e) { status = "Dell not reachable"; Log.w(TAG, "flights: " + e); sink.push("{\"down\":true}"); }
            finally { busy = false; }
        } }, "flights");
        t.setDaemon(true); t.start();
    }
}

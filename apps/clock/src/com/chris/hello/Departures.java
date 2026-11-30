package com.chris.hello;

import android.content.Context;
import android.content.SharedPreferences;
import android.util.Log;

import org.json.JSONObject;

/**
 * Trains and buses for the Departures page. The Dell holds the data keys and serves GET /departures (tools/voice: trains.py, and later the
 * bus source) as one answer with a "trains" part and/or a "buses" part; the clock only asks, over the home network, with the same address and
 * token as the voice service, and keeps the last good answer so the page still shows something when the Dell is off. The page asks every
 * 60 s while it is the page on screen (Android.departuresRefresh()); this class never polls by itself, apart from an occasional check that
 * decides whether the page exists at all (the Dell answers 404 when neither trains nor buses are set up there). No key, URL, station or
 * stop code is stored in the app.
 */
final class Departures {
    private static final String TAG = "ClockDepartures";
    interface Sink { void push(String json); }

    private final Context ctx;
    private final Sink sink;
    private volatile boolean busy;
    private volatile long lastTry;
    private volatile String status = "not tried";

    Departures(Context ctx, Sink sink) { this.ctx = ctx; this.sink = sink; }

    private SharedPreferences prefs() { return ctx.getSharedPreferences("departures", Context.MODE_PRIVATE); }
    String cached() { return prefs().getString("json", ""); }
    String status() { return "DEPARTURES " + status; }

    /**
     * The cheap "is there a Departures page?" check, used at start and every 10 minutes: the Dell answers without asking any data provider, so it
     * costs no bus or train requests. 404 means neither is set up (no page); otherwise the page exists and fills in when it is opened.
     */
    void check() {
        if (busy) return;
        if (DellVoice.parseHost(DellVoice.prefs(ctx).getString("url", "")) == null) { status = "voice service address not set"; return; }
        busy = true;
        Thread t = new Thread(new Runnable() { @Override public void run() {
            try {
                byte[] r = DellVoice.request("GET", ctx, "/departures?check=1", "application/json", null, 15000);
                JSONObject o = new JSONObject(new String(r, "UTF-8"));
                status = "page on (trains " + (o.optBoolean("trains") ? "set up" : "off") + ", buses " + (o.optBoolean("buses") ? "set up" : "off") + ")";
                if (cached().length() == 0) sink.push("{\"exists\":true}");
            } catch (DellVoice.HttpFail e) {
                if (e.code == 404) { status = "not set up on the Dell"; prefs().edit().remove("json").commit(); sink.push("{\"off\":true}"); }
                else status = "Dell said " + e.code + ": " + e.getMessage();
            } catch (Throwable e) { status = "Dell not reachable"; Log.w(TAG, "departures check: " + e); }
            finally { busy = false; }
        } }, "departures-check");
        t.setDaemon(true); t.start();
    }

    /** Fetches in the background (at most once every 20 s) and pushes the answer to the page. */
    void refresh(final boolean force) {
        long now = System.currentTimeMillis();
        if (busy || now - lastTry < (force ? 5000 : 20000)) return;
        if (DellVoice.parseHost(DellVoice.prefs(ctx).getString("url", "")) == null) { status = "voice service address not set"; return; }
        busy = true; lastTry = now;
        Thread t = new Thread(new Runnable() { @Override public void run() {
            try {
                byte[] r = DellVoice.request("GET", ctx, "/departures", "application/json", null, 30000);
                String json = new String(r, "UTF-8");
                JSONObject o = new JSONObject(json);
                prefs().edit().putString("json", json).commit();
                JSONObject tr = o.optJSONObject("trains"), bu = o.optJSONObject("buses");
                status = "ok, trains " + (tr == null ? "off" : tr.optJSONArray("svc") == null ? "failed" : String.valueOf(tr.optJSONArray("svc").length()))
                        + ", bus stops " + (bu == null ? "off" : bu.optJSONArray("stops") == null ? "failed" : String.valueOf(bu.optJSONArray("stops").length()));
                sink.push(json);
            } catch (DellVoice.HttpFail e) {
                if (e.code == 404) { status = "not set up on the Dell"; prefs().edit().remove("json").commit(); sink.push("{\"off\":true}"); }
                else { status = "Dell said " + e.code + ": " + e.getMessage(); sink.push("{\"down\":true}"); }
            } catch (Throwable e) { status = "Dell not reachable"; Log.w(TAG, "departures: " + e); sink.push("{\"down\":true}"); }
            finally { busy = false; }
        } }, "departures");
        t.setDaemon(true); t.start();
    }
}

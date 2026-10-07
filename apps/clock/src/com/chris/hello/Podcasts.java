package com.chris.hello;

import android.content.Context;
import android.content.SharedPreferences;
import android.util.Log;

import org.json.JSONObject;

/**
 * Read-only Pocket Casts lists for the Podcasts page. The Dell holds the Pocket Casts login and serves GET /podcasts (see
 * tools/voice/clock_voice_service.py); the clock only fetches the titles, show names, cover URLs and progress, over the home
 * network, with the same address and token as the voice service. The last good answer is kept so the page still shows something
 * when the Dell is off. Nothing here can change anything in Pocket Casts.
 */
final class Podcasts {
    private static final String TAG = "ClockPodcasts";
    interface Sink { void push(String json); }

    private final Context ctx;
    private final Sink sink;
    private volatile boolean busy;
    private volatile long lastTry;
    private volatile String status = "not tried";

    Podcasts(Context ctx, Sink sink) { this.ctx = ctx; this.sink = sink; }

    private SharedPreferences prefs() { return ctx.getSharedPreferences("podcasts", Context.MODE_PRIVATE); }
    String cached() { return prefs().getString("json", ""); }
    String status() { return "PODCASTS " + status; }

    /** An episode (in progress or in the queue) from the last lists, or null. */
    JSONObject find(String id) {
        try {
            JSONObject o = new JSONObject(cached());
            String[] keys = {"inProgress", "queue", "upNext"};
            for (String k : keys) {
                org.json.JSONArray a = o.optJSONArray(k);
                if (a != null) for (int i = 0; i < a.length(); i++) if (id.equals(a.getJSONObject(i).optString("id"))) return a.getJSONObject(i);
            }
        } catch (Exception e) { }
        return null;
    }

    /** The Up Next queue from the last lists, without the episode with this id (and without anything already in progress that is not it). */
    org.json.JSONArray queueWithout(String id) {
        org.json.JSONArray out = new org.json.JSONArray();
        try {
            JSONObject o = new JSONObject(cached());
            org.json.JSONArray a = o.optJSONArray("queue");
            if (a == null) a = o.optJSONArray("upNext");
            if (a != null) for (int i = 0; i < a.length(); i++) if (!id.equals(a.getJSONObject(i).optString("id"))) out.put(a.getJSONObject(i));
        } catch (Exception e) { }
        return out;
    }

    /** Takes a finished episode out of the stored lists at once, so it is not offered again before the next refresh. */
    void dropLocal(String id) {
        try {
            JSONObject o = new JSONObject(cached());
            for (String k : new String[]{"inProgress", "queue", "upNext"}) {
                org.json.JSONArray a = o.optJSONArray(k), n = new org.json.JSONArray();
                if (a == null) continue;
                for (int i = 0; i < a.length(); i++) if (!id.equals(a.getJSONObject(i).optString("id"))) n.put(a.getJSONObject(i));
                o.put(k, n);
            }
            prefs().edit().putString("json", o.toString()).commit();
            sink.push(o.toString());
        } catch (Exception e) { }
    }

    /** What the Dell sees playing in another Pocket Casts app right now ({active:false} when nothing), or null when it cannot say (no podcasts set up, Dell off). */
    JSONObject now() {
        try {
            byte[] r = DellVoice.request("GET", ctx, "/podcasts/now", "application/json", null, 15000);
            return new JSONObject(new String(r, "UTF-8"));
        } catch (Throwable e) { return null; }
    }

    /** Fetches in the background (at most once every 30 s) and pushes the result to the page. */
    void refresh(final boolean force) {
        long now = System.currentTimeMillis();
        if (busy || (!force && now - lastTry < 30000) || now - lastTry < 5000) return;
        if (DellVoice.parseHost(DellVoice.prefs(ctx).getString("url", "")) == null) { status = "voice service address not set"; return; }
        busy = true; lastTry = now;
        Thread t = new Thread(new Runnable() { @Override public void run() {
            try {
                byte[] r = DellVoice.request("GET", ctx, "/podcasts", "application/json", null, 30000);
                String json = new String(r, "UTF-8");
                JSONObject o = new JSONObject(json);
                prefs().edit().putString("json", json).commit();
                status = "ok" + (o.has("error") ? " (stale: " + o.optString("error") + ")" : "");
                sink.push(json);
            } catch (DellVoice.HttpFail e) {
                if (e.code == 404) { status = "not set up on the Dell"; prefs().edit().remove("json").commit(); sink.push("{\"off\":true}"); }
                else status = "Dell said " + e.code + ": " + e.getMessage();
            } catch (Throwable e) { status = "Dell not reachable"; Log.w(TAG, "podcasts: " + e); }
            finally { busy = false; }
        } }, "podcasts");
        t.setDaemon(true); t.start();
    }
}

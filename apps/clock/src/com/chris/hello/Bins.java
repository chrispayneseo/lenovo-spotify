package com.chris.hello;

import android.content.Context;
import android.content.SharedPreferences;
import android.util.Log;

import org.json.JSONObject;

/**
 * Bin days for the small dot on the clock page. The Dell works out the next few collections (tools/voice/bins.py) and answers GET /bins; this
 * class asks every 6 hours, keeps the last good answer and pushes it to the page, which decides by the clock when the dot shows. Nothing is
 * stored in the app but that answer (dates and "recycling"/"household"). When the Dell answers 404 the dot is simply off.
 */
final class Bins {
    private static final String TAG = "ClockBins";
    interface Sink { void push(String json); }

    private final Context ctx;
    private final Sink sink;
    private volatile boolean busy;
    private volatile String status = "not tried";

    Bins(Context ctx, Sink sink) { this.ctx = ctx; this.sink = sink; }

    private SharedPreferences prefs() { return ctx.getSharedPreferences("bins", Context.MODE_PRIVATE); }
    String cached() { return prefs().getString("json", ""); }
    String status() { return "BINS " + status; }

    void refresh() {
        if (busy) return;
        if (DellVoice.parseHost(DellVoice.prefs(ctx).getString("url", "")) == null) { status = "voice service address not set"; return; }
        busy = true;
        Thread t = new Thread(new Runnable() { @Override public void run() {
            try {
                byte[] r = DellVoice.request("GET", ctx, "/bins", "application/json", null, 15000);
                String json = new String(r, "UTF-8");
                JSONObject o = new JSONObject(json);
                prefs().edit().putString("json", json).commit();
                status = "ok, " + (o.optJSONArray("next") == null ? 0 : o.optJSONArray("next").length()) + " collections";
                sink.push(json);
            } catch (DellVoice.HttpFail e) {
                if (e.code == 404) { status = "not set up on the Dell"; prefs().edit().remove("json").commit(); sink.push("{\"off\":true}"); }
                else status = "Dell said " + e.code + ": " + e.getMessage();
            } catch (Throwable e) { status = "Dell not reachable"; Log.w(TAG, "bins: " + e); }
            finally { busy = false; }
        } }, "bins");
        t.setDaemon(true); t.start();
    }
}

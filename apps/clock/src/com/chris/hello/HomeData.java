package com.chris.hello;

import android.content.Context;
import android.content.SharedPreferences;
import android.content.pm.PackageInfo;
import android.net.wifi.WifiInfo;
import android.net.wifi.WifiManager;
import android.os.Environment;
import android.os.StatFs;
import android.os.SystemClock;
import android.util.Log;

import org.json.JSONObject;

/**
 * Media and Status pages. The Dell does all the work (tools/voice: media.py reads Sonarr, Radarr, qBittorrent and Plex; status.py reads Home Assistant
 * and the Dell itself) and serves GET /home/media and GET /home/status; the clock only asks, over the home network with the voice service's address
 * and token, keeps the last good answer and pushes it to the page. No key, address, entity or title is stored in the app but those cached answers.
 * Also sends the clock's own health to the Dell (POST /home/clock, see HomeHealth) so the Status page can show it. When the Dell answers 404 the
 * pages are simply off.
 */
final class HomeData {
    private static final String TAG = "ClockHome";
    interface Sink { void push(String json); }

    private final Context ctx;
    private final Sink media, status;
    private volatile boolean busyMedia, busyStatus, busyCheck, busyHealth;
    private volatile long lastMedia, lastStatus;
    private volatile String note = "not tried", healthNote = "not sent";

    HomeData(Context ctx, Sink media, Sink status) { this.ctx = ctx; this.media = media; this.status = status; }

    private SharedPreferences prefs() { return ctx.getSharedPreferences("home", Context.MODE_PRIVATE); }
    String cachedMedia() { return prefs().getString("media", ""); }
    String cachedStatus() { return prefs().getString("status", ""); }
    String status() { return "HOME " + note + " | health " + healthNote; }

    private boolean configured() {
        if (DellVoice.parseHost(DellVoice.prefs(ctx).getString("url", "")) != null) return true;
        note = "voice service address not set"; return false;
    }

    private void off() { prefs().edit().remove("media").remove("status").commit(); media.push("{\"off\":true}"); status.push("{\"off\":true}"); }

    /** "Are the home pages set up on the Dell?" (cheap: the Dell asks no source). 404 = no pages; otherwise the Dell's {"exists":true,"media":b,"status":b} goes to both pages. */
    void check() {
        if (busyCheck || !configured()) return;
        busyCheck = true;
        Thread t = new Thread(new Runnable() { @Override public void run() {
            try {
                String json = new String(DellVoice.request("GET", ctx, "/home?check=1", "application/json", null, 15000), "UTF-8");
                JSONObject o = new JSONObject(json);
                note = "pages on (media " + (o.optBoolean("media") ? "set up" : "off") + ", status " + (o.optBoolean("status") ? "set up" : "off") + ")";
                if (cachedMedia().length() == 0) media.push(json);
                if (cachedStatus().length() == 0) status.push(json);
            } catch (DellVoice.HttpFail e) {
                if (e.code == 404) { note = "not set up on the Dell"; off(); } else note = "Dell said " + e.code + ": " + e.getMessage();
            } catch (Throwable e) { note = "Dell not reachable"; Log.w(TAG, "home check: " + e); }
            finally { busyCheck = false; }
        } }, "home-check");
        t.setDaemon(true); t.start();
    }

    void refreshMedia(boolean force) { fetch(true, force); }
    void refreshStatus(boolean force) { fetch(false, force); }

    /** Fetches in the background (at most once every 20 s, or 5 s when forced) and pushes the answer to the page. */
    private void fetch(final boolean isMedia, boolean force) {
        long now = System.currentTimeMillis();
        if ((isMedia ? busyMedia : busyStatus) || now - (isMedia ? lastMedia : lastStatus) < (force ? 5000 : 20000) || !configured()) return;
        if (isMedia) { busyMedia = true; lastMedia = now; } else { busyStatus = true; lastStatus = now; }
        final Sink sink = isMedia ? media : status;
        final String name = isMedia ? "media" : "status";
        Thread t = new Thread(new Runnable() { @Override public void run() {
            try {
                String json = new String(DellVoice.request("GET", ctx, "/home/" + name, "application/json", null, 30000), "UTF-8");
                new JSONObject(json);                                            // must be an object, or it is not pushed
                prefs().edit().putString(name, json).commit();
                note = name + " ok";
                sink.push(json);
            } catch (DellVoice.HttpFail e) {
                if (e.code == 404) { note = name + " not set up on the Dell"; prefs().edit().remove(name).commit(); sink.push("{\"off\":true}"); }
                else { note = name + ": Dell said " + e.code; sink.push("{\"down\":true}"); }
            } catch (Throwable e) { note = name + ": Dell not reachable"; Log.w(TAG, name + ": " + e); sink.push("{\"down\":true}"); }
            finally { if (isMedia) busyMedia = false; else busyStatus = false; }
        } }, "home-" + name);
        t.setDaemon(true); t.start();
    }

    /** Tells the Dell how the clock is doing (storage, Wi-Fi, version, last time the updater reported, uptime). Fire and forget. */
    void pushHealth(final long updaterHeardAt) {
        if (busyHealth || !configured()) return;
        busyHealth = true;
        Thread t = new Thread(new Runnable() { @Override public void run() {
            try {
                StatFs fs = new StatFs(Environment.getDataDirectory().getPath());
                long free = fs.getAvailableBytes(), total = fs.getTotalBytes();
                int dbm = 0;
                try {
                    WifiInfo wi = ((WifiManager) ctx.getApplicationContext().getSystemService(Context.WIFI_SERVICE)).getConnectionInfo();
                    if (wi != null) dbm = wi.getRssi();
                } catch (Throwable ignore) {}
                String ver = "";
                try { PackageInfo pi = ctx.getPackageManager().getPackageInfo(ctx.getPackageName(), 0); ver = pi.versionName == null ? "" : pi.versionName; } catch (Throwable ignore) {}
                byte[] body = HomeHealth.payload(free, total, dbm, ver, updaterHeardAt, SystemClock.elapsedRealtime()).getBytes("UTF-8");
                DellVoice.request("POST", ctx, "/home/clock", "application/json", body, 15000);
                healthNote = "sent";
            } catch (DellVoice.HttpFail e) { healthNote = "Dell said " + e.code;
            } catch (Throwable e) { healthNote = "not sent"; Log.w(TAG, "health: " + e); }
            finally { busyHealth = false; }
        } }, "home-health");
        t.setDaemon(true); t.start();
    }
}

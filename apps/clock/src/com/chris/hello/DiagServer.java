package com.chris.hello;

import android.content.Context;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.content.pm.ResolveInfo;
import android.os.SystemClock;
import android.util.Log;

import java.io.OutputStream;
import java.net.InetSocketAddress;
import java.net.ServerSocket;
import java.net.Socket;
import java.text.SimpleDateFormat;
import java.util.ArrayList;
import java.util.Date;
import java.util.LinkedList;
import java.util.List;
import java.util.Locale;

/**
 * Read-only status page for maintenance: `curl http://<clock-ip>:5557/` from the home network, so the clock can be inspected without adb and
 * without the screen (another app can cover our log view). Peers must be on the same /24 as the clock. It shows versions, the updater/adb
 * self-check, a timeline of changes to the adb-related system properties and of our window focus, the home-app candidates, and the speaker log.
 * Needs the diag token (shown in the clock's log view and kept in the app's private prefs): `curl -H "X-Token: <token>" http://<clock-ip>:5557/`.
 * It contains no tokens, Wi-Fi password or Spotify account name (the speaker log filters those).
 */
final class DiagServer {
    private static final String TAG = "DiagServer";
    static final int PORT = 5557;
    private static final int MAX_EVENTS = 300;
    private static final String[] PROPS = {"sys.boot_completed", "init.svc.adbd", "service.adb.tcp.port", "persist.adb.tcp.port",
            "persist.sys.usb.config", "sys.usb.config", "sys.usb.state", "persist.sys.usb.config", "ro.adb.secure"};
    private static final LinkedList<String> EVENTS = new LinkedList<String>();
    private static final SimpleDateFormat HMS = new SimpleDateFormat("HH:mm:ss", Locale.US);
    private static final long BOOT_WALL = System.currentTimeMillis() - SystemClock.elapsedRealtime();

    private volatile ServerSocket listening;
    private volatile boolean stopped;
    private final Context ctx;
    private final Updater updater;
    private final Speaker speaker;

    /** Extra status lines for the page (weather, football, agenda, deck ...), supplied by the activity. */
    interface Extra { String lines(); }
    private Extra extra;
    DiagServer extra(Extra e) { this.extra = e; return this; }

    DiagServer(Context ctx, Updater updater, Speaker speaker) { this.ctx = ctx; this.updater = updater; this.speaker = speaker; }

    /** The access token for the page: made once, kept in the app's private prefs. */
    static String token(Context c) {
        android.content.SharedPreferences p = c.getSharedPreferences("diag", Context.MODE_PRIVATE);
        String t = p.getString("token", "");
        if (t.length() < 16) {
            byte[] r = new byte[12]; new java.security.SecureRandom().nextBytes(r);
            StringBuilder sb = new StringBuilder(); for (byte b : r) sb.append(String.format("%02x", b & 255));
            t = sb.toString(); p.edit().putString("token", t).commit();
        }
        return t;
    }

    /** Closes the listening socket and ends the threads (the Activity is going away). */
    void stop() {
        stopped = true;
        try { ServerSocket s = listening; if (s != null) s.close(); } catch (Exception e) { }
    }

    /** Adds a line to the timeline (thread-safe, bounded). */
    static void event(String s) {
        synchronized (EVENTS) {
            EVENTS.addFirst(HMS.format(new Date()) + " up " + (SystemClock.elapsedRealtime() / 1000) + "s  " + s);
            while (EVENTS.size() > MAX_EVENTS) EVENTS.removeLast();
        }
    }

    private static String prop(String k) {
        try {
            Class<?> c = Class.forName("android.os.SystemProperties");
            String v = (String) c.getMethod("get", String.class, String.class).invoke(null, k, "-");
            return v == null || v.length() == 0 ? "(empty)" : v;
        } catch (Throwable t) { return "?"; }
    }

    void start() {
        Thread sampler = new Thread(new Runnable() { @Override public void run() {
            java.util.HashMap<String, String> last = new java.util.HashMap<String, String>();
            event("diag server started (device booted " + new SimpleDateFormat("yyyy-MM-dd HH:mm:ss", Locale.US).format(new Date(BOOT_WALL)) + ")");
            while (!stopped) {
                for (String k : PROPS) {
                    String v = prop(k), old = last.get(k);
                    if (old == null) event("prop " + k + " = " + v);
                    else if (!old.equals(v)) event("prop " + k + ": " + old + " -> " + v);
                    last.put(k, v);
                }
                try { Thread.sleep(5000); } catch (InterruptedException e) { return; }
            }
        } }, "diag-sampler");
        sampler.setDaemon(true);
        sampler.start();
        Thread server = new Thread(new Runnable() { @Override public void run() { serve(); } }, "diag-server");
        server.setDaemon(true);
        server.start();
    }

    private void serve() {
        while (!stopped) {
            ServerSocket ss = null;
            try {
                ss = new ServerSocket();
                ss.setReuseAddress(true);
                ss.bind(new InetSocketAddress(PORT));
                listening = ss;
                while (!stopped) {
                    Socket c = ss.accept();
                    try {
                        if (!Net.allowedPeer(c.getInetAddress())) { c.close(); continue; }
                        c.setSoTimeout(2000);
                        byte[] drain = new byte[2048]; int got = 0;
                        try { got = c.getInputStream().read(drain); } catch (Exception e) { }
                        boolean ok = Net.requestHasToken(new String(drain, 0, Math.max(0, got), "UTF-8"), token(ctx));
                        byte[] body = (ok ? page() : "401: send the diag token as an X-Token header (shown in the clock's log view)\n").getBytes("UTF-8");
                        OutputStream o = c.getOutputStream();
                        o.write(("HTTP/1.0 " + (ok ? "200 OK" : "401 Unauthorized") + "\r\nContent-Type: text/plain; charset=utf-8\r\nContent-Length: " + body.length + "\r\nConnection: close\r\n\r\n").getBytes("UTF-8"));
                        o.write(body);
                        o.flush();
                    } catch (Throwable e) { Log.w(TAG, "request: " + e); }
                    finally { try { c.close(); } catch (Exception e) { } }
                }
            } catch (Throwable e) {
                Log.w(TAG, "serve: " + e);
            } finally { try { if (ss != null) ss.close(); } catch (Exception e) { } }
            try { Thread.sleep(5000); } catch (InterruptedException e) { return; }
        }
    }

    private String page() {
        StringBuilder sb = new StringBuilder();
        sb.append("clock diag ").append(new SimpleDateFormat("yyyy-MM-dd HH:mm:ss", Locale.US).format(new Date()))
          .append("  uptime ").append(SystemClock.elapsedRealtime() / 1000).append("s\n");
        int free = Net.dataFreePercent();
        sb.append("/data free: ").append(free < 0 ? "unknown" : free + "%").append(free >= 0 && free < Friendly.LOW_STORAGE_PERCENT ? "  <-- LOW (crash dumps? see OPERATIONS.md)" : "").append("\n\n");
        sb.append(updater.status()).append('\n').append(updater.diag()).append("\n\n");
        try { if (extra != null) sb.append(extra.lines()).append("\n"); } catch (Throwable e) { sb.append("extra: ").append(e).append('\n'); }
        try { for (String l : updater.diagSystem()) sb.append(l).append('\n'); } catch (Throwable e) { sb.append("diagSystem: ").append(e).append('\n'); }
        sb.append("\nHOME candidates: ");
        try {
            PackageManager pm = ctx.getPackageManager();
            Intent home = new Intent(Intent.ACTION_MAIN).addCategory(Intent.CATEGORY_HOME);
            for (ResolveInfo ri : pm.queryIntentActivities(home, 0)) sb.append(ri.activityInfo.packageName).append('/').append(ri.activityInfo.name).append(" (prio ").append(ri.priority).append(") ");
            ResolveInfo cur = pm.resolveActivity(home, 0);
            sb.append("\nresolved HOME now: ").append(cur == null ? "none" : cur.activityInfo.packageName + "/" + cur.activityInfo.name);
        } catch (Throwable e) { sb.append(e); }
        sb.append("\n\n== timeline (newest first) ==\n");
        synchronized (EVENTS) { for (String e : EVENTS) sb.append(e).append('\n'); }
        sb.append("\n== speaker log ==\n");
        sb.append(speaker == null ? "(speaker not configured)" : speaker.status() + "\n" + speaker.logText());
        return sb.toString();
    }
}

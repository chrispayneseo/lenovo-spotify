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
 * It contains no tokens or Wi-Fi password (the speaker log filters those), but it does show your Spotify user name: LAN only.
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

    private final Context ctx;
    private final Updater updater;
    private final Speaker speaker;

    /** Extra status lines for the page (weather, football, agenda, deck ...), supplied by the activity. */
    interface Extra { String lines(); }
    private Extra extra;
    DiagServer extra(Extra e) { this.extra = e; return this; }

    DiagServer(Context ctx, Updater updater, Speaker speaker) { this.ctx = ctx; this.updater = updater; this.speaker = speaker; }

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
            while (true) {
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
        while (true) {
            ServerSocket ss = null;
            try {
                ss = new ServerSocket();
                ss.setReuseAddress(true);
                ss.bind(new InetSocketAddress(PORT));
                while (true) {
                    Socket c = ss.accept();
                    try {
                        if (!Net.allowedPeer(c.getInetAddress())) { c.close(); continue; }
                        c.setSoTimeout(2000);
                        byte[] drain = new byte[1024];
                        try { c.getInputStream().read(drain); } catch (Exception e) { }    // the request itself is ignored
                        byte[] body = page().getBytes("UTF-8");
                        OutputStream o = c.getOutputStream();
                        o.write(("HTTP/1.0 200 OK\r\nContent-Type: text/plain; charset=utf-8\r\nContent-Length: " + body.length + "\r\nConnection: close\r\n\r\n").getBytes("UTF-8"));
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
          .append("  uptime ").append(SystemClock.elapsedRealtime() / 1000).append("s\n\n");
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

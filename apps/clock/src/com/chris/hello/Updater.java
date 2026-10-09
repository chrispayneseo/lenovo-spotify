package com.chris.hello;

import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.content.IntentFilter;
import android.content.SharedPreferences;
import android.content.pm.ApplicationInfo;
import android.util.Log;

import org.json.JSONObject;

/**
 * Client of the separate privileged updater app (com.chris.updater, /system/priv-app, apps/updater). The clock app itself holds no
 * install privilege: Android drops a privileged app's rights once a /data update of it exists and the device reboots, so the
 * part that installs updates lives in a package that is never updated. This class only
 *  - asks the updater to check now (checkSoon) and shows its status (status),
 *  - stores the signed speech-model hint the updater passes along,
 *  - reports health: markGood after the page has been up for a while, and a rollback request after 4 unhealthy starts.
 * Talking to the updater needs the signature permission com.chris.updater.CONTROL (same signing key).
 */
final class Updater {
    private static final String TAG = "ClockUpdater";
    private static final String UPDATER = "com.chris.updater";
    private static final String CONTROL = "com.chris.updater.CONTROL";

    private final Context ctx;
    private volatile String status = "waiting for the updater";
    private volatile boolean heard;
    private BroadcastReceiver statusReceiver;

    Updater(Context ctx, JSONObject unusedConfig) { this.ctx = ctx; }


    private boolean updaterInstalled() {
        try { ctx.getPackageManager().getPackageInfo(UPDATER, 0); return true; } catch (Exception e) { return false; }
    }

    private static String prop(String k) {
        try {
            Class<?> c = Class.forName("android.os.SystemProperties");
            String v = (String) c.getMethod("get", String.class, String.class).invoke(null, k, "-");
            return v == null || v.length() == 0 ? "(empty)" : v;
        } catch (Throwable t) { return "?"; }
    }

    private static boolean privateFlagsHasPriv(ApplicationInfo ai) {
        try {
            java.lang.reflect.Field f = ApplicationInfo.class.getDeclaredField("privateFlags");
            f.setAccessible(true);
            return (f.getInt(ai) & (1 << 3)) != 0;
        } catch (Throwable t) { return false; }
    }

    private static String yn(boolean b) { return b ? "yes" : "NO"; }

    /** What this app can see about the updater package and about ADB, one line each. Blocking (a socket probe): call off the main thread. */
    java.util.List<String> diagSystem() {
        java.util.List<String> out = new java.util.ArrayList<String>();
        android.content.pm.PackageManager pm = ctx.getPackageManager();
        StringBuilder a = new StringBuilder("sysdiag updater: ");
        try {
            android.content.pm.PackageInfo pi = pm.getPackageInfo(UPDATER, 0);
            a.append("v").append(pi.versionCode).append(" src=").append(pi.applicationInfo.sourceDir)
             .append(" privileged=").append(yn(privateFlagsHasPriv(pi.applicationInfo)))
             .append(" holdsCONTROL=").append(yn(pm.checkPermission(CONTROL, UPDATER) == android.content.pm.PackageManager.PERMISSION_GRANTED))
             .append(" holdsINSTALL=").append(yn(pm.checkPermission("android.permission.INSTALL_PACKAGES", UPDATER) == android.content.pm.PackageManager.PERMISSION_GRANTED))
             .append(" holdsDELETE=").append(yn(pm.checkPermission("android.permission.DELETE_PACKAGES", UPDATER) == android.content.pm.PackageManager.PERMISSION_GRANTED));
        } catch (Exception e) { a.append("NOT INSTALLED (").append(e.getClass().getSimpleName()).append(")"); }
        a.append(" | clock holdsCONTROL=").append(yn(ctx.checkSelfPermission(CONTROL) == android.content.pm.PackageManager.PERMISSION_GRANTED));
        out.add(a.toString());
        StringBuilder b = new StringBuilder("sysdiag adb: ");
        String[] keys = {"service.adb.tcp.port", "persist.adb.tcp.port", "init.svc.adbd", "persist.sys.usb.config", "sys.usb.config", "sys.usb.state", "ro.adb.secure", "ro.debuggable", "sys.boot_completed"};
        for (String k : keys) b.append(k.replace("persist.", "p.").replace("service.", "s.")).append('=').append(prop(k)).append(' ');
        out.add(b.toString());
        java.io.File rc = new java.io.File("/system/etc/init/clock-adb.rc"), keysf = new java.io.File("/adb_keys");
        StringBuilder c = new StringBuilder("sysdiag files: clock-adb.rc exists=").append(yn(rc.exists()))
                .append(" /adb_keys exists=").append(yn(keysf.exists())).append(" readable=").append(yn(keysf.canRead())).append(" size=").append(keysf.length())
                .append(" updater.apk exists=").append(yn(new java.io.File("/system/priv-app/ClockUpdater/ClockUpdater.apk").exists()));
        try {
            java.net.Socket sk = new java.net.Socket();
            sk.connect(new java.net.InetSocketAddress("127.0.0.1", 5555), 700);
            sk.close();
            c.append(" | something ANSWERS on 127.0.0.1:5555");
        } catch (Exception e) { c.append(" | nothing on 127.0.0.1:5555 (").append(e.getClass().getSimpleName()).append(")"); }
        out.add(c.toString());
        // adbd on the clock's own network addresses (is it bound to loopback only?) and the relay's state
        StringBuilder d = new StringBuilder("sysdiag net: ");
        for (byte[] ip : Net.localIpv4()) {
            String addr = (ip[0] & 255) + "." + (ip[1] & 255) + "." + (ip[2] & 255) + "." + (ip[3] & 255);
            d.append(addr).append(":5555 ");
            try { java.net.Socket sk = new java.net.Socket(); sk.connect(new java.net.InetSocketAddress(addr, 5555), 700); sk.close(); d.append("ANSWERS "); }
            catch (Exception e) { d.append("refused(").append(e.getClass().getSimpleName()).append(") "); }
        }
        out.add(d.toString());
        return out;
    }

    boolean enabled() { return true; }

    String status() {
        return "UPDATE [updater " + (heard ? "OK" : updaterInstalled() ? "installed, silent" : "NOT INSTALLED") + ", v" + versionCode(ctx) + (isUpdatedSystemApp(ctx) ? " data-update" : " system-copy") + "] " + status;
    }

    /** One-line facts for the log view. */
    String diag() {
        StringBuilder sb = new StringBuilder("update diag: ");
        try {
            sb.append("updater=").append(ctx.getPackageManager().getPackageInfo(UPDATER, 0).versionCode);
        } catch (Exception e) { sb.append("updater=NOT INSTALLED"); }
        try {
            ApplicationInfo ai = ctx.getApplicationInfo();
            sb.append(" src=").append(ai.sourceDir).append(" RECORD_AUDIO=")
              .append(ctx.checkSelfPermission("android.permission.RECORD_AUDIO") == android.content.pm.PackageManager.PERMISSION_GRANTED ? "yes" : "NO");
        } catch (Throwable e) { sb.append(e); }
        return sb.toString();
    }

    /** Voice-model hints are only trusted from this repository (the status broadcast cannot be sender-checked, see start()). */
    private static final String HINT_PREFIX = "https://github.com/chrispayneseo/spotify-lonovo/";

    void start() {
        try {
            // No broadcastPermission here on purpose: the updater app DEFINES com.chris.updater.CONTROL but (in the system image built on 2026-10-06)
            // did not request it, so it does not hold it, and a receiver that demands the permission from the sender would drop every reply.
            // The updater's own protection (its receiver requires CONTROL from the sender) still keeps other apps from commanding it.
            statusReceiver = new BroadcastReceiver() {
                @Override public void onReceive(Context c, Intent i) {
                    heard = true;
                    String s = i.getStringExtra("status");
                    if (s != null) status = s.length() > 200 ? s.substring(0, 200) : s;
                    String url = i.getStringExtra("voiceUrl"), sha = i.getStringExtra("voiceSha");
                    if (url != null && url.startsWith(HINT_PREFIX) && sha != null && sha.matches("[0-9a-fA-F]{64}"))
                        ctx.getSharedPreferences("voice", Context.MODE_PRIVATE).edit().putString("model_url", url).putString("model_sha", sha).apply();
                }
            };
            ctx.registerReceiver(statusReceiver, new IntentFilter("com.chris.hello.UPDATER_STATUS"));
        } catch (Exception e) { Log.w(TAG, "receiver: " + e); }
        send("com.chris.updater.STATUS", -1);
    }

    /** Unregisters the status receiver (the Activity is going away). */
    void stop() {
        try { if (statusReceiver != null) ctx.unregisterReceiver(statusReceiver); } catch (Exception e) { }
        statusReceiver = null;
    }

    void checkSoon() { status = "asking the updater"; send("com.chris.updater.CHECK", -1); }

    private static void send(Context c, String action, int vc) {
        try {
            Intent i = new Intent(action).setPackage(UPDATER);
            if (vc >= 0) i.putExtra("vc", vc);
            // No receiverPermission: the updater does not hold CONTROL (see start()), so the system would not deliver the broadcast to it.
            // Protection comes from the updater's manifest: its ControlReceiver requires the sender to hold CONTROL, which only this app does.
            c.sendBroadcast(i);
        } catch (Exception e) { Log.w(TAG, "send " + action + ": " + e); }
    }
    private void send(String action, int vc) { send(ctx, action, vc); }

    // ------------------------------------------------------------------ health (rollback of bad updates)

    private static SharedPreferences p(Context c) { return c.getSharedPreferences("updater", Context.MODE_PRIVATE); }

    static int versionCode(Context c) {
        try { return c.getPackageManager().getPackageInfo(c.getPackageName(), 0).versionCode; } catch (Exception e) { return -1; }
    }

    static boolean isUpdatedSystemApp(Context c) {
        try { return (c.getApplicationInfo().flags & ApplicationInfo.FLAG_UPDATED_SYSTEM_APP) != 0; } catch (Exception e) { return false; }
    }

    /** Call first thing in onCreate. Returns true if it asked the updater for a rollback (the process will be replaced). */
    static boolean noteStart(Context c) {
        SharedPreferences sp = p(c);
        int vc = versionCode(c);
        int lastVc = sp.getInt("last_vc", -1);
        int boots = lastVc == vc ? sp.getInt("boots", 0) + 1 : 1;          // a new version starts counting afresh
        sp.edit().putInt("last_vc", vc).putInt("boots", boots).commit();
        if (boots >= 4 && isUpdatedSystemApp(c)) {
            Log.w(TAG, "version " + vc + " never became healthy in " + boots + " starts: asking the updater to roll back");
            sp.edit().putInt("boots", 0).commit();
            send(c, "com.chris.updater.ROLLBACK", vc);
            return true;
        }
        return false;
    }

    /** Call once the app has been up and healthy for a while (page heartbeat OK). */
    static void markGood(Context c) {
        p(c).edit().putInt("boots", 0).putInt("good_vc", versionCode(c)).commit();
        send(c, "com.chris.updater.HEALTHY", versionCode(c));
    }
}

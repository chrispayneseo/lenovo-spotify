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

    Updater(Context ctx, JSONObject unusedConfig) { this.ctx = ctx; }

    boolean enabled() { return true; }

    String status() {
        return "UPDATE [updater " + (heard ? "OK" : "NOT HEARD") + ", v" + versionCode(ctx) + (isUpdatedSystemApp(ctx) ? " data-update" : " system-copy") + "] " + status;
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

    void start() {
        try {
            ctx.registerReceiver(new BroadcastReceiver() {
                @Override public void onReceive(Context c, Intent i) {
                    heard = true;
                    String s = i.getStringExtra("status");
                    if (s != null) status = s;
                    String url = i.getStringExtra("voiceUrl"), sha = i.getStringExtra("voiceSha");
                    if (url != null && url.length() > 0 && sha != null && sha.length() > 0)
                        ctx.getSharedPreferences("voice", Context.MODE_PRIVATE).edit().putString("model_url", url).putString("model_sha", sha).apply();
                }
            }, new IntentFilter("com.chris.hello.UPDATER_STATUS"), CONTROL, null);
        } catch (Exception e) { Log.w(TAG, "receiver: " + e); }
        send("com.chris.updater.STATUS", -1);
    }

    void checkSoon() { status = "asking the updater"; send("com.chris.updater.CHECK", -1); }

    private static void send(Context c, String action, int vc) {
        try {
            Intent i = new Intent(action).setPackage(UPDATER);
            if (vc >= 0) i.putExtra("vc", vc);
            c.sendBroadcast(i, CONTROL);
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

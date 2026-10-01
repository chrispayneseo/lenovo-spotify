package com.chris.hello;

import android.app.PendingIntent;
import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.content.IntentFilter;
import android.content.SharedPreferences;
import android.content.pm.ApplicationInfo;
import android.content.pm.PackageInstaller;
import android.util.Log;

import org.json.JSONObject;

import java.io.File;
import java.io.FileOutputStream;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.util.concurrent.Executors;
import java.util.concurrent.ScheduledExecutorService;
import java.util.concurrent.TimeUnit;

/**
 * Self-update over Wi-Fi. Every few hours: fetch manifest.json + manifest.sig from the configured base URL, check the RSA
 * SHA-256 signature against the public key bundled in assets/update_pub.der, and if the manifest names a higher
 * versionCode: download the APK, check its SHA-256, and install it through PackageInstaller (silent when the app is
 * privileged, see scripts/stage_system_priv.sh). A health marker protects against bad updates: if the updated app does not
 * stay up for 90 s on 4 consecutive starts, the update is uninstalled again (the system copy takes over) and that
 * version is blocked.
 */
final class Updater {
    private static final String TAG = "ClockUpdater";
    private static final String ACTION = "com.chris.hello.INSTALL_RESULT";
    private static final long MAX_APK = 60L * 1024 * 1024;

    private final Context ctx;
    private final String baseUrl;
    private final byte[] pub;
    private final ScheduledExecutorService ex = Executors.newSingleThreadScheduledExecutor();
    private volatile String status = "idle";
    private volatile boolean busy;

    Updater(Context ctx, JSONObject cfg) {
        this.ctx = ctx;
        String u = cfg == null ? "" : cfg.optString("baseUrl", "");
        this.baseUrl = u.endsWith("/") ? u.substring(0, u.length() - 1) : u;
        byte[] k = null;
        try {
            InputStream in = ctx.getAssets().open("update_pub.der");
            java.io.ByteArrayOutputStream o = new java.io.ByteArrayOutputStream();
            byte[] b = new byte[4096]; int n;
            while ((n = in.read(b)) > 0) o.write(b, 0, n);
            in.close();
            k = o.toByteArray();
        } catch (Exception e) { /* no key: updater stays off */ }
        this.pub = k;
        if (baseUrl.length() == 0) status = "off: no update URL in config";
        else if (pub == null) status = "off: no update key in the app";
    }

    String status() {
        boolean priv = ctx.checkSelfPermission("android.permission.INSTALL_PACKAGES") == android.content.pm.PackageManager.PERMISSION_GRANTED;
        return "UPDATE [" + (priv ? "priv OK" : "priv MISSING") + ", v" + versionCode(ctx) + (isUpdatedSystemApp(ctx) ? " data-update" : " system-copy") + "] " + status;
    }

    /** One-line facts about the app's privilege state, for the log view. */
    String diag() {
        StringBuilder sb = new StringBuilder("privilege diag: ");
        try {
            android.content.pm.PackageManager pm = ctx.getPackageManager();
            String[] perms = {"android.permission.INSTALL_PACKAGES", "android.permission.DELETE_PACKAGES", "android.permission.RECORD_AUDIO"};
            for (String s : perms) sb.append(s.substring(s.lastIndexOf('.') + 1)).append('=').append(ctx.checkSelfPermission(s) == android.content.pm.PackageManager.PERMISSION_GRANTED ? "yes" : "NO").append(' ');
            ApplicationInfo ai = ctx.getApplicationInfo();
            sb.append("flags=0x").append(Integer.toHexString(ai.flags)).append(" privFlag=").append(privateFlagsHasPriv(ai) ? "yes" : "no")   // hidden ApplicationInfo.privateFlags & PRIVATE_FLAG_PRIVILEGED (1<<3)
              .append(" src=").append(ai.sourceDir).append(" installer=").append(pm.getInstallerPackageName(ctx.getPackageName()));
        } catch (Throwable e) { sb.append(e); }
        return sb.toString();
    }

    boolean enabled() { return baseUrl.length() > 0 && pub != null; }

    void start() {
        if (!enabled()) return;
        try {
            ctx.registerReceiver(new BroadcastReceiver() {
                @Override public void onReceive(Context c, Intent i) {
                    int st = i.getIntExtra(PackageInstaller.EXTRA_STATUS, -999);
                    String msg = i.getStringExtra(PackageInstaller.EXTRA_STATUS_MESSAGE);
                    if (st == PackageInstaller.STATUS_PENDING_USER_ACTION) status = "install needs user confirmation (app is not privileged)";
                    else if (st == PackageInstaller.STATUS_SUCCESS) status = "installed, restarting";
                    else status = "install failed " + st + " " + msg;
                    Log.i(TAG, "install result " + st + " " + msg);
                }
            }, new IntentFilter(ACTION));
        } catch (Exception e) { Log.w(TAG, "receiver: " + e); }
        ex.scheduleWithFixedDelay(new Runnable() { @Override public void run() { checkNow(); } }, 120, 6 * 3600, TimeUnit.SECONDS);
    }

    void checkSoon() { ex.execute(new Runnable() { @Override public void run() { checkNow(); } }); }

    // ------------------------------------------------------------------ health marker (rollback of bad updates)

    private static SharedPreferences p(Context c) { return c.getSharedPreferences("updater", Context.MODE_PRIVATE); }

    private static boolean privateFlagsHasPriv(android.content.pm.ApplicationInfo ai) {
        try {
            java.lang.reflect.Field f = android.content.pm.ApplicationInfo.class.getDeclaredField("privateFlags");
            f.setAccessible(true);
            return (f.getInt(ai) & (1 << 3)) != 0;
        } catch (Throwable t) { return false; }
    }

    static int versionCode(Context c) {
        try { return c.getPackageManager().getPackageInfo(c.getPackageName(), 0).versionCode; } catch (Exception e) { return -1; }
    }

    private static boolean isUpdatedSystemApp(Context c) {
        try { return (c.getApplicationInfo().flags & ApplicationInfo.FLAG_UPDATED_SYSTEM_APP) != 0; } catch (Exception e) { return false; }
    }

    /** Call first thing in onCreate. Returns true if it just triggered a rollback (the process will be killed). */
    static boolean noteStart(Context c) {
        SharedPreferences sp = p(c);
        int vc = versionCode(c);
        int lastVc = sp.getInt("last_vc", -1);
        int boots = lastVc == vc ? sp.getInt("boots", 0) + 1 : 1;          // a new version starts counting afresh
        sp.edit().putInt("last_vc", vc).putInt("boots", boots).commit();
        if (boots >= 4 && isUpdatedSystemApp(c)) {
            Log.w(TAG, "version " + vc + " never became healthy in " + boots + " starts: rolling back");
            sp.edit().putInt("blocked_vc", Math.max(vc, sp.getInt("blocked_vc", 0))).putInt("boots", 0).commit();
            try {
                Intent i = new Intent(ACTION).setPackage(c.getPackageName());
                PendingIntent pi = PendingIntent.getBroadcast(c, 77, i, PendingIntent.FLAG_UPDATE_CURRENT);
                c.getPackageManager().getPackageInstaller().uninstall(c.getPackageName(), pi.getIntentSender());
                return true;
            } catch (Exception e) { Log.w(TAG, "rollback failed: " + e); }
        }
        return false;
    }

    /** Call once the app has been up and healthy for a while (page heartbeat OK). */
    static void markGood(Context c) { p(c).edit().putInt("boots", 0).putInt("good_vc", versionCode(c)).commit(); }

    // ------------------------------------------------------------------ check / download / install

    private synchronized void checkNow() {
        if (busy || !enabled()) return;
        busy = true;
        try {
            status = "checking";
            Spotify.Resp m = Spotify.http("GET", baseUrl + "/manifest.json", null, null, null);
            Spotify.Resp s = Spotify.http("GET", baseUrl + "/manifest.sig", null, null, null);
            if (m.code != 200 || s.code != 200) { status = "no manifest (HTTP " + m.code + "/" + s.code + ")"; return; }
            if (!UpdateVerify.verify(m.raw, UpdateVerify.b64(s.body), pub)) { status = "REJECTED: bad signature"; return; }
            JSONObject j = new JSONObject(m.body);
            JSONObject vm = j.optJSONObject("voice");            // signed hint: where the speech model lives and its SHA-256
            if (vm != null && vm.optString("modelUrl").length() > 0 && vm.optString("modelSha256").length() > 0) {
                ctx.getSharedPreferences("voice", Context.MODE_PRIVATE).edit()
                        .putString("model_url", vm.optString("modelUrl")).putString("model_sha", vm.optString("modelSha256")).apply();
            }
            int have = versionCode(ctx), want = j.getInt("versionCode");
            int blocked = p(ctx).getInt("blocked_vc", 0);
            if (want <= have) { status = "up to date"; return; }
            if (want <= blocked) { status = "v" + want + " is blocked (it failed before)"; return; }
            if (j.optInt("minVersionCode", 0) > have) { status = "v" + want + " needs v" + j.optInt("minVersionCode") + " first"; return; }
            String url = j.getString("apkUrl");
            if (!url.startsWith("http")) url = baseUrl + "/" + url;
            status = "downloading v" + want;
            File apk = new File(ctx.getCacheDir(), "update.apk");
            download(url, apk);
            String sha = UpdateVerify.sha256Hex(apk);
            if (!sha.equalsIgnoreCase(j.getString("apkSha256"))) { apk.delete(); status = "REJECTED: apk hash mismatch"; return; }
            status = "installing v" + want;
            install(apk);
        } catch (Throwable e) {
            status = "error " + e;
            Log.w(TAG, "update: " + e);
        } finally { busy = false; }
    }

    private void download(String url, File dst) throws Exception {
        HttpURLConnection c = (HttpURLConnection) new URL(url).openConnection();
        c.setConnectTimeout(10000); c.setReadTimeout(30000);
        if (c.getResponseCode() != 200) throw new Exception("download HTTP " + c.getResponseCode());
        InputStream in = c.getInputStream();
        OutputStream out = new FileOutputStream(dst);
        byte[] b = new byte[65536]; int n; long total = 0;
        while ((n = in.read(b)) > 0) {
            total += n;
            if (total > MAX_APK) { out.close(); in.close(); dst.delete(); throw new Exception("apk too large"); }
            out.write(b, 0, n);
        }
        out.close(); in.close(); c.disconnect();
    }

    private void install(File apk) throws Exception {
        PackageInstaller pi = ctx.getPackageManager().getPackageInstaller();
        PackageInstaller.SessionParams sp = new PackageInstaller.SessionParams(PackageInstaller.SessionParams.MODE_FULL_INSTALL);
        sp.setAppPackageName(ctx.getPackageName());
        int id = pi.createSession(sp);
        PackageInstaller.Session s = pi.openSession(id);
        try {
            OutputStream out = s.openWrite("clock.apk", 0, apk.length());
            InputStream in = new java.io.FileInputStream(apk);
            byte[] b = new byte[65536]; int n;
            while ((n = in.read(b)) > 0) out.write(b, 0, n);
            in.close();
            s.fsync(out);
            out.close();
            Intent i = new Intent(ACTION).setPackage(ctx.getPackageName());
            PendingIntent pend = PendingIntent.getBroadcast(ctx, id, i, PendingIntent.FLAG_UPDATE_CURRENT);
            s.commit(pend.getIntentSender());
        } finally { s.close(); }
    }
}

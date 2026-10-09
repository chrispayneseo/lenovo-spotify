package com.chris.updater;

import android.app.PendingIntent;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.content.pm.PackageInstaller;
import android.util.Log;

import org.json.JSONObject;

import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.FileOutputStream;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;

/**
 * The whole update procedure. Fetch <base>/manifest.json + manifest.sig, verify the RSA SHA-256 signature against
 * assets/update_pub.der, and if the manifest names a higher versionCode than the installed clock app: download the APK, verify
 * its SHA-256 and install it silently for com.chris.hello (this app is privileged and is never updated itself, so that
 * privilege cannot be lost). A rollback uninstalls the clock app's update (the copy in /system takes over) and blocks that version.
 */
final class UpdateWork {
    static final String TAG = "ClockUpdater";
    static final String CLOCK = "com.chris.hello";
    static final String RESULT_ACTION = "com.chris.updater.INSTALL_RESULT";
    static final String CONTROL_PERM = "com.chris.updater.CONTROL";
    private static final long MAX_APK = 60L * 1024 * 1024;
    private static final long HEALTH_WAIT_MS = 15L * 60 * 1000;
    private static final String UA = "ClockUpdater/1.0";

    private UpdateWork() { }

    static SharedPreferences p(Context c) { return c.getSharedPreferences("u", Context.MODE_PRIVATE); }

    static void setStatus(Context c, String s) {
        p(c).edit().putString("status", s).commit();
        Log.i(TAG, s);
        publish(c);
    }

    /** Tell the clock app where things stand (plus the signed speech-model hint). Only holders of the signature permission get it. */
    static void publish(Context c) {
        SharedPreferences sp = p(c);
        Intent i = new Intent("com.chris.hello.UPDATER_STATUS").setPackage(CLOCK);
        i.putExtra("status", sp.getString("status", "idle"));
        i.putExtra("updaterVersion", 1);
        i.putExtra("voiceUrl", sp.getString("voice_url", ""));
        i.putExtra("voiceSha", sp.getString("voice_sha", ""));
        i.putExtra("blockedVc", sp.getInt("blocked_vc", 0));
        i.putExtra("goodVc", sp.getInt("good_vc", 0));
        try { c.sendBroadcast(i, CONTROL_PERM); } catch (Exception e) { Log.w(TAG, "publish: " + e); }
    }

    static int clockVersion(Context c) {
        try { return c.getPackageManager().getPackageInfo(CLOCK, 0).versionCode; } catch (Exception e) { return -1; }
    }

    private static byte[] asset(Context c, String name) {
        try {
            InputStream in = c.getAssets().open(name);
            ByteArrayOutputStream o = new ByteArrayOutputStream();
            byte[] b = new byte[4096]; int n;
            while ((n = in.read(b)) > 0) o.write(b, 0, n);
            in.close();
            return o.toByteArray();
        } catch (Exception e) { return null; }
    }

    private static final class Resp { int code; byte[] raw; }

    private static Resp get(String url) throws Exception {
        HttpURLConnection c = (HttpURLConnection) new URL(url).openConnection();
        c.setConnectTimeout(10000); c.setReadTimeout(20000);
        c.setRequestProperty("User-Agent", UA);
        c.setRequestProperty("Cache-Control", "no-cache");     // raw.githubusercontent.com otherwise serves a copy that is up to 5 minutes old
        Resp r = new Resp();
        r.code = c.getResponseCode();
        InputStream in = r.code == 200 ? c.getInputStream() : c.getErrorStream();
        ByteArrayOutputStream o = new ByteArrayOutputStream();
        if (in != null) { byte[] b = new byte[8192]; int n; while ((n = in.read(b)) > 0) o.write(b, 0, n); in.close(); }
        r.raw = o.toByteArray();
        c.disconnect();
        return r;
    }


    /** One full check; blocks (call from a background thread). */
    static void check(Context c) {
        synchronized (UpdateWork.class) {
            try {
                checkLocked(c);
            } catch (Throwable e) {
                setStatus(c, "error " + e);
            }
        }
    }

    private static void checkLocked(Context c) throws Exception {
        SharedPreferences sp = p(c);
        String base = new String(asset(c, "update_url") == null ? new byte[0] : asset(c, "update_url"), "UTF-8").trim();
        byte[] pub = asset(c, "update_pub.der");
        if (base.length() == 0) { setStatus(c, "off: no update URL in the updater"); return; }
        if (pub == null) { setStatus(c, "off: no update key in the updater"); return; }
        if (base.endsWith("/")) base = base.substring(0, base.length() - 1);
        int have = clockVersion(c);
        if (have < 0) { setStatus(c, "clock app (" + CLOCK + ") is not installed"); return; }

        // watchdog: an update that never reported healthy (even the app's own 4-start rollback may not run if it hangs)
        int pend = sp.getInt("pending_vc", 0);
        if (pend > 0) {
            if (have == pend && sp.getInt("good_vc", 0) >= pend) sp.edit().remove("pending_vc").commit();
            else if (have == pend && HealthClock.awakeMs(sp.getLong("pending_at", 0), sp.getLong("pending_up", 0), System.currentTimeMillis(),
                    android.os.SystemClock.elapsedRealtime()) > HEALTH_WAIT_MS) {         // powered-on time only: an evening with the clock unplugged does not count
                rollback(c, pend, "v" + pend + " never reported healthy");
                return;
            } else if (have != pend && have > 0) sp.edit().remove("pending_vc").commit();    // another version is running now
        }

        setStatus(c, "checking");
        Resp m = get(base + "/manifest.json");
        Resp s = get(base + "/manifest.sig");
        if (m.code != 200 || s.code != 200) { setStatus(c, "no manifest (HTTP " + m.code + "/" + s.code + ")"); return; }
        if (!UpdateVerify.verify(m.raw, UpdateVerify.b64(new String(s.raw, "UTF-8")), pub)) { setStatus(c, "REJECTED: bad signature"); return; }
        JSONObject j = new JSONObject(new String(m.raw, "UTF-8"));
        JSONObject vm = j.optJSONObject("voice");
        if (vm != null && vm.optString("modelUrl").length() > 0 && vm.optString("modelSha256").length() > 0)
            sp.edit().putString("voice_url", vm.optString("modelUrl")).putString("voice_sha", vm.optString("modelSha256")).commit();
        int want = j.getInt("versionCode");
        if (want <= have) { setStatus(c, "up to date (v" + have + ")"); return; }
        if (want <= sp.getInt("blocked_vc", 0)) { setStatus(c, "v" + want + " is blocked (it failed before)"); return; }
        if (j.optInt("minVersionCode", 0) > have) { setStatus(c, "v" + want + " needs v" + j.optInt("minVersionCode") + " first"); return; }
        String url = j.getString("apkUrl");
        if (!url.startsWith("http")) url = base + "/" + url;
        setStatus(c, "downloading v" + want);
        File apk = new File(c.getCacheDir(), "update.apk");
        download(url, apk);
        String sha = UpdateVerify.sha256Hex(apk);
        if (!sha.equalsIgnoreCase(j.getString("apkSha256"))) { apk.delete(); setStatus(c, "REJECTED: apk hash mismatch"); return; }
        setStatus(c, "installing v" + want);
        sp.edit().putInt("pending_vc", want).putLong("pending_at", System.currentTimeMillis()).putLong("pending_up", android.os.SystemClock.elapsedRealtime()).commit();
        install(c, apk);
    }

    private static void download(String url, File dst) throws Exception {
        HttpURLConnection c = (HttpURLConnection) new URL(url).openConnection();
        c.setConnectTimeout(10000); c.setReadTimeout(30000);
        c.setRequestProperty("User-Agent", UA);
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

    private static PendingIntent resultIntent(Context c, int id) {
        Intent i = new Intent(RESULT_ACTION).setClass(c, InstallResultReceiver.class);
        return PendingIntent.getBroadcast(c, id, i, PendingIntent.FLAG_UPDATE_CURRENT);
    }

    private static void install(Context c, File apk) throws Exception {
        PackageInstaller pi = c.getPackageManager().getPackageInstaller();
        PackageInstaller.SessionParams sp = new PackageInstaller.SessionParams(PackageInstaller.SessionParams.MODE_FULL_INSTALL);
        sp.setAppPackageName(CLOCK);                  // the session can only ever replace the clock app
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
            s.commit(resultIntent(c, id).getIntentSender());
        } finally { s.close(); }
    }

    /** Remove the clock app's update (the /system copy takes over) and block that version. */
    static void rollback(Context c, int vc, String why) {
        SharedPreferences sp = p(c);
        sp.edit().putInt("blocked_vc", Math.max(vc, sp.getInt("blocked_vc", 0))).remove("pending_vc").commit();
        setStatus(c, "rolling back: " + why);
        try {
            c.getPackageManager().getPackageInstaller().uninstall(CLOCK, resultIntent(c, 7777).getIntentSender());
        } catch (Throwable e) { setStatus(c, "rollback failed: " + e); }
    }
}

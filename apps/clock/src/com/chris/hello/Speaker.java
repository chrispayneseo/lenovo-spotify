package com.chris.hello;

import android.content.Context;
import android.content.SharedPreferences;
import android.net.ConnectivityManager;
import android.net.LinkProperties;
import android.net.Network;
import android.media.AudioAttributes;
import android.media.AudioFormat;
import android.media.AudioManager;
import android.media.AudioTrack;
import android.util.Log;

import org.json.JSONObject;

import java.io.BufferedReader;
import java.io.DataInputStream;
import java.io.File;
import java.io.FileOutputStream;
import java.io.InputStream;
import java.io.InputStreamReader;
import java.io.OutputStream;
import java.util.ArrayList;
import java.util.List;

/**
 * Makes the clock a Spotify Connect speaker: runs the bundled librespot (static ARM binary, assets/librespot, built
 * against a syscall-patched musl, see apps/speaker) with the "pipe" backend, reads its raw PCM (S16LE, 44.1 kHz, stereo)
 * from stdout and plays it through AudioTrack. Network access for the binary goes through ConnectProxy (platform DNS).
 * Login uses cached credentials from config.json ("librespot": {"credentials": "<credentials.json text>", "name": "Clock"}).
 */
final class Speaker {
    private static final String TAG = "ClockSpeaker";

    private final Context ctx;
    private final String name;
    private final String credentials;
    private final int initialVolume;
    private volatile boolean running;
    private volatile String status = "off";
    private volatile String lastLog = "";
    private final java.util.LinkedList<String> ring = new java.util.LinkedList<String>();

    void log(String line) {
        synchronized (ring) { ring.add(line.length() > 200 ? line.substring(0, 200) : line); while (ring.size() > 120) ring.removeFirst(); }
    }

    /** Last lines of librespot's output and the proxy's connection log, NEWEST FIRST (shown by the page's log view). */
    String logText() {
        StringBuilder sb = new StringBuilder();
        synchronized (ring) { int n = 0; java.util.Iterator<String> it = ring.descendingIterator(); while (it.hasNext() && n++ < 70) sb.append(it.next()).append('\n'); }
        return sb.toString();
    }
    private Thread supervisor;
    private Process proc;
    private ConnectProxy proxy;

    Speaker(Context ctx, JSONObject cfg) {
        this.ctx = ctx;
        this.name = cfg.optString("name", "Smart Clock");
        this.credentials = cfg.optString("credentials", "");
        this.initialVolume = cfg.optInt("initialVolume", 40);
    }

    boolean configured() { return credentials.length() > 0; }
    boolean isRunning() { return running; }
    String status() { return status + (lastLog.length() > 0 ? " / " + lastLog : ""); }

    synchronized void start() {
        if (running || !configured()) return;
        running = true;
        supervisor = new Thread(new Runnable() { @Override public void run() { supervise(); } }, "speaker-supervisor");
        supervisor.setDaemon(true);
        supervisor.start();
    }

    synchronized void stop() {
        running = false;
        try { if (proc != null) proc.destroy(); } catch (Exception e) { }
        if (proxy != null) proxy.stop();
        if (supervisor != null) supervisor.interrupt();
    }

    // ------------------------------------------------------------------

    private void supervise() {
        long backoff = 3000;
        try {
            proxy = new ConnectProxy(new ConnectProxy.Sink() { @Override public void log(String l) { Speaker.this.log(l); } });
            int port = proxy.start();
            File bin = prepareBinary();
            log("selinux domain: " + readSmall("/proc/self/attr/current") + ", uid " + android.os.Process.myUid() + ", nativeLibDir " + ctx.getApplicationInfo().nativeLibraryDir);
            File cache = prepareCredentials();
            AudioManager am = (AudioManager) ctx.getSystemService(Context.AUDIO_SERVICE);
            try { am.setStreamVolume(AudioManager.STREAM_MUSIC, am.getStreamMaxVolume(AudioManager.STREAM_MUSIC), 0); } catch (Exception e) { }
            while (running) {
                long t0 = System.currentTimeMillis();
                runOnce(bin, cache, port);
                if (!running) break;
                long ran = System.currentTimeMillis() - t0;
                backoff = ran > 60000 ? 3000 : Math.min(60000, backoff * 2);
                status = "restarting in " + (backoff / 1000) + "s";
                try { Thread.sleep(backoff); } catch (InterruptedException e) { break; }
            }
        } catch (Throwable e) {
            status = "FAILED " + e;
            Log.w(TAG, "supervisor: " + e);
        }
        running = false;
    }

    private static String readSmall(String path) {
        try {
            java.io.BufferedReader r = new java.io.BufferedReader(new InputStreamReader(new java.io.FileInputStream(path), "UTF-8"));
            String l = r.readLine(); r.close(); return l == null ? "" : l.replace('\0', ' ').trim();
        } catch (Exception e) { return "?" + e.getClass().getSimpleName(); }
    }

    /** Where we may be able to run the binary from, best first. Android only reliably allows running files from the app's
     *  native-library dir (and from /system); app-private storage and /oem can be refused depending on the app's SELinux domain. */
    private List<File> candidates(File dataCopy) {
        List<File> c = new ArrayList<File>();
        try {
            File nl = new File(ctx.getApplicationInfo().nativeLibraryDir, "liblibrespot.so");
            if (nl.exists()) c.add(nl);
        } catch (Exception e) { }
        c.add(dataCopy);
        c.add(new File("/oem/app/com.chris.hello/librespot"));
        return c;
    }

    private File prepareBinary() throws Exception {
        File bin = new File(ctx.getFilesDir(), "librespot");
        SharedPreferences p = ctx.getSharedPreferences("speaker", Context.MODE_PRIVATE);
        long tag = ctx.getPackageManager().getPackageInfo(ctx.getPackageName(), 0).lastUpdateTime;
        if (!bin.exists() || p.getLong("bin_tag", -1) != tag) {
            InputStream in = null;
            try { in = ctx.getAssets().open("librespot"); } catch (java.io.FileNotFoundException e) { }
            if (in != null) {   // builds that ship librespot only as a native lib have no asset copy
                status = "unpacking";
                OutputStream out = new FileOutputStream(bin);
                byte[] b = new byte[65536]; int n;
                while ((n = in.read(b)) > 0) out.write(b, 0, n);
                out.close(); in.close();
                p.edit().putLong("bin_tag", tag).apply();
            }
        }
        bin.setExecutable(true, false);
        return bin;
    }

    /** Writes the baked credentials into librespot's cache dir (again whenever the baked value changes). */
    private File prepareCredentials() throws Exception {
        File dir = new File(ctx.getFilesDir(), "librespot-cache");
        dir.mkdirs();
        File cred = new File(dir, "credentials.json");
        SharedPreferences p = ctx.getSharedPreferences("speaker", Context.MODE_PRIVATE);
        String tag = Integer.toHexString(credentials.hashCode());
        if (!cred.exists() || !tag.equals(p.getString("cred_tag", ""))) {
            OutputStream out = new FileOutputStream(cred);
            out.write(credentials.getBytes("UTF-8"));
            out.close();
            p.edit().putString("cred_tag", tag).apply();
        }
        return dir;
    }

    /** resolv.conf for the static binary (patched musl reads $RESOLV_CONF): the network's own DNS servers, plus public ones as a fallback. */
    private File writeResolvConf() {
        StringBuilder sb = new StringBuilder();
        try {
            ConnectivityManager cm = (ConnectivityManager) ctx.getSystemService(Context.CONNECTIVITY_SERVICE);
            Network n = cm.getActiveNetwork();
            LinkProperties lp = n == null ? null : cm.getLinkProperties(n);
            if (lp != null) for (java.net.InetAddress a : lp.getDnsServers()) {
                if (a instanceof java.net.Inet4Address) sb.append("nameserver ").append(a.getHostAddress()).append('\n');
            }
        } catch (Throwable e) { log("dns: " + e); }
        sb.append("nameserver 1.1.1.1\nnameserver 8.8.8.8\n");
        File f = new File(ctx.getFilesDir(), "resolv.conf");
        try { OutputStream o = new FileOutputStream(f); o.write(sb.toString().getBytes("UTF-8")); o.close(); } catch (Exception e) { log("resolv.conf: " + e); }
        log("dns: " + sb.toString().replace('\n', ' ').trim());
        return f;
    }

    private volatile float duckLevel = 1f;
    /** Lowers (true) or restores (false) the clock's own music while it is listening. */
    private volatile long duckedAt;
    void duck(boolean on) { duckLevel = on ? 0.04f : 1f; duckedAt = System.currentTimeMillis(); }       // nearly silent while listening; the loop fades it in and out

    private void runOnce(File bin, File cache, int proxyPort) {
        AudioTrack track = null;
        float applied = 1f;                                   // current gain, moved toward duckLevel a step per chunk (about 23 ms)
        try {
            List<String> cmd = new ArrayList<String>();
            cmd.add(bin.getAbsolutePath());
            cmd.add("--name"); cmd.add(name);
            cmd.add("--backend"); cmd.add("pipe");
            cmd.add("--format"); cmd.add("S16");
            cmd.add("--bitrate"); cmd.add("160");
            cmd.add("--device-type"); cmd.add("speaker");
            cmd.add("--disable-discovery");
            cmd.add("--disable-audio-cache");
            cmd.add("--initial-volume"); cmd.add(String.valueOf(initialVolume));
            cmd.add("--cache"); cmd.add(cache.getAbsolutePath());
            cmd.add("--proxy"); cmd.add("http://127.0.0.1:" + proxyPort);
            ProcessBuilder pb = new ProcessBuilder(cmd);
            pb.environment().put("HOME", ctx.getFilesDir().getAbsolutePath());
            pb.environment().put("RESOLV_CONF", writeResolvConf().getAbsolutePath());
            pb.environment().put("RUST_LOG", "info,librespot_core::dealer=debug,librespot_connect=debug,librespot_core::session=debug,librespot_core::socket=debug");
            pb.environment().put("TMPDIR", ctx.getCacheDir().getAbsolutePath());
            status = "starting";
            proc = null;
            for (File cand : candidates(bin)) {
                if (!cand.exists()) { log("exec candidate missing: " + cand); continue; }
                cmd.set(0, cand.getAbsolutePath());
                try { proc = pb.command(cmd).directory(ctx.getFilesDir()).start(); log("running from " + cand); break; }   // pb already carries HOME/RESOLV_CONF/RUST_LOG
                catch (Exception e) { log("exec FAILED from " + cand + ": " + e.getMessage()); }
            }
            if (proc == null) { status = "no runnable binary (see log)"; return; }
            final Process pr = proc;
            Thread err = new Thread(new Runnable() { @Override public void run() { readLog(pr); } }, "speaker-log");
            err.setDaemon(true);
            err.start();

            int rate = 44100, ch = AudioFormat.CHANNEL_OUT_STEREO, enc = AudioFormat.ENCODING_PCM_16BIT;
            int buf = Math.max(AudioTrack.getMinBufferSize(rate, ch, enc), rate * 4 / 2);      // about 0.5 s
            AudioAttributes aa = new AudioAttributes.Builder().setUsage(AudioAttributes.USAGE_MEDIA)
                    .setContentType(AudioAttributes.CONTENT_TYPE_MUSIC).build();
            AudioFormat af = new AudioFormat.Builder().setSampleRate(rate).setEncoding(enc).setChannelMask(ch).build();
            track = new AudioTrack(aa, af, buf, AudioTrack.MODE_STREAM, AudioManager.AUDIO_SESSION_ID_GENERATE);
            track.play();
            status = "running";
            DataInputStream in = new DataInputStream(pr.getInputStream());
            byte[] chunk = new byte[4096];                      // multiple of the 4-byte frame
            while (running) {
                in.readFully(chunk);
                if (duckLevel < 1f && System.currentTimeMillis() - duckedAt > 25000) duckLevel = 1f;     // safety: never stay quiet if a voice session ended without telling us
                if (applied != duckLevel) {
                    float d = duckLevel - applied;
                    applied = d < 0 ? Math.max(duckLevel, applied - 0.12f) : Math.min(duckLevel, applied + 0.05f);    // down in about 200 ms, back up in about 450 ms
                    try { track.setVolume(applied); } catch (Throwable e) { }
                }
                track.write(chunk, 0, chunk.length);
            }
        } catch (java.io.EOFException e) {
            status = "librespot exited";
        } catch (Throwable e) {
            status = "error " + e;
            Log.w(TAG, "run: " + e);
        } finally {
            try { if (track != null) { track.stop(); track.release(); } } catch (Exception e) { }
            try { if (proc != null) { proc.destroy(); } } catch (Exception e) { }
        }
    }

    private void readLog(Process p) {
        try {
            BufferedReader r = new BufferedReader(new InputStreamReader(p.getErrorStream(), "UTF-8"));
            String line;
            while ((line = r.readLine()) != null) {
                Log.i(TAG, line);
                // keep only real log lines (they start with '['): drops the multi-line account dump; drop TRACE and anything with tokens
                if (line.startsWith("[") && !line.contains("TRACE") && !line.contains("oken") && !line.contains("access_") && !line.toLowerCase().contains("authenticated")) log(line.replaceFirst("^\\[[^ ]+ ", "["));
                // keep the last line that says something useful (login / errors)
                if (line.contains("Authenticated") || line.contains("ERROR") || line.contains("WARN") || line.contains("Connected")
                        || line.contains("Loading") || line.contains("panicked")) {
                    int i = line.indexOf(' ');
                    String s = i > 0 ? line.substring(i + 1) : line;
                    lastLog = s.length() > 90 ? s.substring(0, 90) : s;
                }
            }
        } catch (Exception e) { /* process ended */ }
    }
}

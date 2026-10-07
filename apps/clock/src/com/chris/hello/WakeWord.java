package com.chris.hello;

import android.content.Context;
import android.content.SharedPreferences;
import android.media.AudioFormat;
import android.media.AudioRecord;
import android.media.MediaRecorder;
import android.os.Debug;
import android.util.Log;

import java.io.File;
import java.io.FileWriter;
import java.lang.reflect.Method;
import java.text.SimpleDateFormat;
import java.util.ArrayList;
import java.util.Date;
import java.util.List;
import java.util.Locale;

/**
 * Always-listening wake word ("Alfred" / "Hey Alfred"), OFF by default. The microphone audio is checked in memory by a small
 * Vosk recogniser that can only produce "alfred", "hey alfred" or unknown, and is discarded; nothing is stored or sent. On a
 * trigger the normal voice flow starts (listen, Dell, review, send). Every decision is logged (time, verdict, confidence, music
 * on/off) so false triggers can be counted. The microphone is released while a voice session runs.
 */
final class WakeWord {
    private static final String TAG = "ClockWake";
    interface Host {
        boolean sessionBusy();                 // a voice session (button or wake) is using the microphone
        boolean musicPlaying();
        void triggered();                      // start the voice flow
        void armed(boolean on, String note);   // UI indicator
    }

    private final Context ctx;
    private final Voice voice;
    private final Host host;
    private volatile boolean want, running, micHeld;
    private Thread thread;
    private int triggers, rejected, restarts;
    private long cpuMsLastMin, lastCpuCheck, lastCpuNanos, startedAt;
    private String status = "off";

    WakeWord(Context ctx, Voice voice, Host host) { this.ctx = ctx; this.voice = voice; this.host = host; }

    static SharedPreferences prefs(Context c) { return c.getSharedPreferences("wake", Context.MODE_PRIVATE); }
    boolean enabled() { return prefs(ctx).getBoolean("on", false); }
    String status() { return "WAKE " + status + (want ? " triggers " + triggers + " rejected " + rejected : ""); }

    void setEnabled(boolean on) {
        prefs(ctx).edit().putBoolean("on", on).commit();
        if (on) start(); else stop();
    }

    void startIfEnabled() { if (enabled()) start(); }

    synchronized void start() {
        if (running) { want = true; return; }
        want = true; running = true; startedAt = System.currentTimeMillis();
        thread = new Thread(new Runnable() { @Override public void run() { loop(); } }, "wake");
        thread.setDaemon(true); thread.start();
    }

    synchronized void stop() {
        want = false;
        status = "off";
        host.armed(false, "");
    }

    /** The voice session calls this before it opens the microphone; returns when the wake word has let go (or after maxMs). */
    void awaitReleased(int maxMs) {
        long end = System.currentTimeMillis() + maxMs;
        while (micHeld && System.currentTimeMillis() < end) { try { Thread.sleep(20); } catch (InterruptedException e) { return; } }
    }

    private void log(String line) {
        Log.i(TAG, line);
        try {
            File f = new File(ctx.getFilesDir(), "wake.log");
            List<String> keep = new ArrayList<String>();
            if (f.exists() && f.length() < 60000) {
                java.io.BufferedReader r = new java.io.BufferedReader(new java.io.FileReader(f));
                String l; while ((l = r.readLine()) != null) keep.add(l);
                r.close();
            }
            while (keep.size() > 400) keep.remove(0);
            keep.add(new SimpleDateFormat("MM-dd HH:mm:ss", Locale.US).format(new Date()) + " " + line);
            FileWriter w = new FileWriter(f, false);
            for (String l : keep) w.write(l + "\n");
            w.close();
        } catch (Exception e) { }
    }

    /** Last lines of the trigger log (for adb / the log view). */
    String logTail(int n) {
        try {
            File f = new File(ctx.getFilesDir(), "wake.log");
            if (!f.exists()) return "";
            java.io.BufferedReader r = new java.io.BufferedReader(new java.io.FileReader(f));
            List<String> all = new ArrayList<String>(); String l; while ((l = r.readLine()) != null) all.add(l); r.close();
            StringBuilder sb = new StringBuilder();
            for (int i = Math.max(0, all.size() - n); i < all.size(); i++) sb.append(all.get(i)).append('\n');
            return sb.toString();
        } catch (Exception e) { return ""; }
    }

    private void loop() {
        try {
            while (want) {
                if (!MicTest.hasPermission(ctx)) { status = "no microphone permission"; log("no microphone permission"); want = false; break; }
                if (!Voice.libraryPresent()) { status = "speech library missing in this build"; log(status); want = false; break; }
                try { listenOnce(); }
                catch (Throwable e) {
                    Throwable c = e.getCause() != null ? e.getCause() : e;
                    status = "error " + c; log("error " + c);
                    restarts++;
                    if (restarts > 5) { log("too many errors, wake word stopped"); want = false; break; }
                    try { Thread.sleep(5000); } catch (InterruptedException ie) { }
                }
            }
        } finally {
            running = false; micHeld = false; voice.unpin();
            host.armed(false, "");
            if (!want) status = status.startsWith("error") || status.startsWith("no ") || status.startsWith("speech") ? status : "off";
        }
    }

    private void listenOnce() throws Throwable {
        status = "loading model";
        Object model = voice.pinModel();
        Class<?> rc = Class.forName("org.vosk.Recognizer");
        Object rec = rc.getConstructor(model.getClass(), float.class, String.class).newInstance(model, 16000.0f, "[\"alfred\", \"hey alfred\", \"[unk]\"]");
        Method setWords = rc.getMethod("setWords", boolean.class);
        setWords.invoke(rec, true);
        Method accept = rc.getMethod("acceptWaveForm", short[].class, int.class), result = rc.getMethod("getResult"),
               partial = rc.getMethod("getPartialResult"), fin = rc.getMethod("getFinalResult");
        AudioRecord ar = null;
        try {
            int rate = 16000, min = AudioRecord.getMinBufferSize(rate, AudioFormat.CHANNEL_IN_MONO, AudioFormat.ENCODING_PCM_16BIT);
            short[] buf = new short[1600];                          // 100 ms
            double env = 200, noise = -1;
            long sinceFinal = 0, loudUntil = 0, partialHitAt = 0;
            lastCpuNanos = Debug.threadCpuTimeNanos(); lastCpuCheck = System.currentTimeMillis();
            while (want) {
                if (host.sessionBusy()) {                           // a voice session owns the microphone: let go, come back after it
                    if (ar != null) { try { ar.stop(); ar.release(); } catch (Exception e) { } ar = null; micHeld = false; }
                    status = "paused (voice session)"; host.armed(false, "");
                    Thread.sleep(300);
                    continue;
                }
                if (ar == null) {
                    ar = new AudioRecord(MediaRecorder.AudioSource.MIC, rate, AudioFormat.CHANNEL_IN_MONO, AudioFormat.ENCODING_PCM_16BIT, Math.max(min, rate * 2));
                    if (ar.getState() != AudioRecord.STATE_INITIALIZED) { try { ar.release(); } catch (Exception e) { } ar = null; throw new Exception("could not open the microphone"); }
                    ar.startRecording(); micHeld = true;
                    status = "listening for Alfred"; host.armed(true, "");
                    log("armed");
                }
                int n = ar.read(buf, 0, buf.length);
                if (n <= 0) continue;
                int peak = 0; double sum = 0;
                for (int i = 0; i < n; i++) { int v = buf[i]; sum += (double) v * v; peak = Math.max(peak, Math.abs(v)); }
                double rms = Math.sqrt(sum / n);
                if (noise < 0) noise = rms;
                long now = System.currentTimeMillis();
                boolean loud = rms > noise * 2 + 15;
                if (loud) loudUntil = now + 1500; else noise = 0.97 * noise + 0.03 * rms;
                if (now > loudUntil) { sinceFinal = 0; continue; }       // quiet room: do not spend CPU on silence
                env = Math.max(peak, env * 0.995);
                double gain = Math.max(1.0, Math.min(100.0, 0.35 * 32767.0 / env));
                for (int i = 0; i < n; i++) buf[i] = (short) Math.max(-32768, Math.min(32767, buf[i] * gain));
                boolean end = (Boolean) accept.invoke(rec, buf, n);
                sinceFinal += 100;
                String res = null;
                if (end) res = (String) result.invoke(rec);
                else {
                    String p = new org.json.JSONObject((String) partial.invoke(rec)).optString("partial", "");
                    if (p.contains("alfred") && partialHitAt == 0) partialHitAt = now;
                    // continuous music never gives a silence endpoint: force a result shortly after "alfred" shows up, and every 5 s
                    if ((partialHitAt != 0 && now - partialHitAt > 1200) || sinceFinal >= 5000) res = (String) fin.invoke(rec);
                }
                if (res != null) {
                    sinceFinal = 0; partialHitAt = 0;
                    WakeLogic.Verdict v = WakeLogic.decide(res);
                    if (v != null && v.heard.contains("alfred")) {
                        boolean music = host.musicPlaying();
                        log((v.accept ? "TRIGGER " : "rejected ") + "'" + v.heard + "' conf " + String.format(Locale.US, "%.2f", v.conf) + " (" + v.why + ") music " + (music ? "on" : "off"));
                        if (v.accept) {
                            triggers++;
                            try { ar.stop(); ar.release(); } catch (Exception e) { } ar = null; micHeld = false;      // free the microphone before the voice flow opens it
                            host.armed(false, "");
                            host.triggered();
                            Thread.sleep(1500);
                        } else rejected++;
                    }
                }
                long t = System.currentTimeMillis();
                if (t - lastCpuCheck >= 60000) {
                    long nn = Debug.threadCpuTimeNanos();
                    cpuMsLastMin = (nn - lastCpuNanos) / 1000000; lastCpuNanos = nn; lastCpuCheck = t;
                    status = "listening for Alfred (cpu " + (cpuMsLastMin * 100 / 60000) + "% of a core last minute)";
                    log("cpu " + (cpuMsLastMin * 100 / 60000) + "% of one core last minute");
                }
            }
        } finally {
            try { if (ar != null) { ar.stop(); ar.release(); } } catch (Exception e) { }
            micHeld = false;
            try { rec.getClass().getMethod("close").invoke(rec); } catch (Throwable e) { }
            if (!want) log("disarmed");
        }
    }
}

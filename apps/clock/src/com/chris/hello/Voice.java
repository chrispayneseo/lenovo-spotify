package com.chris.hello;

import android.content.Context;
import android.content.SharedPreferences;
import android.media.AudioFormat;
import android.media.AudioRecord;
import android.media.MediaRecorder;
import android.util.Log;

import org.json.JSONObject;

import java.io.File;
import java.io.FileOutputStream;
import java.io.InputStream;
import java.io.OutputStream;
import java.lang.reflect.Method;
import java.net.HttpURLConnection;
import java.net.URL;
import java.util.zip.ZipEntry;
import java.util.zip.ZipInputStream;

/**
 * Push-to-talk dictation, fully on the clock: records 16 kHz mono from the microphone with a software gain (the mic is quiet),
 * recognises it with Vosk (small English model, downloaded once, address + SHA-256 come from the signed update manifest) and
 * reports the text. The Vosk classes are used through reflection so the app still builds and runs without the library.
 * Audio is never stored or sent anywhere.
 */
final class Voice {
    private static final String TAG = "ClockVoice";
    interface Sink { void state(String state, String text); }

    private final Context ctx;
    private final Sink sink;
    private volatile boolean listening;
    private volatile boolean cancel;
    private Object model;            // org.vosk.Model, loaded on demand and released when idle
    private long lastUse;
    volatile boolean quiet;          // no overlay messages (the wake word loads the model in the background)
    volatile boolean pinned;         // the wake word is using the model: do not release it when idle

    Voice(Context ctx, Sink sink) { this.ctx = ctx; this.sink = sink; }

    static boolean libraryPresent() {
        try { Class.forName("org.vosk.Model"); return true; } catch (Throwable e) { return false; }
    }

    private void say(String st, String text) { if (!quiet) sink.state(st, text); }

    /** Downloads (once) and loads the speech model for the wake word; keeps it loaded until unpin(). */
    synchronized Object pinModel() throws Exception {
        quiet = true; pinned = true;
        try { ensureModel(); return loadModel(); } catch (Exception e) { pinned = false; throw e; } finally { quiet = false; }
    }
    void unpin() { pinned = false; }

    boolean busy() { return listening; }

    void cancel() { cancel = true; }

    /** Releases the loaded model (it needs a few hundred MB of RAM). Called when the clock has been idle. */
    synchronized void releaseIfIdle(long idleMs) {
        if (model != null && !listening && !pinned && System.currentTimeMillis() - lastUse > idleMs) {
            try { model.getClass().getMethod("close").invoke(model); } catch (Throwable e) { Log.w(TAG, "close: " + e); }
            model = null;
            Log.i(TAG, "model released");
        }
    }

    void start() {
        if (listening) return;
        listening = true; cancel = false;
        Thread t = new Thread(new Runnable() { @Override public void run() { session(); } }, "voice");
        t.setDaemon(true);
        t.start();
    }

    // ------------------------------------------------------------------

    private File modelDir() { return new File(ctx.getFilesDir(), "vosk-model"); }

    private boolean modelReady() { return new File(modelDir(), "am/final.mdl").exists(); }

    private SharedPreferences voicePrefs() { return ctx.getSharedPreferences("voice", Context.MODE_PRIVATE); }

    /** Downloads and unpacks the model named by the (signed) manifest, once. */
    private void ensureModel() throws Exception {
        if (modelReady()) return;
        SharedPreferences p = voicePrefs();
        String url = p.getString("model_url", ""), sha = p.getString("model_sha", "");
        if (url.length() == 0 || sha.length() == 0) throw new Exception("no speech model configured (publish one in the update manifest)");
        say("loading", "Downloading the speech model (one time)...");
        File zip = new File(ctx.getCacheDir(), "vosk-model.zip");
        HttpURLConnection c = (HttpURLConnection) new URL(url).openConnection();
        c.setConnectTimeout(15000); c.setReadTimeout(60000); c.setInstanceFollowRedirects(true);
        if (c.getResponseCode() != 200) throw new Exception("model download HTTP " + c.getResponseCode());
        InputStream in = c.getInputStream();
        OutputStream out = new FileOutputStream(zip);
        byte[] b = new byte[65536]; int n; long total = 0;
        while ((n = in.read(b)) > 0) { out.write(b, 0, n); total += n; if (total > 300L * 1024 * 1024) throw new Exception("model too large"); }
        out.close(); in.close(); c.disconnect();
        if (!UpdateVerify.sha256Hex(zip).equalsIgnoreCase(sha)) { zip.delete(); throw new Exception("speech model hash mismatch"); }
        say("loading", "Unpacking the speech model...");
        File tmp = new File(ctx.getFilesDir(), "vosk-model.tmp");
        deleteTree(tmp);
        ZipInputStream zin = new ZipInputStream(new java.io.BufferedInputStream(new java.io.FileInputStream(zip)));
        ZipEntry e; String root = null;
        while ((e = zin.getNextEntry()) != null) {
            String name = e.getName();
            int slash = name.indexOf('/');
            if (root == null && slash > 0) root = name.substring(0, slash + 1);
            String rel = root != null && name.startsWith(root) ? name.substring(root.length()) : name;
            if (rel.length() == 0 || rel.contains("..")) continue;
            File f = new File(tmp, rel);
            if (e.isDirectory()) { f.mkdirs(); continue; }
            f.getParentFile().mkdirs();
            OutputStream o = new FileOutputStream(f);
            while ((n = zin.read(b)) > 0) o.write(b, 0, n);
            o.close();
        }
        zin.close();
        zip.delete();
        deleteTree(modelDir());
        if (!tmp.renameTo(modelDir())) throw new Exception("could not install the model");
        if (!modelReady()) throw new Exception("model files look wrong (no am/final.mdl)");
    }

    private static void deleteTree(File f) {
        if (!f.exists()) return;
        File[] kids = f.listFiles();
        if (kids != null) for (File k : kids) deleteTree(k);
        f.delete();
    }

    private synchronized Object loadModel() throws Exception {
        if (model == null) {
            say("loading", "Loading the speech model...");
            Class<?> mc = Class.forName("org.vosk.Model");
            model = mc.getConstructor(String.class).newInstance(modelDir().getAbsolutePath());
        }
        lastUse = System.currentTimeMillis();
        return model;
    }

    private void session() {
        AudioRecord rec = null;
        Object recognizer = null;
        try {
            if (!libraryPresent()) { sink.state("error", "Speech recognition is not installed in this build."); return; }
            if (!MicTest.hasPermission(ctx)) { sink.state("error", "No microphone permission."); return; }
            ensureModel();
            Object m = loadModel();
            Class<?> rc = Class.forName("org.vosk.Recognizer");
            recognizer = rc.getConstructor(m.getClass(), float.class).newInstance(m, 16000.0f);
            Method accept = rc.getMethod("acceptWaveForm", short[].class, int.class);
            Method result = rc.getMethod("getResult"), partial = rc.getMethod("getPartialResult"), fin = rc.getMethod("getFinalResult");

            int rate = 16000, min = AudioRecord.getMinBufferSize(rate, AudioFormat.CHANNEL_IN_MONO, AudioFormat.ENCODING_PCM_16BIT);
            rec = new AudioRecord(MediaRecorder.AudioSource.MIC, rate, AudioFormat.CHANNEL_IN_MONO, AudioFormat.ENCODING_PCM_16BIT, Math.max(min, rate * 2));
            if (rec.getState() != AudioRecord.STATE_INITIALIZED) { sink.state("error", "Could not open the microphone."); return; }
            rec.startRecording();
            sink.state("listening", "");

            short[] buf = new short[1600];                       // 100 ms
            double env = 200;                                    // slowly decaying peak envelope, drives the gain
            long t0 = System.currentTimeMillis(), lastPartialAt = 0, lastSpeechAt = 0;
            int maxSeen = 0;
            String lastPartial = "";
            while (!cancel && System.currentTimeMillis() - t0 < 20000) {
                int n = rec.read(buf, 0, buf.length);
                if (n <= 0) continue;
                int peak = 0;
                for (int i = 0; i < n; i++) { int v = Math.abs(buf[i]); if (v > peak) peak = v; }
                maxSeen = Math.max(maxSeen, peak);
                env = Math.max(peak, env * 0.995);
                double gain = Math.max(1.0, Math.min(100.0, 0.35 * 32767.0 / env));      // aim at about 35 % of full scale, up to +40 dB
                for (int i = 0; i < n; i++) buf[i] = (short) Math.max(-32768, Math.min(32767, buf[i] * gain));
                boolean end = (Boolean) accept.invoke(recognizer, buf, n);
                long now = System.currentTimeMillis();
                if (end) {
                    String text = new JSONObject((String) result.invoke(recognizer)).optString("text", "").trim();
                    if (text.length() > 0) { sink.state("done", text); return; }
                } else if (now - lastPartialAt > 250) {
                    lastPartialAt = now;
                    String p = new JSONObject((String) partial.invoke(recognizer)).optString("partial", "").trim();
                    if (p.length() > 0) { lastSpeechAt = now; if (!p.equals(lastPartial)) { lastPartial = p; sink.state("listening", p); } }
                }
                if (lastSpeechAt == 0 && now - t0 > 8000) {
                    sink.state("error", maxSeen < 60 ? "I hear nothing at all. Is the microphone muted?" : "I did not hear anything. Try again, a bit closer.");
                    return;
                }
            }
            if (cancel) { sink.state("cancelled", ""); return; }
            String text = new JSONObject((String) fin.invoke(recognizer)).optString("text", "").trim();
            sink.state(text.length() > 0 ? "done" : "error", text.length() > 0 ? text : "I did not catch that.");
        } catch (Throwable e) {
            Log.w(TAG, "voice: " + e);
            Throwable c = e.getCause() != null ? e.getCause() : e;
            sink.state("error", "Voice failed: " + c);
        } finally {
            try { if (rec != null) { rec.stop(); rec.release(); } } catch (Exception e) { }
            try { if (recognizer != null) recognizer.getClass().getMethod("close").invoke(recognizer); } catch (Throwable e) { }
            lastUse = System.currentTimeMillis();
            listening = false;
        }
    }
}

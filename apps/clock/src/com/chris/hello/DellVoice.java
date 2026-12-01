package com.chris.hello;

import android.content.Context;
import android.content.SharedPreferences;
import android.media.AudioFormat;
import android.media.AudioRecord;
import android.media.MediaRecorder;
import android.util.Log;

import org.json.JSONObject;

import java.io.ByteArrayOutputStream;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.InetSocketAddress;
import java.net.Socket;

/**
 * Push-to-talk to Alfred. Records 16 kHz mono while you speak (software gain, stops after a pause), sends the audio over the home
 * network to the voice service on the Dell (Whisper), shows what it heard, and on confirmation sends the TEXT to the same service,
 * which files it in Alfred's inbox. Audio exists only in memory here and on the Dell until transcribed; nothing leaves the home network.
 * Plain HTTP over a raw socket to a private IPv4 address only (the app's cleartext-HTTP ban stays on for everything else).
 */
final class DellVoice {
    private static final String TAG = "ClockVoice";
    private final Context ctx;
    private final Voice.Sink sink;
    private volatile boolean cancel, busy;
    volatile WakeWord wake;          // lets go of the microphone before this session opens it

    DellVoice(Context ctx, Voice.Sink sink) { this.ctx = ctx; this.sink = sink; }

    static SharedPreferences prefs(Context c) { return c.getSharedPreferences("alfred", Context.MODE_PRIVATE); }
    static void saveConfig(Context c, String url, String token) { prefs(c).edit().putString("url", url).putString("token", token).commit(); }
    boolean configured() { return prefs(ctx).getString("url", "").length() > 0; }
    boolean busy() { return busy; }
    void cancel() { cancel = true; }

    /** {host, port} for http://a.b.c.d:port, only when a.b.c.d is a private (or loopback) IPv4 literal; otherwise null. */
    static String[] parseHost(String url) {
        if (url == null || !url.startsWith("http://")) return null;
        String hp = url.substring(7); int slash = hp.indexOf('/'); if (slash >= 0) hp = hp.substring(0, slash);
        int colon = hp.indexOf(':');
        String host = colon < 0 ? hp : hp.substring(0, colon), port = colon < 0 ? "80" : hp.substring(colon + 1);
        String[] p = host.split("\\.", -1);
        if (p.length != 4) return null;
        int[] v = new int[4];
        try { for (int i = 0; i < 4; i++) { if (p[i].length() == 0 || p[i].length() > 3) return null; v[i] = Integer.parseInt(p[i]); if (v[i] < 0 || v[i] > 255) return null; }
              int pn = Integer.parseInt(port); if (pn < 1 || pn > 65535) return null; } catch (NumberFormatException e) { return null; }
        boolean priv = v[0] == 10 || v[0] == 127 || (v[0] == 192 && v[1] == 168) || (v[0] == 172 && v[1] >= 16 && v[1] <= 31);
        return priv ? new String[]{host, port} : null;
    }

    static byte[] wav16kMono(byte[] pcm) {
        ByteArrayOutputStream o = new ByteArrayOutputStream(pcm.length + 44);
        int n = pcm.length;
        int[] h = {0x46464952, n + 36, 0x45564157, 0x20746d66, 16};
        for (int x : h) le32(o, x);
        o.write(1); o.write(0); o.write(1); o.write(0);                   // PCM, mono
        le32(o, 16000); le32(o, 32000); o.write(2); o.write(0); o.write(16); o.write(0);
        le32(o, 0x61746164); le32(o, n);
        o.write(pcm, 0, n);
        return o.toByteArray();
    }
    private static void le32(ByteArrayOutputStream o, int x) { o.write(x); o.write(x >> 8); o.write(x >> 16); o.write(x >> 24); }

    void start() {
        if (busy) return;
        busy = true; cancel = false;
        Thread t = new Thread(new Runnable() { @Override public void run() { try { listenAndTranscribe(); } finally { busy = false; } } }, "voice");
        t.setDaemon(true); t.start();
    }

    /** Sends the confirmed text to Alfred. */
    void send(final String text) {
        if (busy) return;
        busy = true; cancel = false;
        Thread t = new Thread(new Runnable() { @Override public void run() {
            try {
                sink.state("sending", "");
                post("/send", "application/json", new JSONObject().put("text", text).toString().getBytes("UTF-8"), 10000);
                Log.i(TAG, "sent to Alfred (" + text.length() + " chars)");
                sink.state("sent", "");
            } catch (Throwable e) { fail(e); } finally { busy = false; }
        } }, "voice-send");
        t.setDaemon(true); t.start();
    }

    private void fail(Throwable e) {
        Log.w(TAG, "voice: " + e);
        String m = e.getMessage() == null ? "" : e.getMessage();
        sink.state("error", e instanceof java.io.IOException && !m.startsWith("HTTP") ? "The Dell is not reachable" : m.length() > 0 ? m : "Voice failed");
    }

    private void listenAndTranscribe() {
        AudioRecord rec = null;
        try {
            if (!configured()) { sink.state("error", "Voice is not set up yet (see OPERATIONS.md, Voice to Alfred)"); return; }
            if (!MicTest.hasPermission(ctx)) { sink.state("error", "No microphone permission."); return; }
            if (wake != null) wake.awaitReleased(800);
            int rate = 16000, min = AudioRecord.getMinBufferSize(rate, AudioFormat.CHANNEL_IN_MONO, AudioFormat.ENCODING_PCM_16BIT);
            rec = new AudioRecord(MediaRecorder.AudioSource.MIC, rate, AudioFormat.CHANNEL_IN_MONO, AudioFormat.ENCODING_PCM_16BIT, Math.max(min, rate * 2));
            if (rec.getState() != AudioRecord.STATE_INITIALIZED) { sink.state("error", "Could not open the microphone."); return; }
            rec.startRecording();
            sink.state("listening", "");
            Endpointer ep = new Endpointer(1200, 8000, 15000);
            ByteArrayOutputStream pcm = new ByteArrayOutputStream();
            short[] buf = new short[1600];                       // 100 ms
            double env = 200;
            int maxSeen = 0, result = Endpointer.WAIT;
            while (!cancel && result < Endpointer.END) {
                int n = rec.read(buf, 0, buf.length);
                if (n <= 0) continue;
                int peak = 0; double sum = 0;
                for (int i = 0; i < n; i++) { int v = buf[i]; sum += (double) v * v; if (Math.abs(v) > peak) peak = Math.abs(v); }
                maxSeen = Math.max(maxSeen, peak);
                result = ep.feed(Math.sqrt(sum / n), n * 1000 / rate);
                env = Math.max(peak, env * 0.995);
                double gain = Math.max(1.0, Math.min(100.0, 0.35 * 32767.0 / env));
                for (int i = 0; i < n; i++) { int v = (int) Math.max(-32768, Math.min(32767, buf[i] * gain)); pcm.write(v); pcm.write(v >> 8); }
            }
            try { rec.stop(); rec.release(); rec = null; } catch (Exception e) { }
            if (cancel) { sink.state("cancelled", ""); return; }
            if (!ep.heardSpeech()) { sink.state("error", maxSeen < 60 ? "I hear nothing at all. Is the microphone muted?" : "I did not hear anything. Try again, a bit closer."); return; }
            sink.state("thinking", "");
            byte[] resp = post("/transcribe", "audio/wav", wav16kMono(pcm.toByteArray()), 60000);
            if (cancel) { sink.state("cancelled", ""); return; }
            String text = new JSONObject(new String(resp, "UTF-8")).optString("text", "").trim();
            if (text.length() == 0) sink.state("error", "I did not catch that.");
            else { Log.i(TAG, "heard " + text.length() + " chars"); sink.state("heard", text); }
        } catch (Throwable e) { fail(e);
        } finally { try { if (rec != null) { rec.stop(); rec.release(); } } catch (Exception e) { } }
    }

    /** A reply other than 200 from the Dell (code 0 = could not parse the reply). */
    static final class HttpFail extends Exception { final int code; HttpFail(int code, String msg) { super(msg); this.code = code; } }

    private byte[] post(String path, String type, byte[] body, int readTimeoutMs) throws Exception { return request("POST", ctx, path, type, body, readTimeoutMs); }

    /** Minimal HTTP/1.0 request to the Dell service. Returns the body of a 200 reply; anything else throws (IOException = unreachable, HttpFail = refused). */
    static byte[] request(String method, Context ctx, String path, String type, byte[] body, int readTimeoutMs) throws Exception {
        return request(method, ctx, path, type, body, readTimeoutMs, 65536);
    }

    /** Same, with a bigger cap on what is read (the Flights basemap is a few hundred KB). */
    static byte[] request(String method, Context ctx, String path, String type, byte[] body, int readTimeoutMs, int maxBytes) throws Exception {
        SharedPreferences p = prefs(ctx);
        String[] hp = parseHost(p.getString("url", ""));
        if (hp == null) throw new Exception("Voice address is not a home-network address");
        Socket s = new Socket();
        try {
            s.connect(new InetSocketAddress(hp[0], Integer.parseInt(hp[1])), 4000);
            s.setSoTimeout(readTimeoutMs);
            OutputStream o = s.getOutputStream();
            o.write((method + " " + path + " HTTP/1.0\r\nHost: " + hp[0] + "\r\nX-Token: " + p.getString("token", "") + "\r\nContent-Type: " + type
                    + "\r\nContent-Length: " + (body == null ? 0 : body.length) + "\r\nConnection: close\r\n\r\n").getBytes("US-ASCII"));
            if (body != null) o.write(body);
            o.flush();
            InputStream in = s.getInputStream();
            ByteArrayOutputStream all = new ByteArrayOutputStream();
            byte[] b = new byte[4096]; int n;
            while ((n = in.read(b)) > 0) { all.write(b, 0, n); if (all.size() > maxBytes) break; }
            byte[] r = all.toByteArray();
            int sep = -1;
            for (int i = 0; i + 3 < r.length; i++) if (r[i] == 13 && r[i + 1] == 10 && r[i + 2] == 13 && r[i + 3] == 10) { sep = i; break; }
            String head = new String(r, 0, sep < 0 ? Math.min(r.length, 64) : sep, "US-ASCII");
            if (sep < 0 || !head.startsWith("HTTP/1.") || !head.contains(" 200")) {
                String why = head.contains(" 401") ? "The Dell refused the token" : head.length() == 0 ? "The Dell is not reachable" : "The Dell service failed";
                int code = 0;
                try { code = Integer.parseInt(head.substring(head.indexOf(' ') + 1, head.indexOf(' ') + 4)); } catch (Exception e) { }
                throw new HttpFail(code, why);
            }
            byte[] out = new byte[r.length - sep - 4];
            System.arraycopy(r, sep + 4, out, 0, out.length);
            return out;
        } finally { try { s.close(); } catch (Exception e) { } }
    }
}

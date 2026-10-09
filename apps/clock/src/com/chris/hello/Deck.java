package com.chris.hello;

import android.content.Context;
import android.content.SharedPreferences;
import android.util.Log;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.BufferedReader;
import java.io.InputStreamReader;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.security.SecureRandom;
import java.util.HashMap;
import java.util.Iterator;
import java.util.Map;

/**
 * The Stream Deck page's link to the laptops (tools/deck-agent runs on each Mac). Outbound only, through ntfy:
 *   clock -> POST <base>/<prefix>-<mac>-cmd    a signed command {type:cmd, id, action, arg, ts, sig}
 *   Mac   -> stream <base>/<prefix>-<mac>-state signed state (docked, actions, micMuted, ...) and acks
 * Each Mac has its own topic prefix and secret, set from adb's shell only (DUMP permission), never in the source:
 *   adb shell am broadcast -n com.chris.hello/.DeckReceiver --es mac personal --es prefix deckabc... --es secret <64 hex>
 * The page decides which Mac is the target (the docked one); this class only verifies, forwards and sends. Anything with a bad
 * signature is dropped. Only whitelisted action names go out; the agent on the Mac has the final say about what runs.
 */
final class Deck {
    private static final String TAG = "ClockDeck";
    private static volatile Deck current;
    static final String[] ACTIONS = {"open_spotify", "open_pocketcasts", "open_website", "open_claude_new", "open_chatgpt_new",
            "open_terminal", "mic_toggle", "open_alfred", "ssh_connect", "open_podcast", "open_gemini", "open_launcher"};

    interface Sink { void push(String json); }

    private final Context ctx;
    private final Sink sink;
    private final SecureRandom rnd = new SecureRandom();
    private final Map<String, String> last = new HashMap<String, String>();      // mac -> newest verified state JSON
    private final Map<String, String> status = new HashMap<String, String>();
    private volatile int gen;
    private volatile HttpURLConnection[] open = new HttpURLConnection[0];

    Deck(Context ctx, Sink sink) { this.ctx = ctx.getApplicationContext(); this.sink = sink; }

    // ---- configuration ----
    private static SharedPreferences prefs(Context c) { return c.getApplicationContext().getSharedPreferences("deck", Context.MODE_PRIVATE); }

    static boolean validMac(String s) { return s != null && s.matches("[a-z]{1,16}"); }

    /** Adds or replaces one Mac. Returns an error text, or null when stored. */
    static String saveMac(Context c, String mac, String prefix, String secret) {
        if (!validMac(mac)) return "mac must be 1-16 lowercase letters";
        if (prefix == null || !prefix.matches("[A-Za-z0-9]{8,64}")) return "prefix must be 8-64 letters/digits";
        if (secret == null || secret.length() < 32) return "secret must be 32+ characters";
        try {
            JSONObject all = macs(c);
            all.put(mac, new JSONObject().put("prefix", prefix).put("secret", secret));
            prefs(c).edit().putString("macs", all.toString()).commit();
            return null;
        } catch (Exception e) { return String.valueOf(e); }
    }

    static void clearMac(Context c, String mac) {
        try { JSONObject all = macs(c); all.remove(mac); prefs(c).edit().putString("macs", all.toString()).commit(); } catch (Exception e) { }
    }

    static JSONObject macs(Context c) {
        try { return new JSONObject(prefs(c).getString("macs", "{}")); } catch (Exception e) { return new JSONObject(); }
    }

    static String baseOverride;      // tests only (a local fake relay); never set in the app

    static String base(Context c) {
        if (baseOverride != null) return baseOverride;
        String b = prefs(c).getString("base", "https://ntfy.sh");
        return b.startsWith("https://") ? b.replaceAll("/+$", "") : "https://ntfy.sh";
    }

    boolean configured() { return macs(ctx).length() > 0; }
    String macNames() { JSONArray a = new JSONArray(); Iterator<String> it = macs(ctx).keys(); while (it.hasNext()) a.put(it.next()); return a.toString(); }

    String snapshot() {
        JSONArray a = new JSONArray();
        synchronized (last) { for (String v : last.values()) try { a.put(new JSONObject(v)); } catch (Exception e) { } }
        return a.toString();
    }

    String status() {
        StringBuilder sb = new StringBuilder("DECK ");
        if (!configured()) return sb.append("not configured").toString();
        synchronized (status) { for (Map.Entry<String, String> e : status.entrySet()) sb.append(e.getKey()).append(": ").append(e.getValue()).append("  "); }
        return sb.toString().trim();
    }

    private void setStatus(String mac, String s) { synchronized (status) { status.put(mac, s); } }

    // ---- streaming the Macs' state ----
    void start() { current = this; reload(); }

    /** Ends the streams (the Activity is going away): the loops stop when `gen` moves on, open connections are closed. */
    void stop() {
        if (current == this) current = null;
        gen++;
        HttpURLConnection[] old = open; open = new HttpURLConnection[0];
        for (HttpURLConnection c : old) try { c.disconnect(); } catch (Exception e) { }
    }

    /** Called by DeckReceiver after the configuration changed. */
    static void reloadCurrent() { Deck d = current; if (d != null) d.reload(); }

    void reload() {
        final int my = ++gen;
        HttpURLConnection[] old = open; open = new HttpURLConnection[0];
        for (HttpURLConnection c : old) try { c.disconnect(); } catch (Exception e) { }
        synchronized (last) { last.clear(); }
        JSONObject all = macs(ctx);
        sink.push("{\"type\":\"cfg\",\"macs\":" + macNames() + "}");
        Iterator<String> it = all.keys();
        while (it.hasNext()) {
            final String mac = it.next();
            final JSONObject m = all.optJSONObject(mac);
            if (m == null) continue;
            final String topic = m.optString("prefix") + "-" + mac + "-state", secret = m.optString("secret");
            Thread t = new Thread(new Runnable() { @Override public void run() { stream(my, mac, topic, secret); } }, "deck-" + mac);
            t.setDaemon(true); t.start();
        }
    }

    private void stream(int my, String mac, String topic, String secret) {
        String since = "latest";
        int delay = 1;
        setStatus(mac, "connecting");
        while (gen == my) {
            HttpURLConnection c = null;
            try {
                c = (HttpURLConnection) new URL(base(ctx) + "/" + topic + "/json?since=" + since).openConnection();
                c.setConnectTimeout(15000); c.setReadTimeout(100000);
                if (c.getResponseCode() != 200) throw new Exception("HTTP " + c.getResponseCode());
                HttpURLConnection[] o = open; HttpURLConnection[] n = new HttpURLConnection[o.length + 1];
                System.arraycopy(o, 0, n, 0, o.length); n[o.length] = c; open = n;
                setStatus(mac, "connected");
                delay = 1;
                BufferedReader r = new BufferedReader(new InputStreamReader(c.getInputStream(), "UTF-8"));
                String line;
                while (gen == my && (line = r.readLine()) != null) {
                    String id = handle(mac, secret, line);
                    if (id != null) since = id;
                }
            } catch (Throwable e) {
                if (gen != my) return;
                setStatus(mac, "offline (" + e.getClass().getSimpleName() + ")");
                Log.w(TAG, mac + ": " + e);
            } finally { if (c != null) try { c.disconnect(); } catch (Exception e) { } }
            try { Thread.sleep(delay * 1000L); } catch (InterruptedException e) { return; }
            delay = Math.min(delay * 2, 60);
        }
    }

    /** One ntfy line. Returns the ntfy message id when it was a message, else null. */
    private String handle(String mac, String secret, String line) {
        try {
            JSONObject ev = new JSONObject(line);
            if (!"message".equals(ev.optString("event"))) return null;
            String id = ev.optString("id", null);
            JSONObject m = new JSONObject(ev.optString("message"));
            if (!DeckCrypto.verify(secret, m) || !mac.equals(m.optString("mac"))) { Log.w(TAG, mac + ": dropped a message that failed verification"); return id; }
            String type = m.optString("type");
            if (!"state".equals(type) && !"ack".equals(type)) return id;
            m.remove("sig");
            m.put("rx", System.currentTimeMillis());
            if ("state".equals(type)) { synchronized (last) { last.put(mac, m.toString()); } setStatus(mac, "connected, state " + (m.optBoolean("docked") ? "docked" : "not docked")); }
            sink.push(m.toString());
            return id;
        } catch (Exception e) { return null; }
    }

    // ---- sending a command ----
    /** Sends a signed command to one Mac. Returns the command id ("" if it could not be sent at all). The result comes back as an ack. */
    String send(final String mac, final String action, final String arg) {
        try {
            boolean ok = false;
            for (String a : ACTIONS) if (a.equals(action)) ok = true;
            if (!ok || (arg != null && arg.length() > 0 && !arg.matches("[a-z0-9_]{1,24}"))) return "";
            final JSONObject m = macs(ctx).optJSONObject(mac);
            if (m == null) return "";
            final String id = String.format("%016x", rnd.nextLong());
            final JSONObject cmd = new JSONObject().put("type", "cmd").put("v", 1).put("id", id).put("action", action)
                    .put("arg", arg == null || arg.length() == 0 ? JSONObject.NULL : arg).put("ts", System.currentTimeMillis() / 1000L);
            cmd.put("sig", DeckCrypto.sign(m.optString("secret"), cmd));
            final String url = base(ctx) + "/" + m.optString("prefix") + "-" + mac + "-cmd";
            Thread t = new Thread(new Runnable() { @Override public void run() {
                String err = null;
                try {
                    HttpURLConnection c = (HttpURLConnection) new URL(url).openConnection();
                    c.setConnectTimeout(10000); c.setReadTimeout(10000); c.setRequestMethod("POST"); c.setDoOutput(true);
                    OutputStream o = c.getOutputStream(); o.write(cmd.toString().getBytes("UTF-8")); o.close();
                    if (c.getResponseCode() != 200) err = "relay said " + c.getResponseCode();
                    c.disconnect();
                } catch (Throwable e) { err = "relay not reachable"; Log.w(TAG, "send: " + e); }
                if (err != null) try { sink.push(new JSONObject().put("type", "ack").put("mac", mac).put("id", id).put("ok", false).put("err", err).put("local", true).toString()); } catch (Exception e) { }
            } }, "deck-send");
            t.setDaemon(true); t.start();
            return id;
        } catch (Exception e) { Log.w(TAG, "send: " + e); return ""; }
    }
}

package com.chris.hello;

import android.content.Context;
import android.content.SharedPreferences;
import android.util.Log;

import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.ThreadFactory;

/**
 * Starting Spotify from the clock: the six recent tiles for the idle Play page, voice search, play on the clock and add to the queue.
 * Runs the Spotify calls on one background thread and pushes the answers to the page (window.__spRecents / __spSearch / __spAct); the
 * logic that decides what to show is in SpotifyStart (unit-tested). Nothing here can change anything but what is playing and the queue.
 */
final class StartFlow {
    private static final String TAG = "ClockStart";
    private static final long RECENTS_EVERY_MS = 10 * 60 * 1000;
    interface Sink { void js(String script); }

    private final Context ctx;
    private final Spotify sp;
    private final String clockName;
    private final Sink sink;
    private final ExecutorService exec = Executors.newSingleThreadExecutor(new ThreadFactory() {
        @Override public Thread newThread(Runnable r) { Thread t = new Thread(r, "spstart"); t.setDaemon(true); return t; } });
    private volatile boolean busy;
    private volatile long lastTry;

    StartFlow(Context ctx, Spotify sp, String clockName, Sink sink) { this.ctx = ctx; this.sp = sp; this.clockName = clockName; this.sink = sink; }

    static boolean validUri(String u) { return u != null && u.matches("spotify:(track|album|artist|playlist):[0-9A-Za-z]{8,40}"); }
    static boolean validKind(String k) { return "track".equals(k) || "album".equals(k) || "artist".equals(k) || "playlist".equals(k); }

    private static void put(JSONObject o, String k, Object v) { try { o.put(k, v); } catch (JSONException e) { /* not for these values */ } }
    private SharedPreferences prefs() { return ctx.getSharedPreferences("spstart", Context.MODE_PRIVATE); }
    private void push(String fn, JSONObject o) { sink.js("window." + fn + "&&window." + fn + "(" + o.toString() + ")"); }
    private static String why(Exception e) {
        String m = e.getMessage() == null ? "" : e.getMessage();
        if (e instanceof java.io.IOException) return "Spotify is not reachable";
        return m.startsWith("rate limited") ? "Spotify is busy, try again in a moment" : m.length() > 0 && m.length() < 100 ? m : "Spotify did not answer";
    }
    private static String httpWhy(int code) {
        return code == 429 ? "Spotify is busy, try again in a moment" : code == 403 ? "Spotify says no (is Premium active?)" : "Spotify said HTTP " + code;
    }

    // ---------------------------------------------------------------- search
    /** mode "any" (best of each type) or "songs" (songs only, for adding to the queue). Pushes __spSearch({heard, mode, query, rows} or {heard, mode, error}). */
    void search(final String text, final String mode) {
        exec.execute(new Runnable() { @Override public void run() {
            JSONObject out = new JSONObject();
            put(out, "heard", text); put(out, "mode", mode);
            try {
                String q = SpotifyStart.stripFiller(text);
                boolean songs = "songs".equals(mode);
                Spotify.Resp r = sp.search(q, songs ? "track" : "track,album,artist,playlist", songs ? 4 : 3);
                if (r.code != 200) put(out, "error", httpWhy(r.code));
                else { put(out, "query", q); put(out, "rows", SpotifyStart.rankSearch(new JSONObject(r.body), q, songs)); }
            } catch (Exception e) { Log.w(TAG, "search: " + e); put(out, "error", why(e)); }
            push("__spSearch", out);
        } });
    }

    // ---------------------------------------------------------------- play / queue
    private String clockDevice() throws Exception {
        Spotify.Resp r = sp.devicesRaw();
        return r.code == 200 ? SpotifyStart.pickDeviceId(new JSONObject(r.body), clockName) : null;
    }

    private void act(String what, String uri, boolean ok, String msg) {
        JSONObject o = new JSONObject();
        put(o, "what", what); put(o, "uri", uri); put(o, "ok", ok); put(o, "msg", msg);
        push("__spAct", o);
    }

    private static boolean accepted(int code) { return code == 200 || code == 202 || code == 204; }

    /** Plays on the clock's own speaker. A missing device or a 404 gets one retry after 2 s; an album or playlist that no longer holds the last song retries from its start. */
    void play(final String uri, final String kind, final String resume) {
        exec.execute(new Runnable() { @Override public void run() {
            try {
                String dev = clockDevice();
                if (dev == null) { Thread.sleep(2000); dev = clockDevice(); }
                if (dev == null) { act("play", uri, false, "The clock's speaker is not showing in Spotify yet. Try again in a minute."); return; }
                Spotify.Resp r = sp.playRaw(dev, SpotifyStart.playBody(uri, kind, resume));
                if ((r.code == 400 || r.code == 404) && resume.length() > 0 && !"track".equals(kind)) r = sp.playRaw(dev, SpotifyStart.playBody(uri, kind, ""));
                if (r.code == 404) { Thread.sleep(2000); r = sp.playRaw(dev, SpotifyStart.playBody(uri, kind, "")); }
                if (accepted(r.code)) { Log.i(TAG, "play " + kind + " HTTP " + r.code); act("play", uri, true, ""); }
                else { Log.w(TAG, "play HTTP " + r.code + " " + r.body); act("play", uri, false, r.code == 404 ? "The clock's speaker did not wake up. Try again." : httpWhy(r.code)); }
            } catch (Exception e) { Log.w(TAG, "play: " + e); act("play", uri, false, why(e)); }
        } });
    }

    /** Adds a song after what is playing now (on whichever device plays it). */
    void queue(final String uri) {
        exec.execute(new Runnable() { @Override public void run() {
            try {
                Spotify.Resp r = sp.queueAdd(uri);
                if (accepted(r.code)) { Log.i(TAG, "queue HTTP " + r.code); act("queue", uri, true, ""); }
                else act("queue", uri, false, r.code == 404 ? "Nothing is playing on a device right now" : httpWhy(r.code));
            } catch (Exception e) { Log.w(TAG, "queue: " + e); act("queue", uri, false, why(e)); }
        } });
    }

    // ---------------------------------------------------------------- recent tiles
    String cached() { return prefs().getString("json", ""); }

    /** Refreshes the six tiles (at most every 10 minutes unless forced); a failure keeps the old ones. Pushes __spRecents({tiles, at, signedIn[, error]}). */
    void recents(final boolean force) {
        long now = System.currentTimeMillis();
        if (busy || (!force && now - lastTry < RECENTS_EVERY_MS) || now - lastTry < 5000) return;
        busy = true; lastTry = now;
        exec.execute(new Runnable() { @Override public void run() {
            try {
                Spotify.Resp r = sp.recentlyPlayedRaw();
                JSONObject out = new JSONObject();
                put(out, "at", System.currentTimeMillis() / 1000);
                if (r.code == 401 || r.code == 403) {              // the stored token has no history permission yet (needs the one-time sign-in)
                    put(out, "signedIn", false); put(out, "tiles", new JSONArray());
                    Log.i(TAG, "recents: HTTP " + r.code + " (no history permission yet)");
                } else if (r.code == 200) {
                    put(out, "signedIn", true); put(out, "tiles", enrich(SpotifyStart.groupRecents(new JSONObject(r.body), 6)));
                    Log.i(TAG, "recents: ok");
                } else throw new Exception(httpWhy(r.code));
                prefs().edit().putString("json", out.toString()).commit();
                push("__spRecents", out);
            } catch (Exception e) {
                Log.w(TAG, "recents: " + e);
                try {
                    String c = cached();
                    JSONObject o = c.length() > 0 ? new JSONObject(c) : new JSONObject();
                    put(o, "error", why(e));
                    if (!o.has("tiles")) put(o, "tiles", new JSONArray());
                    push("__spRecents", o);
                } catch (Exception e2) { /* nothing to show */ }
            } finally { busy = false; }
        } });
    }

    /** Fills in names and covers that the history does not carry (artists, playlists), from a lookup that is remembered for good. */
    private JSONArray enrich(JSONArray tiles) throws Exception {
        JSONObject known = new JSONObject(prefs().getString("lookups", "{}"));
        boolean changed = false;
        for (int i = 0; i < tiles.length(); i++) {
            JSONObject t = tiles.getJSONObject(i);
            if (!t.optBoolean("lookup")) continue;
            String uri = t.optString("uri");
            JSONObject k = known.optJSONObject(uri);
            if (k == null) {
                try {
                    Spotify.Resp r = sp.lookup(uri);
                    if (r.code == 200) {
                        JSONObject j = new JSONObject(r.body);
                        k = new JSONObject(); put(k, "name", j.optString("name")); put(k, "art", SpotifyStart.bestImage(j.optJSONArray("images")));
                        put(known, uri, k); changed = true;
                    }
                } catch (Exception e) { Log.w(TAG, "lookup: " + e); }
            }
            if (k != null) {
                if (t.optString("name").length() == 0) put(t, "name", k.optString("name"));
                put(t, "art", k.optString("art"));
            }
            if (t.optString("name").length() == 0) put(t, "name", "playlist".equals(t.optString("type")) ? "Playlist" : "Artist");      // a failed lookup still gives a tappable tile
            put(t, "lookup", false);
        }
        if (changed) prefs().edit().putString("lookups", known.toString()).commit();
        return tiles;
    }
}

package com.chris.hello;

import android.content.Context;
import android.content.SharedPreferences;
import android.media.AudioAttributes;
import android.media.MediaPlayer;
import android.net.Uri;
import android.os.Handler;
import android.os.HandlerThread;
import android.util.Log;

import org.json.JSONArray;
import org.json.JSONObject;

import java.net.HttpURLConnection;
import java.net.URL;
import java.util.HashMap;
import java.util.Map;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

/**
 * Plays a Pocket Casts episode on the clock and drives the Now playing page exactly like the Spotify player does: it pushes the same
 * state object (window.__state), cover (__art) and queue (__queue), and answers the same commands (play, pause, prev, next, seek,
 * volume). For podcasts "prev" is back 15 s and "next" is forward 30 s; the queue sheet or the end of an episode moves to the next
 * episode in Pocket Casts' Up Next. The playing position is saved back to Pocket Casts through the Dell service every 15 s and on
 * pause, so the episode carries on from the same place in the phone app; a finished episode is marked played and leaves Up Next.
 */
final class PodcastPlayer {
    private static final String TAG = "ClockPodcastPlayer";
    private static final String UA = "Mozilla/5.0 (Linux; Android 8.1.0) ClockDisplay";
    interface Host {
        void js(String script);
        void spotifyPause();                  // another source started: stop Spotify
        void refreshLists();                  // the Dell has new positions: fetch the lists again
    }

    private final Context ctx;
    private final Podcasts lists;
    private final Host host;
    private final HandlerThread ht = new HandlerThread("podcast-player");
    private final Handler h;
    private final ExecutorService io = Executors.newSingleThreadExecutor();

    private MediaPlayer mp;
    private JSONObject cur;                   // the episode: id, podcast, title, show, art, url, dur
    private boolean prepared, wantPlay;
    private int durSec;
    private long lastPausedAt, lastSyncAt, lastPushAt, generation;
    private volatile boolean loaded, playing;
    private volatile long startedAt;
    private volatile float duck = 1f;
    private int vol;

    PodcastPlayer(Context ctx, Podcasts lists, Host host) {
        this.ctx = ctx; this.lists = lists; this.host = host;
        ht.start(); h = new Handler(ht.getLooper());
        vol = prefs().getInt("vol", 60);
    }

    private SharedPreferences prefs() { return ctx.getSharedPreferences("podcastplayer", Context.MODE_PRIVATE); }

    /** A podcast episode is loaded (playing or paused): it is the current source for the Now playing page. */
    boolean isLoaded() { return loaded; }
    boolean isPlaying() { return playing; }
    /** True for a few seconds after an episode starts, while Spotify's last "playing" answer may still be on its way out. */
    boolean justStarted() { return System.currentTimeMillis() - startedAt < 10000; }
    void duck(boolean on) { duck = on ? 0.04f : 1f; h.post(new Runnable() { @Override public void run() { applyVolume(); } }); }

    // ------------------------------------------------------------------ start

    /** Plays the episode with this id (from the Podcasts page or the queue). */
    void play(final String id) {
        final long gen = ++generation;
        io.execute(new Runnable() { @Override public void run() {
            try {
                JSONObject ep = lists.find(id);
                if (ep == null) { problem("That episode is no longer in your Pocket Casts lists"); return; }
                JSONObject copy = new JSONObject(ep.toString());
                int pos = ep.optInt("pos", 0);
                host.js("window.__state(" + stateJson(copy, pos, copy.optInt("dur", 0), true) + ")");             // show it at once while it loads
                String url = ep.optString("url", "");
                if (url.length() == 0) {
                    byte[] r = DellVoice.request("GET", ctx, "/podcasts/url?uuid=" + id, "application/json", null, 15000);
                    JSONObject o = new JSONObject(new String(r, "UTF-8"));
                    url = o.optString("url", "");
                    if (copy.optString("podcast").length() == 0) copy.put("podcast", o.optString("podcast", ""));
                }
                if (url.length() == 0) { problem("Pocket Casts has no audio address for this episode"); return; }
                final String finalUrl = resolve(url);
                if (gen != generation) return;
                final JSONObject fe = copy; final int fpos = pos;
                h.post(new Runnable() { @Override public void run() { if (gen == generation) startEpisode(fe, finalUrl, fpos); } });
            } catch (DellVoice.HttpFail e) {
                problem(e.code == 404 ? "Podcasts are not set up on the Dell" : "The Dell said: " + e.getMessage());
            } catch (java.io.IOException e) {
                problem(e.getClass().getSimpleName().equals("UnknownHostException") ? "No internet connection" : "Could not open the episode (" + e.getMessage() + ")");
            } catch (Exception e) { problem("Could not play this episode (" + e.getMessage() + ")"); }
        } });
    }

    private void startEpisode(JSONObject ep, String url, int posSec) {
        syncNow(false);
        releasePlayer();
        host.spotifyPause();
        cur = ep; loaded = true; startedAt = System.currentTimeMillis(); prepared = false; wantPlay = true; lastSyncAt = System.currentTimeMillis(); lastPushAt = 0;
        durSec = ep.optInt("dur", 0);
        final int startMs = Math.max(0, posSec) * 1000;
        try {
            mp = new MediaPlayer();
            mp.setAudioAttributes(new AudioAttributes.Builder().setUsage(AudioAttributes.USAGE_MEDIA).setContentType(AudioAttributes.CONTENT_TYPE_SPEECH).build());
            Map<String, String> hd = new HashMap<String, String>(); hd.put("User-Agent", UA);
            mp.setDataSource(ctx, Uri.parse(url), hd);
            mp.setOnPreparedListener(new MediaPlayer.OnPreparedListener() { @Override public void onPrepared(MediaPlayer m) {
                prepared = true;
                if (m.getDuration() > 0) durSec = m.getDuration() / 1000;
                applyVolume();
                if (startMs > 5000 && startMs < m.getDuration() - 5000) m.seekTo(startMs); else if (wantPlay) { m.start(); playing = true; }
                push(true);
            } });
            mp.setOnSeekCompleteListener(new MediaPlayer.OnSeekCompleteListener() { @Override public void onSeekComplete(MediaPlayer m) {
                if (wantPlay && !m.isPlaying()) { m.start(); playing = true; }
                push(true);
            } });
            mp.setOnCompletionListener(new MediaPlayer.OnCompletionListener() { @Override public void onCompletion(MediaPlayer m) { finishEpisode(); } });
            mp.setOnErrorListener(new MediaPlayer.OnErrorListener() { @Override public boolean onError(MediaPlayer m, int what, int extra) {
                Log.w(TAG, "player error " + what + "/" + extra);
                problem("The episode stopped (player error " + what + "/" + extra + ")");
                h.post(new Runnable() { @Override public void run() { unload(false); } });
                return true;
            } });
            mp.prepareAsync();
        } catch (Exception e) { problem("Could not play this episode (" + e.getMessage() + ")"); unload(false); return; }
        pushQueueAndCover();
        final long gen = generation;
        h.postDelayed(new Runnable() { @Override public void run() {
            if (gen == generation && loaded && !prepared) { problem("The episode took too long to start"); unload(false); }
        } }, 45000);
        h.removeCallbacks(tick); h.postDelayed(tick, 1000);
    }

    // ------------------------------------------------------------------ commands (same names the page sends for Spotify)

    void command(final String c, final String arg) {
        h.post(new Runnable() { @Override public void run() {
            if (!loaded || mp == null) return;
            try {
                if ("play".equals(c)) { wantPlay = true; if (prepared && !mp.isPlaying()) { mp.start(); playing = true; } }
                else if ("pause".equals(c)) { wantPlay = false; if (prepared && mp.isPlaying()) mp.pause(); playing = false; lastPausedAt = System.currentTimeMillis(); syncNow(true); }
                else if ("prev".equals(c)) seekBy(-15);
                else if ("next".equals(c)) seekBy(30);
                else if ("seek".equals(c)) { int ms = Integer.parseInt(arg); if (prepared) mp.seekTo(Math.max(0, ms)); }
                else if ("volume".equals(c)) { vol = Math.max(0, Math.min(100, Integer.parseInt(arg))); prefs().edit().putInt("vol", vol).apply(); applyVolume(); }
            } catch (Exception e) { Log.w(TAG, "cmd " + c + ": " + e); }
            push(true);
        } });
    }

    private void seekBy(int sec) {
        if (!prepared) return;
        int target = mp.getCurrentPosition() + sec * 1000;
        if (target >= mp.getDuration() - 1500) { finishEpisode(); return; }
        mp.seekTo(Math.max(0, target));
    }

    private void applyVolume() { if (mp != null) { float v = vol / 100f * duck; try { mp.setVolume(v, v); } catch (Exception e) { } } }

    // ------------------------------------------------------------------ ticking, state, sync

    private final Runnable tick = new Runnable() { @Override public void run() {
        if (!loaded) return;
        long now = System.currentTimeMillis();
        if (playing && now - lastPushAt >= 3000) push(false);
        if (playing && now - lastSyncAt >= 15000) syncNow(false);
        if (!playing && prepared && lastPausedAt > 0 && now - lastPausedAt > 30 * 60 * 1000) { unload(true); return; }       // paused for half an hour: let go
        h.postDelayed(this, 1000);
    } };

    private int positionSec() { try { return prepared && mp != null ? mp.getCurrentPosition() / 1000 : cur == null ? 0 : cur.optInt("pos", 0); } catch (Exception e) { return 0; } }

    private String stateJson(JSONObject ep, int posSec, int dur, boolean isPlaying) {
        try {
            JSONObject o = new JSONObject();
            o.put("id", "pc:" + ep.optString("id")); o.put("title", ep.optString("title")); o.put("artist", ep.optString("show")); o.put("album", "Podcast");
            o.put("duration", Math.max(1, dur)); o.put("progress", posSec); o.put("playing", isPlaying);
            o.put("device", "Smart Clock"); o.put("supportsVolume", true); o.put("volume", vol); o.put("kind", "podcast");
            return o.toString();
        } catch (Exception e) { return "{idle:true}"; }
    }

    private void push(boolean force) {
        if (!loaded || cur == null) return;
        lastPushAt = System.currentTimeMillis();
        host.js("window.__state(" + stateJson(cur, positionSec(), durSec > 0 ? durSec : cur.optInt("dur", 0), playing || (!prepared && wantPlay)) + ")");
    }

    private void pushQueueAndCover() {
        if (cur == null) return;
        final String id = "pc:" + cur.optString("id"), art = cur.optString("art", "");
        JSONArray q = new JSONArray();
        try {
            JSONArray raw = lists.queueWithout(cur.optString("id"));
            for (int i = 0; i < raw.length(); i++) {
                JSONObject e = raw.getJSONObject(i);
                JSONObject t = new JSONObject();
                t.put("id", e.optString("id")); t.put("title", e.optString("title")); t.put("artist", e.optString("show")); t.put("album", ""); t.put("artUrl", e.optString("art"));
                q.put(t);
            }
        } catch (Exception e) { }
        host.js("window.__queue(" + JSONObject.quote(id) + "," + q.toString() + ")");
        if (art.length() > 0) io.execute(new Runnable() { @Override public void run() {
            try { host.js("window.__art(" + JSONObject.quote(id) + "," + JSONObject.quote(Spotify.coverDataUrl(art)) + ")"); }
            catch (Exception e) { Log.w(TAG, "cover: " + e); }
        } });
    }

    /** Saves the position to Pocket Casts (through the Dell), in the background. */
    private void syncNow(boolean refresh) {
        final JSONObject ep = cur;
        if (ep == null || !loaded) return;
        lastSyncAt = System.currentTimeMillis();
        final int pos = positionSec();
        final String podcast = ep.optString("podcast"), id = ep.optString("id");
        if (podcast.length() == 0 || pos <= 0) return;
        final boolean again = refresh;
        io.execute(new Runnable() { @Override public void run() {
            try {
                DellVoice.request("POST", ctx, "/podcasts/progress", "application/json",
                        new JSONObject().put("podcast", podcast).put("episode", id).put("position", pos).toString().getBytes("UTF-8"), 15000);
                if (again) host.refreshLists();
            } catch (Throwable e) { Log.w(TAG, "save position: " + e); }
        } });
    }

    private void finishEpisode() {
        final JSONObject ep = cur;
        if (ep == null) return;
        final String podcast = ep.optString("podcast"), id = ep.optString("id");
        io.execute(new Runnable() { @Override public void run() {
            try {
                if (podcast.length() > 0) DellVoice.request("POST", ctx, "/podcasts/done", "application/json",
                        new JSONObject().put("podcast", podcast).put("episode", id).toString().getBytes("UTF-8"), 15000);
            } catch (Throwable e) { Log.w(TAG, "mark played: " + e); }
            host.refreshLists();
        } });
        lists.dropLocal(id);
        JSONArray next = lists.queueWithout(id);
        String nextId = next.length() > 0 ? next.optJSONObject(0).optString("id") : "";
        releasePlayer(); loaded = false; playing = false; cur = null;
        if (nextId.length() > 0) play(nextId);
        else host.js("window.__state({idle:true})");
    }

    private void releasePlayer() {
        playing = false; prepared = false;
        if (mp != null) { try { mp.reset(); } catch (Exception e) { } try { mp.release(); } catch (Exception e) { } mp = null; }
    }

    /** Lets go of the player. save: store the position first. Another source (Spotify) is taking over, or an error happened. */
    private void unload(boolean idleState) {
        syncNow(true);
        generation++;
        releasePlayer(); loaded = false; cur = null;
        if (idleState) host.js("window.__state({idle:true})");
    }

    /** The Activity is going away: save the place, let go of the player and end the threads. */
    void shutdown() {
        h.post(new Runnable() { @Override public void run() {
            try { if (loaded) unload(false); else releasePlayer(); } catch (Exception e) { Log.w(TAG, "shutdown: " + e); }
            ht.quitSafely();
        } });
        io.shutdown();
    }

    /** Spotify (or anything else) started playing: stop here and keep the place. */
    void yieldToSpotify() { h.post(new Runnable() { @Override public void run() { if (loaded) unload(false); } }); }

    private void problem(String msg) {
        Log.w(TAG, msg);
        host.js("window.__status(" + JSONObject.quote(msg) + ",true)");
        h.postDelayed(new Runnable() { @Override public void run() { host.js("window.__status('',false)"); } }, 9000);
    }

    // ------------------------------------------------------------------ stream address

    /** Follows redirects ourselves, upgrading http to https (the app does not allow cleartext), and returns the final address. */
    static String resolve(String start) throws Exception {
        String u = start;
        for (int hop = 0; hop < 10; hop++) {
            if (u.startsWith("http://")) u = "https://" + u.substring(7);
            HttpURLConnection c = (HttpURLConnection) new URL(u).openConnection();
            try {
                c.setInstanceFollowRedirects(false);
                c.setConnectTimeout(10000); c.setReadTimeout(10000);
                c.setRequestProperty("User-Agent", UA); c.setRequestProperty("Range", "bytes=0-0");
                int code = c.getResponseCode();
                String loc = c.getHeaderField("Location");
                if (code >= 300 && code < 400 && loc != null) { u = new URL(new URL(u), loc).toString(); continue; }
                if (code == 200 || code == 206) return u;
                throw new Exception("HTTP " + code);
            } finally { c.disconnect(); }
        }
        throw new Exception("too many redirects");
    }
}

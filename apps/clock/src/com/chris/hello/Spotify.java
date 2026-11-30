package com.chris.hello;

import android.content.Context;
import android.content.SharedPreferences;
import android.util.Base64;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.ByteArrayOutputStream;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.net.URLEncoder;
import java.util.HashMap;
import java.util.Map;

/**
 * Spotify Web API client (PKCE refresh-token flow, no client secret) + LRCLIB lyrics.
 * Blocking calls; MainActivity runs them on one worker thread.
 */
final class Spotify {
    static final String API = "https://api.spotify.com/v1";
    private static final String TOKEN_URL = "https://accounts.spotify.com/api/token";
    private static final String UA = "ClockDisplay/1.0 (personal Lenovo Smart Clock project)";

    private final SharedPreferences prefs;
    private final String clientId;
    private String refreshToken;
    private final TokenSwap swap;                 // candidate-then-promote token choice (see TokenSwap)
    private String seenCandidate = "";
    /** Set by SpotifyReceiver: the next call fetches a fresh access token at once (so a new refresh token is tried now, not in an hour). */
    static volatile boolean expireNow;
    private String accessToken;
    private long accessExpiresAt;
    /** Epoch millis before which no API call should be made (429 Retry-After). */
    long backoffUntil;

    Spotify(Context ctx, String clientId, String seedRefreshToken) {
        this.prefs = ctx.getSharedPreferences("spotify", Context.MODE_PRIVATE);
        this.clientId = clientId;
        // A rotated token saved at runtime wins, unless the APK was rebuilt with a different seed token.
        String seedTag = Integer.toHexString(seedRefreshToken == null ? 0 : seedRefreshToken.hashCode());
        if (!seedTag.equals(prefs.getString("seed_tag", ""))) {
            prefs.edit().putString("seed_tag", seedTag).putString("refresh", seedRefreshToken == null ? "" : seedRefreshToken).apply();
        }
        this.refreshToken = prefs.getString("refresh", "");
        this.swap = new TokenSwap(refreshToken);
    }

    /** A new refresh token pushed over adb (SpotifyReceiver). It is only a candidate until a refresh with it works. */
    static void saveCandidate(Context c, String token) {
        c.getSharedPreferences("spotify", Context.MODE_PRIVATE).edit().putString("candidate", token).apply();
        expireNow = true;
    }

    /** One line for the log view: how the token swap is going (empty when there is none). */
    String tokenNote() { return swap.note(); }

    boolean configured() { return clientId != null && clientId.length() > 0 && refreshToken != null && refreshToken.length() > 0; }

    static final class Resp {
        int code; String body; byte[] raw; int retryAfter;
    }

    private static byte[] readAll(InputStream in) throws Exception {
        if (in == null) return new byte[0];
        ByteArrayOutputStream out = new ByteArrayOutputStream();
        byte[] b = new byte[8192]; int n;
        while ((n = in.read(b)) > 0) out.write(b, 0, n);
        in.close();
        return out.toByteArray();
    }

    static Resp http(String method, String url, String contentType, byte[] body, String bearer) throws Exception {
        HttpURLConnection c = (HttpURLConnection) new URL(url).openConnection();
        c.setConnectTimeout(8000); c.setReadTimeout(12000);
        c.setRequestMethod(method);
        c.setRequestProperty("User-Agent", UA);
        if (bearer != null) c.setRequestProperty("Authorization", "Bearer " + bearer);
        if (body != null) {
            c.setDoOutput(true);
            if (contentType != null) c.setRequestProperty("Content-Type", contentType);
            c.setFixedLengthStreamingMode(body.length);
            OutputStream o = c.getOutputStream(); o.write(body); o.close();
        } else if ("PUT".equals(method) || "POST".equals(method)) {
            c.setDoOutput(true);
            c.setFixedLengthStreamingMode(0);
        }
        Resp r = new Resp();
        r.code = c.getResponseCode();
        try { r.retryAfter = Integer.parseInt(c.getHeaderField("Retry-After")); } catch (Exception e) { r.retryAfter = 0; }
        InputStream in = r.code >= 400 ? c.getErrorStream() : c.getInputStream();
        r.raw = readAll(in);
        r.body = new String(r.raw, "UTF-8");
        c.disconnect();
        return r;
    }

    private void refresh() throws Exception {
        String cand = prefs.getString("candidate", "");
        if (cand.length() > 0 && !cand.equals(seenCandidate)) { seenCandidate = cand; swap.setCandidate(cand); }
        Exception last = null;
        for (String tok : swap.order()) {
            String form = "grant_type=refresh_token&client_id=" + URLEncoder.encode(clientId, "UTF-8")
                    + "&refresh_token=" + URLEncoder.encode(tok, "UTF-8");
            Resp r = http("POST", TOKEN_URL, "application/x-www-form-urlencoded", form.getBytes("UTF-8"), null);
            if (r.code != 200) {
                Exception e = new Exception("token refresh HTTP " + r.code + " " + r.body);
                if (r.code != 400 && r.code != 401) throw e;           // Spotify busy or down: not the token's fault, so it does not count against a candidate
                swap.result(tok, false); saveSwap(); last = e;
                continue;                                              // a failed candidate falls back to the old token in the same call
            }
            swap.result(tok, true);
            JSONObject j = new JSONObject(r.body);
            accessToken = j.getString("access_token");
            accessExpiresAt = System.currentTimeMillis() + (j.optLong("expires_in", 3600) - 60) * 1000L;
            swap.rotate(tok, j.optString("refresh_token", ""));
            saveSwap();
            return;
        }
        throw last != null ? last : new Exception("no refresh token");
    }

    /** Keeps the stored tokens in step with TokenSwap: the active token, and the candidate only while it is still pending. */
    private void saveSwap() {
        refreshToken = swap.active();
        SharedPreferences.Editor e = prefs.edit().putString("refresh", refreshToken);
        if (!swap.hasCandidate()) { e.remove("candidate"); seenCandidate = ""; }
        e.apply();
    }

    private String token() throws Exception {
        if (expireNow) { expireNow = false; accessToken = null; }
        if (accessToken == null || System.currentTimeMillis() >= accessExpiresAt) refresh();
        return accessToken;
    }

    /** Authenticated API call; retries once on 401 with a fresh token. */
    Resp api(String method, String path, String jsonBody) throws Exception {
        long wait = backoffUntil - System.currentTimeMillis();
        if (wait > 0) throw new Exception("rate limited, " + (wait / 1000) + "s left");
        byte[] b = jsonBody == null ? null : jsonBody.getBytes("UTF-8");
        Resp r = http(method, API + path, "application/json", b, token());
        if (r.code == 401) { accessToken = null; r = http(method, API + path, "application/json", b, token()); }
        if (r.code == 429) backoffUntil = System.currentTimeMillis() + Math.max(2, r.retryAfter) * 1000L;
        return r;
    }

    /** The up-next list: Spotify's queue (what plays after the current song). Never null; empty when there is nothing queued. */
    JSONArray queue() throws Exception {
        Resp r = api("GET", "/me/player/queue", null);
        if (r.code == 204 || r.body.length() == 0) return new JSONArray();
        if (r.code != 200) throw new Exception("queue HTTP " + r.code);
        return parseQueue(r.body);
    }

    /** Spotify queue response -> [{id,title,artist,album,artUrl}], at most 30 entries. Pure function (tested on a desktop JVM). */
    static JSONArray parseQueue(String body) throws Exception {
        JSONArray out = new JSONArray();
        JSONArray q = new JSONObject(body).optJSONArray("queue");
        if (q == null) return out;
        for (int i = 0; i < q.length() && out.length() < 30; i++) {
            JSONObject item = q.optJSONObject(i);
            if (item == null) continue;
            JSONObject album = item.optJSONObject("album"), show = item.optJSONObject("show");
            String artists = "";
            JSONArray ar = item.optJSONArray("artists");
            if (ar != null) for (int k = 0; k < ar.length(); k++) { JSONObject a1 = ar.optJSONObject(k); if (a1 != null) artists += (artists.length() > 0 ? ", " : "") + a1.optString("name"); }
            if (artists.length() == 0 && show != null) artists = show.optString("publisher");
            JSONObject o = new JSONObject();
            o.put("id", item.optString("id", item.optString("name")));
            o.put("title", item.optString("name"));
            o.put("artist", artists);
            o.put("album", album != null ? album.optString("name") : (show != null ? show.optString("name") : ""));
            JSONArray imgs = album != null ? album.optJSONArray("images") : (item.optJSONArray("images") != null ? item.optJSONArray("images") : (show != null ? show.optJSONArray("images") : null));
            String best = null; int bestW = 0;                      // smallest picture that is at least 64 px wide (Spotify's 64 px one), else the largest
            if (imgs != null) for (int k = 0; k < imgs.length(); k++) {
                JSONObject im = imgs.optJSONObject(k); if (im == null) continue;
                int w = im.optInt("width", 0);
                boolean better = best == null || (bestW < 64 ? w > bestW : (w >= 64 && w < bestW));
                if (better) { best = im.optString("url"); bestW = w; }
            }
            if (best != null) o.put("artUrl", best);
            out.put(o);
        }
        return out;
    }

    /** Snapshot of /me/player as the JSON the web UI expects, or null for "nothing playing". */
    JSONObject playerState() throws Exception {
        Resp r = api("GET", "/me/player?additional_types=episode", null);
        if (r.code == 204 || r.body.length() == 0) return null;
        if (r.code != 200) throw new Exception("player HTTP " + r.code);
        JSONObject p = new JSONObject(r.body);
        JSONObject item = p.optJSONObject("item");
        if (item == null) return null;
        JSONObject o = new JSONObject();
        o.put("id", item.optString("id", item.optString("name")));
        o.put("title", item.optString("name"));
        JSONObject album = item.optJSONObject("album");
        JSONObject show = item.optJSONObject("show");
        String artists = "";
        JSONArray ar = item.optJSONArray("artists");
        if (ar != null) for (int i = 0; i < ar.length(); i++) artists += (i > 0 ? ", " : "") + ar.getJSONObject(i).optString("name");
        if (artists.length() == 0 && show != null) artists = show.optString("publisher");
        o.put("artist", artists);
        o.put("album", album != null ? album.optString("name") : (show != null ? show.optString("name") : ""));
        o.put("duration", item.optLong("duration_ms") / 1000.0);
        o.put("progress", p.optLong("progress_ms") / 1000.0);
        o.put("playing", p.optBoolean("is_playing"));
        o.put("shuffle", p.optBoolean("shuffle_state"));
        o.put("repeat", p.optString("repeat_state", "off"));
        JSONObject d = p.optJSONObject("device");
        if (d != null) {
            o.put("device", d.optString("name"));
            o.put("deviceId", d.optString("id"));
            boolean hasVol = !d.isNull("volume_percent") && d.optBoolean("supports_volume", true);
            o.put("supportsVolume", hasVol);
            if (hasVol) o.put("volume", d.optInt("volume_percent"));
        }
        // cover URL, picked for the 400px tile: smallest image >= 400px (Spotify's 640), else the largest
        JSONArray imgs = null;
        if (album != null) imgs = album.optJSONArray("images");
        else if (item.optJSONArray("images") != null) imgs = item.optJSONArray("images");
        else if (show != null) imgs = show.optJSONArray("images");
        String best = null; int bestW = 0;
        if (imgs != null) for (int i = 0; i < imgs.length(); i++) {
            JSONObject im = imgs.getJSONObject(i); int w = im.optInt("width", 0);
            boolean better = best == null || (bestW < 400 ? w > bestW : (w >= 400 && w < bestW));
            if (better) { best = im.optString("url"); bestW = w; }
        }
        if (best != null) o.put("artUrl", best);
        return o;
    }

    JSONArray devices() throws Exception {
        Resp r = api("GET", "/me/player/devices", null);
        if (r.code != 200) throw new Exception("devices HTTP " + r.code);
        JSONArray in = new JSONObject(r.body).optJSONArray("devices"), out = new JSONArray();
        if (in != null) for (int i = 0; i < in.length(); i++) {
            JSONObject d = in.getJSONObject(i), o = new JSONObject();
            o.put("id", d.optString("id")); o.put("n", d.optString("name")); o.put("t", d.optString("type"));
            o.put("v", !d.isNull("volume_percent") && d.optBoolean("supports_volume", true));
            o.put("sel", d.optBoolean("is_active"));
            out.put(o);
        }
        return out;
    }

    private static String dev(String deviceId, String sep) throws Exception {
        return deviceId != null && deviceId.length() > 0 ? sep + "device_id=" + URLEncoder.encode(deviceId, "UTF-8") : "";
    }

    // ---- start from the clock (StartFlow): search, devices, history, lookups, play, queue ----
    Resp search(String q, String types, int limit) throws Exception { return api("GET", "/search?q=" + URLEncoder.encode(q, "UTF-8") + "&type=" + types + "&limit=" + limit, null); }
    Resp devicesRaw() throws Exception { return api("GET", "/me/player/devices", null); }
    Resp recentlyPlayedRaw() throws Exception { return api("GET", "/me/player/recently-played?limit=50", null); }
    /** Name and pictures of an artist or playlist from its uri (spotify:artist:ID / spotify:playlist:ID). */
    Resp lookup(String uri) throws Exception {
        String[] p = uri.split(":");
        if (p.length == 3 && "artist".equals(p[1])) return api("GET", "/artists/" + p[2], null);
        if (p.length == 3 && "playlist".equals(p[1])) return api("GET", "/playlists/" + p[2] + "?fields=name,images", null);
        throw new Exception("cannot look up " + uri);
    }
    Resp playRaw(String deviceId, JSONObject body) throws Exception { return api("PUT", "/me/player/play" + dev(deviceId, "?"), body.toString()); }
    Resp queueAdd(String uri) throws Exception { return api("POST", "/me/player/queue?uri=" + URLEncoder.encode(uri, "UTF-8"), null); }

    int command(String cmd, String arg, String deviceId) throws Exception {
        String dq = (deviceId != null && deviceId.length() > 0) ? "device_id=" + URLEncoder.encode(deviceId, "UTF-8") : "";
        if ("play".equals(cmd)) return api("PUT", "/me/player/play" + (dq.length() > 0 ? "?" + dq : ""), null).code;
        if ("pause".equals(cmd)) return api("PUT", "/me/player/pause" + (dq.length() > 0 ? "?" + dq : ""), null).code;
        if ("next".equals(cmd)) return api("POST", "/me/player/next" + (dq.length() > 0 ? "?" + dq : ""), null).code;
        if ("prev".equals(cmd)) return api("POST", "/me/player/previous" + (dq.length() > 0 ? "?" + dq : ""), null).code;
        if ("shuffle_on".equals(cmd) || "shuffle_off".equals(cmd))
            return api("PUT", "/me/player/shuffle?state=" + ("shuffle_on".equals(cmd) ? "true" : "false") + (dq.length() > 0 ? "&" + dq : ""), null).code;
        if ("repeat_off".equals(cmd) || "repeat_context".equals(cmd) || "repeat_track".equals(cmd))
            return api("PUT", "/me/player/repeat?state=" + cmd.substring(7) + (dq.length() > 0 ? "&" + dq : ""), null).code;
        if ("seek".equals(cmd)) {
            return api("PUT", "/me/player/seek?position_ms=" + arg + (dq.length() > 0 ? "&" + dq : ""), null).code;
        }
        if ("volume".equals(cmd)) {
            return api("PUT", "/me/player/volume?volume_percent=" + arg + (dq.length() > 0 ? "&" + dq : ""), null).code;
        }
        if ("transfer".equals(cmd)) {
            JSONObject b = new JSONObject();
            b.put("device_ids", new JSONArray().put(arg)); b.put("play", true);
            return api("PUT", "/me/player", b.toString()).code;
        }
        return -1;
    }

    /** Cover as a data: URL so the page can read its pixels without CORS trouble. */
    static String coverDataUrl(String url) throws Exception {
        Resp r = http("GET", url, null, null, null);
        if (r.code != 200 || r.raw.length == 0) throw new Exception("cover HTTP " + r.code);
        return "data:image/jpeg;base64," + Base64.encodeToString(r.raw, Base64.NO_WRAP);
    }

    // ---- lyrics (LRCLIB, unofficial community service; synced lines only) ----
    private static final Map<String, JSONArray> lyricCache = new HashMap<String, JSONArray>();

    static synchronized JSONArray lyrics(String id, String title, String artist, String album, double duration) {
        if (lyricCache.containsKey(id)) return lyricCache.get(id);
        JSONArray lines = new JSONArray();
        try {
            String q = "track_name=" + URLEncoder.encode(title, "UTF-8") + "&artist_name=" + URLEncoder.encode(artist.split(", ")[0], "UTF-8")
                    + "&album_name=" + URLEncoder.encode(album, "UTF-8") + "&duration=" + Math.round(duration);
            Resp r = http("GET", "https://lrclib.net/api/get?" + q, null, null, null);
            String synced = null, plain = null;
            if (r.code == 200) {
                JSONObject lj = new JSONObject(r.body);
                synced = lj.optString("syncedLyrics", ""); plain = lj.optString("plainLyrics", "");
            }
            if (synced == null || synced.length() == 0) {
                Resp s = http("GET", "https://lrclib.net/api/search?track_name=" + URLEncoder.encode(title, "UTF-8")
                        + "&artist_name=" + URLEncoder.encode(artist.split(", ")[0], "UTF-8"), null, null, null);
                if (s.code == 200) {
                    JSONArray a = new JSONArray(s.body);
                    for (int i = 0; i < a.length() && (synced == null || synced.length() == 0); i++) {
                        JSONObject c = a.getJSONObject(i);
                        if (Math.abs(c.optDouble("duration", 0) - duration) > 3) continue;
                        if (c.optString("syncedLyrics", "").length() > 0) synced = c.getString("syncedLyrics");
                        else if ((plain == null || plain.length() == 0) && c.optString("plainLyrics", "").length() > 0) plain = c.getString("plainLyrics");
                    }
                }
            }
            if (synced != null && synced.length() > 0) lines = parseLrc(synced);
            if (lines.length() == 0 && plain != null && plain.length() > 0) lines = parsePlain(plain);   // time -1 = not synced
        } catch (Exception e) { return null; }     // network error: do not cache, try again next time
        if (lyricCache.size() > 40) lyricCache.clear();
        lyricCache.put(id, lines);
        return lines;
    }

    static JSONArray parsePlain(String text) throws Exception {
        JSONArray out = new JSONArray();
        for (String line : text.split("\n")) { line = line.trim(); if (line.length() > 0) out.put(new JSONArray().put(-1).put(line)); }
        return out;
    }

    static JSONArray parseLrc(String lrc) throws Exception {
        JSONArray out = new JSONArray();
        for (String line : lrc.split("\n")) {
            int e = line.indexOf(']');
            if (line.length() < 10 || line.charAt(0) != '[' || e < 0) continue;
            String ts = line.substring(1, e), text = line.substring(e + 1).trim();
            String[] mmss = ts.split(":");
            if (mmss.length != 2 || text.length() == 0) continue;
            try {
                double t = Integer.parseInt(mmss[0]) * 60 + Double.parseDouble(mmss[1]);
                out.put(new JSONArray().put(t).put(text));
            } catch (NumberFormatException nfe) { /* tag line like [ar:...] */ }
        }
        return out;
    }
}

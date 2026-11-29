package com.chris.hello;

import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

import java.util.Locale;

/**
 * Pure logic for starting Spotify from the clock (no Android types, unit-tested on the desktop): cleaning what was said, ranking search
 * results into at most four rows, turning "recently played" into six distinct album/playlist/artist tiles, finding the clock among the
 * Spotify devices and building the play request. The network and the pushes to the page are in StartFlow.
 */
final class SpotifyStart {
    private SpotifyStart() { }

    // longest first, so "i want to listen to" wins over "listen to"
    private static final String[] FILLER = {"i want to listen to", "i want to hear", "can you", "could you", "listen to", "put on", "please", "play", "queue", "add", "put"};

    private static void put(JSONObject o, String k, Object v) { try { o.put(k, v); } catch (JSONException e) { /* cannot happen for these values */ } }

    /** Drops leading filler words ("play", "queue", "can you" ...) and a trailing "please" from what was heard; the rest keeps its case. */
    static String stripFiller(String heard) {
        String t = heard == null ? "" : heard.trim();
        if (t.length() == 0) return "";
        String s = t;
        boolean again = true;
        while (again) {
            again = false;
            String low = s.toLowerCase(Locale.ROOT);
            for (String f : FILLER) {
                if (low.startsWith(f + " ")) { s = s.substring(f.length() + 1).trim(); again = true; break; }
            }
        }
        s = trimTail(s);
        if (s.toLowerCase(Locale.ROOT).endsWith("please") && (s.length() == 6 || !Character.isLetterOrDigit(s.charAt(s.length() - 7)))) s = trimTail(s.substring(0, s.length() - 6));
        return s.length() == 0 ? t : s;
    }

    private static String trimTail(String s) {
        int e = s.length();
        while (e > 0 && " ,.!?;:".indexOf(s.charAt(e - 1)) >= 0) e--;
        return s.substring(0, e).trim();
    }

    private static String normalize(String s) {
        return s == null ? "" : s.toLowerCase(Locale.ROOT).replaceAll("[^a-z0-9]+", " ").trim();
    }

    /** The smallest picture at least 300 px wide, else the largest, else "". */
    static String bestImage(JSONArray images) {
        String big = "", small = "";
        int bigW = Integer.MAX_VALUE, maxW = -1;
        if (images != null) for (int i = 0; i < images.length(); i++) {
            JSONObject im = images.optJSONObject(i);
            if (im == null) continue;
            int w = im.optInt("width", 0);
            if (w >= 300 && w < bigW) { bigW = w; big = im.optString("url"); }
            if (w > maxW) { maxW = w; small = im.optString("url"); }
        }
        return big.length() > 0 ? big : small;
    }

    private static JSONObject first(JSONObject s, String key) {
        JSONObject o = s.optJSONObject(key);
        JSONArray a = o == null ? null : o.optJSONArray("items");
        if (a != null) for (int i = 0; i < a.length(); i++) { JSONObject x = a.optJSONObject(i); if (x != null) return x; }
        return null;
    }

    private static String names(JSONArray artists, boolean all) {
        StringBuilder b = new StringBuilder();
        if (artists != null) for (int i = 0; i < artists.length(); i++) {
            JSONObject a = artists.optJSONObject(i);
            if (a == null || a.optString("name").length() == 0) continue;
            if (b.length() > 0) b.append(", ");
            b.append(a.optString("name"));
            if (!all) break;
        }
        return b.toString();
    }

    private static JSONObject row(String kind, JSONObject x, String sub, String art) {
        JSONObject r = new JSONObject();
        put(r, "kind", kind); put(r, "uri", x.optString("uri")); put(r, "name", x.optString("name")); put(r, "sub", sub); put(r, "art", art);
        put(r, "queue", "track".equals(kind));
        return r;
    }

    private static JSONObject trackRow(JSONObject t) {
        JSONObject al = t.optJSONObject("album");
        return row("track", t, "Song · " + names(t.optJSONArray("artists"), true), bestImage(al == null ? null : al.optJSONArray("images")));
    }

    /**
     * At most four rows. Mixed: the best of each type, an artist whose name equals what was heard first, then song, album, playlist, then any other
     * artist. Songs only: the first four songs. Null entries (Spotify returns them in playlists) and empty types are skipped.
     */
    static JSONArray rankSearch(JSONObject s, String heard, boolean songsOnly) {
        JSONArray out = new JSONArray();
        if (s == null) return out;
        if (songsOnly) {
            JSONObject o = s.optJSONObject("tracks");
            JSONArray a = o == null ? null : o.optJSONArray("items");
            if (a != null) for (int i = 0; i < a.length() && out.length() < 4; i++) { JSONObject t = a.optJSONObject(i); if (t != null) out.put(trackRow(t)); }
            return out;
        }
        JSONObject artist = first(s, "artists"), track = first(s, "tracks"), album = first(s, "albums"), pl = first(s, "playlists");
        boolean exact = artist != null && normalize(heard).length() > 0 && normalize(artist.optString("name")).equals(normalize(heard));
        JSONObject ar = artist == null ? null : row("artist", artist, "Artist", bestImage(artist.optJSONArray("images")));
        if (exact) out.put(ar);
        if (track != null) out.put(trackRow(track));
        if (album != null) out.put(row("album", album, "Album · " + names(album.optJSONArray("artists"), false), bestImage(album.optJSONArray("images"))));
        if (pl != null) {
            JSONObject ow = pl.optJSONObject("owner");
            String owner = ow == null ? "" : ow.optString("display_name");
            out.put(row("playlist", pl, "Playlist" + (owner.length() > 0 ? " · " + owner : ""), bestImage(pl.optJSONArray("images"))));
        }
        if (ar != null && !exact) out.put(ar);
        return out;
    }

    private static JSONObject tile(String type, String uri, String name, String sub, String art, String resume, boolean lookup) {
        JSONObject t = new JSONObject();
        put(t, "type", type); put(t, "uri", uri); put(t, "name", name); put(t, "sub", sub); put(t, "art", art); put(t, "resume", resume); put(t, "lookup", lookup);
        return t;
    }

    /**
     * The newest `limit` distinct things played, from /me/player/recently-played (newest first). The context says what a song was played from;
     * no context, or one that is not an album, playlist or artist (Liked Songs, a queue), counts as the song's album. Playlist and artist tiles
     * have lookup=true: their cover (and a playlist's name) still have to be fetched.
     */
    static JSONArray groupRecents(JSONObject recent, int limit) {
        JSONArray out = new JSONArray();
        JSONArray items = recent == null ? null : recent.optJSONArray("items");
        if (items == null) return out;
        java.util.HashSet<String> seen = new java.util.HashSet<String>();
        for (int i = 0; i < items.length() && out.length() < limit; i++) {
            JSONObject it = items.optJSONObject(i), tr = it == null ? null : it.optJSONObject("track");
            if (tr == null) continue;
            String song = tr.optString("uri");
            JSONObject ctx = it.optJSONObject("context");
            String type = ctx == null ? "" : ctx.optString("type"), cu = ctx == null ? "" : ctx.optString("uri");
            JSONObject t;
            if (cu.length() > 0 && "playlist".equals(type)) t = tile("playlist", cu, "", "Playlist", "", song, true);
            else if (cu.length() > 0 && "artist".equals(type)) {
                String name = "";
                JSONArray as = tr.optJSONArray("artists");
                if (as != null) for (int k = 0; k < as.length(); k++) { JSONObject a = as.optJSONObject(k); if (a != null && cu.equals(a.optString("uri"))) name = a.optString("name"); }
                t = tile("artist", cu, name, "Artist", "", song, true);
            } else {
                JSONObject al = tr.optJSONObject("album");
                String au = al == null ? "" : al.optString("uri");
                if (au.length() == 0) continue;
                String by = names(al.optJSONArray("artists"), false);
                if (by.length() == 0) by = names(tr.optJSONArray("artists"), false);
                t = tile("album", au, al.optString("name"), by, bestImage(al.optJSONArray("images")), song, false);
            }
            if (seen.add(t.optString("uri"))) out.put(t);
        }
        return out;
    }

    /** Id of the device whose name equals `clockName` (ignoring case) in a /me/player/devices answer, or null. */
    static String pickDeviceId(JSONObject devices, String clockName) {
        JSONArray a = devices == null ? null : devices.optJSONArray("devices");
        if (a != null && clockName != null) for (int i = 0; i < a.length(); i++) {
            JSONObject d = a.optJSONObject(i);
            if (d != null && clockName.equalsIgnoreCase(d.optString("name")) && d.optString("id").length() > 0) return d.optString("id");
        }
        return null;
    }

    /** Body for PUT /me/player/play: a song by uris; anything else as a context, an album or playlist starting at the song last played. */
    static JSONObject playBody(String uri, String kind, String resumeTrackUri) {
        JSONObject b = new JSONObject();
        if ("track".equals(kind)) { put(b, "uris", new JSONArray().put(uri)); return b; }
        put(b, "context_uri", uri);
        if (resumeTrackUri != null && resumeTrackUri.length() > 0 && ("album".equals(kind) || "playlist".equals(kind))) { JSONObject off = new JSONObject(); put(off, "uri", resumeTrackUri); put(b, "offset", off); }
        return b;
    }
}

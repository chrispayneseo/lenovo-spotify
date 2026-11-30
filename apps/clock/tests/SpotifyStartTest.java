package com.chris.hello;
// Desktop check of SpotifyStart (search ranking, recents tiles, play bodies, filler words) and TokenSwap. No device needed.
//   J=/usr/share/java/json.jar; A=/usr/lib/android-sdk/platforms/android-23/android.jar; mkdir -p /tmp/cls
//   javac --release 8 -cp $J:$A -d /tmp/cls apps/clock/tests/SpotifyStartTest.java apps/clock/src/com/chris/hello/SpotifyStart.java apps/clock/src/com/chris/hello/TokenSwap.java
//   java -cp /tmp/cls:$J:$A com.chris.hello.SpotifyStartTest
import org.json.*;
public class SpotifyStartTest {
  static void check(boolean ok, String m) { if (!ok) { System.out.println("FAIL " + m); System.exit(1); } System.out.println("ok   " + m); }
  static String imgs(String p) { return "[{\"url\":\"" + p + "640\",\"width\":640},{\"url\":\"" + p + "300\",\"width\":300},{\"url\":\"" + p + "64\",\"width\":64}]"; }
  static String track(String id, String name, String artist, String album) {
    return "{\"uri\":\"spotify:track:" + id + "\",\"name\":\"" + name + "\",\"artists\":[{\"name\":\"" + artist + "\"},{\"name\":\"Guest\"}],\"album\":{\"name\":\"" + album + "\",\"images\":" + imgs(id) + "}}";
  }
  static String search() {
    return "{\"tracks\":{\"items\":[" + track("t1", "Dreams", "Fleetwood Mac", "Rumours") + "," + track("t2", "Go Your Own Way", "Fleetwood Mac", "Rumours") + "]},"
      + "\"artists\":{\"items\":[{\"uri\":\"spotify:artist:a1\",\"name\":\"Fleetwood Mac\",\"images\":" + imgs("a") + "}]},"
      + "\"albums\":{\"items\":[{\"uri\":\"spotify:album:al1\",\"name\":\"Rumours\",\"artists\":[{\"name\":\"Fleetwood Mac\"}],\"images\":" + imgs("al") + "}]},"
      + "\"playlists\":{\"items\":[null,{\"uri\":\"spotify:playlist:p1\",\"name\":\"This Is Fleetwood Mac\",\"owner\":{\"display_name\":\"Spotify\"},\"images\":" + imgs("p") + "}]}}";
  }
  static String item(String trackId, String albumId, String albumName, String ctx) {
    return "{\"track\":{\"uri\":\"spotify:track:" + trackId + "\",\"name\":\"T" + trackId + "\",\"artists\":[{\"name\":\"Ann\",\"uri\":\"spotify:artist:ann\"}],"
      + "\"album\":{\"uri\":\"spotify:album:" + albumId + "\",\"name\":\"" + albumName + "\",\"artists\":[{\"name\":\"Ann\"}],\"images\":" + imgs(albumId) + "}},\"context\":" + ctx + "}";
  }
  static String artistItem(String trackId) {
    return "{\"track\":{\"uri\":\"spotify:track:" + trackId + "\",\"name\":\"T" + trackId + "\",\"artists\":[{\"name\":\"Zed\",\"uri\":\"spotify:artist:ART9\"}],"
      + "\"album\":{\"uri\":\"spotify:album:AL3\",\"name\":\"Gamma\",\"artists\":[{\"name\":\"Zed\"}],\"images\":" + imgs("AL3") + "}},\"context\":{\"type\":\"artist\",\"uri\":\"spotify:artist:ART9\"}}";
  }
  public static void main(String[] a) throws Exception {
    // ---- filler words ----
    check(SpotifyStart.stripFiller("Play Fleetwood Mac, please").equals("Fleetwood Mac"), "stripFiller: leading play and trailing please (case of the rest kept)");
    check(SpotifyStart.stripFiller("can you play Rumours").equals("Rumours"), "stripFiller: several leading fillers");
    check(SpotifyStart.stripFiller("queue Dreams by Fleetwood Mac").equals("Dreams by Fleetwood Mac"), "stripFiller: queue");
    check(SpotifyStart.stripFiller("play").equals("play"), "stripFiller: nothing left, the original comes back");
    check(SpotifyStart.stripFiller("  ").equals(""), "stripFiller: blank stays blank");

    // ---- search ranking ----
    JSONObject s = new JSONObject(search());
    JSONArray r = SpotifyStart.rankSearch(s, "fleetwood mac", false);
    check(r.length() == 4 && r.getJSONObject(0).getString("kind").equals("artist") && r.getJSONObject(1).getString("kind").equals("track")
      && r.getJSONObject(2).getString("kind").equals("album") && r.getJSONObject(3).getString("kind").equals("playlist"), "rankSearch: exact artist match first, then song, album, playlist");
    check(r.getJSONObject(3).getString("uri").equals("spotify:playlist:p1") && r.getJSONObject(3).getString("sub").equals("Playlist · Spotify"), "rankSearch: a null playlist entry is skipped");
    check(r.getJSONObject(1).getBoolean("queue") && !r.getJSONObject(0).getBoolean("queue") && !r.getJSONObject(2).getBoolean("queue") && !r.getJSONObject(3).getBoolean("queue"), "rankSearch: + Queue only for the song");
    check(r.getJSONObject(1).getString("sub").equals("Song · Fleetwood Mac, Guest") && r.getJSONObject(2).getString("sub").equals("Album · Fleetwood Mac") && r.getJSONObject(0).getString("sub").equals("Artist"), "rankSearch: subtitles");
    check(r.getJSONObject(1).getString("art").equals("t1300") && r.getJSONObject(0).getString("art").equals("a300"), "rankSearch: cover is the smallest picture of at least 300 px (a song uses its album's)");
    JSONArray r2 = SpotifyStart.rankSearch(s, "rumours", false);
    check(r2.length() == 4 && r2.getJSONObject(0).getString("kind").equals("track") && r2.getJSONObject(3).getString("kind").equals("artist"), "rankSearch: no exact artist match: the artist goes last");
    JSONArray many = new JSONArray(); for (int i = 0; i < 6; i++) many.put(new JSONObject(track("m" + i, "Song " + i, "X", "Y")));
    JSONArray so = SpotifyStart.rankSearch(new JSONObject().put("tracks", new JSONObject().put("items", many)), "x", true);
    check(so.length() == 4 && so.getJSONObject(0).getString("kind").equals("track") && so.getJSONObject(3).getBoolean("queue"), "rankSearch: songs-only gives at most 4 songs, all queueable");
    check(SpotifyStart.rankSearch(s, "x", true).length() == 2, "rankSearch: songs-only ignores albums, artists and playlists");
    check(SpotifyStart.rankSearch(new JSONObject("{}"), "x", false).length() == 0 && SpotifyStart.rankSearch(new JSONObject("{\"tracks\":{\"items\":[]}}"), "x", true).length() == 0, "rankSearch: nothing found gives an empty list");

    // ---- recents -> tiles ----
    String PL = "{\"type\":\"playlist\",\"uri\":\"spotify:playlist:PL1\"}";
    StringBuilder rp = new StringBuilder("{\"items\":[" + item("0", "AL0", "Alpha", PL) + "," + item("1", "AL1", "Other", PL) + "," + item("2", "AL2", "Beta", "null") + "," + artistItem("3")
      + "," + item("4", "AL4", "Delta", "{\"type\":\"collection\",\"uri\":\"spotify:user:x:collection\"}") + "," + item("5", "AL2", "Beta", "null"));
    for (int i = 6; i < 9; i++) rp.append(",").append(item("" + i, "AL" + i, "Album" + i, "null"));
    rp.append("]}");
    JSONArray t = SpotifyStart.groupRecents(new JSONObject(rp.toString()), 6);
    check(t.length() == 6, "groupRecents: six distinct tiles (got " + t.length() + ")");
    JSONObject t0 = t.getJSONObject(0);
    check(t0.getString("type").equals("playlist") && t0.getString("uri").equals("spotify:playlist:PL1") && t0.getString("resume").equals("spotify:track:0") && t0.getBoolean("lookup") && t0.getString("name").equals(""), "groupRecents: playlist tile, newest song as resume, needs a lookup");
    JSONObject t1 = t.getJSONObject(1);
    check(t1.getString("type").equals("album") && t1.getString("uri").equals("spotify:album:AL2") && t1.getString("name").equals("Beta") && t1.getString("sub").equals("Ann") && t1.getString("art").equals("AL2300") && !t1.getBoolean("lookup"), "groupRecents: a song with no context becomes its album tile");
    JSONObject t2 = t.getJSONObject(2);
    check(t2.getString("type").equals("artist") && t2.getString("name").equals("Zed") && t2.getString("sub").equals("Artist") && t2.getBoolean("lookup") && t2.getString("resume").equals("spotify:track:3"), "groupRecents: artist context named from the song's artists, cover to look up");
    check(t.getJSONObject(3).getString("uri").equals("spotify:album:AL4") && t.getJSONObject(3).getString("type").equals("album"), "groupRecents: a context that is not album/playlist/artist (Liked Songs) becomes the album");
    boolean dupe = false; for (int i = 0; i < t.length(); i++) for (int j = i + 1; j < t.length(); j++) if (t.getJSONObject(i).getString("uri").equals(t.getJSONObject(j).getString("uri"))) dupe = true;
    check(!dupe && SpotifyStart.groupRecents(new JSONObject("{\"items\":[]}"), 6).length() == 0 && SpotifyStart.groupRecents(new JSONObject("{}"), 6).length() == 0, "groupRecents: no duplicates; empty history gives an empty list");

    // ---- device, body, image ----
    JSONObject devs = new JSONObject("{\"devices\":[{\"id\":\"d1\",\"name\":\"Chris's iPhone\"},{\"id\":\"d2\",\"name\":\"smart clock\"}]}");
    check("d2".equals(SpotifyStart.pickDeviceId(devs, "Smart Clock")) && SpotifyStart.pickDeviceId(devs, "Kitchen") == null && SpotifyStart.pickDeviceId(new JSONObject("{}"), "Smart Clock") == null, "pickDeviceId: by name, case-insensitive; null when absent");
    check(SpotifyStart.playBody("spotify:track:t1", "track", "x").toString().equals("{\"uris\":[\"spotify:track:t1\"]}"), "playBody: a song plays by uris (no offset)");
    JSONObject b = SpotifyStart.playBody("spotify:album:A", "album", "spotify:track:t9");
    check(b.getString("context_uri").equals("spotify:album:A") && b.getJSONObject("offset").getString("uri").equals("spotify:track:t9"), "playBody: an album starts at the last song played");
    check(!SpotifyStart.playBody("spotify:playlist:P", "playlist", "").has("offset") && !SpotifyStart.playBody("spotify:artist:Z", "artist", "spotify:track:t9").has("offset"), "playBody: no offset without a song or for an artist");
    check(SpotifyStart.bestImage(new JSONArray(imgs("i"))).equals("i300") && SpotifyStart.bestImage(new JSONArray("[{\"url\":\"a\",\"width\":64},{\"url\":\"b\",\"width\":200}]")).equals("b") && SpotifyStart.bestImage(new JSONArray()).equals(""), "bestImage: smallest of at least 300, else the largest, else empty");

    // ---- token swap ----
    TokenSwap ts = new TokenSwap("old");
    check(ts.order().length == 1 && ts.order()[0].equals("old") && !ts.hasCandidate(), "TokenSwap: only the active token to start with");
    ts.setCandidate("new");
    check(ts.order().length == 2 && ts.order()[0].equals("new") && ts.order()[1].equals("old") && ts.hasCandidate(), "TokenSwap: a candidate is tried first, the old token second");
    ts.result("new", true);
    check(ts.active().equals("new") && !ts.hasCandidate() && ts.order().length == 1 && ts.order()[0].equals("new"), "TokenSwap: a good candidate is promoted once");
    TokenSwap tf = new TokenSwap("old"); tf.setCandidate("new");
    tf.result("new", false); tf.result("old", false); tf.result("new", false);
    check(tf.hasCandidate() && tf.order()[0].equals("new"), "TokenSwap: two candidate failures keep it (an old-token failure does not count)");
    tf.result("new", false);
    check(!tf.hasCandidate() && tf.active().equals("old") && tf.note().contains("old"), "TokenSwap: the third failure in a row drops it, the old token stays");
    TokenSwap tc = new TokenSwap("old"); tc.setCandidate("n1"); tc.result("n1", false); tc.result("n1", true); tc.setCandidate("n2"); tc.result("n2", false); tc.result("n2", false);
    check(tc.hasCandidate() && tc.active().equals("n1"), "TokenSwap: failures only count in a row (a promoted token starts a fresh count)");
    TokenSwap tr = new TokenSwap("old"); tr.setCandidate("new");
    tr.rotate("old", "old2");
    check(tr.active().equals("old2") && tr.hasCandidate() && tr.order()[0].equals("new") && tr.order()[1].equals("old2"), "TokenSwap: a rotated token replaces the active one and leaves a pending candidate alone");
    tr.result("new", true); tr.rotate("new", "new2");
    check(tr.active().equals("new2") && !tr.hasCandidate(), "TokenSwap: promote first, then a rotation of that token replaces it");
    tr.rotate("stale", "x");
    check(tr.active().equals("new2"), "TokenSwap: a rotation of a token that is not the active one is ignored");
    TokenSwap tn = new TokenSwap("old"); tn.setCandidate("old"); tn.setCandidate(""); tn.setCandidate(null);
    check(!tn.hasCandidate(), "TokenSwap: the same token, empty or null is not a candidate");
  }
}

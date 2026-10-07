package com.chris.hello;
// Desktop check of Spotify.parseQueue (no device). Needs org.json (e.g. json-20231013.jar from Maven Central):
//   javac --release 8 -cp json.jar:$ANDROID_JAR -d cls apps/clock/tests/SpotifyQueueTest.java apps/clock/src/com/chris/hello/Spotify.java
//   java -cp cls:json.jar:$ANDROID_JAR com.chris.hello.SpotifyQueueTest
import org.json.*;
public class SpotifyQueueTest {
  static void check(boolean ok, String m) { if (!ok) { System.out.println("FAIL " + m); System.exit(1); } System.out.println("ok   " + m); }
  static String track(int n) {
    return "{\"id\":\"t" + n + "\",\"name\":\"Song " + n + "\",\"artists\":[{\"name\":\"A" + n + "\"},{\"name\":\"B" + n + "\"}],"
      + "\"album\":{\"name\":\"Album " + n + "\",\"images\":[{\"url\":\"u640\",\"width\":640},{\"url\":\"u300\",\"width\":300},{\"url\":\"u64\",\"width\":64}]}}";
  }
  public static void main(String[] a) throws Exception {
    JSONArray q = Spotify.parseQueue("{\"currently_playing\":{\"id\":\"cur\"},\"queue\":[" + track(1) + ",null," + track(2) + "]}");
    check(q.length() == 2, "null entries are skipped");
    JSONObject f = q.getJSONObject(0);
    check(f.getString("title").equals("Song 1") && f.getString("artist").equals("A1, B1") && f.getString("album").equals("Album 1"), "title, artists joined, album");
    check(f.getString("artUrl").equals("u64"), "smallest picture of at least 64 px (got " + f.getString("artUrl") + ")");
    String ep = "{\"queue\":[{\"id\":\"e1\",\"name\":\"Episode 9\",\"show\":{\"name\":\"The Show\",\"publisher\":\"Radio Co\",\"images\":[{\"url\":\"s300\",\"width\":300}]}}]}";
    JSONObject e = Spotify.parseQueue(ep).getJSONObject(0);
    check(e.getString("artist").equals("Radio Co") && e.getString("album").equals("The Show") && e.getString("artUrl").equals("s300"), "podcast episode: publisher, show, show picture");
    JSONObject n = Spotify.parseQueue("{\"queue\":[{\"id\":\"x\",\"name\":\"No art\",\"artists\":[],\"album\":{\"name\":\"Z\",\"images\":[]}}]}").getJSONObject(0);
    check(!n.has("artUrl") && n.getString("artist").equals(""), "no pictures and no artists do not break it");
    StringBuilder big = new StringBuilder("{\"queue\":[");
    for (int i = 0; i < 40; i++) big.append(i > 0 ? "," : "").append(track(i));
    check(Spotify.parseQueue(big + "]}").length() == 30, "capped at 30 entries");
    check(Spotify.parseQueue("{\"currently_playing\":null}").length() == 0, "no queue field -> empty list");
    check(Spotify.parseQueue("{\"queue\":[]}").length() == 0, "empty queue -> empty list");
  }
}

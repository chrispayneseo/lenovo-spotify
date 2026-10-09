package com.chris.hello;
// Desktop check of Friendly (plain-language status), ConfigPatch (adb provisioning validation), Net.requestHasToken and Spotify.isRevoked.
//   javac --release 8 -cp json.jar:$ANDROID_JAR -d cls apps/clock/tests/FriendlyTest.java apps/clock/src/com/chris/hello/{Friendly,ConfigPatch,Net,Spotify}.java
//   java -cp cls:json.jar:$ANDROID_JAR com.chris.hello.FriendlyTest
import org.json.JSONObject;
public class FriendlyTest {
  static void check(boolean ok, String m) { if (!ok) { System.out.println("FAIL " + m); System.exit(1); } System.out.println("ok   " + m); }
  static boolean rejects(JSONObject c, String ssid, String psk, String hidden, String cid, String rt, String tz, String ly) {
    try { ConfigPatch.apply(c, ssid, psk, hidden, cid, rt, tz, ly); return false; } catch (IllegalArgumentException e) { return true; } catch (Exception e) { return false; }
  }
  public static void main(String[] a) throws Exception {
    check(Friendly.spotify("ok").equals("") && Friendly.spotify("ok, nothing playing").equals("") && Friendly.spotify("waiting for network").equals(""), "healthy states say nothing");
    check(Friendly.spotify("error: login revoked, reconnect Spotify (token HTTP 400)").contains("reconnected"), "revoked login -> reconnect message");
    check(Friendly.spotify("error: rate limited, 20s left").contains("busy"), "rate limit -> busy message");
    check(Friendly.spotify("error: player HTTP 403").contains("refused"), "403 -> refused message");
    check(Friendly.spotify("error: java.net.UnknownHostException: api.spotify.com").contains("cannot reach"), "no DNS -> cannot reach");
    check(Friendly.spotify("no token in config").contains("not set up"), "no token -> not set up");
    check(Friendly.spotify("error: player HTTP 503").contains("trouble"), "5xx -> Spotify trouble");
    check(Friendly.wifi(true, true, "COMPLETED", "").equals("") && Friendly.wifi(false, false, "", "").equals(""), "online or briefly offline: no wifi message");
    check(Friendly.wifi(false, true, "DISCONNECTED err1", "").contains("password"), "supplicant err1 -> password refused");
    check(Friendly.wifi(false, true, "SCANNING", "").contains("not connected"), "long offline -> not connected");
    check(Friendly.storage(40).equals("") && Friendly.storage(-1).equals("") && Friendly.storage(9).contains("9%"), "storage warning only below the limit");
    check(Friendly.compose("raw", "", "").equals("raw") && Friendly.compose("raw", "A.", "B.").equals("A. B.  [raw]"), "headline first, technical text in brackets");

    JSONObject c = new JSONObject();
    ConfigPatch.apply(c, "MyWifi", "password1", "true", null, null, null, null);
    check(c.getJSONObject("wifi").getString("ssid").equals("MyWifi") && c.getJSONObject("wifi").getBoolean("hidden"), "wifi set");
    ConfigPatch.apply(c, null, null, null, "0123456789abcdef0123456789abcdef", "AQD-token_value.1234567890~abc", "Europe/London", "off");
    check(c.getJSONObject("spotify").getString("refresh_token").startsWith("AQD") && c.getString("timezone").equals("Europe/London") && !c.getBoolean("lyrics"), "spotify, timezone, lyrics set");
    check(rejects(new JSONObject(), "", null, null, null, null, null, null) && rejects(new JSONObject(), "x", "short", null, null, null, null, null), "empty ssid / 5-char psk rejected");
    check(rejects(new JSONObject(), null, "password1", null, null, null, null, null), "psk without ssid rejected");
    check(rejects(new JSONObject(), null, null, null, null, "has space and is long enough 123", null, null) && rejects(new JSONObject(), null, null, null, null, "short", null, null), "bad refresh token rejected");
    check(rejects(new JSONObject(), null, null, null, "bad id!", null, null, null), "bad client id rejected");
    check(rejects(new JSONObject(), null, null, null, null, null, "Mars/Olympus", null) && rejects(new JSONObject(), null, null, null, null, null, "../etc", null), "unknown / odd timezone rejected");
    check(rejects(new JSONObject(), null, null, null, null, null, null, "maybe"), "lyrics must be a boolean");
    try { ConfigPatch.apply(new JSONObject(), "MyWifi", "hunter2hunter2", null, null, null, null, "maybe"); } catch (Exception e) { check(!e.getMessage().contains("hunter2"), "error text never contains the password"); }
    JSONObject keep = new JSONObject("{\"timezone\":\"Europe/Paris\",\"nightBrightness\":0.2}");
    ConfigPatch.apply(keep, null, null, null, null, null, null, null);
    check(keep.getString("timezone").equals("Europe/Paris") && keep.getDouble("nightBrightness") == 0.2, "no extras: config untouched");

    String tok = "0123456789abcdef";
    check(Net.requestHasToken("GET / HTTP/1.0\r\nX-Token: " + tok + "\r\n\r\n", tok), "token header accepted");
    check(Net.requestHasToken("GET /?token=" + tok + " HTTP/1.0\r\n\r\n", tok), "token query accepted");
    check(!Net.requestHasToken("GET / HTTP/1.0\r\n\r\n", tok) && !Net.requestHasToken("GET / HTTP/1.0\r\nX-Token: wrong\r\n\r\n", tok) && !Net.requestHasToken(null, tok), "no / wrong token refused");
    check(!Net.requestHasToken("GET / HTTP/1.0\r\nX-Token: \r\n\r\n", ""), "an empty configured token never matches");

    check(Spotify.isRevoked(400, "{\"error\":\"invalid_grant\"}") && !Spotify.isRevoked(500, "invalid_grant") && !Spotify.isRevoked(400, "{\"error\":\"other\"}"), "invalid_grant detection");
    System.out.println("RESULT: all checks passed");
  }
}

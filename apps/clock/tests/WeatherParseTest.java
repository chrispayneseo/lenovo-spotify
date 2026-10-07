package com.chris.hello;
// Desktop check of Weather.parse (no device). Needs org.json (e.g. json-20231013.jar from Maven Central):
//   javac --release 8 -cp json.jar:$ANDROID_JAR -d cls apps/clock/tests/WeatherParseTest.java apps/clock/src/com/chris/hello/Weather.java
//   java -cp cls:json.jar:$ANDROID_JAR com.chris.hello.WeatherParseTest
import org.json.*;
public class WeatherParseTest {
  static void check(boolean ok, String m) { if (!ok) { System.out.println("FAIL " + m); System.exit(1); } System.out.println("ok   " + m); }
  public static void main(String[] a) throws Exception {
    StringBuilder ht = new StringBuilder(), hp = new StringBuilder();
    // hourly from 2026-10-01T00:00 for 6 days; rain chance 70 at 16:00 on day 1 and 10 elsewhere
    for (int d = 0; d < 6; d++) for (int h = 0; h < 24; h++) {
      String t = String.format("\"2026-10-%02dT%02d:00\"", 1 + d, h);
      int p = (d == 0 && h == 16) ? 70 : 10;
      ht.append(ht.length() > 0 ? "," : "").append(t); hp.append(hp.length() > 0 ? "," : "").append(p);
    }
    String body = "{\"current\":{\"time\":\"2026-10-01T10:45\",\"temperature_2m\":14.2,\"apparent_temperature\":12.1,\"weather_code\":2,\"is_day\":1,\"wind_speed_10m\":10.6,\"wind_direction_10m\":318},"
      + "\"daily\":{\"time\":[\"2026-10-01\",\"2026-10-02\",\"2026-10-03\",\"2026-10-04\",\"2026-10-05\",\"2026-10-06\"],\"weather_code\":[2,0,61,3,1,2],"
      + "\"temperature_2m_max\":[17.4,17.1,13.4,12.2,15.3,16.0],\"temperature_2m_min\":[9.2,8.3,9.1,7.4,6.2,8.0],\"precipitation_probability_max\":[20,5,80,30,null,15]},"
      + "\"hourly\":{\"time\":[" + ht + "],\"precipitation_probability\":[" + hp + "]}}";
    JSONObject o = new JSONObject(Weather.parse(body, "Home", 1234L));
    check(o.getDouble("t") == 14.2 && o.getInt("code") == 2 && o.getBoolean("day"), "current fields");
    check(o.getString("rainAt").equals("4 pm"), "rain at 4 pm (got " + o.getString("rainAt") + ")");
    check(o.getInt("wind") == 11 && o.getString("dir").equals("NW"), "wind 11 mph NW (got " + o.getInt("wind") + " " + o.getString("dir") + ")");
    check(o.getJSONArray("days").length() == 6 && o.getJSONArray("days").getJSONObject(4).getInt("rain") == 0, "6 days, null rain chance -> 0");
    check(o.getString("place").equals("Home") && o.getLong("at") == 1234L, "place and timestamp");
    // already raining: no rainAt
    String wet = body.replace("\"weather_code\":2,\"is_day\"", "\"weather_code\":63,\"is_day\"");
    check(new JSONObject(Weather.parse(wet, "", 1L)).getString("rainAt").equals(""), "no rain-at while it is already raining");
    // late evening: 13 hours ahead is out of range, 70% at 16:00 is next day only if within 12 h
    String late = body.replace("2026-10-01T10:45", "2026-10-01T23:15").replace("\"precipitation_probability\":[", "\"precipitation_probability\":[");
    check(Weather.hoursBetween("2026-10-01T23:15", "2026-10-02T02:00") == 3, "hoursBetween across midnight");
    check(Weather.hourLabel(0).equals("12 am") && Weather.hourLabel(12).equals("12 pm") && Weather.hourLabel(23).equals("11 pm"), "hour labels");
    check(Weather.url("50.99", "-1.50").contains("latitude=50.99&longitude=-1.50") && Weather.url("1", "2").contains("timezone=auto"), "url");
    String bad = "{\"error\":true}";
    try { Weather.parse(bad, "", 1L); check(false, "bad body must throw"); } catch (JSONException e) { check(true, "bad body throws JSONException"); }
  }
}

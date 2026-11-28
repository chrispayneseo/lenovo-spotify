package com.chris.hello;
// Desktop check of Weather.parse (no device). Needs org.json (e.g. json-20231013.jar from Maven Central):
//   javac --release 8 -cp json.jar:$ANDROID_JAR -d cls apps/clock/tests/WeatherParseTest.java apps/clock/src/com/chris/hello/Weather.java
//   java -cp cls:json.jar:$ANDROID_JAR com.chris.hello.WeatherParseTest
import org.json.*;
public class WeatherParseTest {
  static int fails = 0;
  static void check(boolean ok, String m) { if (!ok) fails++; System.out.println((ok ? "ok   " : "FAIL ") + m); }
  static String iso(long minutes) {                       // inverse of Weather.isoMinutes, for building fixtures
    long days = Math.floorDiv(minutes, 1440L), rem = minutes - days * 1440L;
    long z = days + 719468, era = Math.floorDiv(z, 146097L), doe = z - era * 146097, yoe = (doe - doe / 1460 + doe / 36524 - doe / 146096) / 365;
    long y = yoe + era * 400, doy = doe - (365 * yoe + yoe / 4 - yoe / 100), mp = (5 * doy + 2) / 153, d = doy - (153 * mp + 2) / 5 + 1, m = mp < 10 ? mp + 3 : mp - 9;
    if (m <= 2) y++;
    return String.format("%04d-%02d-%02dT%02d:%02d", y, m, d, rem / 60, rem % 60);
  }
  /** Fixture: 8 days of hours from the 1st at 00:00; rain amounts and chances per hour are filled in by the caller. */
  static class Fx {
    String cur = "2026-10-01T10:45"; int code = 2; boolean minutely = true;
    double[] hmm = new double[192]; int[] hp = new int[192]; double[] qmm = new double[24];   // qmm: 15-minute amounts from the current time
    String build() throws Exception {
      JSONObject r = new JSONObject();
      r.put("current", new JSONObject().put("time", cur).put("temperature_2m", 14.2).put("apparent_temperature", 12.1).put("weather_code", code).put("is_day", 1).put("wind_speed_10m", 10.6).put("wind_direction_10m", 318));
      JSONArray dt = new JSONArray(), dc = new JSONArray(), dh = new JSONArray(), dl = new JSONArray(), dp = new JSONArray(), sr = new JSONArray(), ss = new JSONArray();
      for (int d = 0; d < 8; d++) { dt.put(String.format("2026-10-%02d", 1 + d)); dc.put(2); dh.put(17.4 - d); dl.put(9.2); dp.put(20); sr.put(String.format("2026-10-%02dT06:58", 1 + d)); ss.put(String.format("2026-10-%02dT18:10", 1 + d)); }
      r.put("daily", new JSONObject().put("time", dt).put("weather_code", dc).put("temperature_2m_max", dh).put("temperature_2m_min", dl).put("precipitation_probability_max", dp).put("sunrise", sr).put("sunset", ss));
      JSONArray ht = new JSONArray(), htemp = new JSONArray(), hprob = new JSONArray(), hm = new JSONArray();
      long start = Weather.isoMinutes("2026-10-01T00:00");
      for (int i = 0; i < 192; i++) { ht.put(iso(start + 60L * i)); htemp.put(10 + (i % 24) * 0.5); hprob.put(hp[i]); hm.put(hmm[i]); }
      r.put("hourly", new JSONObject().put("time", ht).put("temperature_2m", htemp).put("precipitation_probability", hprob).put("precipitation", hm));
      if (minutely) {
        JSONArray mt = new JSONArray(), mp = new JSONArray(); long c = Weather.isoMinutes(cur);
        for (int k = 0; k < 24; k++) { mt.put(iso(c + 15L * k)); mp.put(qmm[k]); }
        r.put("minutely_15", new JSONObject().put("time", mt).put("precipitation", mp));
      }
      return r.toString();
    }
    JSONObject rain() throws Exception { return new JSONObject(Weather.parse(build(), "Home", 1L)).getJSONObject("rain"); }
  }
  static int h(int day, int hour) { return (day - 1) * 24 + hour; }     // index of an hour in the fixture

  public static void main(String[] a) throws Exception {
    // --- plain fields, hours, sun, days
    Fx f = new Fx();
    JSONObject o = new JSONObject(Weather.parse(f.build(), "Home", 1234L));
    check(o.getDouble("t") == 14.2 && o.getInt("code") == 2 && o.getBoolean("day") && o.getString("place").equals("Home") && o.getLong("at") == 1234L, "current fields");
    check(o.getInt("wind") == 11 && o.getString("dir").equals("NW"), "wind 11 mph NW");
    check(o.getJSONArray("days").length() == 8, "8 days (today and 7 more)");
    check(!o.has("uv"), "no uv in the fixture: no uv field");
    JSONObject air = Weather.airParse("{\"current\":{\"european_aqi\":31.6,\"pm2_5\":7.8,\"pm10\":null,\"grass_pollen\":74.2,\"birch_pollen\":null}}");
    check(air.getInt("aqi") == 32 && air.getInt("pm25") == 8 && !air.has("pm10") && air.getJSONObject("pollen").getInt("grass") == 74 && !air.getJSONObject("pollen").has("birch"), "air quality: rounded, nulls left out");
    check(o.getJSONObject("sun").getString("rise").equals("06:58") && o.getJSONObject("sun").getString("set").equals("18:10"), "sunrise and sunset");
    JSONArray hs = o.getJSONArray("hours");
    check(hs.length() == 12 && hs.getJSONObject(0).getInt("h") == 11 && hs.getJSONObject(11).getInt("h") == 22, "12 hours, the first is 11 (after 10:45) and the last 22");
    check(f.rain().getString("state").equals("none"), "dry day: no rain alert");

    // --- rain soon: wet from 11:15 (30 min), peak 4 pm at 3.0 mm with 90 %
    f = new Fx(); f.qmm[2] = 0.3; f.qmm[3] = 0.4; f.hp[h(1, 11)] = 70; f.hmm[h(1, 16)] = 3.0; f.hp[h(1, 16)] = 90;
    JSONObject r = f.rain();
    check(r.getString("state").equals("soon") && r.getInt("startMin") == 30, "rain from 11:15: soon, 30 minutes (got " + r + ")");
    check(r.getString("word").equals("Heavy") && r.getString("peakAt").equals("4 pm") && r.getInt("peakP") == 90, "heaviest hour: Heavy at 4 pm, 90 %");
    // chance below 50 %: no alert
    f.hp[h(1, 11)] = 40; check(f.rain().getString("state").equals("none"), "rain at 11:15 but only 40 %: no alert");
    // wet only after 60 minutes: no alert
    f = new Fx(); f.qmm[6] = 0.5; f.hp[h(1, 12)] = 80; check(f.rain().getString("state").equals("none"), "rain more than an hour away: no alert");
    // thresholds for the word
    String[] words = {"Light", "Moderate", "Heavy"}; double[] amounts = {0.3, 1.0, 2.5};
    for (int i = 0; i < 3; i++) { f = new Fx(); f.qmm[2] = 0.3; f.hp[h(1, 11)] = 60; f.hmm[h(1, 13)] = amounts[i]; f.hp[h(1, 13)] = 60; check(f.rain().getString("word").equals(words[i]), amounts[i] + " mm an hour is " + words[i]); }

    // --- raining now (weather code 63), easing from 15:00
    f = new Fx(); f.code = 63; for (int k = 0; k < 17; k++) f.qmm[k] = 0.4;     // wet until about 14:45
    r = f.rain();
    check(r.getString("state").equals("now") && r.getString("endsAt").equals("3 pm"), "raining now, easing around 3 pm (got " + r + ")");
    f = new Fx(); f.code = 63; for (int k = 0; k < 24; k++) f.qmm[k] = 0.4;
    check(f.rain().getString("endsAt").equals(""), "raining for the whole window: no end time");
    f = new Fx(); f.code = 2; f.qmm[0] = 0.4; f.qmm[1] = 0.4; check(f.rain().getString("state").equals("now"), "dry code but the 15-minute data is wet now: raining now");

    // --- across midnight and without 15-minute data
    f = new Fx(); f.cur = "2026-10-01T23:45"; f.qmm[2] = 0.5; f.hp[h(2, 0)] = 80;
    r = f.rain(); check(r.getString("state").equals("soon") && r.getInt("startMin") == 30, "across midnight: 23:45 to 00:15 is 30 minutes (got " + r + ")");
    f = new Fx(); f.minutely = false; f.hmm[h(1, 11)] = 1.2; f.hp[h(1, 11)] = 70;
    r = f.rain(); check(r.getString("state").equals("soon") && r.getInt("startMin") == 15, "no 15-minute data: made from the hourly amount, starts 11:00 (got " + r + ")");
    check(Weather.isoMinutes("2026-11-01T01:00") - Weather.isoMinutes("2026-10-31T23:00") == 120, "isoMinutes across a month end");

    // --- bad body
    try { Weather.parse("{\"error\":true}", "", 1L); check(false, "bad body must throw"); } catch (JSONException e) { check(true, "bad body throws JSONException"); }
    check(Weather.url("50.99", "-1.50").contains("forecast_days=8") && Weather.url("1", "2").contains("minutely_15=precipitation") && Weather.url("1", "2").contains("sunrise,sunset"), "request asks for 8 days, 15-minute rain, sunrise and sunset");
    System.out.println(fails == 0 ? "RESULT: all checks passed" : "RESULT: " + fails + " FAILED");
    System.exit(fails == 0 ? 0 : 1);
  }
}

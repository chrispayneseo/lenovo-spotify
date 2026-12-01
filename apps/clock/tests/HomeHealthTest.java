package com.chris.hello;
// Desktop check of HomeHealth.payload (no device). Run through apps/clock/tests/run_java_tests.sh, or:
//   javac --release 8 -cp /usr/share/java/json.jar -d cls apps/clock/tests/HomeHealthTest.java apps/clock/src/com/chris/hello/HomeHealth.java
//   java -cp cls:/usr/share/java/json.jar com.chris.hello.HomeHealthTest
import org.json.*;
public class HomeHealthTest {
  static int fails = 0;
  static void check(boolean ok, String m) { if (!ok) fails++; System.out.println((ok ? "ok   " : "FAIL ") + m); }
  public static void main(String[] a) throws Exception {
    JSONObject o = new JSONObject(HomeHealth.payload(20, 100, -61, "2.5.0-home", 1700000000000L, 90000L));
    check(o.getInt("storagePct") == 80, "storagePct is the USED percent (free 20 of 100 -> 80)");
    check(o.getInt("wifiDbm") == -61 && o.getString("version").equals("2.5.0-home") && o.getLong("lastUpdateCheck") == 1700000000000L && o.getInt("uptimeS") == 90, "other values carried over, uptime in seconds");
    JSONArray k = o.names(); java.util.Set<String> keys = new java.util.TreeSet<String>(); for (int i = 0; i < k.length(); i++) keys.add(k.getString(i));
    check(keys.toString().equals("[lastUpdateCheck, storagePct, uptimeS, version, wifiDbm]"), "exactly the five keys, nothing else: " + keys);
    check(new JSONObject(HomeHealth.payload(5, 0, 0, "v", 0, 0)).getInt("storagePct") == 0, "zero total does not divide by zero");
    check(new JSONObject(HomeHealth.payload(500, 100, 0, "v", 0, 0)).getInt("storagePct") == 0, "free above total clamps to 0%");
    check(new JSONObject(HomeHealth.payload(-5, 100, 0, "v", 0, 0)).getInt("storagePct") == 100, "negative free clamps to 100%");
    check(new JSONObject(HomeHealth.payload(1, 2, 0, null, 0, 0)).getString("version").equals(""), "null version becomes an empty string");
    System.out.println(fails == 0 ? "home health tests ok" : "home health tests FAILED (" + fails + ")");
    System.exit(fails == 0 ? 0 : 1);
  }
}

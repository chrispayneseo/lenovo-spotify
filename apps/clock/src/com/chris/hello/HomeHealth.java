package com.chris.hello;

import org.json.JSONObject;

/**
 * The clock's own health, as the small JSON it posts to the Dell (POST /home/clock) for the Status page. Pure (no Android calls) so it runs in the
 * desktop tests. Exactly five keys and nothing else: no address, name, account or setting leaves the clock in it.
 */
final class HomeHealth {
    private HomeHealth() {}

    /** storagePct = USED percent of the data partition (clamped 0..100, 0 when the size is unknown); uptimeS in seconds; lastUpdateCheck = epoch ms (0 = never). */
    static String payload(long freeBytes, long totalBytes, int wifiDbm, String version, long lastUpdateCheckMs, long uptimeMs) {
        int pct = 0;
        if (totalBytes > 0) {
            long free = Math.max(0, Math.min(totalBytes, freeBytes));
            pct = (int) Math.round(100.0 * (totalBytes - free) / totalBytes);
        }
        try {
            return new JSONObject().put("storagePct", pct).put("wifiDbm", wifiDbm).put("version", version == null ? "" : version)
                    .put("lastUpdateCheck", lastUpdateCheckMs).put("uptimeS", uptimeMs / 1000L).toString();
        } catch (Exception e) { return "{}"; }
    }
}

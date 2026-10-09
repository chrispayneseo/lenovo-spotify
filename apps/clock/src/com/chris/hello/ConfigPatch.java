package com.chris.hello;

import org.json.JSONObject;

/**
 * Validated changes to the stored private config (Wi-Fi, Spotify login, timezone, lyrics switch) that arrive over adb through
 * ProvisionReceiver, so a changed password or a revoked Spotify token no longer needs a rebuild and a flash. Pure logic (tested
 * on a desktop JVM). Secret values are never put in an exception message or a log line.
 */
final class ConfigPatch {
    private ConfigPatch() { }

    /** Applies the given extras to `cfg` in place. Null extras are left alone. Throws IllegalArgumentException (message names the field only). */
    static void apply(JSONObject cfg, String ssid, String psk, String hidden, String clientId, String refresh, String timezone, String lyrics) throws Exception {
        if (ssid != null) {
            if (ssid.length() < 1 || ssid.length() > 32) throw new IllegalArgumentException("ssid must be 1-32 characters");
            JSONObject w = cfg.optJSONObject("wifi"); if (w == null) w = new JSONObject();
            w.put("ssid", ssid);
            if (psk != null) {
                if (psk.length() != 0 && (psk.length() < 8 || psk.length() > 63)) throw new IllegalArgumentException("psk must be empty (open network) or 8-63 characters");
                w.put("psk", psk);
            }
            if (hidden != null) w.put("hidden", parseBool(hidden, "hidden"));
            cfg.put("wifi", w);
        } else if (psk != null || hidden != null) {
            throw new IllegalArgumentException("psk/hidden need ssid in the same command");
        }
        if (clientId != null || refresh != null) {
            JSONObject s = cfg.optJSONObject("spotify"); if (s == null) s = new JSONObject();
            if (clientId != null) {
                if (!clientId.matches("[A-Za-z0-9]{16,64}")) throw new IllegalArgumentException("client_id looks wrong");
                s.put("client_id", clientId);
            }
            if (refresh != null) {
                if (!refresh.matches("[A-Za-z0-9_\\-.~+/=]{20,600}")) throw new IllegalArgumentException("refresh token looks wrong");
                s.put("refresh_token", refresh);
            }
            cfg.put("spotify", s);
        }
        if (timezone != null) {
            java.util.TimeZone tz = java.util.TimeZone.getTimeZone(timezone);
            if (!timezone.matches("[A-Za-z_]+(/[A-Za-z_+\\-0-9]+){1,2}") || !tz.getID().equals(timezone)) throw new IllegalArgumentException("timezone must be an IANA name such as Europe/London");
            cfg.put("timezone", timezone);
        }
        if (lyrics != null) cfg.put("lyrics", parseBool(lyrics, "lyrics"));
    }

    private static boolean parseBool(String v, String field) {
        if ("true".equalsIgnoreCase(v) || "on".equalsIgnoreCase(v) || "1".equals(v)) return true;
        if ("false".equalsIgnoreCase(v) || "off".equalsIgnoreCase(v) || "0".equals(v)) return false;
        throw new IllegalArgumentException(field + " must be true or false");
    }
}

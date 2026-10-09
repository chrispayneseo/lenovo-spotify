package com.chris.hello;

/**
 * Plain-language headlines for the clock's status line. The raw technical text (HTTP codes, exception names) stays after the
 * headline for whoever is debugging; the person looking at the clock gets one sentence that says what is wrong and what to do.
 * Pure Java (tested on a desktop JVM).
 */
final class Friendly {
    private Friendly() { }

    /** Storage below this share free is shown as a problem (the Crashpad fill-up that kept the clock on the logo started like this). */
    static final int LOW_STORAGE_PERCENT = 15;

    /** Why Spotify is not working, in one sentence, or "" when there is nothing to say. `raw` is MainActivity.spStatus. */
    static String spotify(String raw) {
        if (raw == null || raw.length() == 0 || raw.startsWith("ok") || raw.equals("starting") || raw.startsWith("waiting")) return "";
        String r = raw.toLowerCase(java.util.Locale.US);
        if (r.contains("no token")) return "Spotify is not set up on this clock.";
        if (r.contains("reconnect")) return "Spotify needs to be reconnected (its login was revoked).";
        if (r.contains("rate limited") || r.contains("http 429")) return "Spotify is busy; the clock will try again shortly.";
        if (r.contains("http 401") || r.contains("http 403")) return "Spotify refused access; it may need reconnecting.";
        if (r.contains("unknownhost") || r.contains("timeout") || r.contains("timed out") || r.contains("connect") || r.contains("unreachable"))
            return "The clock cannot reach Spotify right now.";
        if (r.contains("http 5")) return "Spotify is having trouble; the clock will try again.";
        return "Spotify is not responding.";
    }

    /** Why Wi-Fi is not working. `sup` is the supplicant state text ("... err1" = authentication failed), `offlineLong` after 2 minutes offline. */
    static String wifi(boolean online, boolean offlineLong, String sup, String note) {
        if (online || !offlineLong) return "";
        if (note != null && note.contains("no wifi in config")) return "No Wi-Fi network is set up on this clock.";
        if (sup != null && sup.contains("err1")) return "Wi-Fi refused the password.";
        return "The clock is not connected to Wi-Fi.";
    }

    static String storage(int freePercent) {
        return freePercent >= 0 && freePercent < LOW_STORAGE_PERCENT ? "The clock's storage is nearly full (" + freePercent + "% free)." : "";
    }

    /** Joins the non-empty headlines; the technical detail follows after a separator so nothing is lost for debugging. */
    static String compose(String technical, String... headlines) {
        StringBuilder h = new StringBuilder();
        for (String s : headlines) if (s != null && s.length() > 0) { if (h.length() > 0) h.append(' '); h.append(s); }
        if (h.length() == 0) return technical;
        return h + "  [" + technical + "]";
    }
}

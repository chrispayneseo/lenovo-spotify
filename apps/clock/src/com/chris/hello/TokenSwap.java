package com.chris.hello;

/**
 * Which Spotify refresh token to try. A new token (from SpotifyReceiver) is only a candidate: it is tried first, promoted by its first success, and
 * dropped after 3 failures in a row, so a bad swap can never cost the clock its working token. Pure logic, no Android types.
 */
final class TokenSwap {
    private String active, candidate;
    private int fails;
    private String note = "";

    TokenSwap(String active) { this.active = active == null ? "" : active; }

    /** Ignored when empty or equal to the active token. */
    void setCandidate(String t) {
        if (t == null || t.length() == 0 || t.equals(active)) return;
        candidate = t; fails = 0; note = "trying a new token";
    }

    /** Tokens to try, in order. */
    String[] order() { return candidate != null ? new String[]{candidate, active} : new String[]{active}; }

    /** Records how a refresh with `used` went. Only the candidate's results change anything. */
    void result(String used, boolean ok) {
        if (candidate == null || !candidate.equals(used)) return;
        if (ok) { active = candidate; candidate = null; fails = 0; note = "new token active"; }
        else if (++fails >= 3) { candidate = null; fails = 0; note = "new token failed 3 times, back on the old token"; }
        else note = "new token failed " + fails + " of 3";
    }

    /** Spotify sometimes answers a refresh with a new refresh token: it replaces `used` when that is the active token (call result() first). */
    void rotate(String used, String fresh) {
        if (fresh != null && fresh.length() > 0 && used != null && used.equals(active)) active = fresh;
    }

    String active() { return active; }
    boolean hasCandidate() { return candidate != null; }
    String note() { return note; }
}

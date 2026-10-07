package com.chris.hello;

import org.json.JSONArray;
import org.json.JSONObject;

/**
 * Decides whether a Vosk result (from a recogniser limited to "alfred", "hey alfred" and [unk]) is the wake phrase.
 * "hey alfred" is accepted at moderate confidence; the bare word is stricter, and "alfred" inside a longer sentence
 * (a lyric, a conversation about Alfred) is never accepted.
 */
final class WakeLogic {
    static final double HEY_MIN = 0.55, BARE_MIN = 0.80;
    private WakeLogic() {}

    static final class Verdict {
        final boolean accept; final String heard; final double conf; final String why;
        Verdict(boolean accept, String heard, double conf, String why) { this.accept = accept; this.heard = heard; this.conf = conf; this.why = why; }
    }

    /** resultJson is Vosk's getResult()/getFinalResult() output with words enabled. Returns null when nothing was heard at all. */
    static Verdict decide(String resultJson) {
        try {
            JSONObject o = new JSONObject(resultJson);
            String text = o.optString("text", "").trim();
            if (text.length() == 0) return null;
            if (!text.contains("alfred")) return new Verdict(false, text, 0, "no wake word");
            JSONArray w = o.optJSONArray("result");
            double conf = 0;
            if (w != null) for (int i = 0; i < w.length(); i++) { JSONObject x = w.getJSONObject(i); if ("alfred".equals(x.optString("word"))) conf = Math.max(conf, x.optDouble("conf", 0)); }
            if (text.equals("hey alfred")) return conf >= HEY_MIN ? new Verdict(true, text, conf, "hey alfred") : new Verdict(false, text, conf, "hey alfred, low confidence");
            if (text.equals("alfred")) return conf >= BARE_MIN ? new Verdict(true, text, conf, "bare word") : new Verdict(false, text, conf, "bare word, low confidence");
            return new Verdict(false, text, conf, "inside other speech");
        } catch (Exception e) { return null; }
    }
}

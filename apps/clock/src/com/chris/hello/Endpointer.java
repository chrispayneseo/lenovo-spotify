package com.chris.hello;

/** Decides when a spoken phrase has ended, from the loudness of consecutive blocks (pure logic, no Android). */
final class Endpointer {
    static final int WAIT = 0, SPEECH = 1, END = 2, NO_SPEECH = 3, TOO_LONG = 4;
    private final int silenceMs, noSpeechMs, maxMs;
    private double noise = -1;
    private int calibrating = 5;                     // first blocks only lower the noise floor estimate
    private boolean speech;
    private long elapsed, silent, spoken;

    Endpointer(int silenceMs, int noSpeechMs, int maxMs) { this.silenceMs = silenceMs; this.noSpeechMs = noSpeechMs; this.maxMs = maxMs; }

    boolean heardSpeech() { return speech; }

    /** rms: raw (ungained) block loudness, 0..32768. */
    int feed(double rms, int blockMs) {
        elapsed += blockMs;
        if (noise < 0) noise = rms;
        if (calibrating > 0) { calibrating--; noise = Math.min(Math.min(noise, rms), 150); }   // a quiet room is about 30; capped so speaking from the first block still counts
        boolean loud = rms > noise * 2.5 + 20;
        if (loud) { speech = true; spoken += blockMs; silent = 0; }
        else {
            noise = 0.9 * noise + 0.1 * rms;
            if (speech) silent += blockMs;
        }
        if (elapsed >= maxMs) return TOO_LONG;
        if (speech && silent >= silenceMs && spoken >= 300) return END;
        if (!speech && elapsed >= noSpeechMs) return NO_SPEECH;
        return speech ? SPEECH : WAIT;
    }
}

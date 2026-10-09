package com.chris.updater;

/**
 * How long an installed update has really been running. The health deadline used to be wall-clock time since the install, so a power cut or a
 * flash session right after an update (the clock off for 20+ minutes) made the next check roll the update back and block that version.
 * Time spent powered off must not count. Pure arithmetic (tested on a desktop JVM).
 */
final class HealthClock {
    private HealthClock() { }

    /**
     * @param installWall wall clock at install, installUp elapsedRealtime at install (ms since that boot)
     * @param nowWall     wall clock now, nowUp elapsedRealtime now
     * @return milliseconds the clock has been powered since the install (same boot: the difference; after a reboot: only this boot's uptime)
     */
    static long awakeMs(long installWall, long installUp, long nowWall, long nowUp) {
        long bootThen = installWall - installUp, bootNow = nowWall - nowUp;
        if (Math.abs(bootNow - bootThen) < 120000) return Math.max(0, nowUp - installUp);
        return Math.max(0, nowUp);
    }
}

#!/usr/bin/env python3
"""Summarises `adb shell dumpsys gfxinfo <package> framestats` (the last ~120 frames) by phase, so you can see where frame time goes.

    adb shell dumpsys gfxinfo com.chris.hello framestats | python3 tools/perf/framestats_summary.py

Phases (ms): input (vsync to input handling), traversals (UI-thread layout/measure), record (UI-thread drawing; for a WebView this is
where its draw is recorded), queue (waiting for the render thread), sync, issue (render thread issuing GL commands: a WebView's own drawing
happens here), swap (waiting for the GPU after the swap), total (intended vsync to completed). Reads stdin, standard library only."""
import statistics, sys

PHASES = [("input", "Vsync", "HandleInputStart"), ("traversals", "PerformTraversalsStart", "DrawStart"), ("record", "DrawStart", "SyncQueued"),
          ("queue", "SyncQueued", "SyncStart"), ("sync", "SyncStart", "IssueDrawCommandsStart"), ("issue", "IssueDrawCommandsStart", "SwapBuffers"),
          ("swap", "SwapBuffers", "FrameCompleted"), ("total", "IntendedVsync", "FrameCompleted")]


def parse(text):
    header, rows = None, []
    for line in text.splitlines():
        line = line.strip()
        if line.startswith("Flags,"):
            header = [h for h in line.split(",") if h]
        elif header and line and line[0].isdigit() and "," in line:
            vals = [v for v in line.split(",") if v != ""]
            if len(vals) >= len(header):
                try:
                    rows.append(dict(zip(header, (int(v) for v in vals[:len(header)]))))
                except ValueError:
                    pass
    return rows


def pct(xs, p):
    xs = sorted(xs)
    return xs[min(len(xs) - 1, int(len(xs) * p))]


def summarise(rows):
    rows = [r for r in rows if r.get("Flags", 0) & 1 == 0 and r.get("FrameCompleted", 0) > r.get("IntendedVsync", 0)]
    out = []
    for name, a, b in PHASES:
        xs = [(r[b] - r[a]) / 1e6 for r in rows if a in r and b in r and r[a] > 0 and r[b] >= r[a]]
        if xs:
            out.append((name, statistics.median(xs), pct(xs, 0.9), max(xs)))
    return len(rows), out


def main():
    rows = parse(sys.stdin.read())
    n, table = summarise(rows)
    if not n:
        sys.exit("No frames found: swipe for a while, then run this straight away.")
    print("frames: %d   (ms)         median     90th      worst" % n)
    for name, med, p90, mx in table:
        print("  %-11s %20.1f %9.1f %10.1f" % (name, med, p90, mx))


if __name__ == "__main__":
    main()

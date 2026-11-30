#!/usr/bin/env python3
"""Checks framestats_summary.py on made-up framestats text.  python3 tools/perf/test_framestats_summary.py"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import framestats_summary as f

H = "Flags,IntendedVsync,Vsync,OldestInputEvent,NewestInputEvent,HandleInputStart,AnimationStart,PerformTraversalsStart,DrawStart,SyncQueued,SyncStart,IssueDrawCommandsStart,SwapBuffers,FrameCompleted,DequeueBufferDuration,QueueBufferDuration,"
def row(flags, t0, issue_ms, total_ms):
    ms = 1000000
    v = [flags, t0, t0, 0, 0, t0 + 1 * ms, t0 + 1 * ms, t0 + 2 * ms, t0 + 3 * ms, t0 + 4 * ms, t0 + 5 * ms, t0 + 6 * ms, t0 + (6 + issue_ms) * ms, t0 + total_ms * ms, 100, 100]
    return ",".join(str(x) for x in v) + ","
text = "---PROFILEDATA---\n" + H + "\n" + "\n".join([row(0, 1000000000 * (i + 1), 10, 30) for i in range(5)] + [row(1, 9000000000, 99, 99)]) + "\n---PROFILEDATA---\n"
rows = f.parse(text)
assert len(rows) == 6, len(rows)
n, table = f.summarise(rows)
assert n == 5, "the flagged frame is left out"
d = {name: (med, p90, mx) for name, med, p90, mx in table}
assert abs(d["issue"][0] - 10) < 0.01 and abs(d["total"][0] - 30) < 0.01 and abs(d["record"][0] - 1) < 0.01, d
assert f.summarise(f.parse("nothing here"))[0] == 0
print("framestats_summary tests ok")

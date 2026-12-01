import datetime as dt, sys
sys.path.insert(0, ".")
import bins as b

fails = 0
def check(name, cond):
    global fails
    print(("ok   " if cond else "FAIL ") + name)
    if not cond: fails += 1

D = dt.date
B = b.Bins(D(2026, 12, 3), "recycling", b.parse_exceptions("2026-12-24=2026-12-23"))
up = B.upcoming(D(2026, 12, 1), 6)
check("alternates from the anchor", [(x["d"], x["t"]) for x in up[:3]] == [("2026-12-03", "recycling"), ("2026-12-10", "household"), ("2026-12-17", "recycling")])
check("christmas exception moves 24th to 23rd", ("2026-12-23", "household") in [(x["d"], x["t"]) for x in up])
Q = b.Bins(D(2026, 4, 2), "household")                      # week of Mon 6 Apr 2026 is a bank holiday: Thursday 9th -> Friday 10th
check("bank holiday Monday moves to Friday", "2026-04-10" in [x["d"] for x in Q.upcoming(D(2026, 4, 7), 3)] and "2026-04-09" not in [x["d"] for x in Q.upcoming(D(2026, 4, 7), 3)])
check("kinds keep alternating across a shift", [x["t"] for x in Q.upcoming(D(2026, 4, 2), 3)] == ["household", "recycling", "household"])
S = b.Bins(D(2026, 12, 3), "recycling", b.parse_exceptions("2026-12-10=skip"))
check("skip removes a collection", "2026-12-10" not in [x["d"] for x in S.upcoming(D(2026, 12, 1), 6)])
check("yesterday's collection still listed (dot until 08:30)", up[0]["d"] == "2026-12-03" and b.Bins(D(2026, 12, 3), "recycling").upcoming(D(2026, 12, 4), 2)[0]["d"] == "2026-12-03")
check("older ones dropped", b.Bins(D(2026, 12, 3), "recycling").upcoming(D(2026, 12, 5), 2)[0]["d"] == "2026-12-10")
check("anchor on wrong weekday refused", (lambda: [b.from_env({"BINS_ANCHOR": "2026-12-04=recycling"})][0])() is None)
check("bad anchor off", b.from_env({"BINS_ANCHOR": "soon"}) is None and b.from_env({}) is None)
check("bad exceptions off", b.from_env({"BINS_ANCHOR": "2026-12-03=recycling", "BINS_EXCEPTIONS": "nope"}) is None)

import json, os, sys, time
os.environ["TZ"] = "UTC"; time.tzset()
sys.path.insert(0, ".")
import media as m

fails = 0
def check(name, cond):
    global fails
    print(("ok   " if cond else "FAIL ") + name)
    if not cond: fails += 1

# ---- parsers, canned replies ----
SON_MISSING = {"records": [
    {"id": 11, "seriesId": 1, "seasonNumber": 3, "episodeNumber": 1, "series": {"title": "Severance"}},
    {"id": 12, "seriesId": 1, "seasonNumber": 3, "episodeNumber": 2, "series": {"title": "Severance"}},
    {"id": 13, "seriesId": 2, "seasonNumber": 4, "episodeNumber": 1, "series": {"title": "The Bear"}}]}
check("sonarr: grouped per series+season with a count", m.parse_arr_wanted(SON_MISSING, "tv") == [
    {"title": "Severance S03", "note": "missing 2 eps"}, {"title": "The Bear S04", "note": "missing 1 ep"}])
cmds = [{"name": "SeriesSearch", "status": "started", "body": {"seriesId": 1}}, {"name": "MoviesSearch", "status": "queued", "body": {"movieIds": [7]}},
        {"name": "EpisodeSearch", "status": "completed", "body": {"episodeIds": [13]}}]
ids = m.parse_arr_commands(cmds)
check("commands: only running ones count", ids == {("s", 1), ("m", 7)})
check("sonarr: a running search says searching", m.parse_arr_wanted(SON_MISSING, "tv", ids)[0] == {"title": "Severance S03", "note": "searching"}
      and m.parse_arr_wanted(SON_MISSING, "tv", ids)[1]["note"] == "missing 1 ep")
RAD_MISSING = {"records": [{"id": 7, "title": "Oppenheimer", "year": 2023}, {"id": 8, "title": "Dune: Part Two", "year": 2024}]}
check("radarr: not found yet / searching", m.parse_arr_wanted(RAD_MISSING, "movie", ids) == [
    {"title": "Oppenheimer", "note": "searching"}, {"title": "Dune: Part Two", "note": "not found yet"}])
check("wanted: junk reply -> empty list", m.parse_arr_wanted({}, "tv") == [] and m.parse_arr_wanted(None, "movie") == [])
QUEUE = {"records": [{"downloadId": "ABC123", "title": "Severance.S02E04.2160p.WEB", "series": {"title": "Severance"}, "episode": {"seasonNumber": 2, "episodeNumber": 4}},
                     {"downloadId": "DEF456", "title": "Dune.2024.2160p", "movie": {"title": "Dune: Part Two", "year": 2024}}]}
check("queue: clean titles keyed by lower-case hash", m.parse_arr_queue(QUEUE) == {"abc123": "Severance S02E04", "def456": "Dune: Part Two"})
T = [{"hash": "abc123", "name": "Severance.S02E04.raw", "progress": 0.71, "dlspeed": 4_400_000},
     {"hash": "zzz", "name": "Some.Raw.Name", "progress": 0.2, "dlspeed": 9_000_000}] + [{"hash": "h%d" % i, "name": "x%d" % i, "progress": 0, "dlspeed": 0} for i in range(4)]
q = m.parse_qbit(T, {"abc123": "Severance S02E04"})
check("qbit: clean title else raw name, percent, speed", q["items"][0] == {"title": "Some.Raw.Name", "pct": 20, "speed": 9000000}
      and {"title": "Severance S02E04", "pct": 71, "speed": 4400000} in q["items"])
check("qbit: all six shown (the page scrolls), none left over, total speed", len(q["items"]) == 6 and q["more"] == 0 and q["speed"] == 13400000)
TT = [{"hash": "h%d" % i, "name": "n%d" % i, "progress": 0.5, "dlspeed": 1000 + i} for i in range(35)]
q35 = m.parse_qbit(TT, {})
check("qbit: at most 30 sent, the rest counted, fastest first", len(q35["items"]) == 30 and q35["more"] == 5 and q35["speed"] == sum(1000 + i for i in range(35)) and q35["items"][0]["speed"] == 1034)
check("qbit: nothing downloading", m.parse_qbit([], {}) == {"items": [], "more": 0, "speed": 0})
NOW = 1_700_000_000 + 5 * 3600
DAY = 86400
PLEX = {"MediaContainer": {"Metadata": [
    {"type": "episode", "grandparentTitle": "Shōgun", "parentIndex": 1, "index": 10, "title": "A Dream", "addedAt": NOW - 60},
    {"type": "movie", "title": "Dune: Part Two", "addedAt": NOW - 20 * 3600},
    {"type": "season", "parentTitle": "The Bear", "index": 3, "title": "Season 3", "addedAt": NOW - 2 * DAY - 100}]}}
pl = m.parse_plex_recent(PLEX, NOW)
check("plex: titles and relative days", [(x["title"], x["when"]) for x in pl] == [("Shōgun S01E10", "today"), ("Dune: Part Two", "yesterday"), ("The Bear S03", "2 days ago")])
check("plex: nine all shown, 25 capped at 20, junk -> empty", len(m.parse_plex_recent({"MediaContainer": {"Metadata": [{"type": "movie", "title": "t%d" % i, "addedAt": NOW} for i in range(9)]}}, NOW)) == 9
      and len(m.parse_plex_recent({"MediaContainer": {"Metadata": [{"type": "movie", "title": "t%d" % i, "addedAt": NOW - i} for i in range(25)]}}, NOW)) == 20
      and m.parse_plex_recent({}, NOW) == [])

# ---- Media: fake transport ----
class Net:
    def __init__(self): self.calls, self.fail, self.code = [], set(), {}
    def __call__(self, method, url, headers, post=None):
        self.calls.append((method, url))
        for name in self.fail:
            if name in url: raise OSError("down")
        for name, code in self.code.items():
            if name in url: return code, b"{}", {}
        if "/api/v2/auth/login" in url: return 200, b"Ok.", {"Set-Cookie": "SID=abc; HttpOnly"}
        if "8989" in url and "wanted/missing" in url: return 200, json.dumps(SON_MISSING).encode(), {}
        if "7878" in url and "wanted/missing" in url: return 200, json.dumps(RAD_MISSING).encode(), {}
        if "/api/v3/command" in url: return 200, json.dumps(cmds).encode(), {}
        if "8989" in url and "/queue" in url: return 200, json.dumps(QUEUE).encode(), {}
        if "7878" in url and "/queue" in url: return 200, b'{"records": []}', {}
        if "/api/v2/torrents/info" in url: return 200, json.dumps(T[:2]).encode(), {}
        if "/library/recentlyAdded" in url: return 200, json.dumps(PLEX).encode(), {}
        return 404, b"{}", {}
SECRETS = ["son-secret-key", "rad-secret-key", "qb-secret-user", "qb-secret-pass", "plex-secret-tok"]
CFG = {"services": {"sonarr": {"url": "http://192.168.0.5:8989", "key": SECRETS[0]}, "radarr": {"url": "http://192.168.0.5:7878", "key": SECRETS[1]},
                    "qbittorrent": {"url": "http://192.168.0.5:8080", "user": SECRETS[2], "password": SECRETS[3]}, "plex": {"url": "http://192.168.0.5:32400", "token": SECRETS[4]}}}
class Clock:
    t = float(NOW)
    def __call__(self): return self.t
def walk(o):
    if isinstance(o, dict):
        for k, v in o.items(): yield str(k); yield from walk(v)
    elif isinstance(o, (list, tuple)):
        for v in o: yield from walk(v)
    else: yield str(o)

net, clk = Net(), Clock()
M = m.Media(CFG, http=net, clock=clk, ttl=60)
s = M.snapshot()
check("snapshot: all four sources fill their lists", s["errors"] == {} and [x["title"] for x in s["looking"]][:2] == ["Severance S03", "The Bear S04"] and len(s["looking"]) == 4
      and s["downloading"]["items"][0]["title"] in ("Severance S02E04", "Some.Raw.Name") and len(s["plex"]) == 3 and s["t"] == NOW)
check("snapshot: downloading uses the *arr clean title", {"title": "Severance S02E04", "pct": 71, "speed": 4400000} in s["downloading"]["items"])
n = len(net.calls); M.snapshot()
check("cache: a second call within ttl makes no request", len(net.calls) == n)
check("no configured secret appears anywhere in the answer", not any(sec in x for sec in SECRETS for x in walk(s)))
check("secrets travel only as headers/forms (login body not in url)", not any(sec in url for _, url in net.calls for sec in SECRETS))

net2 = Net(); net2.fail.add(":8989"); clk2 = Clock()
M2 = m.Media(CFG, http=net2, clock=clk2, ttl=60)
s2 = M2.snapshot()
check("one source down: only it errors, the others answer", s2["errors"] == {"sonarr": "not reachable"} and [x["title"] for x in s2["looking"]] == ["Oppenheimer", "Dune: Part Two"]
      and s2["plex"] and s2["downloading"] is not None)
net3 = Net(); clk3 = Clock(); M3 = m.Media(CFG, http=net3, clock=clk3, ttl=60); M3.snapshot()
net3.fail.add(":8989"); clk3.t += 120
s3 = M3.snapshot()
check("stale copy kept after a source fails, with its age", s3["errors"] == {"sonarr": "not reachable"} and len(s3["looking"]) == 4 and 119 <= s3["ages"]["sonarr"] <= 121 and s3["ages"]["plex"] < 5)
net4 = Net(); net4.code = {":8989": 401, ":32400": 403}
s4 = m.Media(CFG, http=net4, clock=Clock(), ttl=60).snapshot()
check("401/403 -> rejected", s4["errors"].get("sonarr") == "rejected" and s4["errors"].get("plex") == "rejected" and "radarr" not in s4["errors"])
class BadLogin(Net):
    def __call__(self, method, url, headers, post=None):
        if "/api/v2/auth/login" in url: return 200, b"Fails.", {}
        return Net.__call__(self, method, url, headers, post)
check("qbittorrent 'Fails.' login -> rejected", m.Media(CFG, http=BadLogin(), clock=Clock()).snapshot()["errors"].get("qbittorrent") == "rejected")
class NewQbit(Net):                    # qBittorrent 5.x as seen on the real Dell: login answers 204 with no body, cookie QBT_SID_8081
    def __init__(self): Net.__init__(self); self.cookies = []
    def __call__(self, method, url, headers, post=None):
        if "/api/v2/auth/login" in url: self.calls.append((method, url)); return 204, b"", {"Set-Cookie": "QBT_SID_8081=zzz; HttpOnly; SameSite=Strict; path=/"}
        if "/api/v2/torrents/info" in url: self.cookies.append(headers.get("Cookie"))
        return Net.__call__(self, method, url, headers, post)
nq = NewQbit(); mq = m.Media(CFG, http=nq, clock=Clock(), ttl=1)
sq = mq.snapshot()
check("qBittorrent 204-with-no-body login is accepted, downloads shown", "qbittorrent" not in sq["errors"] and sq["downloading"] and sq["downloading"]["items"])
check("...and the server's own cookie (any name) is sent back", nq.cookies == ["QBT_SID_8081=zzz"])
mq.clock = lambda: float(NOW) + 500; mq.snapshot()
check("...and reused without logging in again", sum(1 for _, u in nq.calls if "/auth/login" in u) == 1 and nq.cookies[-1] == "QBT_SID_8081=zzz")
class BadLogin204(NewQbit):
    def __call__(self, method, url, headers, post=None):
        if "/api/v2/auth/login" in url: return 403, b"banned", {}
        return NewQbit.__call__(self, method, url, headers, post)
check("qBittorrent login 403 (banned) -> rejected", m.Media(CFG, http=BadLogin204(), clock=Clock()).snapshot()["errors"].get("qbittorrent") == "rejected")
BIG = {"records": [{"id": 100 + i, "seriesId": 100 + i, "seasonNumber": 1, "episodeNumber": 1, "series": {"title": "Show %d" % i}} for i in range(45)]}
class BigNet(Net):
    def __call__(self, method, url, headers, post=None):
        if "8989" in url and "wanted/missing" in url: return 200, json.dumps(BIG).encode(), {}
        return Net.__call__(self, method, url, headers, post)
sb = m.Media(CFG, http=BigNet(), clock=Clock()).snapshot()
check("looking for: 45 shows and 2 films are capped at 40, the Sonarr ones first", len(sb["looking"]) == 40 and sb["looking"][0]["title"] == "Show 0 S01")
# ---- an item that is in the download queue is no longer "looking for"
QSON = {"records": [{"downloadId": "A1", "episodeId": 11, "seriesId": 1, "status": "downloading", "series": {"title": "Severance"}, "episode": {"seasonNumber": 3, "episodeNumber": 1}},
                    {"downloadId": "A2", "episodeId": 13, "seriesId": 2, "status": "paused", "series": {"title": "The Bear"}, "episode": {"seasonNumber": 4, "episodeNumber": 1}},
                    {"downloadId": "A3", "episodeId": 99, "seriesId": 9, "status": "completed", "series": {"title": "Elsewhere"}, "episode": {"seasonNumber": 1, "episodeNumber": 1}}]}
QRAD = {"records": [{"downloadId": "B1", "movieId": 8, "status": "queued", "movie": {"title": "Dune: Part Two", "year": 2024}},
                    {"downloadId": "B2", "movieId": 7, "status": "failed", "movie": {"title": "Oppenheimer", "year": 2023}}]}
check("queued ids: episodes and films that are actively coming, not paused/failed/warning ones", m.parse_arr_queued_ids(QSON, "tv") == {11, 99} and m.parse_arr_queued_ids(QRAD, "movie") == {8})
check("queued ids: junk -> empty set", m.parse_arr_queued_ids({}, "tv") == set() and m.parse_arr_queued_ids(None, "movie") == set())
check("wanted: one of two missing episodes is downloading -> the count drops", m.parse_arr_wanted(SON_MISSING, "tv", frozenset(), {11})[0] == {"title": "Severance S03", "note": "missing 1 ep"})
check("wanted: every missing episode of a show is downloading -> the show leaves the list", [x["title"] for x in m.parse_arr_wanted(SON_MISSING, "tv", frozenset(), {11, 12})] == ["The Bear S04"])
check("wanted: a film that is downloading leaves the list", [x["title"] for x in m.parse_arr_wanted(RAD_MISSING, "movie", frozenset(), {8})] == ["Oppenheimer"])
class QueueNet(Net):
    def __call__(self, method, url, headers, post=None):
        if "8989" in url and "/queue" in url: return 200, json.dumps(QSON).encode(), {}
        if "7878" in url and "/queue" in url: return 200, json.dumps(QRAD).encode(), {}
        return Net.__call__(self, method, url, headers, post)
sq2 = m.Media(CFG, http=QueueNet(), clock=Clock()).snapshot()
check("Media: Severance S03 still looked for, The Bear (paused) and Oppenheimer (failed) still listed, Dune (queued) gone", [(x["title"], x["note"]) for x in sq2["looking"]] ==
      [("Severance S03", "searching"), ("The Bear S04", "missing 1 ep"), ("Oppenheimer", "searching")])
class QueueDown(QueueNet):
    def __call__(self, method, url, headers, post=None):
        if "/queue" in url: raise OSError("down")
        return Net.__call__(self, method, url, headers, post)
sd = m.Media(CFG, http=QueueDown(), clock=Clock()).snapshot()
check("queue unreachable: nothing is hidden and nothing errors", sd["errors"] == {} and len(sd["looking"]) == 4)
only = {"services": {"plex": CFG["services"]["plex"]}}
so = m.Media(only, http=Net(), clock=Clock()).snapshot()
check("unconfigured sources are None, not errors", so["looking"] is None and so["downloading"] is None and so["plex"] and so["errors"] == {})
print("media tests %s" % ("ok" if not fails else "FAILED (%d)" % fails))
sys.exit(1 if fails else 0)

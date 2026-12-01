# Home pages (Media + Status) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Two new clock pages, Media (looking for / downloading / new in Plex, titles shown) and Status (are things working), plus an alert dot on the clock face, fed by a new Dell-side module.

**Architecture:** The Dell service (`tools/voice/clock_voice_service.py`) gains `media.py` (Sonarr, Radarr, qBittorrent, Plex read straight from their APIs) and `status.py` (Home Assistant states + service reachability + Dell health + the clock's own pushed health) and serves `GET /home/media`, `GET /home/status`, `POST /home/clock`. The clock follows the existing Bins/Departures pattern: a small Java class asks the Dell, caches the last good JSON, pushes it into the page; two new pages and a dot live in `apps/clock-ui/index.html`.

**Tech Stack:** Python 3 stdlib (Dell), Java 8 (clock shell, org.json), vanilla JS/CSS in one HTML file, Playwright (Python) page tests.

**Spec:** `docs/superpowers/specs/2026-12-01-home-pages-design.md`

## Global Constraints
- No API key, token or password on the clock, in git, in logs or in any JSON the Dell serves. Secrets come from env vars named in a config file; the config file holds env var NAMES only.
- Clock talks to the Dell only through `DellVoice.request(...)` (private IPv4, shared `X-Token`); no new network path.
- Display only: no write call to Sonarr/Radarr/qBittorrent/Plex/Home Assistant anywhere.
- Text only, no posters. Titles shown (spec decision 2026-12-01); presence shown as "N of M home", names one tap away.
- 800x480, Chromium 87 WebView (no `??`/`?.` in page JS, as in the rest of `index.html`); day, night and amber themes via existing CSS variables.
- Existing swipe order, dot counts and idle return must not change when the Dell has not set up the home pages (both pages hidden, like Departures).
- Source shapes (Sonarr/Radarr v3, qBittorrent v2, Plex, Home Assistant REST) are written from public descriptions and are NOT verified against Chris's live services: read tolerantly, say so in each module's docstring (as `trains.py` does), and tell Chris to compare `curl .../home/media` after setup.
- Branch `claude/youthful-albattani-bi3wxf` (already merged with `origin/claude/elegant-feynman-o5nyte`). Commit per task. Do not build/sign/publish the APK or touch `manifest.json`/`manifest.sig` (done on the Dell by Chris).
- Test commands: `python3 tools/voice/test_*.py` (run from `tools/voice`), `python3 apps/clock-ui/tests/test_*.py`, `bash apps/clock/tests/run_java_tests.sh`.

## Review Focus
1. A title with HTML, quotes, emoji or 120+ characters ("Dune: Part <Two> & \"Friends\"") is escaped and ellipsised, never breaks the 800x480 layout. (Task 6)
2. Nothing missing, nothing downloading, nothing recent: each column says so plainly ("Nothing missing"), never blank. (Task 6)
3. One source down (Sonarr times out) while others answer: only that column says "Sonarr not reachable", the rest still show, the answer is cached and labelled with its age. (Tasks 2, 6)
4. Home Assistant unreachable or token rejected (401): its light is red, presence reads "unknown", never "0 of 3 home". (Tasks 3, 6)
5. Alert dot flapping: a single failed fetch or a Wi-Fi blip must not light it; Dell silent for 10 minutes does (red); an answer older than 10 minutes never shows green. (Task 7)

---

### Task 1: Config loader
**Files:** Create `tools/voice/homecfg.py`, `tools/voice/home.example.json`, `tools/voice/test_homecfg.py`.
**Interfaces:**
- Produces: `homecfg.load(env: Mapping[str,str], path: str|None = None, log=lambda *a: None) -> dict | None`. Path defaults to `env["HOME_CONFIG"]` else `~/work/clock-voice/home.json`. Returns None (silent) when no file; None plus a log line (never a secret) when invalid. Result keys: `ha` `{url, token}` or None, `roles` `{role: entity_id}`, `people` `[entity_id]`, `services` `{sonarr|radarr|qbittorrent|plex: {url, key|user|password|token}}` (only those configured, secrets already resolved from env), `thresholds` `{disk_warn: 80, disk_bad: 92, clock_storage_warn: 80, temp_warn: 75}` merged with file overrides.
- File shape: `{"ha": {"url", "token_env"}, "roles": {...}, "people": [...], "services": {"sonarr": {"url", "key_env"}, "radarr": {"url", "key_env"}, "qbittorrent": {"url", "user_env", "pass_env"}, "plex": {"url", "token_env"}}, "thresholds": {...}}`. URLs must be `http://` or `https://` private-LAN hosts (reuse `private_peer` logic from the service for IP literals; hostnames allowed only if `allow_hostnames: true`).
- [ ] Step 1: tests: `valid file resolves secrets from env`; `missing env var for a configured service drops that service and logs its NAME, not a value`; `no file -> None, silent`; `bad JSON -> None + log`; `public IP url refused`; `thresholds merge`; `log output never contains any secret value` (assert over captured log).
- [ ] Step 2: run, expect FAIL. Step 3: implement `homecfg.py` and write `home.example.json` with placeholder IDs only. Step 4: run, expect all ok. Step 5: commit.

### Task 2: Media sources
**Files:** Create `tools/voice/media.py`, `tools/voice/test_media.py`.
**Interfaces:**
- Consumes: `homecfg.load(...)` result.
- Produces: pure parsers `parse_arr_wanted(js, kind) -> list[{title, note}]` (kind `"tv"|"movie"`; tv title `"Show S03"` style grouped per series with note `"missing N eps"`, movie note `"not found yet"`; a title also in the running-commands list gets note `"searching"`), `parse_arr_queue(js) -> dict[downloadId_lower, clean_title]`, `parse_qbit(torrents, clean) -> {items:[{title,pct,speed}], more:int, speed:int}` (items = active downloads, max 4, title from `clean` by hash else raw torrent name stripped of dots/quality tags is NOT required: raw name), `parse_plex_recent(js, now) -> list[{title, when}]` (max 5; episode title as `"Show S02E04"`; `when` = `"today"|"yesterday"|"N days ago"`), and `class Media(cfg, fetch=http_json, clock=time.time, ttl=60)` with `snapshot() -> {"t": int, "looking": list|None, "downloading": dict|None, "plex": list|None, "errors": {source: msg}}`. A failing source sets its value to the last good copy (or None) and `errors[source] = "not reachable" | "rejected"`; other sources unaffected. Cached `ttl` s; qBittorrent logs in with a session cookie (login failure -> `"rejected"`). `looking` is merged Sonarr + Radarr, max 6.
- [ ] Step 1: tests with canned JSON for each parser (names above, exact titles/notes asserted), `one source raising -> others present, errors names it`, `stale copy returned when source fails after success`, `cache: second call within ttl makes no fetch (counting fake)`, `401/403 -> "rejected"`, `no secret in any returned value` (walk the dict).
- [ ] Step 2: run, FAIL. Step 3: implement (endpoints: Sonarr/Radarr `/api/v3/wanted/missing`, `/api/v3/command`, `/api/v3/queue`; qBittorrent `/api/v2/auth/login`, `/api/v2/torrents/info?filter=downloading`; Plex `/library/recentlyAdded` with `Accept: application/json` and `X-Plex-Token` header). Step 4: run, ok. Step 5: commit.

### Task 3: Status sources and rules
**Files:** Create `tools/voice/status.py`, `tools/voice/test_status.py`.
**Interfaces:**
- Produces: `class HomeAssistant(url, token, fetch)` with `states() -> dict[entity_id, {state, last_changed, attributes}]` (raises `Rejected` on 401, `RuntimeError("not reachable")` otherwise); `dell_health(path="/") -> {diskPct:int, memPct:int, tempC:float|None, failed:[str]}` from `shutil.disk_usage`, `/proc/meminfo`, `/sys/class/thermal`, `systemctl --user --failed` (any failure -> field None / `[]`); `class ClockHealth` with `update(d: dict, now)` (accepts only keys `storagePct,wifiDbm,version,lastUpdateCheck,uptimeS`, ints/strings only, others dropped) and `view(now) -> dict|None` (adds `age`, None when never received); `evaluate(parts, th) -> {"lights":[{"id","label","state":"ok|warn|bad|unknown","note"}], "overall":"ok|warn|bad"}` pure; `class Status(cfg, ha, clock_health, media_probe, clock=time.time, ttl=30)` with `snapshot() -> {"t", "lights", "overall", "home": {"home":int,"total":int,"people":[{"name","home":bool}]} | {"unknown":true}, "broadband": {"up":bool,"pingMs":float|None,"downMbps":float|None,"lastOutage":str|None}, "dell": {...}, "clock": {...}|None}`.
- Light ids: `internet, dell, clock, ha, plex, qbit, arr`. Rules: internet bad when roles.broadband_up is `off`; dell warn disk>=disk_warn, bad >=disk_bad or temp>=temp_warn or failed services; clock warn storagePct>=clock_storage_warn, unknown when never received, warn when last report older than 15 min; ha bad when unreachable/rejected (presence then `{"unknown": true}`, other HA-derived lights `unknown`); plex/qbit/arr from `media_probe()` reachability (reuse `Media.snapshot()["errors"]`). `overall` = worst of lights, `unknown` counts as warn only for ha/clock.
- [ ] Step 1: tests: one per rule above with exact states; `HA 401 -> ha bad, home unknown, internet unknown`; `people from person.* states: 2 of 3`; `lastOutage from broadband entity last_changed when off->on`; `ClockHealth drops unknown keys and non-scalars`; `evaluate worst-wins`; `dell_health survives missing /proc paths (monkeypatched open)`.
- [ ] Step 2: run, FAIL. Step 3: implement. Step 4: run, ok. Step 5: commit.

### Task 4: Service endpoints
**Files:** Modify `tools/voice/clock_voice_service.py` (docstring list, `make_server(..., media=None, status=None)`, GET `/home/media`, GET `/home/status`, GET `/home?check=1`, POST `/home/clock` body limit 1024, `main()` wiring + startup log lines without secrets, add the new paths to the "unknown path" exclusion list); Create `tools/voice/test_home_service.py`.
**Interfaces:** Consumes `Media.snapshot()`, `Status.snapshot()`, `ClockHealth.update(d, now)`. Produces: 404 `{"error": "home not set up"}` when `media is None and status is None`; `/home?check=1` -> `{"exists": true, "media": bool, "status": bool}` (asks no source); 502 `{"error": "not reachable"}` on unexpected exceptions; POST `/home/clock` -> `{"ok": true}`, 400 on bad JSON.
- [ ] Step 1: tests (stub media/status like `test_service.py`): `token required (401) and private peer`; `404 when unset`; `check=1 asks no provider (counting stub)`; `media and status served`; `POST /home/clock reaches ClockHealth`; `bad JSON -> 400`; `no configured secret appears in any response body or captured log line`.
- [ ] Step 2: run, FAIL. Step 3: implement, following the `/bins` and `/departures` branches. Step 4: run `python3 tools/voice/test_home_service.py` and `python3 tools/voice/test_service.py`, ok. Step 5: commit.

### Task 5: Clock shell (Java)
**Files:** Create `apps/clock/src/com/chris/hello/HomeData.java`, `apps/clock/src/com/chris/hello/HomeHealth.java`, `apps/clock/tests/HomeHealthTest.java`; Modify `apps/clock/src/com/chris/hello/MainActivity.java`, `apps/clock/tests/run_java_tests.sh`.
**Interfaces:**
- `HomeData(Context, Sink media, Sink status)` (`Sink.push(String json)`), methods `check()` (GET `/home?check=1`; 404 pushes `{"off":true}` on both sinks and clears caches, otherwise pushes `{"exists":true}` once), `refreshMedia(boolean force)`, `refreshStatus(boolean force)` (GET `/home/media` / `/home/status`, min gap 20 s, cache last good JSON in SharedPreferences `home`, push; failures push `{"down":true}`), `cachedMedia()`, `cachedStatus()`, `status()` for the log view (`"HOME ..."`, no secrets).
- `HomeHealth.payload(long freeBytes, long totalBytes, int wifiDbm, String version, long lastUpdateCheckMs, long uptimeMs) -> String` (JSON with keys `storagePct,wifiDbm,version,lastUpdateCheck,uptimeS`); `HomeHealth.push(Context)` POSTs it to `/home/clock` every 5 minutes.
- `MainActivity`: fields, sinks calling `window.__homeMedia&&window.__homeMedia(json)` / `window.__homeStatus&&...`; `check()` at start+35 s then every 10 min; background `refreshStatus` every 2 min (feeds the dot); `@JavascriptInterface` `homeMedia()`, `homeStatus()`, `homeRefresh(String page)`; add `HOME` line to `speakerLog()`; bump `AndroidManifest.xml` to versionCode 58, versionName `2.5.0-home`.
- [ ] Step 1: `HomeHealthTest`: `payload percent from free/total`, `zero total does not divide by zero`, `keys exactly the five`, `no extra fields`. Add it to `run_java_tests.sh`. Step 2: run `bash apps/clock/tests/run_java_tests.sh`, FAIL. Step 3: implement both classes and the MainActivity wiring, mirroring `Bins.java`/`Departures.java`. Step 4: run Java tests, ok; compile-check the changed classes with `javac --release 8 -nowarn -cp /usr/share/java/json.jar:/usr/lib/android-sdk/platforms/android-23/android.jar` (report honestly if `MainActivity` cannot compile here). Step 5: commit.

### Task 6: Media and Status pages (UI)
**Files:** Modify `apps/clock-ui/index.html`; Create `apps/clock-ui/tests/test_home.py`.
**Interfaces:**
- Logical pages 12 (Media, element `#pmd`) and 13 (Status, element `#pst`), both `display:none` until the Dell says they exist. `ORDER = [0, 5, 7, 12, 13, 9, 1, 2, 4, 10, 11, 8, 6]`; `pageVisible`, `pageCount`, `showPage` clamp (max 13), `PGNAMES` (`'Media'`, `'Status'` at indexes 12, 13), the `page=` query (`media`, `status`), `buildDots` all include them.
- Hooks: `window.__homeMedia(o)`, `window.__homeStatus(o)` (`o.off` hides both and leaves the page if on it; `o.exists` shows them; `o.down` marks "The Dell is not reachable"), `window.__mdEnter(on)`, `window.__stEnter(on)` (poll `Android.homeRefresh('media'|'status')` every 60 s while on screen, redraw every 15 s). Previews: `?page=media&media=1` (sample data), `?page=status&status=ok|warn|bad|ha401`.
- Media layout: three columns per the design sketch, header per column, footer "Updated N min ago" (amber after 5 min, "Out of date" after 15), per-column error text from `errors`. Status layout: traffic-light row, then cards (home, broadband, Dell, clock), tap the home card to toggle names. All text through the existing `esc()`; long titles clipped with `text-overflow: ellipsis` in a single line.
- [ ] Step 1: `test_home.py` (Playwright, same harness as `test_bins.py`; `frozen=1&fbnone=1`): `pages hidden until pushed (dots unchanged: 3 idle)`; `pushed -> 2 more dots, order Clock..Agenda, Media, Status`; `{off:true} removes them`; `titles shown in each column`; `escaping: "<Two> & \"Friends\"" appears as text, no element injected`; `120-char title clipped, no horizontal overflow (scrollWidth <= 800)`; `empty lists show "Nothing missing" / "Nothing downloading" / "Nothing new"`; `Sonarr error only affects Looking for`; `HA 401 -> red HA light and "unknown" presence`; `Dell down note`; `stale footer after 6 min and 16 min (fake clock)`; `day, night, amber screenshots saved to apps/clock-ui/preview/home-*.png with no page errors`.
- [ ] Step 2: run, FAIL. Step 3: implement HTML, CSS (reuse departures `dp*` styles as the model, new `md*`/`st*` classes), JS and previews. Step 4: run `test_home.py`, `test_pages.py`, `test_lint.py`, `test_bins.py`, `test_agenda.py`, ok. Step 5: look at the screenshots (day, night, amber) and fix anything cut off; commit.

### Task 7: Alert dot on the clock face
**Files:** Modify `apps/clock-ui/index.html`; extend `apps/clock-ui/tests/test_home.py`.
**Interfaces:** Element `#alertdot` on page 0, shown by `setAlert(level)` where level is `null|"warn"|"bad"`; derived from the last status answer: show only if the answer is under 10 minutes old and `overall != "ok"`, OR no successful answer for 10 minutes while the Dell has been set up (then `"bad"`, note "Dell unreachable"); a single `down` push does nothing. Tap opens page 13. Position per face (flip, light, ring) must not overlap the date, weather strip, mic button or bins colon; builder picks, verified by screenshots. Night/amber: dimmed, same colour meaning.
- [ ] Step 1: tests: `no dot when ok`; `warn answer -> amber dot, bad -> red`; `one down push, then ok -> no dot`; `no answer for 10 min -> red`; `answer 11 min old and ok -> no green claim (dot cleared only by a fresh ok)`; `tap opens Status page`; `dot never overlaps date/mic (bounding boxes) on flip, light, ring`; `dot absent when pages not set up`.
- [ ] Step 2: run, FAIL. Step 3: implement. Step 4: run full UI suite. Step 5: commit.

### Task 8: Docs and full verification
**Files:** Modify `OPERATIONS.md` (new "Home pages (v58)" section), `LOG.md` (dated entry), `tools/voice/README.md` (setup: env file lines with placeholders, `home.json` from `home.example.json`, `curl` checks), `PLAN.md` (mark scoped item done); Delete `TODO-work-calendar.md` only if Chris has done it (do NOT delete now).
- [ ] Step 1: write the docs: setup steps for the Dell (`HA_TOKEN`, `SONARR_KEY`, `RADARR_KEY`, `QBIT_USER`, `QBIT_PASS`, `PLEX_TOKEN` in the 600 env file, `HOME_CONFIG` path, `systemctl --user restart clock-voice`), what each page shows, alert dot rules and thresholds, the "not verified against live services" caveat, and the release step Chris must do (`bash tools/update/make_update.sh "notes"` on the Dell, upload files).
- [ ] Step 2: run everything: `python3 tools/voice/test_*.py` (each), `python3 apps/clock-ui/tests/test_*.py` (each), `bash apps/clock/tests/run_java_tests.sh`. Expected: every script prints its all-ok line. Report any failure honestly.
- [ ] Step 3: `grep -rn` the diff for anything that looks like a key, token or private IP/e-mail (none allowed); commit; push `claude/youthful-albattani-bi3wxf`.

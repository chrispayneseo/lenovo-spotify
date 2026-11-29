# Podcasts Page Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A read-only "Podcasts" page on the clock: last played episode, Up Next (when queued), and new episodes from the library.

**Architecture:** The Dell's Pocket Casts snapshot (`GET /podcasts`) gains `latest`, `new` and `newError`. The clock's existing `Podcasts.java` already caches and pushes that JSON to `window.__podcasts`; only the page in `apps/clock-ui/index.html` is new. No Java change.

**Tech Stack:** Python 3 (Dell service, plain-assert tests), single-file HTML/CSS/JS page (Playwright page tests with a fake `Android` bridge).

**Spec:** `docs/superpowers/specs/2026-11-29-podcasts-page-design.md`

## Global Constraints
- Read-only: no buttons, nothing tappable, no playback, no writes to Pocket Casts.
- No text under 16 px on the page. Swipe must work everywhere on the page (no `touch-action` that blocks horizontal swipe).
- Existing snapshot fields (`inProgress`, `upNext`, `queue`, `updated`) keep their shape; the old tests stay green.
- New-episode window: 14 days, newest first, 12 kept by the Dell, 4 rows shown plus "+N more". Up Next: 2 rows, hidden when empty. Refresh: on opening the page (existing 30 s throttle) and every 15 minutes while it is the visible page; older than 3 hours shows "Updated Nh ago".
- Page is logical page 8, id `p8`, name "Podcasts", placed in the swipe order after Weather and before Football (my change from the spec's "after Agenda": it keeps the Now playing slot where it is, so the player-page logic and its tests do not move; one line in `ORDER` to change).
- Nothing is versioned or released in this plan (no `versionCode` change).

## Review Focus
- Last played is a finished episode (`playingStatus` 3, position equals duration): the card shows "Finished", not "0 min left".
- `/user/new_releases` entries whose date does not parse: kept (not silently dropped), sorted last; if the route fails `new` is `null`, never `[]`.
- Dell off or Pocket Casts not set up (`{off:true}`): last good lists stay with "Updated Nh ago"; first run shows the setup hint, not a blank page.
- Very long episode titles and show names: clamped to two lines, nothing overflows the page.
- A show with no name or no cover: row still draws (placeholder tile, empty show text).
- Playing something while the page is open: pages logic is unchanged (the page neither hides nor steals focus).

---

### Task 1: Dell snapshot gains `latest`, `new`, `newError`

**Files:**
- Modify: `tools/voice/pocketcasts_client.py` (`_build`, plus helper `_epoch`)
- Test: `tools/voice/test_pocketcasts.py`

**Interfaces:**
- Produces: `snapshot()["latest"]`: `None` or `{"id","title","show","art","podcast","pos","dur","finished"}` (`finished` is a bool); `snapshot()["new"]`: `None` or a list (max 12) of `{"id","title","show","art","podcast","published","dur"}` with `published` in epoch seconds (0 if unparsable); `snapshot()["newError"]`: a short string or `None`.
- Helper: `_epoch(v) -> int` accepts an int/float epoch or an ISO 8601 string (with `Z` or an offset) and returns epoch seconds, `0` when it cannot parse.

- [ ] **Step 1: Write the failing tests** in `test_pocketcasts.py`, extending `fake` with `/user/history` and `/user/new_releases`, and a `state["noHistory"]` / `state["noNew"]` switch. Assertions (names as comments): `latest` is the first history item with `finished` true when `playingStatus == 3`; history route failing falls back to `inProgress[0]` with `finished` false; history empty and in-progress empty gives `latest is None`; `new` keeps only episodes newer than 14 days (`now` is injected: 1000.0 in the existing test, so use `published` values relative to it) and drops played ones (`playingStatus == 3`), sorted newest first, capped at 12, show name from the subscriptions map; an unparsable date is kept with `published == 0` after the parsable ones; new-releases route failing gives `new is None` and a non-empty `newError`; old keys unchanged (`snap["inProgress"]`, `snap["upNext"]` assertions still pass).
- [ ] **Step 2: Run** `python3 tools/voice/test_pocketcasts.py`; expected: fails on the first new assertion (`KeyError: 'latest'`).
- [ ] **Step 3: Implement** in `_build`: `latest` from `self._post("/user/history")["episodes"][0]` (wrapped in try; fall back to `prog[0]`), `new` from `self._post("/user/new_releases")["episodes"]` (wrapped in try: failure sets `new=None`, `newError=str(e)`), using `self.now()` for the window and `_epoch` for dates; write rows with the same field names as existing rows. Return the three new keys alongside the old ones.
- [ ] **Step 4: Run** `python3 tools/voice/test_pocketcasts.py` and `python3 tools/voice/test_service.py` and `python3 tools/voice/test_phonewatch.py`; expected: all pass (`/podcasts` returns the new keys with no service change).
- [ ] **Step 5: Commit** `git add tools/voice && git commit -m "Podcasts: Dell snapshot adds latest, new releases and newError"`

### Task 2: The Podcasts page

**Files:**
- Modify: `apps/clock-ui/index.html` (markup `#p8` before `#p6`, CSS beside the agenda rules, JS beside `renderAgenda`; registration in `ORDER`, `pageCount`, `PGNAMES`, the `showPage` clamp and the `want` query handling)
- Test: `apps/clock-ui/tests/test_pages.py`

**Interfaces:**
- Consumes: `window.__podcasts(o)` called by the shell with the Dell JSON (`latest`, `upNext`, `new`, `newError`, `updated`) or `{off:true}`; the bridge `Android.podcasts()` (cached JSON string) and `Android.podcastsRefresh()` (already in the fake bridge `INIT`).
- Produces: `window.__podcasts = function (o)`; `renderPodcasts()`; the page opens with `?page=podcasts` (or `8`); the sample data used in the desktop preview when `!NATIVE`.

- [ ] **Step 1: Write the failing page tests** (plain page for sample data, bridge page for `__podcasts` pushes): page count is 6 idle dots; swipe order puts Podcasts after Weather and before Football; with sample JSON the Last played card shows title, show, a progress bar and "N min left"; a finished last episode shows "Finished"; Up Next shows at most 2 rows and its section is absent when `upNext` is empty; New shows 4 rows plus "+3 more" for 7 entries, with Today/Yesterday labels from a fixed `Date.now()`; `new: null` shows "New episodes are not available right now"; `new: []` shows "Nothing new in the last 14 days"; `{off:true}` shows the setup hint; `latest: null` shows "Nothing played yet"; no `button` or `a` elements and no tap handlers on the page; data older than 3 hours shows "Updated 4h ago" (advance the fake clock); a 120-character title stays inside the card (element `scrollWidth <= clientWidth`); swipe from the page works in both directions.
- [ ] **Step 2: Run** `python3 apps/clock-ui/tests/test_pages.py`; expected: the new checks fail (page missing).
- [ ] **Step 3: Implement** the page to the sketch in the spec: left LAST PLAYED card (cover, title, show, bar, time left), right column UP NEXT (2 rows, hidden when empty) over NEW FROM YOUR LIBRARY (4 rows: cover, title, show, when, then "+N more"). Reuse the agenda card styling tokens (`--tile`, `--muted`, `--fg`); covers are `<img>` with `onerror` hiding and a tinted placeholder; rows clamp to one line (titles two). `whenLabel(epochSec)` returns Today / Yesterday / weekday (within 6 days) / `D Mon`. Load cached data at start via `Android.podcasts()`; call `Android.podcastsRefresh()` when the page becomes visible and every 15 minutes while visible. In the desktop preview (`!NATIVE`) fill sample data and honour `?podcasts=off|nonew|empty` for screenshots.
- [ ] **Step 4: Run** `python3 apps/clock-ui/tests/test_pages.py`; expected: `RESULT: all checks passed`. Then render `?page=podcasts` day and night once and look at both.
- [ ] **Step 5: Commit** `git add apps/clock-ui && git commit -m "Podcasts page: last played, Up Next and new episodes (read-only)"`

### Task 3: Docs and record

**Files:**
- Modify: `OPERATIONS.md` (new "Podcasts page" section), `LOG.md` (dated entry), `PLAN.md` (status line), `docs/superpowers/specs/2026-11-29-podcasts-page-design.md` (note the placement change)
- [ ] **Step 1:** Write the section and entries: what the page shows, the refresh rules, the unverified `/user/new_releases` and `/user/history` routes and how to see failures (`journalctl --user -u clock-voice`, and the `PODCASTS` line in the clock's log view), that it ships in v53 with the other pending work, and that it needs a Dell restart (`systemctl --user restart clock-voice`) after the code is pulled.
- [ ] **Step 2: Run** all four suites once more (`test_pocketcasts.py`, `test_service.py`, `test_phonewatch.py`, `test_pages.py`); expected: all pass.
- [ ] **Step 3: Commit and push** `git add -A docs OPERATIONS.md LOG.md PLAN.md && git commit -m "Docs: Podcasts page" && git push origin HEAD`

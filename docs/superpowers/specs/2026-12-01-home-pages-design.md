# Home pages for the clock: "Media" and "Status"

Date: 2026-12-01. Status: draft, waiting for Chris's approval. Nothing built yet.

## Intent
Chris wants to keep an eye on the house and the media stack from the clock without opening anything:
what is being looked for, what is downloading, what just arrived in Plex, and whether things are working.
Two new swipe pages, plus a small alert dot on the clock face.

## Goals
1. **Media page** (one page, three plain lists, titles shown):
   - *Looking for*: titles Sonarr/Radarr are searching for or have not found (with a short state: searching, missing N episodes, not found yet).
   - *Downloading*: active qBittorrent items with percentage and speed, "N more queued" below.
   - *New in Plex*: latest additions with relative dates (today, yesterday, 2 days ago).
2. **Status page** ("are things working"): traffic lights for internet, Dell, clock, Home Assistant, Plex, qBittorrent, Sonarr/Radarr; who is home; broadband (up/down, ping, last outage); Dell health (disk, RAM, temperature, containers/services failed); clock health (storage, Wi-Fi signal, app version, last update check).
3. **Alert dot** on the clock face: amber/red when something on the Status page is wrong; tapping it opens the Status page. Quiet when all is well.
4. Stale data is labelled ("as of 14:02"); if the Dell cannot be reached the Status page says "Dell unreachable" in red instead of showing old green lights.

## Non-goals
- No control: nothing is paused, started, approved or restarted from the clock. Display only.
- No history graphs beyond a small broadband strip (builder's call).
- No Lidarr/Prowlarr or other apps unless Chris names them (open item below).

## Anti-goals (a failure even if it technically works)
- Any API key, token or password on the clock or in the repo.
- The new pages making the clock slower or less stable: 1 GB RAM, Chromium 87 WebView, 800x480, and the existing pages must keep their frame rate.
- A noisy clock face: the alert dot must stay invisible while everything is fine.
- Fetching or storing posters/images on the clock beyond what the page needs (text only to start).

## Constraints
- Clock talks only to the Dell service over a private IPv4 address with the existing shared token (same as /podcasts, /bins, /buses).
- The Dell service is `tools/voice/clock_voice_service.py`; secrets live in the Dell's private env file (chmod 600), never in git.
- Sandbox cannot reach Chris's home network, so Dell-side code needs fake-data tests, and only Chris can try it for real.
- Work must be built on the newer line of the repo (`origin/claude/elegant-feynman-o5nyte` or its successor): the branch this doc is on is 8 weeks behind and lacks the Agenda, Stream Deck, bins and departures work. Merge it into the working branch first.
- Titles are shown on a clock others may see; that was Chris's explicit choice (2026-12-01).

## Approaches considered
- **A. Dell aggregator (chosen).** A new Dell module polls everything on a timer and serves `GET /home/media` and `GET /home/status`. Pros: keys stay on the Dell, clock stays light, same pattern as existing pages. Cons: if the Dell is down the pages are blind (shown explicitly as an alert).
- **B. Home Assistant as the only hub.** Pros: little code. Cons: HA integrations for Sonarr/Radarr/qBittorrent/Plex mostly give counts and speeds, not the titles Chris wants; a long-lived HA token would sit on the clock. Rejected as the only source, kept as a *source* inside A.
- **C. Clock calls each service directly.** Rejected: about six secrets on the clock, cross-origin problems, heavier app.
Chris chose: Dell in the middle with Home Assistant as a main source (2026-12-01).

## Decisions (as Chris decided them)
- Two pages: Media (looking for / downloading / new in Plex on one page) and Status (are things working).
- Titles shown. Plain, simple lists.
- Home Assistant is the source for: presence ("who is home"), broadband and Dell sensors where it has them, Plex/qBittorrent/Sonarr/Radarr up/down. Title-level data is read by the Dell straight from Sonarr, Radarr, qBittorrent and Plex.

## My calls (not yet confirmed by Chris)
- Show clean series/movie titles from Sonarr/Radarr where possible, not raw release names; fall back to the torrent name.
- Presence shown as "2 of 3 home" with names one tap away (Chris has not answered names vs counts).
- Poll every 30-60 s for Status, 60-120 s for Media; cache the last good answer on the Dell.
- Both pages always exist in the swipe order (not hidden when idle), placed after Agenda; the builder should check the dot count still fits and the idle return to the clock page still works.
- Alert dot rules: red = internet down, Dell/HA unreachable, backup/disk critical; amber = disk over 80 %, clock storage over 80 %, a service down. Thresholds are the builder's to tune.
- Text only; no posters.

## Left to the builder
- Exact Home Assistant entity IDs and how each maps to a light (needs Chris's entity list).
- Where Sonarr/Radarr/qBittorrent/Plex run (the Dell or another host) and their URLs; API shape per version.
- Whether the clock reports its own health to the Dell (push) or the Dell asks the clock (pull over ADB-Wi-Fi/DiagServer :5557). Prefer push using the existing token.
- Page layout at 800x480 in day and night/amber themes; preview states and tests following `apps/clock-ui/tests/` and `tools/voice/test_*.py` conventions.
- Docs: OPERATIONS.md section and LOG.md entry; setup lines for the Dell env file with placeholders only.

## Open items for Chris (needed at build time, not for approving this design)
1. Do Sonarr, Radarr, qBittorrent and Plex all run on the Dell, or on another machine?
2. Anything else to include (Lidarr, Prowlarr, others)?
3. The Home Assistant entity IDs (names only).
4. Names or counts for "who is home".

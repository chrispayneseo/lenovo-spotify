# Voice to Alfred: the Dell side

`clock_voice_service.py` (standard library plus faster-whisper) listens on the home network only. The clock sends a recorded phrase to `/transcribe`, shows what Whisper heard, and after 4 seconds (unless cancelled) sends the text to `/send`, which files it in Alfred's inbox exactly like a WhatsApp message (state `new`, then Alfred triages it and still asks for your approval). Audio is held in memory only and is never written to disk; the service log records lengths and timings, not text.

## Install (on the Dell, as Chris)
1. `python3 -m venv ~/work/clock-voice/venv && ~/work/clock-voice/venv/bin/pip install faster-whisper` (downloads the model the first time it is used; `base.en` is about 150 MB and fine on any recent CPU, `small.en` is more accurate and about 3x slower, `tiny.en` is the fastest).
2. Pick a secret (16+ characters) and keep it out of git: `openssl rand -hex 16`.
3. Find Alfred's inbox file on the host. Alfred's container sees it as `/inbox-data/whatsapp-inbox.sqlite3`; on the host it is that Docker volume or bind mount (`docker volume inspect` or the compose file). The service must be able to write to it (same user or group as the container's volume).
4. Run it (test first by hand):
   `CLOCK_VOICE_TOKEN=<secret> CLOCK_VOICE_MODEL=base.en ALFRED_WHATSAPP_DB=<host path to whatsapp-inbox.sqlite3> ~/work/clock-voice/venv/bin/python tools/voice/clock_voice_service.py`
   Then from the Dell: `curl -H "X-Token: <secret>" http://127.0.0.1:8765/health`.
5. When happy, make it a systemd user service (the Dell is on all day) with the same environment, and open port 8765 to the home network only (`ufw allow from 192.168.0.0/24 to any port 8765`). The service itself also refuses non-private addresses.

## Point the clock at it (needs v31, over ADB Wi-Fi)
`adb shell am broadcast -n com.chris.hello/.VoiceReceiver --es url http://<Dell's home IP>:8765 --es token <secret>`
Give the Dell a fixed address in the router first, or the clock will lose it. `--es url ''` clears the setting. The clock only accepts a private IPv4 address here (no names, no internet addresses).

## Tests
`python3 tools/voice/test_service.py` (stub transcriber, no Whisper needed).

## Logs under systemd
`journalctl --user -u clock-voice -f`. Each request logs one line (`transcribed N chars in X.Xs`, `filed clock.<id>`). Lines are flushed immediately; an older copy of the service buffered them, so update with `git pull` and `systemctl --user restart clock-voice`.

## Podcasts page (Pocket Casts, read-only)
Pocket Casts has no official API; the service uses the same unofficial endpoints community clients use (login, in-progress, Up Next, subscriptions), so it can break if Pocket Casts changes them. It only reads: nothing is marked played, queued or played. The login stays on the Dell.
1. Add two lines to `~/work/clock-voice/env` (keep the file `chmod 600`): `POCKETCASTS_EMAIL=...` and `POCKETCASTS_PASSWORD=...`. (Do not use `$` or quotes in the password, or put it in single quotes the systemd way: `POCKETCASTS_PASSWORD="..."` without special characters is safest.)
2. `systemctl --user restart clock-voice`, then `curl -H "X-Token: $(cat ~/work/clock-voice/token)" http://127.0.0.1:8765/podcasts` should show your in-progress and Up Next episodes (titles, shows, progress). A 404 means the two lines are missing; a 502 means the login or Pocket Casts failed (see `journalctl --user -u clock-voice -n 30`).
3. The clock (v35 or later) picks it up on its own: a Podcasts page appears between Now playing/Lyrics and the Focus timer. Nothing to set on the clock beyond the voice address and token it already has.
Tests: `python3 tools/voice/test_pocketcasts.py`.

### Playing podcasts on the clock (v36)
The same Pocket Casts login also lets the clock save where you are: it sends the playback position every 15 s (and when you pause), and "played" when an episode ends, to `POST /podcasts/progress` and `/podcasts/done` on this service, which pass them to Pocket Casts the way the phone app does. The clock gets an episode's audio address from `/podcasts` (or `GET /podcasts/url?uuid=`). To make the whole thing read-only again add `POCKETCASTS_WRITE=0` to the env file and restart; the clock then still plays but nothing is saved to Pocket Casts.

### Podcast playing in another app (v37)
The service also watches for a podcast playing in another Pocket Casts app and serves it at `GET /podcasts/now` for the clock to display (artwork, title, show, description). See OPERATIONS.md ("Podcast playing in another Pocket Casts app"). Optional env: `POCKETCASTS_WATCH=0` (off), `POCKETCASTS_POLL_IDLE=60`, `POCKETCASTS_POLL_ACTIVE=15`, `POCKETCASTS_HOLD=300` (seconds). Tests: `python3 tools/voice/test_phonewatch.py`. Watch it work: `journalctl --user -u clock-voice -f`.

## Flights map (v55, free ADS-B data)
`flights.py` (same service, same address and token) serves `GET /flights`: aircraft near the clock from adsb.lol plus type, owner and route from adsbdb.com. Set `FLIGHTS_LAT` and `FLIGHTS_LON` (keep them out of git) in `~/work/clock-voice/env` to switch it on; without them `/flights` answers 404 and the clock hides the page. Optional: `FLIGHTS_RADIUS_NM` (default 40), `FLIGHTS_SOURCE` (default `https://api.adsb.lol/v2`; `https://api.airplanes.live/v2` has the same shape but refused the Dell with 403), `FLIGHTS_LOOKUPS=0`. It only fetches while the clock asks (10 s cache), at most one adsbdb lookup per second, and keeps unknown aircraft/callsigns for an hour. Tests: `python3 tools/voice/test_flights.py`. Details and limits: OPERATIONS.md, "Flights map".

### Basemap for the Flights page
`basemap.py build --env ~/work/clock-voice/env` downloads coast, main roads, rail, runways and town names around `FLIGHTS_LAT`/`FLIGHTS_LON` (main tier radius `FLIGHTS_BASEMAP_RADIUS_NM`, default 46; B roads and villages `FLIGHTS_BASEMAP_DETAIL_NM`, default 24; the map fills the whole screen behind the rings, so it must reach the corners) from OpenStreetMap's Overpass service once, simplifies them and writes `~/work/clock-voice/basemap.json` (override with `FLIGHTS_BASEMAP`). The service serves it at `GET /flights/basemap`; without it the clock draws rings only. The file contains offsets from the clock, not coordinates. Tests: `python3 tools/voice/test_basemap.py`. Map data (c) OpenStreetMap contributors (ODbL).

## Bin days (v58)
`bins.py` works out the next collections from `BINS_ANCHOR` (e.g. `2026-12-03=recycling`) and `BINS_EXCEPTIONS`, and `GET /bins` returns `{"t":..., "next":[{"d":"2026-12-03","t":"recycling"},...]}` (404 when not set up). No network and no secrets. See OPERATIONS.md, "Bin-day colon".

## Home pages (Media and Status, v58)
Feeds the clock's Media page (what Sonarr/Radarr are looking for, what qBittorrent is downloading, what is new in Plex) and Status page (are things working: internet, Dell, clock, Home Assistant, the media apps, who is home) and the alert dot on the clock face. Read-only: nothing here changes anything in those apps. Keys stay on the Dell.
1. **Secrets** go in the 600 env file (`~/work/clock-voice/env`), never in git: `HA_TOKEN` (Home Assistant: your profile > Security > Long-lived access tokens), `SONARR_KEY` and `RADARR_KEY` (each app's Settings > General > API key), `QBIT_USER` and `QBIT_PASS` (the qBittorrent WebUI login), `PLEX_TOKEN` (your X-Plex-Token). Only set the ones for the apps you want.
2. **Config file:** copy `tools/voice/home.example.json` to `~/work/clock-voice/home.json` (or point `HOME_CONFIG` at another path) and fill it in. It holds no secrets, only the *names* of the variables above, the apps' addresses (private network addresses only; a hostname needs `"allow_hostnames": true`), and the Home Assistant entity IDs (Developer tools > States): roles `broadband_up` (a binary_sensor, on/off), `broadband_ping` (ms), `broadband_down` (Mbit/s), and `people` (your `person.*` entities). Optional `thresholds`: `disk_warn` 80, `disk_bad` 92, `clock_storage_warn` 80, `temp_warn` 75.
3. `systemctl --user restart clock-voice`, then check the journal for `home pages on: N media apps (...), Home Assistant on`. A missing variable or a refused address is logged by NAME and that part is switched off.
4. Check by hand: `curl -H "X-Token: $(cat ~/work/clock-voice/token)" http://127.0.0.1:8765/home/status` and `/home/media`, and compare with the apps. The reply shapes were written from public descriptions, not checked against your instances: if a list is empty or wrong, `journalctl --user -u clock-voice -n 30` and tools/voice/test_media.py show what is expected.
5. The clock (v58 or later) finds the pages within 10 minutes: two pages appear after Agenda. It also posts its own health to `/home/clock` every 5 minutes.
Internet light and ping: the Dell tests its own connection (a TCP connect to 1.1.1.1 and 8.8.8.8, port 443, nothing is sent) every time Status is built (at most every 30 s), and the connect time is shown as the ping. `broadband_up` in `roles` is only a fallback (some router integrations in Home Assistant go `unavailable`); `broadband_ping` and `broadband_down`, if you have such sensors, take precedence for those numbers. Set `"internet_check": false` in home.json to switch the Dell's check off.

Notes from the first real setup (2026-12-01): the service runs under systemd on the host, so `http://localhost:<port>` works for apps whose ports are published on the Dell (the loader accepts the name `localhost` and private/loopback IP addresses; any other hostname needs `"allow_hostnames": true`). qBittorrent may sit behind another container (here the web UI is published by `gluetun` on port 8081): use the port that answers on the host. qBittorrent 5.x answers the login with `204` and no body and names its cookie after the port (`QBT_SID_8081`); both are handled. systemd reads `~/work/clock-voice/env` itself, so an unquoted `&` in a value (for example `BUSES_QUERY`) is fine there, but quote such values in single quotes if you ever `source` the file in a shell.
Tests: `python3 tools/voice/test_homecfg.py`, `test_media.py`, `test_status.py`, `test_home_service.py`.


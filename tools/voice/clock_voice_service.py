#!/usr/bin/env python3
"""LAN-only voice service for the Clock Display (runs on the Dell).

POST /transcribe  body = 16 kHz mono PCM16 WAV   -> {"text": "..."}   (audio is held in memory only, never written to disk)
POST /send        body = {"text": "..."}          -> {"ok": true}      (text goes into Alfred's local inbox for triage + approval)
GET  /health                                       -> {"ok": true, "model": "..."}
GET  /podcasts/now                                 -> {"active": false} or the episode playing in another Pocket Casts app (title, show, art, description)
GET  /podcasts/url?uuid=<episode>                  -> {"url": ..., "podcast": ...}   (stream address of one episode)
POST /podcasts/progress {podcast, episode, position} / POST /podcasts/done {podcast, episode}   (saves the clock's playback position / marks played)
GET  /podcasts                                     -> {"updated":..., "inProgress":[...], "upNext":[...]}   (read-only Pocket Casts lists for the clock's Podcasts page;
                                                         needs POCKETCASTS_EMAIL + POCKETCASTS_PASSWORD, see tools/voice/README.md; 404 when not set)

GET  /home/media                                   -> {"t","looking":[{title,note}],"downloading":{items,more,speed},"plex":[{title,when}],"errors":{},"ages":{}}   (Media page: Sonarr, Radarr, qBittorrent, Plex)
GET  /home/status                                  -> {"t","lights":[...],"overall","home","broadband","dell","clock"}   (Status page; Home Assistant + Dell + the clock's own health)
GET  /home?check=1                                 -> {"exists": true, "media": bool, "status": bool}   (asks no source; 404 when the home pages are not set up)
POST /home/clock {storagePct, wifiDbm, version, lastUpdateCheck, uptimeS}   -> {"ok": true}   (the clock reports its own health every 5 minutes)
                                                      The home pages need a config file, see tools/voice/home.example.json and README.md (HOME_CONFIG, HA_TOKEN, SONARR_KEY ...).

Every request needs header  X-Token: <shared secret>.  Only private (RFC 1918 / loopback) peers are served.
Config by environment:
  CLOCK_VOICE_TOKEN   (required) shared secret, also set on the clock
  CLOCK_VOICE_PORT    default 8765      CLOCK_VOICE_BIND  default 0.0.0.0
  CLOCK_VOICE_MODEL   default base.en   (faster-whisper model name, e.g. tiny.en, base.en, small.en)
  POCKETCASTS_EMAIL / POCKETCASTS_PASSWORD   optional: turns on the Podcasts page and player (login stays on the Dell)
  POCKETCASTS_WATCH=0 / POCKETCASTS_POLL_IDLE (60 s) / POCKETCASTS_POLL_ACTIVE (15 s) / POCKETCASTS_HOLD (300 s)   the 'playing on another device' watcher
  POCKETCASTS_WRITE=0                        optional: read-only (the clock's playback position and 'played' are then not saved to Pocket Casts)
  ALFRED_WHATSAPP_DB  Alfred's inbox sqlite file (default /inbox-data/whatsapp-inbox.sqlite3), see tools/voice/README.md
"""
import datetime as dt, hmac, io, ipaddress, json, os, sqlite3, sys, threading, time, uuid, wave
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

MAX_AUDIO = 16000 * 2 * 30 + 4096        # 30 s of 16 kHz PCM16 plus header
MAX_TEXT = 2000


class Whisper:
    """faster-whisper, loaded on first use. Replaced by a stub in the tests."""
    def __init__(self, name):
        self.name, self.model, self.lock = name, None, threading.Lock()

    def transcribe(self, pcm: bytes) -> str:
        import numpy as np
        with self.lock:
            if self.model is None:
                from faster_whisper import WhisperModel
                self.model = WhisperModel(self.name, device="cpu", compute_type="int8")
            audio = np.frombuffer(pcm, dtype=np.int16).astype(np.float32) / 32768.0
            segs, _ = self.model.transcribe(audio, language="en", beam_size=1, vad_filter=True, condition_on_previous_text=False)
            return " ".join(s.text.strip() for s in segs).strip()


def private_peer(ip: str) -> bool:
    try:
        a = ipaddress.ip_address(ip)
        return a.is_private or a.is_loopback
    except ValueError:
        return False


def wav_pcm(body: bytes) -> bytes:
    with wave.open(io.BytesIO(body)) as w:
        if w.getnchannels() != 1 or w.getsampwidth() != 2 or w.getframerate() != 16000:
            raise ValueError("need 16 kHz mono 16-bit WAV")
        return w.readframes(w.getnframes())


def file_to_inbox(db_path: str, text: str, now=None) -> str:
    """Same row shape as Alfred's WhatsApp collector, so triage and approval work unchanged."""
    now = now or datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    mid = "clock." + uuid.uuid4().hex
    db = sqlite3.connect(db_path, timeout=10)
    try:
        db.execute("PRAGMA busy_timeout=10000")
        db.execute("INSERT INTO whatsapp_inbox (id, body, sent_at, received_at) VALUES (?, ?, ?, ?)", (mid, "[from the clock] " + text, now, now))
        db.commit()
    finally:
        db.close()
    return mid


def parse_hours(text):
    """'7-20' or '07:00-20:00' -> (start_minute, end_minute) of the day; '' / 'always' / '0-24' -> None (no limit); a bad value raises ValueError."""
    t = str(text or "").strip().lower()
    if t in ("", "always", "0-24", "00:00-24:00"): return None
    def mins(x):
        x = x.strip()
        h, _, m = x.partition(":")
        v = int(h) * 60 + (int(m) if m else 0)
        if not 0 <= v <= 1440: raise ValueError("hours out of range")
        return v
    a, sep, b = t.partition("-")
    if not sep: raise ValueError("hours must look like 7-20")
    start, end = mins(a), mins(b)
    if start >= end: raise ValueError("the end must be after the start (for example 7-20)")
    return start, end


def in_hours(hours, now):
    if hours is None: return True
    lt = time.localtime(now)
    m = lt.tm_hour * 60 + lt.tm_min
    return hours[0] <= m < hours[1]


def hhmm(minutes): return "%02d:%02d" % (minutes // 60, minutes % 60)


def flush_print(msg):
    print(msg, flush=True)      # under systemd stdout is a pipe: without the flush the lines sit in a buffer and never reach the journal


def make_server(token, whisper, db_path, bind="0.0.0.0", port=8765, log=flush_print, pocketcasts=None, watch=None, flights=None, trains=None, buses=None, hours=None, clock=time.time, bins=None, media=None, status=None, clock_health=None):
    class H(BaseHTTPRequestHandler):
        server_version = "ClockVoice"
        def log_message(self, *a): pass

        def reply(self, code, obj):
            b = json.dumps(obj).encode()
            self.send_response(code); self.send_header("Content-Type", "application/json"); self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)

        def guard(self):
            if not private_peer(self.client_address[0]): self.reply(403, {"error": "not on the home network"}); return False
            if not hmac.compare_digest(self.headers.get("X-Token", "").encode("utf-8", "replace"), token.encode("utf-8")): self.reply(401, {"error": "bad token"}); return False       # bytes: str compare_digest raises TypeError on non-ASCII
            return True

        def body(self, limit):
            n = int(self.headers.get("Content-Length", "0") or 0)
            if n <= 0 or n > limit: self.reply(413, {"error": "bad size"}); return None
            return self.rfile.read(n)

        def do_GET(self):
            if self.path == "/health" and self.guard(): self.reply(200, {"ok": True, "model": getattr(whisper, "name", "?")})
            elif self.path == "/podcasts/now" and self.guard():
                if watch is None: self.reply(404, {"error": "podcast watching is off"}); return
                self.reply(200, watch.view())
            elif self.path.split("?")[0] == "/flights" and self.guard():
                if flights is None: self.reply(404, {"error": "flights not set up"}); return
                try: self.reply(200, flights.snapshot())
                except Exception as e: log("flights: %s" % e); self.reply(502, {"error": "flight data not reachable"})
            elif self.path.split("?")[0] == "/bins" and self.guard():
                if bins is None: self.reply(404, {"error": "bins not set up"}); return
                self.reply(200, {"t": int(clock()), "next": bins.upcoming(dt.date.fromtimestamp(clock()), 6)})
            elif self.path.split("?")[0] == "/trains" and self.guard():
                if trains is None: self.reply(404, {"error": "trains not set up"}); return
                try: self.reply(200, trains.snapshot())
                except Exception as e: log("trains: %s" % type(e).__name__); self.reply(502, {"error": str(e) if isinstance(e, RuntimeError) else "departures not reachable"})
            elif self.path.split("?")[0] == "/buses" and self.guard():
                if buses is None: self.reply(404, {"error": "buses not set up"}); return
                try: self.reply(200, buses.snapshot())
                except Exception as e: log("buses: %s" % type(e).__name__); self.reply(502, {"error": str(e) if isinstance(e, RuntimeError) else "bus times not reachable"})
            elif self.path.split("?")[0] == "/departures" and self.guard():
                if trains is None and buses is None: self.reply(404, {"error": "departures not set up"}); return
                if "check=1" in self.path: self.reply(200, {"exists": True, "trains": trains is not None, "buses": buses is not None}); return          # asks no provider: the clock's 10-minute "is there a page?" check must cost no requests
                out = {"t": int(time.time())}
                quiet = not in_hours(hours, clock())
                for key, mod in (("trains", trains), ("buses", buses)):          # one answer for the Departures page; a source that fails says so in its own part
                    if mod is None: continue
                    if quiet and not getattr(mod, "supports_schedule", False): out[key] = {"quiet": True, "from": hhmm(hours[0]), "until": hhmm(hours[1])}; continue
                    try:
                        out[key] = mod.snapshot(quiet=True) if quiet else mod.snapshot()                  # outside the active hours: the timetable only, refreshed rarely
                        if quiet: out[key]["sched"] = True; out[key]["from"] = hhmm(hours[0]); out[key]["until"] = hhmm(hours[1])
                    except Exception as e: log("departures %s: %s" % (key, type(e).__name__)); out[key] = {"error": str(e) if isinstance(e, RuntimeError) else "not reachable"}
                self.reply(200, out)
            elif self.path.split("?")[0] in ("/home/media", "/home/status", "/home") and self.guard():
                route = self.path.split("?")[0]
                if media is None and status is None: self.reply(404, {"error": "home not set up"}); return
                if route == "/home":
                    if "check=1" in self.path: self.reply(200, {"exists": True, "media": media is not None, "status": status is not None})
                    else: self.reply(404, {"error": "no"})
                    return
                mod, what = (media, "media") if route == "/home/media" else (status, "status")
                if mod is None: self.reply(404, {"error": "%s not set up" % what}); return
                try: self.reply(200, mod.snapshot())
                except Exception as e: log("home %s: %s" % (what, type(e).__name__)); self.reply(502, {"error": "not reachable"})        # the exception text is never sent or logged: it could carry an address or key
            elif self.path.split("?")[0] == "/flights/basemap" and self.guard():
                data = flights.basemap_bytes() if flights is not None else None
                if data is None: self.reply(404, {"error": "no basemap built (run tools/voice/basemap.py build)"}); return
                self.send_response(200); self.send_header("Content-Type", "application/json"); self.send_header("Content-Length", str(len(data))); self.end_headers(); self.wfile.write(data)
            elif self.path.startswith("/podcasts/url?") and self.guard():
                if pocketcasts is None or not pocketcasts.configured(): self.reply(404, {"error": "podcasts not set up"}); return
                try:
                    q = dict(p.split("=", 1) for p in self.path.split("?", 1)[1].split("&") if "=" in p)
                    self.reply(200, pocketcasts.episode_url(q.get("uuid", "")))
                except ValueError as e: self.reply(400, {"error": str(e)})
                except Exception as e: log("podcasts url: %s" % e); self.reply(502, {"error": "Pocket Casts not reachable"})
            elif self.path.split("?")[0] == "/podcasts" and self.guard():
                if pocketcasts is None or not pocketcasts.configured(): self.reply(404, {"error": "podcasts not set up"}); return
                try:
                    if "fresh=1" in self.path: pocketcasts.snap_at = 0          # ?fresh=1 skips the 90 s cache (for measuring)
                    snap = pocketcasts.snapshot(); self.reply(200, snap)
                    log("podcasts served to %s: %d in progress, %d up next%s" % (self.client_address[0], len(snap.get("inProgress", [])), len(snap.get("upNext", [])), " (stale: " + snap["error"] + ")" if snap.get("error") else ""))
                except Exception as e: log("podcasts: %s" % e); self.reply(502, {"error": "Pocket Casts not reachable"})
            elif self.path not in ("/health",) and self.path.split("?")[0] not in ("/podcasts", "/flights", "/flights/basemap", "/trains", "/buses", "/departures", "/bins", "/home", "/home/media", "/home/status") and self.path != "/podcasts/now" and not self.path.startswith("/podcasts/url?"): self.reply(404, {"error": "no"})

        def do_POST(self):
            if not self.guard(): return
            try:
                if self.path == "/transcribe":
                    b = self.body(MAX_AUDIO)
                    if b is None: return
                    t0 = time.time(); text = whisper.transcribe(wav_pcm(b)); del b
                    log("transcribed %d chars in %.1fs" % (len(text), time.time() - t0))     # the text itself is not logged
                    self.reply(200, {"text": text})
                elif self.path in ("/podcasts/progress", "/podcasts/done"):
                    b = self.body(2048)
                    if b is None: return
                    if pocketcasts is None or not pocketcasts.configured(): self.reply(404, {"error": "podcasts not set up"}); return
                    d = json.loads(b)
                    try:
                        if self.path == "/podcasts/progress": wrote = pocketcasts.progress(str(d.get("podcast", "")), str(d.get("episode", "")), int(d.get("position", 0)))
                        else: wrote = pocketcasts.finished(str(d.get("podcast", "")), str(d.get("episode", "")))
                    except ValueError as e: self.reply(400, {"error": str(e)}); return
                    except Exception as e: log("podcasts write: %s" % e); self.reply(502, {"error": "Pocket Casts not reachable"}); return
                    if watch is not None: watch.own_write()            # the clock's own playback is not 'another device'
                    if self.path == "/podcasts/done" or not wrote: log("podcasts %s%s" % (self.path.rsplit("/", 1)[1], "" if wrote else " (writes are off)"))
                    self.reply(200, {"ok": True, "written": bool(wrote)})
                elif self.path == "/home/clock":
                    b = self.body(1024)
                    if b is None: return
                    if clock_health is None: self.reply(404, {"error": "home not set up"}); return
                    clock_health.update(json.loads(b), clock())
                    self.reply(200, {"ok": True})
                elif self.path == "/send":
                    b = self.body(8192)
                    if b is None: return
                    text = str(json.loads(b).get("text", "")).strip()[:MAX_TEXT]
                    if not text: self.reply(400, {"error": "empty"}); return
                    mid = file_to_inbox(db_path, text)
                    log("filed " + mid)
                    self.reply(200, {"ok": True})
                else:
                    self.reply(404, {"error": "no"})
            except (ValueError, wave.Error, json.JSONDecodeError, EOFError) as e:
                self.reply(400, {"error": "bad request: %s" % e})
            except sqlite3.Error as e:
                log("inbox error: %s" % e); self.reply(500, {"error": "Alfred inbox not writable"})
            except Exception as e:
                log("error: %r" % e); self.reply(500, {"error": "failed"})
    return ThreadingHTTPServer((bind, port), H)


def _path():
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))


def main():
    _path()
    token = os.environ.get("CLOCK_VOICE_TOKEN", "")
    if len(token) < 16: sys.exit("set CLOCK_VOICE_TOKEN (16+ characters)")
    from pocketcasts_client import PocketCasts
    pc = PocketCasts(os.environ.get("POCKETCASTS_EMAIL", ""), os.environ.get("POCKETCASTS_PASSWORD", ""), write=os.environ.get("POCKETCASTS_WRITE", "1") != "0")
    watch = None
    if pc.configured() and os.environ.get("POCKETCASTS_WATCH", "1") != "0":
        from phonewatch import PhoneWatch
        geti = lambda k, d: int(os.environ.get(k, d))
        watch = PhoneWatch(pc, hold=geti("POCKETCASTS_HOLD", 300), idle=geti("POCKETCASTS_POLL_IDLE", 60), active=geti("POCKETCASTS_POLL_ACTIVE", 15), log=flush_print)
        threading.Thread(target=watch.run, daemon=True).start()
    try: hours = parse_hours(os.environ.get("DEPARTURES_HOURS", "7-20"))
    except ValueError as e: print("DEPARTURES_HOURS ignored (%s): using 7-20" % e, flush=True); hours = (7 * 60, 20 * 60)
    print("departures active %s" % ("all day" if hours is None else "%s to %s (nothing is requested outside)" % (hhmm(hours[0]), hhmm(hours[1]))), flush=True)
    from buses import from_env as buses_from_env
    bu = buses_from_env(os.environ, log=flush_print)
    if bu is not None: print("buses on: %d stops, cap %d requests a day" % (len(bu.stops), bu.budget.cap), flush=True)               # neither the login nor the URL is printed
    from trains import from_env as trains_from_env
    tr = trains_from_env(os.environ, log=flush_print)
    if tr is not None: print("trains on: %s, %d rows" % (tr.crs, tr.rows), flush=True)               # neither the key nor the URL is printed
    from bins import from_env as bins_from_env
    bi = bins_from_env(os.environ, log=flush_print)
    if bi is not None: print("bins on: next collections %s" % ", ".join("%s %s" % (x["d"], x["t"]) for x in bi.upcoming(dt.date.today(), 3)), flush=True)
    from homecfg import load as home_load
    hc = home_load(os.environ, log=flush_print)
    media = status = clock_health = None
    if hc is not None:
        from media import Media
        from status import Status, HomeAssistant, ClockHealth
        media = Media(hc, log=flush_print) if hc["services"] else None
        clock_health = ClockHealth()
        ha = HomeAssistant(hc["ha"]["url"], hc["ha"]["token"]) if hc["ha"] else None
        probe = lambda: {"errors": media.snapshot()["errors"] if media is not None else {}, "configured": list(hc["services"])}
        from status import probe_internet
        status = Status(hc, ha, clock_health, probe, net=probe_internet if hc.get("internet_check", True) else None)
        print("home pages on: %d media apps (%s), Home Assistant %s" % (len(hc["services"]), ", ".join(sorted(hc["services"])) or "none", "on" if ha else "off"), flush=True)       # no address, key or entity is printed
    from flights import from_env
    fl = from_env(os.environ, log=flush_print)
    if fl is not None:
        if fl.lookups: fl.start_worker()
        print("flights on: radius %d nm" % fl.radius, flush=True)               # the centre is not printed
    srv = make_server(token, Whisper(os.environ.get("CLOCK_VOICE_MODEL", "base.en")),
                      os.environ.get("ALFRED_WHATSAPP_DB", "/inbox-data/whatsapp-inbox.sqlite3"),
                      os.environ.get("CLOCK_VOICE_BIND", "0.0.0.0"), int(os.environ.get("CLOCK_VOICE_PORT", "8765")), pocketcasts=pc, watch=watch, flights=fl, trains=tr, buses=bu, hours=hours, bins=bi, media=media, status=status, clock_health=clock_health)
    print("clock voice service on port", srv.server_address[1], flush=True)
    srv.serve_forever()


if __name__ == "__main__":
    main()

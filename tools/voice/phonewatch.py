"""Notices when you play a podcast in a Pocket Casts app (phone, Mac, web) so the clock can show it (runs on the Dell, standard library only).

Pocket Casts does not announce what is playing. What it does keep on its servers: the episode at the top of Up Next (the one loaded
in an app) and the saved position of episodes in progress. This watcher polls those two things and calls it "playing on another
device" when the top of Up Next changes (you started something) or its saved position moves (you are listening). It stays "playing"
for HOLD seconds after the last sign of life, because apps only save the position now and then, and goes quiet after that (paused,
finished, or you stopped). It cannot tell playing from paused exactly, and it lags by however often your app syncs.
Playback that the clock itself started is ignored (own_write), so the clock never mirrors itself.
"""
import html, json, re, threading, time, urllib.request

NOTES = "https://podcast-api.pocketcasts.com/mobile/show_notes/full/%s"


def html_to_text(h, limit=1500):
    h = re.sub(r"(?is)<(script|style).*?</\1>", "", h or "")
    h = re.sub(r"(?i)<br\s*/?>|</p>|</div>|</li>|</h\d>", "\n", h)
    h = re.sub(r"(?i)<li[^>]*>", "• ", h)
    h = re.sub(r"(?s)<[^>]+>", "", h)
    t = html.unescape(h)
    t = re.sub(r"[ \t\r\f\v ]+", " ", t)
    t = re.sub(r" *\n *", "\n", t)
    t = re.sub(r"\n{3,}", "\n\n", t).strip()
    if len(t) > limit:
        t = t[:limit].rsplit(" ", 1)[0].rstrip(",.;:") + "…"
    return t


def fetch_notes(podcast, episode):
    """Plain-text show notes of one episode (Pocket Casts' public show-notes service), or ''."""
    req = urllib.request.Request(NOTES % podcast, headers={"User-Agent": "Mozilla/5.0 ClockDisplay"})
    with urllib.request.urlopen(req, timeout=20) as r:
        data = json.loads(r.read(12 * 1024 * 1024))
    for e in (data.get("podcast") or {}).get("episodes", []):
        if e.get("uuid") == episode:
            return html_to_text(e.get("show_notes") or "")
    return ""


class PhoneWatch:
    def __init__(self, client, now=time.time, hold=300, idle=60, active=15, log=print, notes=fetch_notes):
        self.client, self.now, self.hold, self.idle, self.active, self.log, self.notes = client, now, hold, idle, active, log, notes
        self.lock = threading.Lock()
        self.base = False                 # first observation only sets the baseline
        self.head_id = None
        self.prev_pos = None
        self.last_active = 0
        self.suppress_until = 0
        self.rebase = False
        self.head = None
        self.desc = {}                    # episode id -> text
        self.was_active = False

    # ---- called from the service when the clock itself saved progress: that is not "another device" ----
    def own_write(self):
        with self.lock:
            self.suppress_until = self.now() + 120
            self.rebase = True

    def observe(self, head, t):
        """Updates the activity clock from one look at Up Next. Returns why it counted as activity, or None."""
        with self.lock:
            hid = head["id"] if head else None
            pos = head["pos"] if head else None
            reason = None
            if not self.base:
                self.base = True
            elif t < self.suppress_until or self.rebase:
                self.rebase = False
            elif hid and hid != self.head_id:
                reason = "top of Up Next changed"
            elif hid and pos is not None and self.prev_pos is not None and abs(pos - self.prev_pos) >= 3:
                reason = "position moved %+d s" % (pos - self.prev_pos)
            self.head_id, self.prev_pos, self.head = hid, pos, head
            if reason:
                self.last_active = t
            return reason

    def is_active(self, t=None):
        t = self.now() if t is None else t
        return bool(self.head) and t - self.last_active <= self.hold

    def view(self):
        with self.lock:
            t = self.now()
            if not self.is_active(t):
                return {"active": False}
            h = self.head
            return {"active": True, "id": h["id"], "title": h["title"], "show": h["show"], "art": h["art"], "desc": self.desc.get(h["id"], ""),
                    "pos": h["pos"], "dur": h["dur"], "since": int(self.last_active)}

    def poll(self):
        t = self.now()
        head = self.client.phone_head()
        reason = self.observe(head, t)
        active = self.is_active(t)
        if reason:
            if not self.was_active or reason.startswith("top"):
                self.log("phone: %s (%s)" % ("playing " + repr(head["title"][:40]) if head else "queue empty", reason))
            else:
                self.log("phone: still listening (%s)" % reason)
        elif self.was_active and not active:
            self.log("phone: quiet for %d s, hiding" % self.hold)
        self.was_active = active
        if active and head and head["id"] not in self.desc and head["podcast"]:
            try:
                self.desc[head["id"]] = self.notes(head["podcast"], head["id"])
            except Exception as e:
                self.desc[head["id"]] = ""
                self.log("phone: no description (%s)" % e)
            if len(self.desc) > 20:
                self.desc.pop(next(iter(self.desc)))

    def run(self):
        while True:
            try:
                self.poll()
            except Exception as e:
                self.log("phone: poll failed (%s)" % e)
            busy = self.now() - self.last_active < self.hold
            time.sleep(self.active if busy else self.idle)

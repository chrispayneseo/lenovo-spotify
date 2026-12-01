"""Bin collection days, for the small dot on the clock page. Standard library only, no network.

The council's schedule is Thursday collections, recycling and household waste in alternate weeks (food waste every week is ignored). The Dell
works out the next few collections from one known date and answers GET /bins with them; the clock keeps the list and decides by its own clock
when the dot shows (14:00 the day before until 08:30 on the day), so the dot still works when the Dell is off.

  BINS_ANCHOR       a known collection: "2026-12-03=recycling" (or "household"). The other bin follows the week after, then they alternate.
  BINS_EXCEPTIONS   changes the council announces, "original=new" pairs separated by commas, e.g. "2026-12-24=2026-12-23" (a collection
                    moved to another day), or "2026-12-31=skip" (no collection that week).
  BINS_WEEKDAY      the usual day, 0 = Monday ... 3 = Thursday (default 3)

Rule from the household: when the Monday of that week is a bank holiday, the collection moves to the Friday. The England bank holidays for
2026 and 2027 are built in below (Christmas shifts and anything later: use BINS_EXCEPTIONS, which wins over the rule).
"""
import datetime as dt
import re

BANK_HOLIDAYS = {dt.date(*d) for d in (
    (2026, 1, 1), (2026, 4, 3), (2026, 4, 6), (2026, 5, 4), (2026, 5, 25), (2026, 8, 31), (2026, 12, 25), (2026, 12, 28),
    (2027, 1, 1), (2027, 3, 26), (2027, 3, 29), (2027, 5, 3), (2027, 5, 31), (2027, 8, 30), (2027, 12, 27), (2027, 12, 28))}
KINDS = ("recycling", "household")
LOOKAHEAD_WEEKS = 8


def _date(s):
    return dt.datetime.strptime(s.strip(), "%Y-%m-%d").date()


def parse_exceptions(text):
    """'2026-12-24=2026-12-23, 2026-12-31=skip' -> {date: date or None}. Raises ValueError for anything else."""
    out = {}
    for part in [p for p in re.split(r"[,;]", text or "") if p.strip()]:
        a, sep, b = part.partition("=")
        if not sep: raise ValueError("exceptions look like 2026-12-24=2026-12-23")
        out[_date(a)] = None if b.strip().lower() == "skip" else _date(b)
    return out


def parse_anchor(text):
    d, sep, k = str(text or "").partition("=")
    k = k.strip().lower()
    if not sep or k not in KINDS: raise ValueError("BINS_ANCHOR looks like 2026-12-03=recycling")
    return _date(d), k


class Bins:
    def __init__(self, anchor, kind, exceptions=None, weekday=3, holidays=BANK_HOLIDAYS):
        self.anchor, self.kind0, self.exc, self.weekday, self.holidays = anchor, kind, exceptions or {}, weekday, holidays
        if anchor.weekday() != weekday: raise ValueError("BINS_ANCHOR is not on the usual collection weekday")

    def _usual(self, week_start):
        """The usual date in the week starting at this Monday, after the bank-holiday rule."""
        d = week_start + dt.timedelta(days=self.weekday)
        if week_start in self.holidays and self.weekday != 4: d = week_start + dt.timedelta(days=4)
        return d

    def upcoming(self, today, count=6):
        """The next `count` collections on or after today - 1 day: [{"d": "2026-12-03", "t": "recycling"}], oldest first."""
        monday = today - dt.timedelta(days=today.weekday())
        base = self.anchor - dt.timedelta(days=self.anchor.weekday())
        out = []
        for w in range(-1, LOOKAHEAD_WEEKS + count):
            ws = monday + dt.timedelta(weeks=w)
            nominal = ws + dt.timedelta(days=self.weekday)               # the exception key is the usual day, rule or not
            kind = KINDS[(KINDS.index(self.kind0) + (ws - base).days // 7) % 2]
            d = self._usual(ws)
            if nominal in self.exc: d = self.exc[nominal]
            elif d in self.exc: d = self.exc[d]
            if d is None or d < today - dt.timedelta(days=1): continue
            out.append({"d": d.isoformat(), "t": kind})
        out.sort(key=lambda x: x["d"])
        return out[:count]


def from_env(env, log=lambda *a: None):
    """A Bins from BINS_* variables, or None (unset is silent; set but unusable says why)."""
    if not str(env.get("BINS_ANCHOR", "")).strip(): return None
    try:
        a, k = parse_anchor(env["BINS_ANCHOR"])
        exc = parse_exceptions(env.get("BINS_EXCEPTIONS", ""))
        return Bins(a, k, exc, int(env.get("BINS_WEEKDAY", "3") or 3))
    except (ValueError, KeyError) as e:
        log("bins OFF: %s" % e); return None

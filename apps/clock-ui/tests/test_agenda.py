#!/usr/bin/env python3
"""Headless-browser check of the Agenda page: the iCal reader (UTC and zoned times across the clocks-back change, all-day events, DURATION, folded
lines and escapes, weekly / daily / monthly / yearly repeats with COUNT, UNTIL and EXDATE, moved and cancelled repeats, cancelled events, free events,
meeting links, hidden titles) and the page (Today / Tomorrow / Week, now and next, empty and stale states, page order).
iCal text here is built by hand from the format Google Calendar uses (RFC 5545); it has NOT yet been checked against a real Google calendar.
    python3 apps/clock-ui/tests/test_agenda.py
"""
import datetime, glob, os, sys, zoneinfo
from playwright.sync_api import sync_playwright
UI = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
chrome = (glob.glob("/opt/pw-browsers/chromium-*/chrome-linux*/chrome") or [None])[0]
LON = zoneinfo.ZoneInfo("Europe/London"); UTC = datetime.timezone.utc
fails = []
def check(ok, msg):
    print(("ok   " if ok else "FAIL ") + msg)
    if not ok: fails.append(msg)
def ms(y, m, d, h=0, mi=0, tz=UTC): return int(datetime.datetime(y, m, d, h, mi, tzinfo=tz).astimezone(UTC).timestamp() * 1000)
def cal(*events): return "BEGIN:VCALENDAR\r\nVERSION:2.0\r\nPRODID:-//Google Inc//Google Calendar 70.9054//EN\r\n" + "".join(events) + "END:VCALENDAR\r\n"
def ev(uid, lines): return "BEGIN:VEVENT\r\nUID:%s\r\n%s\r\nEND:VEVENT\r\n" % (uid, "\r\n".join(lines))
with sync_playwright() as p:
    b = p.chromium.launch(executable_path=chrome, args=["--no-sandbox"]) if chrome else p.chromium.launch()
    errs = []
    def load(q="page=agenda&theme=day&frozen=1&agnone=1&time=10:00:00"):
        pg = b.new_page(viewport={"width": 800, "height": 480}); pg.on("pageerror", lambda e: errs.append(str(e)))
        pg.goto("file://" + UI + "/index.html?" + q); pg.wait_for_timeout(400); return pg
    pg = load()
    def parse(ics, now, hide=False): return pg.evaluate("a => window.__agParse(a[0], '', a[1], a[2])", [ics, now, hide])
    starts = lambda l: [e["s"] for e in l]
    N1 = ms(2026, 10, 23, 12)             # Fri 23 Oct 2026, 13:00 BST: the window runs from Thu 22 to Sat 31 (the clocks go back on Sun 25)
    # ---- times ----
    l = parse(cal(ev("a", ["DTSTART:20261024T120000Z", "DTEND:20261024T130000Z", "SUMMARY:UTC meeting"])), N1)
    check(len(l) == 1 and l[0]["s"] == ms(2026, 10, 24, 12) and l[0]["e"] - l[0]["s"] == 3600000 and l[0]["title"] == "UTC meeting", "a UTC event")
    l = parse(cal(ev("b1", ["DTSTART;TZID=Europe/London:20261024T090000", "DTEND;TZID=Europe/London:20261024T100000", "SUMMARY:Before the change"]), ev("b2", ["DTSTART;TZID=Europe/London:20261026T090000", "DTEND;TZID=Europe/London:20261026T100000", "SUMMARY:After the change"])), N1)
    check(starts(l) == [ms(2026, 10, 24, 9, tz=LON), ms(2026, 10, 26, 9, tz=LON)] and starts(l)[1] - starts(l)[0] == 49 * 3600000, "London 09:00 is 08:00Z before the clocks go back and 09:00Z after (49 h apart, not 48)")
    l = parse(cal(ev("c", ["DTSTART;VALUE=DATE:20261024", "DTEND;VALUE=DATE:20261025", "SUMMARY:Away day", "TRANSP:TRANSPARENT"])), N1)
    check(len(l) == 1 and l[0]["allDay"] and l[0]["free"], "an all-day event, marked free")
    l = parse(cal(ev("d", ["DTSTART:20261024T090000Z", "DURATION:PT45M", "SUMMARY:Short"])), N1)
    check(len(l) == 1 and l[0]["e"] - l[0]["s"] == 45 * 60000, "DURATION instead of DTEND")
    l = parse(cal(ev("e", ["DTSTART:20261024T090000Z", "DTEND:20261024T100000Z", "SUMMARY:Lunch\\, with Sam and a very long", " title that was folded", "LOCATION:Elland Road\\, Leeds"])), N1)
    check(l[0]["title"] == "Lunch, with Sam and a very longtitle that was folded" and l[0]["loc"] == "Elland Road, Leeds", "folded lines and escaped commas")
    l = parse(cal(ev("f", ["DTSTART:20261024T090000Z", "DTEND:20261024T100000Z", "SUMMARY:Call", "LOCATION:https://meet.google.com/abc-defg-hij", "DESCRIPTION:Join https://meet.google.com/abc-defg-hij"])), N1)
    check(l[0]["where"] == "Google Meet" and l[0]["loc"] == "", "a Google Meet link becomes 'Google Meet' and the long address is dropped")
    l = parse(cal(ev("g", ["DTSTART:20261024T090000Z", "DTEND:20261024T100000Z", "SUMMARY:Secret", "LOCATION:Board room"])), N1, True)
    check(l[0]["title"] == "Busy" and l[0]["loc"] == "", "hidden titles show Busy and no place")
    l = parse(cal(ev("h", ["DTSTART:20261024T090000Z", "DTEND:20261024T100000Z", "SUMMARY:Gone", "STATUS:CANCELLED"])), N1)
    check(l == [], "a cancelled event is not shown")
    # ---- repeats ----
    wk = ["DTSTART;TZID=Europe/London:20261005T090000", "DTEND;TZID=Europe/London:20261005T093000", "SUMMARY:Stand-up", "RRULE:FREQ=WEEKLY;BYDAY=MO,WE", "EXDATE;TZID=Europe/London:20261028T090000"]
    l = parse(cal(ev("w", wk)), N1)
    check(starts(l) == [ms(2026, 10, 26, 9, tz=LON)], "weekly on Monday and Wednesday, with the Wednesday 28th removed by EXDATE (and 09:00 London after the change)")
    l = parse(cal(ev("d3", ["DTSTART:20261022T090000Z", "DTEND:20261022T093000Z", "SUMMARY:Three days", "RRULE:FREQ=DAILY;COUNT=3"])), N1)
    check(starts(l) == [ms(2026, 10, 22, 9), ms(2026, 10, 23, 9), ms(2026, 10, 24, 9)], "daily with COUNT=3 stops after three")
    l = parse(cal(ev("u", ["DTSTART:20261019T090000Z", "DTEND:20261019T093000Z", "SUMMARY:Until", "RRULE:FREQ=WEEKLY;UNTIL=20261024T000000Z"])), N1)
    check(l == [], "weekly with UNTIL before the window shows nothing")
    l = parse(cal(ev("u2", ["DTSTART:20260928T090000Z", "DTEND:20260928T093000Z", "SUMMARY:Until later", "RRULE:FREQ=WEEKLY;UNTIL=20261026T090000Z"])), N1)
    check(starts(l) == [ms(2026, 10, 26, 9)], "weekly with UNTIL on the 26th includes the 26th and no later one")
    l = parse(cal(ev("m", ["DTSTART;TZID=Europe/London:20260908T150000", "DTEND;TZID=Europe/London:20260908T160000", "SUMMARY:Monthly", "RRULE:FREQ=MONTHLY;BYDAY=2TU"])), ms(2026, 10, 12, 12))
    check(starts(l) == [ms(2026, 10, 13, 15, tz=LON)], "monthly on the second Tuesday")
    l = parse(cal(ev("m2", ["DTSTART;TZID=Europe/London:20260131T180000", "DTEND;TZID=Europe/London:20260131T190000", "SUMMARY:Last day", "RRULE:FREQ=MONTHLY;BYMONTHDAY=-1"])), ms(2026, 10, 29, 12))
    check(starts(l) == [ms(2026, 10, 31, 18, tz=LON)], "monthly on the last day of the month")
    l = parse(cal(ev("y", ["DTSTART;VALUE=DATE:20200825", "DTEND;VALUE=DATE:20200826", "SUMMARY:Birthday", "RRULE:FREQ=YEARLY"])), ms(2026, 8, 24, 12))
    check(len(l) == 1 and l[0]["allDay"] and l[0]["title"] == "Birthday", "a yearly all-day event, years after it started")
    l = parse(cal(ev("dd", ["DTSTART:20200101T090000Z", "DTEND:20200101T093000Z", "SUMMARY:Old daily", "RRULE:FREQ=DAILY"])), N1)
    check(len(l) == 9 and l[0]["s"] == ms(2026, 10, 22, 9), "a daily event that started years ago (no COUNT) shows every day of the window (9 days)")
    # ---- exceptions ----
    master = ev("x", ["DTSTART;TZID=Europe/London:20261020T090000", "DTEND;TZID=Europe/London:20261020T093000", "SUMMARY:Series", "RRULE:FREQ=DAILY;COUNT=10"])
    moved = ev("x", ["RECURRENCE-ID;TZID=Europe/London:20261024T090000", "DTSTART;TZID=Europe/London:20261024T140000", "DTEND;TZID=Europe/London:20261024T143000", "SUMMARY:Series (moved)"])
    l = parse(cal(master, moved), N1)
    check(ms(2026, 10, 24, 9, tz=LON) not in starts(l) and ms(2026, 10, 24, 14, tz=LON) in starts(l) and [e["title"] for e in l if e["s"] == ms(2026, 10, 24, 14, tz=LON)] == ["Series (moved)"], "one repeat moved: the old slot is gone and the new time shows with its own title")
    gone = ev("x", ["RECURRENCE-ID;TZID=Europe/London:20261024T090000", "DTSTART;TZID=Europe/London:20261024T090000", "DTEND;TZID=Europe/London:20261024T093000", "SUMMARY:Series", "STATUS:CANCELLED"])
    l = parse(cal(master, gone), N1)
    check(ms(2026, 10, 24, 9, tz=LON) not in starts(l) and len(l) == 7, "one repeat cancelled: just that one is missing (7 left in the window)")
    # ---- the page ----
    pg.close()
    def page(ics_list, time="10:00:00", tab="today", extra=""):
        pg = load("page=agenda&theme=day&frozen=1&agnone=1&time=%s&agtab=%s%s" % (time, tab, extra))
        return pg
    pg = page(None)
    check("Waiting for calendar data" in pg.evaluate("document.getElementById('agbody').innerText"), "no data yet: says so")
    pg.evaluate("window.__agenda({at: Date.now(), cals: []})"); pg.wait_for_timeout(100)
    check("No calendars set up" in pg.evaluate("document.getElementById('agbody').innerText"), "no calendars set: says how to add them")
    # a real 'today': the page takes its clock from ?time=10:00:00 on 2026-10-01
    def day(h, mi, title, durm=30, d=1, extra=()): return ev("e%d%d%s" % (h, mi, title[:3]), ["DTSTART:2026100%dT%02d%02d00" % (d, h, mi), "DTEND:2026100%dT%02d%02d00" % (d, (h * 60 + mi + durm) // 60, (h * 60 + mi + durm) % 60), "SUMMARY:" + title] + list(extra))
    work = cal(day(9, 30, "Done earlier"), day(10, 25, "Review"), day(11, 0, "Planning", 60), day(15, 0, "Wrap-up"), ev("ad", ["DTSTART;VALUE=DATE:20261001", "DTEND;VALUE=DATE:20261002", "SUMMARY:Bank holiday"]), day(9, 0, "Tomorrow thing", 30, 2))
    pers = cal(day(18, 0, "Gym", 45))
    pg.evaluate("a => window.__agenda({at: Date.now(), cals: [{name: 'Work', colour: 'orange', ics: a[0], at: Date.now()}, {name: 'Personal', colour: 'blue', ics: a[1], at: Date.now()}]})", [work, pers]); pg.wait_for_timeout(150)
    t = pg.evaluate("document.getElementById('agbody').innerText")
    check("NEXT" in t.upper() and "Review" in t and "Done earlier" not in t, "Today: the next event is the hero and finished ones are gone")
    check("25" in pg.evaluate("document.querySelector('#aghero .big').textContent") and "Planning" in t and "Wrap-up" in t and "Gym" in t and "Bank holiday" in t, "Today: 25 minutes to the next one, the rest listed in order, all-day event as a chip")
    check(pg.evaluate("document.getElementById('agleg').innerText").replace("\n", " ") == "Work Personal", "the legend names both calendars")
    check(pg.evaluate("document.querySelectorAll('#agbody .agrow i').length") >= 3 and pg.evaluate("document.querySelector('#agbody .agrow i').className") in ("cd0", "cd1"), "each row carries its calendar's dot")
    pg.click("[data-ag=tomorrow]"); pg.wait_for_timeout(100)
    check("Tomorrow thing" in pg.evaluate("document.getElementById('agbody').innerText") and "Review" not in pg.evaluate("document.getElementById('agbody').innerText"), "Tomorrow tab shows tomorrow's events only")
    pg.click("[data-ag=week]"); pg.wait_for_timeout(100)
    w = pg.evaluate("document.getElementById('agbody').innerText")
    check(pg.evaluate("document.querySelectorAll('#agbody .agrow').length") == 7 and "Today" in w and "events" in w and "Free" in w, "Week tab: seven days, counts and Free days")
    pg.close()
    # now (an event in progress)
    pg = page(None, time="11:20:00")
    pg.evaluate("a => window.__agenda({at: Date.now(), cals: [{name: 'Work', colour: 'orange', ics: a, at: Date.now()}]})", work); pg.wait_for_timeout(150)
    t = pg.evaluate("document.getElementById('agbody').innerText")
    check("NOW" in t.upper() and "40" in pg.evaluate("document.querySelector('#aghero .big').textContent") and "min left" in t and pg.evaluate("document.querySelector('#aghero .pr') !== null"), "an event in progress: NOW, minutes left and a progress bar")
    pg.close()
    pg = page(None, time="20:00:00")
    pg.evaluate("a => window.__agenda({at: Date.now(), cals: [{name: 'Work', colour: 'orange', ics: a, at: Date.now()}]})", work); pg.wait_for_timeout(150)
    t = pg.evaluate("document.getElementById('agbody').innerText")
    check("Nothing more today" in t and "Tomorrow: 09:00" in t, "after the last event: says so and names tomorrow's first")
    pg.evaluate("window.__agenda({at: Date.now() - 3 * 3600000, cals: [{name: 'Work', colour: 'orange', ics: '', at: 0}]})"); pg.wait_for_timeout(100)
    check("Out of date" in pg.evaluate("document.getElementById('agleg').innerText"), "data older than two hours says out of date")
    pg.close()
    pg = load("page=clock&theme=day&frozen=1&agnone=1&time=10:00:00&playing=0&play=off"); pg.evaluate("window.__state({idle: true})"); pg.wait_for_timeout(1300)
    check(pg.evaluate("document.querySelectorAll('#dots i').length") == 5, "five dots with nothing playing and no Mac: clock, agenda, weather, podcasts, football")
    order = pg.evaluate("Array.from(document.querySelectorAll('#track > .page')).filter(e => getComputedStyle(e).display !== 'none').map(e => e.id).join(' ')")
    check(order == "p0 p7 p3 p8 p6", "page order: clock, agenda, weather, podcasts, football (%s)" % order)
    pg.close()
    check(not errs, "no page errors %s" % errs)
print("RESULT: " + ("all checks passed" if not fails else "%d FAILED" % len(fails)))
sys.exit(1 if fails else 0)

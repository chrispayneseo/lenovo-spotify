#!/usr/bin/env bash
# Downloads a calendar from its private iCal address and writes a copy with everything personal removed (titles, places, descriptions, people,
# UIDs), keeping only the times and repeat rules, so it can be shared to check the Agenda page's parser. Run on any computer; the address is
# read from the first argument (put it in single quotes) and is never printed or saved.
#   bash tools/agenda/sanitize.sh 'https://calendar.google.com/calendar/ical/.../basic.ics' > calendar-shape.ics
set -eu
[ $# -ge 1 ] || { echo "usage: $0 '<private iCal address>' > shape.ics" >&2; exit 1; }
curl -sS -m 60 -A "Mozilla/5.0" "$1" | python3 -c '
import re, sys
t = sys.stdin.read()
if "BEGIN:VCALENDAR" not in t: sys.exit("not an iCal calendar (wrong address, or access switched off?)")
lines = re.sub(r"\r?\n[ \t]", "", t).splitlines()
keep = ("BEGIN:VEVENT", "END:VEVENT", "DTSTART", "DTEND", "DURATION", "RRULE", "EXDATE", "RECURRENCE-ID", "STATUS", "TRANSP", "X-GOOGLE-CONFERENCE")
out, n, ev, meet = ["BEGIN:VCALENDAR", "VERSION:2.0"], 0, [], False
for ln in lines:
    if ln == "BEGIN:VEVENT": ev = [ln]; meet = False; n += 1
    elif ln == "END:VEVENT":
        ev += ["UID:e%d" % n, "SUMMARY:event %d" % n] + (["LOCATION:https://meet.google.com/x"] if meet else []) + [ln]
        out += ev; ev = []
    elif ev:
        if ln.startswith(keep): ev.append(ln)
        elif re.match(r"(LOCATION|DESCRIPTION)[:;]", ln) and "meet.google.com" in ln: meet = True
out.append("END:VCALENDAR")
sys.stdout.write("\r\n".join(out) + "\r\n")
sys.stderr.write("%d events\n" % n)
'

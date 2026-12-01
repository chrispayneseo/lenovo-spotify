# TODO: add the work calendar to the clock's Agenda page (do on the other MacBook)

The Agenda page already exists (v47, Today / Tomorrow / Week, up to four calendars). It is on
`origin/claude/elegant-feynman-o5nyte`, not on this branch. No code is needed to add the work calendar.

The work Google Calendar has no "Secret address in iCal format" (admin switched it off), but its public
sharing is "See only free/busy (hide details)", so the **Public address in iCal format** works and shows "Busy" only.

## Steps
1. Google Calendar (work account) > Settings and sharing > Integrate calendar > copy **Public address in iCal format**
   (ends in `public/basic.ics`). Do not paste it into chat, the repo or a log.
2. `adb connect <clock-ip>:5555` (the clock's address was 192.168.0.15 on 2026-10-07; check it).
3. Run:
   `adb shell am broadcast -n com.chris.hello/.AgendaReceiver --es name Work --es colour orange --ez hide true --es url 'PUBLIC_ICS_ADDRESS'`
4. Wait up to 10 minutes. The log view (hold the page dots 1 s) should show `AGENDA Work ok`.
5. Compare the Week tab with the real calendar. Check especially recurring meetings, and how long an edit takes to appear.

## Not done yet (optional)
- A "Busy in N min" chip on the clock face (does not exist; the Agenda page has the countdown).
- Confirm which branch/version the live clock runs (v56 build was reported as running on 2026-11-30).

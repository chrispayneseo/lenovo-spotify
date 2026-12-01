# Podcasts page (read-only): design

Status: approved by Chris 2026-11-29 and built (see plan). Placement changed during planning: the page sits after Weather and before Football, not after Agenda (keeps the Now playing slot unchanged). Approved by Chris 2026-11-29 ("yes approved, build this"). Ships in the same release batch as the Spotify improvements and the design-review fixes (v53), only when Chris says.

## Intent and why
Chris listens to podcasts on headphones, in Pocket Casts on his phone or laptop. He does not want the clock to play them or to start them elsewhere (no Pocket Casts API for that). He wants the clock to show, at a glance: what he last listened to, what is queued, and what is new in his library.

## What Chris decided
A separate Pocket Casts page showing (1) the last played podcast, (2) Up Next if something is scheduled, (3) new episodes from the podcasts saved in his library. Read-only: nothing plays, nothing is tappable.

## Goals / non-goals / anti-goals
- Goals: the three sections, readable at arm's length, correct empty states, never an error screen.
- Non-goals: playing anything (on the clock, phone or laptop), buttons, starring, downloads, the phone bridge, Spotify podcasts.
- Anti-goals: the page must not disturb the existing phone-podcast display (Now playing page) or the Spotify pages; the Pocket Casts login stays on the Dell only.

## Constraints
- Pocket Casts has no official API. The Dell uses the unofficial routes it already uses. The new-episodes route (`/user/new_releases`) is community-documented and **unverified**: this sandbox cannot reach Pocket Casts. If it fails, the page shows the other two sections and says new episodes are not available.
- The clock only talks to the Dell (existing `/podcasts` call, shared token, LAN only).
- Page is 800x480 CSS px, Android WebView 87, no text under 16 px.

## Approaches
1. **Extend the existing Dell snapshot and clock fetch (chosen).** `GET /podcasts` already returns `inProgress` and `upNext`; add `latest` and `new`. The clock's `Podcasts.java` already fetches and caches the JSON and calls `window.__podcasts`; only the page is new.
2. A second Dell endpoint for new episodes. More moving parts for no gain.
3. The clock calls Pocket Casts directly. Puts the login on the clock. Rejected.

## Design
- **Dell** (`pocketcasts_client.py`, `_build`): add
  - `latest`: the most recently listened episode. Tries `/user/history` first (first item); if that route fails or is empty, falls back to the newest `inProgress` item. Fields as for other rows (id, title, show, art, pos, dur) so the page can draw a progress bar.
  - `new`: from `/user/new_releases`: episodes released in the last 14 days that are not played, newest first, with `published` (epoch seconds) and the show name, capped at 12. A failure leaves `new` as `null` (not `[]`) with `newError` set, so the page can tell "nothing new" from "unavailable".
  - Existing fields stay unchanged (the old clock code keeps working). Cache and stale-fallback behaviour are unchanged.
- **Clock shell:** no change expected: `Podcasts.java` caches whatever JSON the Dell returns and pushes it to `window.__podcasts`. Add the page's call when it is opened.
- **Page** (`apps/clock-ui/index.html`): new page "Podcasts", always present, placed after Agenda in the swipe order (page name "Podcasts" for the toast). Left: LAST PLAYED card (cover, episode, show, progress bar and time left). Right, top: UP NEXT (up to 2 rows), hidden when empty. Right, below: NEW FROM YOUR LIBRARY, four rows (cover, title, show, when: Today / Yesterday / weekday / date) and "+N more". Nothing is tappable; the page keeps swipe working everywhere (no `touch-action` traps). Day and night look follow the clock page.
- **Refresh:** when the page is opened (throttled 30 s, existing) and every 15 minutes while it is the visible page; stale data older than 3 hours shows "Updated Nh ago".
- **Empty / error states:** Dell not set up or unreachable: "Podcasts need the Dell (see OPERATIONS.md)" with the last good lists if any; nothing played yet: "Nothing played yet"; Up Next empty: section hidden; New unavailable: "New episodes are not available right now"; New empty: "Nothing new in the last 14 days".

## Testing
Dell: `test_pocketcasts.py` (history first with in-progress fallback, new releases filtering by date and played state, failure gives `new: null`). Page: `test_pages.py` (sections render from sample JSON, empty and error states, page order, no mic or controls, swipe unaffected). Not testable here: real Pocket Casts answers (first run on the clock/Dell decides; `journalctl --user -u clock-voice` logs each failing route).

## My calls (Chris may change)
Page always present after Agenda; 14-day window, 4 rows plus "+N more"; Up Next 2 rows; refresh 15 min; history route first with in-progress fallback.

# Start Spotify from the clock: design

Status: approved by Chris 2026-11-29 and built (see the plan and OPERATIONS.md). One build ruling: the queue button shows whenever a Spotify song plays so the first song can be added to an empty queue. Nothing here is built. Mock-ups (Chris picked option B): https://claude.ai/artifact/Wgjzo56dDfeq2zwxxrTfV9

## Intent and why
Today the clock only plays what a phone or Mac sends it. When nothing plays, the Now playing page does not exist, so the clock cannot start anything. Chris wants to start music at the clock without reaching for his phone: pick from what he played lately, or ask for something by voice, and add songs to the queue while music plays. (Review gaps 1 and 6, 2026-11-28.)

## What Chris decided (his words)
- Idle screen: his latest six played **albums, playlists and artists** as tappable tiles. Layout **option B**: a wide Resume card for the most recent one, then five covers.
- Tiles come from **Spotify's own history** (not something the clock remembers).
- Search is by **voice**; there is no keyboard. Adding to the queue is part of it.
- **No mic button on the Now playing page.** (My reading: the idle page and the queue sheet keep their mic.)
- Confirmed 2026-11-28: the **text of a voice search goes to Spotify** (audio stays on the Dell); **only songs can be queued** (albums, artists and playlists get Play only); the **new permissions and the one-time sign-in plus token swap** are accepted, including private playlist names showing on the clock.

## Goals
1. Idle page "Play something": Resume card + five covers, one tap starts it on the clock, then the normal Now playing page takes over.
2. Voice search: tap the mic, say it, see up to four matches, tap Play (any result) or + Queue (songs).
3. Queue sheet gets an "Add a song" button: the same voice search, songs only, each result has + Queue.
4. Works with the clock idle and nothing else open; a missing sign-in or empty history degrades to a clear message, never an error screen.

## Non-goals
Browsing the library or playlists, Like/save, typing, podcasts from Spotify in the tiles (recently-played returns tracks only), playing on devices other than the clock, anything Pocket Casts.

## Anti-goals (a failure even if it "works")
- The clock loses its existing Spotify control (a bad token swap must fall back to the old token).
- The idle page flickers or fights the player pages (it must appear and vanish with the existing idle/playing logic).
- Audio of the clock's microphone leaves the home network (it goes only to the Dell, as today).
- Secrets (tokens) end up in the repo, in logs, or on a command line.

## Constraints
- Premium is needed to play on the clock (already the case).
- The stored Spotify token only has `user-read-playback-state`, `user-modify-playback-state`, `user-read-currently-playing`. Search, play and queue need nothing more. The recent tiles need `user-read-recently-played`, `playlist-read-private`, `playlist-read-collaborative`.
- A token cannot gain permissions without signing in again. The secrets are copied once from the flashed APK, so a new token needs a safe way in that does not mean reflashing.
- This sandbox cannot reach Spotify: no real response has been seen. Field names and limits below come from the public API and must be confirmed on the clock's first run. Spotify has been trimming its Web API, so keep every request small (at most 10 results).
- No keyboard, no text inputs on the page. Page is 800x480 CSS px, Android WebView 87. Updates ship as signed APKs; the version is **not** bumped or released until Chris says so.

## Approaches considered
1. **Spotify's own history after a one-time sign-in (chosen).** True latest six from day one, from any device. Needs a sign-in on the Dell and a safe token swap.
2. The clock remembers what it sees playing. No sign-in, but empty at first, misses anything played while the clock was off, and some names are missing.
3. Both. Most work, two sources to reconcile. Rejected as over-built.

## Design

### Stage 1 (needs no sign-in): voice search, play, queue
- **Entry points:** the mic on the idle Play page ("Say it"), and "Add a song" on the queue sheet. No mic is added to Now playing.
- **Flow:** tap, the existing recorder (`Voice`/`DellVoice`) records until a pause and posts the audio to the Dell's `/transcribe`, which returns text and files nothing (only `/send` files to Alfred's inbox). The clock removes filler words at the start ("play", "queue", "add", "put on", "please"), then calls `GET /search?q=...&type=track,album,artist,playlist&limit=3`.
- **Results screen:** a line "I heard '...'" and up to four rows (cover, name, subtitle). Row choice and order (my call): the best match of each type; an artist whose name equals the query goes first, then song, album, playlist; empty types are skipped. Each row has **Play**; songs also have **+ Queue** (the API queues one song at a time, so albums, artists and playlists cannot be queued; the mock-up showed + Queue on an album, which is wrong). Queue sheet mode searches songs only (`type=track&limit=4`) and shows only + Queue.
- **Play:** `PUT /me/player/play?device_id=<clock>` with `context_uri` (album, artist, playlist) or `uris:[song]`. **Queue:** `POST /me/player/queue?uri=<song>`; the queue add targets the device that is playing now (omit `device_id`). After a queue add the button shows "Queued"; the page asks for the queue again so the sheet is current.
- **Which device is "the clock":** `GET /me/player/devices`, pick the one whose name equals the clock's Connect name (`Speaker` name, "Smart Clock"). Not found: toast "The clock's speaker is not showing in Spotify yet. Try again in a minute." and do nothing else. Spotify can answer 404 or 202 when the device is asleep: retry once after 2 s.
- **Errors, all on screen in one line:** nothing heard; no matches; Dell not reachable (the mic's existing message); Spotify HTTP code or rate limit. Never a blank page.
- **Privacy change to tell Chris:** the *text* of a search utterance goes to Spotify. It is not filed or kept, and the audio still stays on the home network. Voice-to-Alfred is unchanged.

### Stage 2 (needs one sign-in): the recent tiles
- **Sign-in:** on the Dell, run `scripts/spotify_probe.py` with the three new permissions added to `SCOPES` (PKCE, loopback). It produces a new refresh token for the same client.
- **Token swap without a reflash:** a new `SpotifyReceiver` (`android:permission=DUMP`, like Weather, Agenda and Face). Chris pushes the token as a file to `/data/local/tmp/` and broadcasts its path, so the token is never on a command line. The receiver reads it, stores it in the app's prefs as a *candidate* token, and deletes nothing it does not own (Chris removes the pushed file). `Spotify` then tries the candidate first: the first successful refresh plus one `recently-played` call promotes it to the active token; if three attempts in a row fail, it goes back to the old token and says so in the log view's Spotify line. The old token is never overwritten until the new one has worked. The existing rotation code (new refresh token saved to prefs) keeps working.
- **Data:** `GET /me/player/recently-played?limit=50`, grouped newest first by `context` (type + uri). A track with no context, or a context that is not an album, playlist or artist (Liked Songs, a queue), becomes its album. Keep the first six distinct contexts of type album, playlist or artist. Each tile has: uri, type, name, subtitle (artist for an album, "Playlist", "Artist"), cover URL, and the most recent track played from it.
- **Names and covers:** album comes from the track; artist from `GET /artists/{id}`; playlist from `GET /playlists/{id}?fields=name,images`. Lookups are cached by uri for good (names rarely change), so a refresh makes one call plus the odd new lookup. A failed lookup still gives a tappable tile with the type word and a plain coloured cover.
- **Cache and refresh:** the six tiles are saved as JSON in the app's files so the page shows at once after boot and offline. Refresh at boot, when playback stops, and at most every 10 minutes while the page is idle. A failed refresh keeps the old tiles.
- **Idle page ("Play"):** exists only while nothing is loaded anywhere (the same rule that hides Now playing), in the Now playing slot of the swipe order (after Agenda). Layout is the mock-up's option B: header "Play something" with the mic, Resume card, five covers. With no tiles yet (not signed in, or empty history) the page still exists for the mic and says "Your recent plays will appear here once the clock can read your Spotify history." Tapping a tile or the Resume play button runs the Play call above, `offset` to the last song played for the Resume card (my call; if Spotify rejects the offset, it retries without), and shows a "Starting..." state for up to 8 s. When playback begins, the existing code removes the Play page and brings up Now playing.
- **Interactions:** a podcast shown from another app or an episode on the clock counts as "something loaded" and hides the Play page. The mic uses the same recorder as the Alfred mic: only one at a time, and the wake word already steps aside for it. While music plays, the queue sheet's mic ducks the speaker like the wake word does.

## Testing
- Java (like `SpotifyQueueTest`): recently-played grouping (context, no-context fallback, duplicates, albums versus playlists), search ranking and filler stripping, device pick, token candidate promotion and fallback.
- Page (`test_pages.py`, fake bridge): idle page appears and hides with the pages rule, tile tap sends the right command, results screen shows rows and the right buttons per type, queue-sheet mode shows songs only, no mic on Now playing, empty-state text.
- Cannot be tested here: real Spotify answers, Whisper accuracy on names, the clock's device registration. First run on the clock decides; each step logs one line, and the log view's Spotify line gets "recents: N tiles" or the error.

## Release plan
Stage 1 can go first (no sign-in). Stage 2 follows once Chris has signed in and done the token swap. Both ride in the next release (v53) with the design fixes, only when Chris says. The token swap is an adb broadcast to our own app, not a flash.

## Left to the builder
Exact sizes and spacing (follow the mock-up), the exact words of the messages, tie-breaks in ranking, the cache file format, how many retries on a 429.

## My calls (for Chris to check)
Mic stays on the idle page and queue sheet; best match per type, artist-on-exact-name first, four rows; Resume starts at the last song played; filler-word stripping; 10-minute refresh; page hidden never, shown with an empty-state message when there are no tiles; candidate-then-promote token swap via a pushed file.

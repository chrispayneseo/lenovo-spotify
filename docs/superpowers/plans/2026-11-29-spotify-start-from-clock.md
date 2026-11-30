# Start Spotify From the Clock Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** An idle "Play something" page (Resume card + five recent covers from Spotify's own history), voice search with Play / + Queue, and "Add a song" on the queue sheet.

**Architecture:** Pure logic in a new `SpotifyStart.java` (parsing, ranking, filler stripping, tile grouping, device pick, play bodies) and a pure `TokenSwap.java` (candidate-then-promote token choice), both unit-tested with `org.json` on the JVM. A new `StartFlow.java` runs the Spotify calls off the UI thread and pushes JSON to the page, like `Podcasts.java`. The page gets one new idle-only page, a results overlay and a button on the queue sheet. A `DUMP`-protected `SpotifyReceiver` takes the new refresh token over adb.

**Tech Stack:** Java 8 (Android 8.1, no new dependencies), single-file HTML/CSS/JS page with Playwright tests, Python for the sign-in script. Java is compiled and tested here with `android.jar` (platform 23) and `org.json` from `/usr/share/java`.

**Spec:** `docs/superpowers/specs/2026-11-28-spotify-start-from-clock-design.md`

## Global Constraints
- No new Android permissions and no new libraries. Secrets never in the repo, in logs or on a command line.
- Search results: at most **4** rows; songs-only mode shows songs only; **+ Queue only on songs** (albums, artists and playlists get Play only).
- Search request limits stay small: `limit` at most 10 per type (3 per type for the mixed search, 4 for songs-only).
- Tiles: the six latest *distinct* contexts (album, playlist, artist); a track with no context, or one that is not album/playlist/artist, becomes its album. Resume card = newest tile; its Play uses `offset` to the last song played (retry without offset if Spotify rejects it).
- Tile refresh: at boot, when playback stops, at most every **10 minutes** while idle; a failed refresh keeps the old tiles; lookups (artist/playlist names and covers) cached by uri in prefs.
- Token swap: the new token is a *candidate*; the first successful refresh promotes it; **3 failures in a row** drop it and fall back to the old token. The old token is never overwritten before the new one works.
- The Play page exists only while nothing is loaded (same rule as Now playing), in the Now playing slot of the swipe order; without tiles it still shows the mic and the line "Your recent plays will appear here once the clock can read your Spotify history."
- No mic is added to the Now playing page. No text under 16 px. Nothing is versioned or released (no `versionCode` change).
- Privacy: the transcript of a search is sent to Spotify as the query and is not filed anywhere; `/send` (Alfred inbox) is not called.

## Review Focus
- Search returns no results, or `playlists.items` contains `null` entries (Spotify does this): rows skip nulls, empty types are skipped, an empty result says "No matches for '...'".
- The clock's Connect device is missing from `/me/player/devices` (asleep or not registered): one retry after 2 s, then the message, never a crash or a hang.
- Spotify rejects the `offset` (the song left the playlist): retried once without it.
- A recently-played track with a null context, or a context such as Liked Songs: becomes its album tile, never an empty tile.
- Token candidate fails 3 times: back on the old token and said in the log view; a good candidate is promoted exactly once.
- Playback starts from a tile while the Play page is open: the page gives way to Now playing without a flicker through the clock page.

---

### Task 1: Pure logic (`SpotifyStart`, `TokenSwap`)

**Files:**
- Create: `apps/clock/src/com/chris/hello/SpotifyStart.java`, `apps/clock/src/com/chris/hello/TokenSwap.java`
- Test: `apps/clock/tests/SpotifyStartTest.java`

**Interfaces:**
- Produces (all `static`, no Android types):
  - `SpotifyStart.stripFiller(String heard): String`, removes leading filler ("please", "can you", "could you", "play", "queue", "add", "put on", "put", "listen to", "i want to hear", "i want to listen to") repeatedly and a trailing "please", trims; returns the original trimmed text if nothing is left.
  - `SpotifyStart.rankSearch(JSONObject search, String heard, boolean songsOnly): JSONArray` of rows `{"kind":"artist|track|album|playlist","uri","name","sub","art","queue":boolean}`, at most 4. Mixed mode: best (first non-null) of each type; order: an artist whose name equals `heard` (case/punctuation-insensitive) first, then track, album, playlist, then a non-matching artist. Songs-only: the first 4 tracks. `sub`: `"Song · A, B"`, `"Album · A"`, `"Playlist · owner"`, `"Artist"`. `queue` true only for tracks.
  - `SpotifyStart.groupRecents(JSONObject recentlyPlayed, int limit): JSONArray` of tiles `{"type":"album|playlist|artist","uri","name","sub","art","resume","lookup":boolean}`; `lookup` true when `name`/`art` still need an artist or playlist lookup (then `name` is "" and `art` is "").
  - `SpotifyStart.pickDeviceId(JSONObject devices, String clockName): String`, the id of the device named `clockName` (case-insensitive), or `null`.
  - `SpotifyStart.playBody(String uri, String kind, String resumeTrackUri): JSONObject`: `{"uris":[uri]}` for `track`; `{"context_uri":uri}` for others, plus `"offset":{"uri":resume}` for `album`/`playlist` when `resumeTrackUri` is non-empty.
  - `SpotifyStart.bestImage(JSONArray images): String`, the smallest image at least 300 px wide, else the largest, else "".
  - `TokenSwap(String active)`; `void setCandidate(String t)`; `String[] order()` (candidate first if present, then active); `void result(String used, boolean ok)` (promotes a good candidate and clears it; counts candidate failures and drops it after 3 in a row); `String active()`; `boolean hasCandidate()`; `String note()` (a one-line status for the log view).

- [ ] **Step 1: Write the failing tests** in `SpotifyStartTest.java` (same `check()` style as `SpotifyQueueTest`): `stripFiller("Play Fleetwood Mac, please")` equals `"Fleetwood Mac"`; `("can you play Rumours")` equals `"Rumours"`; `("play")` returns `"play"`; `rankSearch` on a response with all four types and `playlists.items` starting with `null` returns four rows in the order artist (exact name match "Fleetwood Mac"), track, album, playlist, the artist first only when the name matches, and `queue` true only for the track; songs-only returns tracks only, at most 4; an all-empty response returns an empty array; `groupRecents` on six items where items 1 and 2 share a playlist context and item 3 has a null context gives five-or-fewer distinct tiles newest first, with the null-context item as an album tile, the playlist tile `lookup:true`, `resume` equal to the newest track of that context, an artist context tile named from the track's artists; `pickDeviceId` finds "Smart Clock" case-insensitively and returns `null` when absent; `playBody` for each kind (with and without a resume track); `TokenSwap`: a good candidate is promoted on first success and `order()` is then just the new active token; three candidate failures drop it and `active()` is unchanged; a candidate failure followed by success resets nothing else (counter only counts consecutive failures).
- [ ] **Step 2: Run** `mkdir -p /tmp/cls && javac --release 8 -cp /usr/share/java/json.jar:/usr/lib/android-sdk/platforms/android-23/android.jar -d /tmp/cls apps/clock/tests/SpotifyStartTest.java apps/clock/src/com/chris/hello/SpotifyStart.java apps/clock/src/com/chris/hello/TokenSwap.java`; expected: compile errors (classes missing).
- [ ] **Step 3: Implement** the two classes to the signatures above (plain Java 8, `org.json` only).
- [ ] **Step 4: Run** the compile, then `java -cp /tmp/cls:/usr/share/java/json.jar:/usr/lib/android-sdk/platforms/android-23/android.jar com.chris.hello.SpotifyStartTest` and the existing `SpotifyQueueTest`; expected: every line `ok`, exit 0.
- [ ] **Step 5: Commit** `git add apps/clock && git commit -m "Spotify start: pure logic (search ranking, recents tiles, token swap) with tests"`

### Task 2: The shell side (`StartFlow`, `Spotify` calls, bridge, token receiver)

**Files:**
- Modify: `apps/clock/src/com/chris/hello/Spotify.java`, `apps/clock/src/com/chris/hello/MainActivity.java` (bridge methods, construction, boot/stop hooks), `apps/clock/AndroidManifest.xml` (receiver)
- Create: `apps/clock/src/com/chris/hello/StartFlow.java`, `apps/clock/src/com/chris/hello/SpotifyReceiver.java`

**Interfaces:**
- Consumes: Task 1's `SpotifyStart` and `TokenSwap`.
- Produces for the page (JS bridge on `Android`): `spAvailable(): boolean` (Spotify configured); `spSearch(String text, String mode)` (`mode` `"any"` or `"songs"`); `spPlay(String uri, String kind, String resume)`; `spQueue(String uri)`; `spRecents(): String` (cached JSON or ""); `spRecentsRefresh()`.
- Produces for the page (calls `window.*`): `__spSearch({heard, mode, rows} | {heard, mode, error})`; `__spAct({what: "play"|"queue", uri, ok, msg})`; `__spRecents({tiles, at, signedIn, error})` where `tiles` are the Task 1 tile objects with `name`/`art` filled from lookups (a failed lookup leaves `name` as "Playlist"/"Artist" and `art` ""), and `signedIn` is false when `/recently-played` answers 401/403.
- `Spotify`: new `Resp` methods `search(q, types, limit)`, `devicesRaw()`, `recentlyPlayedRaw()`, `lookup(uri)` (artist `GET /artists/{id}`, playlist `GET /playlists/{id}?fields=name,images`), `playRaw(deviceId, body)`, `queueAdd(uri)`; token handling goes through `TokenSwap` (candidate stored in prefs key `candidate`).

- [ ] **Step 1:** There is no way to unit-test the network here; the failing check is the build. Write `StartFlow` and the bridge calls first as stubs referenced from `MainActivity`, run `NO_CONFIG=1 bash apps/clock/build.sh`; expected: compile failure (missing methods).
- [ ] **Step 2: Implement** `StartFlow(Context, Spotify, Sink)`: `search(text, mode)` (strip filler, one `search` call, `rankSearch`, push), `play(uri, kind, resume)` (device from `pickDeviceId` with the Connect name from the speaker, one retry after 2 s when missing or 404/202, `playBody`, one retry without `offset` on 400/404), `queue(uri)`, `recents(force)` (`recentlyPlayedRaw` -> `groupRecents(…, 6)`, fill `lookup` tiles from prefs cache then `lookup()`, save the tiles JSON in prefs, push; 10-minute throttle unless `force`; keeps old tiles on failure), `cached()`. All on a single-thread executor; every push goes through the `Sink`. Wire in `MainActivity`: construct after `spotify`; `spRecentsRefresh` and a refresh at boot and in the place where playback stops (`push(null)`/not playing transition) and from a 10-minute tick while idle. `SpotifyReceiver` (`android:permission="android.permission.DUMP"`, `exported="true"`): reads `--es file <path>`, parses `{"refresh_token", "client_id"?}`, calls `Spotify.setCandidate`, logs only the token's length and the outcome. `Spotify.refresh()` uses `TokenSwap.order()` and `result()`; the log view's Spotify line shows `TokenSwap.note()`.
- [ ] **Step 3: Run** `NO_CONFIG=1 bash apps/clock/build.sh`; expected: builds, `aapt` lists the new receiver, `clock.apk` produced. Run the Task 1 Java tests again; expected: all ok.
- [ ] **Step 4: Commit** `git add apps/clock && git commit -m "Spotify start: StartFlow, bridge, token swap receiver"`

### Task 3: The page (Play page, search overlay, queue sheet)

**Files:**
- Modify: `apps/clock-ui/index.html`
- Test: `apps/clock-ui/tests/test_pages.py` (new checks; older dot counts and slot offsets shift by one while idle and need updating)

**Interfaces:**
- Consumes: the Task 2 bridge and `window.__spSearch`, `__spAct`, `__spRecents`.
- Produces: logical page 9 (`id="p9"`, name "Play"), in `ORDER` right before page 1; visible only when `!nowShown && spAvailable`; `?page=play`; preview data in the desktop preview with `?play=empty|many`.

- [ ] **Step 1: Write the failing page tests**: idle shows 7 dots with the Play page in the Now playing slot; playing replaces it (8 dots, unchanged); with tiles: Resume card shows the newest tile and a play button, five covers below, no mic added to the Now playing page (the existing global Alfred mic is separate); tap on a tile calls `spPlay(uri, kind, resume)` (Resume passes its `resume` track, covers pass it too) and shows "Starting…"; `__spAct` failure shows the message; no tiles: the empty-state line and the mic remain; "Say it" starts voice in search mode: on `heard` the page calls `spSearch(text, 'any')` and does *not* call `voiceSend`; results overlay rows with Play for all and "+ Queue" for songs only; "+ Queue" calls `spQueue(uri)` and the button turns to "Queued" on `__spAct` ok; the queue sheet has "Add a song" (also when the queue is empty and a Spotify song plays, my ruling: the queue button then shows "Nothing queued" in the sheet), which searches in `songs` mode and shows only + Queue; "No matches for '...'" for an empty result; an error shows in the voice overlay's problem state; swipe still works on the Play page; a tile tap starting playback while on the Play page ends on Now playing (the pages logic), never stuck on the clock page.
- [ ] **Step 2: Run** `python3 apps/clock-ui/tests/test_pages.py`; expected: the new checks fail.
- [ ] **Step 3: Implement** the page to the approved option B mock-up (`https://claude.ai/artifact/Wgjzo56dDfeq2zwxxrTfV9`): header "Play something" with the "Say it" button, Resume card (cover, "Resume · last played" label, name, sub, round play button), "Recent" label and five covers. Register in `ORDER`, `pageVisible`, `pageCount`, `PGNAMES`, the `showPage` clamp and `want`; `updatePages` computes `playShown`. A `vmode` variable (`'alfred'` default, `'search'` for the mic on this page and the sheet) changes only what `__voice` does on `heard`. Results overlay with `data-noswipe`, a "Done" control, rows of cover + name + sub + buttons (min 48 px high targets). Queue sheet gets the "Add a song" button; the queue button's visibility rule becomes: shown when a Spotify song plays, even with an empty queue.
- [ ] **Step 4: Run** the whole suite; expected: `RESULT: all checks passed`. Update the older dot counts and slot offsets for the extra idle page in the same pass, each change keeping its test's meaning. Render the Play page (day and night, empty and many) and look once.
- [ ] **Step 5: Commit** `git add apps/clock-ui && git commit -m "Spotify start: Play page, voice search results, add a song"`

### Task 4: Sign-in script, docs and record

**Files:**
- Modify: `scripts/spotify_probe.py` (the three new scopes, kept off by default for the old read-only probe, plus a `--login-start` mode that writes `sptoken.json` for the adb step), `OPERATIONS.md`, `LOG.md`, `PLAN.md`, `docs/superpowers/specs/2026-11-28-spotify-start-from-clock-design.md` (status line)
- [ ] **Step 1:** Read `scripts/spotify_probe.py`, then add the scopes `user-read-recently-played playlist-read-private playlist-read-collaborative` behind `--start-scopes`, and write the resulting refresh token to a file only the user can read (mode 600), never printing it.
- [ ] **Step 2:** Document in `OPERATIONS.md` (new "Start Spotify from the clock" section): what each stage does; the exact sign-in and token-swap commands (sign in on the Dell; `adb push` the file to `/data/local/tmp/`, `chmod 644`, the `am broadcast` to `SpotifyReceiver`, how to read the result in the log view, how to remove the pushed file); the unverified Spotify behaviours (recently-played fields, search limits, device wake) and where they show up in the log; that both stages ship in v53 with the other pending work.
- [ ] **Step 3: Run** all suites (Task 1's Java tests, the three Dell suites, `test_pages.py`, `NO_CONFIG=1 bash apps/clock/build.sh`); expected: all green and the APK builds.
- [ ] **Step 4: Commit and push** `git add -A docs scripts OPERATIONS.md LOG.md PLAN.md apps && git commit -m "Spotify start: sign-in script and docs" && git push origin HEAD`

# Spotify developer app + API probe (runs on the Dell/Mac, not on the clock)

Goal: find out which Web API player endpoints work for a development-mode app after Spotify's Feb-2026 changes, before
designing the clock UI around them. Nothing here touches the clock.

## 1. Create the app (one time, your Spotify account; Premium is required for dev-mode apps)
1. Go to https://developer.spotify.com/dashboard and log in.
2. Create app. Name: `Clock display` (anything). Description: anything.
3. **Redirect URI: `http://127.0.0.1:8888/callback`** (must be exactly this; `localhost` is not accepted by Spotify).
4. Tick **Web API**. Save.
5. Open the app's settings and copy the **Client ID** (NOT the client secret; we use PKCE and never need the secret).
6. On the Dell:
   ```
   mkdir -p ~/work/spotify
   printf '%s' 'PASTE_CLIENT_ID_HERE' > ~/work/spotify/client_id
   ```
   The client ID is not a password, but keep it out of the repo anyway (it lives in ~/work, outside the repo).

## 2. Log in once, then probe
```
cd ~/lenovo-spotify
python3 scripts/spotify_probe.py login      # opens a browser; approve; tokens saved to ~/work/spotify/tokens.json (chmod 600)
```
On your phone/speaker, start playing any song in Spotify (so there is an active device), then:
```
python3 scripts/spotify_probe.py probe                 # read-only: /me, player state, devices, currently-playing
python3 scripts/spotify_probe.py probe --writes        # + same-value volume set and same-device transfer (asks yes each)
python3 scripts/spotify_probe.py probe --transport     # + pause then resume (asks yes)
python3 scripts/spotify_probe.py probe --skip          # + next then previous (asks yes)
```
Paste me the lines it prints (statuses and short notes). They contain device names, which is fine; do NOT paste or commit
`~/work/spotify/tokens.json`.

## 3. Reading the results
2xx = works. 403 = restricted for this app (the answer we are looking for). 404 = no active device. 204 = nothing playing.

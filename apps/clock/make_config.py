#!/usr/bin/env python3
"""Create the PRIVATE config that build.sh bakes into the APK (Wi-Fi + Spotify refresh token).
Writes ~/work/clock-private/config.json (chmod 600), outside the repo. Never commit it or the APK built from it.
    python3 apps/clock/make_config.py --ssid 'MyWifi' --psk 'secret' [--tz Europe/London] [--night 0.12]
Needs ~/work/spotify/client_id and ~/work/spotify/tokens.json from `scripts/spotify_probe.py login`."""
import argparse, json, os
ap = argparse.ArgumentParser()
ap.add_argument("--ssid", required=True); ap.add_argument("--psk", default="")
ap.add_argument("--hidden", action="store_true", help="SSID is hidden")
ap.add_argument("--librespot-credentials", default=os.path.expanduser("~/work/librespot-cache/credentials.json"), help="credentials.json from the one-off librespot login (the clock becomes a Spotify Connect speaker); skipped if missing")
ap.add_argument("--speaker-name", default="Smart Clock")
ap.add_argument("--update-url", default="", help="base URL of the public update repo (raw files), e.g. https://raw.githubusercontent.com/OWNER/REPO/main")
ap.add_argument("--tz", default="Europe/London"); ap.add_argument("--night", type=float, default=0.12)
a = ap.parse_args()
sp = os.path.expanduser("~/work/spotify")
cid = open(os.path.join(sp, "client_id")).read().strip()
rt = json.load(open(os.path.join(sp, "tokens.json")))["refresh_token"]
out = os.path.expanduser("~/work/clock-private"); os.makedirs(out, exist_ok=True)
path = os.path.join(out, "config.json")
fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
cfg = {"wifi": {"ssid": a.ssid, "psk": a.psk, "hidden": a.hidden}, "timezone": a.tz, "nightBrightness": a.night,
       "spotify": {"client_id": cid, "refresh_token": rt}}
if a.update_url:
    cfg["updates"] = {"baseUrl": a.update_url}
if os.path.exists(a.librespot_credentials):
    cfg["librespot"] = {"name": a.speaker_name, "credentials": open(a.librespot_credentials).read()}
    print("including librespot credentials from", a.librespot_credentials)
else:
    print("no librespot credentials found at", a.librespot_credentials, "- the clock will not be a speaker yet")
with os.fdopen(fd, "w") as f:
    json.dump(cfg, f, indent=1)
if a.ssid in ("WIFI NAME", "YourWifi") or a.psk in ("WIFI PASSWORD", "your-password"):
    print("WARNING: that looks like the placeholder text from the docs, not a real network")
print("wrote", path, "(secrets inside; not for git)", "- ssid length", len(a.ssid), "password length", len(a.psk))

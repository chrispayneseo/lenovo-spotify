#!/usr/bin/env bash
# Re-applies every setting the clock keeps in its app storage, over ADB Wi-Fi. Use after a rollback, an app-data reset or a userdata restore
# (all of which wipe them), or to change Wi-Fi, the Spotify login, the timezone or the lyrics switch without a flash.
#   cp scripts/provision.env.example ~/work/clock-private/provision.env && chmod 600 it, fill it in, then:
#   bash scripts/provision.sh [path/to/provision.env]
# Only app-level broadcasts are sent (no partition, no system property is written). Values are never echoed.
set -euo pipefail
ENVF="${1:-$HOME/work/clock-private/provision.env}"
[ -f "$ENVF" ] || { echo "no $ENVF (copy scripts/provision.env.example there and fill it in)"; exit 1; }
perm=$(stat -c %a "$ENVF" 2>/dev/null || stat -f %Lp "$ENVF")
[ "$perm" = 600 ] || { echo "ABORT: $ENVF must be chmod 600 (it holds secrets), is $perm"; exit 1; }
set -a; . "$ENVF"; set +a
: "${CLOCK_IP:?CLOCK_IP missing}"
adb connect "$CLOCK_IP:5555" >/dev/null
adb -s "$CLOCK_IP:5555" get-state | grep -q device || { echo "clock not reachable over adb"; exit 1; }
A="adb -s $CLOCK_IP:5555 shell am broadcast -n com.chris.hello"
say() { echo "  -> $1"; }

if [ -n "${WIFI_SSID:-}" ]; then say "Wi-Fi network"; $A/.ProvisionReceiver -a com.chris.hello.PROVISION --es ssid "$WIFI_SSID" --es psk "${WIFI_PSK:-}" ${WIFI_HIDDEN:+--es hidden "$WIFI_HIDDEN"} >/dev/null; fi
if [ -n "${SPOTIFY_REFRESH_TOKEN:-}" ]; then say "Spotify login"; $A/.ProvisionReceiver -a com.chris.hello.PROVISION --es refresh_token "$SPOTIFY_REFRESH_TOKEN" ${SPOTIFY_CLIENT_ID:+--es client_id "$SPOTIFY_CLIENT_ID"} >/dev/null; fi
if [ -n "${TIMEZONE:-}" ] || [ -n "${LYRICS:-}" ]; then say "timezone / lyrics"; $A/.ProvisionReceiver -a com.chris.hello.PROVISION ${TIMEZONE:+--es timezone "$TIMEZONE"} ${LYRICS:+--es lyrics "$LYRICS"} >/dev/null; fi
if [ -n "${WEATHER_LAT:-}" ] && [ -n "${WEATHER_LON:-}" ]; then say "weather location"; $A/.WeatherReceiver --es lat "$WEATHER_LAT" --es lon "$WEATHER_LON" --es name "${WEATHER_NAME:-Home}" >/dev/null; fi
if [ -n "${VOICE_URL:-}" ] && [ -n "${VOICE_TOKEN:-}" ]; then say "Dell voice service"; $A/.VoiceReceiver --es url "$VOICE_URL" --es token "$VOICE_TOKEN" >/dev/null; fi
if [ -n "${FACE:-}" ] || [ -n "${NIGHT_COLOUR:-}" ]; then say "clock face"; $A/.FaceReceiver ${FACE:+--es face "$FACE"} ${NIGHT_COLOUR:+--es night "$NIGHT_COLOUR"} >/dev/null; fi
if [ -n "${WAKE_WORD:-}" ]; then say "wake word $WAKE_WORD"; $A/.WakeReceiver --ez on "$WAKE_WORD" >/dev/null; fi
echo "done. Check on the clock: log view (hold the page dots), or: adb -s $CLOCK_IP:5555 logcat -d -s ClockProvision ClockWeather ClockVoice | tail"

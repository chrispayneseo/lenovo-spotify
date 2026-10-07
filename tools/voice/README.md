# Voice to Alfred: the Dell side

`clock_voice_service.py` (standard library plus faster-whisper) listens on the home network only. The clock sends a recorded phrase to `/transcribe`, shows what Whisper heard, and after 4 seconds (unless cancelled) sends the text to `/send`, which files it in Alfred's inbox exactly like a WhatsApp message (state `new`, then Alfred triages it and still asks for your approval). Audio is held in memory only and is never written to disk; the service log records lengths and timings, not text.

## Install (on the Dell, as Chris)
1. `python3 -m venv ~/work/clock-voice/venv && ~/work/clock-voice/venv/bin/pip install faster-whisper` (downloads the model the first time it is used; `base.en` is about 150 MB and fine on any recent CPU, `small.en` is more accurate and about 3x slower, `tiny.en` is the fastest).
2. Pick a secret (16+ characters) and keep it out of git: `openssl rand -hex 16`.
3. Find Alfred's inbox file on the host. Alfred's container sees it as `/inbox-data/whatsapp-inbox.sqlite3`; on the host it is that Docker volume or bind mount (`docker volume inspect` or the compose file). The service must be able to write to it (same user or group as the container's volume).
4. Run it (test first by hand):
   `CLOCK_VOICE_TOKEN=<secret> CLOCK_VOICE_MODEL=base.en ALFRED_WHATSAPP_DB=<host path to whatsapp-inbox.sqlite3> ~/work/clock-voice/venv/bin/python tools/voice/clock_voice_service.py`
   Then from the Dell: `curl -H "X-Token: <secret>" http://127.0.0.1:8765/health`.
5. When happy, make it a systemd user service (the Dell is on all day) with the same environment, and open port 8765 to the home network only (`ufw allow from 192.168.0.0/24 to any port 8765`). The service itself also refuses non-private addresses.

## Point the clock at it (needs v31, over ADB Wi-Fi)
`adb shell am broadcast -n com.chris.hello/.VoiceReceiver --es url http://<Dell's home IP>:8765 --es token <secret>`
Give the Dell a fixed address in the router first, or the clock will lose it. `--es url ''` clears the setting. The clock only accepts a private IPv4 address here (no names, no internet addresses).

## Tests
`python3 tools/voice/test_service.py` (stub transcriber, no Whisper needed).

## Logs under systemd
`journalctl --user -u clock-voice -f`. Each request logs one line (`transcribed N chars in X.Xs`, `filed clock.<id>`). Lines are flushed immediately; an older copy of the service buffered them, so update with `git pull` and `systemctl --user restart clock-voice`.

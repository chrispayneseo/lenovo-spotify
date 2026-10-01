# Voice input plan (clock → Alfred)

## What we know (2026-10-01)
- Mic hardware works for our app: 1 built-in input (`type 15 iot_mt8167s_som`), 2 channels, 48 kHz. RECORD_AUDIO was usable with no dialog (privileged app).
- First levels were low: MIC source peak ≈ -38 dBFS, RMS ≈ -61 dBFS; VOICE_RECOGNITION / UNPROCESSED ≈ -72 / -90 dBFS (noise floor). Needs software gain (and maybe a closer/louder test). v7.1.1 adds "record+play" to hear the capture.
- Alfred (github.com/chrispayneseo/alfred, public): "Capture → Inbox" triages text locally on the Dell (note / task / reminder / clarify) and needs explicit approval before filing; no cloud LLM for captured text. Outside input arrives through a pattern: a public Cloudflare Worker accepts authenticated text into a D1 staging table, the Dell collector polls it with a scoped token, stores it locally, then acknowledges (see whatsapp-ingress/). The Dell exposes nothing on the internet.

## Proposed pipeline
1. Trigger: touch "mic" button on the clock first (reliable, no CPU cost); wake word later.
2. Speech to text on the clock, offline: Vosk Android (Maven Central com.alphacephei:vosk-android, JNI libs for armeabi-v7a, in-process so no seccomp problem) with the small English model (~40 MB, to be downloaded on the Dell or by the clock at first run; alphacephei.com is not reachable from the cloud sandbox). Software AGC before recognition.
3. Wake word (phase 2): Vosk with a tiny grammar ("alfred" / "hey alfred" / [unk]) running continuously; known limits: low mic gain, speaker playback (music) leaks into the mic (no echo cancellation yet) so detection is unreliable while music plays; push-to-talk always works.
4. Send: HTTPS POST of the recognised text (plus timestamp, source = "clock") with its own bearer token to a NEW route on Alfred's ingress Worker; the Dell collector pulls it into the same Capture → Inbox flow. Needs changes in the Alfred repo (route + token secret + collector handling of source "clock"); this session has read-only access to that repo, so those changes would be proposed as a patch for Chris to apply.
5. Feedback on the clock: show what was heard and a short "sent to Alfred" confirmation; never file anything without Alfred's own approval step.

## Privacy rules
- Audio never leaves the clock; only the recognised text is sent, and only after a trigger.
- No always-on recording to storage. Wake-word audio is processed in memory and discarded.
- The hardware mic-mute switch (if the clock has one) must always win.

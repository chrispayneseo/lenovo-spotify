package com.chris.hello;

import android.content.Context;
import android.content.pm.PackageManager;
import android.media.AudioDeviceInfo;
import android.media.AudioFormat;
import android.media.AudioManager;
import android.media.AudioRecord;
import android.media.MediaRecorder;

/** Microphone hardware probe: input devices, then 2-second recordings with several sources/rates, reporting level in dBFS. */
final class MicTest {
    private MicTest() { }

    static boolean hasPermission(Context c) {
        return c.checkSelfPermission("android.permission.RECORD_AUDIO") == PackageManager.PERMISSION_GRANTED;
    }

    static String devices(Context c) {
        StringBuilder sb = new StringBuilder();
        try {
            AudioManager am = (AudioManager) c.getSystemService(Context.AUDIO_SERVICE);
            AudioDeviceInfo[] ds = am.getDevices(AudioManager.GET_DEVICES_INPUTS);
            sb.append(ds.length).append(" input device(s): ");
            for (AudioDeviceInfo d : ds) {
                sb.append("[type ").append(d.getType()).append(" ").append(d.getProductName());
                int[] ch = d.getChannelCounts(), sr = d.getSampleRates();
                sb.append(" ch=");
                for (int x : ch) sb.append(x).append(',');
                sb.append(" rates=");
                for (int x : sr) sb.append(x).append(',');
                sb.append("] ");
            }
        } catch (Throwable e) { sb.append("devices: ").append(e); }
        return sb.toString();
    }

    /** Records `seconds` of audio and returns a short description of the level, or the failure. */
    static String record(String label, int source, int rate, int channelMask, double seconds) {
        AudioRecord rec = null;
        try {
            int min = AudioRecord.getMinBufferSize(rate, channelMask, AudioFormat.ENCODING_PCM_16BIT);
            if (min <= 0) return label + ": unsupported (min=" + min + ")";
            rec = new AudioRecord(source, rate, channelMask, AudioFormat.ENCODING_PCM_16BIT, Math.max(min, rate * 2));
            if (rec.getState() != AudioRecord.STATE_INITIALIZED) return label + ": not initialised";
            rec.startRecording();
            if (rec.getRecordingState() != AudioRecord.RECORDSTATE_RECORDING) return label + ": would not start";
            int chans = channelMask == AudioFormat.CHANNEL_IN_STEREO ? 2 : 1;
            int total = (int) (rate * seconds) * chans;
            short[] buf = new short[4096];
            int got = 0, peak = 0;
            double sum = 0;
            long end = System.currentTimeMillis() + (long) (seconds * 1000) + 1500;
            while (got < total && System.currentTimeMillis() < end) {
                int n = rec.read(buf, 0, buf.length);
                if (n <= 0) { if (n < 0) return label + ": read error " + n; continue; }
                for (int i = 0; i < n; i++) { int v = Math.abs(buf[i]); if (v > peak) peak = v; sum += (double) buf[i] * buf[i]; }
                got += n;
            }
            double rms = got > 0 ? Math.sqrt(sum / got) : 0;
            return String.format("%s: %d samples, peak %.1f dBFS, rms %.1f dBFS", label, got,
                    20 * Math.log10(Math.max(peak, 1) / 32768.0), 20 * Math.log10(Math.max(rms, 1) / 32768.0));
        } catch (Throwable e) {
            return label + ": " + e;
        } finally {
            try { if (rec != null) { rec.stop(); rec.release(); } } catch (Exception e) { }
        }
    }

    /** Records `seconds` from the MIC source (48 kHz stereo), reports each channel's level, then plays it back through the speaker
     *  with automatic gain (peak normalised to about -3 dBFS, at most +40 dB) so you can hear what the microphone really captures. */
    static String loopback(Context c, double seconds, java.util.concurrent.atomic.AtomicReference<String> progress) {
        int rate = 48000, ch = AudioFormat.CHANNEL_IN_STEREO;
        AudioRecord rec = null;
        short[] pcm;
        int frames = (int) (rate * seconds), got = 0;
        try {
            if (!hasPermission(c)) return "RECORD_AUDIO not granted";
            int min = AudioRecord.getMinBufferSize(rate, ch, AudioFormat.ENCODING_PCM_16BIT);
            rec = new AudioRecord(MediaRecorder.AudioSource.MIC, rate, ch, AudioFormat.ENCODING_PCM_16BIT, Math.max(min, rate * 4));
            if (rec.getState() != AudioRecord.STATE_INITIALIZED) return "record init failed";
            pcm = new short[frames * 2];
            progress.set("recording " + seconds + " s: SPEAK NOW (talk normally, about 50 cm away)");
            rec.startRecording();
            long end = System.currentTimeMillis() + (long) (seconds * 1000) + 2000;
            while (got < pcm.length && System.currentTimeMillis() < end) {
                int n = rec.read(pcm, got, Math.min(4096, pcm.length - got));
                if (n < 0) return "read error " + n;
                got += n;
            }
        } catch (Throwable e) { return "record failed: " + e; }
        finally { try { if (rec != null) { rec.stop(); rec.release(); } } catch (Exception e) { } }

        int peakL = 0, peakR = 0; double sL = 0, sR = 0; int nFrames = got / 2;
        for (int i = 0; i < nFrames; i++) {
            int l = pcm[2 * i], r = pcm[2 * i + 1];
            peakL = Math.max(peakL, Math.abs(l)); peakR = Math.max(peakR, Math.abs(r));
            sL += (double) l * l; sR += (double) r * r;
        }
        double rmsL = Math.sqrt(sL / Math.max(1, nFrames)), rmsR = Math.sqrt(sR / Math.max(1, nFrames));
        int peak = Math.max(peakL, peakR);
        double gainDb = Math.min(40.0, 20 * Math.log10((0.7 * 32767.0) / Math.max(peak, 1)));
        double gain = Math.pow(10, gainDb / 20);
        String stats = String.format("L peak %.1f rms %.1f dBFS | R peak %.1f rms %.1f dBFS | playback gain +%.1f dB",
                20 * Math.log10(Math.max(peakL, 1) / 32768.0), 20 * Math.log10(Math.max(rmsL, 1) / 32768.0),
                20 * Math.log10(Math.max(peakR, 1) / 32768.0), 20 * Math.log10(Math.max(rmsR, 1) / 32768.0), gainDb);
        progress.set("playing it back (gain +" + String.format("%.0f", gainDb) + " dB) | " + stats);
        for (int i = 0; i < nFrames * 2; i++) {
            double v = pcm[i] * gain;
            pcm[i] = (short) Math.max(-32768, Math.min(32767, v));
        }
        android.media.AudioTrack t = null;
        try {
            android.media.AudioAttributes aa = new android.media.AudioAttributes.Builder().setUsage(android.media.AudioAttributes.USAGE_MEDIA)
                    .setContentType(android.media.AudioAttributes.CONTENT_TYPE_SPEECH).build();
            AudioFormat af = new AudioFormat.Builder().setSampleRate(rate).setEncoding(AudioFormat.ENCODING_PCM_16BIT).setChannelMask(AudioFormat.CHANNEL_OUT_STEREO).build();
            t = new android.media.AudioTrack(aa, af, rate * 4, android.media.AudioTrack.MODE_STREAM, AudioManager.AUDIO_SESSION_ID_GENERATE);
            t.play();
            t.write(pcm, 0, nFrames * 2);
            Thread.sleep((long) (nFrames * 1000.0 / rate) + 600);
        } catch (Throwable e) { return stats + " | playback failed: " + e; }
        finally { try { if (t != null) { t.stop(); t.release(); } } catch (Exception e) { } }
        return "done: " + stats;
    }

    static String run(Context c) {
        StringBuilder r = new StringBuilder();
        r.append(devices(c)).append(" | ");
        if (!hasPermission(c)) return r.append("RECORD_AUDIO not granted").toString();
        r.append(record("MIC 16k mono", MediaRecorder.AudioSource.MIC, 16000, AudioFormat.CHANNEL_IN_MONO, 2)).append(" | ");
        r.append(record("MIC 48k stereo", MediaRecorder.AudioSource.MIC, 48000, AudioFormat.CHANNEL_IN_STEREO, 2)).append(" | ");
        r.append(record("VOICE_REC 16k mono", MediaRecorder.AudioSource.VOICE_RECOGNITION, 16000, AudioFormat.CHANNEL_IN_MONO, 2)).append(" | ");
        r.append(record("UNPROCESSED 16k mono", 9, 16000, AudioFormat.CHANNEL_IN_MONO, 2));
        return r.toString();
    }
}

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

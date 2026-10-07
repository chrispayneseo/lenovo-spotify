package com.chris.hello;

import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.util.Log;

/**
 * Sets where the Dell voice service lives, from adb's shell only (DUMP permission):
 *   adb shell am broadcast -n com.chris.hello/.VoiceReceiver --es url http://192.168.0.20:8765 --es token SECRET
 * Stored in the app's private storage, never in the source. "--es url ''" clears it.
 */
public class VoiceReceiver extends BroadcastReceiver {
    @Override public void onReceive(Context c, Intent i) {
        try {
            String url = i.getStringExtra("url"), token = i.getStringExtra("token");
            if (url == null || url.length() == 0) { DellVoice.saveConfig(c, "", ""); Log.i("ClockVoice", "voice service cleared"); return; }
            if (DellVoice.parseHost(url) == null) throw new IllegalArgumentException("url must be http://<home network IPv4>:<port>");
            if (token == null || token.length() < 16) throw new IllegalArgumentException("token must be 16+ characters");
            DellVoice.saveConfig(c, url, token);
            Log.i("ClockVoice", "voice service set");
        } catch (Exception e) { Log.w("ClockVoice", "bad voice broadcast: " + e); }
    }
}

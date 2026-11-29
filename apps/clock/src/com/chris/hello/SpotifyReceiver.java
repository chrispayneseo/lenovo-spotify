package com.chris.hello;

import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.util.Log;

import org.json.JSONObject;

import java.io.File;
import java.io.FileInputStream;
import java.io.InputStream;

/**
 * Hands the clock a new Spotify refresh token from adb's shell (the manifest requires the DUMP permission, which only the shell holds):
 *   adb push sptoken.json /data/local/tmp/sptoken.json && adb shell chmod 644 /data/local/tmp/sptoken.json
 *   adb shell am broadcast -n com.chris.hello/.SpotifyReceiver --es file /data/local/tmp/sptoken.json
 * The file holds {"refresh_token": "..."}. The token travels in a file so it is never on a command line, and it is only a candidate: Spotify
 * tries it on the next refresh and keeps the old token until it works (TokenSwap). Only the token's length is ever logged.
 */
public class SpotifyReceiver extends BroadcastReceiver {
    @Override public void onReceive(Context c, Intent i) {
        try {
            String path = i.getStringExtra("file");
            if (path == null || !path.startsWith("/data/local/tmp/") || path.contains("..")) throw new IllegalArgumentException("file must be under /data/local/tmp/");
            File f = new File(path);
            if (!f.isFile() || f.length() > 4096) throw new IllegalArgumentException("no such file or too big");
            byte[] b = new byte[(int) f.length()];
            InputStream in = new FileInputStream(f);
            int n = 0, r;
            while (n < b.length && (r = in.read(b, n, b.length - n)) > 0) n += r;
            in.close();
            String tok = new JSONObject(new String(b, 0, n, "UTF-8")).getString("refresh_token").trim();
            if (tok.length() < 20) throw new IllegalArgumentException("that does not look like a refresh token");
            Spotify.saveCandidate(c, tok);
            Log.i("ClockSpotify", "new refresh token received (" + tok.length() + " chars), it will be tried on the next refresh; remove the pushed file");
        } catch (Exception e) { Log.w("ClockSpotify", "bad token broadcast: " + e.getMessage()); }
    }
}

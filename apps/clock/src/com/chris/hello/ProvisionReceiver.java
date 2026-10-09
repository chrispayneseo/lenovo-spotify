package com.chris.hello;

import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.util.Log;

import org.json.JSONObject;

import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;

/**
 * Changes Wi-Fi, the Spotify login, the timezone or the lyrics switch from adb's shell only (DUMP permission), without a flash:
 *   adb shell am broadcast -n com.chris.hello/.ProvisionReceiver --es ssid MyWifi --es psk 'password'
 *   adb shell am broadcast -n com.chris.hello/.ProvisionReceiver --es refresh_token <token> [--es client_id <id>]
 *   adb shell am broadcast -n com.chris.hello/.ProvisionReceiver --es timezone Europe/London --es lyrics off
 * The values are validated (ConfigPatch), written to the app's private config.json and applied at once. Nothing secret is logged.
 */
public class ProvisionReceiver extends BroadcastReceiver {
    private static final String TAG = "ClockProvision";

    @Override public void onReceive(Context c, Intent i) {
        try {
            File f = new File(c.getFilesDir(), "config.json");
            JSONObject cfg = new JSONObject();
            if (f.exists()) {
                java.io.ByteArrayOutputStream o = new java.io.ByteArrayOutputStream();
                FileInputStream in = new FileInputStream(f);
                byte[] b = new byte[4096]; int n;
                while ((n = in.read(b)) > 0) o.write(b, 0, n);
                in.close();
                cfg = new JSONObject(o.toString("UTF-8"));
            }
            ConfigPatch.apply(cfg, i.getStringExtra("ssid"), i.getStringExtra("psk"), i.getStringExtra("hidden"),
                    i.getStringExtra("client_id"), i.getStringExtra("refresh_token"), i.getStringExtra("timezone"), i.getStringExtra("lyrics"));
            File tmp = new File(c.getFilesDir(), "config.json.tmp");
            FileOutputStream out = new FileOutputStream(tmp);
            out.write(cfg.toString().getBytes("UTF-8"));
            out.getFD().sync();
            out.close();
            if (!tmp.renameTo(f)) throw new java.io.IOException("could not replace config.json");
            Log.i(TAG, "config updated");
            MainActivity.reconfigure();
        } catch (Exception e) { Log.w(TAG, "rejected: " + e.getMessage()); }
    }
}

package com.chris.hello;

import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.util.Log;

/**
 * Turns the wake word on or off from adb's shell only (DUMP permission):
 *   adb shell am broadcast -n com.chris.hello/.WakeReceiver --ez on true
 */
public class WakeReceiver extends BroadcastReceiver {
    @Override public void onReceive(Context c, Intent i) {
        boolean on = i.getBooleanExtra("on", false);
        Log.i("ClockWake", "adb: wake word " + (on ? "on" : "off"));
        MainActivity.setWake(c, on);
    }
}

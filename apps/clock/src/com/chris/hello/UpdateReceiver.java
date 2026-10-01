package com.chris.hello;

import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.util.Log;

/**
 * After a self-update installs, Android kills the old app and does not always relaunch the HOME app (the clock was left on the
 * boot animation until a power cycle). The system delivers MY_PACKAGE_REPLACED to the NEW version, which starts the UI.
 */
public class UpdateReceiver extends BroadcastReceiver {
    @Override public void onReceive(Context c, Intent i) {
        Log.i("ClockUpdater", "package replaced: starting the UI");
        try {
            Intent start = new Intent(c, MainActivity.class);
            start.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
            c.startActivity(start);
        } catch (Exception e) { Log.w("ClockUpdater", "relaunch failed: " + e); }
    }
}

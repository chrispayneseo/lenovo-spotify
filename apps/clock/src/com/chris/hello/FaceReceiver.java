package com.chris.hello;

import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.util.Log;

/**
 * Sets the clock face and the night colour from a shell (the manifest requires the DUMP permission, which only adb's shell holds):
 *   adb shell am broadcast -n com.chris.hello/.FaceReceiver --es face ring --es night amber
 * Either extra may be left out. face: flip | light | ring. night: white | amber.
 */
public class FaceReceiver extends BroadcastReceiver {
    @Override public void onReceive(Context c, Intent i) {
        SharedPreferences.Editor e = c.getApplicationContext().getSharedPreferences("face", Context.MODE_PRIVATE).edit();
        String f = i.getStringExtra("face"), n = i.getStringExtra("night");
        if ("flip".equals(f) || "light".equals(f) || "ring".equals(f)) e.putString("face", f); else if (f != null) Log.w("ClockFace", "unknown face " + f);
        if ("white".equals(n) || "amber".equals(n)) e.putString("night", n); else if (n != null) Log.w("ClockFace", "unknown night colour " + n);
        e.apply();
        MainActivity.pokeFace();
        Log.i("ClockFace", "face settings changed");
    }
}

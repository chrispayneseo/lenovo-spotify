package com.chris.hello;

import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.util.Log;

/**
 * Sets the weather location from a shell (the manifest requires the DUMP permission, which only adb's shell holds):
 *   adb shell am broadcast -n com.chris.hello/.WeatherReceiver --es lat 50.99 --es lon -1.50 --es name Home
 * Coordinates are kept to 2 decimals (about a kilometre) and are never stored in the source.
 */
public class WeatherReceiver extends BroadcastReceiver {
    @Override public void onReceive(Context c, Intent i) {
        try {
            String lat = i.getStringExtra("lat"), lon = i.getStringExtra("lon"), name = i.getStringExtra("name");
            double la = Double.parseDouble(lat), lo = Double.parseDouble(lon);
            if (la < -90 || la > 90 || lo < -180 || lo > 180) throw new NumberFormatException("out of range");
            Weather.saveLocation(c, String.format(java.util.Locale.US, "%.2f", la), String.format(java.util.Locale.US, "%.2f", lo),
                    name == null ? "" : name.length() > 40 ? name.substring(0, 40) : name);
            Weather.poke();
            Log.i("ClockWeather", "location set");
        } catch (Exception e) { Log.w("ClockWeather", "bad location broadcast: " + e); }
    }
}

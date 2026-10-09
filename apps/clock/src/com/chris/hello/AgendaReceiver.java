package com.chris.hello;

import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.util.Log;

/**
 * Sets the calendars of the Agenda page from a shell (the manifest requires the DUMP permission, which only adb's shell holds). See Agenda for the
 * commands. The private addresses are never logged and never stored in the source.
 */
public class AgendaReceiver extends BroadcastReceiver {
    @Override public void onReceive(Context c, Intent i) {
        try {
            if (i.hasExtra("clear")) Agenda.clear(c);
            else if (i.hasExtra("remove")) Agenda.remove(c, i.getStringExtra("name"));
            else Agenda.save(c, i.getStringExtra("name"), i.getStringExtra("url"), i.getStringExtra("colour"), i.getBooleanExtra("hide", false));
            Agenda.poke();
            Log.i("ClockAgenda", "calendars updated");
        } catch (Exception e) { Log.w("ClockAgenda", "bad calendar broadcast: " + e.getMessage()); }
    }
}

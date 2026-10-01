package com.chris.updater;

import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;

/** Requests from the clock app (protected by the signature permission com.chris.updater.CONTROL). */
public class ControlReceiver extends BroadcastReceiver {
    @Override public void onReceive(final Context c, Intent i) {
        String a = i.getAction();
        if ("com.chris.updater.STATUS".equals(a)) { UpdateWork.publish(c); return; }
        if ("com.chris.updater.HEALTHY".equals(a)) {
            int vc = i.getIntExtra("vc", -1);
            if (vc > UpdateWork.p(c).getInt("good_vc", 0)) UpdateWork.p(c).edit().putInt("good_vc", vc).commit();
            return;
        }
        if ("com.chris.updater.ROLLBACK".equals(a)) {
            final int vc = i.getIntExtra("vc", -1);
            if (vc > 0 && vc == UpdateWork.clockVersion(c)) {
                final PendingResult pr = goAsync();
                new Thread(new Runnable() { @Override public void run() {
                    try { UpdateWork.rollback(c, vc, "the clock app asked (v" + vc + " would not start)"); } finally { pr.finish(); }
                } }).start();
            }
            return;
        }
        if ("com.chris.updater.CHECK".equals(a)) {
            final PendingResult pr = goAsync();
            new Thread(new Runnable() { @Override public void run() {
                try { UpdateWork.check(c); } finally { pr.finish(); }
            } }).start();
        }
    }
}

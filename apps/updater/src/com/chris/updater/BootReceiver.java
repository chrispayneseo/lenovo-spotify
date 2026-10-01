package com.chris.updater;

import android.app.job.JobInfo;
import android.app.job.JobScheduler;
import android.content.BroadcastReceiver;
import android.content.ComponentName;
import android.content.Context;
import android.content.Intent;
import android.util.Log;

/** At boot: one check after 2 minutes (Wi-Fi needs a moment) and then one every 6 hours (persisted jobs). */
public class BootReceiver extends BroadcastReceiver {
    @Override public void onReceive(Context c, Intent i) {
        try {
            JobScheduler js = (JobScheduler) c.getSystemService(Context.JOB_SCHEDULER_SERVICE);
            ComponentName cn = new ComponentName(c, UpdateJob.class);
            js.schedule(new JobInfo.Builder(1, cn).setPeriodic(6L * 3600 * 1000).setPersisted(true)
                    .setRequiredNetworkType(JobInfo.NETWORK_TYPE_ANY).build());
            js.schedule(new JobInfo.Builder(2, cn).setMinimumLatency(120 * 1000).setOverrideDeadline(10 * 60 * 1000)
                    .setRequiredNetworkType(JobInfo.NETWORK_TYPE_ANY).build());
            Log.i(UpdateWork.TAG, "jobs scheduled (" + i.getAction() + ")");
        } catch (Throwable e) { Log.w(UpdateWork.TAG, "schedule: " + e); }
    }
}

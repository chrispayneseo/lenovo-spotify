package com.chris.updater;

import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.content.pm.PackageInstaller;

public class InstallResultReceiver extends BroadcastReceiver {
    @Override public void onReceive(Context c, Intent i) {
        int st = i.getIntExtra(PackageInstaller.EXTRA_STATUS, -999);
        String msg = i.getStringExtra(PackageInstaller.EXTRA_STATUS_MESSAGE);
        String s;
        if (st == PackageInstaller.STATUS_PENDING_USER_ACTION) s = "install needs user confirmation (the updater is NOT privileged)";
        else if (st == PackageInstaller.STATUS_SUCCESS) s = "installed (v" + UpdateWork.clockVersion(c) + ")";
        else s = "install failed " + st + " " + msg;
        UpdateWork.setStatus(c, s);
    }
}

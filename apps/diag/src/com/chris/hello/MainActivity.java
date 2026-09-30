package com.chris.hello;

import android.app.Activity;
import android.app.ActivityManager;
import android.content.Context;
import android.content.pm.PackageInfo;
import android.content.pm.PackageManager;
import android.graphics.Color;
import android.graphics.Typeface;
import android.hardware.Sensor;
import android.hardware.SensorEvent;
import android.hardware.SensorEventListener;
import android.hardware.SensorManager;
import android.net.ConnectivityManager;
import android.net.NetworkInfo;
import android.net.wifi.WifiManager;
import android.os.Build;
import android.os.Bundle;
import android.os.Handler;
import android.os.SystemClock;
import android.provider.Settings;
import android.util.DisplayMetrics;
import android.view.Gravity;
import android.view.MotionEvent;
import android.view.View;
import android.view.Window;
import android.view.WindowManager;
import android.webkit.WebView;
import android.widget.Button;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;

import java.lang.reflect.Method;
import java.text.SimpleDateFormat;
import java.util.Date;
import java.util.List;
import java.util.Locale;

/** Hello Clock 2.0-diag: shows what Android reports on this clock (sensors, light, props, WebView, updater, network). */
public class MainActivity extends Activity implements SensorEventListener {
    private final Handler handler = new Handler();
    private final SimpleDateFormat fmt = new SimpleDateFormat("HH:mm:ss", Locale.UK);
    private TextView clock, live, report;
    private SensorManager sm;
    private Sensor light;
    private float lux = -1, luxMin = Float.MAX_VALUE, luxMax = -1;
    private int touches = 0;
    private String lastTouch = "none";

    private final Runnable tick = new Runnable() {
        @Override public void run() {
            clock.setText(fmt.format(new Date()));
            long up = SystemClock.elapsedRealtime() / 1000;
            live.setText("uptime " + (up / 60) + "m " + (up % 60) + "s | light " + (light == null ? "NO SENSOR"
                    : (lux < 0 ? "waiting" : lux + " lux (min " + luxMin + ", max " + luxMax + ")"))
                    + " | touches " + touches + " last " + lastTouch);
            handler.postDelayed(this, 1000);
        }
    };

    @Override protected void onCreate(Bundle b) {
        super.onCreate(b);
        requestWindowFeature(Window.FEATURE_NO_TITLE);
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON | WindowManager.LayoutParams.FLAG_FULLSCREEN);
        sm = (SensorManager) getSystemService(Context.SENSOR_SERVICE);
        light = sm.getDefaultSensor(Sensor.TYPE_LIGHT);

        LinearLayout root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        root.setBackgroundColor(Color.rgb(20, 90, 160));

        LinearLayout top = new LinearLayout(this);
        top.setOrientation(LinearLayout.HORIZONTAL);
        top.setGravity(Gravity.CENTER_VERTICAL);
        clock = new TextView(this);
        clock.setTextColor(Color.YELLOW);
        clock.setTextSize(40);
        clock.setPadding(16, 0, 24, 0);
        top.addView(clock);
        top.addView(button("Dim", new View.OnClickListener() { @Override public void onClick(View v) { setBrightness(0.02f); } }));
        top.addView(button("Bright", new View.OnClickListener() { @Override public void onClick(View v) { setBrightness(1.0f); } }));
        top.addView(button("Auto", new View.OnClickListener() { @Override public void onClick(View v) { setBrightness(WindowManager.LayoutParams.BRIGHTNESS_OVERRIDE_NONE); } }));
        top.addView(button("Refresh", new View.OnClickListener() { @Override public void onClick(View v) { report.setText(buildReport()); } }));
        root.addView(top);

        live = new TextView(this);
        live.setTextColor(Color.WHITE);
        live.setTextSize(13);
        live.setTypeface(Typeface.MONOSPACE);
        live.setPadding(16, 4, 16, 4);
        root.addView(live);

        ScrollView sv = new ScrollView(this);
        report = new TextView(this);
        report.setTextColor(Color.WHITE);
        report.setTextSize(11);
        report.setTypeface(Typeface.MONOSPACE);
        report.setPadding(16, 4, 16, 16);
        sv.addView(report);
        root.addView(sv, new LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, 0, 1f));
        setContentView(root);
        report.setText(buildReport());
    }

    private Button button(String text, View.OnClickListener l) {
        Button bt = new Button(this);
        bt.setText(text);
        bt.setTextSize(14);
        bt.setOnClickListener(l);
        return bt;
    }

    private void setBrightness(float v) {
        WindowManager.LayoutParams lp = getWindow().getAttributes();
        lp.screenBrightness = v;
        getWindow().setAttributes(lp);
    }

    @Override protected void onResume() {
        super.onResume();
        getWindow().getDecorView().setSystemUiVisibility(View.SYSTEM_UI_FLAG_FULLSCREEN
                | View.SYSTEM_UI_FLAG_HIDE_NAVIGATION | View.SYSTEM_UI_FLAG_IMMERSIVE_STICKY);
        if (light != null) sm.registerListener(this, light, SensorManager.SENSOR_DELAY_NORMAL);
        handler.post(tick);
    }

    @Override protected void onPause() {
        handler.removeCallbacks(tick);
        if (light != null) sm.unregisterListener(this);
        super.onPause();
    }

    @Override public void onSensorChanged(SensorEvent e) {
        lux = e.values[0];
        if (lux < luxMin) luxMin = lux;
        if (lux > luxMax) luxMax = lux;
    }

    @Override public void onAccuracyChanged(Sensor s, int a) { }

    @Override public boolean dispatchTouchEvent(MotionEvent ev) {
        if (ev.getAction() == MotionEvent.ACTION_DOWN) {
            touches++;
            lastTouch = (int) ev.getX() + "," + (int) ev.getY();
        }
        return super.dispatchTouchEvent(ev);
    }

    // ---- report -------------------------------------------------------------------------------
    private static String prop(String k) {
        try {
            Class<?> c = Class.forName("android.os.SystemProperties");
            Method m = c.getMethod("get", String.class, String.class);
            return (String) m.invoke(null, k, "<unset>");
        } catch (Throwable t) {
            return "err:" + t.getClass().getSimpleName();
        }
    }

    private String buildReport() {
        StringBuilder sb = new StringBuilder();
        sb.append("== BUILD\n").append(Build.FINGERPRINT).append("\nsdk ").append(Build.VERSION.SDK_INT)
          .append("  device ").append(Build.DEVICE).append("  model ").append(Build.MODEL).append("\n");

        sb.append("\n== PROPS\n");
        String[] keys = {"ro.boot.verifiedbootstate", "ro.boot.veritymode", "ro.boot.vbmeta.device_state",
                "ro.boot.slot_suffix", "ro.boot.flash.locked", "ro.update.default_channel", "ro.debuggable",
                "ro.secure", "ro.adb.secure", "sys.usb.config", "sys.usb.state", "persist.sys.usb.config",
                "service.adb.tcp.port", "persist.adb.tcp.port", "init.svc.adbd", "init.svc.update_engine",
                "sys.boot_completed", "ro.boot.wificountrycode", "ro.sf.lcd_density"};
        for (String k : keys) sb.append(k).append(" = ").append(prop(k)).append("\n");

        sb.append("\n== SENSORS\n");
        try {
            List<Sensor> all = sm.getSensorList(Sensor.TYPE_ALL);
            sb.append(all.size()).append(" sensor(s) reported; default light sensor: ")
              .append(light == null ? "NONE" : light.getName()).append("\n");
            for (Sensor s : all) {
                sb.append("- ").append(s.getName()).append(" | type ").append(s.getType()).append(" (").append(s.getStringType())
                  .append(") | ").append(s.getVendor()).append(" | max ").append(s.getMaximumRange()).append("\n");
            }
        } catch (Throwable t) { sb.append("error ").append(t).append("\n"); }

        sb.append("\n== DISPLAY\n");
        try {
            DisplayMetrics dm = new DisplayMetrics();
            getWindowManager().getDefaultDisplay().getRealMetrics(dm);
            sb.append(dm.widthPixels).append("x").append(dm.heightPixels).append(" density ").append(dm.densityDpi)
              .append(" refresh ").append(getWindowManager().getDefaultDisplay().getRefreshRate()).append("\n");
            sb.append("system brightness setting = ").append(Settings.System.getInt(getContentResolver(), Settings.System.SCREEN_BRIGHTNESS, -1))
              .append(" mode = ").append(Settings.System.getInt(getContentResolver(), Settings.System.SCREEN_BRIGHTNESS_MODE, -1)).append("\n");
        } catch (Throwable t) { sb.append("error ").append(t).append("\n"); }

        sb.append("\n== MEMORY\n");
        try {
            ActivityManager am = (ActivityManager) getSystemService(Context.ACTIVITY_SERVICE);
            ActivityManager.MemoryInfo mi = new ActivityManager.MemoryInfo();
            am.getMemoryInfo(mi);
            sb.append("total ").append(mi.totalMem / 1048576).append(" MB, available ").append(mi.availMem / 1048576)
              .append(" MB, low-mem threshold ").append(mi.threshold / 1048576).append(" MB, memoryClass ")
              .append(am.getMemoryClass()).append(" MB\n");
        } catch (Throwable t) { sb.append("error ").append(t).append("\n"); }

        sb.append("\n== WEBVIEW\n");
        try {
            Method m = WebView.class.getMethod("getCurrentWebViewPackage");
            Object pi = m.invoke(null);
            sb.append(pi == null ? "no current webview package" : ((PackageInfo) pi).packageName + " " + ((PackageInfo) pi).versionName).append("\n");
        } catch (Throwable t) { sb.append("lookup failed: ").append(t.getClass().getSimpleName()).append("\n"); }

        sb.append("\n== NETWORK\n");
        try {
            WifiManager wm = (WifiManager) getApplicationContext().getSystemService(Context.WIFI_SERVICE);
            sb.append("wifi state ").append(wm == null ? "n/a" : String.valueOf(wm.getWifiState())).append(" (3=enabled)\n");
            ConnectivityManager cm = (ConnectivityManager) getSystemService(Context.CONNECTIVITY_SERVICE);
            NetworkInfo ni = cm.getActiveNetworkInfo();
            sb.append("active network: ").append(ni == null ? "none" : ni.getTypeName() + " " + ni.getState()).append("\n");
        } catch (Throwable t) { sb.append("error ").append(t).append("\n"); }

        sb.append("\n== PACKAGES (update/checkin/gms/things/assistant/iot/setup)\n");
        try {
            PackageManager pm = getPackageManager();
            List<PackageInfo> pkgs = pm.getInstalledPackages(0);
            for (PackageInfo p : pkgs) {
                String n = p.packageName.toLowerCase(Locale.US);
                if (n.contains("update") || n.contains("checkin") || n.contains("gms") || n.contains("things")
                        || n.contains("assistant") || n.contains("iot") || n.contains("setup") || n.contains("chris")) {
                    sb.append(p.packageName).append(" v").append(p.versionName).append(p.applicationInfo.enabled ? "" : " [DISABLED]").append("\n");
                }
            }
        } catch (Throwable t) { sb.append("error ").append(t).append("\n"); }
        return sb.toString();
    }
}

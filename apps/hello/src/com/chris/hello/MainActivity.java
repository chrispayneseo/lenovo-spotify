package com.chris.hello;

import android.app.Activity;
import android.graphics.Color;
import android.os.Bundle;
import android.os.Handler;
import android.os.SystemClock;
import android.view.Gravity;
import android.view.View;
import android.view.Window;
import android.view.WindowManager;
import android.widget.LinearLayout;
import android.widget.TextView;

import java.text.SimpleDateFormat;
import java.util.Date;
import java.util.Locale;

/** Hello-world full-screen test: a big clock so it is obvious the app is alive. */
public class MainActivity extends Activity {
    private final Handler handler = new Handler();
    private TextView clock;
    private TextView status;
    private final SimpleDateFormat fmt = new SimpleDateFormat("HH:mm:ss", Locale.UK);

    private final Runnable tick = new Runnable() {
        @Override
        public void run() {
            clock.setText(fmt.format(new Date()));
            long up = SystemClock.elapsedRealtime() / 1000;
            status.setText("uptime " + (up / 60) + "m " + (up % 60) + "s   |   com.chris.hello 1.0");
            handler.postDelayed(this, 1000);
        }
    };

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        requestWindowFeature(Window.FEATURE_NO_TITLE);
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON
                | WindowManager.LayoutParams.FLAG_FULLSCREEN);

        LinearLayout root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        root.setGravity(Gravity.CENTER);
        root.setBackgroundColor(Color.rgb(20, 90, 160));

        TextView title = new TextView(this);
        title.setText("HELLO CLOCK");
        title.setTextColor(Color.WHITE);
        title.setTextSize(48);
        title.setGravity(Gravity.CENTER);

        clock = new TextView(this);
        clock.setTextColor(Color.YELLOW);
        clock.setTextSize(96);
        clock.setGravity(Gravity.CENTER);

        status = new TextView(this);
        status.setTextColor(Color.WHITE);
        status.setTextSize(20);
        status.setGravity(Gravity.CENTER);

        root.addView(title);
        root.addView(clock);
        root.addView(status);
        setContentView(root);
    }

    @Override
    protected void onResume() {
        super.onResume();
        getWindow().getDecorView().setSystemUiVisibility(
                View.SYSTEM_UI_FLAG_FULLSCREEN
                        | View.SYSTEM_UI_FLAG_HIDE_NAVIGATION
                        | View.SYSTEM_UI_FLAG_IMMERSIVE_STICKY);
        handler.post(tick);
    }

    @Override
    protected void onPause() {
        handler.removeCallbacks(tick);
        super.onPause();
    }
}

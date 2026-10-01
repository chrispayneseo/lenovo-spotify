package com.chris.hello;

import android.app.Activity;
import android.content.Context;
import android.graphics.Color;
import android.net.ConnectivityManager;
import android.net.NetworkInfo;
import android.net.wifi.WifiConfiguration;
import android.net.wifi.WifiManager;
import android.content.BroadcastReceiver;
import android.content.Intent;
import android.content.IntentFilter;
import android.net.wifi.SupplicantState;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.util.Log;
import android.view.KeyEvent;
import android.view.View;
import android.view.WindowManager;
import android.webkit.JavascriptInterface;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.InputStream;
import java.util.List;
import java.util.concurrent.Executors;
import java.util.concurrent.ScheduledExecutorService;
import java.util.concurrent.TimeUnit;

/**
 * Full-screen WebView shell for the Lenovo Smart Clock. The UI is assets/index.html (apps/clock-ui);
 * this class joins Wi-Fi, polls Spotify and pushes state into the page. See apps/clock/README.md.
 */
public class MainActivity extends Activity {
    private static final String TAG = "ClockDisplay";

    private WebView web;
    private JSONObject config = new JSONObject();
    private Spotify spotify;
    private final ScheduledExecutorService net = Executors.newSingleThreadScheduledExecutor();    // polling + commands, serial
    private final ScheduledExecutorService extras = Executors.newSingleThreadScheduledExecutor(); // covers + lyrics
    private volatile boolean active;
    private volatile boolean playing;
    private volatile String lastId = "";
    private volatile String deviceId = "";
    private volatile boolean pageReady;
    private long lastWifiCheck;
    private int failures;
    private volatile String spStatus = "starting";
    private volatile String wifiNote = "no attempt yet";    // what ensureWifi() last did / what the supplicant last reported
    private volatile String supState = "-";
    private int wifiAttempts;
    private int ourNetId = -1;
    private double nightBrightness = 0.12;
    private volatile long lastBeat = System.currentTimeMillis();   // page heartbeat (JS calls Android.beat() every 5 s)
    private long webCreatedAt = System.currentTimeMillis();
    private long offlineSince = -1;
    private final Handler ui = new Handler(Looper.getMainLooper());

    @Override
    protected void onCreate(Bundle b) {
        super.onCreate(b);
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON | WindowManager.LayoutParams.FLAG_FULLSCREEN);
        loadConfig();
        IntentFilter f = new IntentFilter();
        f.addAction(WifiManager.SUPPLICANT_STATE_CHANGED_ACTION);
        registerReceiver(new BroadcastReceiver() {
            @Override public void onReceive(Context c, Intent i) {
                SupplicantState st = i.getParcelableExtra(WifiManager.EXTRA_NEW_STATE);
                int err = i.getIntExtra(WifiManager.EXTRA_SUPPLICANT_ERROR, 0);
                supState = String.valueOf(st) + (err != 0 ? " err" + err : "");     // err1 = authentication failed (wrong password)
            }
        }, f);
        nightBrightness = config.optDouble("nightBrightness", 0.12);

        createWebView();

        JSONObject sp = config.optJSONObject("spotify");
        if (sp != null) spotify = new Spotify(this, sp.optString("client_id"), sp.optString("refresh_token"));
        hideSystemUi();
    }

    private void createWebView() {
        pageReady = false; lastBeat = System.currentTimeMillis(); webCreatedAt = lastBeat; lastId = "";
        web = new WebView(this);
        web.setBackgroundColor(Color.BLACK);
        web.setOverScrollMode(View.OVER_SCROLL_NEVER);
        web.setVerticalScrollBarEnabled(false);
        web.setHorizontalScrollBarEnabled(false);
        WebSettings ws = web.getSettings();
        ws.setJavaScriptEnabled(true);
        ws.setDomStorageEnabled(true);
        ws.setUseWideViewPort(true);          // honour the page's <meta viewport width=800> (else it lays out at 533 CSS px)
        ws.setLoadWithOverviewMode(true);
        ws.setSupportZoom(false);
        ws.setBuiltInZoomControls(false);
        ws.setAllowFileAccess(true);
        ws.setMediaPlaybackRequiresUserGesture(false);
        web.addJavascriptInterface(new Bridge(), "Android");
        web.setWebViewClient(new WebViewClient() {
            @Override public void onPageFinished(WebView v, String url) { pageReady = true; }
        });
        setContentView(web);
        web.loadUrl("file:///android_asset/index.html");
    }

    /** If the page stops sending heartbeats (renderer crashed or hung, or the load failed) rebuild the WebView. */
    private final Runnable watchdog = new Runnable() {
        @Override public void run() {
            long now = System.currentTimeMillis();
            boolean stale = pageReady ? now - lastBeat > 40000 : now - webCreatedAt > 60000;
            if (stale) {
                Log.w(TAG, "watchdog: page unresponsive, recreating WebView");
                try { if (web != null) { web.removeAllViews(); web.destroy(); } } catch (Exception e) { Log.w(TAG, "destroy: " + e); }
                createWebView();
                hideSystemUi();
            }
            ui.postDelayed(this, 10000);
        }
    };

    private void loadConfig() {
        try {
            InputStream in = getAssets().open("config.json");
            byte[] buf = new byte[in.available()]; in.read(buf); in.close();
            config = new JSONObject(new String(buf, "UTF-8"));
        } catch (Exception e) { Log.w(TAG, "no config.json: " + e); }
    }

    private void hideSystemUi() {
        getWindow().getDecorView().setSystemUiVisibility(View.SYSTEM_UI_FLAG_LAYOUT_STABLE | View.SYSTEM_UI_FLAG_LAYOUT_HIDE_NAVIGATION
                | View.SYSTEM_UI_FLAG_LAYOUT_FULLSCREEN | View.SYSTEM_UI_FLAG_HIDE_NAVIGATION | View.SYSTEM_UI_FLAG_FULLSCREEN
                | View.SYSTEM_UI_FLAG_IMMERSIVE_STICKY);
    }

    @Override public void onWindowFocusChanged(boolean f) { super.onWindowFocusChanged(f); if (f) hideSystemUi(); }

    @Override public boolean onKeyDown(int code, KeyEvent e) {
        // keep volume/back/home behaviour out of the way of the UI; the clock has Vol+/Vol- hardware keys only
        if (code == KeyEvent.KEYCODE_BACK) return true;
        return super.onKeyDown(code, e);
    }

    @Override protected void onStart() { super.onStart(); ui.removeCallbacks(watchdog); ui.postDelayed(watchdog, 15000); active = true; gen++; net.execute(newLoop(gen)); }
    @Override protected void onStop() { active = false; ui.removeCallbacks(watchdog); super.onStop(); }
    @Override protected void onDestroy() { active = false; super.onDestroy(); }

    // ------------------------------------------------------------------ polling

    private volatile int gen;
    private Runnable newLoop(final int g) { return new Runnable() {
        @Override public void run() {
            if (!active || g != gen) return;
            long delay = 8000;
            try {
                ensureWifi();
                if (spotify != null && spotify.configured() && online()) {
                    JSONObject st = spotify.playerState();
                    failures = 0; spStatus = st == null ? "ok, nothing playing" : "ok";
                    push(st);
                    delay = playing ? 3000 : 8000;
                } else {
                    delay = 6000;
                    spStatus = spotify == null || !spotify.configured() ? "no token in config" : "waiting for network";
                }
            } catch (Exception e) {
                failures++; spStatus = "error: " + e.getMessage();
                Log.w(TAG, "poll: " + e);
                delay = Math.min(60000, 5000L * failures);
            }
            pushStatus();
            if (active && g == gen) net.schedule(this, delay, TimeUnit.MILLISECONDS);
        }
    }; }

    private void pollSoon(long ms) { net.schedule(new Runnable() { @Override public void run() {
        try { if (spotify != null && spotify.configured() && online()) push(spotify.playerState()); } catch (Exception e) { Log.w(TAG, "poll: " + e); }
    } }, ms, TimeUnit.MILLISECONDS); }

    private void push(final JSONObject st) throws Exception {
        if (st == null) {
            playing = false; lastId = "";
            js("window.__state({idle:true})");
            return;
        }
        playing = st.optBoolean("playing");
        deviceId = st.optString("deviceId", deviceId);
        final String id = st.optString("id");
        final boolean fresh = !id.equals(lastId);
        final String artUrl = st.optString("artUrl", "");
        st.remove("artUrl");
        js("window.__state(" + st.toString() + ")");
        if (fresh) {
            lastId = id;
            final String title = st.optString("title"), artist = st.optString("artist"), album = st.optString("album");
            final double dur = st.optDouble("duration", 0);
            final String jid = JSONObject.quote(id);
            if (artUrl.length() > 0) extras.execute(new Runnable() { @Override public void run() {
                try { js("window.__art(" + jid + "," + JSONObject.quote(Spotify.coverDataUrl(artUrl)) + ")"); }
                catch (Exception e) { Log.w(TAG, "cover: " + e); }
            } });
            extras.execute(new Runnable() { @Override public void run() {
                JSONArray lines = Spotify.lyrics(id, title, artist, album, dur);
                if (lines == null) { try { Thread.sleep(5000); } catch (InterruptedException e) { return; } lines = Spotify.lyrics(id, title, artist, album, dur); }
                if (lines != null) js("window.__lyrics(" + jid + "," + lines.toString() + ")");
            } });
        }
    }

    private void pushStatus() {
        boolean on = online(), now2 = true;
        long t0 = System.currentTimeMillis();
        if (on) offlineSince = -1; else if (offlineSince < 0) offlineSince = t0;
        // only worry the user when something has been wrong for a while
        boolean problem = (!on && offlineSince > 0 && t0 - offlineSince > 120000) || failures >= 3;
        String t = "wifi " + (on ? "online" : "offline") + " [" + supState + "] " + wifiNote + " | spotify " + spStatus;
        if (t.length() > 220) t = t.substring(0, 220);
        js("window.__status&&window.__status(" + JSONObject.quote(t) + "," + problem + ")");
    }

    private void js(final String code) {
        runOnUiThread(new Runnable() { @Override public void run() {
            if (web != null && pageReady) web.evaluateJavascript(code, null);
        } });
    }

    // ------------------------------------------------------------------ network

    private boolean online() {
        try {
            NetworkInfo ni = ((ConnectivityManager) getSystemService(Context.CONNECTIVITY_SERVICE)).getActiveNetworkInfo();
            return ni != null && ni.isConnected();
        } catch (Exception e) { return false; }
    }

    /** Join the configured Wi-Fi (config.json "wifi": {ssid, psk, hidden}); re-checked about every 30 s while offline. */
    private void ensureWifi() {
        JSONObject w = config.optJSONObject("wifi");
        if (w == null) { wifiNote = "no wifi in config"; return; }
        if (online()) return;
        long t = System.currentTimeMillis();
        if (t - lastWifiCheck < 30000) return;
        lastWifiCheck = t;
        wifiAttempts++;
        try {
            WifiManager wm = (WifiManager) getApplicationContext().getSystemService(Context.WIFI_SERVICE);
            boolean wasOn = wm.isWifiEnabled();
            if (!wasOn) wm.setWifiEnabled(true);
            String ssid = w.optString("ssid"), psk = w.optString("psk");
            String quoted = "\"" + ssid + "\"";
            int existing = -1, n = 0;
            List<WifiConfiguration> cfgs = wm.getConfiguredNetworks();
            if (cfgs != null) { n = cfgs.size(); for (WifiConfiguration c : cfgs) if (quoted.equals(c.SSID)) { existing = c.networkId; break; } }
            String how = "reuse";
            if (wifiAttempts == 1 || existing < 0) {      // first attempt: replace any stale entry so a changed password takes effect
                if (existing >= 0) wm.removeNetwork(existing);
                WifiConfiguration c = new WifiConfiguration();
                c.SSID = quoted;
                c.hiddenSSID = w.optBoolean("hidden", false);
                if (psk.length() > 0) { c.preSharedKey = "\"" + psk + "\""; c.allowedKeyManagement.set(WifiConfiguration.KeyMgmt.WPA_PSK); }
                else c.allowedKeyManagement.set(WifiConfiguration.KeyMgmt.NONE);
                ourNetId = wm.addNetwork(c);
                how = "add";
            } else ourNetId = existing;
            boolean en = ourNetId >= 0 && wm.enableNetwork(ourNetId, true);
            boolean rc = ourNetId >= 0 && wm.reconnect();
            wifiNote = "try" + wifiAttempts + " radio=" + (wasOn ? "on" : "turned-on") + " cfgs=" + n + " " + how + "=" + ourNetId + " enable=" + en + " reconnect=" + rc;
            Log.i(TAG, "wifi: " + wifiNote);
        } catch (Exception e) { wifiNote = "try" + wifiAttempts + " EXC " + e; Log.w(TAG, "wifi: " + e); }
    }

    // ------------------------------------------------------------------ bridge to the page

    private final class Bridge {
        @JavascriptInterface public boolean isNative() { return true; }

        @JavascriptInterface public String tz() { return config.optString("timezone", ""); }

        /** Night: fixed low window brightness (config nightBrightness, 0 = leave on auto). Day: platform auto-brightness. */
        @JavascriptInterface public void setNight(final boolean night) {
            runOnUiThread(new Runnable() { @Override public void run() {
                WindowManager.LayoutParams lp = getWindow().getAttributes();
                lp.screenBrightness = (night && nightBrightness > 0) ? (float) nightBrightness : WindowManager.LayoutParams.BRIGHTNESS_OVERRIDE_NONE;
                getWindow().setAttributes(lp);
            } });
        }

        @JavascriptInterface public void beat() { lastBeat = System.currentTimeMillis(); }
        @JavascriptInterface public void seek(int ms) { command("seek", String.valueOf(Math.max(0, ms)), true); }

        @JavascriptInterface public void cmd(final String c) { command(c, null, false); }
        @JavascriptInterface public void volume(int v) { command("volume", String.valueOf(Math.max(0, Math.min(100, v))), true); }
        @JavascriptInterface public void transfer(String id) { command("transfer", id, false); }

        @JavascriptInterface public void refreshDevices() {
            net.execute(new Runnable() { @Override public void run() {
                try { if (spotify != null) js("window.__devices(" + spotify.devices().toString() + ")"); }
                catch (Exception e) { Log.w(TAG, "devices: " + e); }
            } });
        }
    }

    private void command(final String c, final String arg, final boolean quiet) {
        net.execute(new Runnable() { @Override public void run() {
            try {
                if (spotify == null) return;
                int code = spotify.command(c, arg, "transfer".equals(c) ? null : deviceId);
                Log.i(TAG, "cmd " + c + " -> HTTP " + code);
            } catch (Exception e) { Log.w(TAG, "cmd " + c + ": " + e); }
            if (!quiet) pollSoon(600);
        } });
    }
}

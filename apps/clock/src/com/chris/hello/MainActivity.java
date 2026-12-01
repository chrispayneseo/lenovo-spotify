package com.chris.hello;

import android.app.Activity;
import android.content.Context;
import android.graphics.Color;
import android.net.ConnectivityManager;
import android.net.NetworkInfo;
import android.net.wifi.WifiConfiguration;
import android.net.wifi.WifiInfo;
import android.net.wifi.WifiManager;
import android.content.BroadcastReceiver;
import android.content.Intent;
import android.content.IntentFilter;
import android.net.wifi.SupplicantState;
import android.media.AudioAttributes;
import android.media.AudioFormat;
import android.media.AudioManager;
import android.media.AudioTrack;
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

import android.content.SharedPreferences;
import java.io.File;
import java.io.FileOutputStream;
import java.io.InputStream;
import java.io.OutputStream;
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
    private StartFlow startFlow;                 // idle Play page: recent tiles, voice search, play and queue (see StartFlow)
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
    private volatile float brightnessOverride = -1f;       // the control panel's manual brightness, -1 = none
    private static final double MAX_BRIGHTNESS = 0.9;          // the highest manual window brightness (the page caps its slider at the same value)
    private volatile long lastBeat = System.currentTimeMillis();   // page heartbeat (JS calls Android.beat() every 5 s)
    private long webCreatedAt = System.currentTimeMillis();
    private long offlineSince = -1;
    private Speaker speaker;
    private Updater updater;
    private Weather weather;
    private Football football;
    private Agenda agenda;
    private Deck deck;
    private static volatile MainActivity live;
    private Voice voice;
    private DellVoice dellVoice;
    private WakeWord wake;
    private Podcasts podcasts;
    private Flights flights;
    private Departures departures;
    private Bins bins;
    private HomeData home;
    private PodcastPlayer podPlayer;
    private volatile boolean remoteShown;          // the page is showing a podcast that plays in another Pocket Casts app
    private String remoteId = "";
    private int remoteFails;
    private volatile String testNote = "";
    private volatile String micNote = "";
    private volatile java.util.concurrent.CountDownLatch permLatch;
    private volatile long testNoteAt;
    private final Handler ui = new Handler(Looper.getMainLooper());

    @Override
    protected void onCreate(Bundle b) {
        super.onCreate(b);
        if (Updater.noteStart(this)) { Log.w(TAG, "rolling back a bad update"); }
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
        voice = new Voice(this, new Voice.Sink() { @Override public void state(String st, String text) {
            js("window.__voice&&window.__voice(" + JSONObject.quote(st) + "," + JSONObject.quote(text == null ? "" : text) + ")");
            if ("done".equals(st)) Log.i(TAG, "voice heard: " + text);
        } });
        dellVoice = new DellVoice(this, new Voice.Sink() { @Override public void state(String st, String text) {
            { boolean dk = "listening".equals(st) || "starting".equals(st); if (speaker != null) speaker.duck(dk); if (podPlayer != null) podPlayer.duck(dk); }          // the clock's own music goes quiet while it listens
            js("window.__voice&&window.__voice(" + JSONObject.quote(st) + "," + JSONObject.quote(text == null ? "" : text) + ")");
        } });
        wake = new WakeWord(this, voice, new WakeWord.Host() {
            @Override public boolean sessionBusy() { return dellVoice.busy(); }
            @Override public boolean musicPlaying() { return playing || podPlayer != null && podPlayer.isPlaying(); }
            @Override public void triggered() { if (speaker != null) speaker.duck(true); if (podPlayer != null) podPlayer.duck(true); dellVoice.start(); }       // music down at once, before the listening screen
            @Override public void armed(boolean on, String note) { js("window.__wake&&window.__wake(" + on + ")"); }
        });
        dellVoice.wake = wake;
        wake.startIfEnabled();
        if (spotify != null) {
            JSONObject ls = config.optJSONObject("librespot");
            startFlow = new StartFlow(this, spotify, ls == null ? "Smart Clock" : ls.optString("name", "Smart Clock"), new StartFlow.Sink() { @Override public void js(String script) { MainActivity.this.js(script); } });
        }
        podcasts = new Podcasts(this, new Podcasts.Sink() { @Override public void push(String json) { js("window.__podcasts&&window.__podcasts(" + json + ")"); } });
        flights = new Flights(this, new Flights.Sink() {
            @Override public void push(String json) { js("window.__flights&&window.__flights(" + json + ")"); }
            @Override public void map(String json) { js("window.__flmap&&window.__flmap(" + json + ")"); }
        });
        departures = new Departures(this, new Departures.Sink() { @Override public void push(String json) { js("window.__departures&&window.__departures(" + json + ")"); } });
        ui.postDelayed(new Runnable() { @Override public void run() { departures.check(); ui.postDelayed(this, 600000); } }, 35000);       // is the Departures page set up on the Dell? (checked again every 10 min)
        bins = new Bins(this, new Bins.Sink() { @Override public void push(String json) { js("window.__bins&&window.__bins(" + json + ")"); } });
        ui.postDelayed(new Runnable() { @Override public void run() { bins.refresh(); ui.postDelayed(this, 6 * 3600000L); } }, 40000);       // next bin collections from the Dell, every 6 hours
        home = new HomeData(this,
                new HomeData.Sink() { @Override public void push(String json) { js("window.__homeMedia&&window.__homeMedia(" + json + ")"); } },
                new HomeData.Sink() { @Override public void push(String json) { js("window.__homeStatus&&window.__homeStatus(" + json + ")"); } });
        ui.postDelayed(new Runnable() { @Override public void run() { home.check(); ui.postDelayed(this, 600000); } }, 36000);       // are the Media/Status pages set up on the Dell? (checked again every 10 min)
        ui.postDelayed(new Runnable() { @Override public void run() { home.refreshStatus(false); ui.postDelayed(this, 120000); } }, 45000);       // Status every 2 min even when not on screen: it feeds the alert dot on the clock face
        ui.postDelayed(new Runnable() { @Override public void run() { home.pushHealth(updater.heardAt()); ui.postDelayed(this, 300000); } }, 50000);       // the clock's own health to the Dell, every 5 min
        ui.postDelayed(new Runnable() { @Override public void run() { flights.refresh(false); ui.postDelayed(this, 600000); } }, 30000);       // is the Flights page set up on the Dell? (checked again every 10 min)
        ui.postDelayed(new Runnable() { @Override public void run() { remoteTick(); ui.postDelayed(this, 15000); } }, 20000);       // is a podcast playing in another Pocket Casts app?
        podPlayer = new PodcastPlayer(this, podcasts, new PodcastPlayer.Host() {
            @Override public void js(String script) { MainActivity.this.js(script); }
            @Override public void spotifyPause() { if (playing) command("pause", null, true); }
            @Override public void refreshLists() { podcasts.refresh(true); }
        });
        ui.postDelayed(new Runnable() { @Override public void run() {          // free the speech model's RAM when it has not been used for a while
            voice.releaseIfIdle(120000);
            ui.postDelayed(this, 60000);
        } }, 60000);
        updater = new Updater(this, config.optJSONObject("updates"));
        updater.start();
        weather = new Weather(this, config.optJSONObject("weather"), new Weather.Sink() { @Override public void data(String json) {
            js("window.__weather&&window.__weather(" + json + ")");
        } });
        weather.start();
        football = new Football(this, config.optJSONObject("football"), new Football.Sink() { @Override public void data(String json) {
            js("window.__football&&window.__football(" + json + ")");
        }});
        football.start();
        agenda = new Agenda(this, new Agenda.Sink() { @Override public void data(String json) {
            js("window.__agenda&&window.__agenda(" + json + ")");
        }});
        agenda.start();
        deck = new Deck(this, new Deck.Sink() { @Override public void push(String json) { js("window.__deck&&window.__deck(" + json + ")"); } });
        deck.start();
        live = this;
        ui.postDelayed(new Runnable() { @Override public void run() {          // 90 s of a responsive page = this version is healthy
            if (pageReady && System.currentTimeMillis() - lastBeat < 20000) Updater.markGood(MainActivity.this);
        } }, 90000);
        JSONObject ls = config.optJSONObject("librespot");
        if (ls != null && ls.optString("credentials").length() > 0) speaker = new Speaker(this, ls);
        if (speaker != null) speaker.log(updater.diag()); else Log.i(TAG, updater.diag());
        logSystemDiag();
        new DiagServer(this, updater, speaker).extra(new DiagServer.Extra() { @Override public String lines() {
            return (weather == null ? "" : weather.status() + "\n") + (football == null ? "" : football.status() + "\n") + (agenda == null ? "" : agenda.status() + "\n") + (deck == null ? "" : deck.status() + "\n");
        } }).start();                           // maintenance: curl http://<clock-ip>:5557/
        hideSystemUi();
    }

    /** Writes the updater/ADB self-check lines into the speaker log (shown in the log view). */
    private void logSystemDiag() {
        extras.execute(new Runnable() { @Override public void run() {
            try { for (String l : updater.diagSystem()) { if (speaker != null) speaker.log(l); else Log.i(TAG, l); } }
            catch (Throwable e) { Log.w(TAG, "sysdiag: " + e); }
        } });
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

    /**
     * The private config (Wi-Fi, tokens, credentials) is baked into the flashed APK as assets/config.json. It is copied into
     * the app's own storage the first time it is seen (and again whenever a re-flashed APK carries a different one), so that
     * secret-free update APKs, which have no config asset, keep working with the stored copy.
     */
    private void loadConfig() {
        File stored = new File(getFilesDir(), "config.json");
        SharedPreferences sp = getSharedPreferences("cfg", MODE_PRIVATE);
        try {
            String asset = null;
            try {
                InputStream in = getAssets().open("config.json");
                java.io.ByteArrayOutputStream o = new java.io.ByteArrayOutputStream();
                byte[] b = new byte[4096]; int n;
                while ((n = in.read(b)) > 0) o.write(b, 0, n);
                in.close();
                asset = o.toString("UTF-8");
            } catch (java.io.FileNotFoundException e) { /* update APK without config */ }
            if (asset != null) {
                String tag = Integer.toHexString(asset.hashCode());
                if (!stored.exists() || !tag.equals(sp.getString("seed", ""))) {
                    OutputStream out = new FileOutputStream(stored);
                    out.write(asset.getBytes("UTF-8"));
                    out.close();
                    sp.edit().putString("seed", tag).commit();
                }
            }
            if (stored.exists()) {
                java.io.ByteArrayOutputStream o = new java.io.ByteArrayOutputStream();
                InputStream in = new java.io.FileInputStream(stored);
                byte[] b = new byte[4096]; int n;
                while ((n = in.read(b)) > 0) o.write(b, 0, n);
                in.close();
                config = new JSONObject(o.toString("UTF-8"));
            }
        } catch (Exception e) { Log.w(TAG, "config: " + e); }
    }

    private void hideSystemUi() {
        getWindow().getDecorView().setSystemUiVisibility(View.SYSTEM_UI_FLAG_LAYOUT_STABLE | View.SYSTEM_UI_FLAG_LAYOUT_HIDE_NAVIGATION
                | View.SYSTEM_UI_FLAG_LAYOUT_FULLSCREEN | View.SYSTEM_UI_FLAG_HIDE_NAVIGATION | View.SYSTEM_UI_FLAG_FULLSCREEN
                | View.SYSTEM_UI_FLAG_IMMERSIVE_STICKY);
    }

    @Override public void onWindowFocusChanged(boolean f) { super.onWindowFocusChanged(f); DiagServer.event("clock window focus " + (f ? "GAINED" : "LOST")); if (f) hideSystemUi(); }

    @Override public boolean onKeyDown(int code, KeyEvent e) {
        // keep volume/back/home behaviour out of the way of the UI; the clock has Vol+/Vol- hardware keys only
        if (code == KeyEvent.KEYCODE_BACK) return true;
        return super.onKeyDown(code, e);
    }

    @Override protected void onStart() { DiagServer.event("clock activity onStart"); super.onStart(); ui.removeCallbacks(watchdog); ui.postDelayed(watchdog, 15000); active = true; gen++; net.execute(newLoop(gen)); }
    @Override protected void onStop() { DiagServer.event("clock activity onStop"); active = false; ui.removeCallbacks(watchdog); super.onStop(); }
    @Override protected void onDestroy() { if (live == this) live = null; active = false; if (speaker != null) speaker.stop(); super.onDestroy(); }

    // ------------------------------------------------------------------ polling

    private volatile int gen;
    private Runnable newLoop(final int g) { return new Runnable() {
        @Override public void run() {
            if (!active || g != gen) return;
            long delay = 8000;
            try {
                ensureWifi();
                if (speaker != null && !speaker.isRunning() && online()) speaker.start();
                if (spotify != null && spotify.configured() && online()) {
                    JSONObject st = spotify.playerState();
                    failures = 0; spStatus = st == null ? "ok, nothing playing" : "ok";
                    push(st);
                    if (!playing && startFlow != null) startFlow.recents(false);          // throttled to every 10 minutes inside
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
        if (remoteShown) {                                               // a podcast from another Pocket Casts app is on screen: keep it unless Spotify genuinely starts
            if (st != null && st.optBoolean("playing")) { remoteShown = false; remoteId = ""; }
            else return;
        }
        if (podPlayer != null && podPlayer.isLoaded()) {                 // a podcast is the current source: keep showing it unless Spotify genuinely started
            if (st != null && st.optBoolean("playing") && !podPlayer.justStarted()) podPlayer.yieldToSpotify();
            else return;
        }
        if (st == null) {
            playing = false; lastId = "";
            js("window.__state({idle:true})");
            return;
        }
        boolean wasPlaying = playing;
        playing = st.optBoolean("playing");
        if (wasPlaying && !playing && startFlow != null) startFlow.recents(true);      // what just played is the newest tile
        deviceId = st.optString("deviceId", deviceId);
        final String id = st.optString("id");
        final boolean fresh = !id.equals(lastId);
        final String artUrl = st.optString("artUrl", "");
        st.remove("artUrl");
        js("window.__state(" + st.toString() + ")");
        // about 15 s before the end ask again: autoplay and shuffle can settle on the next song late
        double left = st.optDouble("duration", 0) - st.optDouble("progress", 0);
        if (!fresh && left > 0 && left <= 16 && !id.equals(queueNearFor)) { queueNearFor = id; fetchQueue(id); }
        if (fresh) {
            lastId = id; queueNearFor = "";
            fetchQueue(id);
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

    /** Called by FaceReceiver (adb): tell the page to show the saved face and night colour now. */
    /** Wake word on/off from adb (WakeReceiver); remembered even when the activity is not up. */
    static void setWake(android.content.Context c, final boolean on) {
        WakeWord.prefs(c).edit().putBoolean("on", on).commit();
        final MainActivity a = live;
        if (a != null && a.wake != null) a.ui.post(new Runnable() { @Override public void run() { a.wake.setEnabled(on); } });
    }

    static void pokeFace() {
        MainActivity a = live;
        if (a == null) return;
        SharedPreferences p = a.getSharedPreferences("face", MODE_PRIVATE);
        a.js("window.__face&&window.__face(" + JSONObject.quote(p.getString("face", "flip")) + "," + JSONObject.quote(p.getString("night", "white")) + ")");
    }

    private volatile String queueNearFor = "";

    /** Ask Spotify for the up-next list and hand it to the page, tagged with the song it belongs to (the page ignores stale lists). */
    private void fetchQueue(final String forId) {
        if (spotify == null || forId == null || forId.length() == 0) return;
        extras.execute(new Runnable() { @Override public void run() {
            try {
                String json = spotify.queue().toString().replace("\u2028", "\\u2028").replace("\u2029", "\\u2029");
                js("window.__queue&&window.__queue(" + JSONObject.quote(forId) + "," + json + ")");
            } catch (Exception e) { Log.w(TAG, "queue: " + e); }
        } });
    }

    private void pushStatus() {
        boolean on = online(), now2 = true;
        long t0 = System.currentTimeMillis();
        if (on) offlineSince = -1; else if (offlineSince < 0) offlineSince = t0;
        // only worry the user when something has been wrong for a while
        boolean problem = (!on && offlineSince > 0 && t0 - offlineSince > 120000) || failures >= 3;
        String t = "wifi " + (on ? "online" : "offline") + " [" + supState + "] " + wifiNote + " | spotify " + spStatus + (spotify == null || spotify.tokenNote().length() == 0 ? "" : " (" + spotify.tokenNote() + ")")
                + (speaker != null ? " | speaker " + speaker.status() : "") + " | " + updater.status();
        if (t.length() > 260) t = t.substring(0, 260);
        if (testNote.length() > 0 && t0 - testNoteAt < 120000) { t = "TEST: " + testNote + " || " + t; problem = true; }
        if (t.length() > 520) t = t.substring(0, 520);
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

    // ------------------------------------------------------------------ microphone test (log view -> "mic test")

    @Override public void onRequestPermissionsResult(int code, String[] perms, int[] results) {
        micNote = "permission dialog result: " + (results.length > 0 && results[0] == android.content.pm.PackageManager.PERMISSION_GRANTED ? "GRANTED" : "denied");
        java.util.concurrent.CountDownLatch l = permLatch;
        if (l != null) l.countDown();
    }

    private void runMicLoop() {
        extras.execute(new Runnable() { @Override public void run() {
            final java.util.concurrent.atomic.AtomicReference<String> prog = new java.util.concurrent.atomic.AtomicReference<String>("starting");
            micNote = "record+play: starting";
            Thread watcher = new Thread(new Runnable() { @Override public void run() {
                try { while (true) { micNote = "record+play: " + prog.get(); Thread.sleep(300); } } catch (InterruptedException e) { }
            } });
            watcher.setDaemon(true); watcher.start();
            try {
                String r = MicTest.loopback(MainActivity.this, 5.0, prog);
                watcher.interrupt();
                micNote = "record+play: " + r;
            } catch (Throwable e) { watcher.interrupt(); micNote = "record+play crashed: " + e; }
        } });
    }

    private void runMicTest() {
        extras.execute(new Runnable() { @Override public void run() {
            micNote = "running... make some noise (talk or clap) for ~10 s";
            try {
                if (!MicTest.hasPermission(MainActivity.this)) {
                    micNote = "RECORD_AUDIO not granted, asking...";
                    permLatch = new java.util.concurrent.CountDownLatch(1);
                    runOnUiThread(new Runnable() { @Override public void run() {
                        try { requestPermissions(new String[]{"android.permission.RECORD_AUDIO"}, 42); } catch (Throwable e) { micNote = "requestPermissions failed: " + e; permLatch.countDown(); }
                    } });
                    permLatch.await(25, java.util.concurrent.TimeUnit.SECONDS);
                }
                String r = MicTest.run(MainActivity.this);
                micNote = r;
                Log.i(TAG, "mic test: " + r);
            } catch (Throwable e) { micNote = "mic test crashed: " + e; }
        } });
    }

    // ------------------------------------------------------------------ speaker test (long-press the date on the clock page)

    private void note(String n) { testNote = n; testNoteAt = System.currentTimeMillis(); pushStatus(); }

    private void runSpeakerTest() {
        extras.execute(new Runnable() { @Override public void run() {
            StringBuilder r = new StringBuilder();
            note("running...");
            // 1) quiet 440 Hz tone through AudioTrack
            try {
                AudioManager am = (AudioManager) getSystemService(Context.AUDIO_SERVICE);
                int max = am.getStreamMaxVolume(AudioManager.STREAM_MUSIC), cur = am.getStreamVolume(AudioManager.STREAM_MUSIC);
                if (cur * 10 < max * 3) { am.setStreamVolume(AudioManager.STREAM_MUSIC, Math.max(1, max * 4 / 10), 0); }
                r.append("vol ").append(cur).append("/").append(max).append("->").append(am.getStreamVolume(AudioManager.STREAM_MUSIC)).append("; ");
                int rate = 44100, ch = AudioFormat.CHANNEL_OUT_STEREO, enc = AudioFormat.ENCODING_PCM_16BIT;
                int min = AudioTrack.getMinBufferSize(rate, ch, enc);
                AudioAttributes aa = new AudioAttributes.Builder().setUsage(AudioAttributes.USAGE_MEDIA).setContentType(AudioAttributes.CONTENT_TYPE_MUSIC).build();
                AudioFormat af = new AudioFormat.Builder().setSampleRate(rate).setEncoding(enc).setChannelMask(ch).build();
                AudioTrack t = new AudioTrack(aa, af, Math.max(min, 16384), AudioTrack.MODE_STREAM, AudioManager.AUDIO_SESSION_ID_GENERATE);
                int frames = (int) (rate * 1.2);
                short[] buf = new short[frames * 2];
                for (int i = 0; i < frames; i++) {
                    double env = Math.min(1.0, Math.min(i, frames - i) / (rate * 0.05));
                    short v = (short) (Math.sin(2 * Math.PI * 440 * i / rate) * 0.12 * 32767 * env);
                    buf[2 * i] = v; buf[2 * i + 1] = v;
                }
                r.append("track state=").append(t.getState()).append(" min=").append(min).append("; ");
                t.play();
                int w = t.write(buf, 0, buf.length);
                try { Thread.sleep(1500); } catch (InterruptedException e) { }
                t.stop(); t.release();
                r.append("tone wrote=").append(w).append("; ");
            } catch (Throwable e) { r.append("TONE FAIL ").append(e).append("; "); }
            note(r.toString());
            // 2) exec librespot from the app's own files dir (copied out of the APK assets)
            try {
                File dst = new File(getFilesDir(), "librespot");
                InputStream in = getAssets().open("librespot");
                OutputStream out = new FileOutputStream(dst);
                byte[] b = new byte[65536]; int n; long total = 0;
                while ((n = in.read(b)) > 0) { out.write(b, 0, n); total += n; }
                out.close(); in.close();
                dst.setExecutable(true, false);
                r.append("data-exec: ").append(runVersion(dst.getAbsolutePath())).append(" (").append(total).append("B); ");
            } catch (Throwable e) { r.append("DATA-EXEC FAIL ").append(e).append("; "); }
            note(r.toString());
            // 3) exec librespot from the oem partition, next to the APK
            try {
                File oem = new File("/oem/app/com.chris.hello/librespot");
                r.append("oem-exec: exists=").append(oem.exists()).append(" ");
                if (oem.exists()) r.append(runVersion(oem.getAbsolutePath()));
            } catch (Throwable e) { r.append("OEM-EXEC FAIL ").append(e); }
            note(r.toString());
            Log.i(TAG, "speaker test: " + r);
        } });
    }

    /** Runs `<bin> --version`, returns the first output line (or the failure). 6 s limit. */
    private String runVersion(String bin) {
        try {
            ProcessBuilder pb = new ProcessBuilder(bin, "--version");
            pb.redirectErrorStream(true);
            Process p = pb.start();
            long end = System.currentTimeMillis() + 6000; Integer code = null;
            while (System.currentTimeMillis() < end && code == null) {
                try { code = p.exitValue(); } catch (IllegalThreadStateException e) { try { Thread.sleep(100); } catch (InterruptedException ie) { } }
            }
            if (code == null) { p.destroy(); return "timeout"; }
            InputStream is = p.getInputStream();
            byte[] b = new byte[300]; int n = is.read(b);
            String line = n > 0 ? new String(b, 0, n, "UTF-8").split("\n")[0] : "";
            return "exit " + code + " '" + (line.length() > 60 ? line.substring(0, 60) : line) + "'";
        } catch (Throwable e) { return "FAIL " + e; }
    }

    // ------------------------------------------------------------------ bridge to the page

    private final class Bridge {
        @JavascriptInterface public boolean isNative() { return true; }

        @JavascriptInterface public String tz() { return config.optString("timezone", ""); }

        /** Night: fixed low window brightness (config nightBrightness, 0 = leave on auto). Day: platform auto-brightness. */
        @JavascriptInterface public void setNight(final boolean night) {
            runOnUiThread(new Runnable() { @Override public void run() {
                WindowManager.LayoutParams lp = getWindow().getAttributes();
                lp.screenBrightness = brightnessOverride >= 0 ? brightnessOverride
                        : (night && nightBrightness > 0) ? (float) nightBrightness : WindowManager.LayoutParams.BRIGHTNESS_OVERRIDE_NONE;
                getWindow().setAttributes(lp);
            } });
        }

        /** Control panel: a manual window brightness (0.02 - MAX_BRIGHTNESS) that wins over day auto and the night level; a negative value hands control back. The page ends it at sunrise/sunset or after an hour untouched. */
        @JavascriptInterface public void setBrightness(double f) {
            brightnessOverride = f < 0 ? -1f : (float) Math.max(0.02, Math.min(MAX_BRIGHTNESS, f));      // capped: at full backlight power this panel smears bright text (Chris, 2026-12-01)
            runOnUiThread(new Runnable() { @Override public void run() {
                WindowManager.LayoutParams lp = getWindow().getAttributes();
                lp.screenBrightness = brightnessOverride >= 0 ? brightnessOverride : WindowManager.LayoutParams.BRIGHTNESS_OVERRIDE_NONE;
                getWindow().setAttributes(lp);
            } });
        }
        /** Control panel: the Wi-Fi we are on, as JSON {up, ssid, level 0-4, rssi}. The name is the configured one when Android hides it (no location permission). */
        @JavascriptInterface public String wifi() {
            try {
                WifiManager wm = (WifiManager) getApplicationContext().getSystemService(Context.WIFI_SERVICE);
                WifiInfo wi = wm.getConnectionInfo();
                boolean up = wi != null && wi.getNetworkId() != -1 && wi.getSupplicantState() == SupplicantState.COMPLETED;
                String ssid = wi == null || wi.getSSID() == null ? "" : wi.getSSID().replace("\"", "");
                if (ssid.length() == 0 || ssid.startsWith("<unknown")) { JSONObject w = config.optJSONObject("wifi"); ssid = w == null ? "" : w.optString("ssid", ""); }
                int rssi = wi == null ? -100 : wi.getRssi();
                return new JSONObject().put("up", up).put("ssid", up ? ssid : "").put("rssi", rssi).put("level", up ? WifiManager.calculateSignalLevel(rssi, 5) : 0).toString();
            } catch (Exception e) { return "{}"; }
        }
        /** Control panel: the night colour ("white" or "amber"), kept with the clock face settings. */
        @JavascriptInterface public void setNightTint(String t) {
            if ("white".equals(t) || "amber".equals(t)) getSharedPreferences("face", MODE_PRIVATE).edit().putString("night", t).apply();
        }

        @JavascriptInterface public void speakerTest() { runSpeakerTest(); }
        /** Cached weather JSON ("" when there is none yet); the page also gets pushes through window.__weather. */
        /** The focus timer state (a small JSON text from the page), kept so a restart or an app update does not lose a running timer. */
        @JavascriptInterface public String focusLoad() { return getSharedPreferences("focus", MODE_PRIVATE).getString("state", ""); }
        @JavascriptInterface public void focusSave(String json) {
            if (json != null && json.length() < 2000) getSharedPreferences("focus", MODE_PRIVATE).edit().putString("state", json).apply();
        }

        /** The page left showing, only "deck" or "": the Stream Deck is where the clock returns to after a restart (it never drifts back to the time by itself). */
        @JavascriptInterface public String lastPage() { return getSharedPreferences("deck", MODE_PRIVATE).getString("page", ""); }
        @JavascriptInterface public void setLastPage(String p) { getSharedPreferences("deck", MODE_PRIVATE).edit().putString("page", "deck".equals(p) ? "deck" : "").apply(); }

        /** Clock face ("flip", "light" or "ring") and night colour ("white" or "amber"), kept across restarts. */
        @JavascriptInterface public String face() { return getSharedPreferences("face", MODE_PRIVATE).getString("face", "flip"); }
        @JavascriptInterface public String nightTint() { return getSharedPreferences("face", MODE_PRIVATE).getString("night", "white"); }
        @JavascriptInterface public void setFace(String f) {
            if ("flip".equals(f) || "light".equals(f) || "ring".equals(f)) getSharedPreferences("face", MODE_PRIVATE).edit().putString("face", f).apply();
        }

        /** Look of the page ("classic", "aurora", "prism" or "obsidian") and "reduce effects" ("" or "lite"), kept across restarts. Classic is the default. */
        @JavascriptInterface public String style() { return getSharedPreferences("face", MODE_PRIVATE).getString("style", "classic"); }
        @JavascriptInterface public String fx() { return getSharedPreferences("face", MODE_PRIVATE).getString("fx", ""); }
        @JavascriptInterface public void setStyle(String style, String fx) {
            if (!"classic".equals(style) && !"aurora".equals(style) && !"prism".equals(style) && !"obsidian".equals(style)) return;
            getSharedPreferences("face", MODE_PRIVATE).edit().putString("style", style).putString("fx", "lite".equals(fx) ? "lite" : "").apply();
        }

        /** The page opened the up-next list: fetch a fresh queue for the current song. */
        @JavascriptInterface public void refreshQueue() { fetchQueue(lastId); }

        @JavascriptInterface public String weather() { return weather == null ? "" : weather.cached(); }
        /** Football page: the last raw answers (ESPN results, fixtures, table, news RSS) as one JSON object, "" when there is none yet; pushes arrive through window.__football. */
        @JavascriptInterface public String football() { return football == null ? "" : football.cached(); }
        /** Agenda page: the raw calendars (.ics text) as {at, cals:[{name, colour, hide, ics, at}]} without their secret addresses, "" when none; pushes arrive through window.__agenda. */
        @JavascriptInterface public String agenda() { return agenda == null ? "" : agenda.pageJson(); }
        @JavascriptInterface public boolean footballOn() { return football != null && football.enabled(); }
        /** Stream Deck page: configured?, the Mac names, the newest verified state of each, and sending a command (returns its id, "" on refusal). */
        @JavascriptInterface public boolean deckConfigured() { return deck != null && deck.configured(); }
        @JavascriptInterface public String deckMacs() { return deck == null ? "[]" : deck.macNames(); }
        @JavascriptInterface public String deckSnapshot() { return deck == null ? "[]" : deck.snapshot(); }
        @JavascriptInterface public String deckSend(String mac, String action, String arg) { return deck == null ? "" : deck.send(mac, action, arg); }

        @JavascriptInterface public String speakerLog() { return updater.status() + "\n" + (weather == null ? "" : weather.status() + "\n") + (football == null ? "" : football.status() + "\n") + (agenda == null ? "" : agenda.status() + "\n") + (deck == null ? "" : deck.status() + "\n") + (micNote.length() > 0 ? "MIC: " + micNote + "\n" : "") + (wake == null ? "" : wake.status() + "\n" + wake.logTail(6)) + (podcasts == null ? "" : podcasts.status() + "\nPHONE PODCAST " + remoteStatus + "\n") + (flights == null ? "" : flights.status() + "\n") + (departures == null ? "" : departures.status() + "\n") + (home == null ? "" : home.status() + "\n") + (bins == null ? "" : bins.status() + "\n") + (speaker == null ? "(speaker not configured)" : speaker.status() + "\n" + speaker.logText()); }
        @JavascriptInterface public void checkUpdate() { updater.checkSoon(); logSystemDiag(); }
        @JavascriptInterface public void micTest() { runMicTest(); }
        @JavascriptInterface public void voiceStart() {
            if (!MicTest.hasPermission(MainActivity.this)) {            // a normal (non-privileged) app must ask for the microphone itself
                runOnUiThread(new Runnable() { @Override public void run() {
                    try { requestPermissions(new String[]{"android.permission.RECORD_AUDIO"}, 43); } catch (Throwable e) { Log.w(TAG, "requestPermissions: " + e); }
                } });
                js("window.__voice&&window.__voice('error'," + JSONObject.quote("Allow the microphone on the pop-up, then tap the mic again") + ")");
                return;
            }
            if (speaker != null) speaker.duck(true);
            if (podPlayer != null) podPlayer.duck(true);
            dellVoice.start();
        }
        @JavascriptInterface public void voiceSend(String text) { dellVoice.send(text == null ? "" : text); }
        @JavascriptInterface public boolean spAvailable() { return spotify != null && spotify.configured(); }
        @JavascriptInterface public void spSearch(String text, String mode) { if (startFlow != null && text != null && text.length() > 0 && text.length() < 300) startFlow.search(text, "songs".equals(mode) ? "songs" : "any"); }
        @JavascriptInterface public void spPlay(String uri, String kind, String resume) {
            if (startFlow != null && StartFlow.validUri(uri) && StartFlow.validKind(kind) && (resume == null || resume.length() == 0 || StartFlow.validUri(resume))) startFlow.play(uri, kind, resume == null ? "" : resume);
        }
        @JavascriptInterface public void spQueue(String uri) { if (startFlow != null && StartFlow.validUri(uri)) startFlow.queue(uri); }
        @JavascriptInterface public String spRecents() { if (startFlow == null) return ""; startFlow.recents(false); return startFlow.cached(); }
        @JavascriptInterface public void spRecentsRefresh() { if (startFlow != null) startFlow.recents(true); }
        @JavascriptInterface public String podcasts() { podcasts.refresh(false); return podcasts.cached(); }
        @JavascriptInterface public void podcastPlay(String id) { if (id != null && id.length() > 0 && id.length() < 80) podPlayer.play(id); }
        @JavascriptInterface public void podcastsRefresh() { podcasts.refresh(true); }
        /** Last Flights answer ("" when none yet); the page also gets pushes through window.__flights. */
        @JavascriptInterface public String flights() { return flights == null ? "" : flights.cached(); }
        @JavascriptInterface public void flightsRefresh() { if (flights != null) flights.refresh(false); }
        /** Last Departures answer ("" when none yet); the page also gets pushes through window.__departures. */
        @JavascriptInterface public String departures() { return departures == null ? "" : departures.cached(); }
        /** Last bin-days answer ("" when none yet); the page also gets pushes through window.__bins. */
        @JavascriptInterface public String bins() { return bins == null ? "" : bins.cached(); }
        @JavascriptInterface public void departuresRefresh() { if (departures != null) departures.refresh(false); }
        /** Last Media / Status answers ("" when none yet); the page also gets pushes through window.__homeMedia / window.__homeStatus. */
        @JavascriptInterface public String homeMedia() { return home == null ? "" : home.cachedMedia(); }
        @JavascriptInterface public String homeStatus() { return home == null ? "" : home.cachedStatus(); }
        /** The Media or Status page is on screen: ask the Dell for fresh data (rate-limited in HomeData). */
        @JavascriptInterface public void homeRefresh(String page) { if (home == null) return; if ("media".equals(page)) home.refreshMedia(false); else if ("status".equals(page)) home.refreshStatus(false); }
        /** Last Flights basemap ("" when none); the page also gets pushes through window.__flmap. */
        @JavascriptInterface public String flightsMap() { return flights == null ? "" : flights.cachedMap(); }
        @JavascriptInterface public boolean wakeOn() { return wake != null && wake.enabled(); }
        @JavascriptInterface public boolean wakeToggle() { boolean on = !wake.enabled(); wake.setEnabled(on); return on; }
        @JavascriptInterface public void voiceCancel() { dellVoice.cancel(); voice.cancel(); }
        @JavascriptInterface public boolean voiceAvailable() { return true; }
        @JavascriptInterface public void micLoop() { runMicLoop(); }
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

    /** Asks the Dell whether a podcast is playing in another Pocket Casts app, and shows it (the same page as Spotify, with the description). */
    private void remoteTick() {
        net.execute(new Runnable() { @Override public void run() {
            JSONObject n = podcasts == null ? null : podcasts.now();
            if (n == null) { remoteStatus = "Dell not reachable (" + (remoteFails + 1) + ")"; if (++remoteFails >= 4 && remoteShown) applyRemote(null); return; }
            remoteFails = 0;
            remoteStatus = n.optBoolean("active") ? "playing elsewhere: " + n.optString("title") : "nothing playing elsewhere";
            applyRemote(n);
        } });
    }
    private volatile String remoteStatus = "not asked yet";

    private void applyRemote(JSONObject n) {
        boolean other = playing || (podPlayer != null && podPlayer.isLoaded());           // music on the clock, or an episode playing on the clock, wins
        if (n == null || !n.optBoolean("active") || other) {
            if (remoteShown) { remoteShown = false; remoteId = ""; if (!other) js("window.__state({idle:true})"); }
            return;
        }
        try {
            final String id = "pr:" + n.optString("id");
            JSONObject st = new JSONObject();
            st.put("id", id); st.put("title", n.optString("title")); st.put("artist", n.optString("show")); st.put("album", "");
            st.put("duration", Math.max(1, n.optInt("dur", 0))); st.put("progress", n.optInt("pos", 0)); st.put("playing", true);
            st.put("device", "Pocket Casts"); st.put("supportsVolume", false); st.put("kind", "remote"); st.put("desc", n.optString("desc"));
            final boolean fresh = !id.equals(remoteId);
            remoteShown = true; remoteId = id;
            js("window.__state(" + st.toString() + ")");
            if (fresh) {
                final String art = n.optString("art", "");
                if (art.length() > 0) extras.execute(new Runnable() { @Override public void run() {
                    String data = null;
                    try { data = Spotify.coverDataUrl(art.replace("/280/", "/680/")); }                     // bigger picture first, the 280 px one as the fallback
                    catch (Exception e) { try { data = Spotify.coverDataUrl(art); } catch (Exception e2) { Log.w(TAG, "podcast cover: " + e2); } }
                    if (data != null) js("window.__art(" + JSONObject.quote(id) + "," + JSONObject.quote(data) + ")");
                } });
            }
        } catch (Exception e) { Log.w(TAG, "remote: " + e); }
    }

    private void command(final String c, final String arg, final boolean quiet) {
        if (podPlayer != null && podPlayer.isLoaded() && !"transfer".equals(c) && !("pause".equals(c) && quiet)) { podPlayer.command(c, arg); return; }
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

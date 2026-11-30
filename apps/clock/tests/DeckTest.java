package com.chris.hello;
// Desktop check of Deck against a local fake ntfy relay (no device, no internet). Needs org.json and tiny stubs of the few Android
// classes Deck touches (Context, SharedPreferences, Intent, BroadcastReceiver, Log); see the commands in apps/clock/README.md.
import android.content.Context;
import android.content.SharedPreferences;
import com.sun.net.httpserver.*;
import org.json.*;
import java.io.*;
import java.net.InetSocketAddress;
import java.util.*;
import java.util.concurrent.*;

public class DeckTest {
  static int fails = 0;
  static void check(boolean ok, String m) { if (!ok) fails++; System.out.println((ok ? "ok   " : "FAIL ") + m); }
  static class Prefs implements SharedPreferences {
    final Map<String, String> m = new HashMap<String, String>();
    public String getString(String k, String d) { return m.containsKey(k) ? m.get(k) : d; }
    public Editor edit() { return new Editor() { public Editor putString(String k, String v) { m.put(k, v); return this; } public boolean commit() { return true; } }; }
  }
  static class Ctx extends Context {
    final Prefs p = new Prefs();
    public SharedPreferences getSharedPreferences(String n, int mode) { return p; }
    public Context getApplicationContext() { return this; }
  }
  public static void main(String[] a) throws Exception {
    final String secret = "0123456789abcdef0123456789abcdef0123456789abcdef", prefix = "deckTESTprefix1";
    final BlockingQueue<String> posts = new LinkedBlockingQueue<String>(), lines = new LinkedBlockingQueue<String>();
    HttpServer srv = HttpServer.create(new InetSocketAddress("127.0.0.1", 0), 0);
    srv.createContext("/", new HttpHandler() { public void handle(HttpExchange ex) throws IOException {
      if (ex.getRequestMethod().equals("POST")) {
        ByteArrayOutputStream bo = new ByteArrayOutputStream(); byte[] b = new byte[512]; int n; InputStream in = ex.getRequestBody();
        while ((n = in.read(b)) > 0) bo.write(b, 0, n);
        posts.add(ex.getRequestURI().getPath() + "|" + bo.toString("UTF-8")); ex.sendResponseHeaders(200, 0); ex.getResponseBody().close(); return;
      }
      ex.sendResponseHeaders(200, 0); OutputStream o = ex.getResponseBody();
      try { while (true) { String l = lines.take(); o.write((l + "\n").getBytes("UTF-8")); o.flush(); } } catch (Exception e) { }
    } });
    srv.setExecutor(Executors.newCachedThreadPool()); srv.start();
    Deck.baseOverride = "http://127.0.0.1:" + srv.getAddress().getPort();

    Ctx ctx = new Ctx();
    check(Deck.saveMac(ctx, "personal", "short", secret) != null, "a short topic prefix is refused");
    check(Deck.saveMac(ctx, "personal", prefix, "tooshort") != null, "a short secret is refused");
    check(Deck.saveMac(ctx, "Personal", prefix, secret) != null, "a mac name with capitals is refused");
    check(Deck.saveMac(ctx, "personal", prefix, secret) == null, "a good Mac is stored");
    final BlockingQueue<String> pushed = new LinkedBlockingQueue<String>();
    Deck d = new Deck(ctx, new Deck.Sink() { public void push(String j) { pushed.add(j); } });
    check(!new Deck(new Ctx(), new Deck.Sink() { public void push(String j) { } }).configured() && d.configured(), "configured only once a Mac is stored");
    d.start();
    check(pushed.poll(3, TimeUnit.SECONDS).contains("\"cfg\""), "the page is told which Macs exist");

    JSONObject st = new JSONObject().put("type", "state").put("v", 1).put("mac", "personal").put("docked", true).put("dockedSince", 1790000000L)
        .put("actions", new JSONArray().put("open_spotify").put("mic_toggle")).put("micMuted", false).put("online", true).put("ts", System.currentTimeMillis() / 1000);
    JSONObject bad = new JSONObject(st.toString()).put("sig", "0".repeat(64));
    lines.add("{\"event\":\"open\"}");
    lines.add(new JSONObject().put("id", "m0").put("event", "message").put("message", bad.toString()).toString());          // forged
    JSONObject other = new JSONObject(st.toString()).put("mac", "work"); other.put("sig", DeckCrypto.sign(secret, other));
    lines.add(new JSONObject().put("id", "m1").put("event", "message").put("message", other.toString()).toString());        // right key, wrong Mac
    st.put("sig", DeckCrypto.sign(secret, st));
    lines.add(new JSONObject().put("id", "m2").put("event", "message").put("message", st.toString()).toString());
    String got = pushed.poll(5, TimeUnit.SECONDS);
    JSONObject g = got == null ? null : new JSONObject(got);
    check(g != null && g.getString("type").equals("state") && g.getBoolean("docked") && g.has("rx") && !g.has("sig"), "a verified state reaches the page (forged and wrong-Mac ones were dropped first)");
    check(pushed.poll(300, TimeUnit.MILLISECONDS) == null, "nothing else was forwarded");
    check(new JSONArray(d.snapshot()).length() == 1, "the newest state is kept for a reloaded page");

    JSONObject ack = new JSONObject().put("type", "ack").put("v", 1).put("mac", "personal").put("id", "x1").put("ok", false).put("err", "not available").put("ts", 1790000200L);
    ack.put("sig", DeckCrypto.sign(secret, ack));
    lines.add(new JSONObject().put("id", "m3").put("event", "message").put("message", ack.toString()).toString());
    g = new JSONObject(pushed.poll(5, TimeUnit.SECONDS));
    check(g.getString("type").equals("ack") && !g.getBoolean("ok") && g.getString("err").equals("not available"), "a verified ack reaches the page");

    String id = d.send("personal", "open_spotify", null);
    String post = posts.poll(5, TimeUnit.SECONDS);
    check(id.length() == 16 && post != null && post.startsWith("/" + prefix + "-personal-cmd|"), "a command is posted to this Mac's command topic");
    JSONObject cmd = new JSONObject(post.substring(post.indexOf('|') + 1));
    check(DeckCrypto.verify(secret, cmd) && cmd.getString("id").equals(id) && cmd.getString("action").equals("open_spotify") && cmd.isNull("arg"), "it is signed and carries the id and action");
    check(Math.abs(cmd.getLong("ts") - System.currentTimeMillis() / 1000) < 5, "its timestamp is now");
    d.send("personal", "open_website", "site1");
    cmd = new JSONObject(posts.poll(5, TimeUnit.SECONDS).split("\\|", 2)[1]);
    check(cmd.getString("arg").equals("site1") && DeckCrypto.verify(secret, cmd), "an argument is carried and signed");
    check(d.send("personal", "rm_rf", null).equals(""), "an action outside the whitelist is refused");
    check(d.send("personal", "open_website", "../../x").equals(""), "an odd argument is refused");
    check(d.send("nobody", "open_spotify", null).equals(""), "an unknown Mac is refused");
    check(posts.poll(300, TimeUnit.MILLISECONDS) == null, "none of the refused commands went out");

    Deck.clearMac(ctx, "personal");
    check(!d.configured(), "clearing the last Mac leaves it unconfigured");
    System.out.println(fails == 0 ? "RESULT: all checks passed" : "RESULT: " + fails + " FAILED");
    System.exit(fails == 0 ? 0 : 1);
  }
}

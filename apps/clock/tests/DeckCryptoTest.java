package com.chris.hello;
// Desktop check that DeckCrypto signs exactly like tools/deck-agent/deck_agent.py (the expected values below were made with Python's
// json.dumps(sort_keys=True, separators=(",", ":")) + HMAC-SHA256). Needs org.json (json-20231013.jar from Maven Central):
//   javac --release 8 -cp json.jar -d cls apps/clock/tests/DeckCryptoTest.java apps/clock/src/com/chris/hello/DeckCrypto.java
//   java -cp cls:json.jar com.chris.hello.DeckCryptoTest
import org.json.*;
public class DeckCryptoTest {
  static int fails = 0;
  static void check(boolean ok, String m) { if (!ok) fails++; System.out.println((ok ? "ok   " : "FAIL ") + m); }
  public static void main(String[] a) throws Exception {
    String secret = "ssssssssssssssssssssssssssssssssssssssss";
    JSONObject state = new JSONObject().put("type", "state").put("v", 1).put("mac", "personal").put("docked", true).put("dockedSince", 1790000000L)
        .put("actions", new JSONArray().put("open_spotify").put("mic_toggle")).put("micMuted", false).put("online", true).put("ts", 1790000100L)
        .put("note", "café \"q\" \\ /");
    check(DeckCrypto.canon(state).equals("{\"actions\":[\"open_spotify\",\"mic_toggle\"],\"docked\":true,\"dockedSince\":1790000000,\"mac\":\"personal\",\"micMuted\":false,\"note\":\"caf\\u00e9 \\\"q\\\" \\\\ /\",\"online\":true,\"ts\":1790000100,\"type\":\"state\",\"v\":1}"), "canonical JSON equals Python's");
    check(DeckCrypto.sign(secret, state).equals("b0bcab87346c01948cd411440ec3435bf1329619e4ec0c2b7cba238eb2c44157"), "state signature equals Python's");
    JSONObject cmd = new JSONObject().put("type", "cmd").put("v", 1).put("id", "abc").put("action", "open_website").put("arg", JSONObject.NULL).put("ts", 1790000100L);
    check(DeckCrypto.sign(secret, cmd).equals("b1a7d7692ca98e463fd44bd80811dcceee317bb228cdb2b226c2420c06b483dd"), "command signature (null arg) equals Python's");
    JSONObject nested = new JSONObject().put("type", "state").put("v", 1).put("mac", "personal").put("docked", true).put("ts", 1790000100L).put("online", true)
        .put("podcasts", new JSONArray().put(new JSONObject().put("t", "The News Agents").put("n", "the_news_agents")).put(new JSONObject().put("t", "Caf\u00e9 \"Q\" & Co").put("n", "caf")))
        .put("ssh", new JSONArray().put("alfred"));
    check(DeckCrypto.canon(nested).equals("{\"docked\":true,\"mac\":\"personal\",\"online\":true,\"podcasts\":[{\"n\":\"the_news_agents\",\"t\":\"The News Agents\"},{\"n\":\"caf\",\"t\":\"Caf\\u00e9 \\\"Q\\\" & Co\"}],\"ssh\":[\"alfred\"],\"ts\":1790000100,\"type\":\"state\",\"v\":1}"), "nested objects in arrays: canonical JSON equals Python's");
    check(DeckCrypto.sign(secret, nested).equals("90a9183f7c04c43751687abb838156f27baa6217e8295f2ed4ff0648f07f1027"), "nested podcast list: signature equals Python's");
    state.put("sig", DeckCrypto.sign(secret, state));
    check(DeckCrypto.verify(secret, state), "a correctly signed message verifies");
    check(!DeckCrypto.verify("t" + secret.substring(1), state), "wrong secret fails");
    state.put("docked", false);
    check(!DeckCrypto.verify(secret, state), "a tampered field fails");
    check(!DeckCrypto.verify(secret, new JSONObject().put("type", "state")), "a missing signature fails");
    System.out.println(fails == 0 ? "RESULT: all checks passed" : "RESULT: " + fails + " FAILED");
    System.exit(fails == 0 ? 0 : 1);
  }
}

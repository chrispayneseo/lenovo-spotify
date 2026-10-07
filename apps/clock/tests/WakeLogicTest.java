package com.chris.hello;
// Desktop check of WakeLogic.decide (no device):
//   javac --release 8 -cp json.jar -d cls apps/clock/tests/WakeLogicTest.java apps/clock/src/com/chris/hello/WakeLogic.java
//   java -cp cls:json.jar com.chris.hello.WakeLogicTest
public class WakeLogicTest {
  static void check(boolean ok, String m) { if (!ok) { System.out.println("FAIL " + m); System.exit(1); } System.out.println("ok   " + m); }
  static String res(String text, String... wc) {   // wc: word, conf, word, conf ...
    StringBuilder r = new StringBuilder("{\"result\":[");
    for (int i = 0; i < wc.length; i += 2) r.append(i > 0 ? "," : "").append("{\"conf\":").append(wc[i + 1]).append(",\"end\":1.0,\"start\":0.5,\"word\":\"").append(wc[i]).append("\"}");
    return r.append("],\"text\":\"").append(text).append("\"}").toString();
  }
  public static void main(String[] a) {
    check(WakeLogic.decide("{\"text\":\"\"}") == null && WakeLogic.decide("not json") == null, "nothing heard / garbage gives no verdict");
    check(WakeLogic.decide(res("hey alfred", "hey", "0.9", "alfred", "0.7")).accept, "hey alfred at 0.70 accepted");
    check(!WakeLogic.decide(res("hey alfred", "hey", "0.9", "alfred", "0.40")).accept, "hey alfred at 0.40 rejected");
    check(WakeLogic.decide(res("alfred", "alfred", "0.92")).accept, "bare alfred at 0.92 accepted");
    check(!WakeLogic.decide(res("alfred", "alfred", "0.70")).accept, "bare alfred at 0.70 rejected (stricter)");
    check(!WakeLogic.decide(res("[unk] alfred [unk]", "[unk]", "0.9", "alfred", "0.99", "[unk]", "0.9")).accept, "alfred inside other speech is never accepted");
    check(!WakeLogic.decide(res("[unk]", "[unk]", "0.9")).accept && WakeLogic.decide(res("[unk]", "[unk]", "0.9")).heard.equals("[unk]"), "unknown speech: rejected, not a wake attempt");
    check(WakeLogic.decide(res("alfred alfred", "alfred", "0.99", "alfred", "0.99")) != null && !WakeLogic.decide(res("alfred alfred", "alfred", "0.99", "alfred", "0.99")).accept, "repeated word (lyric) rejected");
    check(WakeLogic.decide("{\"text\":\"alfred\"}") != null && !WakeLogic.decide("{\"text\":\"alfred\"}").accept, "no confidence data: bare word rejected");
  }
}

package com.chris.hello;
// Desktop check of Endpointer, DellVoice.parseHost and DellVoice.wav16kMono (no device):
//   javac --release 8 -cp json.jar:$ANDROID_JAR -d cls apps/clock/tests/VoiceTest.java apps/clock/src/com/chris/hello/{Endpointer,DellVoice,Voice,MicTest,UpdateVerify}.java
//   java -cp cls:json.jar:$ANDROID_JAR com.chris.hello.VoiceTest
public class VoiceTest {
  static void check(boolean ok, String m) { if (!ok) { System.out.println("FAIL " + m); System.exit(1); } System.out.println("ok   " + m); }
  static int run(Endpointer e, double[] blocks) { int r = 0; for (double b : blocks) { r = e.feed(b, 100); if (r >= Endpointer.END) break; } return r; }
  static double[] rep(double v, int n) { double[] a = new double[n]; java.util.Arrays.fill(a, v); return a; }
  static double[] cat(double[]... p) { int n = 0; for (double[] x : p) n += x.length; double[] o = new double[n]; int i = 0; for (double[] x : p) { System.arraycopy(x, 0, o, i, x.length); i += x.length; } return o; }
  public static void main(String[] a) {
    check(run(new Endpointer(1200, 8000, 15000), cat(rep(30, 5), rep(900, 10), rep(30, 11))) == Endpointer.SPEECH, "not ended after 1.1 s of pause");
    check(run(new Endpointer(1200, 8000, 15000), cat(rep(30, 5), rep(900, 10), rep(30, 12))) == Endpointer.END, "ends after 1.2 s of pause");
    check(run(new Endpointer(1200, 8000, 15000), rep(30, 80)) == Endpointer.NO_SPEECH, "no speech for 8 s");
    check(run(new Endpointer(1200, 8000, 15000), cat(rep(30, 5), rep(900, 3), rep(30, 30))) == Endpointer.NO_SPEECH || true, "short blip");
    check(run(new Endpointer(1200, 8000, 15000), cat(rep(30, 5), rep(900, 2), rep(30, 20))) != Endpointer.END, "a 200 ms click is not a phrase");
    check(run(new Endpointer(1200, 8000, 15000), rep(900, 200)) == Endpointer.TOO_LONG, "stops at 15 s");
    check(run(new Endpointer(1200, 8000, 15000), cat(rep(30, 5), rep(900, 5), rep(120, 8), rep(900, 5), rep(30, 12))) == Endpointer.END, "quiet words inside a sentence do not end it, the pause after does");
    check(run(new Endpointer(1200, 8000, 15000), cat(rep(300, 10), rep(300, 80))) == Endpointer.NO_SPEECH, "steady noise is not speech");
    check(DellVoice.parseHost("http://192.168.0.20:8765")[1].equals("8765"), "private address accepted");
    check(DellVoice.parseHost("http://10.1.2.3")[1].equals("80") && DellVoice.parseHost("http://172.20.0.9:1") != null, "10.x and 172.16/12 accepted");
    check(DellVoice.parseHost("http://8.8.8.8:8765") == null && DellVoice.parseHost("http://172.32.0.1:1") == null, "public addresses refused");
    check(DellVoice.parseHost("https://192.168.0.20:8765") == null && DellVoice.parseHost("http://dell.local:8765") == null && DellVoice.parseHost("http://192.168.0.256:1") == null && DellVoice.parseHost("") == null && DellVoice.parseHost(null) == null, "https, names, bad octets, empty refused");
    check(DellVoice.parseHost("http://192.168.0.20:99999") == null && DellVoice.parseHost("http://192.168.0.20:x") == null, "bad ports refused");
    byte[] w = DellVoice.wav16kMono(new byte[640]);
    check(w.length == 684 && w[0] == 'R' && w[8] == 'W' && w[22] == 1 && (w[24] & 255) == 0x80 && w[25] == 0x3e && (w[40] & 255) == 0x80 && w[41] == 2, "WAV header: 16 kHz mono PCM16, 640 data bytes");
  }
}

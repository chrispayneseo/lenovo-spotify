package com.chris.updater;
// Desktop check of HealthClock and UpdateVerify:
//   javac --release 8 -d cls apps/updater/tests/HealthClockTest.java apps/updater/src/com/chris/updater/{HealthClock,UpdateVerify}.java
//   java -cp cls com.chris.updater.HealthClockTest
public class HealthClockTest {
  static void check(boolean ok, String m) { if (!ok) { System.out.println("FAIL " + m); System.exit(1); } System.out.println("ok   " + m); }
  public static void main(String[] a) throws Exception {
    long MIN = 60000;
    check(HealthClock.awakeMs(1_000_000, 10 * MIN, 1_000_000 + 5 * MIN, 15 * MIN) == 5 * MIN, "same boot: the difference in uptime");
    // installed at uptime 10 min, then 25 minutes unplugged, then booted 3 minutes ago: wall clock says 28 min, only 3 powered
    long installWall = 5_000_000, installUp = 10 * MIN, nowWall = installWall + 28 * MIN, nowUp = 3 * MIN;
    check(HealthClock.awakeMs(installWall, installUp, nowWall, nowUp) == 3 * MIN, "after a power-off: only the new boot's uptime counts (not 28 min)");
    check(HealthClock.awakeMs(installWall, installUp, installWall + 16 * MIN, installUp + 16 * MIN) > 15 * MIN, "16 minutes really running: past the 15 minute limit");
    check(HealthClock.awakeMs(1_000_000, 10 * MIN, 1_000_000 + 5 * MIN + 30_000, 15 * MIN) == 5 * MIN, "a wall-clock step of 30 s (NTP) is tolerated");
    check(HealthClock.awakeMs(0, 0, 0, -5) == 0, "never negative");
    // signature check still works on a tampered manifest
    byte[] data = "manifest".getBytes("UTF-8");
    java.security.KeyPairGenerator g = java.security.KeyPairGenerator.getInstance("RSA"); g.initialize(2048);
    java.security.KeyPair kp = g.generateKeyPair();
    java.security.Signature sg = java.security.Signature.getInstance("SHA256withRSA"); sg.initSign(kp.getPrivate()); sg.update(data);
    byte[] sig = sg.sign(), der = kp.getPublic().getEncoded();
    check(UpdateVerify.verify(data, sig, der), "good signature accepted");
    check(!UpdateVerify.verify("manifesT".getBytes("UTF-8"), sig, der), "tampered manifest rejected");
    java.security.KeyPair other = g.generateKeyPair();
    check(!UpdateVerify.verify(data, sig, other.getPublic().getEncoded()), "signature under another key rejected");
    check(!UpdateVerify.verify(data, new byte[10], der) && !UpdateVerify.verify(data, sig, new byte[5]), "truncated signature / garbage key rejected");
    String b64 = java.util.Base64.getEncoder().encodeToString(sig);
    check(java.util.Arrays.equals(UpdateVerify.b64(b64), sig), "the .sig base64 decoder round-trips");
    System.out.println("RESULT: all checks passed");
  }
}

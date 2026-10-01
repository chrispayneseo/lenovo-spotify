package com.chris.updater;

import java.io.File;
import java.io.FileInputStream;
import java.io.InputStream;
import java.security.KeyFactory;
import java.security.MessageDigest;
import java.security.PublicKey;
import java.security.Signature;
import java.security.spec.X509EncodedKeySpec;

/** Update integrity helpers. Pure java.security, no Android classes (so it can be unit-tested on a desktop JVM). */
final class UpdateVerify {
    private UpdateVerify() { }

    /** True if `sig` is a valid RSA SHA-256 signature of `data` under the DER-encoded (X.509 SubjectPublicKeyInfo) key. */
    static boolean verify(byte[] data, byte[] sig, byte[] pubDer) {
        try {
            PublicKey k = KeyFactory.getInstance("RSA").generatePublic(new X509EncodedKeySpec(pubDer));
            Signature s = Signature.getInstance("SHA256withRSA");
            s.initVerify(k);
            s.update(data);
            return s.verify(sig);
        } catch (Exception e) { return false; }
    }

    static String sha256Hex(File f) throws Exception {
        MessageDigest md = MessageDigest.getInstance("SHA-256");
        InputStream in = new FileInputStream(f);
        byte[] b = new byte[65536]; int n;
        while ((n = in.read(b)) > 0) md.update(b, 0, n);
        in.close();
        byte[] d = md.digest();
        StringBuilder sb = new StringBuilder();
        for (byte x : d) sb.append(String.format("%02x", x & 0xff));
        return sb.toString();
    }

    /** Minimal base64 decoder for the .sig file (java.util.Base64 is not available on Android 8.1 JVM classes at API 26-; android.util.Base64 is not pure Java). */
    static byte[] b64(String s) {
        String a = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";
        java.io.ByteArrayOutputStream out = new java.io.ByteArrayOutputStream();
        int buf = 0, bits = 0;
        for (int i = 0; i < s.length(); i++) {
            char c = s.charAt(i);
            if (c == '=' || c == '\n' || c == '\r' || c == ' ') continue;
            int v = a.indexOf(c);
            if (v < 0) continue;
            buf = (buf << 6) | v; bits += 6;
            if (bits >= 8) { bits -= 8; out.write((buf >> bits) & 0xff); }
        }
        return out.toByteArray();
    }
}

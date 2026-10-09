package com.chris.hello;

import java.net.InetAddress;
import java.net.NetworkInterface;
import java.util.ArrayList;
import java.util.Enumeration;
import java.util.List;

/** Small helpers for the LAN-only maintenance page (DiagServer) and the self-check lines. */
final class Net {
    private Net() {}

    /** Same /24 as one of our own site-local IPv4 addresses (or loopback). */
    static boolean allowedPeer(InetAddress peer) { return allowed(peer); }

    private static boolean allowed(InetAddress peer) {
        if (peer.isLoopbackAddress()) return true;
        byte[] p = peer.getAddress();
        if (p.length != 4) return false;
        for (byte[] mine : localIpv4()) if (mine[0] == p[0] && mine[1] == p[1] && mine[2] == p[2]) return true;
        return false;
    }

    /** True when the raw HTTP request carries the token as an "X-Token:" header or a "token=" query parameter (constant-time compare). */
    static boolean requestHasToken(String request, String token) {
        if (request == null || token == null || token.length() < 16) return false;
        String found = null;
        for (String line : request.split("\r?\n")) {
            if (line.regionMatches(true, 0, "X-Token:", 0, 8)) { found = line.substring(8).trim(); break; }
        }
        if (found == null) {
            int q = request.indexOf("token=");
            if (q >= 0) { int e = q + 6; while (e < request.length() && "&# \r\n".indexOf(request.charAt(e)) < 0) e++; found = request.substring(q + 6, e); }
        }
        if (found == null) return false;
        return java.security.MessageDigest.isEqual(found.getBytes(java.nio.charset.Charset.forName("UTF-8")), token.getBytes(java.nio.charset.Charset.forName("UTF-8")));
    }

    /** Share of /data that is free, 0-100, or -1 when it cannot be read. */
    static int dataFreePercent() {
        try {
            android.os.StatFs st = new android.os.StatFs("/data");
            long total = st.getBlockCountLong();
            return total <= 0 ? -1 : (int) (st.getAvailableBlocksLong() * 100 / total);
        } catch (Throwable t) { return -1; }
    }

    static List<byte[]> localIpv4() {
        List<byte[]> out = new ArrayList<byte[]>();
        try {
            Enumeration<NetworkInterface> ifs = NetworkInterface.getNetworkInterfaces();
            while (ifs != null && ifs.hasMoreElements()) {
                NetworkInterface ni = ifs.nextElement();
                Enumeration<InetAddress> as = ni.getInetAddresses();
                while (as.hasMoreElements()) {
                    InetAddress a = as.nextElement();
                    byte[] b = a.getAddress();
                    if (b.length == 4 && !a.isLoopbackAddress() && a.isSiteLocalAddress()) out.add(b);
                }
            }
        } catch (Exception e) { }
        return out;
    }
}

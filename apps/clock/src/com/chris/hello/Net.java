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

package com.chris.hello;

import android.util.Log;

import java.io.InputStream;
import java.io.OutputStream;
import java.net.InetAddress;
import java.net.InetSocketAddress;
import java.net.NetworkInterface;
import java.net.ServerSocket;
import java.net.Socket;
import java.util.ArrayList;
import java.util.Enumeration;
import java.util.List;
import java.util.concurrent.atomic.AtomicInteger;

/**
 * Maintenance relay: on this build adbd listens on the loopback address only (it answers on 127.0.0.1:5555 but refuses connections
 * arriving over Wi-Fi). This forwards TCP connections from the home network (port 5556) to adbd on 127.0.0.1:5555, so that
 * `adb connect <clock-ip>:5556` works. Only peers on the same /24 as one of this device's own addresses are accepted, and adbd still
 * requires its normal RSA key authentication (/adb_keys) for the actual login, so the relay grants nothing by itself.
 */
final class AdbRelay {
    private static final String TAG = "AdbRelay";
    static final int LISTEN_PORT = 5556, ADBD_PORT = 5555, MAX_CONNECTIONS = 4;
    /** One line for the log view. */
    static volatile String STATUS = "not started";

    private final AtomicInteger live = new AtomicInteger();
    private final AtomicInteger total = new AtomicInteger();
    private volatile String last = "-";
    private volatile boolean running;

    void start() {
        if (running) return;
        running = true;
        Thread t = new Thread(new Runnable() { @Override public void run() { acceptLoop(); } }, "adb-relay");
        t.setDaemon(true);
        t.start();
    }

    private void refresh(String state) {
        STATUS = state + " (connections " + total.get() + ", open " + live.get() + ", last " + last + ")";
    }

    private void acceptLoop() {
        while (running) {
            ServerSocket server = null;
            try {
                server = new ServerSocket();
                server.setReuseAddress(true);
                server.bind(new InetSocketAddress(LISTEN_PORT));
                refresh("listening on :" + LISTEN_PORT + " -> 127.0.0.1:" + ADBD_PORT);
                while (running) {
                    final Socket c = server.accept();
                    String peer = c.getInetAddress().getHostAddress();
                    last = peer;
                    if (!allowed(c.getInetAddress()) || live.get() >= MAX_CONNECTIONS) {
                        Log.w(TAG, "refused " + peer);
                        refresh("listening; refused " + peer);
                        try { c.close(); } catch (Exception e) { }
                        continue;
                    }
                    total.incrementAndGet();
                    live.incrementAndGet();
                    refresh("listening");
                    handle(c);
                }
            } catch (Throwable e) {
                refresh("error " + e.getClass().getSimpleName() + ": " + e.getMessage());
                Log.w(TAG, "accept loop: " + e);
            } finally {
                try { if (server != null) server.close(); } catch (Exception e) { }
            }
            try { Thread.sleep(5000); } catch (InterruptedException e) { return; }
        }
    }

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

    private void handle(final Socket client) {
        Thread t = new Thread(new Runnable() { @Override public void run() {
            Socket adbd = null;
            try {
                adbd = new Socket();
                adbd.connect(new InetSocketAddress("127.0.0.1", ADBD_PORT), 1500);
                client.setTcpNoDelay(true); adbd.setTcpNoDelay(true);
                Thread up = pipe(client, adbd, "relay-up");
                pipe(adbd, client, "relay-down").join();
                up.join(2000);
            } catch (Throwable e) {
                Log.w(TAG, "connection: " + e);
                last = last + " (" + e.getClass().getSimpleName() + ")";
            } finally {
                try { client.close(); } catch (Exception e) { }
                try { if (adbd != null) adbd.close(); } catch (Exception e) { }
                live.decrementAndGet();
                refresh("listening");
            }
        } }, "relay-conn");
        t.setDaemon(true);
        t.start();
    }

    private static Thread pipe(final Socket from, final Socket to, String name) {
        Thread t = new Thread(new Runnable() { @Override public void run() {
            byte[] buf = new byte[16384];
            try {
                InputStream in = from.getInputStream();
                OutputStream out = to.getOutputStream();
                int n;
                while ((n = in.read(buf)) >= 0) { out.write(buf, 0, n); out.flush(); }
            } catch (Exception e) { /* the other side closed */ }
            finally {
                try { to.shutdownOutput(); } catch (Exception e) { }
                try { from.shutdownInput(); } catch (Exception e) { }
            }
        } }, name);
        t.setDaemon(true);
        t.start();
        return t;
    }
}

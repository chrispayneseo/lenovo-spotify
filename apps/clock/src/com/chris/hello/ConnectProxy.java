package com.chris.hello;

import java.io.InputStream;
import java.io.OutputStream;
import java.net.Inet4Address;
import java.net.InetAddress;
import java.net.InetSocketAddress;
import java.net.ServerSocket;
import java.net.Socket;
import java.util.ArrayList;
import java.util.List;
import java.util.concurrent.atomic.AtomicInteger;

/**
 * Minimal HTTP CONNECT proxy on 127.0.0.1. librespot (a static binary without Android's resolver) is started with
 * `--proxy http://127.0.0.1:<port>` so every connection is made by name through here and Android does the DNS.
 * Pure java.net, no Android classes.
 */
final class ConnectProxy {
    interface Sink { void log(String line); }

    private ServerSocket server;
    private volatile boolean running;
    private final Sink sink;

    ConnectProxy(Sink sink) { this.sink = sink; }
    private void note(String s) { if (sink != null) sink.log("proxy: " + s); }

    int start() throws Exception {
        server = new ServerSocket(0, 50, InetAddress.getByName("127.0.0.1"));
        running = true;
        Thread t = new Thread(new Runnable() { @Override public void run() { acceptLoop(); } }, "connect-proxy");
        t.setDaemon(true);
        t.start();
        return server.getLocalPort();
    }

    void stop() {
        running = false;
        try { if (server != null) server.close(); } catch (Exception e) { }
    }

    private void acceptLoop() {
        while (running) {
            try {
                final Socket c = server.accept();
                Thread t = new Thread(new Runnable() { @Override public void run() { handle(c); } }, "connect-proxy-conn");
                t.setDaemon(true);
                t.start();
            } catch (Exception e) { if (!running) return; }
        }
    }

    private static String readHead(InputStream in) throws Exception {
        StringBuilder sb = new StringBuilder();
        int b, last4 = 0;
        while (sb.length() < 8192 && (b = in.read()) >= 0) {
            sb.append((char) b);
            last4 = (last4 << 8) | b;
            if (last4 == 0x0d0a0d0a) return sb.toString();
        }
        return null;
    }

    private void handle(Socket c) {
        Socket up = null;
        try {
            c.setTcpNoDelay(true);
            String head = readHead(c.getInputStream());
            if (head == null) { c.close(); return; }
            String line = head.substring(0, head.indexOf('\r'));
            String[] p = line.split(" ");
            if (p.length < 2 || !"CONNECT".equals(p[0])) {
                c.getOutputStream().write("HTTP/1.1 405 Method Not Allowed\r\nConnection: close\r\n\r\n".getBytes("US-ASCII"));
                c.close();
                return;
            }
            int colon = p[1].lastIndexOf(':');
            String host = colon > 0 ? p[1].substring(0, colon) : p[1];
            int port = colon > 0 ? Integer.parseInt(p[1].substring(colon + 1)) : 443;
            if (host.startsWith("[") && host.endsWith("]")) host = host.substring(1, host.length() - 1);
            up = connectAny(host, port);                              // name resolved here, by the platform
            c.getOutputStream().write("HTTP/1.1 200 Connection established\r\n\r\n".getBytes("US-ASCII"));
            c.getOutputStream().flush();
            final Socket a = c, b = up;
            final AtomicInteger open = new AtomicInteger(2);
            Thread back = new Thread(new Runnable() { @Override public void run() { pump(b, a, open); } }, "connect-proxy-back");
            back.setDaemon(true);
            back.start();
            pump(a, b, open);
        } catch (Exception e) {
            note("CONNECT " + p0(c) + " failed: " + e);
            try { c.getOutputStream().write("HTTP/1.1 502 Bad Gateway\r\nConnection: close\r\n\r\n".getBytes("US-ASCII")); } catch (Exception ignore) { }
            close(c); close(up);
        }
    }

    /** Copies from one socket to the other; at EOF passes the half-close on, and closes both once both directions are done. */
    private static void pump(Socket from, Socket to, AtomicInteger open) {
        try {
            InputStream in = from.getInputStream();
            OutputStream out = to.getOutputStream();
            byte[] buf = new byte[16384];
            int n;
            while ((n = in.read(buf)) >= 0) { out.write(buf, 0, n); out.flush(); }
            try { to.shutdownOutput(); } catch (Exception e) { }
        } catch (Exception e) {
            close(from); close(to);
            return;
        }
        if (open.decrementAndGet() == 0) { close(from); close(to); }
    }

    private String p0(Socket c) { return String.valueOf(c.getRemoteSocketAddress()); }

    /** Resolves all addresses, IPv4 first, and returns the first one that connects. */
    private Socket connectAny(String host, int port) throws Exception {
        InetAddress[] all = InetAddress.getAllByName(host);
        List<InetAddress> order = new ArrayList<InetAddress>();
        for (InetAddress a : all) if (a instanceof Inet4Address) order.add(a);
        for (InetAddress a : all) if (!(a instanceof Inet4Address)) order.add(a);
        Exception last = null;
        for (InetAddress a : order) {
            Socket s = new Socket();
            try {
                s.connect(new InetSocketAddress(a, port), 8000);
                s.setTcpNoDelay(true);
                s.setKeepAlive(true);
                return s;
            } catch (Exception e) {
                last = e;
                close(s);
                note("connect " + host + ":" + port + " via " + a.getHostAddress() + " failed: " + e);
            }
        }
        throw last != null ? last : new java.net.UnknownHostException(host);
    }

    private static void close(Socket s) { try { if (s != null) s.close(); } catch (Exception e) { } }
}

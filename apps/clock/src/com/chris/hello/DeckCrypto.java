package com.chris.hello;

import org.json.JSONArray;
import org.json.JSONObject;

import javax.crypto.Mac;
import javax.crypto.spec.SecretKeySpec;
import java.security.MessageDigest;

/**
 * Signing for the Stream Deck page. Must match tools/deck-agent/deck_agent.py: the signature is HMAC-SHA256 (hex) over the
 * canonical JSON of the message without its "sig" field: keys sorted, no spaces, non-ASCII written as \\uXXXX (Python's
 * json.dumps(sort_keys=True, separators=(",", ":"))). Only strings, integers, booleans, null and arrays/objects of those occur.
 */
final class DeckCrypto {
    private DeckCrypto() {}

    static String canon(JSONObject o) throws Exception {
        StringBuilder sb = new StringBuilder();
        value(sb, o, true);
        return sb.toString();
    }

    private static void value(StringBuilder sb, Object v, boolean top) throws Exception {
        if (v == null || v == JSONObject.NULL) sb.append("null");
        else if (v instanceof Boolean) sb.append(((Boolean) v) ? "true" : "false");
        else if (v instanceof Integer || v instanceof Long) sb.append(v.toString());
        else if (v instanceof Double || v instanceof Float) {
            double d = ((Number) v).doubleValue();
            if (d != Math.rint(d) || Math.abs(d) > 9e15) throw new Exception("non-integer number");
            sb.append((long) d);
        }
        else if (v instanceof String) str(sb, (String) v);
        else if (v instanceof JSONArray) {
            JSONArray a = (JSONArray) v;
            sb.append('[');
            for (int i = 0; i < a.length(); i++) { if (i > 0) sb.append(','); value(sb, a.get(i), false); }
            sb.append(']');
        } else if (v instanceof JSONObject) {
            JSONObject o = (JSONObject) v;
            java.util.List<String> keys = new java.util.ArrayList<String>();
            java.util.Iterator<String> it = o.keys();
            while (it.hasNext()) { String k = it.next(); if (top && k.equals("sig")) continue; keys.add(k); }
            java.util.Collections.sort(keys);
            sb.append('{');
            for (int i = 0; i < keys.size(); i++) { if (i > 0) sb.append(','); str(sb, keys.get(i)); sb.append(':'); value(sb, o.get(keys.get(i)), false); }
            sb.append('}');
        } else throw new Exception("unsupported value " + v.getClass());
    }

    private static void str(StringBuilder sb, String s) {
        sb.append('"');
        for (int i = 0; i < s.length(); i++) {
            char c = s.charAt(i);
            switch (c) {
                case '"': sb.append("\\\""); break;
                case '\\': sb.append("\\\\"); break;
                case '\n': sb.append("\\n"); break;
                case '\r': sb.append("\\r"); break;
                case '\t': sb.append("\\t"); break;
                case '\b': sb.append("\\b"); break;
                case '\f': sb.append("\\f"); break;
                default:
                    if (c < 0x20 || c > 0x7e) sb.append(String.format("\\u%04x", (int) c)); else sb.append(c);
            }
        }
        sb.append('"');
    }

    static String sign(String secret, JSONObject o) throws Exception {
        Mac m = Mac.getInstance("HmacSHA256");
        m.init(new SecretKeySpec(secret.getBytes("UTF-8"), "HmacSHA256"));
        byte[] d = m.doFinal(canon(o).getBytes("UTF-8"));
        StringBuilder h = new StringBuilder();
        for (byte b : d) h.append(String.format("%02x", b & 0xff));
        return h.toString();
    }

    static boolean verify(String secret, JSONObject o) {
        try {
            String sig = o.optString("sig", "");
            return sig.length() == 64 && MessageDigest.isEqual(sig.getBytes("UTF-8"), sign(secret, o).getBytes("UTF-8"));
        } catch (Exception e) { return false; }
    }
}

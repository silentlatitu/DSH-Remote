// SPDX-License-Identifier: Apache-2.0
package com.dsh.remote;

import java.io.ByteArrayOutputStream;
import java.nio.ByteBuffer;
import java.nio.charset.StandardCharsets;
import javax.crypto.Mac;
import javax.crypto.spec.SecretKeySpec;

final class Totp {
    static String now(String secret) {
        if (secret == null || secret.isEmpty()) return "";
        try {
            String normalized = secret.trim().replace(" ", "").toUpperCase();
            byte[] key = base32(normalized);
            long counter = System.currentTimeMillis() / 30000;
            byte[] message = ByteBuffer.allocate(8).putLong(counter).array();
            Mac mac = Mac.getInstance("HmacSHA1"); mac.init(new SecretKeySpec(key, "HmacSHA1"));
            byte[] digest = mac.doFinal(message); int offset = digest[digest.length - 1] & 15;
            int value = ((digest[offset] & 0x7f) << 24) | ((digest[offset + 1] & 255) << 16) | ((digest[offset + 2] & 255) << 8) | (digest[offset + 3] & 255);
            return String.format(java.util.Locale.ROOT, "%06d", value % 1000000);
        } catch (Exception error) { return ""; }
    }

    private static byte[] base32(String value) {
        String alphabet = "ABCDEFGHIJKLMNOPQRSTUVWXYZ234567";
        ByteArrayOutputStream out = new ByteArrayOutputStream(); int bits = 0, current = 0;
        for (char c : value.toCharArray()) {
            int index = alphabet.indexOf(c); if (index < 0) continue;
            current = (current << 5) | index; bits += 5;
            if (bits >= 8) { out.write((current >> (bits - 8)) & 255); bits -= 8; current &= (1 << bits) - 1; }
        }
        return out.toByteArray();
    }
}

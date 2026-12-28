// SPDX-License-Identifier: Apache-2.0
package com.dsh.remote;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.IOException;
import java.math.BigInteger;
import java.net.DatagramPacket;
import java.net.DatagramSocket;
import java.net.InetAddress;
import java.net.InterfaceAddress;
import java.net.NetworkInterface;
import java.net.SocketTimeoutException;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.security.SecureRandom;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Enumeration;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

import javax.crypto.Mac;
import javax.crypto.spec.SecretKeySpec;

/**
 * LAN UDP broadcast discovery for the DSH Remote bridge (protocol v2).
 *
 * The probe carries an ephemeral Diffie-Hellman public value; the bridge
 * answers with an encrypted announce (AES-free HMAC-SHA256 stream) so the
 * advertised physical NIC MAC and one-time pairing token never travel in
 * clear text.
 */
final class LanDiscovery {
    static final int PORT = 8771;
    private static final int MAX_PACKET = 4096;
    private static final int PUBLIC_BYTES = 256;
    private static final int NONCE_BYTES = 16;
    private static final int TAG_BYTES = 32;
    private static final BigInteger PRIME = new BigInteger(
            "FFFFFFFFFFFFFFFFC90FDAA22168C234C4C6628B80DC1CD129024E088A67CC74"
            + "020BBEA63B139B22514A08798E3404DDEF9519B3CD3A431B302B0A6DF25F1437"
            + "4FE1356D6D51C245E485B576625E7EC6F44C42E9A637ED6B0BFF5CB6F406B7ED"
            + "EE386BFB5A899FA5AE9F24117C4B1FE649286651ECE45B3DC2007CB8A163BF05"
            + "98DA48361C55D39A69163FA8FD24CF5F83655D23DCA3AD961C62F356208552BB"
            + "9ED529077096966D670C354E4ABC9804F1746C08CA18217C32905E462E36CE3B"
            + "E39E772C180E86039B2783A2EC07A28FB5C55DF06F4C52C9DE2BCBF695581718"
            + "3995497CEA956AE515D2261898FA051015728E5A8AACAA68FFFFFFFFFFFFFFFF", 16);
    private static final BigInteger GENERATOR = BigInteger.valueOf(2);
    private static final BigInteger TWO = BigInteger.valueOf(2);

    static final class Device {
        String name = "";
        String mac = "";
        String url = "";
        String token = "";
        String version = "";
        int port = 8770;
    }

    private LanDiscovery() { }

    /** Broadcast an encrypted probe and return every bridge that answered within timeoutMs. */
    static List<Device> scan(int timeoutMs) throws IOException {
        Map<String, Device> found = new LinkedHashMap<>();
        try (DatagramSocket socket = new DatagramSocket()) {
            socket.setBroadcast(true);
            socket.setSoTimeout(250);
            BigInteger privateKey = new BigInteger(256, new SecureRandom()).setBit(255).setBit(0);
            String pub = GENERATOR.modPow(privateKey, PRIME).toString(16);
            byte[] probe = ("{\"type\":\"dsh-remote-discover\",\"v\":2,\"pub\":\"" + pub + "\"}")
                    .getBytes(StandardCharsets.UTF_8);
            for (InetAddress target : broadcastTargets()) {
                try {
                    socket.send(new DatagramPacket(probe, probe.length, target, PORT));
                } catch (IOException ignored) { }
            }
            long deadline = System.currentTimeMillis() + timeoutMs;
            byte[] buffer = new byte[MAX_PACKET];
            while (System.currentTimeMillis() < deadline) {
                DatagramPacket packet = new DatagramPacket(buffer, buffer.length);
                try {
                    socket.receive(packet);
                } catch (SocketTimeoutException idle) {
                    continue;
                }
                Device device;
                try {
                    device = parse(packet, privateKey);
                } catch (Exception bad) {
                    device = null;
                }
                if (device != null) {
                    found.put(device.mac.isEmpty() ? device.url : device.mac, device);
                }
            }
        }
        return new ArrayList<>(found.values());
    }

    private static List<InetAddress> broadcastTargets() {
        List<InetAddress> targets = new ArrayList<>();
        try {
            targets.add(InetAddress.getByName("255.255.255.255"));
            Enumeration<NetworkInterface> interfaces = NetworkInterface.getNetworkInterfaces();
            while (interfaces != null && interfaces.hasMoreElements()) {
                NetworkInterface ni = interfaces.nextElement();
                if (!ni.isUp() || ni.isLoopback()) continue;
                for (InterfaceAddress address : ni.getInterfaceAddresses()) {
                    InetAddress broadcast = address.getBroadcast();
                    if (broadcast != null && !targets.contains(broadcast)) targets.add(broadcast);
                }
            }
        } catch (Exception ignored) { }
        return targets;
    }

    private static Device parse(DatagramPacket packet, BigInteger privateKey) throws Exception {
        String text = new String(packet.getData(), packet.getOffset(), packet.getLength(), StandardCharsets.UTF_8);
        JSONObject envelope = new JSONObject(text);
        if (!"dsh-remote-announce".equals(envelope.optString("type")) || envelope.optInt("v") != 2) return null;
        BigInteger peer = new BigInteger(envelope.getString("pub"), 16);
        if (peer.compareTo(TWO) <= 0 || peer.compareTo(PRIME.subtract(BigInteger.ONE)) >= 0) return null;
        byte[] shared = fixed(peer.modPow(privateKey, PRIME));
        byte[] key = MessageDigest.getInstance("SHA-256").digest(shared);
        byte[] blob = hexToBytes(envelope.getString("body"));
        if (blob.length < NONCE_BYTES + TAG_BYTES) return null;
        byte[] nonce = Arrays.copyOfRange(blob, 0, NONCE_BYTES);
        byte[] cipher = Arrays.copyOfRange(blob, NONCE_BYTES, blob.length - TAG_BYTES);
        byte[] tag = Arrays.copyOfRange(blob, blob.length - TAG_BYTES, blob.length);
        byte[] expected = hmac(key, concat(nonce, cipher));
        if (!MessageDigest.isEqual(expected, tag)) return null;
        byte[] plain = xor(cipher, keystream(key, nonce, cipher.length));
        JSONObject json = new JSONObject(new String(plain, StandardCharsets.UTF_8));

        Device device = new Device();
        device.name = json.optString("name", "");
        device.mac = json.optString("mac", "");
        device.token = json.optString("token", "");
        device.version = json.optString("version", "");
        device.port = json.optInt("port", 8770);
        // The packet source is the interface address that actually reaches us,
        // so prefer it over the advertised list (which may include virtual
        // adapter addresses the phone cannot route to).
        String source = packet.getAddress() == null ? "" : packet.getAddress().getHostAddress();
        if (!source.isEmpty()) {
            device.url = "http://" + source + ":" + device.port;
        } else {
            device.url = json.optString("url", "");
            if (device.url.isEmpty()) {
                JSONArray servers = json.optJSONArray("servers");
                if (servers != null && servers.length() > 0) device.url = servers.optString(0, "");
            }
        }
        return device.url.isEmpty() ? null : device;
    }

    private static byte[] fixed(BigInteger value) {
        byte[] raw = value.toByteArray();
        byte[] out = new byte[PUBLIC_BYTES];
        int copy = Math.min(raw.length, PUBLIC_BYTES);
        System.arraycopy(raw, raw.length - copy, out, PUBLIC_BYTES - copy, copy);
        return out;
    }

    private static byte[] hmac(byte[] key, byte[] data) throws Exception {
        Mac mac = Mac.getInstance("HmacSHA256");
        mac.init(new SecretKeySpec(key, "HmacSHA256"));
        return mac.doFinal(data);
    }

    private static byte[] keystream(byte[] key, byte[] nonce, int length) throws Exception {
        byte[] out = new byte[length];
        int offset = 0;
        for (int counter = 0; offset < length; counter++) {
            byte[] input = new byte[nonce.length + 4];
            System.arraycopy(nonce, 0, input, 0, nonce.length);
            input[nonce.length] = (byte) (counter >>> 24);
            input[nonce.length + 1] = (byte) (counter >>> 16);
            input[nonce.length + 2] = (byte) (counter >>> 8);
            input[nonce.length + 3] = (byte) counter;
            byte[] block = hmac(key, input);
            int take = Math.min(block.length, length - offset);
            System.arraycopy(block, 0, out, offset, take);
            offset += take;
        }
        return out;
    }

    private static byte[] xor(byte[] left, byte[] right) {
        byte[] out = new byte[left.length];
        for (int i = 0; i < left.length; i++) out[i] = (byte) (left[i] ^ right[i]);
        return out;
    }

    private static byte[] concat(byte[] left, byte[] right) {
        byte[] out = new byte[left.length + right.length];
        System.arraycopy(left, 0, out, 0, left.length);
        System.arraycopy(right, 0, out, left.length, right.length);
        return out;
    }

    private static byte[] hexToBytes(String hex) {
        int length = hex.length();
        if ((length & 1) != 0) throw new IllegalArgumentException("odd hex");
        byte[] out = new byte[length / 2];
        for (int i = 0; i < length; i += 2) {
            out[i / 2] = (byte) Integer.parseInt(hex.substring(i, i + 2), 16);
        }
        return out;
    }
}

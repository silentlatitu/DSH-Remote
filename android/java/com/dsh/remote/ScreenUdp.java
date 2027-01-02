// SPDX-License-Identifier: Apache-2.0
package com.dsh.remote;

import android.os.SystemClock;
import java.net.DatagramPacket;
import java.net.DatagramSocket;
import java.net.InetAddress;
import java.net.InetSocketAddress;
import java.net.SocketTimeoutException;
import java.nio.ByteBuffer;
import java.nio.ByteOrder;
import java.nio.charset.StandardCharsets;
import org.json.JSONObject;

/**
 * LAN-only UDP screen receiver for the casting page.
 *
 * <p>The bridge (port 8772) pushes JPEG frames as datagrams of at most 1216
 * bytes. Each datagram starts with a 16-byte big-endian header: magic "DSHS",
 * frameId (uint32), chunkIndex (uint16), chunkCount (uint16), frameLen
 * (uint32). Complete frames are delivered to {@link Listener#onFrame(byte[])}
 * on this class's receiver thread. Subscriptions are re-sent every 1.5 s as a
 * heartbeat and immediately when the capture parameters change; the bridge
 * drops us after 5 s without one. The HTTP screenshot loop in MainActivity
 * stays alive as a fallback when UDP stops delivering for a second.
 *
 * <p>This transport only talks to a LAN address; tunnel (public) endpoints are
 * never used for UDP by MainActivity.
 */
final class ScreenUdp {
    interface Listener { void onFrame(byte[] jpeg); }

    static final int DEFAULT_PORT = 8772;
    static final int HEADER_SIZE = 16;
    static final int MAX_CHUNK = 1200;
    static final int MAX_FRAME_BYTES = 16 * 1024 * 1024;
    static final long HEARTBEAT_MS = 1500;
    private static final int MAGIC = 0x44534853; // "DSHS"

    private final InetAddress host;
    private final int port;
    private final String token;
    private final Listener listener;
    private final DatagramSocket socket;
    private final Object lock = new Object();
    private volatile boolean running;
    private Thread thread;
    private JSONObject pending; // guarded by lock
    private boolean dirty = true; // guarded by lock
    private volatile long lastFrameAt; // elapsedRealtime, 0 = never
    private volatile long frameCount;
    private int assemblyId = -1;
    private int assemblyCount;
    private int assemblyLength;
    private int assemblyReceived;
    private byte[][] assemblyParts;

    ScreenUdp(String host, int port, String token, JSONObject params, Listener listener) throws Exception {
        this.host = InetAddress.getByName(host);
        this.port = port;
        this.token = token == null ? "" : token;
        this.listener = listener;
        synchronized (lock) { this.pending = new JSONObject(params.toString()); }
        DatagramSocket created = new DatagramSocket();
        try {
            created.setSoTimeout(200);
            created.connect(new InetSocketAddress(this.host, port));
        } catch (Exception error) {
            created.close();
            throw error;
        }
        this.socket = created;
    }

    void start() {
        if (running) return;
        running = true;
        thread = new Thread(this::run, "dsh-screen-udp");
        thread.setDaemon(true);
        thread.start();
    }

    void stop() {
        running = false;
        try { socket.close(); } catch (Exception ignored) { }
        Thread current = thread;
        if (current != null && current != Thread.currentThread()) {
            try { current.join(500); } catch (InterruptedException ignored) { Thread.currentThread().interrupt(); }
        }
    }

    /** Desired capture parameters (zoom/crop aware); resent at once when they change. */
    void update(JSONObject params) {
        JSONObject copy;
        try { copy = new JSONObject(params.toString()); } catch (Exception error) { return; }
        synchronized (lock) {
            if (pending != null && pending.toString().equals(copy.toString())) return;
            pending = copy;
            dirty = true;
        }
    }

    /** Milliseconds since the last complete UDP frame (Long.MAX_VALUE before the first). */
    long lastFrameAge() {
        long at = lastFrameAt;
        return at == 0 ? Long.MAX_VALUE : Math.max(0, SystemClock.elapsedRealtime() - at);
    }

    long frames() { return frameCount; }

    private void run() {
        byte[] buffer = new byte[2048];
        long lastSentAt = 0;
        while (running) {
            try {
                long now = SystemClock.elapsedRealtime();
                JSONObject payload = null;
                synchronized (lock) {
                    if (dirty) { dirty = false; payload = pending; }
                    else if (pending != null && now - lastSentAt >= HEARTBEAT_MS) payload = pending;
                }
                if (payload != null) {
                    JSONObject message = new JSONObject(payload.toString());
                    message.put("type", "screen-sub");
                    message.put("token", token);
                    byte[] encoded = message.toString().getBytes(StandardCharsets.UTF_8);
                    socket.send(new DatagramPacket(encoded, encoded.length, host, port));
                    lastSentAt = now;
                }
                DatagramPacket packet = new DatagramPacket(buffer, buffer.length);
                socket.receive(packet);
                handlePacket(packet.getData(), packet.getOffset(), packet.getLength());
            } catch (SocketTimeoutException ignored) {
                // Heartbeat / parameter-change checks run at the top of the loop.
            } catch (Exception error) {
                if (!running) break;
                // A closed/unreachable bridge produces transient socket errors;
                // keep the heartbeat going so a restarted bridge is picked up.
                try { Thread.sleep(100); } catch (InterruptedException interrupted) { break; }
            }
        }
    }

    private void handlePacket(byte[] data, int offset, int length) {
        if (length <= HEADER_SIZE) return;
        ByteBuffer header = ByteBuffer.wrap(data, offset, HEADER_SIZE).order(ByteOrder.BIG_ENDIAN);
        int magic = header.getInt();
        if (magic != MAGIC) return;
        int frameId = header.getInt();
        int index = header.getShort() & 0xFFFF;
        int count = header.getShort() & 0xFFFF;
        int frameLen = header.getInt();
        if (count == 0 || index >= count || frameLen <= 0 || frameLen > MAX_FRAME_BYTES) return;
        if (count != (frameLen + MAX_CHUNK - 1) / MAX_CHUNK) return;
        int chunkLen = length - HEADER_SIZE;
        if (chunkLen != Math.min(MAX_CHUNK, frameLen - index * MAX_CHUNK)) return;
        if (frameId != assemblyId) {
            assemblyId = frameId;
            assemblyCount = count;
            assemblyLength = frameLen;
            assemblyParts = new byte[count][];
            assemblyReceived = 0;
        } else if (assemblyCount != count || assemblyLength != frameLen) return;
        if (assemblyParts == null || index >= assemblyParts.length || assemblyParts[index] != null) return;
        byte[] chunk = new byte[chunkLen];
        System.arraycopy(data, offset + HEADER_SIZE, chunk, 0, chunkLen);
        assemblyParts[index] = chunk;
        assemblyReceived++;
        if (assemblyReceived < assemblyCount) return;
        byte[] frame = new byte[assemblyLength];
        int position = 0;
        for (byte[] part : assemblyParts) {
            if (part == null || position + part.length > frame.length) return;
            System.arraycopy(part, 0, frame, position, part.length);
            position += part.length;
        }
        // Keep assemblyId (and the cleared parts) so late duplicates of this
        // frame are ignored; the next frameId starts a new assembly.
        assemblyParts = null;
        assemblyReceived = 0;
        if (position != frame.length) return;
        if ((frame[0] & 0xFF) != 0xFF || (frame[1] & 0xFF) != 0xD8) return;
        lastFrameAt = SystemClock.elapsedRealtime();
        frameCount++;
        try { listener.onFrame(frame); } catch (Throwable ignored) { }
    }
}

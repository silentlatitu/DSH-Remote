# SPDX-License-Identifier: Apache-2.0
"""Ephemeral Diffie-Hellman + HMAC-SHA256 stream encryption.

Used for LAN UDP discovery so the advertised MAC address (and one-time
pairing token) is never sent in clear text. Pure standard library, no
third-party crypto dependency.
"""
from __future__ import annotations

import hashlib
import hmac
import secrets

# RFC 3526 Group 14 (2048-bit MODP), generator 2.
PRIME = int(
    "FFFFFFFFFFFFFFFFC90FDAA22168C234C4C6628B80DC1CD129024E088A67CC74"
    "020BBEA63B139B22514A08798E3404DDEF9519B3CD3A431B302B0A6DF25F1437"
    "4FE1356D6D51C245E485B576625E7EC6F44C42E9A637ED6B0BFF5CB6F406B7ED"
    "EE386BFB5A899FA5AE9F24117C4B1FE649286651ECE45B3DC2007CB8A163BF05"
    "98DA48361C55D39A69163FA8FD24CF5F83655D23DCA3AD961C62F356208552BB"
    "9ED529077096966D670C354E4ABC9804F1746C08CA18217C32905E462E36CE3B"
    "E39E772C180E86039B2783A2EC07A28FB5C55DF06F4C52C9DE2BCBF695581718"
    "3995497CEA956AE515D2261898FA051015728E5A8AACAA68FFFFFFFFFFFFFFFF", 16)
GENERATOR = 2
KEY_BYTES = 32
TAG_BYTES = 32
NONCE_BYTES = 16
PUBLIC_BYTES = 256


def _fixed(value: int, size: int = PUBLIC_BYTES) -> bytes:
    return value.to_bytes(size, "big")


def generate_keypair() -> tuple[int, int]:
    private = secrets.randbits(256) | (1 << 255) | 1
    public = pow(GENERATOR, private, PRIME)
    return private, public


def derive_key(shared: int) -> bytes:
    return hashlib.sha256(_fixed(shared)).digest()


def public_hex(value: int) -> str:
    return format(value, "x")


def parse_public_hex(text: str) -> int:
    value = int(text, 16)
    if not 1 < value < PRIME - 1:
        raise ValueError("invalid public value")
    return value


def keystream(key: bytes, nonce: bytes, length: int) -> bytes:
    out = bytearray()
    counter = 0
    while len(out) < length:
        out.extend(hmac.new(key, nonce + counter.to_bytes(4, "big"), hashlib.sha256).digest())
        counter += 1
    return bytes(out[:length])


def seal(key: bytes, plaintext: bytes) -> bytes:
    nonce = secrets.token_bytes(NONCE_BYTES)
    stream = keystream(key, nonce, len(plaintext))
    cipher = bytes(a ^ b for a, b in zip(plaintext, stream))
    tag = hmac.new(key, nonce + cipher, hashlib.sha256).digest()
    return nonce + cipher + tag


def open_sealed(key: bytes, blob: bytes) -> bytes:
    if len(blob) < NONCE_BYTES + TAG_BYTES:
        raise ValueError("sealed payload too short")
    nonce = blob[:NONCE_BYTES]
    cipher = blob[NONCE_BYTES:-TAG_BYTES]
    tag = blob[-TAG_BYTES:]
    expected = hmac.new(key, nonce + cipher, hashlib.sha256).digest()
    if not hmac.compare_digest(expected, tag):
        raise ValueError("bad tag")
    stream = keystream(key, nonce, len(cipher))
    return bytes(a ^ b for a, b in zip(cipher, stream))

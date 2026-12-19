# SPDX-License-Identifier: Apache-2.0
"""Small QR Code generator (byte mode, error correction M), SVG output."""
from __future__ import annotations

import base64


_ECC = [-1, 10, 16, 26, 18, 24, 16, 18, 22, 22, 26, 30, 22, 22, 24, 24, 28, 28, 26, 26, 26, 26, 28, 28, 28, 28, 28, 28, 28, 28, 28, 28, 28, 28, 28, 28, 28, 28, 28, 28, 28]
_BLOCKS = [-1, 1, 1, 1, 2, 2, 4, 4, 4, 5, 5, 5, 8, 9, 9, 10, 10, 11, 13, 14, 16, 17, 17, 18, 20, 21, 23, 25, 26, 28, 29, 31, 33, 35, 37, 38, 40, 43, 45, 47, 49]


def _raw_modules(version: int) -> int:
    result = (16 * version + 128) * version + 64
    if version >= 2:
        align = version // 7 + 2
        result -= (25 * align - 10) * align - 55
    if version >= 7:
        result -= 36
    return result


def _capacity(version: int) -> int:
    return _raw_modules(version) // 8 - _ECC[version] * _BLOCKS[version]


def _reed_solomon_divisor(degree: int) -> list[int]:
    result = [0] * (degree - 1) + [1]
    root = 1
    for _ in range(degree):
        for j in range(degree):
            result[j] = _gf_multiply(result[j], root)
            if j + 1 < degree:
                result[j] ^= result[j + 1]
        root = _gf_multiply(root, 0x02)
    return result


def _gf_multiply(x: int, y: int) -> int:
    result = 0
    for i in range(7, -1, -1):
        result = ((result << 1) ^ ((result >> 7) * 0x11D)) & 0xFF
        result ^= ((y >> i) & 1) * x
    return result


def _reed_solomon_remainder(data: list[int], divisor: list[int]) -> list[int]:
    result = [0] * len(divisor)
    for byte in data:
        factor = byte ^ result.pop(0)
        result.append(0)
        for i, coefficient in enumerate(divisor):
            result[i] ^= _gf_multiply(coefficient, factor)
    return result


class _Bits:
    def __init__(self) -> None:
        self.values: list[int] = []

    def append(self, value: int, length: int) -> None:
        self.values.extend((value >> i) & 1 for i in range(length - 1, -1, -1))


class QrCode:
    def __init__(self, text: str) -> None:
        self.data = text.encode("utf-8")
        version = next((v for v in range(1, 41) if 4 + (8 if v < 10 else 16) + len(self.data) * 8 <= _capacity(v) * 8), None)
        if version is None:
            raise ValueError("QR data is too long")
        self.version = version
        self.size = version * 4 + 17
        self.modules = [[False] * self.size for _ in range(self.size)]
        self.function = [[False] * self.size for _ in range(self.size)]
        self._draw_function_patterns()
        codewords = self._make_codewords()
        self._draw_codewords(codewords)
        self._apply_mask(0)
        self._draw_format_bits(0)

    def _make_codewords(self) -> list[int]:
        bits = _Bits()
        bits.append(4, 4)
        bits.append(len(self.data), 8 if self.version < 10 else 16)
        for byte in self.data:
            bits.append(byte, 8)
        capacity = _capacity(self.version) * 8
        bits.append(0, min(4, capacity - len(bits.values)))
        bits.append(0, -len(bits.values) % 8)
        pad = 0xEC
        while len(bits.values) < capacity:
            bits.append(pad, 8)
            pad ^= 0xEC ^ 0x11
        data = [sum(bits.values[i + j] << (7 - j) for j in range(8)) for i in range(0, len(bits.values), 8)]
        blocks = _BLOCKS[self.version]
        ecc_len = _ECC[self.version]
        raw = _raw_modules(self.version) // 8
        short_blocks = blocks - raw % blocks
        short_len = raw // blocks
        divisor = _reed_solomon_divisor(ecc_len)
        encoded: list[int] = []
        block_values: list[tuple[list[int], list[int]]] = []
        offset = 0
        for index in range(blocks):
            length = short_len - ecc_len + (0 if index < short_blocks else 1)
            part = data[offset:offset + length]
            offset += length
            block_values.append((part, _reed_solomon_remainder(part, divisor)))
        for index in range(short_len + 1):
            for block_index, (part, ecc) in enumerate(block_values):
                if index == short_len - ecc_len and block_index < short_blocks:
                    continue
                if index < len(part):
                    encoded.append(part[index])
                else:
                    base = max(len(part), short_len - ecc_len + 1)
                    encoded.append(ecc[index - base])
        return encoded

    def _set(self, x: int, y: int, dark: bool) -> None:
        self.modules[y][x] = dark
        self.function[y][x] = True

    def _finder(self, x: int, y: int) -> None:
        for dy in range(-4, 5):
            for dx in range(-4, 5):
                xx, yy = x + dx, y + dy
                if 0 <= xx < self.size and 0 <= yy < self.size:
                    self._set(xx, yy, max(abs(dx), abs(dy)) not in (2, 4))

    def _alignment(self, x: int, y: int) -> None:
        for dy in range(-2, 3):
            for dx in range(-2, 3):
                self._set(x + dx, y + dy, max(abs(dx), abs(dy)) != 1)

    def _alignment_positions(self) -> list[int]:
        if self.version == 1:
            return []
        count = self.version // 7 + 2
        step = 26 if self.version == 32 else ((self.version * 4 + count * 2 + 1) // (count * 2 - 2)) * 2
        return [6] + [self.size - 7 - (count - 2 - i) * step for i in range(count - 1)]

    def _draw_function_patterns(self) -> None:
        for i in range(self.size):
            self._set(6, i, i % 2 == 0)
            self._set(i, 6, i % 2 == 0)
        self._finder(3, 3)
        self._finder(self.size - 4, 3)
        self._finder(3, self.size - 4)
        positions = self._alignment_positions()
        for i, x in enumerate(positions):
            for j, y in enumerate(positions):
                if (i, j) not in {(0, 0), (0, len(positions) - 1), (len(positions) - 1, 0)}:
                    self._alignment(x, y)
        self._draw_format_bits(0)
        if self.version >= 7:
            rem = self.version
            for _ in range(12):
                rem = (rem << 1) ^ ((rem >> 11) * 0x1F25)
            bits = self.version << 12 | rem
            for i in range(18):
                bit = (bits >> i) & 1 != 0
                a = self.size - 11 + i % 3
                b = i // 3
                self._set(a, b, bit)
                self._set(b, a, bit)

    def _draw_format_bits(self, mask: int) -> None:
        data = mask  # Error correction M has format indicator 00.
        rem = data
        for _ in range(10):
            rem = (rem << 1) ^ ((rem >> 9) * 0x537)
        bits = ((data << 10) | rem) ^ 0x5412
        for i in range(6):
            self._set(8, i, (bits >> i) & 1 != 0)
        self._set(8, 7, (bits >> 6) & 1 != 0)
        self._set(8, 8, (bits >> 7) & 1 != 0)
        self._set(7, 8, (bits >> 8) & 1 != 0)
        for i in range(9, 15):
            self._set(14 - i, 8, (bits >> i) & 1 != 0)
        for i in range(8):
            self._set(self.size - 1 - i, 8, (bits >> i) & 1 != 0)
        for i in range(8, 15):
            self._set(8, self.size - 15 + i, (bits >> i) & 1 != 0)
        self._set(8, self.size - 8, True)

    def _draw_codewords(self, data: list[int]) -> None:
        bit_index = 0
        right = self.size - 1
        while right >= 1:
            if right == 6:
                right = 5
            for vertical in range(self.size):
                for j in range(2):
                    x = right - j
                    upward = (right + 1) & 2 == 0
                    y = self.size - 1 - vertical if upward else vertical
                    if not self.function[y][x] and bit_index < len(data) * 8:
                        self.modules[y][x] = ((data[bit_index >> 3] >> (7 - (bit_index & 7))) & 1) != 0
                        bit_index += 1
            right -= 2

    def _apply_mask(self, mask: int) -> None:
        for y in range(self.size):
            for x in range(self.size):
                if not self.function[y][x]:
                    invert = False
                    if mask == 0:
                        invert = (x + y) % 2 == 0
                    self.modules[y][x] ^= invert

    def svg(self, border: int = 4) -> str:
        dimension = self.size + border * 2
        path = []
        for y in range(self.size):
            for x in range(self.size):
                if self.modules[y][x]:
                    path.append(f"M{x + border},{y + border}h1v1h-1z")
        return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {dimension} {dimension}" '
                f'shape-rendering="crispEdges"><rect width="100%" height="100%" fill="#fff"/>'
                f'<path d="{"".join(path)}" fill="#000"/></svg>')

    def data_uri(self) -> str:
        return "data:image/svg+xml;base64," + base64.b64encode(self.svg().encode()).decode("ascii")


def make_svg(text: str) -> str:
    return QrCode(text).svg()

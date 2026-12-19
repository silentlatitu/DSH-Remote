# SPDX-License-Identifier: Apache-2.0
"""Normalize the COFF timestamp of a native PE executable."""
from __future__ import annotations

from pathlib import Path
import struct
import sys

path = Path(sys.argv[1])
data = bytearray(path.read_bytes())
if len(data) < 256 or data[:2] != b"MZ":
    raise ValueError("Not a PE executable")
pe_offset = struct.unpack_from("<I", data, 0x3C)[0]
if data[pe_offset:pe_offset + 4] != b"PE\0\0":
    raise ValueError("Invalid PE signature")
struct.pack_into("<I", data, pe_offset + 8, 1767225600)
path.write_bytes(data)

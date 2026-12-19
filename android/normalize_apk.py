# SPDX-License-Identifier: Apache-2.0
"""Normalize APK ZIP entry timestamps for reproducible local builds."""
from __future__ import annotations

import os
from pathlib import Path
import sys
import zipfile


def main() -> None:
    path = Path(sys.argv[1]).resolve()
    temporary = path.with_suffix(".normalized.apk")
    with zipfile.ZipFile(path, "r") as source, zipfile.ZipFile(temporary, "w") as target:
        for info in source.infolist():
            data = source.read(info.filename)
            info.date_time = (2026, 1, 1, 0, 0, 0)
            target.writestr(info, data)
    os.replace(temporary, path)


if __name__ == "__main__":
    main()

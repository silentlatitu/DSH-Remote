# Third-party notices

## STB single-file libraries

The following files are included under `cpp/android/third_party/stb/`:

- `stb_image.h`
- `stb_image_write.h`

They are distributed under the public domain / MIT alternative license stated
in their file headers. See the headers for the full notice. They are used only
for decoding/encoding images in the optional native screenshot helper.

## ZXing core

`android/libs/zxing-core-3.5.3.jar` is from the ZXing project
(https://github.com/zxing/zxing), distributed under the Apache License 2.0.
It is used only by the Android client to decode the pairing QR code from a
photo taken with the system camera.

## QR Code generator

`bridge/qrcodegen.py` is from Project Nayuki's QR Code generator library
(https://www.nayuki.io/page/qr-code-generator-library), distributed under the
MIT License. The full copyright and license notice is in the file header.
It is used only to render the local pairing QR code.

## Not bundled

The following are **not** part of this repository or its release package:

- DeepSeek Harness desktop application (installed separately by the user).
- Cloudflare `cloudflared` (downloaded separately by the launcher if the user
  opts into a remote tunnel).
- Python runtime (installed separately or downloaded by the launcher).
- `dsh-whale-widget`, `dshpet-dshwe`, and their artwork/sound assets.
- DeepSeek / OpenCode accounts, API keys, or service credentials.

## Project code

Project-owned source code is under the MIT License in `LICENSE`.

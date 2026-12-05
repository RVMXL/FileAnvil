# FileAnvil 0.3.6 — fix for the OCR language pack update

[Русский](https://github.com/RVMXL/FileAnvil/blob/main/docs/RELEASE-0.3.6.ru.md) | English

FileAnvil 0.3.6 is a patch release that fixes a crash introduced by the
0.3.5 model upgrade. No new features.

## What happened

In 0.3.5 the recognition model changed to PP-OCRv5, and the character
dictionary is now unpacked from the new model's config into a neighbouring
`.txt` file when the OCR engine is first built. On machines where the
previous language pack was installed, an old dictionary file with the same
name was already present — the engine builder reused it as is instead of
unpacking the new one. The old dictionary is much shorter than the new
model's character set, so the text decoder ran past the end of the list and
OCR failed with **"list index out of range"** on the very first page.

## What changed in 0.3.6

- The dictionary is verified against the model config on every engine
  build and rewritten automatically on mismatch — a stale file from the
  previous pack can no longer be used.
- A corrupted pack (config without an embedded dictionary) now raises a
  clear error message instead of a crash.

## Updating

Install FileAnvil 0.3.6 over the existing one. **Reinstalling the OCR
language pack is not required** — the pack files already on disk are
correct; the app will simply unpack the right dictionary from them on the
next OCR run.

## Download

| File | What it is |
| --- | --- |
| `FileAnvil-0.3.6-win64-setup.exe` | Windows installer (x64): run → next → done |
| `SHA256SUMS.txt` | SHA-256 checksum of the installer |
| Source code (zip / tar.gz) | Attached by GitHub automatically |

Requirements: Windows 10/11 (WebView2 — a part of the system; the installer
checks it). The OCR language pack is downloaded by the app itself on first
use. Linux/macOS: run from sources — `pip install -r requirements.txt`,
`python main.py gui`.

Full changelog: [CHANGELOG.md](https://github.com/RVMXL/FileAnvil/blob/main/CHANGELOG.md).

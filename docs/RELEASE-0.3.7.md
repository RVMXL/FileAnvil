# FileAnvil 0.3.7 — missing OCR lines restored

[Русский](https://github.com/RVMXL/FileAnvil/blob/main/docs/RELEASE-0.3.7.ru.md) | English

FileAnvil 0.3.7 fixes a recognition defect reported on dense scanned
pages: some lines of body text were missing from the OCR result, although
they are clearly visible in the scan.

## What happened

The text detector built into the recognition library (PP-OCRv4) fails on
some dense high-resolution pages: it periodically does not detect
individual body lines at all, so their words never reach the output.
Detection parameters (scale, box thresholds) do not affect this — it is a
property of the model itself, and a different model fails on different
lines.

## What changed in 0.3.7

- The OCR language pack now ships a second detection model, PP-OCRv5
  (mobile ONNX conversion by RapidOCR, ≈5 MB; the pack grew from ≈8 to
  ≈13 MB).
- The boxes of both detectors are merged before text assembly: strong
  primary detections suppress duplicates, weak ones (garbage reading of a
  visible line) are replaced with the second model's reading, and lines
  uncovered by the primary detector are recognized and added. This works
  for all output formats (text, Word, searchable PDF). Any failure of the
  second detector leaves the primary result untouched.
- Without the updated pack (no second model) recognition works exactly as
  in 0.3.6.

## Updating

Install FileAnvil 0.3.7 over the existing one. On the first OCR run the
app itself will offer to download the updated language pack (≈13 MB) —
one click, then recognition continues as usual.

## Download

| File | What it is |
| --- | --- |
| `FileAnvil-0.3.7-win64-setup.exe` | Windows installer (x64): run → next → done |
| `SHA256SUMS.txt` | SHA-256 checksum of the installer |
| Source code (zip / tar.gz) | Attached by GitHub automatically |

Requirements: Windows 10/11 (WebView2 — a part of the system; the
installer checks it). The OCR language pack is downloaded by the app
itself on first use. Linux/macOS: run from sources —
`pip install -r requirements.txt`, `python main.py gui`.

Full changelog: [CHANGELOG.md](https://github.com/RVMXL/FileAnvil/blob/main/CHANGELOG.md).

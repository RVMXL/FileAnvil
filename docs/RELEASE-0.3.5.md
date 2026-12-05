# FileAnvil 0.3.5 — OCR: PP-OCRv5 recognition model

[Русский](https://github.com/RVMXL/FileAnvil/blob/main/docs/RELEASE-0.3.5.ru.md) | English

FileAnvil 0.3.5 is a patch release: the OCR recognition model is upgraded
from PP-OCRv3 to PP-OCRv5. No new features.

## What changed

- **The recognition model is PP-OCRv5 now** (cyrillic mobile version,
  official ONNX conversion by PaddlePaddle). Compared to PP-OCRv3 it reads
  small caps letterheads noticeably better, puts spaces inside lines where
  words used to glue together, and confuses capitals and Latin look-alikes
  much less often. The difference is largest on compressed and blurry
  scans — the typical "scan a paper form" case.
- **The character dictionary is embedded in the model config** and is
  unpacked automatically when the engine is first built; the pack no
  longer ships a separate dictionary file. Pack size: ≈8 MB.
- **One-time reinstall of the language pack.** The new pack is
  incompatible with the previous one: on first launch the app will offer
  to reinstall the OCR language pack (≈8 MB, one click, "Zero Setup" as
  usual). The old model files in the `models` folder
  (`cyrillic_PP-OCRv3_rec.onnx`, `cyrillic_dict.txt`) are no longer used
  and can be deleted.

Still by design: areas covered by black marker bars are unreadable (OCR
cannot extract what is not on the image), and handwritten notes are not
supported by the recognition model.

## Download

| File | What it is |
| --- | --- |
| `FileAnvil-0.3.5-win64-setup.exe` | Windows installer (x64): run → next → done |
| `SHA256SUMS.txt` | SHA-256 checksum of the installer |
| Source code (zip / tar.gz) | Attached by GitHub automatically |

Requirements: Windows 10/11 (WebView2 — a part of the system; the installer
checks it). The OCR language pack is downloaded by the app itself on first
use. Linux/macOS: run from sources — `pip install -r requirements.txt`,
`python main.py gui`.

Full changelog: [CHANGELOG.md](https://github.com/RVMXL/FileAnvil/blob/main/CHANGELOG.md).

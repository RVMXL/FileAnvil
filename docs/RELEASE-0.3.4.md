# FileAnvil 0.3.4 — OCR: reading order and clean text

[Русский](https://github.com/RVMXL/FileAnvil/blob/main/docs/RELEASE-0.3.4.ru.md) | English

FileAnvil 0.3.4 is a patch release: the OCR result is now assembled into
text properly — correct reading order, word spacing, no Latin look-alikes
in Russian words, less noise. No new features.

## What changed

- **Two-column layouts are read in the right order.** Boxes were joined in
  raw detection order, so a typical letterhead — own block on the left,
  addressee on the right — was read line-by-line across both columns:
  "Казанский / предприятий в научно- / энЕргЕТичЕСкиЙ / уНивЕрситеТ". The
  page is now assembled by a recursive XY-cut (horizontal bands → columns
  inside a band → rows), so the left block is read fully before the right
  one, and a plain page keeps its top-to-bottom order.
- **Words are no longer glued together.** Boxes on the same visual line are
  clustered by vertical overlap and joined with a space decided by the
  distance between boxes: "который принадлежат" instead of
  "которыйпринадлежат".
- **Latin look-alikes inside Russian words are fixed.** The RU+EN model
  often returns Latin letters in Cyrillic words ("MIHИCTEPCTBO",
  "texничeской", "VНИВЕРСИТЕТ"). Words containing both scripts are
  normalized to Cyrillic; purely Latin tokens (E-mail, kgeu.ru, http) are
  left untouched.
- **Garbage lines are filtered.** Boxes with confidence below 0.30 are
  dropped from both the document text and the invisible layer of
  searchable PDF — scraps of stamps, signatures and blacked-out fragments
  no longer produce lines of noise characters.

Note: areas covered by black marker bars (data you hide) remain unreadable
by design — OCR produces nothing meaningful there. Handwritten notes are
not supported by the recognition model.

## Download

| File | What it is |
| --- | --- |
| `FileAnvil-0.3.4-win64-setup.exe` | Windows installer (x64): run → next → done |
| `SHA256SUMS.txt` | SHA-256 checksum of the installer |
| Source code (zip / tar.gz) | Attached by GitHub automatically |

Requirements: Windows 10/11 (WebView2 — a part of the system; the installer
checks it). The OCR language pack (RU+EN, ≈9 MB) is downloaded by the app
itself on first use ("Zero Setup"). Linux/macOS: run from sources —
`pip install -r requirements.txt`, `python main.py gui`.

Full changelog: [CHANGELOG.md](https://github.com/RVMXL/FileAnvil/blob/main/CHANGELOG.md).

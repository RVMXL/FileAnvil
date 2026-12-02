# FileAnvil 0.3.2 — start-up polish

[Русский](https://github.com/RVMXL/FileAnvil/blob/main/docs/RELEASE-0.3.2.ru.md) | English

FileAnvil 0.3.2 is a patch release: two start-up fixes, no new features.

## What changed

- **Dark theme starts dark from the very first pixel.** A plain white
  background was still visible for a fraction of a second before the dark
  interface appeared: WebView2 paints white until the page's own background
  arrives. The window is now created with the background color taken from
  the saved theme in `settings.json` (read synchronously before the window
  is created; the values mirror the interface's own `--bg` colors), so the
  pre-paint background matches the theme — dark starts dark, no flash. On
  the very first run (nothing saved yet) the light default is used, as
  before.
- **No console windows flash at start.** FFmpeg/Pandoc/typst are console
  programs, and in the windowed build Windows showed a console window for
  a fraction of a second each time an engine was launched — the start-up
  module check probes every installed module (two modules → two flashes),
  and a conversion flashed one more. All child processes are now started
  with `CREATE_NO_WINDOW`, so nothing console-like ever appears.

## Download

| File | What it is |
| --- | --- |
| `FileAnvil-0.3.2-win64-setup.exe` | Windows installer (x64): run → next → done |
| `SHA256SUMS.txt` | SHA-256 checksum of the installer |
| Source code (zip / tar.gz) | Attached by GitHub automatically |

Requirements: Windows 10/11 (WebView2 — a part of the system; the installer
checks it). After installation FFmpeg/Pandoc/OCR pack are downloaded by the
app itself on first use (≈90 MB, ≈35 MB, ≈9 MB — "Zero Setup") into the
installation folder. Linux/macOS: run from sources —
`pip install -r requirements.txt`, `python main.py gui`.

Full changelog: [CHANGELOG.md](https://github.com/RVMXL/FileAnvil/blob/main/CHANGELOG.md).

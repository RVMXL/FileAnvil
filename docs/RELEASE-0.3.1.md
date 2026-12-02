# FileAnvil 0.3.1 — interface fixes

[Русский](https://github.com/RVMXL/FileAnvil/blob/main/docs/RELEASE-0.3.1.ru.md) | English

FileAnvil 0.3.1 is a patch release: two fixes reported on 0.3.0, no new
features.

## What changed

- **Fixed: light-theme flash on start.** The app opened in the light theme
  and switched to the saved dark theme a couple of seconds later. pywebview
  ran in its default private mode — the WebView2 profile lived in memory and
  localStorage was empty on every start, so the saved theme arrived from the
  Python side only after the interface had already been rendered. The window
  now runs with a persistent profile (`private_mode=False`; pywebview keeps
  it in `%APPDATA%\pywebview` — the install folder is never written to), and
  `index.html` applies the saved theme from localStorage before the first
  paint. On the very first run (nothing saved yet) the theme still comes
  from the bridge, as before.
- **Fixed: the module manager no longer breaks on a long version string.**
  The first line of `ffmpeg -version` includes build info and copyright
  ("… Copyright (c) 2000-2026 the FFmpeg developers"). Shown as is, the
  no-wrap status line overflowed the manager window (a horizontal scrollbar
  appeared) and squeezed the module title into a narrow column. The version
  string is now trimmed at the source (the copyright tail is cut, length is
  capped), the status text wraps inside its row, and the manager window
  hides horizontal overflow — no scrollbar in any case.

## Download

| File | What it is |
| --- | --- |
| `FileAnvil-0.3.1-win64-setup.exe` | Windows installer (x64): run → next → done |
| `SHA256SUMS.txt` | SHA-256 checksum of the installer |
| Source code (zip / tar.gz) | Attached by GitHub automatically |

Requirements: Windows 10/11 (WebView2 — a part of the system; the installer
checks it). After installation FFmpeg/Pandoc/OCR pack are downloaded by the
app itself on first use (≈90 MB, ≈35 MB, ≈9 MB — "Zero Setup") into the
installation folder. Linux/macOS: run from sources —
`pip install -r requirements.txt`, `python main.py gui`.

Full changelog: [CHANGELOG.md](https://github.com/RVMXL/FileAnvil/blob/main/CHANGELOG.md).

# FileAnvil 0.1.0 — Sprint 3: graphical interface (the finished program)

[Русский](https://github.com/RVMXL/FileAnvil/blob/main/docs/RELEASE-0.1.0.ru.md) | English

## Highlights

- **The app became a finished program** and shipped as a **portable Windows
  EXE**: the `FileAnvil-0.1.0-windows-x64.zip` asset — unpack into any
  folder, run `FileAnvil.exe`. No installation, no Python; the app has an
  icon and a proper version resource. Windows 10/11 with WebView2 (part of
  the system) is required.
  *Note (2026-12): this zip build crashed on start on some machines —
  fixed in 0.2.0, which ships the Windows installer instead.*
- **Modern GUI** (pywebview + HTML5/CSS3/Vanilla JS, no frameworks, fully
  offline): a PDF24-style Bento Grid main screen with a drag-and-drop zone
  and 15 tool tiles in 5 categories — PDF (merge, split, delete/rotate pages,
  compress, PDF↔images, protect/unprotect), images (convert, resize,
  compress), OCR "scan to text/Word", video/audio (FFmpeg), documents
  (Pandoc).
- **Context routing**: drop files on the main screen — the interface
  suggests only the operations that make sense for them.
- **One-click "Zero Setup"**: an operation that needs FFmpeg/Pandoc/the OCR
  pack opens a *"Download automatically?"* modal with the size and progress
  in percent, then **continues by itself** — the files don't need to be
  picked again. Modules are also manageable from the "Modules" tile.
- **Light/dark themes and RU/EN** (remembered in a portable `settings.json`),
  toast notifications, responsive layout; the CLI (`status`, `ensure`,
  `demo`, `ocr`, `convert-media`, `convert-doc`) is still there for
  automation.

## Assets

| File | What it is |
| --- | --- |
| `FileAnvil-0.1.0-windows-x64.zip` | Portable Windows build (x64) |
| `SHA256SUMS.txt` | SHA-256 checksum of the zip |
| Source code (zip / tar.gz) | Attached by GitHub automatically |

The build was produced by GitHub Actions on `windows-latest` (PyInstaller,
release.yml); the checksums file was generated in the same job.

## Notes

- FFmpeg/Pandoc/OCR-pack are **not** inside the zip: the app downloads them
  on first use (≈90 MB, ≈35 MB, ≈9 MB) into `bin/` and `models/` next to the
  exe — that is the Zero Setup philosophy; nothing else is ever downloaded.
- Linux/macOS: run from sources — `pip install -r requirements.txt`,
  `python main.py gui`.
- Full changelog: [CHANGELOG.md](https://github.com/RVMXL/FileAnvil/blob/main/CHANGELOG.md).

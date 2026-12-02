# FileAnvil 0.3.0 — twice as many conversions: books, tables, subtitles, typst

[Русский](https://github.com/RVMXL/FileAnvil/blob/main/docs/RELEASE-0.3.0.ru.md) | English

FileAnvil 0.3.0 implements the conversion-extension plan: 23 tools instead
of 15, eight new directions, and a fourth downloadable module (typst).
Everything stays local and offline, exactly as before.

## What changed

- **Books and documents to PDF.** EPUB, XPS/OpenXPS, FB2, comic archives
  CBZ/CBR and SVG convert to PDF with the same built-in PyMuPDF engine as
  the rest of the PDF tools — no modules needed, several books in one run.
- **Tables.** XLSX ↔ CSV/TSV/JSON (openpyxl, +0.5 MB): sheet picker for
  XLSX, auto column width on the way back, numbers restored as numbers,
  the CSV/TSV delimiter is detected from the file (semicolon exports from
  a Russian Excel are read correctly).
- **Subtitles.** SRT ↔ WebVTT ↔ SBV (the YouTube format) in any direction
  by the standard library — timestamps survive to the millisecond.
- **Images to GIF/WebP animation.** A set of pictures becomes an animation
  with adjustable pace; built with the existing Pillow, no download.
- **HEIC/HEIF and AVIF input** (photo iPhone, iOS 11+): the two plugins
  cost ~4 MB and are accepted everywhere images are — conversion, resize,
  compress, images→PDF, animation, OCR.
- **FFmpeg operations.** Trim a video/audio fragment (seconds or
  00:01:30), volume normalization (EBU R128 loudnorm, video copied without
  re-encoding), frames from video (one by timestamp or a series at a
  chosen fps), and a slideshow builder: images + optional music into MP4.
- **Pandoc formats and documents to PDF.** LaTeX (.tex), reStructuredText
  (.rst) and MediaWiki (.wiki) on output and input; the office gap closes
  with the new **typst module** (~23 MB, Apache-2.0): MD/DOCX/HTML/ODT/EPUB
  → PDF via `pandoc --pdf-engine=typst`, no LaTeX needed, Cyrillic works
  through system fonts. typst installs from the module manager like
  FFmpeg/Pandoc/OCR — also by the "Install" button added this release.
- **Fixed:** the "Height, px" caption in "Resize images" showed the raw
  key instead of the translated text.

## Download

| File | What it is |
| --- | --- |
| `FileAnvil-0.3.0-win64-setup.exe` | Windows installer (x64): run → next → done |
| `SHA256SUMS.txt` | SHA-256 checksum of the installer |
| Source code (zip / tar.gz) | Attached by GitHub automatically |

Requirements: Windows 10/11 (WebView2 — a part of the system; the installer
checks it). Built-in features (PDF, images incl. HEIC/AVIF, books→PDF,
tables, subtitles, animation) work right after installation; FFmpeg, Pandoc
and the typst engine are downloaded by the app itself on first use
(≈90 MB, ≈35 MB, ≈23 MB — "Zero Setup") into the installation folder.
Linux/macOS: run from sources — `pip install -r requirements.txt`,
`python main.py gui`.

Full changelog: [CHANGELOG.md](https://github.com/RVMXL/FileAnvil/blob/main/CHANGELOG.md).

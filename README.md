# FileAnvil

[Русский](README.ru.md) | English

A cross-platform desktop app — a *local PDF24 + FFmpeg GUI + document
converter + offline OCR* in a single window. The philosophy is **Zero Setup**:
the built-in core works out of the box without internet, while the heavy
engines (FFmpeg, Pandoc) and OCR language models are downloaded and unpacked
by the app itself — one click right from the interface, into the local
`./bin` and `./models` folders.

An offline utility: no analytics, no servers, no accounts. **Stack:**
Python 3.11+ · pywebview (native OS window) + HTML5/CSS3/Vanilla JS
(PDF24-style Bento Grid, light/dark theme, RU/EN) · PyInstaller packaging
into a single executable.

## Built-in core (out of the box, offline)

### PDF (pymupdf + pypdf)

- merge several PDFs; split by pages and ranges (`"1,3-5"`);
- delete and rotate pages (90/180/270°);
- compression in 3 levels — from lossless re-save down to a 96 dpi re-render;
- PDF ↔ images (PNG/JPG/WEBP, dpi control);
- password protection (AES-256) and password removal.

### Images (Pillow + cairosvg)

- conversion of PNG, JPG, WEBP, BMP, ICO, TIFF; SVG as input (rasterized);
  **HEIC/HEIF (iPhone photos) and AVIF** as input via pillow-heif and
  pillow-avif-plugin (0.3.0);
- resize by width/height/percent (LANCZOS);
- compression (WEBP/JPG quality + max-side limit);
- **images to GIF/WebP animation** (0.3.0): a set of pictures with a chosen
  pace (frames per second), no module download needed.

### OCR: scans and photos to text (Russian + English)

- `extract_text_from_image_or_pdf()` accepts a PDF or an image and saves the
  result as `.txt`, `.docx` or a **searchable PDF** — an invisible text layer
  over the scan (search and copy just work);
- the engine is `rapidocr_onnxruntime` (ONNX, no Tesseract installation);
  for Russian, a compact language pack `cyrillic_PP-OCRv3_rec.onnx` +
  `cyrillic_dict.txt` (≈9 MB) is downloaded on first use into `./models`;
- if the pack is missing, the core raises `NeedsModuleError` with a ready-made
  message for the install modal; the interface downloads the pack and
  continues processing.

### Books and documents to PDF (0.3.0, built-in PyMuPDF)

- EPUB, XPS/OpenXPS, FB2, comic archives CBZ/CBR and vector SVG convert to
  PDF with the same engine as the PDF tools — several files in one run.

### Tables (0.3.0, openpyxl)

- XLSX → CSV/TSV/JSON with a sheet picker; CSV/TSV/JSON → XLSX with auto
  column width; numbers restored as numbers (leading-zero codes stay text);
- the CSV/TSV delimiter is detected from the first line — Russian Excel
  semicolon exports are read correctly.

### Subtitles (0.3.0, standard library)

- SRT ↔ WebVTT ↔ SBV (YouTube) in any direction; timestamps survive to the
  millisecond, cue numbering is recalculated.

## Module manager (`engineManager.py`)

- checks for `ffmpeg(.exe)` / `pandoc(.exe)` / `typst(.exe)` in `./bin` and
  for `cyrillic_PP-OCRv3_rec.onnx` + `cyrillic_dict.txt` in `./models`;
- `describe_missing(key)` returns the data for the install modal:
  *"To recognize Russian text, the OCR language pack (≈9 MB) must be
  downloaded. Download it now?"*;
- `ensure(key, progress_cb)` downloads a module **asynchronously** (background
  thread), reports progress in percent via the callback, unpacks archives
  into `./bin` (with path traversal protection) and verifies integrity at
  the end;
- mirrors per file (gyan.dev/BtbN for FFmpeg; the official Pandoc and typst
  releases; HuggingFace + the PaddleOCR repository for the dictionary) are
  tried in order;
- a repeated `ensure` for the same module never starts a second download;
- `status()` — a "ready / not installed / version / size" summary for the
  "Modules" tile in the interface.

## Video/audio and document converter (`cliRunner.py`)

A wrapper over the CLI of the downloaded engines with a single progress
contract (same as module downloads): `CliTask` (state/percent/message/speed)
+ callback, cancellation via `cancel_event` (terminate → canceled state).

**Video/audio** (`convert_media`): mp4/mkv (libx264 CRF), webm (VP9 + Opus),
gif (palettegen/paletteuse), mp3/m4a/wav/ogg/flac; audio extraction from
video; quality 1..10 maps to CRF/-q:a/-b:a. FFmpeg runs with
`-progress pipe:1` — percent = out_time / source duration (ffprobe).

**FFmpeg operations** (0.3.0): trim by time (container kept, exact cut),
volume normalization (EBU R128 loudnorm, video copied without re-encoding),
frames (one by timestamp or a series at a chosen fps, PNG/JPG) and a
slideshow builder (images + optional music → MP4, concat demuxer).

**Documents** (`convert_document`): input md, docx, html, epub, txt, odt,
csv/tsv/json, tex/latex, rst, wiki/mediawiki; output docx, html, md, epub,
txt, rtf, odt, latex, rst, mediawiki — and **pdf** rendered through the
typst module (`pandoc --pdf-engine=typst`, 0.3.0; no LaTeX installation,
Cyrillic via system fonts). html with --standalone. When an engine is
missing, the operations raise `NeedsModuleError` — the same
"modal → one-click download → keep processing" scenario.

## Interface (Sprint 3, `ui/` + `bridge.py`)

A native pywebview window + clean HTML5/CSS3/Vanilla JS: no frameworks,
no external requests, no web fonts — the interface works fully offline.

- **Main screen** (PDF24-style Bento Grid): a large drag-and-drop zone and
  23 tool tiles in 8 categories — PDF (merge, split, delete/rotate pages,
  compress, PDF↔images, protect/unprotect), images (convert, resize,
  compress, GIF/WebP animation), books→PDF (EPUB/XPS/FB2/CBZ/SVG), OCR
  "scan to text/Word", video/audio (converter, trim, volume, frames,
  slideshow), documents (Pandoc, incl. PDF via typst), tables
  (XLSX↔CSV/TSV/JSON), subtitles (SRT/VTT/SBV).
- **Context routing**: drop files onto the main screen — the interface reads
  the extensions and suggests only the operations that make sense.
- **Tool screen**: file list + system pick dialog, an options form with
  conditional fields (fps appears only for GIF), progress with percentages
  (FFmpeg/Pandoc) or a spinner (OCR/PDF), results with "Open" / "Show in
  folder" buttons.
- **One-click Zero Setup**: if an operation needs a module that is not
  downloaded yet, a *"Download automatically?"* modal appears with the size;
  after the download (with percent progress) the operation **continues by
  itself** — no need to re-pick the files. Modules can also be managed from
  the "Modules" tile in the header: every missing module installs by its
  own "Install" button (with per-row progress), plus "Download all missing"
  and "Reinstall" buttons.
- **Themes and languages**: light/dark theme and RU/EN are remembered
  (portable `settings.json` next to the program).
- **Bridge** (`bridge.py`): every operation runs in a background thread;
  progress events reach JS via `window.__faDispatch`; cancellation is
  supported for FFmpeg/Pandoc; result names never overwrite the sources.
- **Demo mode**: `ui/index.html` can be opened in a regular browser — the
  interface switches to a preview with simulated operations (a "Demo mode"
  badge), handy for checking the layout without Python.

## Quick start

**Windows (no Python needed):** grab `FileAnvil-<version>-win64-setup.exe`
from [Releases](../../releases) and install — next, next, done. The wizard is
bilingual (EN/RU) and checks for the WebView2 Runtime on the way.

**Linux x64 / macOS (Apple Silicon, 0.4.0):** portable PyInstaller builds in
`FileAnvil-<version>-linux64.tar.gz` / `FileAnvil-<version>-macos-arm64.zip` —
unpack and run the `FileAnvil` binary inside (Linux: `sudo apt install
libcairo2` for SVG input). Android (0.5.0): `FileAnvil-<version>-<abi>.apk`
(arm64-v8a / armeabi-v7a / x86) — the full interface over a local server.
Working on Android: scan/photo OCR (Tesseract, rus+eng embedded in the
APK), PDF (merge, split, page delete/rotate, compression, PDF to images
and back), images, tables, subtitles, PDF protection. Unavailable: media
(FFmpeg), documents (Pandoc/typst), searchable_pdf and books to PDF; the
x86 build has no PDF rendering (pdfium ships only for arm64-v8a and
armeabi-v7a).

From sources:

```bash
pip install -r requirements.txt

python main.py gui                  # graphical interface (Sprint 3)
python main.py status               # which modules are already installed
python main.py demo                 # core self-check: PDF, images, OCR
python main.py smoke                # headless check of the GUI stack (CI gate)
python main.py ensure ocr_cyrillic  # download the OCR language pack (≈9 MB)
python main.py ocr scan.png --lang ru+en --out docx
python main.py convert-media video.mp4 --to mp3 --quality 8
python main.py convert-media video.mp4 --to gif --width 320 --fps 10
python main.py convert-doc notes.md --to docx
python main.py version              # version and the release plan
```

FFmpeg and Pandoc do not need to be installed for the last two commands —
on first use the app offers to download a portable build (≈90 and ≈35 MB)
and continues the conversion.

## Repository structure

| Path | Purpose |
| --- | --- |
| `app/core/` | Built-in core: PDF ops (pymupdf/pypdf), images (Pillow/cairosvg), OCR (rapidocr) |
| `app/engineManager.py` | Module manager: checks, mirrors, async downloads with progress |
| `app/cliRunner.py` | FFmpeg/Pandoc CLI wrapper: progress parsing, cancellation, convert_media / convert_document |
| `app/bridge.py` | Python↔JS bridge for the GUI: js_api, background ops, progress events, file dialogs |
| `app/config.py` | Paths (PyInstaller-aware), version, network constants |
| `main.py` | Entry point: `gui` (default on a bare launch) + CLI `status / ensure / smoke / ocr / convert-media / convert-doc / demo` |
| `ui/` | Interface: `index.html` + `styles.css` + `app.js` (Bento Grid, themes, RU/EN, demo mode) |
| `installer/` | Inno Setup script (`FileAnvil.iss`) and `FileAnvil.exe.config` (the `.NET loadFromRemoteSources` fix) |
| `docs/` | Per-version release notes: `RELEASE-<version>.md` (EN, release body) + `RELEASE-<version>.ru.md` |
| `FileAnvil.spec`, `assets/icon.ico` | PyInstaller build recipe (one-dir, windowed) and the app icon |
| `.github/workflows/` | CI: `ci.yml` (syntax, version consistency, demo + smoke), `release.yml` (Windows installer for releases) |
| `bin/`, `models/` | FFmpeg/Pandoc engines and OCR models — downloaded by the app, not stored in the repository |
| `requirements.txt`, `CHANGELOG.md` | Dependencies and the version changelog |

## Requirements

- Python 3.11+ (Windows / Linux / macOS)
- Linux: `cairosvg` needs the system cairo (`apt install libcairo2`);
  on Windows everything is installed via `pip`
- FFmpeg and Pandoc do not need to be installed — the app downloads them
  itself on first use of video/audio or document conversion

## Building the Windows installer (PyInstaller + Inno Setup)

The release build is produced by GitHub Actions on `windows-latest`
([release.yml](.github/workflows/release.yml)): tag `v0.2.0` → PyInstaller
one-dir build → `smoke` gate (`FileAnvil.exe smoke`, a headless check of the
GUI stack) → Inno Setup → `FileAnvil-0.2.0-win64-setup.exe` +
`SHA256SUMS.txt`, attached to the release automatically.

A local build from the repo root:

```bash
pyinstaller FileAnvil.spec --noconfirm            # result: dist/FileAnvil/FileAnvil(.exe)
iscc installer/FileAnvil.iss /DAPP_VERSION=0.2.0  # result: dist-installer/*.exe
```

The spec bundles the interface (`ui/`), the rapidocr/DOCX data files and the
pywebview Windows backends; `bin/` and `models/` stay out of the build —
the app downloads the engines itself on first run (Zero Setup). A diagnostic
build with a console (to run `version` / `status` / `demo` / `smoke` from
`dist/`):

```bash
FA_CONSOLE=1 pyinstaller FileAnvil.spec    # Windows: set FA_CONSOLE=1
```

## Releases

- Versions: **0.1.0** → finished program, **0.2.0** → installer and the launch fix, **0.3.0** → conversion extensions (books to PDF, tables, subtitles, typst), **0.3.1** → interface fixes (start-up theme, module manager), **0.3.2** → start-up polish (theme background before first render, no console flashes), **0.3.3** → drag&drop from Explorer, result opening with visible errors, PDF as document-converter input, **0.3.4** → OCR text assembly (column reading order, word spacing, Cyrillic/Latin look-alikes, confidence floor), **0.3.5** → recognition model upgraded to PP-OCRv5 (language pack reinstall on first launch), **0.3.6** → fix for the language pack update (old dictionary reused instead of unpacking the new model's one — crash on the first OCR page), **0.3.7** → missing OCR lines restored (second detection model PP-OCRv5 in the language pack, detector boxes merged), **0.4.0** → save-folder choice, Linux/macOS builds and Android beta (APK).
- Every release ships the Windows installer `FileAnvil-<version>-win64-setup.exe`
  (x64) and `SHA256SUMS.txt`; GitHub also attaches the source archives
  automatically.

## Security

- Modules are downloaded only from primary sources with mirrors; archives
  are unpacked with path checks (path traversal excluded), binaries get
  `chmod 755` on POSIX; integrity is verified after installation.
- The app contains no telemetry and sends nothing anywhere; all files are
  processed locally.

## License

[Apache-2.0](LICENSE) © 2026 RVMXL. Third-party components and their licenses
are listed in [NOTICE](NOTICE).

## Support

If the project turned out to be useful, you can support the author:

* **USDT (TRC-20):** `TCq2uVAyJXj8nhA9vZuE1PPMCVq7zVKUo6`
* **TON / USDT (TON):** `UQCgJWZwDLIZ9DTHslrPIFtrx1grTxR1I9Hm1hlnnlVtkTnG`
* **Monero (XMR):** `47bFVBzXMreKg4TFyFWrS6DPGG762dDnb23a2brw7pXxAHztfBBh1EKjTbCNDmUe4i6TsiLjBVB46b9NYZhJ4hL8QhP5oRy`
* **Bitcoin (BTC):** `bc1qax6cc08q5p0l944de4kapnangzw69nuzd9f53e`
* **Ethereum (ETH):** `0x72f0d50a7b88cc10D48015135215A2b1BD81AD0E`

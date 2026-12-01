# FileAnvil — CHANGELOG

Format: Semantic Versioning. Intermediate sprints are numbered 0.0.x;
**0.1.0** is the first "finished program" (Sprint 3, GUI).
Russian version: [CHANGELOG.ru.md](CHANGELOG.ru.md).

## 0.2.0 — Sprint 4 (current; installer)

### Fixed: the exe no longer crashes on start (the v0.1.0 regression)
- Root cause: on a number of machines (Windows 11 24H2, .NET Framework 4.8)
  .NET refuses to load managed assemblies from the app folder, treating them
  as a "remote source" — files unpacked from a downloaded zip are marked the
  same way (Mark-of-the-Web). `clr_loader` surfaced the generic
  *Failed to resolve Python.Runtime.Loader.Initialize* error instead of the
  real one. The bug was invisible to CI: nothing ran the frozen GUI stack
  before publishing.
- `FileAnvil.exe.config` (`loadFromRemoteSources enabled="true"`) now ships
  next to the exe (in the installer and in the build directory) — the
  verified fix. All assemblies are bundled with the app; nothing is loaded
  from external paths or the network.
- `pythonnet`/`clr_loader` are pinned to the proven pair **3.0.5 / 0.2.x**:
  pythonnet 3.1+ reworked the .NET hosting (a shift towards .NET 8) and is
  not yet proven in frozen builds.
- New `smoke` command (`python main.py smoke` / `FileAnvil.exe smoke`): a
  headless check of the GUI stack — pywebview import + platform backend
  selection (pythonnet/WinForms) without creating a window; errors go to
  `fa_smoke.log` next to the app. `release.yml` runs it on the frozen exe
  **before packaging** — a build with a broken GUI stack can no longer reach
  the release.

### Added: Windows installer instead of the portable zip
- Releases now ship `FileAnvil-<version>-win64-setup.exe` (Inno Setup,
  assembled by GitHub Actions on windows-latest from the PyInstaller build):
  installation into Program Files, start menu group, optional desktop icon,
  full uninstall, a bilingual wizard (EN/RU by the system locale) and a
  SHA-256 checksum file.
- The installer checks for the WebView2 Runtime (a standard Windows 10/11
  component) and offers to install it silently on the fly.
- `installer/FileAnvil.iss` + `installer/FileAnvil.exe.config` live in the
  repository; version gates in `release.yml` (config == tag, the CHANGELOG
  section exists) follow DocGen's release pipeline.
- From now on releases are published with the GitHub **prerelease** flag
  (without any "pre-release" wording in titles or notes) until 1.0.

### Changed: repository layout
- All application modules moved into the `app/` package (`bridge`,
  `cliRunner`, `config`, `engineManager`, `core`); the repo root keeps only
  the `main.py` entry point and documentation files. The commands
  (`python main.py gui/status/demo/ocr/…`) work exactly as before.
- Per-version release notes live in `docs/RELEASE-<version>.md` (English —
  the release body) and `docs/RELEASE-<version>.ru.md` (Russian, linked
  from the top of the notes) — the same scheme as in WARPScoutGUI.

### Verified before release (live runs)
- `python main.py demo` — PASS=16, FAIL=0 on the restructured `app/` package.
- `smoke` on the frozen Windows exe is part of `release.yml` (it runs right
  before packaging; a non-zero exit or `fa_smoke.log` fails the job — a
  build with a broken GUI stack cannot be attached to the release).

## 0.1.0 — Sprint 3 (finished program)

### Graphical interface (`ui/` + `bridge.py`)
- Native `pywebview` window (`python main.py gui`); the interface is clean
  HTML5/CSS3/Vanilla JS without frameworks or external requests: fully
  offline, system fonts only.
- Bento Grid / PDF24-style main screen: a large drag-and-drop zone and
  15 tool tiles in 5 categories (PDF ×9, images ×3, OCR, video/audio,
  documents).
- Context routing: by the extensions of the dropped files the interface
  offers only the operations that make sense ("what to do with these files").
- Tool screen: file list (add by drag-and-drop or the system dialog, remove
  one by one), an options form with conditional visibility (fps/width only
  for GIF, ranges only in the "by ranges" mode), progress with percentages
  (FFmpeg/Pandoc) or a spinner (OCR/PDF), a result list with "Open" and
  "Show in folder" buttons.
- The "Zero Setup" scenario fully in the interface: an operation raises
  `NeedsModuleError` → a *"Download automatically?"* modal → download
  progress in percent → module installed → the operation **continues
  automatically** without re-picking the files.
- Module manager: a status tile in the header and a modal with the list of
  FFmpeg/Pandoc/OCR pack (ready / not installed, version, size), one-click
  install and reinstall.
- Light and dark themes (CSS variables, remembered), RU/EN languages
  (switcher in the header), toast notifications, responsive layout.

### Python ↔ JS bridge (`bridge.py`, new module)
- `Api` is passed to pywebview as js_api: `get_state`, `pick_files`,
  `pick_save`, `open_path`, `file_info`, `save_settings`, `install_module`,
  `run_tool`, `cancel_run`.
- Every operation is a separate background thread with a `run_id`; progress
  is delivered to JS by events via `window.__faDispatch`
  (tool:progress/done/error, module:needed/progress/done/error); cancelable
  operations are FFmpeg/Pandoc via `cancel_event`.
- A dispatcher of 15 operations calls only the public core (`core`,
  `cliRunner`); result names never overwrite the sources (auto-suffixes
  `_1`, `_2…`); output names like `merged.pdf`, `<name>_compressed.pdf`,
  `<name>_ocr.txt`.
- GUI settings (theme, language) are stored in a portable `settings.json`
  next to the program.
- Demo mode: when `ui/index.html` is opened in a regular browser (without
  the Python backend) the interface switches to a preview with simulated
  operations — handy for checking the layout and getting to know the app.

### Entry point (`main.py`)
- New `gui` command — launches the window (pywebview is imported lazily;
  without the library the CLI commands keep working). A bare launch without
  arguments (a double click on `FileAnvil.exe`, an empty `python main.py`)
  opens the GUI instead of the parser error.
- `config.py`: in a frozen build the app data (`bin/`, `models/`,
  `settings.json`) stays next to the executable, while the bundled resources
  (`ui/`) are resolved via `sys._MEIPASS` (PyInstaller 6 puts them into
  `_internal/`).
- All Sprint 1–2 commands (`status`, `ensure`, `demo`, `ocr`,
  `convert-media`, `convert-doc`) are preserved unchanged.

### Portable Windows build (`FileAnvil.spec` + GitHub Actions)
- The release ships the full app as a portable EXE: `FileAnvil-<version>-windows-x64.zip`
  with a windowed `FileAnvil.exe` (one-dir, no console window, icon and a
  version resource in the file properties) — GUI + core + OCR; FFmpeg/Pandoc
  are downloaded by the app itself on first use (Zero Setup).
- `FileAnvil.spec`: one-dir build with the interface (`ui/`), the rapidocr
  and python-docx data files, the pywebview Windows backends
  (winforms/edgechromium + pythonnet) and the onnxruntime libraries; heavy
  unused packages are excluded (`scipy`, `numba`, …); `FA_CONSOLE=1` builds
  a diagnostic variant with a console; `FA_VERSION_FILE` adds version info.
- `release.yml` (windows-latest, Python 3.12): cairo DLLs from MSYS2 for SVG
  input, zip packaging and `SHA256SUMS.txt` attached to the release
  automatically; the tag `v*` is the trigger, `workflow_dispatch` is the
  manual fallback; the release body (bilingual) is not overwritten.

### Verified before release (live runs)
- `python main.py demo` — PASS=16, FAIL=0 (core regression).
- `bridge.Api` smoke test without a window (`evaluate_js` replaced with an
  event collector): all 15 dispatcher operations executed on real files
  (PDF ×5, images ×4, OCR ru+en → txt/searchable_pdf, FFmpeg mp4→mp3/gif,
  Pandoc md→docx) — PASS=33, FAIL=0; `NeedsModuleError` turns into the
  `module:needed` event with the ready-made modal text; settings,
  `_unique_path` and `cancel_run` covered.
- Live re-download through `engineManager.ensure`: ffmpeg N-129410 (BtbN,
  64.8 MB) and pandoc 3.14 (36.6 MB) — mirrors alive, unpacking and version
  detection work.
- Layout and interface logic in a headless browser (demo mode): main screen,
  tool screen + adding files, the module modal → install → automatic
  resume → results, dark theme + EN locale, 375 px mobile layout (no
  horizontal scroll) — no console errors.
- Local PyInstaller 6 validation build (Linux, the `FA_CONSOLE=1` variant):
  the `version` and `status` commands and the `demo` self-check run from
  `dist/FileAnvil/` — PASS=13, FAIL=0 (the OCR block correctly asks for the
  language pack download, since `models/` is not bundled); `ui/`, rapidocr
  and DOCX data confirmed in the bundle.

## 0.0.2 — Sprint 2

### CLI wrapper (`cliRunner.py`)
- A single progress contract with module downloads: `CliTask`
  (state/percent/message/speed/seconds) + a `progress_cb(task)` callback;
  cancellation via `cancel_event` — the process gets terminate(), the task
  is marked `canceled`, a `CliError` with the exit code and the stderr tail
  is raised.
- FFmpeg: runs with `-progress pipe:1 -nostats`; parses `out_time_us`/
  `out_time_ms`/`out_time` and `speed`; percent = out_time / source duration
  (ffprobe JSON); the final `progress=end` gives 100% even for super-fast
  tasks (ffmpeg periodic stats come once per 0.5 s); stderr is drained in a
  separate thread (no two-PIPE deadlock); the exit code is guaranteed by
  `proc.wait()`.
- Pandoc: the CLI has no progress protocol — the task runs without
  percentages (spinner in the interface), with stages, a timer and warning
  collection from stderr.
- `probe_media()`: ffprobe -show_format/-show_streams — duration, codecs,
  dimensions (for percentages and the interface context routing).

### Video/audio conversion (`convert_media`)
- mp4/mkv (libx264, CRF), webm (VP9 + Opus), gif (palettegen/paletteuse +
  fps/width), mp3 (libmp3lame), m4a (AAC), wav, ogg, flac; audio extraction
  from video (-vn).
- quality 1..10 (10 = best) maps to CRF/-q:a/-b:a of each codec; --fps/
  --width are for GIF and resizing.

### Document conversion (`convert_document`)
- Input: md, docx, html/htm, epub, txt, odt, csv/tsv/json; output: docx,
  html, md, epub, txt, rtf, odt (RTF — output only: Pandoc has no RTF
  reader); html with --standalone (a full page).

### CLI (main.py)
- `convert-media <file> --to …` and `convert-doc <file> --to …` with console
  progress; when an engine is missing — the same scenario as OCR: offer a
  one-confirmation download and continue processing.

### Verified before release (live runs)
- Real downloads: ffmpeg N-129410 (BtbN, 64.8 MB in 2.1 s) and pandoc 3.14
  (36.6 MB) installed via `python main.py ensure`, versions detected.
- mp4 (testsrc + sine, 4 s) -> mp3 / gif (palette) / webm (VP9) — exit code
  0, console progress with percentages (webm had intermediate ~70%, fast
  tasks got the final 100% via progress=end), results are not empty.
- notes.md -> docx -> html: a full page (--standalone) with Russian text and
  markup.
- Cancellation: webm encoding of a 30-second video interrupted at 0.7 s —
  process terminate, `CliError` "Operation canceled by the user", task in
  the canceled state, no ready file left behind.
- Clean room (no ./bin): convert-media returns NeedsModuleError with the
  modal text "To convert video and audio, the portable FFmpeg build
  (≈90 MB) must be downloaded. Download it now?" and the
  `python main.py ensure ffmpeg` hint.
- Sprint 1 regression: `python main.py demo` — PASS=16, FAIL=0.

## 0.0.1 — Sprint 1

### Architecture
- Project folder structure: `./bin` (portable engines), `./models` (ONNX
  OCR models), `./ui` (the Sprint 3 interface), `./core` (conversion core).
- `config.py` — paths (PyInstaller-aware), version, network constants.
- `requirements.txt` — the built-in core + GUI/packaging for future sprints.

### Module manager (`engineManager.py`)
- Checks for FFmpeg/Pandoc in `./bin` and the Cyrillic OCR model in
  `./models`.
- One-click async download: a background thread, percent progress (the
  `progress_cb(task)` callback) for the future interface modal.
- Portable builds: FFmpeg (gyan.dev + BtbN mirror — Windows; BtbN — Linux),
  Pandoc (official release, the tag is resolved via redirect, 3.14
  fallback), the Cyrillic model `cyrillic_PP-OCRv3_rec.onnx` + the
  `cyrillic_dict.txt` dictionary (HuggingFace, dictionary mirror — the
  PaddleOCR repository).
- Safe archive unpacking (path checks), chmod for POSIX, deduplication of
  parallel downloads, engine version detection.

### Built-in core (`core/coreConverter.py`)
- PDF (pymupdf + pypdf): merge, split (pages/ranges), delete and rotate
  pages, compression in 3 levels, PDF ↔ images, password protection
  (AES-256) and password removal.
- Images (Pillow + cairosvg): PNG/JPG/WEBP/BMP/ICO/TIFF/SVG, resize,
  compression.
- OCR (`rapidocr_onnxruntime`): `extract_text_from_image_or_pdf()` —
  Russian and English (`ru+en`), output to `.txt`, `.docx` and a searchable
  PDF (an invisible text layer with a system Cyrillic TTF font); when the
  language pack is missing — `NeedsModuleError` with the text for the
  install modal.

### Infrastructure
- `main.py` — CLI: `status`, `ensure`, `ocr`, `demo` (core smoke tests).

### Verified before release (live runs)
- All mirror URLs checked (HTTP 200): gyan.dev, BtbN (win/linux), Pandoc
  3.14 (win/linux/macOS), HuggingFace (model.onnx 8.98 MB + dict.txt),
  raw.githubusercontent (cyrillic_dict.txt).
- `python main.py ensure`: actually installed ocr_cyrillic (9 MB), pandoc
  3.14 (36.6 MB tar.gz, version detected) and ffmpeg (64.8 MB tar.xz,
  ffmpeg+ffprobe, version detected) — download, unpacking and chmod work.
- `python main.py demo`: PASS=16, FAIL=0 — all PDF/image operations and OCR
  (Russian phrases recognized without errors, the searchable PDF contains
  a text layer).
- Modal scenario: without the language pack `ocr` returns `NeedsModuleError`
  with the text "To recognize Russian text, the OCR language pack (≈9 MB)
  must be downloaded. Download it now?"; the CLI offers a one-confirmation
  download and continues processing.

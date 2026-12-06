# FileAnvil — CHANGELOG

Format: Semantic Versioning. Intermediate sprints are numbered 0.0.x;
**0.1.0** is the first "finished program" (Sprint 3, GUI).
The changelog covers changes to the application itself — repo, CI and
release-process work is not logged here.
Fixes after a release go out immediately as the next patch version
(0.3.1, 0.3.2, …) — there is no "unreleased" backlog.
Russian version: [CHANGELOG.ru.md](CHANGELOG.ru.md).

## 0.5.3 — Sprint 6 (current; APK signing and platform limits)

### Added
- APKs are signed with the publisher key (PKCS12, RSA-2048, valid to
  2056) stored in repository secrets — Android updates install over old
  versions without uninstalling. The key (fileanvil-release.keystore) is
  in ANDROID_KEYSTORE_BASE64/ANDROID_KEYSTORE_PASSWORD, alias in
  ANDROID_KEY_ALIAS/ANDROID_KEY_PASSWORD.

### Changed
- Tools unavailable on the current platform are hidden from the
  interface: get_state returns unavailable_tools (on Android — media-*
  and doc-convert, no ffmpeg/pandoc builds exist), tiles and suggestions
  filter them, the Modules dialog hides modules that cannot exist on the
  platform. OCR is not hidden: on Android the built-in Tesseract works
  without the module. run_tool refuses direct calls to hidden tools.

## 0.5.2 — Sprint 6 (CodeQL path-injection)

### Security
- CodeQL py/path-injection in _serve_ui is closed for good: at startup
  the server builds an index of ./ui files (name -> path) and the HTTP
  path is only a dictionary key — tainted data never reaches file
  operations. Server behavior is unchanged: same 200/404, including
  serving static without the /ui/ prefix (the 0.5.1 fix).

## 0.5.1 — Sprint 6 (Android interface fix)

### Fixed
- On Android the interface rendered unstyled and scriptless: index.html
  references styles.css/app.js relative to the root, while the server only
  answered paths with the /ui/ prefix — ./ui static is now served without
  the prefix too (unknown paths still 404). Desktop is unaffected: there
  pywebview handled relative paths itself.

### Security
- CodeQL py/path-injection in _serve_ui (3 alerts) closed with a
  relative_to containment check against ./ui instead of a string
  startswith.

## 0.5.0 — Sprint 6 (OCR and PDF on Android)

### Added: OCR on Android via embedded Tesseract
- rus+eng languages are packed into the APK (tessdata_fast, ~8 MB) —
  recognition of scans and photos works offline, without downloading a
  language pack. The result goes through the same pipeline as on desktop:
  XY-cut reading order, saving to txt/docx. PDF input for OCR works via
  pypdfium2 rendering.
- The recognition model is reported as "Tesseract (rus+eng)".

### Added: PDF operations on Android via pdfLite
- Merging, splitting by ranges, deleting and rotating pages, compression
  (medium/strong — page re-render, like on desktop), PDF to images and
  images to PDF are implemented on pypdf + pypdfium2 and work on Android
  without PyMuPDF.
- Android limitations: searchable_pdf and books/documents to PDF require
  PyMuPDF and remain unavailable; PDF rendering (pdfium) is not built for
  the x86 ABI — in the x86 build the affected functions report it in
  advance.
- Media (FFmpeg), documents (Pandoc/typst) and SVG stay unavailable —
  there are no suitable offline alternatives for Android.

## 0.4.0 — Sprint 5 (save folder and more platforms)

### Added: choosing the output folder
- A "Folder" button in the header. By default results are saved next to
  the source file (as before); any other folder can be picked — then all
  results of all operations land there. The choice is remembered in the
  settings, resetting brings the old behavior back. It works for every
  operation: PDF, images, OCR, media, documents, books, tables,
  subtitles. The CLI is unchanged (it already takes --out).

### Added: Linux, macOS and Android builds
- Linux (x64) and macOS (Apple Silicon) — portable PyInstaller builds
  attached to the release; every platform's GUI stack is checked in CI by
  the same smoke gate as Windows. On Linux, SVG input requires the
  system libcairo2, everything else is inside the archive.
- Android (beta): APKs for arm64-v8a, armeabi-v7a and x86 — Python is
  embedded in the app (Chaquopy), the interface is the same and runs on
  a local server; file picking uses the system dialog. Tables, images,
  subtitles and PDF protection/unlocking work; OCR, Pandoc/FFmpeg/typst
  and the rest of PDF operations are unavailable — the app tells so in
  advance instead of crashing. The output folder on Android is the
  app's own directory.

## 0.3.7 — Sprint 5 (missing OCR lines)

### Fixed: the detector dropped whole text lines on dense pages
- The text detector built into the recognition library (PP-OCRv4) on
  dense high-resolution pages periodically failed to detect individual
  body text lines at all: the words were absent from the result even
  though they are clearly visible on the scan. Detection parameters
  (scale, box thresholds) do not affect such losses — it is a property
  of the model itself.
- The OCR language pack now ships a second detection model — PP-OCRv5
  (mobile ONNX conversion by RapidOCR, ≈5 MB; the pack grew from ≈8 to
  ≈13 MB). The detectors fail on different lines, so their boxes are
  merged: strong results of the primary detector suppress duplicates,
  weak ones (garbage recognition of a visible line) are replaced with
  the second model's reading, and uncovered lines are recognized and
  added. The merge runs before text assembly and is independent of the
  output format (text, Word, searchable PDF); any failure of the second
  detector leaves the primary result untouched.
- If the pack has not been updated (no second model), recognition works
  as before — single detection. On the first OCR run the app itself
  offers to download the updated pack.

## 0.3.6 — Sprint 5 (OCR language pack update)

### Fixed: OCR crashed with "list index out of range" when the language pack was updated
- When the recognition model is replaced, the character dictionary is
  unpacked from the new model's config file into a neighbouring .txt. If
  such a file already existed from a previous installation (the old
  model's dictionary), the engine builder reused it as is: the dictionary
  length did not match the number of classes of the new rec model, and the
  decoder crashed with "list index out of range" on the very first page.
- The dictionary is now verified against the model config on every engine
  build and rewritten on mismatch; a config without an embedded dictionary
  raises a clear error instead of a crash.
- Reinstalling the language pack is not required: updating the app is
  enough — the already installed pack files are correct.

## 0.3.5 — Sprint 5 (OCR recognition model)

### Changed: recognition model upgraded to PP-OCRv5
- The OCR language pack is now built on cyrillic PP-OCRv5 (mobile version,
  official ONNX conversion by PaddlePaddle) instead of PP-OCRv3. The model
  reads small caps letterheads noticeably better, puts spaces inside lines,
  and confuses capitals and Latin look-alikes less often; the difference is
  largest on compressed and blurry scans.
- The PP-OCRv5 character dictionary is embedded in the model's config file
  and unpacked when the engine is first built — the pack no longer ships a
  separate dictionary file. Pack size: ≈8 MB.
- The pack is incompatible with the previous one: on first launch the app
  will offer to reinstall the language pack. The old model files in the
  models folder (cyrillic_PP-OCRv3_rec.onnx, cyrillic_dict.txt) are no
  longer used and can be deleted.

## 0.3.4 — Sprint 5 (OCR text assembly)

### Fixed: OCR reads two-column layouts in the right order
- Recognition boxes were joined in raw detection order, so a letterhead
  (own block on the left, addressee on the right) was read line-by-line
  across both columns. The page is now assembled by a recursive XY-cut: horizontal
  bands by vertical gaps, columns inside a band by horizontal gaps, rows
  inside a leaf group — the left block is read fully before the right one.
- Boxes on the same visual line are clustered by vertical overlap and
  joined with a space decided by the distance between boxes: "который
  принадлежат" no longer glues into "которыйпринадлежат".
### Fixed: Latin look-alikes inside Russian words
- The RU+EN recognition model often returns Latin letters inside Cyrillic
  words. Words that contain
  both scripts are normalized: Latin look-alikes map to Cyrillic (A B C E H
  I K M O P T V X Y and the lowercase pairs); purely Latin tokens are left untouched.
### Fixed: garbage lines from stamps and blackout bars
- Recognition boxes with confidence below 0.30 are dropped from both the
  document text and the invisible text layer of searchable PDF — scraps of
  stamps, signatures and blacked-out fragments no longer produce stray
  lines of noise characters.

## 0.3.3 — Sprint 5 (drag&drop, result opening, PDF input)

### Fixed: dragging files from Explorer into the window
- Dropping a file onto the window ended with the message "Could not get the
  path of «file»": WebView2 does not expose real file paths to the page's
  JavaScript, so the interface only saw the file name. pywebview does
  deliver the real paths — but only when the Python side is subscribed to
  the 'drop' event through its DOM API. The app now registers that
  subscription on window load (document.body) and forwards the received
  paths to the interface, so dragging works in the packaged app the same
  way as the "Choose files" dialog: the file lands in the open tool, or on
  the home screen the suitable tools are suggested by extension.
- Dropping a file past the accept zones no longer makes WebView2 open that
  file in the window: the default action is suppressed document-wide, and
  the drop subscription on body still receives the paths (events bubble
  up), so a drop anywhere in the window behaves like a drop on the zone.

### Fixed: "Open" on a result no longer stays silent
- Clicking "Open" on a result did nothing in two cases: when the file was
  no longer present at the shown path, and when Windows had no program
  associated with the extension (ShellExecute refuses) — both failures
  returned a quiet False to an interface that ignored it. The interface
  now shows an explicit error message in both cases. Python also retries:
  without an association it opens the "Open with" dialog, and if even that
  fails, it reveals the file in its folder; the same message covers
  "Folder" when the folder is missing.

### Added: PDF as an input of document conversion
- "Convert document" now accepts PDF. Pandoc does not read PDF, so the
  text layer is extracted by the built-in PyMuPDF: DOCX, TXT and MD are
  built directly (no module downloads needed), while the remaining targets
  (HTML, EPUB, RTF, ODT, LaTeX, reST, MediaWiki, and PDF via the typst
  engine) go through Pandoc from an escaped intermediate markdown — the
  markup characters from the extracted text ("# 3", "- 5", asterisks)
  stay literal text. A scanned PDF (no text layer) produces a clear
  message suggesting OCR instead of a broken document.
- A PDF dropped onto the home screen now suggests "Convert document"
  first, and the tool's file dialog includes PDF files.

## 0.3.2 — Sprint 5 (start-up fixes)

### Fixed: dark theme starts dark from the very first pixel
- A plain white background was still visible for a fraction of a second
  before the dark interface appeared: WebView2 paints white until the
  page's own background arrives. The window is now created with
  `background_color` taken from the saved theme in `settings.json` (read
  synchronously before the window is created), so the pre-paint background
  matches the interface — dark theme starts dark, no flash.
- The colors mirror `--bg` in `ui/styles.css` (#12151b dark, #f2f4f7
  light); on the very first run (nothing saved yet) the light default is
  used, same as before.

### Fixed: no console windows flash at start
- FFmpeg/Pandoc/typst are console programs: in the windowed build
  (PyInstaller `console=False`) Windows still showed a console window for
  a fraction of a second for each launched engine — the start-up module
  check probes every installed module, so two flashes were visible with
  two modules installed, and a conversion flashed one more.
- Every child process is now started with `CREATE_NO_WINDOW`: module
  checks and conversions run without any console windows appearing.

## 0.3.1 — Sprint 5 (bug fixes)

### Fixed: no more light-theme flash on start
- The app now starts directly in the saved theme (dark users no longer see a
  white window for a couple of seconds). Two changes: pywebview ran with its
  default private mode, so the WebView2 profile lived in memory and
  localStorage was empty on every start — the theme only arrived from the
  Python side together with `get_state`, after the interface was already
  rendered. The window now runs with a persistent profile
  (`private_mode=False`), and `index.html` applies the saved theme from
  localStorage before the first paint.
- On the very first run (nothing saved yet) the theme still comes from the
  bridge as before.

### Fixed: the module manager no longer breaks on a long version string
- The first line of `ffmpeg -version` includes the build info and copyright
  ("… Copyright (c) 2000-2026 the FFmpeg developers"). It was shown as is:
  the nowrap status line overflowed the manager window (a horizontal
  scrollbar appeared) and squeezed the module title into a narrow column.
  The version string is now trimmed at the source (copyright tail cut off,
  length capped) and the status text wraps — an arbitrarily long string
  just takes extra lines inside its row.
- The manager window hides horizontal overflow, so no scrollbar in any case.

## 0.3.0 — Sprint 5 (new conversions)

### Added: installing modules by button in the module manager
- The "Modules" manager now lets you install any module yourself — an
  "Install" button next to each missing module. Before, the download only
  started when a tool needed the module.
- Progress is shown right in the module row (percent + download message);
  the manager can be closed during the install and reopened later — the
  download continues in the background.
- On failure the row shows the error and the button becomes available again
  — before, the button silently stuck on "…".
- "Reinstall" now really updates the module version (re-downloads it);
  before it was a no-op.
- New "Download all missing" button installs every module missing for the
  current OS in one click.

### Added: books and documents to PDF (built-in engine)
- New "Books & documents to PDF" category: EPUB, XPS/OpenXPS, FB2, comic
  archives CBZ/CBR and vector SVG are converted to PDF by the same
  PyMuPDF engine as the rest of the PDF tools — no new modules to download.
- The tool accepts several files at once (a folder of books in one run).

### Added: tables — XLSX ↔ CSV/TSV/JSON (openpyxl)
- New "Tables" category: XLSX to CSV/TSV/JSON with a sheet picker
  (first sheet by default), CSV/TSV/JSON back to XLSX with auto column
  width based on content.
- Numbers are restored as numbers on the way to XLSX; leading-zero codes
  ("007", article numbers) stay text. The CSV/TSV delimiter is detected
  from the first line — semicolon exports from a Russian Excel are read
  correctly.
- CSV ↔ TSV re-delimits the same sheet; JSON accepts an array of objects
  or an array of arrays.

### Added: subtitles — SRT, VTT, SBV (standard library)
- New "Subtitles" category: SRT ↔ WebVTT ↔ SBV (the YouTube format) in any
  direction, no dependencies at all. Timestamps survive to the
  millisecond, cue numbering is recalculated, BOM files are read fine.

### Added: images to GIF/WebP animation
- "Images to GIF/WebP" in the Images category: a set of pictures becomes
  an animation with adjustable pace (frames per second) and WEBP quality.
  Built on the existing Pillow — the reverse direction of the FFmpeg
  "video to GIF", works without any module download.
- Frames are resized to the first frame's size when they differ.

### Added: HEIC/HEIF and AVIF input for images
- pillow-heif (BSD-3-Clause) and pillow-avif-plugin (MIT) plug into the
  existing Pillow: iPhone photos (HEIC/HEIF, iOS 11+) and AVIF are now
  accepted everywhere images are — conversion, resize, compress,
  images→PDF, animation and OCR. Adding both formats costs ~4 MB of the
  installer.

### Added: FFmpeg operations over video and audio
- "Trim video/audio": a fragment by start/end (seconds or 00:01:30), the
  container is kept and the frame size is not touched.
- "Normalize volume": EBU R128 (loudnorm, −16 LUFS); the video stream is
  copied without re-encoding, only the audio is re-encoded.
- "Frames from video": one frame by timestamp (fast seek) or a series at
  a chosen fps, PNG or JPG, into a dedicated folder.
- "Slideshow to MP4": images + optional music track (picked by a new
  file-picker field), per-slide duration, video fps and width — built via
  the concat demuxer; the order of slides is the order of the list.
- All four operations support cancellation like the other FFmpeg tools.

### Added: Pandoc formats and documents to PDF via the typst module
- Pandoc output adds LaTeX (.tex), reStructuredText (.rst) and MediaWiki
  (.wiki); the same formats are accepted on input, so RST/LaTeX/MediaWiki
  convert to DOCX, HTML and the rest immediately.
- The main office gap closes: **documents to PDF**. A new downloadable
  module "typst" (~23 MB, Apache-2.0) renders PDF from MD/DOCX/HTML/ODT/
  EPUB via `pandoc --pdf-engine=typst` — no LaTeX installation needed.
  Cyrillic works through the system fonts; typst installs by the same
  "Install" button (or on demand from the tool screen).

### Fixed
- The "Height, px" field caption in "Resize images" showed the raw key
  `opt.height` instead of the translated text.

## 0.2.0 — Sprint 4 (installer)

### Fixed: the exe no longer crashes on start (the v0.1.0 regression)
- Root cause: on a number of machines (Windows 11 24H2, .NET Framework 4.8)
  .NET refuses to load managed assemblies from the app folder, treating them
  as a "remote source" — files unpacked from a downloaded zip are marked the
  same way (Mark-of-the-Web). `clr_loader` surfaced the generic
  *Failed to resolve Python.Runtime.Loader.Initialize* error instead of the
  real one.
- `FileAnvil.exe.config` (`loadFromRemoteSources enabled="true"`) now ships
  next to the exe — the verified fix. All assemblies are bundled with the
  app; nothing is loaded from external paths or the network.
- `pythonnet`/`clr_loader` are pinned to the proven pair **3.0.5 / 0.2.x**:
  pythonnet 3.1+ reworked the .NET hosting (a shift towards .NET 8) and is
  not yet proven in frozen builds.
- Closing the app no longer risks a false error dialog: the exit skips the
  faulty pythonnet unload.
- New `smoke` command (`python main.py smoke` / `FileAnvil.exe smoke`): a
  headless check of the GUI stack — pywebview import + platform backend
  selection (pythonnet/WinForms) without creating a window; errors go to
  `fa_smoke.log` next to the app.

### Added: Windows installer instead of the portable zip
- Releases now ship `FileAnvil-<version>-win64-setup.exe` (Inno Setup):
  installation into Program Files, start menu group, optional desktop icon,
  full uninstall, a bilingual wizard (EN/RU by the system locale) and a
  SHA-256 checksum file.
- The installer checks for the WebView2 Runtime (a standard Windows 10/11
  component) and offers to install it silently on the fly.

### Verified before release (live runs)
- `python main.py demo` — PASS=16, FAIL=0.
- The frozen Windows exe passed the headless GUI-stack check (smoke) and was
  packaged into the installer, whose checksum was verified.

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

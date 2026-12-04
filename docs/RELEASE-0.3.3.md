# FileAnvil 0.3.3 — drag&drop, result opening, PDF on input

[Русский](https://github.com/RVMXL/FileAnvil/blob/main/docs/RELEASE-0.3.3.ru.md) | English

FileAnvil 0.3.3 is a patch release: two fixes and one small feature, no new
conversions.

## What changed

- **Fixed: dragging files from Explorer into the window.** Dropping a file
  onto the window ended with the message "Could not get the path of
  «file»": WebView2 does not expose real file paths to the page's
  JavaScript, so the interface only saw the file name. pywebview does
  deliver the real paths — but only when the Python side is subscribed to
  the 'drop' event through its DOM API. The app now registers that
  subscription on window load and forwards the received paths to the
  interface, so dragging works in the packaged app the same way as the
  "Choose files" dialog: the file lands in the open tool, or on the home
  screen the suitable tools are suggested by extension. Dropping a file
  anywhere in the window now behaves like a drop on an accept zone, and a
  stray file no longer opens inside the window.
- **Fixed: "Open" on a result no longer stays silent.** The button did
  nothing in two cases: when the file was no longer present at the shown
  path, and when Windows had no program associated with the extension
  (ShellExecute refuses). Both failures returned a quiet False to an
  interface that ignored it. Now the interface shows an explicit error
  message in both cases; without an association Python opens the "Open
  with" dialog, and if even that fails, it reveals the file in its folder.
- **Added: PDF as an input of document conversion.** Pandoc does not read
  PDF, so the text layer is extracted by the built-in PyMuPDF: DOCX, TXT
  and MD are built directly (no module downloads needed), while the
  remaining targets (HTML, EPUB, RTF, ODT, LaTeX, reST, MediaWiki, and PDF
  via the typst engine) go through Pandoc from an escaped intermediate
  markdown — the markup characters from the extracted text ("# 3", "- 5",
  asterisks) stay literal text. A scanned PDF (no text layer) produces a
  clear message suggesting OCR. A PDF dropped onto the home screen now
  suggests "Convert document" first, and the tool's file dialog includes
  PDF files.

## Download

| File | What it is |
| --- | --- |
| `FileAnvil-0.3.3-win64-setup.exe` | Windows installer (x64): run → next → done |
| `SHA256SUMS.txt` | SHA-256 checksum of the installer |
| Source code (zip / tar.gz) | Attached by GitHub automatically |

Requirements: Windows 10/11 (WebView2 — a part of the system; the installer
checks it). After installation FFmpeg/Pandoc/OCR pack are downloaded by the
app itself on first use (≈90 MB, ≈35 MB, ≈9 MB — "Zero Setup") into the
installation folder. Linux/macOS: run from sources —
`pip install -r requirements.txt`, `python main.py gui`.

Full changelog: [CHANGELOG.md](https://github.com/RVMXL/FileAnvil/blob/main/CHANGELOG.md).

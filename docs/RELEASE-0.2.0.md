# FileAnvil 0.2.0 — the app finally starts: Windows installer

[Русский](https://github.com/RVMXL/FileAnvil/blob/main/docs/RELEASE-0.2.0.ru.md) | English

FileAnvil 0.2.0 fixes the v0.1.0 launch failure and switches releases to a
proper Windows installer instead of the portable zip.

## What changed

- **Fixed: "Unhandled exception … Failed to resolve
  Python.Runtime.Loader.Initialize"** — the error users of the v0.1.0 zip
  saw on start. On a number of machines (Windows 11 24H2, .NET Framework
  4.8) .NET refuses to load managed assemblies from the app folder, treating
  them as a "remote source"; files unpacked from a downloaded zip are marked
  the same way (Mark-of-the-Web). `FileAnvil.exe.config` with
  `loadFromRemoteSources` now ships next to the exe, and
  `pythonnet`/`clr_loader` are pinned to the proven 3.0.5/0.2.x pair. All
  assemblies are bundled with the app; nothing is loaded from outside.
- **Windows installer.** Releases now ship `FileAnvil-0.2.0-win64-setup.exe`
  (Inno Setup): installation into Program Files, a start menu group, an
  optional desktop icon, full uninstall and a bilingual wizard (EN/RU by the
  system locale). The installer detects the WebView2 Runtime and offers to
  install it on the fly.
- **CI gates so this never repeats.** `release.yml` runs `FileAnvil.exe
  smoke` — a headless check of the GUI stack (pywebview + pythonnet/WinForms,
  no window) on the frozen exe before packaging — plus version gates
  (config == tag, a CHANGELOG section exists). A build whose GUI stack
  crashes can no longer reach the release.
- **Repository layout.** All Python modules moved into the `app/` package;
  the root keeps the `main.py` entry point and documentation. The commands
  (`python main.py gui/status/demo/ocr/…`) are unchanged.
- Release notes became per-version files in `docs/` (English body + Russian
  version), same scheme as WARPScoutGUI. Releases are published with the
  GitHub prerelease flag until 1.0.

## Download

| File | What it is |
| --- | --- |
| `FileAnvil-0.2.0-win64-setup.exe` | Windows installer (x64): run → next → done |
| `SHA256SUMS.txt` | SHA-256 checksum of the installer |
| Source code (zip / tar.gz) | Attached by GitHub automatically |

Requirements: Windows 10/11 (WebView2 — a part of the system; the installer
checks it). After installation FFmpeg/Pandoc/OCR pack are downloaded by the
app itself on first use (≈90 MB, ≈35 MB, ≈9 MB — "Zero Setup") into the
installation folder. Linux/macOS: run from sources —
`pip install -r requirements.txt`, `python main.py gui`.

Full changelog: [CHANGELOG.md](https://github.com/RVMXL/FileAnvil/blob/main/CHANGELOG.md).

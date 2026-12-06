# FileAnvil 0.5.1 — Android interface fix

[Русский](https://github.com/RVMXL/FileAnvil/blob/main/docs/RELEASE-0.5.1.ru.md) | English

Patch release over 0.5.0 — fixes the Android interface rendering and
closes the CodeQL alerts.

## What was broken

On Android the interface rendered without styles and scripts: index.html
references `styles.css` / `app.js` relative to the root, while the local
server only answered paths with the `/ui/` prefix. On desktop pywebview
handled relative paths itself, so the issue appeared only on Android.

## What changed

- The local server now serves `./ui` files without the `/ui/` prefix as
  well; unknown paths still return 404.
- The `py/path-injection` CodeQL alerts (3) in `_serve_ui` are closed by
  a `relative_to` containment check against the resolved `./ui` directory
  (replacing the string `startswith` check).

No changes to converters or engines — the 0.5.0 Android features (OCR
via Tesseract, PDF via pdfLite) stay as they were.

| Platform | Artifact | Notes |
| --- | --- | --- |
| Windows x64 | `FileAnvil-0.5.1-win64-setup.exe` | installer, as before |
| Linux x64 | `FileAnvil-0.5.1-linux64.tar.gz` | unpack, run `FileAnvil`; `libcairo2` needed for SVG input |
| macOS (Apple Silicon) | `FileAnvil-0.5.1-macos-arm64.zip` | unpack, run `FileAnvil` (unsigned: right-click → Open on first launch) |
| Android | `FileAnvil-0.5.1-arm64-v8a.apk` / `…-armeabi-v7a.apk` / `…-x86.apk` | interface fix; OCR + PDF as in 0.5.0 |

## Updating

Install 0.5.1 over 0.5.0 on any platform. The Android update replaces
the app (same application id).

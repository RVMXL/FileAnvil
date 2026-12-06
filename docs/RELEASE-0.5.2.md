# FileAnvil 0.5.2 — CodeQL path-injection closed

[Русский](https://github.com/RVMXL/FileAnvil/blob/main/docs/RELEASE-0.5.2.ru.md) | English

Security patch over 0.5.1. The three CodeQL `py/path-injection` alerts in
the Android local server are closed by construction: the server now builds
an index of the `./ui` files at startup (name → path) and the HTTP path is
only a dictionary key — request data never participates in file
operations, so path traversal and injection are impossible.

No behavior change: the server answers exactly as in 0.5.1, including
serving `styles.css` / `app.js` without the `/ui/` prefix (the Android
interface fix). Desktop build behavior is unchanged.

| Platform | Artifact | Notes |
| --- | --- | --- |
| Windows x64 | `FileAnvil-0.5.2-win64-setup.exe` | installer, as before |
| Linux x64 | `FileAnvil-0.5.2-linux64.tar.gz` | unpack, run `FileAnvil`; `libcairo2` needed for SVG input |
| macOS (Apple Silicon) | `FileAnvil-0.5.2-macos-arm64.zip` | unpack, run `FileAnvil` (unsigned: right-click → Open on first launch) |
| Android | `FileAnvil-0.5.2-arm64-v8a.apk` / `…-armeabi-v7a.apk` / `…-x86.apk` | OCR + PDF as in 0.5.0/0.5.1 |

## Updating

Install 0.5.2 over any 0.5.x release.

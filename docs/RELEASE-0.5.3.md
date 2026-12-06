# FileAnvil 0.5.3 — APK signing and platform-aware interface

[Русский](https://github.com/RVMXL/FileAnvil/blob/main/docs/RELEASE-0.5.3.ru.md) | English

Minor release of Sprint 6. Two changes, both Android-related and both
user-requested.

## 1. Android updates install over

Previously every APK was signed with a one-off debug key from the build
machine, so Android treated each release as a different app: updating
meant uninstalling first. From 0.5.3 on, releases are signed with the
publisher key (PKCS12, RSA-2048, certificate valid to 2056) kept in
repository secrets:

- all versions 0.5.3+ share one signature — "install over" works;
- **0.5.0–0.5.2 cannot be updated over** (different signature): uninstall
  once, install 0.5.3, and future updates will install over.
- The key lives in GitHub Secrets (ANDROID_KEYSTORE_BASE64,
  ANDROID_KEYSTORE_PASSWORD, ANDROID_KEY_ALIAS = `fileanvil`,
  ANDROID_KEY_PASSWORD); the owner keeps a local backup copy.

## 2. Platform-unavailable tools are hidden

The server now computes which tools physically cannot work on the current
platform (no engine build exists and none can be downloaded) and returns
the list in `get_state.unavailable_tools`. The interface hides those
tiles, suggestions and whole categories; the Modules dialog hides modules
that cannot exist on the platform ("why show a button that never works").

Hidden on Android: **media-convert, media-trim, media-normalize,
media-frames, media-slideshow** (no ffmpeg build), **doc-convert**
(no pandoc). Everything else works: PDF (pdfLite), images, OCR (built-in
Tesseract — no module needed), books → PDF, tables, subtitles. On desktop
nothing is hidden. Direct API calls to hidden tools are refused with
tool:error.

| Platform | Artifact | Notes |
| --- | --- | --- |
| Windows x64 | `FileAnvil-0.5.3-win64-setup.exe` | installer, as before |
| Linux x64 | `FileAnvil-0.5.3-linux64.tar.gz` | unpack, run `FileAnvil`; `libcairo2` needed for SVG input |
| macOS (Apple Silicon) | `FileAnvil-0.5.3-macos-arm64.zip` | unpack, run `FileAnvil` (unsigned: right-click → Open on first launch) |
| Android | `FileAnvil-0.5.3-arm64-v8a.apk` / `…-armeabi-v7a.apk` / `…-x86.apk` | publisher signature; media/doc tools hidden |

## Updating

- Windows/Linux/macOS: 0.5.3 over any 0.5.x.
- Android: on 0.5.2 or older — uninstall first, then install 0.5.3;
  from 0.5.4+ updates install over.

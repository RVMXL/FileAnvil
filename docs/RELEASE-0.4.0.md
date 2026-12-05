# FileAnvil 0.4.0 — output folder, Linux/macOS and Android

[Русский](https://github.com/RVMXL/FileAnvil/blob/main/docs/RELEASE-0.4.0.ru.md) | English

FileAnvil 0.4.0 adds a save-folder choice and the first builds for
Linux, macOS and Android.

## Output folder

By default every result is saved next to the source file (as before).
The new "Folder" button in the header lets you pick any other folder —
then results of all operations land there. The choice is remembered;
resetting brings the default back. Works for PDF, images, OCR, media,
documents, books, tables and subtitles.

## New platforms

| Platform | Artifact | Notes |
| --- | --- | --- |
| Windows x64 | `FileAnvil-0.4.0-win64-setup.exe` | installer, as before |
| Linux x64 | `FileAnvil-0.4.0-linux64.tar.gz` | unpack, run `FileAnvil`; GUI uses Qt; `libcairo2` needed for SVG input |
| macOS (Apple Silicon) | `FileAnvil-0.4.0-macos-arm64.zip` | unpack, run `FileAnvil` (unsigned: right-click → Open on first launch) |
| Android (beta) | `FileAnvil-0.4.0-arm64-v8a.apk` / `…-armeabi-v7a.apk` / `…-x86.apk` | install allowing "unknown sources"; debug-signed |

The Android APK embeds Python (Chaquopy): the same interface runs on a
local server inside the app, files are picked with the standard system
dialog. On Android the working set is tables, images, subtitles and PDF
protection/unlocking; OCR, Pandoc/FFmpeg/typst and the remaining PDF
operations are not available there yet — the app reports this in advance.
The output folder on Android is the app's own directory.

## Updating

Install 0.4.0 over the previous version on any platform. The OCR language
pack downloads on first OCR use (Windows/Linux/macOS).

## Download

All artifacts are on the release page; `SHA256SUMS-*.txt` files contain
checksums. Full changelog:
[CHANGELOG.md](https://github.com/RVMXL/FileAnvil/blob/main/CHANGELOG.md).

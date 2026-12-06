# FileAnvil 0.5.0 — OCR and PDF on Android

[Русский](https://github.com/RVMXL/FileAnvil/blob/main/docs/RELEASE-0.5.0.ru.md) | English

FileAnvil 0.5.0 fills the main gaps of the Android build: OCR now works
there, and so do most PDF operations.

## OCR on Android

The APK embeds Tesseract (via Tesseract4Android) with rus+eng fast
language data (~8 MB inside the APK) — scans and photos are recognized
fully offline, no language pack download needed. The result goes through
the same pipeline as on desktop (XY-cut reading order) and can be saved
as txt or docx. OCR of PDF input works too: pages are rendered by
pypdfium2, and pages that already have a text layer are used as-is.

## PDF on Android

A new `pdfLite` layer (pypdf + pypdfium2) brings to Android: merging,
splitting by ranges, deleting and rotating pages, compression
(medium/strong re-render pages into images, same as the desktop flow),
PDF to images and images to PDF.

Still unavailable on Android: searchable_pdf and books/documents to PDF
(they need PyMuPDF), media (FFmpeg) and documents (Pandoc/typst) — the
app reports this in advance. One build detail: pdfium ships Android
wheels only for arm64-v8a and armeabi-v7a, so the x86 APK has no PDF
rendering; everything else works there.

| Platform | Artifact | Notes |
| --- | --- | --- |
| Windows x64 | `FileAnvil-0.5.0-win64-setup.exe` | installer, as before |
| Linux x64 | `FileAnvil-0.5.0-linux64.tar.gz` | unpack, run `FileAnvil`; GUI uses Qt; `libcairo2` needed for SVG input |
| macOS (Apple Silicon) | `FileAnvil-0.5.0-macos-arm64.zip` | unpack, run `FileAnvil` (unsigned: right-click → Open on first launch) |
| Android | `FileAnvil-0.5.0-arm64-v8a.apk` / `…-armeabi-v7a.apk` / `…-x86.apk` | OCR + PDF now included; debug-signed |

## Updating

Install 0.5.0 over the previous version on any platform. On Android the
update replaces the app (same application id); the OCR language data is
inside the APK and needs no extra downloads.

## Download

All artifacts are on the release page; `SHA256SUMS-*.txt` files contain
checksums. Full changelog:
[CHANGELOG.md](https://github.com/RVMXL/FileAnvil/blob/main/CHANGELOG.md).

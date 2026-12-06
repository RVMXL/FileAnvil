# FileAnvil 0.5.0 — OCR и PDF на Android

[English](https://github.com/RVMXL/FileAnvil/blob/main/docs/RELEASE-0.5.0.md) | Русский

FileAnvil 0.5.0 закрывает главные пробелы Android-сборки: на Android
теперь работает OCR и большинство PDF-операций.

## OCR на Android

APK встраивает Tesseract (через Tesseract4Android) с быстрыми языковыми
данными rus+eng (~8 МБ внутри APK) — сканы и фото распознаются полностью
офлайн, без докачки языкового пакета. Результат идёт по той же цепочке,
что на десктопе (порядок чтения XY-cut), и сохраняется в txt или docx.
Работает и OCR из PDF: страницы рендерятся pypdfium2, страницы с уже
имеющимся текстовым слоем используются как есть.

## PDF на Android

Новый слой pdfLite (pypdf + pypdfium2) приносит на Android: слияние,
разделение по диапазонам, удаление и поворот страниц, сжатие
(medium/strong перерисовывают страницы в изображения, как на десктопе),
PDF в картинки и картинки в PDF.

По-прежнему недоступны на Android: searchable_pdf и книги/документы в PDF
(нужен PyMuPDF), медиа (FFmpeg) и документы (Pandoc/typst) — приложение
сообщает об этом заранее. Техническая деталь: pdfium собирает Android-wheel
только под arm64-v8a и armeabi-v7a, поэтому в x86-APK нет рендера PDF;
всё остальное в ней работает.

| Платформа | Артефакт | Примечания |
| --- | --- | --- |
| Windows x64 | `FileAnvil-0.5.0-win64-setup.exe` | установщик, как раньше |
| Linux x64 | `FileAnvil-0.5.0-linux64.tar.gz` | распаковать, запустить `FileAnvil`; GUI на Qt; для SVG-входа нужна libcairo2 |
| macOS (Apple Silicon) | `FileAnvil-0.5.0-macos-arm64.zip` | распаковать, запустить `FileAnvil` (без подписи: при первом запуске правая кнопка → Открыть) |
| Android | `FileAnvil-0.5.0-arm64-v8a.apk` / `…-armeabi-v7a.apk` / `…-x86.apk` | теперь с OCR и PDF; подпись debug |

## Обновление

Установите 0.5.0 поверх предыдущей версии на любой платформе. На Android
обновление заменяет приложение (тот же application id); языковые данные
OCR уже внутри APK и не требуют дополнительных загрузок.

## Загрузка

Все артефакты на странице релиза; файлы `SHA256SUMS-*.txt` содержат
контрольные суммы. Полный чейнжлог:
[CHANGELOG.ru.md](https://github.com/RVMXL/FileAnvil/blob/main/CHANGELOG.ru.md).

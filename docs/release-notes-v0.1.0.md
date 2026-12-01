# FileAnvil 0.1.0 — Sprint 3: graphical interface (the finished program) / Графический интерфейс (готовая программа)

[English](#english) · [Русский](#русский)

## English

### Highlights

- **The app is now a finished program** — and ships as a **portable Windows
  EXE**: download `FileAnvil-0.1.0-windows-x64.zip`, unpack into any folder,
  run `FileAnvil.exe`. No installation, no Python; the app has an icon and a
  proper version resource. Windows 10/11 with WebView2 (part of the system)
  is required.
- **Modern GUI** (pywebview + HTML5/CSS3/Vanilla JS, no frameworks, fully
  offline): a PDF24-style Bento Grid main screen with a drag-and-drop zone
  and 15 tool tiles in 5 categories — PDF (merge, split, delete/rotate pages,
  compress, PDF↔images, protect/unprotect), images (convert, resize,
  compress), OCR "scan to text/Word", video/audio (FFmpeg), documents
  (Pandoc).
- **Context routing**: drop files on the main screen — the interface suggests
  only the operations that make sense for them.
- **One-click "Zero Setup"**: an operation that needs FFmpeg/Pandoc/the OCR
  pack opens a *"Download automatically?"* modal with the size and progress
  in percent, then **continues by itself** — the files don't need to be
  picked again. Modules are also manageable from the "Modules" tile.
- **Light/dark themes and RU/EN** (remembered in a portable `settings.json`),
  toast notifications, responsive layout; the CLI (`status`, `ensure`, `demo`,
  `ocr`, `convert-media`, `convert-doc`) is still there for automation.

### Assets

| File | What it is |
| --- | --- |
| `FileAnvil-0.1.0-windows-x64.zip` | Portable Windows build (x64): unpack → run `FileAnvil.exe` |
| `SHA256SUMS.txt` | SHA-256 checksum of the zip |
| Source code (zip / tar.gz) | Attached by GitHub automatically |

The build is produced by GitHub Actions on `windows-latest` (PyInstaller,
[release.yml](../.github/workflows/release.yml)); the checksums file is
generated in the same job.

### Notes

- FFmpeg/Pandoc/OCR-pack are **not** inside the zip: the app downloads them
  on first use (≈90 MB, ≈35 MB, ≈9 MB) into `bin/` and `models/` next to the
  exe — that is the Zero Setup philosophy; nothing else is ever downloaded.
- Linux/macOS: run from sources — `pip install -r requirements.txt`,
  `python main.py gui`.
- Full changelog: [CHANGELOG.md](../CHANGELOG.md).

---

## Русский

### Главное

- **Теперь это готовая программа** — и она распространяется как
  **портативный EXE для Windows**: скачайте `FileAnvil-0.1.0-windows-x64.zip`,
  распакуйте в любую папку и запустите `FileAnvil.exe`. Без установки и без
  Python; у exe есть иконка и сведения о версии в свойствах файла.
  Требуется Windows 10/11 с WebView2 (входит в систему).
- **Современный GUI** (pywebview + HTML5/CSS3/Vanilla JS, без фреймворков,
  полностью офлайн): главный экран в стиле Bento Grid / PDF24 — большая зона
  Drag-and-Drop и 15 плиток инструментов в 5 категориях: PDF (объединение,
  разделение, удаление/поворот страниц, сжатие, PDF↔картинки,
  защита/снятие пароля), изображения (конвертация, ресайз, сжатие),
  OCR «скан в текст/Word», видео/аудио (FFmpeg), документы (Pandoc).
- **Контекстная маршрутизация**: перетащите файлы на главный экран —
  интерфейс предложит только те операции, которые для них имеют смысл.
- **«Zero Setup» в один клик**: операция, требующая FFmpeg/Pandoc/OCR-пакета,
  показывает модальное окно *«Скачать автоматически?»* с размером и
  прогрессом в процентах, затем **продолжается сама** — файлы повторно
  выбирать не нужно. Модулями можно управлять и с плитки «Модули» в шапке.
- **Светлая/тёмная темы и RU/EN** (запоминаются в переносимом
  `settings.json`), уведомления-тосты, адаптивная вёрстка; CLI (`status`,
  `ensure`, `demo`, `ocr`, `convert-media`, `convert-doc`) сохранён для
  автоматизации.

### Файлы релиза

| Файл | Что это |
| --- | --- |
| `FileAnvil-0.1.0-windows-x64.zip` | Портативная сборка Windows (x64): распаковать → запустить `FileAnvil.exe` |
| `SHA256SUMS.txt` | Контрольная сумма SHA-256 архива |
| Исходный код (zip / tar.gz) | GitHub прикрепляет автоматически |

Сборку делает GitHub Actions на `windows-latest` (PyInstaller,
[release.yml](../.github/workflows/release.yml)); файл контрольных сумм
формируется там же.

### Примечания

- FFmpeg/Pandoc/OCR-пакет **не входят** в архив: программа докачивает их при
  первом использовании (≈90 МБ, ≈35 МБ, ≈9 МБ) в папки `bin/` и `models/`
  рядом с exe — в этом и состоит философия Zero Setup; больше ничего не
  скачивается никогда.
- Linux/macOS: запуск из исходников — `pip install -r requirements.txt`,
  `python main.py gui`.
- Полный чейнжлог: [CHANGELOG.ru.md](../CHANGELOG.ru.md).

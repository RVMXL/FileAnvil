/* ==========================================================================
   FileAnvil — логика интерфейса (Спринт 3, v0.1.0).
   Vanilla JS без фреймворков и внешних запросов — работает офлайн.

   Слои:
     1. I18N    — словарь RU/EN (плоские ключи "a.b.c")
     2. ICONS   — inline-SVG иконки инструментов
     3. TOOLS   — реестр 15 операций (поля формы = параметры bridge.Api)
     4. Bridge  — window.pywebview.api; в браузере — MockApi (демо-режим)
     5. UI      — рендер плиток/форм/списков, DnD, модалки, тосты, темы
   ========================================================================== */
"use strict";

/* ============================== 1. Словари ============================== */

const I18N = {
  ru: {
    "modulesPill": "Модули",
    "heroTitle": "Перетащите файлы сюда",
    "heroSub": "Мы предложим подходящие инструменты: PDF, изображения, OCR, видео и аудио, документы, книги, таблицы и субтитры. Всё работает локально — файлы не покидают компьютер.",
    "browse": "Выбрать файлы",
    "suggestTitle": "Что сделать с файлами:",
    "back": "На главную",
    "dropzone": "Перетащите файлы сюда или нажмите «Выбрать файлы»",
    "pickFiles": "Выбрать файлы…",
    "clearFiles": "Очистить",
    "run": "Выполнить",
    "cancel": "Отмена",
    "results": "Готово — файлы результата",
    "openFile": "Открыть",
    "openFolder": "Папка",
    "filesNone": "Файлы не выбраны",
    "fileRemoved": "Файл убран из списка",
    "wrongType": "«{name}» не подходит для этого инструмента",
    "noPath": "Не удалось получить путь к «{name}». Запустите приложение через main.py gui",
    "openFail": "Не удалось открыть «{name}»: файл не найден или для него нет сопоставленной программы",
    "tooFew": "Нужно минимум {n} файл(ов)",
    "running": "Выполняется…",
    "waitingModule": "Ожидание установки модуля…",
    "canceled": "Операция отменена",
    "cancelNotSupported": "Эта операция не поддерживает отмену",
    "mockBadge": "Демо-режим: без Python-бэкенда",
    "outdirTitle": "Папка сохранения результата",
    "outdirPill": "Папка",
    "outdirHint": "По умолчанию результат сохраняется рядом с исходным файлом. Можно выбрать другую папку — тогда все результаты будут появляться в ней.",
    "outdirSrc": "Рядом с исходным файлом",
    "outdirCustom": "Выбранная папка:",
    "outdirNotChosen": "не выбрана",
    "outdirPick": "Выбрать папку…",
    "outdirReset": "Сбросить",
    "outdirDone": "Готово",
    "outdirSaved": "Результаты будут сохраняться в выбранную папку",
    "outdirDefault": "Результаты будут сохраняться рядом с исходными файлами",
    "mockPicked": "В демо-режиме добавлен пример: {name}",
    "cat": { "pdf": "PDF", "images": "Изображения", "ocr": "OCR — распознавание текста", "media": "Видео и аудио (FFmpeg)", "docs": "Документы (Pandoc)", "books": "Книги и документы в PDF", "tables": "Таблицы (openpyxl)", "subs": "Субтитры" },
    "needModule": "нужен модуль",
    "moduleModalTitle": "Нужен модуль",
    "installNow": "Скачать автоматически",
    "later": "Отмена",
    "retry": "Повторить",
    "close": "Закрыть",
    "modulesManager": "Менеджер модулей",
    "modulesManagerHint": "Модули скачиваются в папку программы и работают офлайн. Повторная установка обновляет версию.",
    "installAll": "Скачать недостающие",
    "mFailed": "ошибка установки",
    "install": "Установить",
    "reinstall": "Переустановить",
    "mReady": "установлен",
    "mMissing": "не установлен",
    "mUnsupported": "автозагрузка для этой ОС не настроена — установите вручную",
    "mNothing": "Устанавливать нечего: все нужные этой сборке модули уже встроены",
    "mVersion": "версия: {v}",
    "mSize": "размер: {s} МБ",
    "moduleDoneToast": "Модуль «{m}» установлен — продолжаем",
    "moduleErrorToast": "Ошибка установки «{m}»: {e}",
    "progressDownloading": "Скачивание…",
    "themeTitle": "Светлая/тёмная тема",
    "selectFilesFirst": "Сначала выберите файлы",
    "outDirHint": "Результат сохраняется рядом с исходным файлом.",
    "tools": {
      "pdf-merge": { "t": "Объединить PDF", "d": "Несколько PDF в один документ, порядок как в списке" },
      "pdf-split": { "t": "Разделить PDF", "d": "Каждая страница отдельно или по диапазонам" },
      "pdf-delete-pages": { "t": "Удалить страницы", "d": "Убрать лишние страницы, например 1,3-5" },
      "pdf-rotate": { "t": "Повернуть страницы", "d": "Поворот выбранных или всех страниц на 90/180/270°" },
      "pdf-compress": { "t": "Сжать PDF", "d": "Оптимизация без потерь или перерендер сканов" },
      "pdf-to-images": { "t": "PDF в картинки", "d": "Страницы в PNG, JPG или WEBP с выбором dpi" },
      "pdf-from-images": { "t": "Картинки в PDF", "d": "Собрать изображения в один PDF-документ" },
      "pdf-protect": { "t": "Защитить PDF", "d": "Установить пароль (AES-256)" },
      "pdf-unprotect": { "t": "Снять пароль", "d": "Расшифровать PDF, если пароль известен" },
      "img-convert": { "t": "Конвертация картинок", "d": "PNG, JPG, WEBP, BMP, ICO, TIFF, GIF, HEIC, AVIF (+SVG на вход)" },
      "img-resize": { "t": "Ресайз картинок", "d": "По ширине, высоте или проценту без искажений" },
      "img-compress": { "t": "Сжать фото", "d": "WEBP с понижением качества и ограничением стороны" },
      "img-to-animation": { "t": "Картинки в GIF/WebP", "d": "Анимация из набора кадров с настраиваемым темпом" },
      "ocr-recognize": { "t": "OCR: скан в текст", "d": "Русский и английский: TXT, DOCX или searchable PDF" },
      "media-convert": { "t": "Конвертер видео/аудио", "d": "MP4, MKV, WEBM, GIF, MP3, M4A, WAV, OGG, FLAC" },
      "media-trim": { "t": "Обрезать видео/аудио", "d": "Вырезать фрагмент: секунды или 00:01:30" },
      "media-normalize": { "t": "Нормализовать громкость", "d": "EBU R128 (loudnorm): видео без перекодирования" },
      "media-frames": { "t": "Кадры из видео", "d": "Один кадр по метке или серия кадров с частотой fps" },
      "media-slideshow": { "t": "Слайд-шоу в MP4", "d": "Картинки и музыка в ролик с длительностью слайда" },
      "doc-convert": { "t": "Конвертер документов", "d": "MD, DOCX, HTML, EPUB, TXT, RTF, ODT, LaTeX, RST, MediaWiki и PDF (typst); на входе тоже PDF — по текстовому слою" },
      "docs-to-pdf": { "t": "Книги в PDF", "d": "EPUB, XPS, FB2, CBZ и SVG в PDF тем же движком" },
      "table-convert": { "t": "Конвертер таблиц", "d": "XLSX ↔ CSV/TSV/JSON: выбор листа, автоширина колонок" },
      "subtitle-convert": { "t": "Конвертер субтитров", "d": "SRT, VTT и SBV (YouTube) в любом направлении" }
    },
    "opt": {
      "mode": "Режим",
      "modeEach": "Каждая страница отдельно",
      "modeRanges": "По диапазонам",
      "ranges": "Диапазоны",
      "rangesHint": "Например: 1-3,5 — каждый диапазон в свой файл",
      "pages": "Страницы",
      "pagesHint": "Например: 1,3-5. Пусто — все страницы",
      "pagesDelHint": "Например: 1,3-5",
      "angle": "Угол поворота",
      "level": "Уровень сжатия",
      "levelLight": "Лёгкий — без потерь, текст остаётся текстом",
      "levelMedium": "Средний — перерендер 120 dpi",
      "levelStrong": "Сильный — перерендер 96 dpi",
      "fmt": "Формат",
      "dpi": "DPI",
      "lang": "Язык распознавания",
      "langRuen": "Русский + английский",
      "langRu": "Русский",
      "langEn": "Английский",
      "outFormat": "Сохранить как",
      "outTxt": "Текст (.txt)",
      "outDocx": "Word (.docx)",
      "outPdf": "Searchable PDF (текстовый слой)",
      "forceOcr": "Принудительный OCR (даже при наличии текстового слоя)",
      "target": "Целевой формат",
      "quality": "Качество",
      "fps": "Частота кадров GIF",
      "width": "Ширина, px",
      "height": "Высота, px",
      "widthHint": "0 — как в исходном файле",
      "maxSide": "Макс. сторона, px",
      "maxSideHint": "0 — без ограничения",
      "percent": "Масштаб, %",
      "userPassword": "Пароль",
      "ownerPassword": "Пароль владельца (необязательно)",
      "password": "Пароль файла",
      "modePercent": "В процентах",
      "modeWidth": "По ширине",
      "modeHeight": "По высоте",
      "modeBoth": "Ширина и высота",
      "animFps": "Кадров в секунду",
      "start": "Начало",
      "end": "Конец",
      "timeHint": "Секунды или 00:01:30",
      "at": "Метка времени",
      "frameSingle": "Один кадр",
      "frameSequence": "Серия кадров",
      "seqFps": "Кадров в секунду",
      "videoFps": "Частота кадров видео",
      "slideDuration": "Длительность слайда, с",
      "audio": "Музыка (необязательно)",
      "pickAudio": "Выбрать музыку…",
      "sheet": "Номер листа",
      "sheetHint": "Какой лист XLSX конвертировать (первый — 1)"
    },
    "errTitle": "Ошибка"
  },

  en: {
    "modulesPill": "Modules",
    "heroTitle": "Drop your files here",
    "heroSub": "We will suggest the right tools: PDF, images, OCR, video and audio, documents, books, tables and subtitles. Everything runs locally — your files never leave the computer.",
    "browse": "Choose files",
    "suggestTitle": "What to do with these files:",
    "back": "Home",
    "dropzone": "Drop files here or click “Choose files”",
    "pickFiles": "Choose files…",
    "clearFiles": "Clear",
    "run": "Run",
    "cancel": "Cancel",
    "results": "Done — result files",
    "openFile": "Open",
    "openFolder": "Folder",
    "filesNone": "No files selected",
    "fileRemoved": "File removed from the list",
    "wrongType": "“{name}” is not suitable for this tool",
    "noPath": "Could not get the path of “{name}”. Launch the app via main.py gui",
    "openFail": "Could not open “{name}”: the file is missing or no program is associated with it",
    "tooFew": "At least {n} file(s) required",
    "running": "Running…",
    "waitingModule": "Waiting for module installation…",
    "canceled": "Operation canceled",
    "cancelNotSupported": "This operation cannot be canceled",
    "mockBadge": "Demo mode: no Python backend",
    "outdirTitle": "Output folder",
    "outdirPill": "Folder",
    "outdirHint": "By default results are saved next to the source file. You can pick another folder — then all results will go there.",
    "outdirSrc": "Next to the source file",
    "outdirCustom": "Selected folder:",
    "outdirNotChosen": "not selected",
    "outdirPick": "Choose folder…",
    "outdirReset": "Reset",
    "outdirDone": "Done",
    "outdirSaved": "Results will be saved to the selected folder",
    "outdirDefault": "Results will be saved next to the source files",
    "mockPicked": "Demo sample added: {name}",
    "cat": { "pdf": "PDF", "images": "Images", "ocr": "OCR — text recognition", "media": "Video & audio (FFmpeg)", "docs": "Documents (Pandoc)", "books": "Books & documents to PDF", "tables": "Tables (openpyxl)", "subs": "Subtitles" },
    "needModule": "module required",
    "moduleModalTitle": "Module required",
    "installNow": "Download automatically",
    "later": "Cancel",
    "retry": "Retry",
    "close": "Close",
    "modulesManager": "Module manager",
    "modulesManagerHint": "Modules are downloaded into the app folder and work offline. Reinstalling updates the version.",
    "installAll": "Download all missing",
    "mFailed": "installation failed",
    "install": "Install",
    "reinstall": "Reinstall",
    "mReady": "installed",
    "mMissing": "not installed",
    "mUnsupported": "auto-download is not configured for this OS — install manually",
    "mNothing": "Nothing to install: every module this build needs is already built in",
    "mVersion": "version: {v}",
    "mSize": "size: {s} MB",
    "moduleDoneToast": "Module “{m}” installed — resuming",
    "moduleErrorToast": "Installation of “{m}” failed: {e}",
    "progressDownloading": "Downloading…",
    "themeTitle": "Light/dark theme",
    "selectFilesFirst": "Select files first",
    "outDirHint": "Results are saved next to the source file.",
    "tools": {
      "pdf-merge": { "t": "Merge PDF", "d": "Several PDFs into one, keeping the list order" },
      "pdf-split": { "t": "Split PDF", "d": "Each page separately or by ranges" },
      "pdf-delete-pages": { "t": "Delete pages", "d": "Remove extra pages, e.g. 1,3-5" },
      "pdf-rotate": { "t": "Rotate pages", "d": "Rotate selected or all pages by 90/180/270°" },
      "pdf-compress": { "t": "Compress PDF", "d": "Lossless optimization or scan re-rendering" },
      "pdf-to-images": { "t": "PDF to images", "d": "Pages to PNG, JPG or WEBP with dpi control" },
      "pdf-from-images": { "t": "Images to PDF", "d": "Bundle images into a single PDF document" },
      "pdf-protect": { "t": "Protect PDF", "d": "Set a password (AES-256)" },
      "pdf-unprotect": { "t": "Remove password", "d": "Decrypt a PDF if the password is known" },
      "img-convert": { "t": "Convert images", "d": "PNG, JPG, WEBP, BMP, ICO, TIFF, GIF, HEIC, AVIF (+SVG input)" },
      "img-resize": { "t": "Resize images", "d": "By width, height or percent without distortion" },
      "img-compress": { "t": "Compress photos", "d": "WEBP with lower quality and side limit" },
      "img-to-animation": { "t": "Images to GIF/WebP", "d": "Animation from a set of frames with adjustable pace" },
      "ocr-recognize": { "t": "OCR: scan to text", "d": "Russian and English: TXT, DOCX or searchable PDF" },
      "media-convert": { "t": "Video/audio converter", "d": "MP4, MKV, WEBM, GIF, MP3, M4A, WAV, OGG, FLAC" },
      "media-trim": { "t": "Trim video/audio", "d": "Cut a fragment: seconds or 00:01:30" },
      "media-normalize": { "t": "Normalize volume", "d": "EBU R128 (loudnorm): video is copied without re-encoding" },
      "media-frames": { "t": "Frames from video", "d": "One frame by timestamp or a series at a given fps" },
      "media-slideshow": { "t": "Slideshow to MP4", "d": "Images and music into a video with per-slide duration" },
      "doc-convert": { "t": "Document converter", "d": "MD, DOCX, HTML, EPUB, TXT, RTF, ODT, LaTeX, RST, MediaWiki and PDF (typst); PDF is accepted on input too, via its text layer" },
      "docs-to-pdf": { "t": "Books to PDF", "d": "EPUB, XPS, FB2, CBZ and SVG converted to PDF by the same engine" },
      "table-convert": { "t": "Table converter", "d": "XLSX ↔ CSV/TSV/JSON: sheet picker, auto column width" },
      "subtitle-convert": { "t": "Subtitle converter", "d": "SRT, VTT and SBV (YouTube) in any direction" }
    },
    "opt": {
      "mode": "Mode",
      "modeEach": "Each page separately",
      "modeRanges": "By ranges",
      "ranges": "Ranges",
      "rangesHint": "Example: 1-3,5 — each range goes to its own file",
      "pages": "Pages",
      "pagesHint": "Example: 1,3-5. Empty — all pages",
      "pagesDelHint": "Example: 1,3-5",
      "angle": "Rotation angle",
      "level": "Compression level",
      "levelLight": "Light — lossless, text stays text",
      "levelMedium": "Medium — 120 dpi re-render",
      "levelStrong": "Strong — 96 dpi re-render",
      "fmt": "Format",
      "dpi": "DPI",
      "lang": "Recognition language",
      "langRuen": "Russian + English",
      "langRu": "Russian",
      "langEn": "English",
      "outFormat": "Save as",
      "outTxt": "Text (.txt)",
      "outDocx": "Word (.docx)",
      "outPdf": "Searchable PDF (text layer)",
      "forceOcr": "Force OCR (even if a text layer exists)",
      "target": "Target format",
      "quality": "Quality",
      "fps": "GIF frame rate",
      "width": "Width, px",
      "height": "Height, px",
      "widthHint": "0 — same as the source file",
      "maxSide": "Max side, px",
      "maxSideHint": "0 — no limit",
      "percent": "Scale, %",
      "userPassword": "Password",
      "ownerPassword": "Owner password (optional)",
      "password": "File password",
      "modePercent": "By percent",
      "modeWidth": "By width",
      "modeHeight": "By height",
      "modeBoth": "Width and height",
      "animFps": "Frames per second",
      "start": "Start",
      "end": "End",
      "timeHint": "Seconds or 00:01:30",
      "at": "Timestamp",
      "frameSingle": "Single frame",
      "frameSequence": "Frame sequence",
      "seqFps": "Frames per second",
      "videoFps": "Video frame rate",
      "slideDuration": "Slide duration, s",
      "audio": "Music (optional)",
      "pickAudio": "Choose audio…",
      "sheet": "Sheet number",
      "sheetHint": "Which XLSX sheet to convert (first is 1)"
    },
    "errTitle": "Error"
  }
};

/* ============================== 2. Иконки =============================== */

const ICONS = {
  "pdf-merge": '<path d="M7 3h7l4 4v6" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linejoin="round"/><path d="M14 3v4h4" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linejoin="round"/><path d="M3 12h8m0 0-3-3m3 3-3 3" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round"/><rect x="3" y="16" width="12" height="5" rx="1.4" fill="none" stroke="currentColor" stroke-width="1.7"/>',
  "pdf-split": '<path d="M8 3h7l4 4v14H8z" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linejoin="round"/><path d="M15 3v4h4" fill="none" stroke="currentColor" stroke-width="1.7"/><path d="M12 9v6m0 0 2.5-2.5M12 15l-2.5-2.5" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round"/>',
  "pdf-delete-pages": '<path d="M8 3h7l4 4v14H8z" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linejoin="round"/><path d="M15 3v4h4" fill="none" stroke="currentColor" stroke-width="1.7"/><path d="M11 11h6M14 8.5V13.5" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round"/>',
  "pdf-rotate": '<path d="M4 10a8 8 0 1 1 2.3 6.3" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round"/><path d="M4 15v-5h5" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"/>',
  "pdf-compress": '<path d="M4 9V4h5M20 9V4h-5M4 15v5h5M20 15v5h-5" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"/><path d="M9.5 12h5" stroke="currentColor" stroke-width="1.7" stroke-linecap="round"/>',
  "pdf-to-images": '<path d="M8 3h7l4 4v14H8z" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linejoin="round"/><path d="M15 3v4h4" fill="none" stroke="currentColor" stroke-width="1.7"/><circle cx="11.5" cy="11" r="1.6" fill="currentColor"/><path d="m10 18 3-3.4 2 2 1.5-1.6L19 18z" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linejoin="round"/>',
  "pdf-from-images": '<rect x="3" y="3" width="10" height="10" rx="1.6" fill="none" stroke="currentColor" stroke-width="1.7"/><circle cx="6.6" cy="6.6" r="1.4" fill="currentColor"/><path d="m4 11 3-3.2 2.6 2.6L11 9l2 2.4" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linejoin="round"/><path d="M17 8h4v13H8v-4" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linejoin="round"/>',
  "pdf-protect": '<rect x="5" y="10" width="14" height="10" rx="2" fill="none" stroke="currentColor" stroke-width="1.7"/><path d="M8 10V7a4 4 0 0 1 8 0v3" fill="none" stroke="currentColor" stroke-width="1.7"/><circle cx="12" cy="15" r="1.7" fill="currentColor"/>',
  "pdf-unprotect": '<rect x="5" y="10" width="14" height="10" rx="2" fill="none" stroke="currentColor" stroke-width="1.7"/><path d="M8 10V7a4 4 0 0 1 7.5-2" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round"/><path d="m9.5 14.5 5 5m0-5-5 5" stroke="currentColor" stroke-width="1.7" stroke-linecap="round"/>',
  "img-convert": '<rect x="3" y="4" width="12" height="9" rx="1.6" fill="none" stroke="currentColor" stroke-width="1.7"/><circle cx="6.8" cy="7.4" r="1.3" fill="currentColor"/><path d="m4.5 11 2.6-2.6 2.2 2.2 1.6-1.6 2.1 2" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linejoin="round"/><path d="M14 16h7m0 0-2.5-2.5M21 16l-2.5 2.5" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"/>',
  "img-resize": '<path d="M3 9V3h6M21 15v6h-6" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"/><rect x="7" y="7" width="10" height="10" rx="1.6" fill="none" stroke="currentColor" stroke-width="1.7"/>',
  "img-compress": '<circle cx="12" cy="12" r="8.5" fill="none" stroke="currentColor" stroke-width="1.7"/><path d="M12 7.5v5m0 0 2-2m-2 2-2-2" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"/><path d="M9 15.5h6" stroke="currentColor" stroke-width="1.6" stroke-linecap="round"/>',
  "img-to-animation": '<rect x="3" y="7" width="7" height="9" rx="1.4" fill="none" stroke="currentColor" stroke-width="1.6"/><rect x="14" y="7" width="7" height="9" rx="1.4" fill="none" stroke="currentColor" stroke-width="1.6"/><path d="m10 11.5 3.5-2.5v5z" fill="currentColor"/><path d="M5.5 3.5h13M5.5 19.5h13" stroke="currentColor" stroke-width="1.4" stroke-linecap="round"/>',
  "ocr-recognize": '<path d="M4 7V4h3M20 7V4h-3M4 17v3h3M20 17v3h-3" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round"/><path d="M7 9.5h10M7 12h10M7 14.5h6" stroke="currentColor" stroke-width="1.6" stroke-linecap="round"/>',
  "media-convert": '<rect x="3" y="5" width="18" height="12" rx="2" fill="none" stroke="currentColor" stroke-width="1.7"/><path d="m10 8.5 5 3-5 3z" fill="currentColor"/><path d="M8 20.5h8" stroke="currentColor" stroke-width="1.7" stroke-linecap="round"/>',
  "media-trim": '<path d="M6 3v6a3 3 0 0 0 3 3h6a3 3 0 0 1 3 3v6" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round"/><path d="M6 3v2m0 0H4m2 0h2M18 21v-2m0 0h-2m2 0h2" stroke="currentColor" stroke-width="1.7" stroke-linecap="round"/><path d="M12 9v2" stroke="currentColor" stroke-width="1.7" stroke-linecap="round"/>',
  "media-normalize": '<path d="M4 10v4h3l4 4V6l-4 4z" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linejoin="round"/><path d="M14.5 9.5a4 4 0 0 1 0 5m2.5-8a8 8 0 0 1 0 11" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round"/>',
  "media-frames": '<rect x="3" y="5" width="18" height="12" rx="2" fill="none" stroke="currentColor" stroke-width="1.7"/><path d="m10 8.5 5 3-5 3z" fill="currentColor"/><circle cx="19.5" cy="19.5" r="2.5" fill="none" stroke="currentColor" stroke-width="1.5"/><path d="M19.5 18.2v1.4l1 .6" stroke="currentColor" stroke-width="1.3" stroke-linecap="round"/>',
  "media-slideshow": '<rect x="3" y="4" width="18" height="13" rx="2" fill="none" stroke="currentColor" stroke-width="1.7"/><path d="m7 13 3.5-4 2.6 3 1.8-2.2L17 13z" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linejoin="round"/><path d="M7 20.5h10m-8-13h2m2 0h2m2 0h2" stroke="currentColor" stroke-width="1.4" stroke-linecap="round"/>',
  "doc-convert": '<path d="M6 3h8l4 4v14H6z" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linejoin="round"/><path d="M14 3v4h4" fill="none" stroke="currentColor" stroke-width="1.7"/><path d="M9 12h6M9 15.5h6" stroke="currentColor" stroke-width="1.6" stroke-linecap="round"/>',
  "docs-to-pdf": '<path d="M5 4.5A1.5 1.5 0 0 1 6.5 3H13l4.5 4.5V14H5z" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linejoin="round"/><path d="M13 3v4.5h4.5" fill="none" stroke="currentColor" stroke-width="1.6"/><path d="M13.5 21h8v-7h-8z" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linejoin="round"/><path d="M15 16.2h4M15 18.4h4" stroke="currentColor" stroke-width="1.3" stroke-linecap="round"/><path d="M5 17h5" stroke="currentColor" stroke-width="1.6" stroke-linecap="round"/>',
  "table-convert": '<rect x="3" y="4" width="18" height="16" rx="1.8" fill="none" stroke="currentColor" stroke-width="1.7"/><path d="M3 9.5h18M3 15h18M9 4v16M15 4v16" fill="none" stroke="currentColor" stroke-width="1.4"/>',
  "subtitle-convert": '<rect x="3" y="5" width="18" height="14" rx="2" fill="none" stroke="currentColor" stroke-width="1.7"/><path d="M6 14.5h5M13.5 14.5h4.5M6 11h8" stroke="currentColor" stroke-width="1.7" stroke-linecap="round"/>'
};

function svgIcon(id, cls) {
  return `<svg class="${cls || "ic"}" viewBox="0 0 24 24">${ICONS[id] || ""}</svg>`;
}

/* ============================ 3. Реестр тулов =========================== */
/* Поля формы — это параметры, которые уйдут в bridge.Api.run_tool().
   showIf — условное отображение поля (сравнение со значением другого поля). */

const TOOLS = {
  "pdf-merge":        { cat: "pdf",    accept: "pdf",    multiple: true, minFiles: 2, inputs: [] },
  "pdf-split":        { cat: "pdf",    accept: "pdf",    multiple: false, inputs: [
    { key: "mode", type: "select", label: "opt.mode", def: "each", options: [
      { v: "each", l: "opt.modeEach" }, { v: "ranges", l: "opt.modeRanges" }] },
    { key: "ranges", type: "text", label: "opt.ranges", hint: "opt.rangesHint", full: true, showIf: { mode: "ranges" }, optional: true }] },
  "pdf-delete-pages": { cat: "pdf",    accept: "pdf",    multiple: false, inputs: [
    { key: "pages", type: "text", label: "opt.pages", hint: "opt.pagesDelHint", placeholder: "1,3-5", full: true }] },
  "pdf-rotate":       { cat: "pdf",    accept: "pdf",    multiple: false, inputs: [
    { key: "angle", type: "select", label: "opt.angle", def: "90", options: [
      { v: "90", l: "90°" }, { v: "180", l: "180°" }, { v: "270", l: "270°" }, { v: "-90", l: "-90°" }] },
    { key: "pages", type: "text", label: "opt.pages", hint: "opt.pagesHint", optional: true }] },
  "pdf-compress":     { cat: "pdf",    accept: "pdf",    multiple: false, inputs: [
    { key: "level", type: "select", label: "opt.level", def: "medium", full: true, options: [
      { v: "light", l: "opt.levelLight" }, { v: "medium", l: "opt.levelMedium" }, { v: "strong", l: "opt.levelStrong" }] }] },
  "pdf-to-images":    { cat: "pdf",    accept: "pdf",    multiple: false, inputs: [
    { key: "fmt", type: "select", label: "opt.fmt", def: "png", options: [
      { v: "png", l: "PNG" }, { v: "jpg", l: "JPG" }, { v: "webp", l: "WEBP" }] },
    { key: "dpi", type: "number", label: "opt.dpi", def: 150, min: 72, max: 600 },
    { key: "pages", type: "text", label: "opt.pages", hint: "opt.pagesHint", optional: true }] },
  "pdf-from-images":  { cat: "pdf",    accept: "images", multiple: true, minFiles: 1, inputs: [] },
  "pdf-protect":      { cat: "pdf",    accept: "pdf",    multiple: false, inputs: [
    { key: "user_password", type: "password", label: "opt.userPassword" },
    { key: "owner_password", type: "password", label: "opt.ownerPassword", optional: true }] },
  "pdf-unprotect":    { cat: "pdf",    accept: "pdf",    multiple: false, inputs: [
    { key: "password", type: "password", label: "opt.password" }] },
  "img-convert":      { cat: "images", accept: "images", multiple: true, minFiles: 1, inputs: [
    { key: "fmt", type: "select", label: "opt.fmt", def: "webp", options: [
      { v: "png", l: "PNG" }, { v: "jpg", l: "JPG" }, { v: "webp", l: "WEBP" }, { v: "bmp", l: "BMP" },
      { v: "ico", l: "ICO" }, { v: "tiff", l: "TIFF" }, { v: "gif", l: "GIF" }] },
    { key: "quality", type: "range", label: "opt.quality", def: 85, min: 1, max: 100 },
    { key: "max_side", type: "number", label: "opt.maxSide", hint: "opt.maxSideHint", optional: true, placeholder: "0" }] },
  "img-resize":       { cat: "images", accept: "images", multiple: true, minFiles: 1, inputs: [
    { key: "mode", type: "select", label: "opt.mode", def: "percent", options: [
      { v: "percent", l: "opt.modePercent" }, { v: "width", l: "opt.modeWidth" },
      { v: "height", l: "opt.modeHeight" }, { v: "both", l: "opt.modeBoth" }] },
    { key: "percent", type: "number", label: "opt.percent", def: 50, min: 1, showIf: { mode: "percent" } },
    { key: "width", type: "number", label: "opt.width", def: 1920, min: 1, showIf: { mode: "width" } },
    { key: "height", type: "number", label: "opt.height", def: 1080, min: 1, showIf: { mode: "height" } },
    { key: "width", type: "number", label: "opt.width", def: 1920, min: 1, showIf: { mode: "both" }, sub: "w" },
    { key: "height", type: "number", label: "opt.height", def: 1080, min: 1, showIf: { mode: "both" }, sub: "h" }] },
  "img-compress":     { cat: "images", accept: "images", multiple: true, minFiles: 1, inputs: [
    { key: "quality", type: "range", label: "opt.quality", def: 72, min: 1, max: 100 },
    { key: "max_side", type: "number", label: "opt.maxSide", hint: "opt.maxSideHint", def: 2000 }] },
  "img-to-animation": { cat: "images", accept: "images", multiple: true, minFiles: 2, inputs: [
    { key: "fmt", type: "select", label: "opt.fmt", def: "gif", options: [
      { v: "gif", l: "GIF" }, { v: "webp", l: "WEBP" }] },
    { key: "fps", type: "number", label: "opt.animFps", def: 8, min: 1, max: 60 },
    { key: "quality", type: "range", label: "opt.quality", def: 85, min: 1, max: 100,
      showIf: { fmt: "webp" } }] },
  "ocr-recognize":    { cat: "ocr",    accept: "ocr",    multiple: false, needs: "ocr_cyrillic",
                      needsNote: "ru", inputs: [
    { key: "lang", type: "select", label: "opt.lang", def: "ru+en", options: [
      { v: "ru+en", l: "opt.langRuen" }, { v: "ru", l: "opt.langRu" }, { v: "en", l: "opt.langEn" }] },
    { key: "out_format", type: "select", label: "opt.outFormat", def: "txt", options: [
      { v: "txt", l: "opt.outTxt" }, { v: "docx", l: "opt.outDocx" }, { v: "searchable_pdf", l: "opt.outPdf" }] },
    { key: "dpi", type: "number", label: "opt.dpi", def: 300, min: 96, max: 600 },
    { key: "force_ocr", type: "checkbox", label: "opt.forceOcr", full: true }] },
  "media-convert":    { cat: "media",  accept: "media",  multiple: false, needs: "ffmpeg", cancelable: true, inputs: [
    { key: "target", type: "select", label: "opt.target", def: "mp3", options: [
      { v: "mp3", l: "MP3" }, { v: "m4a", l: "M4A" }, { v: "wav", l: "WAV" }, { v: "ogg", l: "OGG" },
      { v: "flac", l: "FLAC" }, { v: "mp4", l: "MP4" }, { v: "mkv", l: "MKV" }, { v: "webm", l: "WEBM" },
      { v: "gif", l: "GIF" }] },
    { key: "quality", type: "range", label: "opt.quality", def: 7, min: 1, max: 10 },
    { key: "fps", type: "number", label: "opt.fps", def: 12, min: 1, max: 60, showIf: { target: "gif" } },
    { key: "width", type: "number", label: "opt.width", hint: "opt.widthHint", def: 480,
      showIf: { target: ["mp4", "mkv", "webm", "gif"] } }] },
  "media-trim":       { cat: "media",  accept: "media",  multiple: false, needs: "ffmpeg", cancelable: true, inputs: [
    { key: "start", type: "text", label: "opt.start", hint: "opt.timeHint", placeholder: "0:00" },
    { key: "end", type: "text", label: "opt.end", hint: "opt.timeHint", placeholder: "0:30" },
    { key: "quality", type: "range", label: "opt.quality", def: 7, min: 1, max: 10 }] },
  "media-normalize":  { cat: "media",  accept: "media",  multiple: false, needs: "ffmpeg", cancelable: true, inputs: [] },
  "media-frames":     { cat: "media",  accept: "media",  multiple: false, needs: "ffmpeg", cancelable: true, inputs: [
    { key: "mode", type: "select", label: "opt.mode", def: "single", options: [
      { v: "single", l: "opt.frameSingle" }, { v: "sequence", l: "opt.frameSequence" }] },
    { key: "at", type: "text", label: "opt.at", hint: "opt.timeHint", placeholder: "0:05",
      showIf: { mode: "single" } },
    { key: "fps", type: "number", label: "opt.seqFps", def: 1, min: 1, max: 60,
      showIf: { mode: "sequence" } },
    { key: "fmt", type: "select", label: "opt.fmt", def: "png", options: [
      { v: "png", l: "PNG" }, { v: "jpg", l: "JPG" }] }] },
  "media-slideshow":  { cat: "media",  accept: "images", multiple: true, minFiles: 1,
                      needs: "ffmpeg", cancelable: true, inputs: [
    { key: "duration", type: "number", label: "opt.slideDuration", def: 3, min: 1, max: 60 },
    { key: "fps", type: "number", label: "opt.videoFps", def: 30, min: 1, max: 60 },
    { key: "width", type: "number", label: "opt.width", def: 1920, min: 256, max: 3840 },
    { key: "quality", type: "range", label: "opt.quality", def: 7, min: 1, max: 10 },
    { key: "audio", type: "filepick", label: "opt.audio", full: true }] },
  "doc-convert":      { cat: "docs",   accept: "docs",   multiple: false, needs: "pandoc", cancelable: true, inputs: [
    { key: "target", type: "select", label: "opt.target", def: "docx", options: [
      { v: "docx", l: "DOCX" }, { v: "html", l: "HTML" }, { v: "md", l: "Markdown" }, { v: "epub", l: "EPUB" },
      { v: "txt", l: "TXT" }, { v: "rtf", l: "RTF" }, { v: "odt", l: "ODT" },
      { v: "latex", l: "LaTeX" }, { v: "rst", l: "reStructuredText" }, { v: "mediawiki", l: "MediaWiki" },
      { v: "pdf", l: "PDF (typst)" }] }] },
  "docs-to-pdf":      { cat: "books",  accept: "books",  multiple: true, minFiles: 1, inputs: [] },
  "table-convert":    { cat: "tables", accept: "tables", multiple: false, inputs: [
    { key: "target", type: "select", label: "opt.target", def: "csv", options: [
      { v: "csv", l: "CSV" }, { v: "tsv", l: "TSV" }, { v: "json", l: "JSON" }, { v: "xlsx", l: "XLSX" }] },
    { key: "sheet", type: "number", label: "opt.sheet", hint: "opt.sheetHint", def: 1, min: 1,
      showIf: { target: ["csv", "tsv", "json"] } }] },
  "subtitle-convert": { cat: "subs",   accept: "subs",   multiple: false, inputs: [
    { key: "target", type: "select", label: "opt.target", def: "vtt", options: [
      { v: "srt", l: "SRT" }, { v: "vtt", l: "WebVTT" }, { v: "sbv", l: "SBV (YouTube)" }] }] }
};

const CATEGORIES = ["pdf", "images", "books", "ocr", "media", "docs", "tables", "subs"];

const NEED_BY_CAT = { media: "ffmpeg", docs: "pandoc", ocr: "ocr_cyrillic" };

/* ============================= 4. Bridge ================================ */

let api = null;                 // pywebview.api | HttpApi | MockApi
let APP_STATE = null;           // ответ get_state(): версия, модули, настройки
let UNAVAILABLE = new Set();    // инструменты, недоступные на платформе (0.5.3)
let MOCK = false;               // true — браузерный демо-режим

const FALLBACK_ACCEPT = {
  pdf: [".pdf"],
  images: [".png", ".jpg", ".jpeg", ".webp", ".bmp", ".ico", ".tif", ".tiff", ".gif", ".svg",
           ".heic", ".heif", ".avif"],
  media: [".mp4", ".mkv", ".webm", ".avi", ".mov", ".flv", ".wmv", ".ts", ".m4v",
          ".mp3", ".m4a", ".wav", ".ogg", ".flac", ".aac", ".opus", ".wma"],
  docs: [".md", ".markdown", ".docx", ".html", ".htm", ".epub", ".txt", ".odt", ".csv", ".tsv", ".json",
         ".tex", ".latex", ".rst", ".wiki", ".mediawiki", ".pdf"],
  books: [".epub", ".xps", ".oxps", ".fb2", ".cbz", ".cbr", ".svg"],
  tables: [".xlsx", ".csv", ".tsv", ".json"],
  subs: [".srt", ".vtt", ".sbv"],
  ocr: [".pdf", ".png", ".jpg", ".jpeg", ".webp", ".bmp", ".ico", ".tif", ".tiff", ".gif", ".svg",
        ".heic", ".heif", ".avif"],
  any: []
};

function acceptFor(group) {
  return (APP_STATE && APP_STATE.accept && APP_STATE.accept[group]) || FALLBACK_ACCEPT[group] || [];
}

/* Демо-режим: интерфейс полностью живой, операции имитируются.
   Нужен для предпросмотра в браузере и для тестов вёрстки. */
/* HTTP-мост для Android (0.4.0): тот же набор методов, что у pywebview.api,
   но каждый вызов — POST /api/<метод> с JSON-массивом аргументов. События
   (tool:*, module:*) интерфейс получает опросом GET /api/events. */
async function httpCall(method, args) {
  const r = await fetch("/api/" + method, { method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(args || []) });
  if (!r.ok) throw new Error((await r.json()).error || ("HTTP " + r.status));
  return r.json();
}

const HttpApi = {
  get_state() { return httpCall("get_state"); },
  install_module(m, f) { return httpCall("install_module", [m, !!f]); },
  run_tool(t, p) { return httpCall("run_tool", [t, p]); },
  cancel_run(id) { return httpCall("cancel_run", [id]); },
  pick_files(g, m) { return httpCall("pick_files", [g, m !== false]); },
  pick_save(n) { return httpCall("pick_save", [n || ""]); },
  pick_folder() { return httpCall("pick_folder"); },
  open_path(p, r) { return httpCall("open_path", [p, !!r]); },
  file_info(p) { return httpCall("file_info", [p]); },
  save_settings(th, lo, od) {
    return httpCall("save_settings", [th, lo, od === undefined ? null : od]);
  }
};

async function probeHttpApi(ms = 900) {
  try {
    const c = new AbortController();
    const timer = setTimeout(() => c.abort(), ms);
    const r = await fetch("/api/events", { signal: c.signal });
    clearTimeout(timer);
    return r.ok;
  } catch (e) { return false; }
}

function startHttpEventPolling(intervalMs = 350) {
  const tick = async () => {
    try {
      const evs = await (await fetch("/api/events")).json();
      evs.forEach((ev) => window.__faDispatch(ev));
    } catch (e) { /* сервер ещё не готов — продолжаем опрос */ }
  };
  setInterval(tick, intervalMs);
  tick();
}

const MockApi = {
  _installed: new Set(["ocr_cyrillic"]),       // как в реальной установке

  _modules() {
    const titles = {
      ffmpeg: "FFmpeg (видео и аудио)",
      pandoc: "Pandoc (конвертер документов)",
      ocr_cyrillic: "Языковой пакет OCR (русский + английский)",
      typst: "typst (движок PDF для Pandoc)"
    };
    const mods = {};
    for (const key of Object.keys(titles)) {
      const ready = MockApi._installed.has(key);
      mods[key] = { key, title: titles[key], ready,
        missing_files: ready ? [] : [key],
        size_mb: ready ? 9.1 : null,
        version: ready ? "mock 1.0" : null,
        platform_supported: true, path: "" };
    }
    return mods;
  },

  get_state() {
    return Promise.resolve({
      app: { name: "FileAnvil", version: "0.3.0", sprint: 5 },
      platform: "browser",
      settings: { theme: localStorage.getItem("fa-theme") || "light",
                  locale: localStorage.getItem("fa-locale") || "ru",
                  output_dir: localStorage.getItem("fa-outdir") || "" },
      accept: FALLBACK_ACCEPT,
      modules: MockApi._modules()
    });
  },
  install_module(module) {
    const steps = [[10, "mock"], [35, "mock"], [62, "mock"], [88, "mock"]];
    steps.forEach(([p, m], i) => setTimeout(() =>
      window.__faDispatch({ type: "module:progress", module, percent: p, message: `${t("progressDownloading")} ${p}%` }), 350 * (i + 1)));
    setTimeout(() => {
      MockApi._installed.add(module);
      window.__faDispatch({ type: "module:done", module });
    }, 350 * (steps.length + 1));
    return Promise.resolve({ started: true });
  },
  run_tool(tool, params) {
    const run_id = "mock" + Math.random().toString(16).slice(2, 8);
    const tick = (pct, msg) => window.__faDispatch({ type: "tool:progress", run_id, percent: pct, message: msg });
    const needs = TOOLS[tool] && TOOLS[tool].needs;
    const notReady = needs && !MockApi._installed.has(needs);
    [15, 45, 75].forEach((p, i) => setTimeout(() => tick(p, `${t("running")} ${p}%`), 400 * (i + 1)));
    setTimeout(() => {
      if (notReady) {
        window.__faDispatch({ type: "module:needed", run_id, module: needs,
          message: `Demo: ${needs} is not installed. Download automatically?`,
          approx_size_mb: needs === "ffmpeg" ? 90 : 35, platform_supported: true });
        return;
      }
      const src = (params.file || (params.files || [])[0] || "/mock/input.pdf");
      const base = String(src).replace(/[\\/]/g, "_").slice(-28);
      const out = { path: `/mock/output/${tool}__${base}.out`, name: `${tool}__${base}.out`, size_mb: 1.3 };
      window.__faDispatch({ type: "tool:done", run_id, outputs: [out],
        stats: { seconds: 2.5 }, seconds: 2.5 });
    }, 400 * 4);
    return Promise.resolve({ run_id });
  },
  cancel_run() { return Promise.resolve({ canceled: false }); },
  pick_files(group, multiple) {
    const samples = {
      pdf: ["/mock/sample1.pdf", "/mock/sample2.pdf"],
      images: ["/mock/photo1.jpg", "/mock/photo2.png"],
      media: ["/mock/video.mp4"],
      docs: ["/mock/document.md"],
      books: ["/mock/book.epub"],
      tables: ["/mock/table.xlsx"],
      subs: ["/mock/subs.srt"],
      ocr: ["/mock/scan.pdf"],
      any: ["/mock/report.pdf", "/mock/photo1.jpg", "/mock/video.mp4", "/mock/document.md"]
    };
    const files = samples[group] || samples.any;
    return Promise.resolve(multiple ? files : [files[0]]);
  },
  pick_save(name) { return Promise.resolve("/mock/output/" + (name || "result")); },
  pick_folder() { return Promise.resolve("/mock/output"); },
  open_path(path) { toast(`Mock open_path: ${path}`); return Promise.resolve(true); },
  save_settings(theme, locale, output_dir) {
    if (theme) localStorage.setItem("fa-theme", theme);
    if (locale) localStorage.setItem("fa-locale", locale);
    if (output_dir !== undefined && output_dir !== null) {
      localStorage.setItem("fa-outdir", output_dir);
    }
    return Promise.resolve({ theme, locale, output_dir });
  }
};

function waitForBridge(timeoutMs) {
  const deadline = Date.now() + timeoutMs;
  return new Promise((resolve) => {
    (function poll() {
      if (window.pywebview && window.pywebview.api) { resolve(true); return; }
      if (Date.now() > deadline) { resolve(false); return; }
      setTimeout(poll, 80);
    })();
  });
}

/* ======================= 5. Состояние интерфейса ========================= */

let LOCALE = "ru";
let THEME = "light";
let activeTool = null;          // id открытого инструмента
let toolFiles = [];             // [{path, name, size}]
let activeRun = null;           // {run_id, tool, params}
let pendingRun = null;          // параметры для авто-повтора после установки модуля
let moduleInstalling = null;    // ключ модуля, ставящегося сейчас из модального окна «нужен модуль»
const moduleUiState = {};       // {key: {state: "installing"|"ok"|"error", percent, message}} — статус установки модуля (в т.ч. из менеджера)

const $ = (sel) => document.querySelector(sel);

function t(key, params) {
  const parts = String(key).split(".");
  let node = I18N[LOCALE];
  for (const p of parts) node = node && node[p];
  if (node === undefined) node = I18N.ru[parts[0]];
  if (node === undefined) return key;
  let s = typeof node === "string" ? node : String(node);
  if (params) for (const [k, v] of Object.entries(params)) s = s.split(`{${k}}`).join(v);
  return s;
}

function toast(message, kind) {
  const box = document.createElement("div");
  box.className = "toast" + (kind ? " " + kind : "");
  box.textContent = message;
  $("#toasts").appendChild(box);
  setTimeout(() => box.remove(), 6000);
}

function applyI18nStatic() {
  document.querySelectorAll("[data-i18n]").forEach((el) => {
    el.textContent = t(el.getAttribute("data-i18n"));
  });
  document.querySelectorAll("[data-i18n-title]").forEach((el) => {
    el.title = t(el.getAttribute("data-i18n-title"));
  });
  document.documentElement.lang = LOCALE;
}

/* -------------------------------- темы ---------------------------------- */

function applyTheme(theme) {
  THEME = theme === "dark" ? "dark" : "light";
  document.documentElement.dataset.theme = THEME;
  $("#icon-sun").hidden = THEME !== "dark";   // в тёмной теме предлагаем солнце
  $("#icon-moon").hidden = THEME === "dark";
  localStorage.setItem("fa-theme", THEME);
  if (api && api.save_settings) api.save_settings(THEME, null);
}

/* -------------------------------- язык ---------------------------------- */

function applyLocale(locale) {
  LOCALE = locale === "en" ? "en" : "ru";
  document.documentElement.lang = LOCALE;
  localStorage.setItem("fa-locale", LOCALE);
  if (api && api.save_settings) api.save_settings(null, LOCALE);
  applyI18nStatic();
  document.querySelectorAll(".lang-switch button").forEach((b) =>
    b.classList.toggle("active", b.dataset.locale === LOCALE));
  renderHome();                                // перерисовать плитки
  if (activeTool && !$("#view-tool").hidden) {
    fillToolHead(activeTool);                  // заголовок инструмента
    renderOptions();                           // и подписи полей формы
  }
  if (!$("#modal-modules").hidden) renderModulesModal();
}

/* ======================= 6. Главный экран (плитки) ======================= */

function moduleReady(key) {
  return !!(APP_STATE && APP_STATE.modules[key] && APP_STATE.modules[key].ready);
}

/* 0.5.3: инструменты, недоступные на платформе (движка нет и не будет —
   ffmpeg/pandoc на Android), сервер присылает в get_state.unavailable_tools.
   Их скрываем везде: плитки, подсказки, поиск. */
function toolAvailable(id) {
  return !!TOOLS[id] && !UNAVAILABLE.has(id);
}

function renderHome() {
  const host = $("#categories");
  host.innerHTML = "";
  for (const cat of CATEGORIES) {
    const ids = Object.keys(TOOLS).filter((id) =>
      TOOLS[id].cat === cat && toolAvailable(id));
    if (!ids.length) continue;         // категория целиком недоступна
    const section = document.createElement("div");
    section.className = "cat";
    const needKey = NEED_BY_CAT[cat];
    const count = ids.length;
    section.innerHTML = `
      <div class="cat-head">
        <h2>${t("cat." + cat)}</h2>
        <span class="count">${count}</span>
        ${needKey && !moduleReady(needKey) ? `<span class="t-need">⬇ ${t("needModule")}</span>` : ""}
      </div>
      <div class="tiles"></div>`;
    const tiles = section.querySelector(".tiles");
    for (const id of ids) {
      const tool = TOOLS[id];
      const tile = document.createElement("button");
      tile.type = "button";
      tile.className = "tile";
      tile.innerHTML = `
        <span class="t-icon">${svgIcon(id, "")}</span>
        <span class="t-title">${t("tools." + id + ".t")}</span>
        <span class="t-desc">${t("tools." + id + ".d")}</span>
        ${tool.needs && !moduleReady(tool.needs) ? `<span class="t-need">⬇ ${t("needModule")}</span>` : ""}`;
      tile.addEventListener("click", () => openTool(id));
      tiles.appendChild(tile);
    }
    host.appendChild(section);
  }
}

/* ------------------------ контекстная маршрутизация ---------------------- */

function suggestFor(paths) {
  const exts = paths.map((p) => PathExt(p).toLowerCase());
  const has = (set) => exts.some((e) => set.includes(e));
  const out = [];
  const pdf = has(acceptFor("pdf"));
  const img = has(acceptFor("images"));
  const media = has(acceptFor("media"));
  const docs = has(acceptFor("docs"));
  const books = has(acceptFor("books"));
  const tables = has(acceptFor("tables"));
  const subs = has(acceptFor("subs"));
  if (subs) out.unshift("subtitle-convert");
  if (tables) out.unshift("table-convert");
  if (books) out.unshift("docs-to-pdf");
  if (pdf) {
    if (paths.length >= 2) out.push("pdf-merge");
    out.push("pdf-split", "pdf-compress", "pdf-to-images", "pdf-protect", "ocr-recognize");
  }
  if (img) {
    if (paths.length >= 2) out.unshift("pdf-from-images");
    out.unshift("img-convert", "img-compress", "ocr-recognize");
    if (paths.length >= 2) out.push("img-to-animation");
  }
  if (media) out.unshift("media-convert");
  if (docs) out.unshift("doc-convert");
  if (pdf) out.push("pdf-rotate", "pdf-delete-pages", "pdf-unprotect");
  return [...new Set(out)].filter((id) =>
    toolAvailable(id) && pathsFitTool(paths, id));
}

function PathExt(p) {
  const base = String(p).split(/[\\/]/).pop();
  const i = base.lastIndexOf(".");
  return i > 0 ? base.slice(i) : "";
}

function pathsFitTool(paths, toolId) {
  const acc = acceptFor(TOOLS[toolId] ? TOOLS[toolId].accept : "any");
  return paths.every((p) => acc.includes(PathExt(p).toLowerCase()));
}

function renderHeroSuggest(paths) {
  const box = $("#hero-suggest");
  const chips = $("#hero-suggest-chips");
  chips.innerHTML = "";
  const ids = suggestFor(paths);
  if (!ids.length) { box.hidden = true; return; }
  for (const id of ids.slice(0, 8)) {
    const chip = document.createElement("button");
    chip.type = "button";
    chip.className = "chip-btn";
    chip.innerHTML = `${svgIcon(id, "ic")} ${t("tools." + id + ".t")}`;
    chip.addEventListener("click", () => { box.hidden = true; openTool(id, paths); });
    chips.appendChild(chip);
  }
  box.hidden = false;
}

/* ========================= 7. Экран инструмента ========================== */

function openTool(toolId, presetPaths) {
  const tool = TOOLS[toolId];
  if (!tool) return;
  activeTool = toolId;
  toolFiles = [];
  $("#view-home").hidden = true;
  $("#view-tool").hidden = false;
  $("#results-card").hidden = true;
  $("#progress-card").hidden = true;
  $("#cancel-btn").hidden = true;
  activeRun = null;
  pendingRun = null;
  fillToolHead(toolId);
  renderToolFiles();
  renderOptions();
  $("#dropzone-hint").textContent = acceptFor(tool.accept).map((e) => e.toUpperCase()).join("  ·  ");
  if (presetPaths && presetPaths.length) addPaths(presetPaths);
  window.scrollTo({ top: 0 });
}

function fillToolHead(toolId) {
  $("#tool-icon").innerHTML = svgIcon(toolId, "");
  $("#tool-title").textContent = t("tools." + toolId + ".t");
  $("#tool-desc").textContent = t("tools." + toolId + ".d");
  const tool = TOOLS[toolId];
  const needBadge = tool.needs && !moduleReady(tool.needs)
    ? ` · ⬇ ${t("needModule")}: ${tool.needs}` : "";
  $("#tool-desc").textContent = t("tools." + toolId + ".d") + needBadge;
}

function goHome() {
  activeTool = null;
  $("#view-tool").hidden = true;
  $("#view-home").hidden = false;
  renderHome();                        // обновить бейджи «нужен модуль»
  window.scrollTo({ top: 0 });
}

/* ------------------------------ файлы тулза ------------------------------ */

function addPaths(paths) {
  const tool = TOOLS[activeTool];
  const acc = acceptFor(tool.accept);
  for (const p of paths) {
    const name = String(p).split(/[\\/]/).pop();
    if (!acc.includes(PathExt(p).toLowerCase())) {
      toast(t("wrongType", { name }), "error");
      continue;
    }
    toolFiles.push({ path: String(p), name, size: null });
    if (!MOCK && api && api.file_info) {
      api.file_info(String(p)).then((info) => {
        if (info && info.exists) {
          const item = toolFiles.find((f) => f.path === info.path);
          if (item) item.size = info.size_mb;
          renderToolFiles();
        }
      }).catch(() => {});
    }
  }
  renderToolFiles();
}

function addDropped(fileList) {
  const paths = [];
  for (const f of fileList) {
    const path = f.path || "";
    if (!path && !MOCK) { toast(t("noPath", { name: f.name }), "error"); continue; }
    const resolved = MOCK && !path ? "/mock/" + f.name : path;
    if (f.size != null) {
      const mb = f.size / 1e6;
      setTimeout(() => {                      // после addPaths подставить размер
        const item = toolFiles.find((x) => x.path === resolved);
        if (item && item.size == null) { item.size = Math.round(mb * 100) / 100; renderToolFiles(); }
      }, MOCK ? 60 : 400);
    }
    paths.push(resolved);
  }
  if (!paths.length) return;
  if (!activeTool) {
    renderHeroSuggest(paths);
    return;
  }
  addPaths(paths);
}

/* Пути файлов, перетащенных в окно из проводника: их доставляет Python
   (main.py подписан на 'drop' через DOM API pywebview — WebView2 не отдаёт
   реальные пути на стороне JS). Формат — тот же, что у addDropped. */
window.__faDroppedPaths = function (paths) {
  addDropped((paths || []).map((p) => ({
    name: String(p).split(/[\\/]/).pop(),
    path: String(p),
  })));
};

function renderToolFiles() {
  const list = $("#file-list");
  list.innerHTML = "";
  if (!toolFiles.length) {
    const li = document.createElement("li");
    li.className = "empty";
    li.innerHTML = `<span class="f-name" style="color:var(--text-dim)">${t("filesNone")}</span>`;
    list.appendChild(li);
  }
  toolFiles.forEach((f, i) => {
    const li = document.createElement("li");
    li.innerHTML = `
      <span class="f-name" title="${escapeHtml(f.path)}">${escapeHtml(f.name)}</span>
      <span class="f-size">${f.size != null ? f.size + " MB" : ""}</span>
      <button type="button" class="f-remove" title="✕">✕</button>`;
    li.querySelector(".f-remove").addEventListener("click", () => {
      toolFiles.splice(i, 1);
      renderToolFiles();
    });
    list.appendChild(li);
  });
}

function escapeHtml(s) {
  return String(s).replace(/[&<>"']/g, (c) =>
    ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}

/* --------------------------- форма параметров ---------------------------- */

function renderOptions() {
  const tool = TOOLS[activeTool];
  const host = $("#tool-options");
  host.innerHTML = "";
  for (const spec of tool.inputs) {
    const wrap = document.createElement("div");
    wrap.className = "opt" + (spec.full ? " full" : "") + (spec.type === "checkbox" ? " check" : "");
    wrap.dataset.key = spec.key;
    if (spec.sub) wrap.dataset.sub = spec.sub;
    wrap.dataset.showIf = spec.showIf ? JSON.stringify(spec.showIf) : "";
    if (spec.type) wrap.dataset.type = spec.type;
    const labelId = `opt-${spec.key}${spec.sub ? "-" + spec.sub : ""}`;
    let control = "";
    if (spec.type === "select") {
      control = `<select id="${labelId}">${spec.options.map((o) =>
        `<option value="${o.v}">${o.l.startsWith("opt.") || o.l.startsWith("tools.") ? t(o.l) : o.l}</option>`).join("")}</select>`;
    } else if (spec.type === "range") {
      control = `<div class="range-row"><input type="range" id="${labelId}" min="${spec.min}" max="${spec.max}" value="${spec.def}">
        <span class="range-val">${spec.def}</span></div>`;
    } else if (spec.type === "checkbox") {
      control = `<input type="checkbox" id="${labelId}">`;
    } else if (spec.type === "filepick") {
      control = `<span class="filepick-row"><button type="button" class="btn ghost sm" id="${labelId}-btn">${t("opt.pickAudio")}</button>` +
        `<span class="hint" id="${labelId}-name"></span></span><input type="hidden" id="${labelId}">`;
    } else if (spec.type === "number") {
      control = `<input type="number" id="${labelId}" ${spec.min != null ? `min="${spec.min}"` : ""} ${spec.max != null ? `max="${spec.max}"` : ""}
        value="${spec.def != null ? spec.def : ""}" ${spec.placeholder ? `placeholder="${spec.placeholder}"` : ""}>`;
    } else if (spec.type === "password") {
      control = `<input type="password" id="${labelId}" autocomplete="new-password">`;
    } else {
      control = `<input type="text" id="${labelId}" ${spec.placeholder ? `placeholder="${spec.placeholder}"` : ""}>`;
    }
    wrap.innerHTML = `
      ${spec.type === "checkbox"
        ? `${control}<label for="${labelId}">${t(spec.label)}</label>`
        : `<label for="${labelId}">${t(spec.label)}${spec.optional ? "" : ""}</label>${control}`}
      ${spec.hint ? `<span class="hint">${t(spec.hint)}</span>` : ""}`;
    host.appendChild(wrap);
  }
  // значение range рядом с ползунком
  host.querySelectorAll('input[type="range"]').forEach((r) => {
    const val = r.parentElement.querySelector(".range-val");
    r.addEventListener("input", () => { val.textContent = r.value; });
  });
  // выбор файла (музыка для слайд-шоу): путь в hidden input, имя рядом
  host.querySelectorAll('.opt[data-type="filepick"]').forEach((opt) => {
    const btn = opt.querySelector("button");
    const input = opt.querySelector("input[type=hidden]");
    const name = opt.querySelector(".hint");
    btn.onclick = async () => {
      const picked = await api.pick_files("media", false);
      if (picked && picked.length) {
        input.value = picked[0];
        name.textContent = String(picked[0]).split(/[\\\\/]/).pop();
      }
    };
  });
  // условная видимость; присваивание onchange/oninput вместо addEventListener —
  // чтобы повторный renderOptions не накапливал дублирующиеся слушатели
  const syncVisibility = () => {
    const values = {};
    host.querySelectorAll(".opt select, .opt input").forEach((el) => {
      const opt = el.closest(".opt");
      if (!opt || !opt.dataset.key) return;
      if (el.type === "checkbox") return;
      values[opt.dataset.key] = el.value;
    });
    host.querySelectorAll(".opt").forEach((opt) => {
      if (!opt.dataset.showIf) { opt.hidden = false; return; }
      const cond = JSON.parse(opt.dataset.showIf);
      const cur = values[Object.keys(cond)[0]];
      const want = Object.values(cond)[0];
      opt.hidden = !(Array.isArray(want) ? want.includes(cur) : cur === want);
    });
  };
  host.onchange = syncVisibility;
  host.oninput = syncVisibility;
  syncVisibility();
}

function collectParams() {
  const params = {};
  $("#tool-options").querySelectorAll(".opt").forEach((opt) => {
    if (opt.hidden) return;
    const el = opt.querySelector("select, input");
    if (!el || !opt.dataset.key) return;
    let value = el.type === "checkbox" ? el.checked : el.value;
    if (el.type === "number" || el.type === "text" || el.type === "password") {
      if (String(value).trim() === "") value = null;
    }
    if (el.type === "hidden" && String(value).trim() === "") value = null;
    const key = opt.dataset.sub ? opt.dataset.key + "_" + opt.dataset.sub : opt.dataset.key;
    params[key] = value;
  });
  // режимы width/height: распаковка *_w/_h
  for (const k of Object.keys(params)) {
    if (k.endsWith("_w")) params[k.slice(0, -2)] = params[k];
    if (k.endsWith("_h")) params[k.slice(0, -2)] = params[k];
  }
  for (const k of Object.keys(params)) if (k.endsWith("_w") || k.endsWith("_h")) delete params[k];
  return params;
}

/* ------------------------------ запуск ----------------------------------- */

function startRun(toolId, params) {
  const tool = TOOLS[toolId];
  $("#run-btn").disabled = true;
  $("#cancel-btn").hidden = !tool.cancelable;
  $("#results-card").hidden = true;
  $("#progress-card").hidden = false;
  setBar(null, t("running"));
  activeRun = { run_id: null, tool: toolId, params };
  api.run_tool(toolId, params).then((res) => {
    if (activeRun && res && res.run_id) activeRun.run_id = res.run_id;
  }).catch((err) => {
    finishRun();
    toast((err && err.message) || String(err), "error");
  });
}

function finishRun() {
  activeRun = null;
  $("#run-btn").disabled = false;
  $("#cancel-btn").hidden = true;
}

function setBar(percent, message) {
  const fill = $("#bar-fill");
  if (percent == null) {
    fill.classList.add("indeterminate");
    fill.style.width = "34%";
    $("#progress-pct").textContent = "";
  } else {
    fill.classList.remove("indeterminate");
    fill.style.width = Math.max(0, Math.min(100, percent)) + "%";
    $("#progress-pct").textContent = Math.round(percent) + "%";
  }
  $("#progress-msg").textContent = message || "";
}

function showResults(outputs, stats) {
  const list = $("#result-list");
  list.innerHTML = "";
  for (const out of outputs || []) {
    const li = document.createElement("li");
    const dir = String(out.path).replace(/[\\/][^\\/]+$/, "");
    li.innerHTML = `
      <span class="f-name" title="${escapeHtml(out.path)}">${escapeHtml(out.name)}</span>
      <span class="f-size">${out.size_mb != null ? out.size_mb + " MB" : ""}</span>
      <button type="button" class="btn ghost sm act-open">${t("openFile")}</button>
      <button type="button" class="btn ghost sm act-dir">${t("openFolder")}</button>`;
    li.querySelector(".act-open").addEventListener("click", () =>
      Promise.resolve(api.open_path(out.path, false)).then((ok) => {
        if (!ok) toast(t("openFail", { name: out.name }), "error");
      }).catch(() => toast(t("openFail", { name: out.name }), "error")));
    li.querySelector(".act-dir").addEventListener("click", () =>
      Promise.resolve(api.open_path(dir, true)).then((ok) => {
        if (!ok) toast(t("openFail", { name: out.name }), "error");
      }).catch(() => toast(t("openFail", { name: out.name }), "error")));
    list.appendChild(li);
  }
  if (stats && stats.seconds != null) {
    const li = document.createElement("li");
    li.style.border = "0";
    li.style.background = "transparent";
    li.innerHTML = `<span class="f-size">⏱ ${stats.seconds} s</span>`;
    list.appendChild(li);
  }
  $("#results-card").hidden = false;
}

function onRunClick() {
  if (!activeTool || activeRun) return;
  const tool = TOOLS[activeTool];
  if (!toolFiles.length) { toast(t("selectFilesFirst"), "error"); return; }
  if (tool.minFiles && toolFiles.length < tool.minFiles) {
    toast(t("tooFew", { n: tool.minFiles }), "error");
    return;
  }
  const params = collectParams();
  if (tool.multiple) params.files = toolFiles.map((f) => f.path);
  else params.file = toolFiles[0].path;
  startRun(activeTool, params);
}

/* ====================== 8. Модальное окно модуля ========================= */

function showModuleNeeded(ev) {
  pendingRun = activeRun ? { tool: activeRun.tool, params: activeRun.params } : null;
  setBar(null, t("waitingModule"));
  $("#module-modal-message").textContent = ev.message;
  $("#module-modal-title").textContent = t("moduleModalTitle");
  $("#module-modal-progress").hidden = true;
  $("#module-error-actions").hidden = true;
  $("#module-modal-actions").hidden = false;
  $("#module-install-btn").disabled = !ev.platform_supported;
  $("#modal-module").dataset.module = ev.module;
  openModal("modal-module");
}

function onModuleInstallClick() {
  const module = $("#modal-module").dataset.module;
  moduleInstalling = module;
  $("#module-modal-actions").hidden = true;
  $("#module-modal-progress").hidden = false;
  setModuleBar(null, t("progressDownloading"));
  api.install_module(module);
}

function setModuleBar(percent, message) {
  const fill = $("#module-bar-fill");
  if (percent == null) {
    fill.classList.add("indeterminate");
    $("#module-progress-pct").textContent = "";
  } else {
    fill.classList.remove("indeterminate");
    fill.style.width = Math.max(0, Math.min(100, percent)) + "%";
    $("#module-progress-pct").textContent = Math.round(percent) + "%";
  }
  $("#module-progress-msg").textContent = message || "";
}

function showModuleError(message) {
  $("#module-modal-progress").hidden = true;
  $("#module-error-actions").hidden = false;
  $("#module-modal-message").textContent = message;
  moduleInstalling = null;
}

function onModuleDone(module) {
  moduleInstalling = null;
  moduleUiState[module] = { state: "ok" };
  // Модальное «нужен модуль» закрываем (операция продолжится), менеджер
  // модулей оставляем открытым — он сам покажет ✓ после refreshState.
  if (!$("#modal-module").hidden) closeModal();
  toast(t("moduleDoneToast", { m: module }), "ok");
  refreshState().then(() => {
    renderModulesModalIfOpen();
    renderHome();
    if (activeTool) fillToolHead(activeTool);
    const resume = pendingRun;
    pendingRun = null;
    if (resume && resume.tool === activeTool) startRun(resume.tool, resume.params);
  });
}

/* ------------------------- менеджер модулей ------------------------------ */

function startModuleInstall(module, force) {
  // Спринт 4: установка модуля по кнопке из менеджера (и переустановка
  // готового модуля с force — версия обновляется). Установка идёт в фоне:
  // менеджер можно закрыть, прогресс придёт при повторном открытии.
  moduleUiState[module] = { state: "installing", percent: null, message: t("progressDownloading") };
  renderModulesModal();
  api.install_module(module, Boolean(force));
}

function renderModulesModal() {
  const list = $("#modules-list");
  list.innerHTML = "";
  const modules = (APP_STATE && APP_STATE.modules) || {};
  let missing = 0;
  let shown = 0;
  for (const key of Object.keys(modules)) {
    const m = modules[key];
    // 0.5.3: модули, для которых нет сборки на этой платформе и которые
    // не установлены, не показываем вовсе — «зачем кнопка, что не работает»
    if (!m.ready && !m.platform_supported) continue;
    shown += 1;
    const ui = moduleUiState[key] || {};
    const installing = ui.state === "installing";
    const li = document.createElement("li");
    li.dataset.module = key;
    const sizeHint = m.ready && m.size_mb != null
      ? t("mSize", { s: m.size_mb })
      : "≈ " + (key === "ffmpeg" ? "90" : key === "pandoc" ? "35" : "9") + " MB";
    const missingFiles = m.missing_files && m.missing_files.length && !installing
      ? " · " + escapeHtml(m.missing_files.join(", ")) : "";
    let status;
    if (m.ready) {
      status = `<span class="m-status ok">✓ ${t("mReady")}${m.version ? " · " + escapeHtml(m.version) : ""}</span>`;
    } else if (m.platform_supported) {
      status = ui.state === "error"
        ? `<span class="m-status err">✕ ${t("mFailed")}: ${escapeHtml(ui.message || "")}</span>`
        : `<span class="m-status warn">⬇ ${t("mMissing")}</span>`;
      missing += 1;
    } else {
      status = `<span class="m-status warn">${t("mUnsupported")}</span>`;
    }
    const bar = installing
      ? `<div class="m-bar"><div class="bar"><div class="bar-fill${ui.percent == null ? " indeterminate" : ""}"${ui.percent != null ? ` style="width:${Math.max(0, Math.min(100, ui.percent))}%"` : ""}></div></div><span class="m-bar-msg">${escapeHtml(ui.message || "")}</span></div>`
      : "";
    li.innerHTML = `
      <div class="m-main">
        <div class="m-title">${escapeHtml(m.title)}</div>
        <div class="m-sub">${sizeHint}${missingFiles}</div>
        ${bar}
      </div>
      ${installing ? "" : status}
      <button type="button" class="btn ghost sm" data-module="${key}" ${installing || !m.platform_supported ? "disabled" : ""}>${m.ready ? t("reinstall") : t("install")}</button>`;
    if (!installing && m.platform_supported) {
      li.querySelector("button").addEventListener("click", (e) => {
        const mod = e.currentTarget.dataset.module;
        startModuleInstall(mod, Boolean(modules[mod] && modules[mod].ready));
      });
    }
    list.appendChild(li);
  }
  if (shown === 0) {
    const li = document.createElement("li");
    li.className = "m-empty";
    li.textContent = t("mNothing");
    list.appendChild(li);
  }
  const allBtn = $("#modules-install-all-btn");
  allBtn.hidden = missing === 0;
  allBtn.disabled = Object.values(moduleUiState).some((s) => s && s.state === "installing");
}

function installAllMissing() {
  const modules = (APP_STATE && APP_STATE.modules) || {};
  for (const [key, m] of Object.entries(modules)) {
    if (!m.ready && m.platform_supported &&
        (!moduleUiState[key] || moduleUiState[key].state !== "installing")) {
      moduleUiState[key] = { state: "installing", percent: null, message: t("progressDownloading") };
      api.install_module(key, false);
    }
  }
  renderModulesModal();
}

function renderModulesModalIfOpen() {
  if (!$("#modal-modules").hidden) renderModulesModal();
}

function openModal(id) {
  $("#modal-overlay").hidden = false;
  $("#" + id).hidden = false;
}

function closeModal() {
  if (moduleInstalling) return;        // установка идёт — окно не закрываем
  $("#modal-overlay").hidden = true;
  ["modal-module", "modal-modules", "modal-outdir"].forEach((id) => { $("#" + id).hidden = true; });
}

/* ------------- папка сохранения результата (0.4.0) ---------------------- */

function renderOutdirModal() {
  const dir = (APP_STATE && APP_STATE.settings && APP_STATE.settings.output_dir) || "";
  $("#outdir-src").checked = !dir;
  $("#outdir-custom").checked = !!dir;
  $("#outdir-path").textContent = dir || t("outdirNotChosen");
}

function applyOutdir(value) {
  api.save_settings(null, null, value).then((s) => {
    if (APP_STATE && APP_STATE.settings) {
      APP_STATE.settings.output_dir = (s && s.output_dir) || "";
    }
    renderOutdirModal();
    toast(value ? t("outdirSaved") : t("outdirDefault"));
  }).catch((err) => toast(String(err), "error"));
}

/* ======================== 9. События от бриджа =========================== */

window.__faDispatch = function (ev) {
  switch (ev.type) {
    case "tool:progress":
      if (activeRun && ev.run_id === activeRun.run_id) setBar(ev.percent, ev.message);
      break;
    case "tool:done":
      if (activeRun && ev.run_id === activeRun.run_id) {
        finishRun();
        $("#progress-card").hidden = true;
        showResults(ev.outputs, Object.assign({}, ev.stats || {}, { seconds: ev.seconds }));
      }
      break;
    case "tool:error":
      if (activeRun && ev.run_id === activeRun.run_id) {
        finishRun();
        $("#progress-card").hidden = true;
        toast(`${t("errTitle")}: ${ev.message}`, "error");
      }
      break;
    case "module:needed":
      if (activeRun && ev.run_id === activeRun.run_id) showModuleNeeded(ev);
      break;
    case "module:progress": {
      // прогресс установки модуля — где бы он ни был запущен (модальное
      // «нужен модуль» или менеджер модулей): пишем в moduleUiState и
      // обновляем ту поверхность, которая сейчас открыта
      const st = moduleUiState[ev.module] || (moduleUiState[ev.module] = {});
      st.state = "installing";
      st.percent = ev.percent;
      st.message = ev.message;
      if (!$("#modal-module").hidden) setModuleBar(ev.percent, ev.message);
      else renderModulesModalIfOpen();
      break;
    }
    case "module:done":
      onModuleDone(ev.module);
      break;
    case "module:error": {
      const st = moduleUiState[ev.module] || (moduleUiState[ev.module] = {});
      st.state = "error";
      st.message = ev.message;
      if (!$("#modal-module").hidden) showModuleError(ev.message);
      else renderModulesModalIfOpen();     // строка снова с кнопкой + статус ошибки
      toast(t("moduleErrorToast", { m: ev.module, e: ev.message }), "error");
      break;
    }
  }
};

async function refreshState() {
  try {
    APP_STATE = await api.get_state();
    $("#version-chip").textContent = "v" + APP_STATE.app.version;
    UNAVAILABLE = new Set(APP_STATE.unavailable_tools || []);
    renderHome();                      // плитки с учётом платформы
    renderModulesModalIfOpen();
    if (APP_STATE.settings) {
      if (!localStorage.getItem("fa-theme")) applyTheme(APP_STATE.settings.theme);
      if (!localStorage.getItem("fa-locale")) applyLocale(APP_STATE.settings.locale);
    }
    updateModulesPill();
  } catch (err) {
    toast("get_state failed: " + err, "error");
  }
}

function updateModulesPill() {
  const modules = (APP_STATE && APP_STATE.modules) || {};
  // 0.5.3: считаем только модули, которые на этой платформе вообще есть
  const keys = Object.keys(modules).filter((k) =>
    modules[k].ready || modules[k].platform_supported);
  const readyCount = keys.filter((k) => modules[k].ready).length;
  const dot = $("#modules-pill-dot");
  dot.className = "dot " + (readyCount === keys.length ? "ok" : "warn");
}

/* ============================= 10. Инициализация ========================== */

function bindEvents() {
  $("#theme-btn").addEventListener("click", () => applyTheme(THEME === "dark" ? "light" : "dark"));
  document.querySelectorAll(".lang-switch button").forEach((b) =>
    b.addEventListener("click", () => applyLocale(b.dataset.locale)));

  $("#modules-btn").addEventListener("click", () => { renderModulesModal(); openModal("modal-modules"); });
  $("#modules-close-btn").addEventListener("click", closeModal);
  $("#outdir-btn").addEventListener("click", () => { renderOutdirModal(); openModal("modal-outdir"); });
  $("#outdir-close-btn").addEventListener("click", closeModal);
  $("#outdir-pick-btn").addEventListener("click", () => {
    api.pick_folder().then((path) => { if (path) applyOutdir(path); });
  });
  $("#outdir-reset-btn").addEventListener("click", () => applyOutdir(""));
  $("#outdir-src").addEventListener("change", () => applyOutdir(""));
  $("#outdir-custom").addEventListener("change", () => {
    api.pick_folder().then((path) => {
      if (path) applyOutdir(path);
      else renderOutdirModal();          // отмена в диалоге — состояние без изменений
    });
  });
  $("#modules-install-all-btn").addEventListener("click", installAllMissing);
  $("#module-install-btn").addEventListener("click", onModuleInstallClick);
  $("#module-cancel-btn").addEventListener("click", () => {
    pendingRun = null;
    closeModal();
    finishRun();
    $("#progress-card").hidden = true;
  });
  $("#module-retry-btn").addEventListener("click", onModuleInstallClick);
  $("#module-close-btn").addEventListener("click", () => {
    pendingRun = null;
    closeModal();
    finishRun();
    $("#progress-card").hidden = true;
  });
  $("#modal-overlay").addEventListener("click", (e) => {
    if (e.target === $("#modal-overlay")) closeModal();
  });
  document.addEventListener("keydown", (e) => { if (e.key === "Escape") closeModal(); });

  $("#back-btn").addEventListener("click", goHome);
  $("#run-btn").addEventListener("click", onRunClick);
  $("#cancel-btn").addEventListener("click", () => {
    if (!activeRun) return;
    if (!TOOLS[activeRun.tool].cancelable) { toast(t("cancelNotSupported")); return; }
    api.cancel_run(activeRun.run_id);
  });

  $("#pick-btn").addEventListener("click", () => {
    const tool = TOOLS[activeTool];
    api.pick_files(tool.accept, tool.multiple !== false).then((paths) => {
      if (paths && paths.length) addPaths(paths);
    });
  });
  $("#clear-btn").addEventListener("click", () => { toolFiles = []; renderToolFiles(); });
  $("#hero-browse").addEventListener("click", () => {
    api.pick_files("any", true).then((paths) => {
      if (!paths || !paths.length) return;
      if (!MOCK) renderHeroSuggest(paths);
      else { paths.forEach((p) => toast(t("mockPicked", { name: String(p).split("/").pop() }))); renderHeroSuggest(paths); }
    });
  });

  bindDropzone($("#hero"));
  bindDropzone($("#dropzone"), true);
  /* Файл, брошенный мимо зон приёма, не должен открываться в окне — гасим
     браузерное действие по умолчанию на всём документе (сами пути всё
     равно доставит подписка 'drop' в main.py на уровне body). */
  ["dragover", "drop"].forEach((name) =>
    document.addEventListener(name, (e) => e.preventDefault()));
}

function bindDropzone(el, isToolZone) {
  ["dragenter", "dragover"].forEach((name) =>
    el.addEventListener(name, (e) => { e.preventDefault(); el.classList.add("dragover"); }));
  ["dragleave", "drop"].forEach((name) =>
    el.addEventListener(name, (e) => { e.preventDefault(); el.classList.remove("dragover"); }));
  el.addEventListener("drop", (e) => {
    const files = [...(e.dataTransfer ? e.dataTransfer.files : [])];
    /* Пути dropped-файлов WebView2 на стороне JS не отдаёт: в настоящем
       приложении их доставляет Python (window.__faDroppedPaths, подписка
       на 'drop' в main.py). addDropped здесь нужен только демо-режиму. */
    if (files.length && MOCK) addDropped(files);
  });
  if (isToolZone) {
    el.addEventListener("click", () => {
      const tool = TOOLS[activeTool];
      api.pick_files(tool.accept, tool.multiple !== false).then((paths) => {
        if (paths && paths.length) addPaths(paths);
      });
    });
  } else {
    el.addEventListener("click", (e) => {
      if (e.target.closest("button")) return;    // не перехватывать «Выбрать файлы»
      api.pick_files("any", true).then((paths) => {
        if (!paths || !paths.length) return;
        renderHeroSuggest(paths);
      });
    });
  }
}

async function init() {
  applyLocale(localStorage.getItem("fa-locale") || "ru");
  applyTheme(localStorage.getItem("fa-theme") || "light");
  bindEvents();
  renderHome();

  const ok = await waitForBridge(1600);
  if (ok) {
    api = window.pywebview.api;
  } else if (await probeHttpApi()) {
    api = HttpApi;                       // Android: локальный HTTP-мост (0.4.0)
    startHttpEventPolling();
  } else {
    MOCK = true;
    api = MockApi;
    $("#mock-badge").hidden = false;
  }
  await refreshState();
  if (APP_STATE.settings) {
    applyTheme(APP_STATE.settings.theme || THEME);
    applyLocale(APP_STATE.settings.locale || LOCALE);
  }
}

document.addEventListener("DOMContentLoaded", init);

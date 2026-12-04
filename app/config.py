# -*- coding: utf-8 -*-
"""
config — общие константы и пути проекта FileAnvil.

Универсальный локальный конвертер и менеджер файлов («Zero Setup»):
базовые операции с PDF/изображениями работают из коробки, а тяжёлые
движки (FFmpeg, Pandoc) и языковые модели OCR докачиваются самой
программой в один клик в папки ./bin и ./models.

Версионирование (см. CHANGELOG.md):
    0.0.1 — Спринт 1: архитектура, встроенное ядро, менеджер модулей, OCR RU/EN;
    0.0.2 — Спринт 2: cliRunner — обертка над FFmpeg/Pandoc с парсингом прогресса;
    0.1.0 — Спринт 3: современный GUI на HTML/CSS/JS — первая «готовая программа»;
    0.2.0 — Спринт 4: установщик для Windows вместо портабл-zip и исправление
            запуска exe (pythonnet, .NET «удалённый источник»), пакет app/;
    0.3.0 — Спринт 5: расширение конвертаций — книги в PDF, таблицы, субтитры,
            анимации, HEIC/AVIF, операции FFmpeg, новые форматы Pandoc, typst;
    0.3.1 — Спринт 5: исправления интерфейса — тема при запуске без вспышки
            светлой, менеджер модулей не ломается от длинной версии FFmpeg;
    0.3.2 — Спринт 5: исправления запуска — фон окна до первой отрисовки
            совпадает с темой (background_color у pywebview), дочерние
            процессы движков не показывают консольных окон
            (CREATE_NO_WINDOW);
    0.3.3 — Спринт 5: drag&drop из проводника в установленной сборке
            (пути файлов через DOM-подписку pywebview на 'drop'), кнопка
            «Открыть» у результата не молчит («Открыть с помощью»,
            проводник, сообщение в интерфейсе), PDF принят на входе
            конвертации документов (текстовый слой PyMuPDF: docx/txt/md
            напрямую, остальные — Pandoc из экранированного markdown).
"""
import sys
from pathlib import Path

APP_NAME = "FileAnvil"

# Текущая версия — Спринт 5, патч 0.3.3 (drag&drop, открытие результата,
# PDF на входе конвертации документов).
APP_VERSION = "0.3.3"
APP_SPRINT = 5

if getattr(sys, "frozen", False):
    # Приложение упаковано PyInstaller: данные программы (bin/, models/,
    # settings.json) держим рядом с исполняемым файлом — сборка остаётся
    # полностью портативной. Ресурсы сборки (ui/, данные rapidocr/docx)
    # PyInstaller кладёт в _internal (sys._MEIPASS) — интерфейс берём оттуда.
    BASE_DIR = Path(sys.executable).resolve().parent
    BUNDLE_DIR = Path(getattr(sys, "_MEIPASS", BASE_DIR))
else:
    # пакет app/ лежит в корне проекта — база на уровень выше пакета
    BASE_DIR = Path(__file__).resolve().parent.parent
    BUNDLE_DIR = BASE_DIR

BIN_DIR = BASE_DIR / "bin"        # портативные движки: ffmpeg(.exe), pandoc(.exe)
MODELS_DIR = BASE_DIR / "models"  # ONNX-модели OCR и словари символов
UI_DIR = BUNDLE_DIR / "ui"        # интерфейс HTML/CSS/JS (Спринт 3)
ASSETS_DIR = BUNDLE_DIR / "assets"  # иконка и прочие ресурсы приложения

# Настройки GUI (тема, язык) — рядом с программой, в духе портативности.
SETTINGS_PATH = BASE_DIR / "settings.json"

USER_AGENT = f"{APP_NAME}/{APP_VERSION} (portable module downloader)"

CHUNK_SIZE = 1 << 16              # 64 КБ — буфер загрузки
DOWNLOAD_TIMEOUT = 60             # сек — таймаут соединения при докачке модулей

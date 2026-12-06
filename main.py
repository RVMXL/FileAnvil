# -*- coding: utf-8 -*-
"""
main.py — точка входа FileAnvil (v0.5.3, Спринт 6: OCR и PDF на Android).

Графический интерфейс (HTML/CSS/JS в ./ui, окно pywebview, мост bridge.Api):

    python main.py gui                        — запустить приложение

Интерфейс и CLI-команды используют одно и то же ядро и менеджер модулей,
поэтому консоль остаётся для тестировщиков и автоматизации:

    python main.py status                     — таблица статусов модулей
    python main.py ensure ffmpeg|pandoc|ocr_cyrillic|typst [--force]
                                              — докачка модуля с прогресс-баром
    python main.py demo                       — самопроверка ядра (PDF/изображения/OCR)
    python main.py smoke                      — безоконная проверка GUI-стека
                                              (pywebview/pythonnet), для CI
    python main.py ocr <файл> [--lang ru+en] [--out txt|docx|searchable_pdf]
                                              — распознать скан/фото
    python main.py convert-media <файл> --to mp3|mp4|webm|gif|...
                                              — видео/аудио через FFmpeg
    python main.py convert-doc <файл> --to docx|html|md|epub|pdf|...
                                              — документы через Pandoc (+typst)
    python main.py docs-to-pdf <файл>         — EPUB/XPS/FB2/CBZ/SVG в PDF (ядро)
    python main.py convert-table <файл> --to csv|tsv|json|xlsx [--sheet N]
                                              — таблицы через openpyxl
    python main.py convert-subs <файл> --to srt|vtt|sbv
                                              — субтитры (stdlib)
    python main.py trim <файл> --start 0:05 --end 0:30
                                              — обрезка видео/аудио (FFmpeg)
    python main.py normalize <файл>           — нормализация громкости (FFmpeg)
    python main.py frames <файл> [--at 0:10 | --fps 2] [--fmt png|jpg]
                                              — кадры из видео (FFmpeg)
    python main.py slideshow <картинки...> [--audio музыка.mp3] [--duration 3]
                                              — слайд-шоу в MP4 (FFmpeg)
    python main.py version                    — версия и текущий спринт
"""
from __future__ import annotations

import argparse
import json
import logging
import os
import sys
import tempfile
import traceback
from pathlib import Path

from app import config
import fitz
from app.engineManager import MODULES, PLATFORM, engine_manager
from app.cliRunner import (
    CliError,
    DOC_OUTPUT,
    MEDIA_TARGETS,
    convert_document,
    convert_media,
    extract_frames,
    make_slideshow,
    normalize_volume,
    trim_media,
)
from app.core import (
    NeedsModuleError,
    compress_pdf,
    convert_image,
    convert_subtitle,
    convert_table,
    decrypt_pdf,
    delete_pages,
    docs_to_pdf,
    extract_text_from_image_or_pdf,
    images_to_animation,
    images_to_pdf,
    merge_pdfs,
    pdf_to_images,
    protect_pdf,
    resize_image,
    rotate_pages,
    split_pdf,
)

log = logging.getLogger("main")

DEMO_FONT_CANDIDATES = [
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
    "/usr/share/fonts/truetype/chinese/NotoSansSC-Regular.ttf",
]


# ------------------------------------------------------------------ команды --

def cmd_gui(_args) -> int:
    """Спринт 3: нативное окно pywebview с интерфейсом ./ui/index.html."""
    try:
        import webview                                   # pywebview
    except ImportError:
        print("  pywebview не установлен. Выполните: pip install -r requirements.txt")
        print("  (на Linux также нужна библиотека GTK или QT для нативного окна)")
        return 1

    from app.bridge import Api
    api = Api()

    # 0.3.2: фон окна до первой отрисовки. WebView2 рисует белый фон, пока
    # не загрузится страница со своим фоном, — при тёмной теме он был виден
    # как короткая белая вспышка перед тёмным интерфейсом. Тему читаем
    # синхронно из settings.json (та же величина, что пишет save_settings);
    # значения совпадают с --bg в ui/styles.css. При самом первом запуске
    # (настроек ещё нет) остаётся светлый фон — светлая тема и есть значение
    # по умолчанию.
    bg = "#f2f4f7"
    try:
        if config.SETTINGS_PATH.is_file():
            _t = json.loads(
                config.SETTINGS_PATH.read_text(encoding="utf-8")).get("theme")
            if _t == "dark":
                bg = "#12151b"
    except (OSError, ValueError):
        pass  # настройки не читаются — остаётся светлый фон по умолчанию

    window = webview.create_window(
        f"{config.APP_NAME} {config.APP_VERSION}",
        str(config.UI_DIR / "index.html"),
        js_api=api,
        width=1180, height=780,
        min_size=(920, 600),
        background_color=bg,
    )
    api.set_window(window)

    # 0.3.3: реальные пути файлов, перетащенных из проводника в окно.
    # WebView2 не отдаёт JS пути File-объектов (f.path пустой), поэтому
    # перетаскивание в сборке заканчивалось ошибкой «Не удалось получить
    # путь». pywebview доставляет пути, только если на стороне Python есть
    # подписчик 'drop' через DOM API (счётчик _dnd_state) — регистрируем его
    # на body и пересылаем пути в интерфейс (события от зон приёма
    # всплывают до body, так что сработает и при броске мимо зон).
    def _on_external_drop(event: dict) -> None:
        files = (event.get("dataTransfer") or {}).get("files") or []
        paths = [f.get("pywebviewFullPath") for f in files
                 if f.get("pywebviewFullPath")]
        if not paths:
            return
        try:
            window.evaluate_js(
                "window.__faDroppedPaths(" + json.dumps(paths) + ");")
        except Exception:
            log.exception("Не удалось передать пути файлов в интерфейс")

    def _register_dnd() -> None:
        try:
            window.dom.body.on("drop", _on_external_drop)
        except Exception:
            log.exception("Drag&drop из проводника недоступен: подписка "
                          "на 'drop' через DOM API не удалась")

    window.events.loaded += _register_dnd
    log.info("Запуск GUI: %s %s (pywebview)", config.APP_NAME, config.APP_VERSION)
    # private_mode=False: постоянный профиль WebView2 (по умолчанию pywebview
    # держит профиль в памяти). Без этого localStorage пуст при каждом запуске,
    # тема/язык приходят только из моста (get_state) через пару секунд после
    # отрисовки — интерфейс «вспыхивает» светлой темой у пользователей тёмной
    # (0.3.0). Профиль pywebview кладёт в свой каталог в %APPDATA% — место
    # выбирает сам, Program Files при установке не задействуется.
    webview.start(debug=False, private_mode=False)
    # Окно закрыто: выходим сразу, минуя atexit. Выгрузка pythonnet
    # (Python.Runtime.Loader.Shutdown) в замороженной сборке может упасть
    # уже после успешной работы и показать ложный диалог ошибки при выходе.
    os._exit(0)


def cmd_version(_args) -> int:
    print(f"{config.APP_NAME} {config.APP_VERSION} (Спринт {config.APP_SPRINT})")
    print("План версий: 0.0.1 -> Спринт 1, 0.0.2 -> Спринт 2, "
          "0.1.0 -> готовая программа (Спринт 3, GUI), "
          "0.2.0 -> установщик и исправление запуска (Спринт 4), "
          "0.3.0 -> расширение конвертаций (Спринт 5), "
          "0.3.1 -> исправления интерфейса (Спринт 5), "
          "0.3.2 -> исправления запуска (Спринт 5), "
          "0.3.3 -> drag&drop, открытие результата, PDF в конвертации (Спринт 5), "
          "0.3.4 -> сборка текста OCR (Спринт 5), "
          "0.3.5 -> модель распознавания OCR PP-OCRv5 (Спринт 5), "
          "0.3.6 -> исправление обновления языкового пакета OCR (Спринт 5), "
          "0.3.7 -> вторая det-модель в пакете OCR (Спринт 5), "
          "0.4.0 -> папка сохранения результата, сборки Linux/macOS, "
          "Android APK (Спринт 5), "
          "0.5.0 -> OCR и PDF на Android: Tesseract + pdfLite (Спринт 6), "
          "0.5.1 -> исправление интерфейса Android, CodeQL (Спринт 6), "
          "0.5.2 -> path-injection закрыт словарём файлов ./ui (Спринт 6), "
          "0.5.3 -> подпись APK издательским ключом, скрытие недоступных "
          "на платформе инструментов (Спринт 6).")
    return 0


def cmd_smoke(_args) -> int:
    """Безоконная проверка GUI-стека — гейт сборки в CI (release.yml).

    Ровно та цепочка, которая ломалась у пользователей: импорт pywebview и
    выбор платформенного бэкенда (на Windows — pythonnet/WinForms через
    clr_loader). Окно не создаётся, цикл сообщений не запускается. У оконной
    сборки stdout нет, поэтому любая ошибка пишется в fa_smoke.log рядом
    с программой, а код возврата (не 0) останавливает workflow.
    """
    log_path = config.BASE_DIR / "fa_smoke.log"
    try:
        import sys as _sys
        import webview
        from webview.guilib import initialize as _guilib_initialize
        _guilib_initialize()       # импортирует бэкенд платформы без окна
        backend = getattr(_sys.modules.get("webview.guilib"), "guilib", None)
        name = getattr(backend, "__name__", "?")
        log_path.write_text(f"smoke OK: pywebview, backend={name}", encoding="utf-8")
        # Без atexit: выгрузка pythonnet в atexit может уронить процесс
        # уже после успешной проверки (наблюдали в CI: «smoke OK», а код
        # возврата 1 из-за сбоя Shutdown на выходе) — поэтому детерминированный
        # выход сразу с нужным кодом.
        os._exit(0)
    except BaseException:
        import traceback as _tb
        log_path.write_text(_tb.format_exc(), encoding="utf-8")
        os._exit(1)


def cmd_status(_args) -> int:
    rows = engine_manager.status()
    print(f"\n{config.APP_NAME} {config.APP_VERSION} — статус модулей "
          f"(платформа: {PLATFORM})\n")
    for item in rows.values():
        mark = "✓ готов" if item["ready"] else "✗ не установлен"
        extra = f" | {item['version']}" if item.get("version") else ""
        size = f" | {item['size_mb']} МБ" if item.get("size_mb") else ""
        print(f"  {item['key']:<13} {mark:<18} {item['title']}{extra}{size}")
        if not item["ready"] and item["missing_files"]:
            print(f"                 отсутствуют: {', '.join(item['missing_files'])}")
        if not item["ready"] and not item["platform_supported"]:
            print("                 автозагрузка для этой ОС не настроена "
                  "(установите модуль вручную)")
    print()
    return 0


def _cli_progress(task) -> None:
    percent = f"{task.percent:5.1f}%" if task.percent is not None else "  ... "
    print(f"\r  [{percent}] {task.state:<12} {task.message}", end="", flush=True)


def _cli_task_progress(task) -> None:
    """Отображение CliTask (FFmpeg/Pandoc) в консоли."""
    percent = f"{task.percent:5.1f}%" if task.percent is not None else "  ... "
    speed = f" | {task.speed}" if task.speed else ""
    print(f"\r  [{percent}] {task.state:<9} {task.message}{speed}   ",
          end="", flush=True)


def _offer_module_install(module_key: str) -> bool:
    """
    Сценарий модального окна Спринта 3 в консоли: предложить докачать
    модуль одним подтверждением и сразу продолжить обработку.
    """
    info = engine_manager.describe_missing(module_key)
    print(f"\n  {info['message']}")
    if sys.stdin.isatty():
        answer = input("  Скачать сейчас? [y/N]: ").strip().lower()
        if answer in {"y", "yes", "д", "да"}:
            task = engine_manager.ensure(module_key, progress_cb=_cli_progress,
                                         wait=True)
            print()
            return task.ok
    print(f"  Запустите: python main.py ensure {module_key}")
    return False


def cmd_ensure(args) -> int:
    task = engine_manager.ensure(args.module, progress_cb=_cli_progress,
                                 wait=True, force=args.force)
    print()
    if task.ok:
        info = engine_manager.status()[args.module]
        version = f", версия: {info['version']}" if info.get("version") else ""
        print(f"  Модуль «{args.module}» готов{version}.")
        return 0
    print(f"  Ошибка установки «{args.module}»: {task.error}")
    return 1


def cmd_ocr(args, _retry: bool = False) -> int:
    try:
        result = extract_text_from_image_or_pdf(
            args.file, lang=args.lang, out_format=args.out, dpi=args.dpi,
            force_ocr=args.force)
    except NeedsModuleError as exc:
        # Аналог модального окна Спринта 3: предложить докачать пакет
        # и сразу продолжить обработку файла.
        print(f"\n  {exc.message}\n")
        if not _retry and sys.stdin.isatty():
            answer = input("  Скачать языковой пакет сейчас? [y/N]: ").strip().lower()
            if answer in {"y", "yes", "д", "да"}:
                task = engine_manager.ensure(exc.module_key,
                                             progress_cb=_cli_progress, wait=True)
                print()
                if task.ok:
                    return cmd_ocr(args, _retry=True)
                print(f"  Ошибка установки: {task.error}")
                return 1
        print("  Запустите: python main.py ensure ocr_cyrillic")
        return 2
    print(f"\n  Готово: {result['path']}")
    print(f"  страниц: {result['pages']} (распознано {result['ocr_pages']}), "
          f"символов: {result['chars']}, {result['seconds']} с, "
          f"модель: {result['model']}")
    return 0


def cmd_convert_media(args, _retry: bool = False) -> int:
    try:
        result = convert_media(args.file, target=args.to, out_path=args.out,
                               quality=args.quality, fps=args.fps,
                               width=args.width, progress_cb=_cli_task_progress)
    except NeedsModuleError as exc:
        print()
        if not _retry and _offer_module_install(exc.module_key):
            return cmd_convert_media(args, _retry=True)
        return 2
    except CliError as exc:
        print(f"\n  Ошибка FFmpeg: {exc.message}")
        return 1
    print(f"\n  Готово: {result['path']}")
    print(f"  {result['in_mb']} МБ -> {result['out_mb']} МБ, {result['seconds']} с")
    return 0


def cmd_convert_doc(args, _retry: bool = False) -> int:
    try:
        result = convert_document(args.file, target=args.to, out_path=args.out,
                                  progress_cb=_cli_task_progress)
    except NeedsModuleError as exc:
        print()
        if not _retry and _offer_module_install(exc.module_key):
            return cmd_convert_doc(args, _retry=True)
        return 2
    except CliError as exc:
        print(f"\n  Ошибка Pandoc: {exc.message}")
        return 1
    print(f"\n  Готово: {result['path']}")
    print(f"  {result['in_mb']} МБ -> {result['out_mb']} МБ, {result['seconds']} с")
    return 0


def cmd_docs_to_pdf(args) -> int:
    try:
        out = docs_to_pdf(args.file, out_path=args.out)
    except ValueError as exc:
        print(f"\n  Ошибка: {exc}")
        return 1
    print(f"\n  Готово: {out}")
    print(f"  {out.stat().st_size / 1e6:.2f} МБ")
    return 0


def cmd_convert_table(args) -> int:
    try:
        result = convert_table(args.file, target=args.to, out_path=args.out,
                               sheet=args.sheet)
    except ValueError as exc:
        print(f"\n  Ошибка: {exc}")
        return 1
    print(f"\n  Готово: {result['path']}")
    print(f"  строк: {result['rows']}, колонок: {result['cols']}")
    return 0


def cmd_convert_subs(args) -> int:
    try:
        out = convert_subtitle(args.file, target=args.to, out_path=args.out)
    except ValueError as exc:
        print(f"\n  Ошибка: {exc}")
        return 1
    print(f"\n  Готово: {out}")
    return 0


def cmd_trim(args, _retry: bool = False) -> int:
    try:
        result = trim_media(args.file, out_path=args.out, start=args.start,
                            end=args.end, quality=args.quality,
                            progress_cb=_cli_task_progress)
    except NeedsModuleError as exc:
        print()
        if not _retry and _offer_module_install(exc.module_key):
            return cmd_trim(args, _retry=True)
        return 2
    except CliError as exc:
        print(f"\n  Ошибка FFmpeg: {exc.message}")
        return 1
    except ValueError as exc:
        print(f"\n  Ошибка: {exc}")
        return 1
    print(f"\n  Готово: {result['path']}")
    print(f"  фрагмент {result['duration_sec']} с, "
          f"{result['in_mb']} МБ -> {result['out_mb']} МБ")
    return 0


def cmd_normalize(args, _retry: bool = False) -> int:
    try:
        result = normalize_volume(args.file, out_path=args.out,
                                  progress_cb=_cli_task_progress)
    except NeedsModuleError as exc:
        print()
        if not _retry and _offer_module_install(exc.module_key):
            return cmd_normalize(args, _retry=True)
        return 2
    except CliError as exc:
        print(f"\n  Ошибка FFmpeg: {exc.message}")
        return 1
    print(f"\n  Готово: {result['path']}")
    print(f"  {result['in_mb']} МБ -> {result['out_mb']} МБ, {result['seconds']} с")
    return 0


def cmd_frames(args, _retry: bool = False) -> int:
    try:
        result = extract_frames(args.file, out_dir=args.out, mode=args.mode,
                                at=args.at, fps=args.fps, fmt=args.fmt,
                                progress_cb=_cli_task_progress)
    except NeedsModuleError as exc:
        print()
        if not _retry and _offer_module_install(exc.module_key):
            return cmd_frames(args, _retry=True)
        return 2
    except CliError as exc:
        print(f"\n  Ошибка FFmpeg: {exc.message}")
        return 1
    except ValueError as exc:
        print(f"\n  Ошибка: {exc}")
        return 1
    print(f"\n  Готово: {result['count']} кадр(ов) в {result['out_dir']}")
    return 0


def cmd_slideshow(args, _retry: bool = False) -> int:
    try:
        result = make_slideshow(args.files, out_path=args.out,
                                duration=args.duration, fps=args.fps,
                                width=args.width, audio=args.audio,
                                quality=args.quality,
                                progress_cb=_cli_task_progress)
    except NeedsModuleError as exc:
        print()
        if not _retry and _offer_module_install(exc.module_key):
            return cmd_slideshow(args, _retry=True)
        return 2
    except CliError as exc:
        print(f"\n  Ошибка FFmpeg: {exc.message}")
        return 1
    except ValueError as exc:
        print(f"\n  Ошибка: {exc}")
        return 1
    print(f"\n  Готово: {result['path']}")
    print(f"  слайдов: {result['slides']}, длительность {result['duration_sec']} с, "
          f"{result['out_mb']} МБ")
    return 0


def cmd_demo(_args) -> int:
    """Самопроверка встроенного ядра: PDF, изображения, OCR (если модуль готов)."""
    passed, failed = 0, 0

    def check(name: str, condition: bool, details: str = "") -> None:
        nonlocal passed, failed
        status = "PASS" if condition else "FAIL"
        passed += condition
        failed += not condition
        print(f"  [{status}] {name}" + (f" — {details}" if details else ""))

    with tempfile.TemporaryDirectory(prefix="fa_demo_") as tmp:
        work = Path(tmp)
        try:
            # --- тестовый PDF: 3 страницы, на третьей русский текст -------
            sample = work / "sample.pdf"
            font_path = next((p for p in DEMO_FONT_CANDIDATES if Path(p).is_file()), None)
            doc = fitz.open()
            for i in range(3):
                page = doc.new_page(width=595, height=842)
                if i == 2 and font_path:
                    page.insert_font(fontname="cyr", fontfile=font_path)
                    page.insert_text((72, 120),
                                     "Проверка распознавания русского текста",
                                     fontsize=16, fontname="cyr")
                    page.insert_text((72, 160),
                                     "Съешь ещё этих мягких французских булок",
                                     fontsize=14, fontname="cyr")
                    page.insert_text((72, 200), "Город Тула, улица Пушкина, дом 7",
                                     fontsize=14, fontname="cyr")
                else:
                    page.insert_text((72, 120), f"FileAnvil demo page {i + 1}",
                                     fontsize=16)
            doc.save(sample)
            doc.close()

            merged = merge_pdfs([sample, sample], work / "merged.pdf")
            check("merge_pdfs (2 x 3 = 6 страниц)",
                  fitz.open(merged).page_count == 6)

            parts = split_pdf(sample, work / "parts", ranges="1,3")
            check("split_pdf по диапазону '1,3' (2 файла)",
                  len(parts) == 2 and fitz.open(parts[0]).page_count == 1)

            deleted = delete_pages(sample, "2", work / "deleted.pdf")
            check("delete_pages (осталось 2 страницы)",
                  fitz.open(deleted).page_count == 2)

            rotated = rotate_pages(sample, work / "rotated.pdf", angle=90, pages="1")
            check("rotate_pages (поворот 90°)",
                  fitz.open(rotated)[0].rotation == 90)

            stats = compress_pdf(sample, work / "compressed.pdf", level="medium")
            check("compress_pdf (medium)", stats["out_mb"] > 0,
                  f"{stats['in_mb']} МБ -> {stats['out_mb']} МБ")

            images = pdf_to_images(sample, work / "imgs", fmt="png", dpi=150)
            check("pdf_to_images (3 PNG)", len(images) == 3
                  and all(p.stat().st_size > 0 for p in images))

            back_pdf = images_to_pdf(images, work / "back.pdf")
            check("images_to_pdf (3 страницы)",
                  fitz.open(back_pdf).page_count == 3)

            webp = convert_image(images[2], work / "page.webp", quality=85)
            check("convert_image -> WEBP", webp.stat().st_size > 0)
            ico = convert_image(images[0], work / "icon.ico")
            check("convert_image -> ICO", ico.stat().st_size > 0)
            resized = resize_image(images[0], work / "small.png", width=120)
            from PIL import Image
            check("resize_image (ширина 120)", Image.open(resized).size[0] == 120)

            protected = protect_pdf(sample, work / "protected.pdf", user_password="sprint1")
            check("protect_pdf (файл требует пароль)",
                  fitz.open(protected).needs_pass)
            try:
                decrypt_pdf(protected, work / "wrong.pdf", password="wrong")
                check("decrypt_pdf с неверным паролем", False, "пароль принят")
            except ValueError:
                check("decrypt_pdf с неверным паролем", True, "корректно отклонён")
            unlocked = decrypt_pdf(protected, work / "unlocked.pdf", password="sprint1")
            check("decrypt_pdf с верным паролем",
                  not fitz.open(unlocked).needs_pass)

            # --- Спринт 5: книги и документы в PDF (CBZ и SVG) --------------
            cbz_dir = work / "cbz_src"
            cbz_dir.mkdir()
            for page_img in images[:2]:
                (cbz_dir / page_img.name).write_bytes(page_img.read_bytes())
            cbz = work / "comic.cbz"
            import zipfile as _zip
            with _zip.ZipFile(cbz, "w") as zf:
                for page_img in sorted(cbz_dir.iterdir()):
                    zf.write(page_img, page_img.name)
            cbz_pdf = docs_to_pdf(cbz, work / "comic.pdf")
            check("docs_to_pdf CBZ -> PDF",
                  fitz.open(cbz_pdf).page_count >= 1)

            svg = work / "pic.svg"
            svg.write_text(
                '<svg xmlns="http://www.w3.org/2000/svg" width="120" height="120">'
                '<circle cx="60" cy="60" r="50" fill="#e8590c"/></svg>',
                encoding="utf-8")
            svg_pdf = docs_to_pdf(svg, work / "pic.pdf")
            check("docs_to_pdf SVG -> PDF",
                  svg_pdf.stat().st_size > 0 and fitz.open(svg_pdf).page_count == 1)

            # --- Спринт 5: анимация из картинок (GIF и WEBP) ----------------
            gif = images_to_animation(images[:3], work / "anim.gif", fmt="gif", fps=4)
            from PIL import Image as _Image
            with _Image.open(gif) as g:
                check("images_to_animation GIF (3 кадра, зациклен)",
                      getattr(g, "n_frames", 1) == 3 and getattr(g, "info", {}).get("loop") == 0)
            webp_anim = images_to_animation(images[:3], work / "anim.webp",
                                            fmt="webp", fps=4, quality=80)
            with _Image.open(webp_anim) as w:
                check("images_to_animation WEBP (3 кадра)",
                      getattr(w, "n_frames", 1) == 3)

            # --- Спринт 5: таблицы (openpyxl) --------------------------------
            from openpyxl import Workbook as _Wb, load_workbook as _load_wb
            book = _Wb()
            sheet = book.active
            sheet.title = "Data"
            sheet.append(["Город", "Население"])
            sheet.append(["Тула", 462000])
            sheet.append(["Самара", 1135000])
            xlsx_src = work / "cities.xlsx"
            book.save(xlsx_src)
            to_csv = convert_table(xlsx_src, target="csv", out_path=work / "cities.csv")
            csv_text = (work / "cities.csv").read_text(encoding="utf-8-sig")
            check("convert_table XLSX -> CSV (строки и заголовок)",
                  to_csv["rows"] == 3 and "Тула" in csv_text)
            to_json = convert_table(xlsx_src, target="json", out_path=work / "cities.json")
            json_data = json.loads((work / "cities.json").read_text(encoding="utf-8"))
            check("convert_table XLSX -> JSON (массив объектов)",
                  isinstance(json_data, list) and len(json_data) == 2
                  and json_data[0].get("Город") == "Тула")
            back_xlsx = convert_table(work / "cities.csv", target="xlsx",
                                      out_path=work / "cities_back.xlsx")
            reloaded = _load_wb(work / "cities_back.xlsx")
            check("convert_table CSV -> XLSX (круговая проверка)",
                  reloaded["Data"]["B2"].value == 462000)
            reloaded.close()

            # --- Спринт 5: субтитры (SRT -> VTT -> SBV -> SRT) ---------------
            srt = work / "subs.srt"
            srt.write_text(
                "1\n00:00:01,000 --> 00:00:03,500\nПривет, мир!\n\n"
                "2\n00:00:04,000 --> 00:00:06,250\nПроверка субтитров\n",
                encoding="utf-8")
            vtt = convert_subtitle(srt, target="vtt", out_path=work / "subs.vtt")
            vtt_text = vtt.read_text(encoding="utf-8")
            check("convert_subtitle SRT -> VTT (заголовок WEBVTT)",
                  vtt_text.startswith("WEBVTT")
                  and "00:00:01.000 --> 00:00:03.500" in vtt_text)
            sbv = convert_subtitle(vtt, target="sbv", out_path=work / "subs.sbv")
            sbv_text = sbv.read_text(encoding="utf-8")
            check("convert_subtitle VTT -> SBV (формат YouTube)",
                  "00:00:01.000,00:00:03.500" in sbv_text
                  and "Привет, мир!" in sbv_text)
            srt_back = convert_subtitle(sbv, target="srt", out_path=work / "subs_back.srt")
            back_text = srt_back.read_text(encoding="utf-8")
            check("convert_subtitle SBV -> SRT (таймкоды сохранены)",
                  "00:00:04,000 --> 00:00:06,250" in back_text
                  and "Проверка субтитров" in back_text)

            # --- OCR: страница с русским текстом --------------------------
            try:
                result = extract_text_from_image_or_pdf(
                    sample, lang="ru+en", out_format="searchable_pdf",
                    out_path=work / "searchable.pdf", dpi=300)
                text = fitz.open(work / "searchable.pdf")[2].get_text("text")
                recognized = extract_text_from_image_or_pdf(
                    sample, lang="ru+en", out_format="txt",
                    out_path=work / "ocr.txt", dpi=300)
                content = Path(work / "ocr.txt").read_text(encoding="utf-8")
                hits = sum(w in content for w in
                           ("Проверка", "французских", "Пушкина"))
                check("OCR ru+en -> txt (русские слова узнаны)", hits >= 2,
                      f"совпало {hits}/3 ключевых слов")
                check("OCR -> searchable_pdf (текстовый слой)",
                      "Пушкина" in text or len(text.strip()) > 10,
                      f"{len(text.strip())} символов на странице 3")
                docx_result = extract_text_from_image_or_pdf(
                    sample, lang="ru+en", out_format="docx",
                    out_path=work / "ocr.docx", dpi=300)
                check("OCR -> docx", Path(docx_result["path"]).stat().st_size > 0)
                preview = [line for line in content.splitlines() if line.strip()][:8]
                if preview:
                    print("\n  Распознанный текст (стр. 3):")
                    for line in preview:
                        print(f"    {line}")
            except NeedsModuleError as exc:
                print(f"\n  [SKIP] OCR: {exc.message}")
                print("         для проверки OCR: python main.py ensure ocr_cyrillic")

        except Exception:
            failed += 1
            print("\n  [FAIL] неожиданная ошибка:")
            traceback.print_exc()
        finally:
            print(f"\n  Итог demo: PASS={passed}, FAIL={failed}")
    return 1 if failed else 0


# ------------------------------------------------------------------ парсер ----

def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="main.py",
        description=f"{config.APP_NAME} {config.APP_VERSION} — универсальный "
                    "локальный конвертер и менеджер файлов (Zero Setup)")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("gui", help="запустить графический интерфейс "
                               "(pywebview + ./ui)").set_defaults(func=cmd_gui)
    sub.add_parser("version", help="версия приложения").set_defaults(func=cmd_version)
    sub.add_parser("status", help="статус внешних модулей").set_defaults(func=cmd_status)

    ensure = sub.add_parser("ensure", help="докачать модуль (ffmpeg/pandoc/ocr_cyrillic)")
    ensure.add_argument("module", choices=sorted(MODULES))
    ensure.add_argument("--force", action="store_true",
                        help="переустановить, даже если модуль уже есть")
    ensure.set_defaults(func=cmd_ensure)

    ocr = sub.add_parser("ocr", help="распознать текст со скана/фото/PDF")
    ocr.add_argument("file")
    ocr.add_argument("--lang", default="ru+en", help="ru, en или ru+en")
    ocr.add_argument("--out", default="txt", choices=["txt", "docx", "searchable_pdf"])
    ocr.add_argument("--dpi", type=int, default=300)
    ocr.add_argument("--force", action="store_true",
                     help="OCR даже при наличии текстового слоя")
    ocr.set_defaults(func=cmd_ocr)

    cmedia = sub.add_parser("convert-media",
                            help="конвертация видео/аудио через FFmpeg")
    cmedia.add_argument("file")
    cmedia.add_argument("--to", required=True,
                        choices=sorted(MEDIA_TARGETS), help="целевой формат")
    cmedia.add_argument("--out", default=None, help="путь результата")
    cmedia.add_argument("--quality", type=int, default=7,
                        help="качество 1-10 (10 = лучшее), по умолчанию 7")
    cmedia.add_argument("--fps", type=int, default=12,
                        help="частота кадров GIF (по умолчанию 12)")
    cmedia.add_argument("--width", type=int, default=480,
                        help="ширина GIF/видео при ресайзе, 0 — как есть")
    cmedia.set_defaults(func=cmd_convert_media)

    cdoc = sub.add_parser("convert-doc", help="конвертация документов через Pandoc")
    cdoc.add_argument("file")
    cdoc.add_argument("--to", required=True,
                      choices=sorted(DOC_OUTPUT), help="целевой формат")
    cdoc.add_argument("--out", default=None, help="путь результата")
    cdoc.set_defaults(func=cmd_convert_doc)

    d2p = sub.add_parser("docs-to-pdf",
                         help="книга/документ (EPUB/XPS/FB2/CBZ/SVG) в PDF")
    d2p.add_argument("file")
    d2p.add_argument("--out", default=None, help="путь результата")
    d2p.set_defaults(func=cmd_docs_to_pdf)

    ctable = sub.add_parser("convert-table",
                            help="таблицы: XLSX <-> CSV/TSV/JSON (openpyxl)")
    ctable.add_argument("file")
    ctable.add_argument("--to", required=True,
                        choices=["csv", "tsv", "json", "xlsx"], help="целевой формат")
    ctable.add_argument("--out", default=None, help="путь результата")
    ctable.add_argument("--sheet", type=int, default=1,
                        help="номер листа XLSX (по умолчанию 1)")
    ctable.set_defaults(func=cmd_convert_table)

    csubs = sub.add_parser("convert-subs",
                           help="субтитры: SRT <-> VTT <-> SBV")
    csubs.add_argument("file")
    csubs.add_argument("--to", required=True,
                       choices=["srt", "vtt", "sbv"], help="целевой формат")
    csubs.add_argument("--out", default=None, help="путь результата")
    csubs.set_defaults(func=cmd_convert_subs)

    trim = sub.add_parser("trim", help="обрезка видео/аудио по времени (FFmpeg)")
    trim.add_argument("file")
    trim.add_argument("--start", required=True, help="начало: 90 или 00:01:30")
    trim.add_argument("--end", required=True, help="конец фрагмента")
    trim.add_argument("--out", default=None, help="путь результата")
    trim.add_argument("--quality", type=int, default=7, help="качество 1-10")
    trim.set_defaults(func=cmd_trim)

    norm = sub.add_parser("normalize",
                          help="нормализация громкости loudnorm (FFmpeg)")
    norm.add_argument("file")
    norm.add_argument("--out", default=None, help="путь результата")
    norm.set_defaults(func=cmd_normalize)

    fr = sub.add_parser("frames", help="кадры из видео (FFmpeg)")
    fr.add_argument("file")
    fr.add_argument("--mode", default="single", choices=["single", "sequence"],
                    help="single — кадр по метке, sequence — серия")
    fr.add_argument("--at", default="0", help="метка времени для single")
    fr.add_argument("--fps", type=int, default=1, help="кадров в секунду для sequence")
    fr.add_argument("--fmt", default="png", choices=["png", "jpg"], help="формат кадров")
    fr.add_argument("--out", default=None, help="папка результата")
    fr.set_defaults(func=cmd_frames)

    slide = sub.add_parser("slideshow", help="слайд-шоу из картинок в MP4 (FFmpeg)")
    slide.add_argument("files", nargs="+", help="картинки по порядку")
    slide.add_argument("--audio", default=None, help="музыка (дорожка вшивается)")
    slide.add_argument("--duration", type=float, default=3.0,
                       help="длительность слайда в секундах")
    slide.add_argument("--fps", type=int, default=30, help="частота кадров видео")
    slide.add_argument("--width", type=int, default=1920, help="ширина видео")
    slide.add_argument("--out", default=None, help="путь результата")
    slide.add_argument("--quality", type=int, default=7, help="качество 1-10")
    slide.set_defaults(func=cmd_slideshow)

    sub.add_parser("demo", help="самопроверка встроенного ядра").set_defaults(func=cmd_demo)
    sub.add_parser("smoke", help="безоконная проверка GUI-стека "
                                 "(pywebview + бэкенд платформы)").set_defaults(func=cmd_smoke)
    return parser


def main(argv=None) -> int:
    logging.basicConfig(level=logging.INFO,
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
                        datefmt="%H:%M:%S")
    logging.getLogger("PIL").setLevel(logging.WARNING)
    if argv is None and len(sys.argv) == 1:
        # Запуск без аргументов (двойной клик по FileAnvil.exe, пустой
        # `python main.py`) открывает графический интерфейс, а не ошибку
        # парсера, которую в оконной сборке никто не увидит.
        argv = ["gui"]
    args = build_parser().parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())

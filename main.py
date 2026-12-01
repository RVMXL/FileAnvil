# -*- coding: utf-8 -*-
"""
main.py — точка входа FileAnvil (v0.2.0, Спринт 4: установщик, фикс запуска).

Графический интерфейс (HTML/CSS/JS в ./ui, окно pywebview, мост bridge.Api):

    python main.py gui                        — запустить приложение

Интерфейс и CLI-команды используют одно и то же ядро и менеджер модулей,
поэтому консоль остаётся для тестировщиков и автоматизации:

    python main.py status                     — таблица статусов модулей
    python main.py ensure ffmpeg|pandoc|ocr_cyrillic [--force]
                                              — докачка модуля с прогресс-баром
    python main.py demo                       — самопроверка ядра (PDF/изображения/OCR)
    python main.py smoke                      — безоконная проверка GUI-стека
                                              (pywebview/pythonnet), для CI
    python main.py ocr <файл> [--lang ru+en] [--out txt|docx|searchable_pdf]
                                              — распознать скан/фото
    python main.py convert-media <файл> --to mp3|mp4|webm|gif|...
                                              — видео/аудио через FFmpeg
    python main.py convert-doc <файл> --to docx|html|md|epub|...
                                              — документы через Pandoc
    python main.py version                    — версия и текущий спринт
"""
from __future__ import annotations

import argparse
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
)
from app.core import (
    NeedsModuleError,
    compress_pdf,
    convert_image,
    decrypt_pdf,
    delete_pages,
    extract_text_from_image_or_pdf,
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
    window = webview.create_window(
        f"{config.APP_NAME} {config.APP_VERSION}",
        str(config.UI_DIR / "index.html"),
        js_api=api,
        width=1180, height=780,
        min_size=(920, 600),
    )
    api.set_window(window)
    log.info("Запуск GUI: %s %s (pywebview)", config.APP_NAME, config.APP_VERSION)
    webview.start(debug=False)          # debug=True открывает инструменты разработчика
    # Окно закрыто: выходим сразу, минуя atexit. Выгрузка pythonnet
    # (Python.Runtime.Loader.Shutdown) в замороженной сборке может упасть
    # уже после успешной работы и показать ложный диалог ошибки при выходе.
    os._exit(0)


def cmd_version(_args) -> int:
    print(f"{config.APP_NAME} {config.APP_VERSION} (Спринт {config.APP_SPRINT})")
    print("План версий: 0.0.1 -> Спринт 1, 0.0.2 -> Спринт 2, "
          "0.1.0 -> готовая программа (Спринт 3, GUI), "
          "0.2.0 -> установщик и исправление запуска (Спринт 4).")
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

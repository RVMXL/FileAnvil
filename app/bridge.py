# -*- coding: utf-8 -*-
"""
bridge — мост Python ↔ JavaScript для GUI (Спринт 3).

Класс Api передаётся в pywebview как js_api: методы вызываются из JS
(`window.pywebview.api.<метод>(...)`) и возвращают JSON-совместимые
значения (промисы). Долгие операции (конвертации, докачка модулей)
не блокируют интерфейс: они выполняются в фоновых потоках, а прогресс
доставляется в JS событиями через window.__faDispatch(event):

    tool:progress   {run_id, percent|null, message, state}
    tool:done       {run_id, outputs[{path, name, size_mb}], stats, seconds}
    tool:error      {run_id, message}
    module:needed   {run_id, module, message, approx_size_mb,
                     platform_supported}   — показать модальное окно
    module:progress {module, percent|null, message, state}
    module:done     {module, status}
    module:error    {module, message}

Сценарий «Zero Setup»: операция подняла NeedsModuleError → интерфейсу
уходит module:needed → пользователь соглашается → JS вызывает
install_module() → по module:done интерфейс автоматически повторяет
прерванную операцию (параметры сохраняются на стороне JS).

Прогресс докачки модулей читается опросом DownloadTask (0.12 с) —
так колбэк получает даже установку, запущенную до подключения
наблюдателя, и двойных событий не бывает.

Класс намеренно не импортирует pywebview — CLI-тесты могут гонять
Api без графической библиотеки (окно подключается через set_window()).
"""
from __future__ import annotations

import json
import logging
import os
import subprocess
import sys
import threading
import time
import uuid
from pathlib import Path
from typing import Callable, Dict, List, Optional, Sequence

from . import config
from .cliRunner import (
    CliError,
    CliTask,
    DOC_INPUT_EXTS,
    DOC_OUTPUT,
    MEDIA_TARGETS,
    convert_document,
    convert_media,
    extract_frames,
    make_slideshow,
    normalize_volume,
    trim_media,
)
from .core import (
    NeedsModuleError,
    SubtitleError,
    compress_image,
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
from .engineManager import MODULES, PLATFORM, engine_manager

log = logging.getLogger("bridge")

# ------------------------------------------- платформенные ограничения (0.5.3) ---
# Инструменты, которым нужен внешний движок (модуль из engineManager.MODULES).
# Если на текущей платформе сборки движка нет (sources_for пуст) и модуль не
# установлен, инструмент скрывается из интерфейса (get_state.unavailable_tools)
# и run_tool отказывает — «зачем показывать то, что не работает».
TOOL_REQUIRES: Dict[str, str] = {
    "media-convert": "ffmpeg",
    "media-trim": "ffmpeg",
    "media-normalize": "ffmpeg",
    "media-frames": "ffmpeg",
    "media-slideshow": "ffmpeg",
    "doc-convert": "pandoc",
    "ocr-recognize": "ocr_cyrillic",
}


def _module_installable(key: str) -> bool:
    """Движок уже работает или может быть скачан на текущей платформе."""
    spec = MODULES.get(key)
    if spec is None:
        return True
    return bool(spec.sources_for(PLATFORM)) or engine_manager.is_ready(key)


def unavailable_tools() -> List[str]:
    """
    Инструменты, недоступные на текущей платформе (get_state.unavailable_tools;
    тесты сверяют список с UI). Исключение: OCR-модуль (веса PaddleOCR для
    десктопа) на Android не нужен — там работает встроенный в APK Tesseract
    (coreConverter._tesseract_ocr, Спринт 6).
    """
    out: List[str] = []
    for tool_id, dep in TOOL_REQUIRES.items():
        if _module_installable(dep):
            continue
        if tool_id == "ocr-recognize" and PLATFORM == "android":
            continue
        out.append(tool_id)
    return out

# ------------------------------------------------------ группы расширений ---
# Совпадают с возможностями ядра: PDF, изображения (core.READ_EXTENSIONS),
# медиа (FFmpeg), документы (Pandoc, DOC_INPUT_EXTS), книги и документы
# в PDF (PyMuPDF), таблицы (openpyxl) и субтитры (stdlib) — Спринт 5.

IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".ico",
              ".tif", ".tiff", ".gif", ".svg",
              ".heic", ".heif", ".avif"}          # 0.3.0: HEIC/AVIF на входе
PDF_EXTS = {".pdf"}
MEDIA_EXTS = {".mp4", ".mkv", ".webm", ".avi", ".mov", ".flv", ".wmv",
              ".ts", ".m4v", ".mp3", ".m4a", ".wav", ".ogg", ".flac",
              ".aac", ".opus", ".wma"}
# 0.3.3: PDF тоже на входе «Конвертации документов» — собственный маршрут
# в cliRunner.convert_document (текстовый слой PyMuPDF, Pandoc PDF не читает).
DOC_EXTS = set(DOC_INPUT_EXTS) | {".pdf"}
BOOKS_EXTS = {".epub", ".xps", ".oxps", ".fb2", ".cbz", ".cbr", ".svg"}
TABLE_EXTS = {".xlsx", ".csv", ".tsv", ".json"}
SUBS_EXTS = {".srt", ".vtt", ".sbv"}

ACCEPT_GROUPS: Dict[str, List[str]] = {
    "pdf": sorted(PDF_EXTS),
    "images": sorted(IMAGE_EXTS),
    "media": sorted(MEDIA_EXTS),
    "docs": sorted(DOC_EXTS),
    "books": sorted(BOOKS_EXTS),
    "tables": sorted(TABLE_EXTS),
    "subs": sorted(SUBS_EXTS),
    "ocr": sorted(PDF_EXTS | IMAGE_EXTS),
    "any": sorted(PDF_EXTS | IMAGE_EXTS | MEDIA_EXTS | DOC_EXTS
                  | BOOKS_EXTS | TABLE_EXTS | SUBS_EXTS),
}

# Фильтры для системного диалога выбора файлов (pywebview).
DIALOG_FILTERS: Dict[str, List[str]] = {
    "pdf": ["PDF files (*.pdf)"],
    "images": ["Images (*.png;*.jpg;*.jpeg;*.webp;*.bmp;*.ico;*.tif;*.tiff;*.gif;*.svg;"
               "*.heic;*.heif;*.avif)",
               "All files (*.*)"],
    "media": ["Media (*.mp4;*.mkv;*.webm;*.avi;*.mov;*.flv;*.wmv;*.ts;*.m4v;"
              "*.mp3;*.m4a;*.wav;*.ogg;*.flac;*.aac;*.opus;*.wma)",
              "All files (*.*)"],
    "docs": ["Documents (*.md;*.markdown;*.docx;*.html;*.htm;*.epub;*.pdf;*.txt;"
             "*.odt;*.csv;*.tsv;*.json;*.tex;*.latex;*.rst;*.wiki;*.mediawiki)",
             "All files (*.*)"],
    "books": ["Books and documents (*.epub;*.xps;*.oxps;*.fb2;*.cbz;*.cbr;*.svg)",
              "All files (*.*)"],
    "tables": ["Tables (*.xlsx;*.csv;*.tsv;*.json)", "All files (*.*)"],
    "subs": ["Subtitles (*.srt;*.vtt;*.sbv)", "All files (*.*)"],
    "ocr": ["PDF and images (*.pdf;*.png;*.jpg;*.jpeg;*.webp;*.bmp;*.ico;"
            "*.tif;*.tiff;*.gif;*.svg;*.heic;*.heif;*.avif)",
            "All files (*.*)"],
    "any": ["All files (*.*)"],
}

MODULE_INSTALL_POLL_SEC = 0.12   # период опроса DownloadTask для событий GUI


def _unique_path(path: Path) -> Path:
    """Возвращает свободный путь: file.pdf -> file_1.pdf, file_2.pdf..."""
    if not path.exists():
        return path
    stem, suffix = path.stem, path.suffix
    for i in range(1, 1000):
        candidate = path.with_name(f"{stem}_{i}{suffix}")
        if not candidate.exists():
            return candidate
    return path.with_name(f"{stem}_{uuid.uuid4().hex[:6]}{suffix}")


def _unique_dir(path: Path) -> Path:
    if not path.exists():
        return path
    for i in range(1, 1000):
        candidate = path.with_name(f"{path.name}_{i}")
        if not candidate.exists():
            return candidate
    return path.with_name(f"{path.name}_{uuid.uuid4().hex[:6]}")


def _out_dir_of(settings: Dict[str, str], src: Path) -> Path:
    """Папка результата: выбранная (0.4.0) или рядом с исходным файлом."""
    custom = settings.get("output_dir") or ""
    return Path(custom) if custom and Path(custom).is_dir() else src.parent


class Api:
    """JS API и диспетчер операций. Один экземпляр на всё приложение."""

    def __init__(self) -> None:
        self._window = None
        self._runs: Dict[str, dict] = {}
        self._settings = self._load_settings()
        self._installing: set = set()   # модули, установка которых уже идёт
        # Инструменты, недоступные на этой платформе (0.5.3): get_state
        # отдаёт их интерфейсу для скрытия, run_tool отказывает.
        self._unavailable_tools = set(unavailable_tools())
        # Очередь событий для HTTP-моста (Android, 0.4.0): _emit кладёт сюда
        # все события, когда окно не подключено; main_android раздаёт их JS.
        import collections
        self._event_queue: "collections.deque[dict]" = collections.deque(maxlen=500)

    # ------------------------------------------------------- окно и события -

    def set_window(self, window) -> None:
        """pywebview вызывает после create_window; без окна события не шлются."""
        self._window = window

    def _out_dir(self, src: Path) -> Path:
        """Папка результата: выбранная (0.4.0) или рядом с исходным файлом."""
        return _out_dir_of(self._settings, src)

    def _emit(self, event: Dict[str, object]) -> None:
        self._event_queue.append(dict(event))
        if self._window is None:
            return
        try:
            self._window.evaluate_js(
                "window.__faDispatch(" + json.dumps(event, ensure_ascii=False) + ");")
        except Exception:
            log.exception("evaluate_js не сработал (окно закрыто?)")

    def drain_events(self, limit: int = 100) -> List[dict]:
        """Забирает накопленные события (HTTP-мост Android); пусто -> []."""
        out: List[dict] = []
        while self._event_queue and len(out) < limit:
            out.append(self._event_queue.popleft())
        return out

    # ---------------------------------------------------------- настройки ---

    @staticmethod
    def _load_settings() -> Dict[str, str]:
        data: Dict[str, str] = {}
        try:
            if config.SETTINGS_PATH.is_file():
                raw = json.loads(config.SETTINGS_PATH.read_text(encoding="utf-8"))
                if isinstance(raw, dict):
                    data = {str(k): str(v) for k, v in raw.items()}
        except Exception:
            log.warning("settings.json повреждён — использую значения по умолчанию")
        return {
            "theme": data.get("theme") if data.get("theme") in {"light", "dark"} else "light",
            "locale": data.get("locale") if data.get("locale") in {"ru", "en"} else "ru",
            # Папка результата (0.4.0): "" — рядом с исходным файлом;
            # путь — сохранять в выбранную папку. Несуществующий путь
            # (например, с другого диска/машины) откатывается на "".
            "output_dir": (data.get("output_dir")
                           if data.get("output_dir")
                           and Path(data["output_dir"]).is_dir() else ""),
        }

    def save_settings(self, theme: str = None, locale: str = None,
                      output_dir: str = None) -> Dict[str, object]:
        if theme in {"light", "dark"}:
            self._settings["theme"] = theme
        if locale in {"ru", "en"}:
            self._settings["locale"] = locale
        if output_dir is not None:
            # None — «не менялось», "" — сброс на «рядом с исходным»,
            # иначе путь должен существовать (его выбирает pick_folder).
            if str(output_dir) == "":
                self._settings["output_dir"] = ""
            elif Path(str(output_dir)).is_dir():
                self._settings["output_dir"] = str(output_dir)
            else:
                raise ValueError(f"Папка не найдена: {output_dir}")
        try:
            config.SETTINGS_PATH.write_text(
                json.dumps(self._settings, ensure_ascii=False, indent=2),
                encoding="utf-8")
        except Exception:
            log.exception("Не удалось сохранить settings.json")
        return dict(self._settings)

    # ------------------------------------------------------------ состояние -

    def get_state(self) -> Dict[str, object]:
        """Первый вызов интерфейса: версия, платформа, модули, настройки."""
        return {
            "app": {"name": config.APP_NAME, "version": config.APP_VERSION,
                    "sprint": config.APP_SPRINT},
            "platform": PLATFORM,
            "modules": engine_manager.status(),
            "unavailable_tools": sorted(self._unavailable_tools),
            "settings": dict(self._settings),
            "accept": ACCEPT_GROUPS,
        }

    # --------------------------------------------------- системные диалоги --

    def pick_files(self, group: str = "any", multiple: bool = True) -> List[str]:
        """Диалог выбора файлов; возвращает пути ([] — отмена)."""
        if self._window is None:
            return []
        import webview  # лениво: класс должен работать и без pywebview
        file_types = DIALOG_FILTERS.get(group, DIALOG_FILTERS["any"])
        result = self._window.create_file_dialog(
            webview.OPEN_DIALOG, allow_multiple=bool(multiple),
            file_types=file_types) or []
        return [str(p) for p in result]

    def pick_save(self, default_name: str = "") -> Optional[str]:
        """Диалог «Сохранить как»; None — отмена."""
        if self._window is None:
            return None
        import webview
        result = self._window.create_file_dialog(
            webview.SAVE_DIALOG, save_filename=default_name or "")
        return str(result) if result else None

    def pick_folder(self) -> Optional[str]:
        """Диалог выбора папки результата (0.4.0); None — отмена."""
        if self._window is None:
            return None
        import webview
        result = self._window.create_file_dialog(webview.FOLDER_DIALOG)
        return str(result[0]) if result else None

    def open_path(self, path: str, reveal: bool = False) -> bool:
        """Открывает файл средством ОС; reveal=True — показать в проводнике."""
        target = Path(path)
        if not target.exists():
            # Раньше False молча уходил в интерфейс и кнопка выглядела
            # «нерабочей» (0.3.3: интерфейс показывает сообщение).
            log.warning("open_path: файл/папка не найдены: %s", target)
            return False
        try:
            if PLATFORM == "windows":
                if reveal:
                    subprocess.Popen(["explorer", "/select,", str(target)])
                else:
                    try:
                        os.startfile(str(target))                 # noqa: S606
                    except OSError:
                        # ShellExecute не нашёл программу, сопоставленную
                        # расширению, — показываем диалог «Открыть с помощью»
                        # вместо молчаливого провала (0.3.3).
                        try:
                            os.startfile(str(target), "openas")   # noqa: S606
                        except OSError:
                            # Крайний случай — показать файл в его папке.
                            subprocess.Popen(["explorer", "/select,", str(target)])
                            return False
            elif PLATFORM == "macos":
                cmd = ["open", "-R" if reveal else str(target)] if reveal else ["open", str(target)]
                subprocess.Popen(cmd)
            else:
                subprocess.Popen(["xdg-open", str(target.parent if reveal else target)])
            return True
        except Exception:
            log.exception("Не удалось открыть %s", target)
            return False

    def file_info(self, path: str) -> Dict[str, object]:
        """Размер/существование файла — для списка выбранных файлов в GUI."""
        target = Path(path)
        if not target.is_file():
            return {"path": str(path), "name": target.name,
                    "size_mb": None, "exists": False}
        return {"path": str(target), "name": target.name,
                "size_mb": round(target.stat().st_size / 1e6, 2), "exists": True}

    # ------------------------------------------------- установка модулей ----

    def install_module(self, module: str, force: bool = False) -> Dict[str, object]:
        """
        Запускает докачку модуля в фоне; прогресс — событиями module:*.
        Вызывается и из модального «нужен модуль», и по кнопке из менеджера
        модулей (force=True — переустановка готового модуля, обновляет версию).
        Повторный вызов для ставящегося модуля не плодит воркеры.
        """
        if module not in MODULES:
            return {"started": False, "error": f"Неизвестный модуль: {module}"}
        if module in self._installing:
            return {"started": False, "already": True}
        self._installing.add(module)
        threading.Thread(target=self._install_worker, args=(module, bool(force)),
                         name=f"install-{module}", daemon=True).start()
        return {"started": True}

    def _install_worker(self, module: str, force: bool) -> None:
        try:
            task = engine_manager.ensure(module, force=force)
            last: Optional[tuple] = None
            while not task.done:
                snapshot = (task.state, task.percent, task.message)
                if snapshot != last:
                    last = snapshot
                    self._emit({"type": "module:progress", "module": module,
                                "percent": task.percent, "message": task.message,
                                "state": task.state})
                time.sleep(MODULE_INSTALL_POLL_SEC)
            if task.ok:
                self._emit({"type": "module:done", "module": module,
                            "status": engine_manager.status()[module]})
            else:
                self._emit({"type": "module:error", "module": module,
                            "message": task.error or task.message})
        except Exception as exc:
            log.exception("Установка модуля %s не удалась", module)
            self._emit({"type": "module:error", "module": module, "message": str(exc)})
        finally:
            self._installing.discard(module)

    # --------------------------------------------------------- операции -----

    def run_tool(self, tool_id: str, params: Optional[dict] = None) -> Dict[str, object]:
        """Запускает операцию в фоновом потоке; сразу возвращает run_id."""
        run_id = uuid.uuid4().hex[:12]
        self._runs[run_id] = {"tool": tool_id, "cancel_event": threading.Event()}
        threading.Thread(target=self._run_worker, args=(run_id, tool_id, dict(params or {})),
                         name=f"run-{run_id}", daemon=True).start()
        return {"run_id": run_id}

    def cancel_run(self, run_id: str) -> Dict[str, object]:
        """Отмена: поддерживается FFmpeg/Pandoc (cancel_event) и ядром — нет."""
        run = self._runs.get(run_id)
        if not run:
            return {"canceled": False, "error": "Операция не найдена"}
        cancelable = run["tool"] in {
            "media-convert", "doc-convert", "media-trim", "media-normalize",
            "media-frames", "media-slideshow"}
        if cancelable:
            run["cancel_event"].set()
        return {"canceled": cancelable}

    def _progress_cb(self, run_id: str) -> Callable[[CliTask], None]:
        def cb(task: CliTask) -> None:
            message = task.message + (f" ({task.speed})" if task.speed else "")
            self._emit({"type": "tool:progress", "run_id": run_id,
                        "percent": task.percent, "message": message,
                        "state": task.state})
        return cb

    def _run_worker(self, run_id: str, tool_id: str, params: dict) -> None:
        started = time.monotonic()
        if tool_id in self._unavailable_tools:
            # 0.5.3: интерфейс такие инструменты не показывает; отказ на
            # случай прямого вызова API.
            self._emit({"type": "tool:error", "run_id": run_id,
                        "message": "Операция недоступна на этой платформе"})
            return
        try:
            result = self._dispatch(tool_id, params, run_id)
        except NeedsModuleError as exc:
            info = engine_manager.describe_missing(exc.module_key)
            self._emit({"type": "module:needed", "run_id": run_id,
                        "module": exc.module_key, "message": exc.message,
                        "approx_size_mb": info["approx_size_mb"],
                        "platform_supported": info["platform_supported"]})
            return
        except CliError as exc:
            self._emit({"type": "tool:error", "run_id": run_id,
                        "message": exc.message})
            return
        except Exception as exc:
            log.exception("Операция %s упала", tool_id)
            self._emit({"type": "tool:error", "run_id": run_id, "message": str(exc)})
            return
        self._emit({"type": "tool:done", "run_id": run_id,
                    "outputs": result["outputs"], "stats": result.get("stats"),
                    "seconds": round(time.monotonic() - started, 1)})
        self._runs.pop(run_id, None)

    @staticmethod
    def _out_row(path: Path) -> Dict[str, object]:
        return {"path": str(path), "name": path.name,
                "size_mb": round(path.stat().st_size / 1e6, 2)}

    # ------------------------------------------------------- валидация ------

    @staticmethod
    def _require_files(params: dict, key: str, min_count: int = 1,
                       exts: Optional[set] = None) -> List[Path]:
        raw = params.get(key) or []
        if isinstance(raw, str):
            raw = [raw]
        paths = [Path(p) for p in raw if str(p).strip()]
        if len(paths) < min_count:
            raise ValueError(f"Нужно выбрать минимум {min_count} файл(ов)")
        for p in paths:
            if not p.is_file():
                raise FileNotFoundError(f"Файл не найден: {p}")
            if exts and p.suffix.lower() not in exts:
                raise ValueError(f"«{p.name}» — неподходящий тип файла")
        return paths

    @staticmethod
    def _int(params: dict, key: str, default=None, lo=None, hi=None,
             zero_as_none: bool = False):
        """
        Целое из строки/числа JS. Пусто или не число -> default.
        zero_as_none=True: «0» означает «опция выключена» (max_side).
        """
        value = params.get(key)
        if value in (None, ""):
            return default
        try:
            value = int(float(value))
        except (TypeError, ValueError):
            return default
        if zero_as_none and value == 0:
            return None
        if lo is not None:
            value = max(lo, value)
        if hi is not None:
            value = min(hi, value)
        return value

    # ---------------------------------------------------- реализация тулов --

    def _dispatch(self, tool_id: str, params: dict, run_id: str) -> Dict[str, object]:
        dispatch: Dict[str, Callable[[], Dict[str, object]]] = {
            "pdf-merge": lambda: self._pdf_merge(params, run_id),
            "pdf-split": lambda: self._pdf_split(params),
            "pdf-delete-pages": lambda: self._pdf_delete_pages(params),
            "pdf-rotate": lambda: self._pdf_rotate(params),
            "pdf-compress": lambda: self._pdf_compress(params),
            "pdf-to-images": lambda: self._pdf_to_images(params),
            "pdf-from-images": lambda: self._pdf_from_images(params),
            "pdf-protect": lambda: self._pdf_protect(params),
            "pdf-unprotect": lambda: self._pdf_unprotect(params),
            "img-convert": lambda: self._img_convert(params, run_id),
            "img-resize": lambda: self._img_resize(params, run_id),
            "img-compress": lambda: self._img_compress(params, run_id),
            "img-to-animation": lambda: self._img_animation(params, run_id),
            "ocr-recognize": lambda: self._ocr(params, run_id),
            "media-convert": lambda: self._media(params, run_id),
            "media-trim": lambda: self._media_trim(params, run_id),
            "media-normalize": lambda: self._media_normalize(params, run_id),
            "media-frames": lambda: self._media_frames(params, run_id),
            "media-slideshow": lambda: self._media_slideshow(params, run_id),
            "doc-convert": lambda: self._doc(params, run_id),
            "docs-to-pdf": lambda: self._docs_to_pdf(params),
            "table-convert": lambda: self._table(params),
            "subtitle-convert": lambda: self._subtitle(params),
        }
        impl = dispatch.get(tool_id)
        if impl is None:
            raise ValueError(f"Неизвестная операция: {tool_id}")
        return impl()

    # -- PDF -----------------------------------------------------------------

    def _pdf_merge(self, params: dict, run_id: str) -> Dict[str, object]:
        files = self._require_files(params, "files", min_count=2, exts=PDF_EXTS)
        out = _unique_path(self._out_dir(files[0]) / "merged.pdf")
        for i, _src in enumerate(files):
            self._emit({"type": "tool:progress", "run_id": run_id,
                        "percent": i / len(files) * 100,
                        "message": f"Объединение {i + 1}/{len(files)}..."})
        merge_pdfs(files, out)
        return {"outputs": [self._out_row(out)]}

    def _pdf_split(self, params: dict) -> Dict[str, object]:
        (src,) = self._require_files(params, "file", exts=PDF_EXTS)
        ranges = str(params.get("ranges") or "").strip() or None
        out_dir = _unique_dir(self._out_dir(src) / f"{src.stem}_parts")
        parts = split_pdf(src, out_dir, ranges=ranges)
        return {"outputs": [self._out_row(p) for p in parts]}

    def _pdf_delete_pages(self, params: dict) -> Dict[str, object]:
        (src,) = self._require_files(params, "file", exts=PDF_EXTS)
        pages = str(params.get("pages") or "").strip()
        if not pages:
            raise ValueError("Укажите страницы для удаления, например 1,3-5")
        out = _unique_path(self._out_dir(src) / f"{src.stem}_edited.pdf")
        delete_pages(src, pages, out)
        return {"outputs": [self._out_row(out)]}

    def _pdf_rotate(self, params: dict) -> Dict[str, object]:
        (src,) = self._require_files(params, "file", exts=PDF_EXTS)
        angle = self._int(params, "angle", default=90)
        pages = str(params.get("pages") or "").strip() or None
        out = _unique_path(self._out_dir(src) / f"{src.stem}_rotated.pdf")
        rotate_pages(src, out, angle=int(angle), pages=pages)
        return {"outputs": [self._out_row(out)]}

    def _pdf_compress(self, params: dict) -> Dict[str, object]:
        (src,) = self._require_files(params, "file", exts=PDF_EXTS)
        level = str(params.get("level") or "medium")
        out = _unique_path(self._out_dir(src) / f"{src.stem}_compressed.pdf")
        stats = compress_pdf(src, out, level=level)
        return {"outputs": [self._out_row(out)], "stats": stats}

    def _pdf_to_images(self, params: dict) -> Dict[str, object]:
        (src,) = self._require_files(params, "file", exts=PDF_EXTS)
        fmt = str(params.get("fmt") or "png").lower()
        dpi = self._int(params, "dpi", default=150, lo=72, hi=600)
        pages = str(params.get("pages") or "").strip() or None
        out_dir = _unique_dir(self._out_dir(src) / f"{src.stem}_images")
        images = pdf_to_images(src, out_dir, fmt=fmt, dpi=int(dpi), pages=pages)
        return {"outputs": [self._out_row(p) for p in images]}

    def _pdf_from_images(self, params: dict) -> Dict[str, object]:
        files = self._require_files(params, "files", min_count=1, exts=IMAGE_EXTS)
        out = _unique_path(self._out_dir(files[0]) / "images.pdf")
        images_to_pdf(files, out)
        return {"outputs": [self._out_row(out)]}

    def _pdf_protect(self, params: dict) -> Dict[str, object]:
        (src,) = self._require_files(params, "file", exts=PDF_EXTS)
        user_password = str(params.get("user_password") or "")
        if not user_password:
            raise ValueError("Укажите пароль")
        out = _unique_path(self._out_dir(src) / f"{src.stem}_protected.pdf")
        protect_pdf(src, out, user_password=user_password,
                    owner_password=str(params.get("owner_password") or "") or None)
        return {"outputs": [self._out_row(out)]}

    def _pdf_unprotect(self, params: dict) -> Dict[str, object]:
        (src,) = self._require_files(params, "file", exts=PDF_EXTS)
        password = str(params.get("password") or "")
        if not password:
            raise ValueError("Укажите пароль файла")
        out = _unique_path(self._out_dir(src) / f"{src.stem}_unlocked.pdf")
        decrypt_pdf(src, out, password=password)
        return {"outputs": [self._out_row(out)]}

    # -- изображения ----------------------------------------------------------

    def _img_convert(self, params: dict, run_id: str) -> Dict[str, object]:
        files = self._require_files(params, "files", min_count=1, exts=IMAGE_EXTS)
        fmt = str(params.get("fmt") or "webp").lower().lstrip(".")
        if fmt not in {"png", "jpg", "jpeg", "webp", "bmp", "ico", "tiff", "tif", "gif"}:
            raise ValueError(f"Неизвестный целевой формат: {fmt}")
        quality = self._int(params, "quality", default=85, lo=1, hi=100)
        max_side = self._int(params, "max_side", default=None, lo=16,
                             zero_as_none=True)
        outputs = []
        for i, src in enumerate(files):
            self._emit({"type": "tool:progress", "run_id": run_id,
                        "percent": i / len(files) * 100,
                        "message": f"Конвертация {i + 1}/{len(files)}: {src.name}"})
            if src.suffix.lower().lstrip(".") == fmt:
                out = _unique_path(self._out_dir(src) / f"{src.stem}_converted.{fmt}")
            else:
                out = _unique_path(self._out_dir(src) / f"{src.stem}.{fmt}")
            convert_image(src, out, fmt=fmt, quality=int(quality), max_side=max_side)
            outputs.append(self._out_row(out))
        return {"outputs": outputs}

    def _img_resize(self, params: dict, run_id: str) -> Dict[str, object]:
        files = self._require_files(params, "files", min_count=1, exts=IMAGE_EXTS)
        mode = str(params.get("mode") or "percent")
        percent = self._int(params, "percent", lo=1, hi=1000)
        width = self._int(params, "width", lo=1)
        height = self._int(params, "height", lo=1)
        if mode == "percent" and not percent:
            raise ValueError("Укажите масштаб в процентах")
        if mode == "width" and not width:
            raise ValueError("Укажите ширину")
        if mode == "height" and not height:
            raise ValueError("Укажите высоту")
        if mode == "both" and not (width and height):
            raise ValueError("Укажите и ширину, и высоту")
        outputs = []
        for i, src in enumerate(files):
            self._emit({"type": "tool:progress", "run_id": run_id,
                        "percent": i / len(files) * 100,
                        "message": f"Ресайз {i + 1}/{len(files)}: {src.name}"})
            out = _unique_path(self._out_dir(src) / f"{src.stem}_resized{src.suffix}")
            resize_image(src, out,
                         width=width if mode in {"width", "both"} else None,
                         height=height if mode in {"height", "both"} else None,
                         percent=float(percent) if mode == "percent" else None)
            outputs.append(self._out_row(out))
        return {"outputs": outputs}

    def _img_compress(self, params: dict, run_id: str) -> Dict[str, object]:
        files = self._require_files(params, "files", min_count=1, exts=IMAGE_EXTS)
        quality = self._int(params, "quality", default=72, lo=1, hi=100)
        max_side = self._int(params, "max_side", default=2000, lo=16,
                             zero_as_none=True)
        outputs = []
        for i, src in enumerate(files):
            self._emit({"type": "tool:progress", "run_id": run_id,
                        "percent": i / len(files) * 100,
                        "message": f"Сжатие {i + 1}/{len(files)}: {src.name}"})
            out = _unique_path(self._out_dir(src) / f"{src.stem}_compressed.webp")
            compress_image(src, out, quality=int(quality),
                           max_side=max_side or None)
            outputs.append(self._out_row(out))
        return {"outputs": outputs}

    # -- анимации (Спринт 5) ---------------------------------------------------

    def _img_animation(self, params: dict, run_id: str) -> Dict[str, object]:
        files = self._require_files(params, "files", min_count=2, exts=IMAGE_EXTS)
        fmt = str(params.get("fmt") or "gif").lower()
        if fmt not in {"gif", "webp"}:
            raise ValueError(f"Формат анимации {fmt} не поддерживается")
        fps = self._int(params, "fps", default=8, lo=1, hi=60)
        quality = self._int(params, "quality", default=85, lo=1, hi=100)
        self._emit({"type": "tool:progress", "run_id": run_id, "percent": None,
                    "message": f"Сборка анимации ({len(files)} кадров)..."})
        out = _unique_path(self._out_dir(files[0]) / f"animation.{fmt}")
        images_to_animation(files, out, fmt=fmt, fps=int(fps), quality=int(quality))
        return {"outputs": [self._out_row(out)],
                "stats": {"frames": len(files), "fps": int(fps)}}

    # -- OCR ------------------------------------------------------------------

    def _ocr(self, params: dict, run_id: str) -> Dict[str, object]:
        (src,) = self._require_files(params, "file",
                                     exts=PDF_EXTS | IMAGE_EXTS)
        lang = str(params.get("lang") or "ru+en")
        out_format = str(params.get("out_format") or "txt")
        dpi = self._int(params, "dpi", default=300, lo=96, hi=600)
        force_ocr = bool(params.get("force_ocr"))
        self._emit({"type": "tool:progress", "run_id": run_id, "percent": None,
                    "message": "Распознавание текста (OCR)..."})
        result = extract_text_from_image_or_pdf(
            src, lang=lang, out_format=out_format, dpi=int(dpi),
            out_dir=self._out_dir(src), force_ocr=force_ocr)
        return {"outputs": [self._out_row(Path(result["path"]))],
                "stats": {"pages": result["pages"], "ocr_pages": result["ocr_pages"],
                          "chars": result["chars"], "model": result["model"]}}

    # -- FFmpeg / Pandoc -------------------------------------------------------

    def _media(self, params: dict, run_id: str) -> Dict[str, object]:
        (src,) = self._require_files(params, "file", exts=MEDIA_EXTS)
        target = str(params.get("target") or "mp3").lower()
        if target not in MEDIA_TARGETS:
            raise ValueError(f"Целевой формат {target} не поддерживается")
        quality = self._int(params, "quality", default=7, lo=1, hi=10)
        fps = self._int(params, "fps", default=12, lo=1, hi=60)
        width = self._int(params, "width", default=480, lo=0)
        # mp4 -> mp4 перезаписал бы источник: направляем в <имя>_converted
        out = None
        if src.suffix.lower().lstrip(".") == target:
            out = _unique_path(self._out_dir(src) / f"{src.stem}_converted.{target}")
        cancel = self._runs[run_id]["cancel_event"]
        result = convert_media(src, target=target, out_path=out,
                               out_dir=self._out_dir(src),
                               quality=int(quality), fps=int(fps), width=int(width),
                               progress_cb=self._progress_cb(run_id),
                               cancel_event=cancel)
        return {"outputs": [self._out_row(Path(result["path"]))],
                "stats": {"in_mb": result["in_mb"], "out_mb": result["out_mb"],
                          "seconds": result["seconds"], "target": result["target"]}}

    # -- операции FFmpeg Спринта 5 ---------------------------------------------

    def _media_trim(self, params: dict, run_id: str) -> Dict[str, object]:
        (src,) = self._require_files(params, "file", exts=MEDIA_EXTS)
        start = str(params.get("start") or "0").strip() or "0"
        end = str(params.get("end") or "").strip()
        if not end:
            raise ValueError("Укажите конец фрагмента")
        cancel = self._runs[run_id]["cancel_event"]
        result = trim_media(src, start=start, end=end,
                            quality=self._int(params, "quality", default=7, lo=1, hi=10),
                            out_dir=self._out_dir(src),
                            progress_cb=self._progress_cb(run_id),
                            cancel_event=cancel)
        return {"outputs": [self._out_row(Path(result["path"]))],
                "stats": {"in_mb": result["in_mb"], "out_mb": result["out_mb"],
                          "seconds": result["seconds"],
                          "duration_sec": result["duration_sec"],
                          "target": result["target"]}}

    def _media_normalize(self, params: dict, run_id: str) -> Dict[str, object]:
        (src,) = self._require_files(params, "file", exts=MEDIA_EXTS)
        cancel = self._runs[run_id]["cancel_event"]
        result = normalize_volume(src,
                                  out_dir=self._out_dir(src),
                                  progress_cb=self._progress_cb(run_id),
                                  cancel_event=cancel)
        return {"outputs": [self._out_row(Path(result["path"]))],
                "stats": {"in_mb": result["in_mb"], "out_mb": result["out_mb"],
                          "seconds": result["seconds"], "target": result["target"]}}

    def _media_frames(self, params: dict, run_id: str) -> Dict[str, object]:
        (src,) = self._require_files(params, "file", exts=MEDIA_EXTS)
        mode = str(params.get("mode") or "single")
        cancel = self._runs[run_id]["cancel_event"]
        result = extract_frames(
            src, mode=mode,
            at=str(params.get("at") or "0"),
            fps=self._int(params, "fps", default=1, lo=1, hi=60),
            fmt=str(params.get("fmt") or "png").lower(),
            progress_cb=self._progress_cb(run_id),
            cancel_event=cancel)
        return {"outputs": [self._out_row(Path(p)) for p in result["paths"]],
                "stats": {"count": result["count"], "out_dir": result["out_dir"],
                          "seconds": result["seconds"]}}

    def _media_slideshow(self, params: dict, run_id: str) -> Dict[str, object]:
        files = self._require_files(params, "files", min_count=1, exts=IMAGE_EXTS)
        audio = str(params.get("audio") or "").strip() or None
        if audio and not Path(audio).is_file():
            raise FileNotFoundError(f"Аудиофайл не найден: {audio}")
        cancel = self._runs[run_id]["cancel_event"]
        result = make_slideshow(
            files,
            duration=self._int(params, "duration", default=3, lo=1, hi=60) or 3,
            fps=self._int(params, "fps", default=30, lo=1, hi=60),
            width=self._int(params, "width", default=1920, lo=256, hi=3840),
            audio=audio,
            out_dir=self._out_dir(files[0]),
            quality=self._int(params, "quality", default=7, lo=1, hi=10),
            progress_cb=self._progress_cb(run_id),
            cancel_event=cancel)
        return {"outputs": [self._out_row(Path(result["path"]))],
                "stats": {"slides": result["slides"],
                          "duration_sec": result["duration_sec"],
                          "seconds": result["seconds"], "out_mb": result["out_mb"]}}

    def _doc(self, params: dict, run_id: str) -> Dict[str, object]:
        (src,) = self._require_files(params, "file", exts=DOC_EXTS)
        target = str(params.get("target") or "docx").lower()
        if target not in DOC_OUTPUT:
            raise ValueError(f"Целевой формат {target} не поддерживается")
        out = None
        if src.suffix.lower().lstrip(".") == target:
            out = _unique_path(self._out_dir(src) / f"{src.stem}_converted.{target}")
        cancel = self._runs[run_id]["cancel_event"]
        result = convert_document(src, target=target, out_path=out,
                                  out_dir=self._out_dir(src),
                                  progress_cb=self._progress_cb(run_id),
                                  cancel_event=cancel)
        return {"outputs": [self._out_row(Path(result["path"]))],
                "stats": {"in_mb": result["in_mb"], "out_mb": result["out_mb"],
                          "seconds": result["seconds"], "target": result["target"]}}

    # -- книги и документы в PDF (Спринт 5, встроенный PyMuPDF) -----------------

    def _docs_to_pdf(self, params: dict) -> Dict[str, object]:
        files = self._require_files(params, "files", min_count=1, exts=BOOKS_EXTS)
        outputs = []
        for src in files:
            base = self._out_dir(src)
            out = base / f"{src.stem}.pdf"
            if out.exists() and out.resolve() == src.resolve():
                out = base / f"{src.stem}_converted.pdf"
            # docs_to_pdf возвращает фактический путь (_unique_path мог его
            # переименовать) — в результат идёт именно он
            outputs.append(self._out_row(docs_to_pdf(src, _unique_path(out))))
        return {"outputs": outputs}

    # -- таблицы (Спринт 5, openpyxl) -------------------------------------------

    def _table(self, params: dict) -> Dict[str, object]:
        (src,) = self._require_files(params, "file", exts=TABLE_EXTS)
        target = str(params.get("target") or "csv").lower()
        sheet = self._int(params, "sheet", default=1, lo=1)
        ext = src.suffix.lower().lstrip(".")
        out = None
        if ext == target or (ext == "tsv" and target == "csv"):
            out = _unique_path(self._out_dir(src) / f"{src.stem}_converted.{target}")
        result = convert_table(src, target=target, out_path=out,
                               out_dir=self._out_dir(src),
                               sheet=int(sheet or 1))
        return {"outputs": [self._out_row(Path(result["path"]))],
                "stats": {"rows": result["rows"], "cols": result["cols"],
                          "target": target}}

    # -- субтитры (Спринт 5, stdlib) ---------------------------------------------

    def _subtitle(self, params: dict) -> Dict[str, object]:
        (src,) = self._require_files(params, "file", exts=SUBS_EXTS)
        target = str(params.get("target") or "vtt").lower()
        if target not in {"srt", "vtt", "sbv"}:
            raise ValueError(f"Целевой формат {target} не поддерживается")
        out = None
        if src.suffix.lower().lstrip(".") == target:
            out = _unique_path(self._out_dir(src) / f"{src.stem}_converted.{target}")
        try:
            result_path = convert_subtitle(src, target=target, out_path=out,
                                           out_dir=self._out_dir(src))
        except SubtitleError as exc:
            raise ValueError(str(exc)) from exc
        return {"outputs": [self._out_row(result_path)]}

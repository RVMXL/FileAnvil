# -*- coding: utf-8 -*-
"""
engineManager — встроенный менеджер внешних модулей и моделей (Спринт 1).

Философия «Zero Setup»: пользователю не нужно ничего скачивать и настраивать
вручную. Менеджер проверяет наличие портативных сборок FFmpeg и Pandoc в
./bin и языковых моделей кириллического OCR в ./models. Если пользователь
пытается выполнить операцию, требующую недостающий модуль, интерфейс
(Спринт 3) вызывает describe_missing() и показывает аккуратное модальное
окно вида:

    «Для распознавания русского текста нужно загрузить языковой пакет OCR
     (≈9 МБ). Скачать автоматически?»

По нажатию «Да» GUI вызывает ensure() — Python асинхронно (в фоновом
потоке) скачивает файлы с отображением прогресса в процентах через
колбэк, распаковывает их в локальные папки программы и сразу продолжает
обработку файла.

Все URL проверены на момент Спринта 1 (см. CHANGELOG.md); для каждого
файла предусмотрен список зеркал — они пробуются по порядку.
"""
from __future__ import annotations

import logging
import os
import platform
import shutil
import subprocess
import tarfile
import tempfile
import threading
import time
import urllib.error
import urllib.request
import zipfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Dict, List, Optional, Union

from . import config

log = logging.getLogger("engineManager")

# 0.3.2: FFmpeg/Pandoc/typst — консольные программы. В оконной сборке
# (PyInstaller console=False) Windows при каждом запуске такого процесса
# на миг показывает чёрное окно консоли: проверка модулей при старте
# опрашивает каждый установленный движок, и вспышек было по числу модулей.
# CREATE_NO_WINDOW прячет консоль дочернего процесса; на POSIX атрибута
# нет, остаётся 0 (передача creationflags=0 безопасна).
CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)

ProgressCb = Callable[["DownloadTask"], None]

# --------------------------------------------------------------- платформа --

def platform_key() -> str:
    """Windows / macos / linux / android — нормализованное имя текущей ОС."""
    if os.environ.get("ANDROID_ROOT") or os.path.isfile("/system/build.prop"):
        return "android"          # python-for-android / Chaquopy под Linux-ядром
    system = platform.system()
    if system == "Windows":
        return "windows"
    if system == "Darwin":
        return "macos"
    return "linux"


PLATFORM = platform_key()

# ------------------------------------------------------------- спецификации --

# Каждая «ступень» установки — это один файл или архив:
#   kind:     "archive" (распаковать и найти бинарники) или "file" (в ./models)
#   mirrors:  список URL — пробуются по порядку
#   save_as:  имя файла (для kind="file" — конечное имя в ./models)
SourceStep = Dict[str, Union[str, List[str]]]


def _pandoc_tag() -> str:
    """
    Возвращает номер последнего релиза Pandoc без обращения к GitHub API
    (API лимитирует запросы без токена). GitHub отвечает на запрос
    .../releases/latest редиректом вида .../tag/3.14 — этого достаточно.
    При недоступности сети используется тег, проверенный на момент Спринта 1.
    """
    cached: List[str] = []

    def _resolve() -> str:
        if cached:
            return cached[0]
        try:
            req = urllib.request.Request(
                "https://github.com/jgm/pandoc/releases/latest", method="HEAD"
            )
            with urllib.request.urlopen(req, timeout=20) as resp:
                tag = str(resp.url).rstrip("/").rsplit("/", 1)[-1]
            if tag and tag[0].isdigit():
                cached.append(tag)
                return tag
        except Exception as exc:  # нет сети / блокировка
            log.warning("Не удалось определить последний релиз Pandoc: %s", exc)
        cached.append("3.14")  # проверен при выпуске 0.0.1
        return cached[0]

    return _resolve()


def _pandoc_sources() -> List[SourceStep]:
    tag = _pandoc_tag()
    base = f"https://github.com/jgm/pandoc/releases/download/{tag}"
    by_platform: Dict[str, List[str]] = {
        "windows": [f"{base}/pandoc-{tag}-windows-x86_64.zip"],
        "linux": [f"{base}/pandoc-{tag}-linux-amd64.tar.gz"],
        "macos": [
            f"{base}/pandoc-{tag}-arm64-macOS.zip",
            f"{base}/pandoc-{tag}-x86_64-macOS.zip",
        ],
    }
    suffix = by_platform[PLATFORM][0].rsplit(".", 1)[-1]
    return [{"kind": "archive", "mirrors": by_platform[PLATFORM],
             "save_as": f"pandoc.{suffix}"}]


@dataclass(frozen=True)
class ModuleSpec:
    """Описание внешнего модуля: зачем нужен, какие файлы проверять, где брать."""
    key: str
    title: str
    purpose: str                 # текст для модального окна («Для ... нужно ...»)
    approx_size_mb: float
    # имена файлов в ./bin по платформам; первый элемент — обязательный
    bin_files: Dict[str, List[str]] = field(default_factory=dict)
    model_files: List[str] = field(default_factory=list)   # имена в ./models
    sources: Dict[str, Callable[[], List[SourceStep]]] = field(default_factory=dict)

    def sources_for(self, plat: str) -> List[SourceStep]:
        factory = self.sources.get(plat)
        return factory() if factory else []


MODULES: Dict[str, ModuleSpec] = {
    "ffmpeg": ModuleSpec(
        key="ffmpeg",
        title="FFmpeg (видео и аудио)",
        purpose="Для конвертации видео и аудио нужно загрузить portable-сборку FFmpeg",
        approx_size_mb=90.0,
        bin_files={
            "windows": ["ffmpeg.exe", "ffprobe.exe"],
            "linux": ["ffmpeg", "ffprobe"],
            "macos": ["ffmpeg", "ffprobe"],
        },
        sources={
            # Windows: сборка gyan.dev (проверена), резерв — BtbN.
            "windows": lambda: [{
                "kind": "archive",
                "mirrors": [
                    "https://www.gyan.dev/ffmpeg/builds/ffmpeg-release-essentials.zip",
                    "https://github.com/BtbN/FFmpeg-Builds/releases/latest/download/"
                    "ffmpeg-master-latest-win64-gpl.zip",
                ],
                "save_as": "ffmpeg.zip",
            }],
            # Linux: статическая сборка BtbN (johnvansickle.com недоступен из
            # некоторых сетей, поэтому основным выбран BtbN).
            "linux": lambda: [{
                "kind": "archive",
                "mirrors": [
                    "https://github.com/BtbN/FFmpeg-Builds/releases/latest/download/"
                    "ffmpeg-master-latest-linux64-gpl.tar.xz",
                ],
                "save_as": "ffmpeg.tar.xz",
            }],
            # macOS: проверенной портативной сборки с прямой ссылкой нет —
            # менеджер честно предложит установить FFmpeg вручную (brew).
            "macos": lambda: [],
        },
    ),
    "pandoc": ModuleSpec(
        key="pandoc",
        title="Pandoc (конвертер документов)",
        purpose="Для конвертации DOCX, MD, EPUB, RTF и HTML нужно загрузить "
                "portable-сборку Pandoc",
        approx_size_mb=35.0,
        bin_files={
            "windows": ["pandoc.exe"],
            "linux": ["pandoc"],
            "macos": ["pandoc"],
        },
        # URL собираются динамически (последний релиз) с запасным тегом 3.14.
        sources={"windows": _pandoc_sources, "linux": _pandoc_sources,
                 "macos": _pandoc_sources},
    ),
    "ocr_cyrillic": ModuleSpec(
        key="ocr_cyrillic",
        title="Языковой пакет OCR (русский + английский)",
        purpose="Для распознавания русского текста нужно загрузить языковой "
                "пакет OCR",
        approx_size_mb=13.0,
        model_files=["cyrillic_PP-OCRv5_rec.onnx", "cyrillic_dict.yml",
                     "cyrillic_PP-OCRv5_det.onnx"],
        sources={
            # Кириллические веса PaddleOCR cyrillic_PP-OCRv5 (mobile) в
            # формате ONNX — официальная конверсия PaddlePaddle (0.3.5).
            # Словарь символов в пакет не входит отдельным файлом: он
            # встроен в inference.yml (character_dict) и распаковывается
            # при первой сборке движка (coreConverter._rec_keys_path).
            # С 0.3.7 в пакете и det-модель PP-OCRv5 (мобильная, ~5 МБ,
            # конверсия RapidOCR, одинаковые байты на двух зеркалах):
            # встроенный det rapidocr (PP-OCRv4) на плотных страницах
            # теряет целые строки — вторая детекция с объединением боксов
            # возвращает пропавшее (coreConverter._union_second_det).
            "windows": lambda: [
                {"kind": "file", "save_as": "cyrillic_PP-OCRv5_rec.onnx",
                 "mirrors": ["https://huggingface.co/PaddlePaddle/"
                             "cyrillic_PP-OCRv5_mobile_rec_onnx/resolve/main/"
                             "inference.onnx"]},
                {"kind": "file", "save_as": "cyrillic_dict.yml",
                 "mirrors": ["https://huggingface.co/PaddlePaddle/"
                             "cyrillic_PP-OCRv5_mobile_rec_onnx/resolve/main/"
                             "inference.yml"]},
                {"kind": "file", "save_as": "cyrillic_PP-OCRv5_det.onnx",
                 "mirrors": ["https://modelscope.cn/models/RapidAI/RapidOCR/"
                             "resolve/master/onnx/PP-OCRv5/det/"
                             "ch_PP-OCRv5_det_mobile.onnx",
                             "https://huggingface.co/DjB314/RapidOCR/"
                             "resolve/main/v3.9.2/onnx/PP-OCRv5/det/"
                             "ch_PP-OCRv5_det_mobile.onnx"]},
            ],
        },
    ),
    # Спринт 5 (0.3.0): typst — движок PDF для Pandoc. Закрывает главный
    # пробел «документ в PDF» без LaTeX и без LibreOffice: pandoc 3.x
    # рендерит PDF одной командой (pandoc input.docx --pdf-engine=typst).
    # typst распространяется одним бинарником (Apache-2.0), системные
    # шрифты Windows/macOS/Linux находит сам — кириллица работает из коробки.
    "typst": ModuleSpec(
        key="typst",
        title="typst (движок PDF для Pandoc)",
        purpose="Для конвертации документов в PDF нужно загрузить движок typst",
        approx_size_mb=23.0,
        bin_files={
            "windows": ["typst.exe"],
            "linux": ["typst"],
            "macos": ["typst"],
        },
        # Официальные релизы typst/typst; тег v0.15.1 проверен при выпуске
        # 0.3.0 (zip для Windows — 22,5 МБ).
        sources={
            "windows": lambda: [{
                "kind": "archive",
                "mirrors": [
                    "https://github.com/typst/typst/releases/download/v0.15.1/"
                    "typst-x86_64-pc-windows-msvc.zip",
                ],
                "save_as": "typst.zip",
            }],
            "linux": lambda: [{
                "kind": "archive",
                "mirrors": [
                    "https://github.com/typst/typst/releases/download/v0.15.1/"
                    "typst-x86_64-unknown-linux-musl.tar.xz",
                ],
                "save_as": "typst.tar.xz",
            }],
            "macos": lambda: [{
                "kind": "archive",
                "mirrors": [
                    "https://github.com/typst/typst/releases/download/v0.15.1/"
                    "typst-aarch64-apple-darwin.tar.xz",
                    "https://github.com/typst/typst/releases/download/v0.15.1/"
                    "typst-x86_64-apple-darwin.tar.xz",
                ],
                "save_as": "typst.tar.xz",
            }],
        },
    ),
}

# Для ocr_cyrillic набор источников одинаков на всех ОС — дублируем ссылки.
MODULES["ocr_cyrillic"].sources["linux"] = MODULES["ocr_cyrillic"].sources["windows"]
MODULES["ocr_cyrillic"].sources["macos"] = MODULES["ocr_cyrillic"].sources["windows"]

# ------------------------------------------------------------------ задача ---

@dataclass
class DownloadTask:
    """Прогресс одной установки. Экземпляр безопасно читать из GUI-потока."""
    key: str
    state: str = "queued"        # queued -> downloading -> extracting -> done | error
    percent: Optional[float] = None   # 0..100 (None = размер неизвестен)
    message: str = "В очереди"
    error: str = ""
    _event: threading.Event = field(default_factory=threading.Event, repr=False)

    def wait(self, timeout: Optional[float] = None) -> bool:
        """Блокирует поток до завершения установки (удобно для CLI/тестов)."""
        return self._event.wait(timeout)

    @property
    def done(self) -> bool:
        return self._event.is_set()

    @property
    def ok(self) -> bool:
        return self.state == "done"


# ------------------------------------------------------------ менеджер модулей

class EngineManager:
    """Проверка, докачка и установка внешних движков и моделей."""

    def __init__(self) -> None:
        config.BIN_DIR.mkdir(parents=True, exist_ok=True)
        config.MODELS_DIR.mkdir(parents=True, exist_ok=True)
        self._tasks: Dict[str, DownloadTask] = {}
        self._locks: Dict[str, threading.Lock] = {}
        self._lock_guard = threading.Lock()
        self._version_cache: Dict[str, Optional[str]] = {}

    # ---------------------------------------------------------- проверки ----

    def spec(self, key: str) -> ModuleSpec:
        if key not in MODULES:
            raise KeyError(f"Неизвестный модуль: {key}. "
                           f"Доступны: {', '.join(MODULES)}")
        return MODULES[key]

    def binary_path(self, key: str) -> Optional[Path]:
        """Путь к главному бинарнику модуля в ./bin (если установлен)."""
        names = self.spec(key).bin_files.get(PLATFORM, [])
        if not names:
            return None
        path = config.BIN_DIR / names[0]
        return path if path.is_file() else None

    def model_path(self, name: str) -> Optional[Path]:
        """Путь к файлу модели в ./models (если скачан и не пуст)."""
        path = config.MODELS_DIR / name
        return path if path.is_file() and path.stat().st_size > 0 else None

    def is_ready(self, key: str) -> bool:
        spec = self.spec(key)
        if spec.bin_files.get(PLATFORM):
            return self.binary_path(key) is not None
        if spec.model_files:
            return all(self.model_path(name) for name in spec.model_files)
        return False

    def missing_files(self, key: str) -> List[str]:
        """Список недостающих файлов модуля (для статуса в интерфейсе)."""
        spec = self.spec(key)
        missing: List[str] = []
        if spec.bin_files.get(PLATFORM):
            for name in spec.bin_files[PLATFORM]:
                if not (config.BIN_DIR / name).is_file():
                    missing.append(name)
        for name in spec.model_files:
            if not self.model_path(name):
                missing.append(name)
        return missing

    def status(self) -> Dict[str, dict]:
        """Полный статус всех модулей — для плитки «Модули» и тестов."""
        result: Dict[str, dict] = {}
        for key, spec in MODULES.items():
            ready = self.is_ready(key)
            size_mb: Optional[float] = None
            if ready:
                paths: List[Path] = []
                for name in spec.bin_files.get(PLATFORM, []):
                    p = config.BIN_DIR / name
                    if p.is_file():
                        paths.append(p)
                for name in spec.model_files:
                    p = config.MODELS_DIR / name
                    if p.is_file():
                        paths.append(p)
                size_mb = round(sum(p.stat().st_size for p in paths) / 1e6, 1)
            result[key] = {
                "key": key,
                "title": spec.title,
                "ready": ready,
                "missing_files": self.missing_files(key),
                "size_mb": size_mb,
                "version": self.probe_version(key) if ready else None,
                "platform_supported": bool(spec.sources_for(PLATFORM)),
                "path": str(self.binary_path(key) or self.model_path(
                    spec.model_files[0]) or "") if ready else "",
            }
        return result

    def describe_missing(self, key: str) -> dict:
        """
        Данные для модального окна установки модуля (Спринт 3 показывает
        его, когда операция требует недостающий модуль).
        """
        spec = self.spec(key)
        return {
            "module": key,
            "title": spec.title,
            "message": (f"{spec.purpose} (≈{spec.approx_size_mb:g} МБ). "
                        "Скачать автоматически?"),
            "approx_size_mb": spec.approx_size_mb,
            "platform_supported": bool(spec.sources_for(PLATFORM)),
        }

    # ---------------------------------------------------------- установка ---

    def ensure(self, key: str, progress_cb: Optional[ProgressCb] = None,
               wait: bool = False, force: bool = False) -> DownloadTask:
        """
        Гарантирует наличие модуля: при отсутствии запускает асинхронную
        установку в фоновом потоке и немедленно возвращает DownloadTask.
        Прогресс (в процентах) доставляется через progress_cb(task).

        wait=True — блокировать поток до конца (используется CLI и тестами;
        GUI вызывает без wait и продолжает показывать прогресс).
        """
        with self._lock_guard:
            running = self._tasks.get(key)
            if running and not running.done:
                return running                      # установка уже идёт
            task = DownloadTask(key=key)
            self._tasks[key] = task
            if key not in self._locks:
                self._locks[key] = threading.Lock()

        if self.is_ready(key) and not force:
            self._finish(task, "done", 100.0, "Уже установлен", progress_cb)
            return task

        thread = threading.Thread(
            target=self._worker, args=(task, progress_cb),
            name=f"ensure-{key}", daemon=True,
        )
        thread.start()
        if wait:
            task.wait()
        return task

    def _finish(self, task: DownloadTask, state: str, percent: Optional[float],
                message: str, progress_cb: Optional[ProgressCb],
                error: str = "") -> None:
        task.state = state
        task.percent = percent
        task.message = message
        task.error = error
        if progress_cb:
            try:
                progress_cb(task)
            except Exception:                       # колбэк GUI не должен ронять воркер
                log.exception("Ошибка в progress_cb")
        task._event.set()

    def _worker(self, task: DownloadTask, progress_cb: Optional[ProgressCb]) -> None:
        spec = self.spec(task.key)
        tmp_root: Optional[Path] = None
        try:
            steps = spec.sources_for(PLATFORM)
            if not steps:
                raise RuntimeError(
                    f"Для платформы {PLATFORM} автозагрузка «{spec.title}» не настроена. "
                    f"Установите модуль вручную (например, brew install {task.key}) "
                    "и перезапустите проверку."
                )

            tmp_root = Path(tempfile.mkdtemp(prefix=f"fa_{task.key}_",
                                             dir=config.BASE_DIR))
            downloaded: List[Path] = []
            for idx, step in enumerate(steps):
                dest = tmp_root / str(step["save_as"])
                self._download_mirrors(step, dest, task, idx, len(steps),
                                       progress_cb)
                downloaded.append(dest)

            task.state = "extracting"
            task.message = "Распаковка и установка..."
            task.percent = None
            if progress_cb:
                progress_cb(task)

            for step, src in zip(steps, downloaded):
                if step["kind"] == "archive":
                    self._install_archive(src, spec)
                else:
                    target = config.MODELS_DIR / str(step["save_as"])
                    shutil.move(str(src), str(target))

            if not self.is_ready(task.key):
                missing = ", ".join(self.missing_files(task.key))
                raise RuntimeError(f"После установки отсутствуют файлы: {missing}")

            self._version_cache.pop(task.key, None)
            self._finish(task, "done", 100.0, "Модуль установлен", progress_cb)

        except Exception as exc:
            log.exception("Установка модуля %s не удалась", task.key)
            self._finish(task, "error", None, "Ошибка установки", progress_cb,
                         error=str(exc))
        finally:
            if tmp_root and tmp_root.exists():
                shutil.rmtree(tmp_root, ignore_errors=True)

    # ----------------------------------------------------------- загрузка ---

    def _download_mirrors(self, step: SourceStep, dest: Path, task: DownloadTask,
                          step_idx: int, total_steps: int,
                          progress_cb: Optional[ProgressCb]) -> None:
        task.state = "downloading"
        mirrors = list(step["mirrors"])
        last_error: Optional[Exception] = None
        for url in mirrors:
            try:
                self._download(url, dest, task, step_idx, total_steps,
                               progress_cb)
                return
            except Exception as exc:
                last_error = exc
                log.warning("Зеркало недоступно (%s): %s", url, exc)
        raise RuntimeError(f"Не удалось скачать {step['save_as']}: {last_error}")

    def _download(self, url: str, dest: Path, task: DownloadTask,
                  step_idx: int, total_steps: int,
                  progress_cb: Optional[ProgressCb]) -> None:
        """Скачивание потоком с расчётом процентов (по Content-Length)."""
        request = urllib.request.Request(url, headers={"User-Agent": config.USER_AGENT})
        started = time.monotonic()
        last_report = 0.0
        with urllib.request.urlopen(request, timeout=config.DOWNLOAD_TIMEOUT) as resp:
            total = int(resp.headers.get("Content-Length") or 0)
            received = 0
            with open(dest, "wb") as out:
                while True:
                    chunk = resp.read(config.CHUNK_SIZE)
                    if not chunk:
                        break
                    out.write(chunk)
                    received += len(chunk)
                    # прогресс всей установки: доли ступеней + доля текущей
                    if total:
                        task.percent = (step_idx + received / total) / total_steps * 100
                    else:
                        task.percent = None
                    task.message = (
                        f"Скачивание {step_idx + 1}/{total_steps}: "
                        f"{received / 1e6:.1f}"
                        + (f"/{total / 1e6:.1f} МБ" if total else " МБ")
                    )
                    now = time.monotonic()
                    if progress_cb and now - last_report > 0.1:
                        last_report = now
                        progress_cb(task)
        log.info("Загружено %s (%.1f МБ за %.1f с)", url,
                 dest.stat().st_size / 1e6, time.monotonic() - started)

    # ---------------------------------------------------------- распаковка --

    def _install_archive(self, archive: Path, spec: ModuleSpec) -> None:
        """Распаковка архива и перенос бинарников в ./bin (chmod +x на POSIX)."""
        unpack_dir = archive.parent / "unpacked"
        unpack_dir.mkdir(exist_ok=True)

        if zipfile.is_zipfile(archive):
            with zipfile.ZipFile(archive) as zf:
                for member in zf.infolist():
                    if member.filename.startswith("/") or ".." in Path(
                            member.filename).parts:
                        raise RuntimeError(
                            f"Подозрительный путь в архиве: {member.filename}")
                zf.extractall(unpack_dir)
        elif tarfile.is_tarfile(archive):
            with tarfile.open(archive, "r:*") as tf:
                for member in tf.getmembers():
                    if member.name.startswith("/") or ".." in Path(
                            member.name).parts:
                        raise RuntimeError(f"Подозрительный путь в архиве: {member.name}")
                tf.extractall(unpack_dir)          # пути проверены выше
        else:
            raise RuntimeError(f"Неизвестный формат архива: {archive.name}")

        expected = spec.bin_files.get(PLATFORM, [])
        found_any = False
        for name in expected:
            matches = [p for p in unpack_dir.rglob(name) if p.is_file()]
            if not matches:
                log.warning("В архиве %s не найден файл %s", archive.name, name)
                continue
            target = config.BIN_DIR / name
            target.unlink(missing_ok=True)          # Windows: перезапись старой версии
            shutil.copy2(matches[0], target)
            if PLATFORM != "windows":
                target.chmod(0o755)
            found_any = True
        if not found_any:
            raise RuntimeError(
                f"В архиве не найдено ни одного из файлов: {', '.join(expected)}")

    # ------------------------------------------------------------ версия ----

    def probe_version(self, key: str, timeout: float = 15.0) -> Optional[str]:
        """Первая строка вывода `ffmpeg -version` / `pandoc --version` / `typst --version`."""
        path = self.binary_path(key)
        if not path:
            return None
        if key in self._version_cache:
            return self._version_cache[key]
        flag = "--version" if key in {"pandoc", "typst"} else "-version"
        try:
            proc = subprocess.run([str(path), flag], capture_output=True,
                                  text=True, timeout=timeout,
                                  creationflags=CREATE_NO_WINDOW)
            version = (proc.stdout or proc.stderr).strip().splitlines()
            version = version[0] if version else None
            # Строка версии попадает в менеджер модулей. У FFmpeg первая строка
            # длинная: «ffmpeg version … Copyright (c) …» — отрезаем хвост с
            # копирайтом и ограничиваем длину, чтобы статус помещался в строку
            # модуля (0.3.0: длинная версия FFmpeg распирала менеджер).
            if version:
                version = version.split("Copyright")[0].rstrip(" ·-,(")
                if len(version) > 64:
                    version = version[:63].rstrip() + "…"
        except Exception as exc:
            log.warning("Не удалось определить версию %s: %s", key, exc)
            version = None
        self._version_cache[key] = version
        return version


# Синглтон: GUI (Спринт 3) и ядро пользуются одним экземпляром.
engine_manager = EngineManager()

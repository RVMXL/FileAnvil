# -*- coding: utf-8 -*-
"""
cliRunner — обертка над CLI скачанных движков FFmpeg и Pandoc (Спринт 2).

Запускает портативные бинарники из ./bin (докачанные engineManager'ом),
парсит их вывод в задачу прогресса CliTask и доставляет её в интерфейс
через колбэк progress_cb(task) — тот же контракт, что и у докачки модулей
в engineManager (DownloadTask). GUI (Спринт 3) может показывать и то,
 и другое одной и той же полосой прогресса.

Как парсится прогресс:
* FFmpeg — запуск с `-progress pipe:1 -nostats`: на stdout приходят пары
  key=value (out_time, speed, frame, total_size). Проценты считаются как
  out_time / длительность источника (длительность даёт ffprobe, см.
  probe_media()). Нюанс: out_time_ms у FFmpeg на самом деле микросекунды,
  поэтому приоритет отдается out_time_us, затем out_time_ms, затем строке
  out_time=HH:MM:SS.ffff.
* Pandoc — протокола прогресса у CLI нет, поэтому задача идёт «без
  процентов» (percent=None: интерфейс показывает бесконечный индикатор),
  с сообщениями стадий, таймером и сбором предупреждений из stderr.
* Отмена — cancel_event (threading.Event): процесс получает terminate(),
  задача помечается state="canceled" и выбрасывается CliError.
* Ошибки — CliError с кодом выхода и хвостом stderr (последние строки),
  чтобы сообщение об ошибке было понятно без вскрытия логов.

Высокоуровневые операции (ТЗ: «запуск скачанных FFmpeg и Pandoc»):
* convert_media()      — видео/аудио: mp4/mkv/webm/gif, mp3/m4a/wav/ogg/flac;
* convert_document()   — документы через Pandoc: docx/html/md/epub/txt/rtf/odt
                          + tex/rst/mediawiki (0.3.0) и pdf через движок typst;
* trim_media()         — обрезка видео/аудио по времени (0.3.0);
* normalize_volume()   — нормализация громкости loudnorm (0.3.0);
* extract_frames()     — кадр по метке времени или серия кадров (0.3.0);
* make_slideshow()     — слайд-шоу из картинок с музыкой (0.3.0).
Все проверяют наличие движка и при отсутствии выбрасывают NeedsModuleError
с готовым текстом для модального окна — сценарий «показать окно → докачать
→ продолжить обработку» полностью совпадает с OCR из Спринта 1.
"""
from __future__ import annotations

import json
import logging
import os
import re
import subprocess
import tempfile
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Dict, List, Optional, Sequence, Union

from . import config
from .core.coreConverter import NeedsModuleError, _raise_needs_module
from .engineManager import CREATE_NO_WINDOW, engine_manager

log = logging.getLogger("cliRunner")

PathLike = Union[str, Path]
ProgressCb = Callable[["CliTask"], None]

# ------------------------------------------------------------------- задача --

CANCEL_POLL_SEC = 0.05        # период опроса cancel_event для процессов без stdout-прогресса
REPORT_EVERY_SEC = 0.1        # троттлинг колбэка прогресса (как в engineManager)
STDERR_TAIL_LINES = 8         # сколько последних строк stderr уходит в CliError


class CliError(RuntimeError):
    """Аварийное завершение внешнего CLI-движка (FFmpeg/Pandoc)."""

    def __init__(self, message: str, exit_code: Optional[int] = None,
                 stderr_tail: str = ""):
        super().__init__(message)
        self.message = message
        self.exit_code = exit_code          # None — процесс убит отменой
        self.stderr_tail = stderr_tail


@dataclass
class CliTask:
    """
    Прогресс одной CLI-операции. Экземпляр безопасно читать из GUI-потока:
    воркер обновляет поля, затем вызывает progress_cb(task) (колбэк,
    как и в engineManager, вызывается из фонового потока).
    """
    key: str                       # "ffmpeg" | "pandoc"
    state: str = "running"         # running -> done | error | canceled
    percent: Optional[float] = None   # 0..100; None — прогресс неизвестен (спиннер)
    message: str = "Запуск..."
    speed: str = ""                # только FFmpeg: "2.4x"
    error: str = ""
    seconds: float = 0.0           # фактическое время выполнения
    cancel_event: threading.Event = field(default_factory=threading.Event, repr=False)
    _event: threading.Event = field(default_factory=threading.Event, repr=False)

    def wait(self, timeout: Optional[float] = None) -> bool:
        return self._event.wait(timeout)

    @property
    def done(self) -> bool:
        return self._event.is_set()

    @property
    def ok(self) -> bool:
        return self.state == "done"

    def cancel(self) -> None:
        """Просит остановить операцию — воркер увидит флаг и убьёт процесс."""
        self.cancel_event.set()

    def _finish(self, state: str, message: str, percent: Optional[float],
                error: str = "") -> None:
        self.state = state
        self.message = message
        if percent is not None:
            self.percent = percent
        self.error = error
        self._event.set()


# ----------------------------------------------------------------- бинарники --

def binary(key: str) -> Path:
    """
    Путь к бинарнику движка из ./bin. Считается, что наличие модуля уже
    проверено вызывающим кодом (NeedsModuleError поднимается там) — если
    файл исчез между проверкой и запуском, честно сообщаем CliError.
    """
    path = engine_manager.binary_path(key)
    if path is None:
        raise CliError(
            f"Бинарник «{key}» не найден в {config.BIN_DIR}. "
            f"Установите модуль: python main.py ensure {key}")
    return path


def _report(task: CliTask, progress_cb: Optional[ProgressCb]) -> None:
    if progress_cb:
        try:
            progress_cb(task)
        except Exception:                     # колбэк GUI не должен ронять воркер
            log.exception("Ошибка в progress_cb")


# --------------------------------------------------------------- ffprobe ----

def probe_media(src: PathLike, timeout: float = 20.0) -> Dict[str, object]:
    """
    Информация о медиафайле через ffprobe (JSON): длительность, кодеки,
    размеры. Используется для процентов FFmpeg и для контекстной
    маршрутизации интерфейса (Спринт 3). При отсутствии ffprobe —
    NeedsModuleError для модального окна установки FFmpeg.
    """
    if not engine_manager.is_ready("ffmpeg"):
        _raise_needs_module("ffmpeg")
    probe = engine_manager.binary_path("ffmpeg")          # ffmpeg рядом с ffprobe
    ffprobe = probe.with_name(probe.name.replace("ffmpeg", "ffprobe"))
    if not ffprobe.is_file():
        raise CliError(f"ffprobe не найден рядом с ffmpeg: {ffprobe}")
    cmd = [str(ffprobe), "-v", "error", "-print_format", "json",
           "-show_format", "-show_streams", str(src)]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True,
                              timeout=timeout,
                              creationflags=CREATE_NO_WINDOW)
    except subprocess.TimeoutExpired as exc:
        raise CliError(f"ffprobe не ответил за {timeout:g} с") from exc
    if proc.returncode != 0:
        tail = (proc.stderr or "").strip().splitlines()[-STDERR_TAIL_LINES:]
        raise CliError("ffprobe не смог прочитать файл: " + " / ".join(tail),
                       exit_code=proc.returncode, stderr_tail="\n".join(tail))
    try:
        data = json.loads(proc.stdout or "{}")
    except json.JSONDecodeError as exc:
        raise CliError("ffprobe вернул не-JSON вывод") from exc

    result: Dict[str, object] = {"duration_sec": None, "size_mb": None,
                                 "video": None, "audio": None}
    fmt = data.get("format") or {}
    try:
        result["duration_sec"] = round(float(fmt.get("duration")), 2)
    except (TypeError, ValueError):
        pass
    try:
        result["size_mb"] = round(int(fmt.get("size")) / 1e6, 2)
    except (TypeError, ValueError):
        pass
    for stream in data.get("streams") or []:
        kind = stream.get("codec_type")
        if kind == "video" and result["video"] is None:
            result["video"] = {"codec": stream.get("codec_name"),
                               "width": stream.get("width"),
                               "height": stream.get("height")}
        elif kind == "audio" and result["audio"] is None:
            result["audio"] = {"codec": stream.get("codec_name"),
                               "sample_rate": stream.get("sample_rate")}
    return result


def probe_media_duration(src: PathLike) -> Optional[float]:
    """Длительность источника в секундах; None — поток без длительности."""
    return probe_media(src).get("duration_sec")


# ------------------------------------------------------------ парсер времени --

def _parse_out_time(value: str) -> Optional[float]:
    """'00:00:04.000000' -> 4.0"""
    try:
        hh, mm, ss = value.split(":")
        return int(hh) * 3600 + int(mm) * 60 + float(ss)
    except (ValueError, AttributeError):
        return None


# --------------------------------------------------------------- FFmpeg -----

def run_ffmpeg(args: Sequence[str], duration: Optional[float] = None,
               progress_cb: Optional[ProgressCb] = None,
               cancel_event: Optional[threading.Event] = None) -> CliTask:
    """
    Низкоуровневый запуск FFmpeg. args — аргументы ПОСЛЕ -i и до
    выходного файла не включительно: run_ffmpeg(["-vn", "-c:a", "libmp3lame"], ...)
    — команда собирается здесь: глобальные опции + -progress pipe:1.
    duration — длительность источника для расчёта процентов (probe_media_duration).
    """
    started = time.monotonic()
    task = CliTask(key="ffmpeg")
    cancel = cancel_event or task.cancel_event
    task.message = "Запуск FFmpeg..."
    _report(task, progress_cb)

    ffmpeg = binary("ffmpeg")
    cmd = [str(ffmpeg), "-hide_banner", "-loglevel", "error", "-nostdin",
           "-y", "-progress", "pipe:1", "-nostats", *args]
    log.info("FFmpeg: %s", " ".join(cmd))
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                            text=True, encoding="utf-8", errors="replace",
                            cwd=str(config.BASE_DIR),
                            creationflags=CREATE_NO_WINDOW)

    stderr_lines: List[str] = []

    # Простой и надёжный слив stderr в фоне (без deadlock двух PIPE).
    def _drain() -> None:
        assert proc.stderr is not None
        for raw in proc.stderr:
            if raw.strip():
                stderr_lines.append(raw.rstrip())

    drain = threading.Thread(target=_drain, name="ffmpeg-stderr", daemon=True)
    drain.start()
    assert proc.stdout is not None

    out_time: Optional[float] = None
    last_report = 0.0
    canceled = False

    try:
        for raw in proc.stdout:
            if cancel.is_set():
                canceled = True
                break
            raw = raw.strip()
            if not raw or "=" not in raw:
                continue
            key, _, value = raw.partition("=")
            if key == "out_time_us":
                try:
                    out_time = int(value) / 1e6
                except ValueError:
                    pass
            elif key == "out_time_ms":
                # Внимание: у FFmpeg out_time_ms исторически тоже микросекунды.
                if out_time is None:
                    try:
                        out_time = int(value) / 1e6
                    except ValueError:
                        pass
            elif key == "out_time" and out_time is None:
                out_time = _parse_out_time(value)
            elif key == "speed":
                task.speed = value
            elif key == "progress":
                # Финальный блок приходит и у сверхбыстых задач, у которых
                # периодические статы (по умолчанию раз в 0.5 с) не успели
                # выйти ни разу — без этого процента не будет вообще.
                if value == "end":
                    if duration is not None:
                        out_time = duration
                    task.percent = 100.0

            task.message = "Конвертация FFmpeg..."
            if duration and out_time is not None:
                task.percent = max(0.0, min(100.0, out_time / duration * 100))
            now = time.monotonic()
            if now - last_report >= REPORT_EVERY_SEC:
                last_report = now
                _report(task, progress_cb)
    finally:
        if canceled:
            proc.terminate()
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait(timeout=5)
        else:
            # stdout закрыт — ffmpeg почти завершён; дожидаемся кода выхода,
            # иначе proc.returncode остаётся None
            try:
                proc.wait(timeout=60)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait(timeout=5)
        drain.join(timeout=5)

    elapsed = round(time.monotonic() - started, 1)
    task.seconds = elapsed

    if canceled:
        task._finish("canceled", "Отменено пользователем", None)
        raise CliError("Операция отменена пользователем")

    returncode = proc.returncode
    if returncode != 0:
        tail = "\n".join(stderr_lines[-STDERR_TAIL_LINES:]) or "(stderr пуст)"
        task._finish("error", "Ошибка FFmpeg", None, error=tail)
        raise CliError(f"FFmpeg завершился с кодом {returncode}: {tail}",
                       exit_code=returncode, stderr_tail=tail)

    task._finish("done", f"Готово за {elapsed:g} с", 100.0)
    _report(task, progress_cb)
    return task


# --------------------------------------------------------------- Pandoc -----

def run_pandoc(args: Sequence[str], progress_cb: Optional[ProgressCb] = None,
               cancel_event: Optional[threading.Event] = None) -> CliTask:
    """
    Низкоуровневый запуск Pandoc. Протокола прогресса у Pandoc нет —
    задача идёт без процентов (percent=None), со стадиями и таймером.
    """
    started = time.monotonic()
    task = CliTask(key="pandoc")
    cancel = cancel_event or task.cancel_event
    task.message = "Запуск Pandoc..."
    _report(task, progress_cb)

    pandoc = binary("pandoc")
    cmd = [str(pandoc), *args]
    log.info("Pandoc: %s", " ".join(cmd))
    proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL,
                            stderr=subprocess.PIPE, text=True,
                            encoding="utf-8", errors="replace",
                            cwd=str(config.BASE_DIR), env=_engine_env(),
                            creationflags=CREATE_NO_WINDOW)

    stderr_lines: List[str] = []

    def _drain() -> None:
        assert proc.stderr is not None
        for raw in proc.stderr:
            if raw.strip():
                stderr_lines.append(raw.rstrip())

    drain = threading.Thread(target=_drain, name="pandoc-stderr", daemon=True)
    drain.start()

    stage_reported = 0.0
    while proc.poll() is None:
        if cancel.is_set():
            proc.terminate()
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.kill()
            break
        elapsed = time.monotonic() - started
        if elapsed - stage_reported >= 1.0:
            stage_reported = elapsed
            task.message = f"Конвертация документа... {elapsed:.0f} с"
            _report(task, progress_cb)
        time.sleep(CANCEL_POLL_SEC)

    drain.join(timeout=5)
    elapsed = round(time.monotonic() - started, 1)
    task.seconds = elapsed

    if cancel.is_set():
        task._finish("canceled", "Отменено пользователем", None)
        raise CliError("Операция отменена пользователем")

    returncode = proc.returncode
    if returncode != 0:
        tail = "\n".join(stderr_lines[-STDERR_TAIL_LINES:]) or "(stderr пуст)"
        task._finish("error", "Ошибка Pandoc", None, error=tail)
        raise CliError(f"Pandoc завершился с кодом {returncode}: {tail}",
                       exit_code=returncode, stderr_tail=tail)

    warnings = [ln for ln in stderr_lines if ln.strip()]
    task._finish("done", f"Готово за {elapsed:g} с", 100.0)
    _report(task, progress_cb)
    if warnings:
        log.info("Pandoc предупреждения:\n%s", "\n".join(warnings))
    return task


# ======================================================= ВИДЕО / АУДИО ======

MEDIA_AUDIO = {"mp3", "m4a", "wav", "ogg", "flac"}
MEDIA_VIDEO = {"mp4", "mkv", "webm", "gif"}
MEDIA_TARGETS = MEDIA_AUDIO | MEDIA_VIDEO


def _clamp_quality(quality: int) -> int:
    return max(1, min(10, int(quality)))


def _encode_args(target: str, quality: int, fps: int,
                 width: int) -> List[str]:
    """
    Аргументы кодирования FFmpeg по целевому формату (без входа и выхода):
    их используют и конвертер, и операции над видео/аудио Спринта 5.
    """
    q = _clamp_quality(quality)
    args: List[str] = []

    if target == "mp3":
        # -q:a у libmp3lame: 0 — лучшее, 9 — худшее; шкала качества 1..10
        args += ["-vn", "-c:a", "libmp3lame", "-q:a", str(10 - q)]
    elif target == "m4a":
        bitrate = 96 + (q - 1) * 24                       # 96..312 кбит/с
        args += ["-vn", "-c:a", "aac", "-b:a", f"{bitrate}k"]
    elif target == "wav":
        args += ["-vn", "-c:a", "pcm_s16le"]
    elif target == "ogg":
        args += ["-vn", "-c:a", "libvorbis", "-q:a", str(q)]
    elif target == "flac":
        args += ["-vn", "-c:a", "flac"]
    elif target in {"mp4", "mkv"}:
        crf = max(14, min(35, 35 - (q - 1) * 2))          # q10 -> 15, q1 -> 33
        args += ["-c:v", "libx264", "-crf", str(crf), "-preset", "veryfast",
                 "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k",
                 "-movflags", "+faststart"]
        if width:
            args += ["-vf", f"scale={width}:-2"]
    elif target == "webm":
        crf = int(max(15, min(40, 43 - (q - 1) * 2.5)))   # VP9 CRF 15..40
        args += ["-c:v", "libvpx-vp9", "-crf", str(crf), "-b:v", "0",
                 "-row-mt", "1", "-c:a", "libopus", "-b:a", "128k"]
        if width:
            args += ["-vf", f"scale={width}:-2"]
    elif target == "gif":
        # Палитра (palettegen/paletteuse) в один проход — заметно чище и легче
        args += ["-vf", (f"fps={fps},scale={width}:-1:flags=lanczos,"
                         "split[s0][s1];[s0]palettegen[p];[s1][p]paletteuse"),
                 "-loop", "0"]
    else:                                                 # pragma: no cover
        raise ValueError(f"Неизвестный целевой формат: {target}")
    return args


def _media_args(src: Path, dst: Path, target: str, quality: int,
                fps: int, width: int) -> List[str]:
    """Аргументы FFmpeg между -i и выходным файлом, по целевому формату."""
    return ["-i", str(src), *_encode_args(target, quality, fps, width),
            str(dst)]


def convert_media(src: PathLike, target: str = "mp3",
                  out_path: Optional[PathLike] = None,
                  out_dir: Optional[PathLike] = None,
                  quality: int = 7, fps: int = 12, width: int = 480,
                  progress_cb: Optional[ProgressCb] = None,
                  cancel_event: Optional[threading.Event] = None,
                  ) -> Dict[str, object]:
    """
    Конвертация видео/аудио через докачанный FFmpeg (плитка
    «Конвертер видео/аудио» интерфейса).

    target  — mp4/mkv/webm/gif (видео), mp3/m4a/wav/ogg/flac (аудио);
              аудио из видео извлекается автоматически (-vn);
    quality — 1..10 (10 = лучшее); отображается в CRF/-q:a/-b:a кодека;
    fps     — частота кадров GIF;
    width   — ширина GIF/видео при ресайзе (0 = как есть).

    При отсутствии FFmpeg — NeedsModuleError (текст для модального окна);
    при отмене cancel_event() — CliError, задача в состоянии "canceled".
    Возвращает {'path', 'in_mb', 'out_mb', 'seconds', 'duration_sec', 'target'}.
    """
    target = str(target).lower().strip(".")
    if target not in MEDIA_TARGETS:
        raise ValueError(f"Целевой формат {target} не поддерживается. "
                         f"Доступны: {', '.join(sorted(MEDIA_TARGETS))}")
    src_path = Path(src)
    if not src_path.is_file():
        raise FileNotFoundError(f"Файл не найден: {src_path}")
    if not engine_manager.is_ready("ffmpeg"):
        _raise_needs_module("ffmpeg")

    out = Path(out_path) if out_path else (
        (Path(out_dir) / src_path.name) if out_dir else src_path).with_suffix(f".{target}")
    out.parent.mkdir(parents=True, exist_ok=True)

    duration: Optional[float] = None
    try:
        duration = probe_media_duration(src_path)
    except CliError as exc:
        log.warning("Не удалось определить длительность: %s — прогресс без процентов", exc)

    started = time.monotonic()
    args = _media_args(src_path, out, target, quality, fps, width)
    run_ffmpeg(args, duration=duration, progress_cb=progress_cb,
               cancel_event=cancel_event)

    in_mb = src_path.stat().st_size / 1e6
    out_mb = out.stat().st_size / 1e6
    seconds = round(time.monotonic() - started, 1)
    log.info("Медиа %s -> %s: %.1f МБ -> %.1f МБ, %.1f с",
             src_path.name, target, in_mb, out_mb, seconds)
    return {"path": str(out), "in_mb": round(in_mb, 2), "out_mb": round(out_mb, 2),
            "seconds": seconds, "duration_sec": duration, "target": target}


# ------------------------------------------- операции над видео/аудио -------
# Спринт 5 (0.3.0): четыре группы операций, которые ждут от «GUI для FFmpeg»:
# обрезка по времени, нормализация громкости, кадры и слайд-шоу.

LOUDNORM_FILTER = "loudnorm=I=-16:TP=-1.5:LRA=11"   # EBU R128: -16 LUFS, пик -1.5 dBTP


def _container_for(src: Path) -> str:
    """
    Целевой контейнер операции: сохраняем формат источника, если он входит
    в целевые форматы конвертера; экзотические контейнеры (avi, mov, wmv,
    ts, m4v) перекодируем в mp4, аудиокодеки без контейнера (aac, opus,
    wma) — в mp3.
    """
    ext = src.suffix.lower().lstrip(".")
    if ext in MEDIA_TARGETS:
        return ext
    if ext in {"aac", "opus", "wma"}:
        return "mp3"
    return "mp4"


def _parse_time(value) -> float:
    """Время в секундах: 90, 90.5, '1:30' или '00:01:30'."""
    text = str(value).strip()
    if not text:
        raise ValueError("Не указано время")
    if ":" in text:
        parts = text.split(":")
        try:
            seconds = 0.0
            for part in parts:
                seconds = seconds * 60 + float(part.replace(",", "."))
            return seconds
        except ValueError as exc:
            raise ValueError(f"Не удалось разобрать время «{value}»") from exc
    try:
        return float(text.replace(",", "."))
    except ValueError as exc:
        raise ValueError(f"Не удалось разобрать время «{value}»") from exc


def trim_media(src: PathLike, out_path: Optional[PathLike] = None,
               out_dir: Optional[PathLike] = None,
               start: float = 0.0, end: Optional[float] = None,
               quality: int = 7,
               progress_cb: Optional[ProgressCb] = None,
               cancel_event: Optional[threading.Event] = None,
               ) -> Dict[str, object]:
    """
    Обрезка видео/аудио по времени: start и end — секунды или 'HH:MM:SS'.
    Контейнер сохраняется (mp4 -> mp4); точный рез делается декодированием
    (-ss после -i), encode-параметры те же, что у конвертера форматов.
    Возвращает {'path', 'in_mb', 'out_mb', 'seconds', 'target', 'duration_sec'}.
    """
    src_path = Path(src)
    if not src_path.is_file():
        raise FileNotFoundError(f"Файл не найден: {src_path}")
    if not engine_manager.is_ready("ffmpeg"):
        _raise_needs_module("ffmpeg")
    start_sec = _parse_time(start)
    if start_sec < 0:
        raise ValueError("Начало не может быть отрицательным")
    end_sec = _parse_time(end) if end not in (None, "") else None
    if end_sec is None:
        raise ValueError("Укажите конец фрагмента")
    if end_sec <= start_sec:
        raise ValueError("Конец фрагмента должен быть позже начала")

    target = _container_for(src_path)
    out = Path(out_path) if out_path else (
        (Path(out_dir) / src_path.name) if out_dir else src_path).with_name(
        f"{src_path.stem}_trimmed.{target}")
    out.parent.mkdir(parents=True, exist_ok=True)

    duration = end_sec - start_sec
    # обрезка не должна менять размер кадра: width=0 — «как есть»
    encode = _encode_args(target, quality, fps=12, width=0)
    args = ["-i", str(src_path), "-ss", f"{start_sec:.3f}",
            "-to", f"{end_sec:.3f}", *encode, str(out)]
    started = time.monotonic()
    run_ffmpeg(args, duration=duration, progress_cb=progress_cb,
               cancel_event=cancel_event)

    in_mb = src_path.stat().st_size / 1e6
    out_mb = out.stat().st_size / 1e6
    seconds = round(time.monotonic() - started, 1)
    log.info("Обрезка %s [%s..%s] -> %s: %.1f с",
             src_path.name, start_sec, end_sec, out.name, duration)
    return {"path": str(out), "in_mb": round(in_mb, 2), "out_mb": round(out_mb, 2),
            "seconds": seconds, "duration_sec": round(duration, 2),
            "target": target}


def normalize_volume(src: PathLike, out_path: Optional[PathLike] = None,
                     out_dir: Optional[PathLike] = None,
                     progress_cb: Optional[ProgressCb] = None,
                     cancel_event: Optional[threading.Event] = None,
                     ) -> Dict[str, object]:
    """
    Нормализация громкости (EBU R128 loudnorm: -16 LUFS). У видео-файлов
    видеопоток копируется без перекодирования, аудио приводится к целевой
    громкости; аудио-файлы перекодируются целиком. GIF пропускается без
    изменений (звука нет). Возвращает {'path', 'in_mb', 'out_mb',
    'seconds', 'target'}.
    """
    src_path = Path(src)
    if not src_path.is_file():
        raise FileNotFoundError(f"Файл не найден: {src_path}")
    if not engine_manager.is_ready("ffmpeg"):
        _raise_needs_module("ffmpeg")

    target = _container_for(src_path)
    out = Path(out_path) if out_path else (
        (Path(out_dir) / src_path.name) if out_dir else src_path).with_name(
        f"{src_path.stem}_normalized.{target}")
    out.parent.mkdir(parents=True, exist_ok=True)

    if target == "gif":                     # анимация без звука — копия как есть
        args = ["-i", str(src_path), "-c", "copy", str(out)]
    elif target == "webm":
        args = ["-i", str(src_path), "-af", LOUDNORM_FILTER,
                "-c:v", "copy", "-c:a", "libopus", "-b:a", "128k", str(out)]
    elif target in {"mp4", "mkv"}:
        args = ["-i", str(src_path), "-af", LOUDNORM_FILTER,
                "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
                "-movflags", "+faststart", str(out)]
    else:                                    # аудио-контейнер
        args = ["-i", str(src_path), "-vn", "-af", LOUDNORM_FILTER,
                *_encode_args(target, 7, fps=12, width=0), str(out)]

    duration: Optional[float] = None
    try:
        duration = probe_media_duration(src_path)
    except CliError as exc:
        log.warning("Не удалось определить длительность: %s", exc)

    started = time.monotonic()
    run_ffmpeg(args, duration=duration, progress_cb=progress_cb,
               cancel_event=cancel_event)
    in_mb = src_path.stat().st_size / 1e6
    out_mb = out.stat().st_size / 1e6
    seconds = round(time.monotonic() - started, 1)
    log.info("Нормализация громкости %s -> %s: %.1f с",
             src_path.name, out.name, seconds)
    return {"path": str(out), "in_mb": round(in_mb, 2), "out_mb": round(out_mb, 2),
            "seconds": seconds, "target": target}


def extract_frames(src: PathLike, out_dir: Optional[PathLike] = None,
                   mode: str = "single", at: float = 0.0, fps: int = 1,
                   fmt: str = "png",
                   progress_cb: Optional[ProgressCb] = None,
                   cancel_event: Optional[threading.Event] = None,
                   ) -> Dict[str, object]:
    """
    Кадры из видео. mode='single' — один кадр по метке времени (быстрый
    seek: -ss перед -i); mode='sequence' — серия кадров с частотой fps.
    fmt — png или jpg. Возвращает {'paths', 'count', 'out_dir', 'fmt'}.
    """
    src_path = Path(src)
    if not src_path.is_file():
        raise FileNotFoundError(f"Файл не найден: {src_path}")
    if not engine_manager.is_ready("ffmpeg"):
        _raise_needs_module("ffmpeg")
    fmt = str(fmt).lower().strip(".")
    if fmt not in {"png", "jpg", "jpeg"}:
        raise ValueError("Кадры сохраняются в png или jpg")
    ext = "jpg" if fmt == "jpeg" else fmt

    out = Path(out_dir) if out_dir else src_path.parent / f"{src_path.stem}_frames"
    out.mkdir(parents=True, exist_ok=True)
    started = time.monotonic()

    if mode == "single":
        at_sec = _parse_time(at if at not in (None, "") else 0.0)
        if at_sec < 0:
            raise ValueError("Метка времени не может быть отрицательной")
        path = out / f"{src_path.stem}_at_{int(at_sec * 1000):06d}ms.{ext}"
        args = ["-ss", f"{at_sec:.3f}", "-i", str(src_path),
                "-frames:v", "1", str(path)]
        run_ffmpeg(args, duration=None, progress_cb=progress_cb,
                   cancel_event=cancel_event)
        created = [path]
    elif mode == "sequence":
        fps = max(1, min(60, int(fps or 1)))
        pattern = out / f"{src_path.stem}_frame_%05d.{ext}"
        args = ["-i", str(src_path), "-vf", f"fps={fps}", str(pattern)]
        run_ffmpeg(args, duration=None, progress_cb=progress_cb,
                   cancel_event=cancel_event)
        created = sorted(p for p in out.iterdir() if p.is_file()
                         and p.stem.startswith(f"{src_path.stem}_frame_"))
        if not created:
            raise CliError("FFmpeg не сохранил ни одного кадра")
    else:
        raise ValueError("mode должен быть 'single' или 'sequence'")

    seconds = round(time.monotonic() - started, 1)
    log.info("Кадры %s: %d шт. (%s) за %.1f с", src_path.name,
             len(created), mode, seconds)
    return {"paths": [str(p) for p in created], "count": len(created),
            "out_dir": str(out), "fmt": ext, "seconds": seconds}


def make_slideshow(sources: Sequence[PathLike], out_path: Optional[PathLike] = None,
                   out_dir: Optional[PathLike] = None,
                   duration: float = 3.0, fps: int = 30, width: int = 1920,
                   audio: Optional[PathLike] = None, quality: int = 7,
                   progress_cb: Optional[ProgressCb] = None,
                   cancel_event: Optional[threading.Event] = None,
                   ) -> Dict[str, object]:
    """
    Слайд-шоу из картинок: каждая показывается duration секунд, кадры
    склеиваются concat-демуксером FFmpeg; при указании audio дорожка
    вшивается в ролик (длина ролика = суммарная длительность картинок;
    звук обрезается, если короче, ролик — если короче звука). Порядок
    слайдов = порядок списка. Возвращает {'path', 'slides', 'seconds',
    'out_mb', 'duration_sec'}.
    """
    paths = [Path(s) for s in sources]
    if len(paths) < 1:
        raise ValueError("Для слайд-шоу нужно минимум одна картинка")
    for p in paths:
        if not p.is_file():
            raise FileNotFoundError(f"Файл не найден: {p}")
    if not engine_manager.is_ready("ffmpeg"):
        _raise_needs_module("ffmpeg")
    duration = max(0.5, min(60.0, float(duration or 3.0)))
    fps = max(1, min(60, int(fps or 30)))
    width = max(256, min(3840, int(width or 1920)))

    first = paths[0]
    out = Path(out_path) if out_path else (
        (Path(out_dir) / first.name) if out_dir else first).with_name(
        f"{first.parent.name or 'slideshow'}.mp4")
    if out.suffix.lower() != ".mp4":
        out = out.with_suffix(".mp4")
    out.parent.mkdir(parents=True, exist_ok=True)

    # concat-файл: список картинок с длительностью; последнюю повторяем
    # без duration (особенность concat-демуксера)
    tmp_dir = Path(tempfile.mkdtemp(prefix="fa_slideshow_"))
    total = duration * len(paths)
    try:
        lines: List[str] = []
        for p in paths:
            safe = str(p.resolve()).replace("'", "'\\''")
            lines.append(f"file '{safe}'")
            lines.append(f"duration {duration:g}")
        safe_last = str(paths[-1].resolve()).replace("'", "'\\''")
        lines.append(f"file '{safe_last}'")
        concat_file = tmp_dir / "slides.txt"
        concat_file.write_text("\n".join(lines) + "\n", encoding="utf-8")

        args = ["-f", "concat", "-safe", "0", "-i", str(concat_file)]
        if audio:
            audio_path = Path(audio)
            if not audio_path.is_file():
                raise FileNotFoundError(f"Аудиофайл не найден: {audio_path}")
            args += ["-i", str(audio_path)]
        crf = max(14, min(35, 35 - (_clamp_quality(quality) - 1) * 2))
        args += ["-vf", f"scale={width}:-2,fps={fps},format=yuv420p",
                 "-c:v", "libx264", "-crf", str(crf), "-preset", "veryfast"]
        if audio:
            args += ["-c:a", "aac", "-b:a", "192k", "-shortest"]
        else:
            args += ["-t", f"{total:.3f}"]
        args += ["-movflags", "+faststart", str(out)]

        started = time.monotonic()
        run_ffmpeg(args, duration=total, progress_cb=progress_cb,
                   cancel_event=cancel_event)
    finally:
        import shutil
        shutil.rmtree(tmp_dir, ignore_errors=True)

    seconds = round(time.monotonic() - started, 1)
    out_mb = out.stat().st_size / 1e6
    log.info("Слайд-шоу: %d слайдов, %.1f с -> %s", len(paths), total, out)
    return {"path": str(out), "slides": len(paths), "duration_sec": round(total, 2),
            "seconds": seconds, "out_mb": round(out_mb, 2)}


# ============================================================ ДОКУМЕНТЫ =====

# Спринт 5 (0.3.0): вход расширен LaTeX (.tex), reStructuredText (.rst) и
# MediaWiki (.wiki/.mediawiki); выход — тем же форматом плюс «pdf»
# (рендер через движок typst, см. convert_document).
# 0.3.3: вход принят и .pdf — Pandoc его не читает, поэтому в
# convert_document есть собственный маршрут (текстовый слой PyMuPDF).
DOC_INPUT_EXTS = {".md", ".markdown", ".docx", ".html", ".htm", ".epub",
                  ".txt", ".odt", ".csv", ".tsv", ".json",
                  ".tex", ".latex", ".rst", ".wiki", ".mediawiki", ".pdf"}
DOC_OUTPUT = {"docx", "html", "md", "epub", "txt", "rtf", "odt",
              "latex", "rst", "mediawiki", "pdf"}


def _engine_env() -> Dict[str, str]:
    """
    Окружение для запуска Pandoc: ./bin добавляется в PATH, чтобы pandoc
    нашел движок typst рядом с собой (typst ставится той же программой).
    """
    env = dict(os.environ)
    bin_dir = str(config.BIN_DIR)
    env["PATH"] = bin_dir + (os.pathsep + env["PATH"] if env.get("PATH") else "")
    return env


def convert_document(src: PathLike, target: str = "docx",
                     out_path: Optional[PathLike] = None,
                     out_dir: Optional[PathLike] = None,
                     progress_cb: Optional[ProgressCb] = None,
                     cancel_event: Optional[threading.Event] = None,
                     ) -> Dict[str, object]:
    """
    Конвертация документов через докачанный Pandoc (вход: md, docx,
    html/htm, epub, txt, odt, csv/tsv/json, tex/latex, rst, wiki/mediawiki;
    выход: docx, html, md, epub, txt, rtf, odt, tex/latex, rst, mediawiki
    и pdf). RTF — только на выход (читателя RTF в Pandoc нет).
    html собирается со --standalone (полная страница со стилями).

    target='pdf' — рендер через движок typst (pandoc --pdf-engine=typst):
    pandoc должен быть установлен, typst докачивается при отсутствии
    (NeedsModuleError для модального окна; ensure() по ключу «typst»).

    При отсутствии Pandoc — NeedsModuleError для модального окна.
    Возвращает {'path', 'in_mb', 'out_mb', 'seconds', 'target'}.

    0.3.3: PDF на входе — собственный маршрут (см. _convert_pdf_document):
    Pandoc не читает PDF, текст берется текстовым слоем PyMuPDF; docx/txt/md
    строятся напрямую (Pandoc не нужен), остальные форматы — Pandoc из
    промежуточного markdown с экранированной разметкой.
    """
    target = str(target).lower().strip(".")
    if target not in DOC_OUTPUT:
        raise ValueError(f"Целевой формат {target} не поддерживается. "
                         f"Доступны: {', '.join(sorted(DOC_OUTPUT))}")
    src_path = Path(src)
    if not src_path.is_file():
        raise FileNotFoundError(f"Файл не найден: {src_path}")
    if src_path.suffix.lower() not in DOC_INPUT_EXTS:
        raise ValueError(f"Pandoc не читает файлы «{src_path.suffix}». "
                         f"Входные форматы: {', '.join(sorted(DOC_INPUT_EXTS))}")

    suffix = "pdf" if target == "pdf" else target
    out = Path(out_path) if out_path else (
        (Path(out_dir) / src_path.name) if out_dir else src_path).with_suffix(f".{suffix}")
    out.parent.mkdir(parents=True, exist_ok=True)

    # 0.3.3: PDF — свой маршрут, Pandoc для docx/txt/md из него не нужен:
    # проверки модулей внутри _convert_pdf_document (по цели).
    if src_path.suffix.lower() == ".pdf":
        return _convert_pdf_document(src_path, target, out,
                                     progress_cb=progress_cb,
                                     cancel_event=cancel_event)

    if not engine_manager.is_ready("pandoc"):
        _raise_needs_module("pandoc")
    if target == "pdf" and not engine_manager.is_ready("typst"):
        _raise_needs_module("typst")

    args = [str(src_path), "-o", str(out)]
    if target == "html":
        args.append("--standalone")
    elif target == "pdf":
        args += ["--pdf-engine", "typst"]

    started = time.monotonic()
    run_pandoc(args, progress_cb=progress_cb, cancel_event=cancel_event)

    in_mb = src_path.stat().st_size / 1e6
    out_mb = out.stat().st_size / 1e6
    seconds = round(time.monotonic() - started, 1)
    log.info("Документ %s -> %s: %.1f МБ -> %.1f МБ, %.1f с",
             src_path.name, suffix, in_mb, out_mb, seconds)
    return {"path": str(out), "in_mb": round(in_mb, 2), "out_mb": round(out_mb, 2),
            "seconds": seconds, "target": suffix}


# ------------------------------------------------- PDF на входе (0.3.3) ----

# Текст PDF полон символов разметки Markdown; чтобы Pandoc не превратил
# «# 3», «- 5» или «*два слова*» из извлечённого текста в заголовки, списки
# и акценты, всё активное экранируется перед промежуточным .md.
_MD_ESCAPE_RE = re.compile(r"([\\`*_{}\[\]()#+\-.!|>~])")


def _md_escape(text: str) -> str:
    return _MD_ESCAPE_RE.sub(r"\\\1", text)


def _pdf_pages_text(src_path: Path) -> List[str]:
    """Текст каждой страницы PDF через встроенный PyMuPDF (текстовый слой)."""
    import fitz                                   # PyMuPDF — ядро Спринта 1

    pages: List[str] = []
    with fitz.open(src_path) as doc:
        for page in doc:
            pages.append(page.get_text("text").strip("\n"))
    return pages


def _convert_pdf_document(src_path: Path, target: str, out: Path,
                          progress_cb: Optional[ProgressCb] = None,
                          cancel_event: Optional[threading.Event] = None,
                          ) -> Dict[str, object]:
    """
    PDF -> документ (0.3.3). Pandoc читать PDF не умеет, поэтому текст
    извлекается встроенным PyMuPDF (текстовый слой; для сканов нужен OCR):

      * docx  — python-docx, построчно, с заголовками страниц (как в OCR);
      * txt/md — прямой вывод текста (Pandoc тоже не нужен);
      * остальные (html, epub, rtf, odt, latex, rst, mediawiki, pdf) —
        Pandoc из промежуточного .md с экранированной разметкой; для цели
        «pdf» требуется движок typst.
    """
    pages = _pdf_pages_text(src_path)
    if not any(p.strip() for p in pages):
        raise CliError("В PDF нет текстового слоя — похоже, это скан. "
                       "Воспользуйтесь OCR («Распознать текст»): он создаст "
                       "docx/txt из отсканированных страниц.")

    started = time.monotonic()
    if target == "docx":
        from docx import Document
        document = Document()
        for index, text in enumerate(pages):
            if len(pages) > 1:
                document.add_heading(f"Страница {index + 1}", level=2)
            for line in text.splitlines():
                document.add_paragraph(line)
        document.save(str(out))
    elif target in {"txt", "md"}:
        out.write_text("\n\n".join(t for t in pages if t.strip()),
                       encoding="utf-8")
    else:
        if not engine_manager.is_ready("pandoc"):
            _raise_needs_module("pandoc")
        if target == "pdf" and not engine_manager.is_ready("typst"):
            _raise_needs_module("typst")
        with tempfile.TemporaryDirectory(prefix="fa_pdf_doc_") as tmp:
            interim = Path(tmp) / (src_path.stem + ".md")
            interim.write_text(
                "\n\n".join(
                    "\n\n".join(_md_escape(line) for line in page.splitlines())
                    for page in pages if page.strip()),
                encoding="utf-8")
            args = [str(interim), "-o", str(out)]
            if target == "html":
                args.append("--standalone")
            elif target == "pdf":
                args += ["--pdf-engine", "typst"]
            run_pandoc(args, progress_cb=progress_cb,
                       cancel_event=cancel_event)

    in_mb = src_path.stat().st_size / 1e6
    out_mb = out.stat().st_size / 1e6
    seconds = round(time.monotonic() - started, 1)
    log.info("Документ %s (PDF) -> %s: %.1f МБ -> %.1f МБ, %.1f с",
             src_path.name, target, in_mb, out_mb, seconds)
    return {"path": str(out), "in_mb": round(in_mb, 2),
            "out_mb": round(out_mb, 2), "seconds": seconds, "target": target}

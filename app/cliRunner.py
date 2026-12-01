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
* convert_document()   — документы через Pandoc: docx/html/md/epub/txt/rtf/odt.
Обе проверяют наличие движка и при отсутствии выбрасывают NeedsModuleError
с готовым текстом для модального окна — сценарий «показать окно → докачать
→ продолжить обработку» полностью совпадает с OCR из Спринта 1.
"""
from __future__ import annotations

import json
import logging
import subprocess
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Dict, List, Optional, Sequence, Union

from . import config
from .core.coreConverter import NeedsModuleError, _raise_needs_module
from .engineManager import engine_manager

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
                              timeout=timeout)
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
                            cwd=str(config.BASE_DIR))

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
                            cwd=str(config.BASE_DIR))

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


def _media_args(src: Path, dst: Path, target: str, quality: int,
                fps: int, width: int) -> List[str]:
    """Аргументы FFmpeg между -i и выходным файлом, по целевому формату."""
    q = _clamp_quality(quality)
    args: List[str] = ["-i", str(src)]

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
    args.append(str(dst))
    return args


def convert_media(src: PathLike, target: str = "mp3",
                  out_path: Optional[PathLike] = None,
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

    out = Path(out_path) if out_path else src_path.with_suffix(f".{target}")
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


# ============================================================ ДОКУМЕНТЫ =====

DOC_INPUT_EXTS = {".md", ".markdown", ".docx", ".html", ".htm", ".epub",
                  ".txt", ".odt", ".csv", ".tsv", ".json"}
DOC_OUTPUT = {"docx", "html", "md", "epub", "txt", "rtf", "odt"}


def convert_document(src: PathLike, target: str = "docx",
                     out_path: Optional[PathLike] = None,
                     progress_cb: Optional[ProgressCb] = None,
                     cancel_event: Optional[threading.Event] = None,
                     ) -> Dict[str, object]:
    """
    Конвертация документов через докачанный Pandoc (вход: md, docx,
    html/htm, epub, txt, odt, csv/tsv/json; выход: docx, html, md, epub,
    txt, rtf, odt). RTF — только на выход (читателя RTF в Pandoc нет).
    html собирается со --standalone (полная страница со стилями).

    При отсутствии Pandoc — NeedsModuleError для модального окна.
    Возвращает {'path', 'in_mb', 'out_mb', 'seconds', 'target'}.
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
    if not engine_manager.is_ready("pandoc"):
        _raise_needs_module("pandoc")

    out = Path(out_path) if out_path else src_path.with_suffix(f".{target}")
    out.parent.mkdir(parents=True, exist_ok=True)

    args = [str(src_path), "-o", str(out)]
    if target == "html":
        args.append("--standalone")

    started = time.monotonic()
    run_pandoc(args, progress_cb=progress_cb, cancel_event=cancel_event)

    in_mb = src_path.stat().st_size / 1e6
    out_mb = out.stat().st_size / 1e6
    seconds = round(time.monotonic() - started, 1)
    log.info("Документ %s -> %s: %.1f МБ -> %.1f МБ, %.1f с",
             src_path.name, target, in_mb, out_mb, seconds)
    return {"path": str(out), "in_mb": round(in_mb, 2), "out_mb": round(out_mb, 2),
            "seconds": seconds, "target": target}

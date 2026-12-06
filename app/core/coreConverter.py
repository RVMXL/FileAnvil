# -*- coding: utf-8 -*-
"""
coreConverter — встроенное ядро конвертации (Спринт 1).

Работает полностью офлайн, из коробки (без FFmpeg/Pandoc — они нужны только
для видео/аудио и документов, подключаются в Спринте 2 через cliRunner).

Разделы:
  * PDF (pymupdf + pypdf): слияние, разделение, удаление/поворот страниц,
    сжатие, PDF в картинки и картинки в PDF, защита/снятие пароля;
  * Книги и документы в PDF (pymupdf): EPUB, XPS/OpenXPS, FB2, CBZ/CBR
    и SVG конвертируются тем же движком, что и остальной PDF (0.3.0);
  * Изображения (Pillow + cairosvg): PNG, JPG, WEBP, BMP, ICO, TIFF, SVG,
    HEIC/HEIF и AVIF на входе (плагины pillow-heif / pillow-avif, 0.3.0),
    ресайз и сжатие; сборка GIF/WebP-анимаций из набора картинок;
  * Таблицы (openpyxl): XLSX в CSV/JSON и CSV/JSON в XLSX (0.3.0);
  * Субтитры (стандартная библиотека): SRT <-> VTT <-> SBV (0.3.0);
  * OCR (rapidocr_onnxruntime): распознавание русского и английского текста
    со сканов и фото. Для русского при первом обращении требуется языковой
    пакет (cyrillic_PP-OCRv5_rec.onnx + cyrillic_dict.yml) в ./models —
    если его нет, выбрасывается NeedsModuleError с готовым текстом для
    модального окна, и интерфейс через engineManager.ensure() докачивает
    пакет, после чего обработка продолжается. Результат сохраняется
    в .txt, .docx или как searchable PDF (невидимый текстовый слой).
"""
from __future__ import annotations

import io
import json
import logging
import platform
import re
import time
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple, Union

from .. import config
from ..engineManager import engine_manager, PLATFORM
from . import pdfLite

try:                                    # PyMuPDF: ядро PDF; на сборках без него
    import fitz                         # (Android) функции PDF отключаются
except Exception as _exc:               # pragma: no cover — только Android
    fitz = None
    logging.getLogger("coreConverter").warning(
        "PyMuPDF недоступен (%s): операции с PDF отключены", _exc)

import numpy as np
from PIL import Image, ImageOps
from pypdf import PdfReader, PdfWriter, PasswordType

try:                                    # cairosvg тянет системную cairo-библиотеку
    import cairosvg
except Exception as _exc:               # pragma: no cover — только SVG-конвертация
    cairosvg = None
    logging.getLogger("coreConverter").warning(
        "cairosvg недоступен (%s): SVG не будет конвертироваться", _exc)

# Плагины форматов современных фото (0.3.0): HEIC/HEIF (фото iPhone) и AVIF.
# Подключаются к уже установленному Pillow: после регистрации READ_EXTENSIONS
# расширяются, и все операции с изображениями (конвертация, ресайз, сжатие,
# картинки в PDF/анимацию, OCR) автоматически принимают новые форматы.
try:
    from pillow_heif import register_heif_opener
    register_heif_opener()
except Exception as _exc:               # pragma: no cover — сборка без pillow-heif
    logging.getLogger("coreConverter").warning(
        "pillow-heif недоступен (%s): HEIC/HEIF не будет читаться", _exc)

try:
    import pillow_avif                  # noqa: F401 — плагин регистрирует сам себя
except Exception as _exc:               # pragma: no cover — сборка без pillow-avif
    logging.getLogger("coreConverter").warning(
        "pillow-avif-plugin недоступен (%s): AVIF не будет читаться", _exc)

log = logging.getLogger("coreConverter")

# Android (0.5.0): OCR через Tesseract4Android, PDF-операции через pdfLite
# (pypdf + pypdfium2) — см. функции ниже; флаг по платформе из engineManager.
_ANDROID = PLATFORM == "android"

PathLike = Union[str, Path]

# --------------------------------------------------------------- исключения --

class NeedsModuleError(RuntimeError):
    """
    Операция требует внешний модуль/модель, которых нет в ./bin или ./models.
    Атрибут `modal` — готовые данные для модального окна интерфейса:
    GUI показывает его и при подтверждении вызывает
    engine_manager.ensure(module, progress_cb=...), затем повторяет операцию.
    """

    def __init__(self, module_key: str, title: str, message: str,
                 approx_size_mb: Optional[float] = None):
        super().__init__(message)
        self.message = message
        self.module_key = module_key
        self.title = title
        self.approx_size_mb = approx_size_mb
        self.modal = {"module": module_key, "title": title, "message": message,
                      "approx_size_mb": approx_size_mb}


def _raise_needs_module(module_key: str) -> None:
    info = engine_manager.describe_missing(module_key)
    raise NeedsModuleError(info["module"], info["title"], info["message"],
                           info["approx_size_mb"])

# ================================================================== PDF ======

def _need_fitz() -> None:
    """PDF-операции требуют PyMuPDF; на сборках без него — понятная ошибка."""
    if fitz is None:
        raise RuntimeError(
            "Операции с PDF недоступны на этом устройстве: сборка без PyMuPDF")


def _open_pdf(src: PathLike, password: Optional[str] = None) -> fitz.Document:
    """Открывает PDF; при наличии пароля аутентифицирует документ."""
    _need_fitz()
    path = Path(src)
    if not path.is_file():
        raise FileNotFoundError(f"Файл не найден: {path}")
    doc = fitz.open(path)
    if doc.needs_pass:
        if not password or not doc.authenticate(password):
            doc.close()
            raise ValueError("PDF защищён паролем — укажите правильный пароль")
    return doc


def _parse_ranges(ranges: str, total: int) -> List[List[int]]:
    """'1-3,5,8-' (1-базные, включительно) -> группы 0-базных индексов."""
    groups: List[List[int]] = []
    for part in str(ranges).replace(" ", "").split(","):
        if not part:
            continue
        if "-" in part:
            start, _, end = part.partition("-")
            first = int(start) if start else 1
            last = int(end) if end else total
        else:
            first = last = int(part)
        if not (1 <= first <= total and 1 <= last <= total):
            raise ValueError(f"Диапазон {part} выходит за пределы 1..{total}")
        step = 1 if first <= last else -1
        groups.append(list(range(first - 1, last - 1 + step, step)))
    if not groups:
        raise ValueError("Не выбрано ни одной страницы")
    return groups


def _pages_arg(pages: Union[None, str, Sequence[int]], total: int) -> List[int]:
    """Единый разбор аргумента pages: None | '1-3,5' | [0, 2] (плоский список)."""
    if pages is None:
        return list(range(total))
    if isinstance(pages, str):
        return [page for group in _parse_ranges(pages, total) for page in group]
    return [int(p) if int(p) >= 0 else total + int(p) for p in pages]


def merge_pdfs(sources: Sequence[PathLike], out_path: PathLike,
               password: Optional[str] = None) -> Path:
    """Слияние нескольких PDF в один (порядок = порядок списка)."""
    if fitz is None:                       # 0.5.0: сборка без PyMuPDF — pdfLite
        return pdfLite.merge_pdfs(sources, out_path, password)
    if len(sources) < 2:
        raise ValueError("Для объединения нужно минимум два PDF-файла")
    result = fitz.open()
    for src in sources:
        with _open_pdf(src, password) as doc:
            result.insert_pdf(doc)
    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    result.save(out, garbage=4, deflate=True)
    result.close()
    log.info("Объединено %d файлов -> %s", len(sources), out)
    return out


def split_pdf(src: PathLike, out_dir: Optional[PathLike] = None,
              ranges: Optional[str] = None,
              password: Optional[str] = None) -> List[Path]:
    """
    Разделение PDF. ranges=None — каждый лист в отдельный файл
    (<имя>_p001.pdf); ranges='1-3,5' — каждый диапазон в свой файл
    (<имя>_part01.pdf). Возвращает список созданных файлов.
    """
    if fitz is None:                       # 0.5.0: сборка без PyMuPDF — pdfLite
        return pdfLite.split_pdf(src, out_dir, ranges, password)
    out = Path(out_dir) if out_dir else Path(src).parent
    out.mkdir(parents=True, exist_ok=True)
    stem = Path(src).stem
    created: List[Path] = []

    with _open_pdf(src, password) as doc:
        total = doc.page_count
        if ranges is None:
            for i in range(total):
                part = fitz.open()
                part.insert_pdf(doc, from_page=i, to_page=i)
                path = out / f"{stem}_p{i + 1:03d}.pdf"
                part.save(path, garbage=4, deflate=True)
                part.close()
                created.append(path)
        else:
            for n, chunk in enumerate(_parse_ranges(ranges, total), start=1):
                part = fitz.open()
                for page_index in chunk:     # набор страниц может быть произвольным ('1,5-7')
                    part.insert_pdf(doc, from_page=page_index, to_page=page_index)
                path = out / f"{stem}_part{n:02d}.pdf"
                part.save(path, garbage=4, deflate=True)
                part.close()
                created.append(path)
    log.info("PDF разделён на %d частей -> %s", len(created), out)
    return created


def delete_pages(src: PathLike, pages: Union[str, Sequence[int]],
                 out_path: PathLike, password: Optional[str] = None) -> Path:
    """Удаление страниц: pages='1,3-5' или список 0-базных индексов."""
    if fitz is None:                       # 0.5.0: сборка без PyMuPDF — pdfLite
        return pdfLite.delete_pages(src, pages, out_path, password)
    with _open_pdf(src, password) as doc:
        total = doc.page_count
        doomed = set(_pages_arg(pages, total))
        keep = [i for i in range(total) if i not in doomed]
        if not keep:
            raise ValueError("Нельзя удалить все страницы документа")
        doc.select(keep)
        out = Path(out_path)
        out.parent.mkdir(parents=True, exist_ok=True)
        doc.save(out, garbage=4, deflate=True)
    log.info("Удалено страниц: %d, осталось %d -> %s", len(doomed), len(keep), out)
    return out


def rotate_pages(src: PathLike, out_path: PathLike, angle: int = 90,
                 pages: Union[None, str, Sequence[int]] = None,
                 password: Optional[str] = None) -> Path:
    """Поворот страниц на 90/180/270 (angle=-90 эквивалентен 270)."""
    if fitz is None:                       # 0.5.0: сборка без PyMuPDF — pdfLite
        return pdfLite.rotate_pages(src, out_path, angle, pages, password)
    if angle % 90 != 0:
        raise ValueError("Угол поворота должен быть кратен 90")
    with _open_pdf(src, password) as doc:
        for index in _pages_arg(pages, doc.page_count):
            page = doc[index]
            page.set_rotation((page.rotation + angle) % 360)
        out = Path(out_path)
        out.parent.mkdir(parents=True, exist_ok=True)
        doc.save(out, garbage=4, deflate=True)
    log.info("Поворот на %d° применён -> %s", angle, out)
    return out


COMPRESS_LEVELS = {
    # dpi и JPEG-качество перерендера страниц; "light" — без потери текста
    "light": None,
    "medium": (120, 80),
    "strong": (96, 65),
}


def compress_pdf(src: PathLike, out_path: PathLike, level: str = "medium",
                 password: Optional[str] = None) -> Dict[str, float]:
    """
    Сжатие PDF. level='light' — оптимизация без перерендера (текст остаётся
    текстом); 'medium'/'strong' — страницы перерисовываются в изображение
    (120/96 dpi), что даёт сильное сжатие сканов, но делает текст невыделяемым.
    Возвращает статистику {in_mb, out_mb, ratio}.
    """
    if level not in COMPRESS_LEVELS:
        raise ValueError(f"level должен быть одним из {list(COMPRESS_LEVELS)}")
    if fitz is None:                       # 0.5.0: сборка без PyMuPDF — pdfLite
        return pdfLite.compress_pdf(src, out_path, level, password)
    src_path, out = Path(src), Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)

    with _open_pdf(src_path, password) as doc:
        if level == "light":
            doc.save(out, garbage=4, deflate=True, clean=True)
        else:
            dpi, quality = COMPRESS_LEVELS[level]
            compressed = fitz.open()
            for page in doc:
                pix = page.get_pixmap(dpi=dpi, alpha=False)
                jpeg = pix.tobytes("jpeg", jpg_quality=quality)
                new_page = compressed.new_page(width=page.rect.width,
                                               height=page.rect.height)
                new_page.insert_image(new_page.rect, stream=jpeg)
            compressed.save(out, garbage=4, deflate=True)
            compressed.close()

    in_mb, out_mb = src_path.stat().st_size / 1e6, out.stat().st_size / 1e6
    stats = {"in_mb": round(in_mb, 2), "out_mb": round(out_mb, 2),
             "ratio": round(out_mb / in_mb, 3) if in_mb else 1.0}
    log.info("Сжатие PDF (%s): %.2f МБ -> %.2f МБ", level, in_mb, out_mb)
    return stats


def pdf_to_images(src: PathLike, out_dir: Optional[PathLike] = None,
                  fmt: str = "png", dpi: int = 150,
                  pages: Union[None, str, Sequence[int]] = None,
                  password: Optional[str] = None) -> List[Path]:
    """Рендер страниц PDF в PNG/JPG/WEBP (<имя>_p001.png и т.д.)."""
    if fitz is None:                       # 0.5.0: сборка без PyMuPDF — pdfLite
        return pdfLite.pdf_to_images(src, out_dir, fmt, dpi, pages, password)
    fmt = fmt.lower().strip(".")
    if fmt not in {"png", "jpg", "jpeg", "webp"}:
        raise ValueError("Поддерживаются форматы png, jpg, webp")
    out = Path(out_dir) if out_dir else Path(src).parent / Path(src).stem
    out.mkdir(parents=True, exist_ok=True)
    stem, ext = Path(src).stem, "jpg" if fmt == "jpeg" else fmt
    created: List[Path] = []

    with _open_pdf(src, password) as doc:
        for index in _pages_arg(pages, doc.page_count):
            pix = doc[index].get_pixmap(dpi=dpi, alpha=False)
            path = out / f"{stem}_p{index + 1:03d}.{ext}"
            if fmt == "png":
                pix.save(str(path))
            else:
                Image.open(io.BytesIO(pix.tobytes("png"))).save(path, quality=90)
            created.append(path)
    log.info("PDF -> %d изображений (%d dpi)", len(created), dpi)
    return created


def images_to_pdf(sources: Sequence[PathLike], out_path: PathLike) -> Path:
    """Картинки (PNG/JPG/WEBP/BMP/TIFF/SVG/...) -> один PDF, лист = картинка."""
    if fitz is None:                       # 0.5.0: сборка без PyMuPDF — pdfLite
        return pdfLite.images_to_pdf(sources, out_path)
    _need_fitz()
    if not sources:
        raise ValueError("Не передано ни одного изображения")
    result = fitz.open()
    for src in sources:
        data, kind = _image_pdf_stream(Path(src))
        img_doc = fitz.open(stream=data, filetype=kind)
        rect = img_doc[0].rect               # размер картинки в пунктах (72 dpi)
        img_doc.close()
        page = result.new_page(width=rect.width, height=rect.height)
        page.insert_image(page.rect, stream=data)   # без перекодирования PNG/JPG
    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    result.save(out, garbage=4, deflate=True)
    result.close()
    log.info("Изображений в PDF: %d -> %s", len(sources), out)
    return out


def _image_pdf_stream(path: Path) -> Tuple[bytes, str]:
    """Готовит байты изображения для встраивания в PDF (PNG/JPG без перекодирования)."""
    suffix = path.suffix.lower()
    raw = path.read_bytes()
    if suffix == ".svg":
        if cairosvg is None:
            raise RuntimeError("SVG поддерживается только при установленном cairosvg")
        return cairosvg.svg2png(bytestring=raw), "png"
    if suffix in {".png"}:
        return raw, "png"
    if suffix in {".jpg", ".jpeg"}:
        return raw, "jpg"
    img = _load_image(path)                     # WEBP/BMP/TIFF/GIF/ICO
    buffer = io.BytesIO()
    img.convert("RGB").save(buffer, format="JPEG", quality=92)
    return buffer.getvalue(), "jpg"


def protect_pdf(src: PathLike, out_path: PathLike, user_password: str,
                owner_password: Optional[str] = None,
                password: Optional[str] = None) -> Path:
    """Установка пароля на PDF (AES-256; при отсутствии cryptography — AES-128)."""
    reader = PdfReader(str(src))
    if reader.is_encrypted:
        if not password or reader.decrypt(password) == PasswordType.NOT_DECRYPTED:
            raise ValueError("Исходный PDF зашифрован — укажите его пароль")
    writer = PdfWriter()
    writer.append(reader)
    last_error: Optional[Exception] = None
    for algorithm in ("AES-256", "AES-128", "RC4-128"):
        try:
            writer.encrypt(user_password=user_password,
                           owner_password=owner_password or user_password,
                           algorithm=algorithm)
            break
        except Exception as exc:               # нет cryptography и т.п.
            last_error = exc
    else:
        raise RuntimeError(f"Не удалось зашифровать PDF: {last_error}")
    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    with open(out, "wb") as fh:
        writer.write(fh)
    log.info("PDF защищён паролем (AES) -> %s", out)
    return out


def decrypt_pdf(src: PathLike, out_path: PathLike, password: str) -> Path:
    """Снятие пароля с PDF (требуется знание действующего пароля)."""
    reader = PdfReader(str(src))
    if reader.is_encrypted:
        status = reader.decrypt(password)
        if status == PasswordType.NOT_DECRYPTED:
            raise ValueError("Неверный пароль")
    writer = PdfWriter()
    writer.append(reader)
    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    with open(out, "wb") as fh:
        writer.write(fh)
    log.info("Пароль снят -> %s", out)
    return out

# ========================================================== ИЗОБРАЖЕНИЯ ======

READ_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".ico",
                    ".tif", ".tiff", ".gif", ".svg",
                    ".heic", ".heif", ".avif"}   # 0.3.0: фото iPhone и AVIF
SAVE_FORMATS = {"png": "PNG", "jpg": "JPEG", "jpeg": "JPEG", "webp": "WEBP",
                "bmp": "BMP", "ico": "ICO", "tiff": "TIFF", "tif": "TIFF",
                "gif": "GIF"}


def _load_image(src: PathLike) -> Image.Image:
    """Открывает изображение (SVG — через cairosvg), применяет EXIF-поворот."""
    path = Path(src)
    if not path.is_file():
        raise FileNotFoundError(f"Файл не найден: {path}")
    if path.suffix.lower() == ".svg":
        if cairosvg is None:
            raise RuntimeError("SVG поддерживается только при установленном cairosvg")
        png = cairosvg.svg2png(url=str(path), scale=2.0)   # 2x — чётче при ресайзе
        import io
        img = Image.open(io.BytesIO(png))
    else:
        img = Image.open(path)
        ImageOps.exif_transpose(img, in_place=True)
    return img


def _apply_max_side(img: Image.Image, max_side: Optional[int]) -> Image.Image:
    if max_side and max(img.size) > max_side:
        img = img.copy()
        img.thumbnail((max_side, max_side), Image.LANCZOS)
    return img


def _save_image(img: Image.Image, out: Path, quality: int) -> Path:
    """Сохраняет PIL-изображение с учётом особенностей каждого формата."""
    out.parent.mkdir(parents=True, exist_ok=True)
    fmt = SAVE_FORMATS[out.suffix.lower().lstrip(".")]
    if fmt == "JPEG" and img.mode in {"RGBA", "LA", "P"}:
        background = Image.new("RGB", img.size, (255, 255, 255))
        background.paste(img, mask=img.convert("RGBA").split()[-1])
        img = background
    if fmt == "JPEG":
        img.save(out, format=fmt, quality=quality, optimize=True)
    elif fmt == "WEBP":
        img.save(out, format=fmt, quality=quality, method=6)
    elif fmt == "PNG":
        img.save(out, format=fmt, optimize=True)
    elif fmt == "ICO":
        img.save(out, format=fmt, sizes=[(256, 256), (128, 128), (64, 64),
                                         (48, 48), (32, 32), (16, 16)])
    else:
        img.save(out, format=fmt)
    return out


def convert_image(src: PathLike, out_path: Optional[PathLike] = None,
                  fmt: Optional[str] = None, quality: int = 85,
                  max_side: Optional[int] = None) -> Path:
    """
    Конвертация изображения между PNG/JPG/WEBP/BMP/ICO/TIFF (+SVG на вход).
    max_side — вписать в квадрат N×N (ресайз без искажений, LANCZOS).
    """
    img = _apply_max_side(_load_image(src), max_side)
    if out_path is None:
        target_fmt = (fmt or "webp").lower().lstrip(".")
        src_path = Path(src)
        out_path = src_path.with_suffix(f".{target_fmt}")
    out = Path(out_path)
    if out.suffix.lower().lstrip(".") not in SAVE_FORMATS:
        raise ValueError(f"Неизвестный целевой формат: {out.suffix}")
    return _save_image(img, out, quality)


def resize_image(src: PathLike, out_path: PathLike, width: Optional[int] = None,
                 height: Optional[int] = None,
                 percent: Optional[float] = None) -> Path:
    """Ресайз: задают ширину ИЛИ высоту (пропорции сохраняются), percent или оба размера."""
    img = _load_image(src)
    src_w, src_h = img.size
    if percent:
        size = (max(1, round(src_w * percent / 100)),
                max(1, round(src_h * percent / 100)))
    elif width and height:
        size = (width, height)
    elif width:
        size = (width, max(1, round(src_h * width / src_w)))
    elif height:
        size = (max(1, round(src_w * height / src_h)), height)
    else:
        raise ValueError("Укажите width, height или percent")
    resized = img.resize(size, Image.LANCZOS)
    return _save_image(resized, Path(out_path), quality=90)


def compress_image(src: PathLike, out_path: Optional[PathLike] = None,
                   quality: int = 72, max_side: Optional[int] = 2000) -> Path:
    """Сжатие фото: JPG/WEBP с пониженным качеством + ограничение стороны."""
    src_path = Path(src)
    if out_path is None:
        out_path = src_path.with_suffix(".webp")   # WEBP заметно легче JPG
    return convert_image(src_path, out_path, quality=quality, max_side=max_side)

# ================================================================== OCR ======

_OCR_STATE: Dict[str, object] = {"engine": None, "sig": None,
                                 "det2": None, "det2_sig": None}

OCR_RECOGNIZED_FILE = "cyrillic_PP-OCRv5_rec.onnx"
OCR_DICT_FILE = "cyrillic_dict.yml"
OCR_DET_FILE = "cyrillic_PP-OCRv5_det.onnx"


def _rec_keys_path(keys: Path) -> str:
    """
    Путь к словарю символов rec-модели. У PP-OCRv5 словарь не поставляется
    отдельным файлом — он встроен в inference.yml (character_dict) и
    распаковывается в соседний .txt при первой сборке движка (0.3.5).
    Формат YAML-списка разбирается без pyyaml — это плоские строки «- 'x'».
    Существующий .txt всегда сверяется с конфигом: при обновлении языкового
    пакета рядом с новой моделью оставался словарь старой модели (0.3.6),
    число символов не совпадало с числом классов новой rec-модели и
    декодер падал с «list index out of range» на первой же странице.
    """
    if keys.suffix != ".yml":
        return str(keys)
    out = keys.with_suffix(".txt")
    chars: List[str] = []
    in_dict = False
    for line in keys.read_text(encoding="utf-8").splitlines():
        if re.match(r"^\s*character_dict:\s*$", line):
            in_dict = True
            continue
        if not in_dict:
            continue
        m = re.match(r"^\s*-\s+(.*?)\s*$", line)
        if not m:
            break
        ch = m.group(1)
        if len(ch) >= 2 and ch[0] == ch[-1] and ch[0] in "'\"":
            ch = ch[1:-1]
        chars.append(ch if ch else " ")
    if not chars:
        raise ValueError(f"В {keys.name} не найден character_dict — пакет повреждён")
    parsed = "\n".join(chars) + "\n"
    if not (out.is_file() and out.read_text(encoding="utf-8") == parsed):
        out.write_text(parsed, encoding="utf-8")
        log.info("Словарь rec-модели распакован из %s: %d символов",
                 keys.name, len(chars))
    return str(out)


def _ensure_ocr_allowed(lang: str) -> None:
    """Если запрошен русский, а языкового пакета нет — модальное окно установки."""
    if _ANDROID:
        return      # 0.5.0: на Android rus+eng встроены в Tesseract (в APK)
    if "ru" in lang and engine_manager.model_path(OCR_RECOGNIZED_FILE) is None:
        _raise_needs_module("ocr_cyrillic")


def _ocr_engine():
    """
    Ленивая сборка OCR-движка. Если в ./models лежит кириллический пакет —
    движок строится на нём (RU+EN); иначе используется встроенная модель
    rapidocr (EN+CN). Сигнатуры конструктора отличаются между версиями
    библиотеки, поэтому пробуем известные варианты.
    """
    rec = engine_manager.model_path(OCR_RECOGNIZED_FILE)
    keys = engine_manager.model_path(OCR_DICT_FILE)
    sig = (str(rec) if rec else None, str(keys) if keys else None)
    if _OCR_STATE["engine"] is not None and _OCR_STATE["sig"] == sig:
        return _OCR_STATE["engine"]

    from rapidocr_onnxruntime import RapidOCR
    engine = None
    if rec and keys:
        keys_path = _rec_keys_path(keys)
        attempts = (
            {"rec_model_path": str(rec), "rec_keys_path": keys_path},   # rapidocr >=1.4
            {"rec_model_path": str(rec), "rec_char_dict_path": keys_path},  # 1.3.x
        )
        for kwargs in attempts:
            try:
                engine = RapidOCR(**kwargs)
                break
            except Exception as exc:
                log.warning("Вариант конструктора %s не принят: %s",
                            list(kwargs), exc)
    if engine is None:
        engine = RapidOCR()
    _OCR_STATE["engine"], _OCR_STATE["sig"] = engine, sig
    return engine


def _ocr_det2():
    """
    Второй детектор — PP-OCRv5 det из языкового пакета (0.3.7). Детекторы
    ошибаются по-разному: встроенный det PP-OCRv4 на плотных страницах
    теряет целые строки текста, v5 det находит их (и наоборот — теряет
    шапку). Объединение боксов двух детекторов закрывает обе проблемы.
    None — если файла детектора в пакете нет (старый языковой пакет).
    """
    det = engine_manager.model_path(OCR_DET_FILE)
    rec = engine_manager.model_path(OCR_RECOGNIZED_FILE)
    keys = engine_manager.model_path(OCR_DICT_FILE)
    sig = (str(det) if det else None, str(rec) if rec else None,
           str(keys) if keys else None)
    if _OCR_STATE["det2"] is not None and _OCR_STATE["det2_sig"] == sig:
        return _OCR_STATE["det2"]
    engine = None
    if det and rec and keys:
        from rapidocr_onnxruntime import RapidOCR
        keys_path = _rec_keys_path(keys)
        attempts = (
            {"det_model_path": str(det), "rec_model_path": str(rec),
             "rec_keys_path": keys_path},                      # rapidocr >=1.4
            {"det_model_path": str(det), "rec_model_path": str(rec),
             "rec_char_dict_path": keys_path},                 # 1.3.x
        )
        for kwargs in attempts:
            try:
                engine = RapidOCR(**kwargs)
                break
            except Exception as exc:
                log.warning("Второй детектор: вариант %s не принят: %s",
                            list(kwargs), exc)
    _OCR_STATE["det2"], _OCR_STATE["det2_sig"] = engine, sig
    return engine


def _union_second_det(bgr: "np.ndarray",
                      result: list) -> list:
    """
    Объединяет боксы основной детекции (встроенный det rapidocr) с боксами
    второй det-модели из языкового пакета (0.3.7). Сильные результаты
    основной детекции (текст не пуст, уверенность >= 0.60) подавляют бокс
    второй модели; слабые — подменяются её распознаванием (кроп той же
    строки с чуть другими полями det-бокса распознаётся уверенно);
    непокрытые боксы второй модели распознаются и добавляются. Любой сбой
    второй детекции не влияет на основной результат.
    """
    det2 = _ocr_det2()
    if det2 is None:
        return result
    try:
        boxes2, _elapsed = det2(bgr, use_det=True, use_cls=False, use_rec=False)
        if not boxes2:
            return result
        triples = [(item[0], str(item[1]), float(item[2])) for item in result]
        strong = [_box_rect(t[0]) for t in triples
                  if t[1].strip() and t[2] >= 0.60]
        weak = [i for i, t in enumerate(triples)
                if not (t[1].strip() and t[2] >= 0.60)]
        extra: List[Tuple[Optional[int], list]] = []
        for box in boxes2:
            r = _box_rect([list(map(float, p)) for p in box])
            if any(_iou(r, kr) >= 0.5 for kr in strong):
                continue
            widx = next((i for i in weak
                         if _iou(r, _box_rect(triples[i][0])) >= 0.5), None)
            extra.append((widx, [list(map(float, p)) for p in box]))
        if not extra:
            return result
        crops = det2.get_crop_img_list(bgr, [np.array(b, dtype=np.float32)
                                             for _w, b in extra])
        recs, _elapse = det2.text_rec(crops)
        for (widx, box), (text, score) in zip(extra, recs):
            score = float(score)
            if widx is None and score < 0.60:
                continue                     # обрывки, а не строки текста
            triple = (box, str(text), score)
            if widx is not None:
                triples[widx] = triple       # подмена слабого результата
            else:
                triples.append(triple)
        return triples
    except Exception as exc:
        log.debug("Вторая детекция не удалась (не критично): %s", exc)
        return result


def _iou(r: Tuple[float, float, float, float],
         kr: Tuple[float, float, float, float]) -> float:
    """IoU габаритных прямоугольников боксов."""
    ix = max(0.0, min(r[2], kr[2]) - max(r[0], kr[0]))
    iy = max(0.0, min(r[3], kr[3]) - max(r[1], kr[1]))
    inter = ix * iy
    union = ((r[2] - r[0]) * (r[3] - r[1])
             + (kr[2] - kr[0]) * (kr[3] - kr[1]) - inter)
    return inter / union if union > 0 else 0.0


# ------------------------------------------------- сборка текста (0.3.4) ----

# Мусор (края чёрных плашек, обрывки печати и фона) распознаётся с низкой
# уверенностью; боксы ниже порога выбрасываются целиком — и из текста, и из
# невидимого слоя searchable PDF.
_OCR_MIN_SCORE = 0.30

# Латинские гомоглифы кириллицы. Модель cyrillic PP-OCRv5 — RU+EN, и похожие
# буквы в русских словах она нередко отдаёт латиницей («MIHИCTEPCTBO»,
# «texничeской»). Таблица применяется только к словам, где уже есть
# кириллица; чисто латинские токены (E-mail, kgeu.ru, http) не трогаются.
_LAT2CYR = str.maketrans({
    "A": "А", "B": "В", "C": "С", "E": "Е", "H": "Н", "I": "И", "K": "К",
    "M": "М", "O": "О", "P": "Р", "T": "Т", "V": "У", "X": "Х", "Y": "У",
    "a": "а", "b": "в", "c": "с", "e": "е", "h": "н", "i": "и", "k": "к",
    "m": "м", "o": "о", "p": "р", "t": "т", "v": "у", "x": "х", "y": "у",
})


def _normalize_scripts(text: str) -> str:
    """Латинские гомоглифы -> кириллица в словах со смешанным алфавитом."""
    out = []
    for token in text.split(" "):
        has_cyr = any("а" <= ch <= "я" or ch == "ё" or "А" <= ch <= "Я"
                      for ch in token)
        has_lat = any("a" <= ch <= "z" or "A" <= ch <= "Z" for ch in token)
        if has_cyr and has_lat:
            token = token.translate(_LAT2CYR)
        out.append(token)
    return " ".join(out)


def _box_rect(box: Sequence[Sequence[float]]) -> Tuple[float, float, float, float]:
    """Габарит бокса OCR: (x0, y0, x1, y1)."""
    xs = [float(p[0]) for p in box]
    ys = [float(p[1]) for p in box]
    return min(xs), min(ys), max(xs), max(ys)


def _axis_split(items: List[Tuple[Tuple[float, float, float, float], str]],
                axis_lo: int, axis_hi: int, gap_thr: float
                ) -> List[List[Tuple[Tuple[float, float, float, float], str]]]:
    """Режет отсортированные по lo-границе боксы на группы по зазорам оси."""
    groups: List[List[Tuple[Tuple[float, float, float, float], str]]] = []
    cur = [items[0]]
    for item in items[1:]:
        if item[0][axis_lo] - cur[-1][0][axis_hi] > gap_thr:
            groups.append(cur)
            cur = [item]
        else:
            cur.append(item)
    groups.append(cur)
    return groups


def _rows_from_group(items: List[Tuple[Tuple[float, float, float, float], str]],
                     median_h: float) -> List[str]:
    """Листовая группа XY-cut: боксы кластеризуются в визуальные строки по
    перекрытию по y; внутри строки сортировка по x, пробел — если зазор
    между соседними боксами заметно больше толщины штриха."""
    rows: List[Dict[str, object]] = []
    for rect, text in sorted(items, key=lambda r: (r[0][1], r[0][0])):
        placed = False
        for row in rows:
            overlap = min(float(row["y1"]), rect[3]) - max(float(row["y0"]), rect[1])
            if overlap > 0.45 * min(float(row["y1"]) - float(row["y0"]),
                                    rect[3] - rect[1]):
                row["items"].append((rect, text))                     # type: ignore[union-attr]
                row["y0"] = min(float(row["y0"]), rect[1])
                row["y1"] = max(float(row["y1"]), rect[3])
                placed = True
                break
        if not placed:
            rows.append({"y0": rect[1], "y1": rect[3], "items": [(rect, text)]})
    rows.sort(key=lambda r: float(r["y0"]))
    lines: List[str] = []
    for row in rows:
        row_items = sorted(row["items"], key=lambda r: r[0][0])       # type: ignore[type-var,union-attr]
        parts: List[str] = []
        prev_x1 = None
        for rect, text in row_items:
            if prev_x1 is not None and rect[0] - prev_x1 > 0.22 * median_h:
                parts.append(" ")
            parts.append(text)
            prev_x1 = rect[2]
        line = "".join(parts).strip()
        if line:
            lines.append(line)
    return lines


def _reading_order(items: List[Tuple[Tuple[float, float, float, float], str]],
                   median_h: float, depth: int = 0) -> List[str]:
    """
    Порядок чтения боксов: рекурсивный XY-cut — сначала горизонтальные полосы
    (зазор по y), внутри полосы колонки (зазор по x), затем снова полосы.
    Без этого шапка документа из двух колонок (бланк слева, адресат справа)
    читалась построчно через обе колонки (0.3.4).
    """
    if len(items) <= 1 or depth >= 8:
        return _rows_from_group(items, median_h)
    bands = _axis_split(sorted(items, key=lambda r: r[0][1]), 1, 3, 0.7 * median_h)
    if len(bands) == 1:
        # 1.5 высоты строки: больше пробела между словами в выключенном
        # абзаце не бывает — колонка режется только по настоящей колонке.
        cols = _axis_split(sorted(items, key=lambda r: r[0][0]), 0, 2, 1.5 * median_h)
        if len(cols) == 1:
            return _rows_from_group(items, median_h)
        parts: List[str] = []
        for col in cols:
            parts.extend(_reading_order(col, median_h, depth + 1))
        return parts
    parts: List[str] = []
    for band in bands:
        parts.extend(_reading_order(band, median_h, depth + 1))
    return parts


def _ocr_page_text(words: Sequence[Tuple[List[List[float]], str, float]]) -> str:
    """Текст страницы из боксов OCR: порядок XY-cut, строки, пробелы, гомоглифы."""
    items = [(_box_rect(box), text) for box, text, _score in words if text.strip()]
    if not items:
        return ""
    heights = sorted(rect[3] - rect[1] for rect, _text in items)
    median_h = heights[len(heights) // 2] or 1.0
    return "\n".join(_reading_order(items, median_h))


def _tesseract_ocr(img: "Image.Image", lang: str) -> list:
    """
    OCR через Tesseract4Android (0.5.0): Java TessBaseAPI вызывается из Python
    через Chaquopy java-мост; tessdata (rus+eng, tessdata_fast) лежит в
    ассетах APK и копируется приложением в приватный каталог. Возвращает
    rapidocr-совместимые кортежи (бокс 4 точки, текст, score 0..1).
    """
    import json as _json
    import os as _os
    import tempfile as _tempfile
    from java import jclass                # Chaquopy: есть только на Android
    activity = jclass("com.rvmxl.fileanvil.MainActivity").getInstance()
    if activity is None:
        raise RuntimeError("OCR недоступен: приложение не запущено")
    langs = "+".join({"ru": "rus", "en": "eng"}.get(part, part)
                     for part in lang.split("+") if part) or "eng"
    tmp = _tempfile.NamedTemporaryFile(suffix=".png", delete=False)
    tmp.close()
    try:
        img.save(tmp.name, format="PNG")
        raw = activity.tessRecognizeBlocking(tmp.name, langs)
    finally:
        _os.unlink(tmp.name)
    data = _json.loads(raw)
    out: list = []
    for item in data.get("words", []):
        out.append(([[float(x), float(y)] for x, y in item["box"]],
                    str(item["text"]), float(item["score"]) / 100.0))
    return out


def _ocr_image(img: Image.Image,
               lang: str = "") -> Tuple[str, List[Tuple[List[List[float]], str, float]]]:
    """OCR одного растра. Возвращает (текст, слова с координатами боксов в пикселях)."""
    bgr = np.asarray(img.convert("RGB"))[:, :, ::-1]      # OpenCV ждёт BGR
    if _ANDROID:                            # 0.5.0: Tesseract вместо rapidocr
        result = _tesseract_ocr(img, lang)
        if not result:
            return "", []
    else:
        result, _elapsed = _ocr_engine()(bgr)
        if result:
            result = _union_second_det(bgr, result)
        if not result:
            return "", []
    words: List[Tuple[List[List[float]], str, float]] = []
    for item in result:
        box, text, score = item[0], str(item[1]), float(item[2])
        if not text.strip() or score < _OCR_MIN_SCORE:
            continue
        words.append(([[float(x), float(y)] for x, y in box],
                      _normalize_scripts(text), float(score)))
    return _ocr_page_text(words), words


def _find_cyrillic_font() -> Optional[Path]:
    """
    Ищет TTF со кириллицей для невидимого текстового слоя searchable PDF.
    Встроенные шрифты PDF кириллицу не поддерживают, поэтому нужен системный.
    """
    candidates: List[Path] = []
    if platform.system() == "Windows":
        win_fonts = Path("C:/Windows/Fonts")
        candidates = [win_fonts / n for n in
                      ("arial.ttf", "calibri.ttf", "segoeui.ttf", "tahoma.ttf")]
    elif platform.system() == "Darwin":
        supplemental = Path("/System/Library/Fonts/Supplemental")
        candidates = [supplemental / "Arial.ttf",
                      Path("/Library/Fonts/Arial.ttf"),
                      Path("/Library/Fonts/Arial Unicode.ttf")]
    else:
        candidates = [
            Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"),
            Path("/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf"),
            Path("/usr/share/fonts/truetype/chinese/NotoSansSC-Regular.ttf"),
            Path("/usr/share/fonts/dejavu/DejaVuSans.ttf"),
        ]
    import glob
    candidates += [Path(p) for p in glob.glob(
        "/usr/share/fonts/**/DejaVuSans*.ttf", recursive=True)]
    candidates += [Path(p) for p in glob.glob(
        "/usr/share/fonts/**/Liberation*Regular.ttf", recursive=True)]

    for path in candidates:
        if not path.is_file():
            continue
        try:
            font = fitz.Font(fontfile=str(path))
            if font.has_glyph(ord("Я")) and font.has_glyph(ord("a")):
                return path
        except Exception:
            continue
    return None


def _insert_text_layer(page: fitz.Page, words: Sequence[Tuple[
        List[List[float]], str, float]], dpi: int, fontfile: Optional[Path]) -> int:
    """
    Вписывает распознанные слова в страницу PDF как невидимый текст
    (render_mode=3). Координаты боксов OCR (пиксели растра) пересчитываются
    в пункты PDF. Возвращает число вставленных слов.
    """
    scale = 72.0 / dpi
    inserted = 0
    measure_font = fitz.Font(fontfile=str(fontfile)) if fontfile else fitz.Font("helv")
    for box, text, _score in words:
        xs = [p[0] for p in box]
        ys = [p[1] for p in box]
        rect = fitz.Rect(min(xs) * scale, min(ys) * scale,
                         max(xs) * scale, max(ys) * scale)
        if rect.height < 2 or not text.strip():
            continue
        font_size = rect.height * 0.9
        try:
            text_width = measure_font.text_length(text, fontsize=font_size)
            if text_width > 0:
                font_size = min(font_size * rect.width / text_width,
                                font_size * 1.15)     # не растягиваем чрезмерно
        except Exception:
            pass
        baseline = fitz.Point(rect.x0, rect.y1 - font_size * 0.22)
        try:
            page.insert_text(
                baseline, text, fontsize=font_size,
                fontname="lcyr" if fontfile else "helv",
                fontfile=str(fontfile) if fontfile else None,
                render_mode=3,
            )
            inserted += 1
        except Exception as exc:
            log.debug("Слово не вставлено (%s): %s", text, exc)
    return inserted


def extract_text_from_image_or_pdf(
        src: PathLike,
        lang: str = "ru+en",
        out_format: str = "txt",
        out_path: Optional[PathLike] = None,
        out_dir: Optional[PathLike] = None,
        dpi: int = 300,
        force_ocr: bool = False,
        password: Optional[str] = None,
) -> Dict[str, object]:
    """
    Главная OCR-функция: «Скан в текст/Word».

    src        — PDF или картинка (PNG/JPG/WEBP/BMP/TIFF);
    lang       — 'ru', 'en' или 'ru+en' (русский требует языковой пакет в ./models);
    out_format — 'txt' | 'docx' | 'searchable_pdf';
    dpi        — разрешение рендера страниц PDF (300 — оптимально для OCR);
    force_ocr  — OCR даже если в PDF уже есть текстовый слой.

    Возвращает {'path', 'pages', 'chars', 'seconds', 'model', 'ocr_pages'}.
    При отсутствии языкового пакета под русский выбрасывает NeedsModuleError —
    интерфейс показывает модальное окно и докачивает пакет через engineManager.
    """
    lang = lang.lower().replace(" ", "")
    if set(lang.split("+")) - {"ru", "en"}:
        raise ValueError("lang поддерживает 'ru', 'en' и 'ru+en'")
    if out_format not in {"txt", "docx", "searchable_pdf"}:
        raise ValueError("out_format: 'txt', 'docx' или 'searchable_pdf'")

    _ensure_ocr_allowed(lang)
    started = time.monotonic()
    src_path = Path(src)
    if not src_path.is_file():
        raise FileNotFoundError(f"Файл не найден: {src_path}")

    pages_text: List[str] = []
    pages_words: List[Optional[List[Tuple[List[List[float]], str, float]]]] = []
    ocr_pages = 0
    used_cyrillic = engine_manager.model_path(OCR_RECOGNIZED_FILE) is not None

    if src_path.suffix.lower() == ".pdf":
        if fitz is None:               # 0.5.0: Android — рендер через pypdfium2
            from .pdfLite import iter_pdf_pages
            for img, embedded in iter_pdf_pages(src_path, dpi=dpi,
                                                password=password):
                if embedded and not force_ocr and len(embedded) > 100:
                    # На странице уже есть текстовый слой — OCR не нужен
                    pages_text.append(embedded)
                    pages_words.append(None)
                    continue
                text, words = _ocr_image(img, lang)
                pages_text.append(text)
                pages_words.append(words)
                ocr_pages += 1
        else:
            with _open_pdf(src_path, password) as doc:
                for page in doc:
                    embedded = page.get_text("text").strip()
                    if embedded and not force_ocr and len(embedded) > 100:
                        # На странице уже есть текстовый слой — OCR не нужен
                        pages_text.append(embedded)
                        pages_words.append(None)
                        continue
                    pix = page.get_pixmap(dpi=dpi, alpha=False)
                    img = Image.open(io.BytesIO(pix.tobytes("png")))
                    text, words = _ocr_image(img, lang)
                    pages_text.append(text)
                    pages_words.append(words)
                    ocr_pages += 1
    elif src_path.suffix.lower() in READ_EXTENSIONS:
        img = _load_image(src_path)
        text, words = _ocr_image(img, lang)
        pages_text, pages_words = [text], [words]
        ocr_pages = 1
    else:
        raise ValueError(f"Тип файла не поддерживается для OCR: {src_path.suffix}")

    full_text = "\n\n".join(
        f"===== Страница {i + 1} =====\n{t}" if len(pages_text) > 1 else t
        for i, t in enumerate(pages_text))

    result_path = _save_ocr_result(src_path, full_text, pages_text, pages_words,
                                   out_format, out_path, out_dir, dpi, password)
    seconds = round(time.monotonic() - started, 1)
    log.info("OCR '%s': страниц %d (распознано %d), символов %d, %.1f с",
             src_path.name, len(pages_text), ocr_pages, len(full_text), seconds)
    return {
        "path": str(result_path),
        "pages": len(pages_text),
        "ocr_pages": ocr_pages,
        "chars": len(full_text),
        "seconds": seconds,
        "model": ("Tesseract (rus+eng)" if _ANDROID else
                  ("cyrillic_PP-OCRv5 (RU+EN)" if used_cyrillic
                   else "встроенная rapidocr (EN+CN)")),
    }


def _save_ocr_result(src_path: Path, full_text: str, pages_text: List[str],
                     pages_words: List, out_format: str,
                     out_path: Optional[PathLike],
                     out_dir: Optional[PathLike], dpi: int,
                     password: Optional[str]) -> Path:
    """Сохраняет результат OCR в выбранном формате."""
    stem = src_path.stem
    parent = Path(out_dir) if out_dir else src_path.parent

    if out_format == "txt":
        out = Path(out_path) if out_path else parent / f"{stem}_ocr.txt"
        out.write_text(full_text, encoding="utf-8")
        return out

    if out_format == "docx":
        from docx import Document
        document = Document()
        for index, text in enumerate(pages_text):
            if len(pages_text) > 1:
                document.add_heading(f"Страница {index + 1}", level=2)
            for line in text.splitlines():
                document.add_paragraph(line)
        out = Path(out_path) if out_path else parent / f"{stem}_ocr.docx"
        out.parent.mkdir(parents=True, exist_ok=True)
        document.save(str(out))
        return out

    # searchable_pdf: невидимый текстовый слой поверх исходных страниц
    if fitz is None:                       # 0.5.0: без PyMuPDF не построить слой
        raise ValueError(
            "Формат searchable_pdf недоступен на этом устройстве "
            "(нужен PyMuPDF): доступны txt и docx")
    fontfile = _find_cyrillic_font()
    if fontfile is None:
        log.warning("Не найден системный TTF с кириллицей — русский текстовый "
                    "слой может отображаться некорректно (сами сканы не меняются)")
    if src_path.suffix.lower() == ".pdf":
        doc = _open_pdf(src_path, password)
        for index, words in enumerate(pages_words):
            if words:
                _insert_text_layer(doc[index], words, dpi, fontfile)
    else:
        img = _load_image(src_path)
        _need_fitz()
        doc = fitz.open()
        rect_px = img.size
        page = doc.new_page(width=rect_px[0] * 72.0 / dpi,
                            height=rect_px[1] * 72.0 / dpi)
        buffer = io.BytesIO()
        img.convert("RGB").save(buffer, format="JPEG", quality=92)
        page.insert_image(page.rect, stream=buffer.getvalue())
        if pages_words[0]:
            _insert_text_layer(page, pages_words[0], dpi, fontfile)
    out = Path(out_path) if out_path else parent / f"{stem}_searchable.pdf"
    out.parent.mkdir(parents=True, exist_ok=True)
    doc.save(out, garbage=3, deflate=True)
    doc.close()
    return out

# ================================================== КНИГИ И ДОКУМЕНТЫ В PDF ==
#
# Спринт 5 (0.3.0): встроенный PyMuPDF открывает не только PDF — тот же
# движок читает электронные книги и документы (EPUB, XPS/OpenXPS, FB2,
# комикс-архивы CBZ/CBR и векторный SVG) и умеет сохранить их как PDF.
# Никаких новых движков не требуется — направление достаётся бесплатно.

DOCS_PDF_EXTS = {".epub", ".xps", ".oxps", ".fb2", ".cbz", ".cbr", ".svg"}


def docs_to_pdf(src: PathLike, out_path: Optional[PathLike] = None) -> Path:
    """
    Книга/документ (EPUB, XPS/OpenXPS, FB2, CBZ/CBR, SVG) -> PDF.

    fitz.open читает документ, convert_to_pdf() готовит PDF-байты тем же
    движком, что и остальные PDF-операции; сохраняем с дефлат-сжатием.
    Возвращает путь к созданному файлу.
    """
    path = Path(src)
    if not path.is_file():
        raise FileNotFoundError(f"Файл не найден: {path}")
    if path.suffix.lower() not in DOCS_PDF_EXTS:
        raise ValueError(
            f"Формат «{path.suffix}» не поддерживается. Доступны: "
            + ", ".join(sorted(DOCS_PDF_EXTS)))
    _need_fitz()
    doc = fitz.open(path)
    try:
        pdf_bytes = doc.convert_to_pdf()
    finally:
        doc.close()
    out = Path(out_path) if out_path else path.with_suffix(".pdf")
    out.parent.mkdir(parents=True, exist_ok=True)
    if out.exists() and out.resolve() == path.resolve():
        out = path.with_name(f"{path.stem}_converted.pdf")
    pdf_doc = fitz.open(stream=pdf_bytes, filetype="pdf")
    try:
        pdf_doc.save(out, garbage=4, deflate=True)
    finally:
        pdf_doc.close()
    log.info("Документ %s -> PDF (%d страниц) -> %s",
             path.name, fitz.open(out).page_count, out)
    return out

# ============================================================ АНИМАЦИИ =======
#
# Спринт 5 (0.3.0): обратное направление к «видео в GIF» (FFmpeg) — набор
# картинок собирается в GIF или анимированный WEBP силами встроенного
# Pillow, без докачки движка вовсе. Порядок кадров = порядок списка.

ANIMATION_FORMATS = {"gif": "GIF", "webp": "WEBP"}


def images_to_animation(sources: Sequence[PathLike], out_path: PathLike,
                        fmt: str = "gif", fps: int = 8,
                        quality: int = 85) -> Path:
    """
    Картинки (PNG/JPG/WEBP/HEIC/AVIF/...) -> GIF или анимированный WEBP.

    fps      — кадров в секунду (длительность кадра = 1000 / fps мс);
    quality  — 1..100: для WEBP это качество кадра, GIF — всегда 256 цветов.

    Кадры приводятся к размеру первого (все кадры анимации должны быть
    одного размера — иначе Pillow растянет их по первому кадру).
    """
    fmt = str(fmt).lower().strip(".")
    if fmt not in ANIMATION_FORMATS:
        raise ValueError(f"Формат анимации {fmt} не поддерживается "
                         f"(доступны: {', '.join(ANIMATION_FORMATS)})")
    paths = [Path(s) for s in sources]
    if len(paths) < 2:
        raise ValueError("Для анимации нужно минимум две картинки")
    duration_ms = max(20, round(1000 / max(1, min(60, int(fps)))))
    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)

    frames: List[Image.Image] = []
    base_size: Optional[Tuple[int, int]] = None
    for src in paths:
        img = _load_image(src)
        if base_size is None:
            base_size = img.size
        elif img.size != base_size:
            img = img.resize(base_size, Image.LANCZOS)
        frames.append(img)

    first, rest = frames[0], frames[1:]
    save_format = ANIMATION_FORMATS[fmt]
    if fmt == "gif":
        # GIF: палитра 256 цветов; кадры конвертируем в P с дизерингом
        palette_frames = [f.convert("P", palette=Image.ADAPTIVE) for f in frames]
        first, rest = palette_frames[0], palette_frames[1:]
        first.save(out, format=save_format, save_all=True,
                   append_images=rest, duration=duration_ms, loop=0,
                   optimize=True, disposal=2)
    else:
        first.save(out, format=save_format, save_all=True,
                   append_images=rest, duration=duration_ms, loop=0,
                   quality=max(1, min(100, int(quality))), method=6)
    log.info("Анимация %s: %d кадров, %d fps -> %s",
             fmt.upper(), len(frames), fps, out)
    return out

# ============================================================== ТАБЛИЦЫ ======
#
# Спринт 5 (0.3.0): табличная ниша через openpyxl (MIT, чистый Python).
# XLSX -> CSV (выбор листа) / JSON (лист как массив объектов по строке
# заголовков); CSV/JSON -> XLSX с автошириной колонок по содержимому.

TABLE_INPUT_EXTS = {".xlsx", ".csv", ".tsv", ".json"}
TABLE_OUTPUT_FORMATS = {"csv", "tsv", "json", "xlsx"}


def _table_cells(value) -> str:
    """Строковое представление ячейки: даты и числа — без python-кавычек."""
    if value is None:
        return ""
    if hasattr(value, "strftime"):
        return value.isoformat(sep=" ", timespec="seconds") \
            if hasattr(value, "hour") else value.isoformat()
    return str(value)


def convert_table(src: PathLike, target: str = "csv",
                  out_path: Optional[PathLike] = None,
                  out_dir: Optional[PathLike] = None,
                  sheet: int = 1) -> Dict[str, object]:
    """
    Конвертация таблиц: XLSX -> CSV/TSV/JSON, CSV/TSV/JSON -> XLSX,
    CSV <-> TSV (перекладка с другим разделителем).

    sheet — номер листа XLSX (1-базный) для направлений XLSX -> ...;
    для остальных входов игнорируется. Разделитель CSV/TSV определяется
    по первой строке файла (учитываются ; , и табуляция — экспорт Excel
    из русской локали использует точку с запятой).

    Возвращает {'path', 'rows', 'cols'} — размер полученной таблицы.
    """
    target = str(target).lower().strip(".")
    if target not in TABLE_OUTPUT_FORMATS:
        raise ValueError(f"Целевой формат {target} не поддерживается. "
                         f"Доступны: {', '.join(sorted(TABLE_OUTPUT_FORMATS))}")
    path = Path(src)
    if not path.is_file():
        raise FileNotFoundError(f"Файл не найден: {path}")
    ext = path.suffix.lower()

    if ext == ".xlsx" and target in {"csv", "tsv", "json"}:
        from openpyxl import load_workbook
        wb = load_workbook(path, read_only=True, data_only=True)
        try:
            if not (1 <= int(sheet) <= len(wb.sheetnames)):
                raise ValueError(f"Лист {sheet} не найден "
                                 f"(в книге {len(wb.sheetnames)} лист(ов))")
            ws = wb[wb.sheetnames[int(sheet) - 1]]
            # values_only=True: в read_only-режиме str(ячейка) даёт repr,
            # нужны сами значения
            rows = [[_table_cells(c) for c in row]
                    for row in ws.iter_rows(values_only=True)]
        finally:
            wb.close()
        # обрезаем пустые хвостовые колонки
        width = max((len(r) for r in rows if r), default=0)
        rows = [r + [""] * (width - len(r)) if r else [] for r in rows]
        out = Path(out_path) if out_path else (
            (Path(out_dir) / path.name) if out_dir else path).with_suffix(f".{target}")
        out.parent.mkdir(parents=True, exist_ok=True)
        if target in {"csv", "tsv"}:
            import csv as _csv
            with open(out, "w", newline="", encoding="utf-8-sig") as fh:
                writer = _csv.writer(fh, delimiter="\t" if target == "tsv" else ",")
                writer.writerows(rows)
        else:
            keys = rows[0] if rows else []
            objects = []
            for row in rows[1:]:
                objects.append({k: v for k, v in zip(keys, row) if k})
            out.write_text(json.dumps(objects, ensure_ascii=False, indent=2),
                           encoding="utf-8")
        log.info("Таблица %s (лист %d) -> %s: %d строк",
                 path.name, sheet, out, len(rows))
        return {"path": str(out), "rows": len(rows), "cols": width}

    if ext in {".csv", ".tsv"} and target in {"csv", "tsv"}:
        # CSV <-> TSV: тот же лист, другой разделитель (и нормализация BOM)
        records = _read_tabular_records(path)
        import csv as _csv
        out = Path(out_path) if out_path else (
            (Path(out_dir) / path.name) if out_dir else path).with_suffix(f".{target}")
        out.parent.mkdir(parents=True, exist_ok=True)
        with open(out, "w", newline="", encoding="utf-8-sig") as fh:
            writer = _csv.writer(fh, delimiter="\t" if target == "tsv" else ",")
            if records["keys"]:
                writer.writerow(records["keys"])
            writer.writerows(records["rows"])
        rows_total = len(records["rows"]) + (1 if records["keys"] else 0)
        log.info("Таблица %s -> %s: %d строк", path.name, target, rows_total)
        return {"path": str(out), "rows": rows_total,
                "cols": len(records["keys"]) if records["keys"] else
                        (len(records["rows"][0]) if records["rows"] else 0)}

    if ext in {".csv", ".tsv", ".json"} and target == "xlsx":
        records = _read_tabular_records(path)
        from openpyxl import Workbook
        wb = Workbook()
        ws = wb.active
        ws.title = "Data"
        keys = records["keys"]
        if keys:
            ws.append(keys)
        for row in records["rows"]:
            ws.append([_coerce_cell(c) for c in row])
        _autofit_columns(ws)
        out = Path(out_path) if out_path else (
            (Path(out_dir) / path.name) if out_dir else path).with_suffix(".xlsx")
        out.parent.mkdir(parents=True, exist_ok=True)
        wb.save(out)
        log.info("Таблица %s -> XLSX: %d строк", path.name, len(records["rows"]))
        return {"path": str(out), "rows": len(records["rows"]),
                "cols": len(keys) if keys else (len(records["rows"][0]) if records["rows"] else 0)}

    raise ValueError(
        f"Направление {ext or '?'} -> {target} не поддерживается: "
        "XLSX конвертируется в CSV/JSON, CSV/TSV/JSON — в XLSX")


def _detect_delimiter(sample: str) -> str:
    """Разделитель CSV/TSV по первой строке: ; , или табуляция — кто чаще."""
    counts = {";": sample.count(";"), "\t": sample.count("\t"),
              ",": sample.count(",")}
    best = max(counts, key=counts.get)
    return best if counts[best] else ","


def _coerce_cell(value):
    """
    Приведение строковой ячейки к числу при записи XLSX: целые — без
    ведущих нулей, дробные — с точкой или запятой. Всё остальное остаётся
    текстом (коды «007», артикулы и т.п. не ломаются).
    """
    if not isinstance(value, str):
        return value
    text = value.strip()
    if not text:
        return ""
    if text.lstrip("+-").isdigit():
        if str(int(text)) == text:               # без ведущих нулей
            return int(text)
        return value
    if "." in text or "," in text:
        try:
            return float(text.replace(",", "."))
        except ValueError:
            return value
    return value


def _read_tabular_records(path: Path) -> Dict[str, object]:
    """Читает CSV/TSV/JSON в {keys, rows}; JSON ждёт массив объектов или массивов."""
    import csv as _csv
    if path.suffix.lower() == ".json":
        data = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(data, dict):
            data = [data]
        if not isinstance(data, list) or not data:
            raise ValueError("JSON должен содержать непустой массив объектов "
                             "или массивов")
        if all(isinstance(item, dict) for item in data):
            keys: List[str] = []
            for item in data:
                for k in item:
                    if k not in keys:
                        keys.append(k)
            rows = [[_table_cells(item.get(k)) for k in keys] for item in data]
            return {"keys": keys, "rows": rows}
        if all(isinstance(item, (list, tuple)) for item in data):
            return {"keys": [], "rows": [[_table_cells(c) for c in item]
                                         for item in data]}
        raise ValueError("JSON должен быть массивом объектов или массивов")
    # файл может быть записан с BOM (utf-8-sig) — читаем с автоматическим снятием
    with open(path, newline="", encoding="utf-8-sig") as fh:
        first_line = fh.readline()
        delimiter = _detect_delimiter(first_line)
        fh.seek(0)
        rows = [row for row in _csv.reader(fh, delimiter=delimiter) if row]
    if not rows:
        raise ValueError("Файл таблицы пуст")
    return {"keys": rows[0], "rows": rows[1:]}


def _autofit_columns(ws) -> None:
    """Автоширина колонок XLSX по максимальной длине содержимого."""
    widths: Dict[int, int] = {}
    for row in ws.iter_rows():
        for cell in row:
            length = max(len(line) for line in str(cell.value or "").split("\n"))
            col = cell.column if isinstance(cell.column, int) else 1
            widths[col] = max(widths.get(col, 8), min(60, length + 2))
    for col, width in widths.items():
        ws.column_dimensions[ws.cell(row=1, column=col).column_letter].width = width

# ============================================================= СУБТИТРЫ ======
#
# Спринт 5 (0.3.0): конвертация форматов субтитров силами стандартной
# библиотеки — форматы текстовые, с таймкодами. SRT <-> VTT <-> SBV
# через внутреннее представление (старт, конец, текст реплики).

SUBTITLE_EXTS = {".srt", ".vtt", ".sbv"}
SUBTITLE_OUTPUT_FORMATS = {"srt", "vtt", "sbv"}


class SubtitleError(ValueError):
    """Файл субтитров не удалось разобрать."""


def _parse_ts(value: str, decimal_sep: str = ",") -> float:
    """'00:01:02,500' / '00:01:02.500' / '0:01:02.5' -> секунды."""
    value = value.strip().replace(decimal_sep, ".")
    parts = value.split(":")
    if len(parts) == 3:
        hh, mm, ss = parts
        return int(hh) * 3600 + int(mm) * 60 + float(ss)
    if len(parts) == 2:
        mm, ss = parts
        return int(mm) * 60 + float(ss)
    return float(value)


def _fmt_ts(seconds: float, decimal_sep: str = ",") -> str:
    """Секунды -> 'HH:MM:SS,mmm' (SRT/SBV) или 'HH:MM:SS.mmm' (VTT)."""
    seconds = max(0.0, float(seconds))
    total_ms = round(seconds * 1000)
    hh, rem = divmod(total_ms, 3_600_000)
    mm, rem = divmod(rem, 60_000)
    ss, ms = divmod(rem, 1000)
    return f"{hh:02d}:{mm:02d}:{ss:02d}{decimal_sep}{ms:03d}"


def _parse_subtitles(text: str, ext: str) -> List[Tuple[float, float, str]]:
    """
    Разбор файла субтитров в список (start_sec, end_sec, text).
    Форматы: SRT (номер + 'А --> B' через запятую), VTT (WEBVTT-заголовок,
    точки в таймкодах), SBV ('A,B' в одной строке — формат YouTube).
    """
    ext = ext.lower().lstrip(".")
    lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    cues: List[Tuple[float, float, str]] = []

    def add_cue(start: str, end: str, body: List[str]) -> None:
        body_text = "\n".join(body).strip("\n")
        if body_text.strip():
            cues.append((_parse_ts(start), _parse_ts(end), body_text))

    if ext == "sbv":
        i = 0
        while i < len(lines):
            line = lines[i].strip()
            if "," in line and ":" in line:
                start, _, end = line.partition(",")
                body: List[str] = []
                for j in range(i + 1, len(lines)):
                    if not lines[j].strip():
                        break
                    body.append(lines[j])
                add_cue(start, end, body)
                i += len(body) + 1
            else:
                i += 1
        return cues

    i = 0
    while i < len(lines):
        line = lines[i].strip()
        if "-->" in line:
            start, _, end = line.partition("-->")
            end = end.split()[0] if end.split() else end   # VTT: ' --> B align:..'
            body = []
            for j in range(i + 1, len(lines)):
                if not lines[j].strip():
                    break
                body.append(lines[j])
            add_cue(start, end, body)
            i += len(body) + 1
        else:
            i += 1
    if not cues:
        raise SubtitleError(
            "Не найдено ни одной реплики — проверьте, что файл содержит "
            "таймкоды SRT/VTT/SBV")
    return sorted(cues, key=lambda c: c[0])


def _serialize_subtitles(cues: List[Tuple[float, float, str]], ext: str) -> str:
    ext = ext.lower().lstrip(".")
    blocks: List[str] = []
    if ext == "vtt":
        blocks.append("WEBVTT")
    for n, (start, end, text) in enumerate(cues, start=1):
        if ext == "srt":
            blocks.append(str(n))
            blocks.append(f"{_fmt_ts(start)} --> {_fmt_ts(end)}")
        elif ext == "vtt":
            blocks.append(f"{_fmt_ts(start, '.')} --> {_fmt_ts(end, '.')}")
        else:                                            # sbv: 'A,B' в одной строке,
            blocks.append(f"{_fmt_ts(start, '.')},{_fmt_ts(end, '.')}")  # десятичная часть — точка
        blocks.append(text)
        blocks.append("")
    return "\n".join(blocks).rstrip() + "\n"


def convert_subtitle(src: PathLike, target: str = "vtt",
                     out_path: Optional[PathLike] = None,
                     out_dir: Optional[PathLike] = None) -> Path:
    """
    Конвертация субтитров: SRT -> VTT (веб-плееры), VTT -> SRT, SRT/VTT ->
    SBV (формат YouTube) и обратные направления. Таймкоды сохраняются
    с точностью до миллисекунды, нумерация реплик пересчитывается.
    """
    target = str(target).lower().strip(".")
    if target not in SUBTITLE_OUTPUT_FORMATS:
        raise ValueError(f"Целевой формат {target} не поддерживается. "
                         f"Доступны: {', '.join(sorted(SUBTITLE_OUTPUT_FORMATS))}")
    path = Path(src)
    if not path.is_file():
        raise FileNotFoundError(f"Файл не найден: {path}")
    if path.suffix.lower() not in SUBTITLE_EXTS:
        raise ValueError(f"«{path.suffix}» не похож на файл субтитров "
                         f"(поддерживаются: {', '.join(sorted(SUBTITLE_EXTS))})")
    cues = _parse_subtitles(path.read_text(encoding="utf-8-sig"), path.suffix)
    out = Path(out_path) if out_path else (
        (Path(out_dir) / path.name) if out_dir else path).with_suffix(f".{target}")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(_serialize_subtitles(cues, target), encoding="utf-8")
    log.info("Субтитры %s -> %s: %d реплик", path.name, target, len(cues))
    return out

# -*- coding: utf-8 -*-
"""
pdfLite — PDF-операции без PyMuPDF (0.5.0): Android и любые сборки без fitz.

Подмножество ядра на чистых библиотеках:
  * pypdf — слияние, диапазоны, удаление страниц, поворот (относительный,
    как в fitz-версии), лёгкое сжатие;
  * pypdfium2 — рендер страниц в изображения (pdf_to_images, OCR-вход
    на Android) и сборка PDF из картинок (images_to_pdf, сжатие
    medium/strong = перерендер страниц, как в fitz-версии).

pypdfium2 распространяет Android-wheel только для arm64-v8a и
armeabi-v7a: на x86-сборке рендер недоступен, и соответствующие функции
сообщают об этом понятной ошибкой. searchable_pdf и книги/документы в PDF
(docx_to_pdf) на pypdfium2 не воспроизводятся — они остаются на PyMuPDF.
"""
from __future__ import annotations

import io
import logging
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple, Union

from PIL import Image, ImageOps
from pypdf import PdfReader, PdfWriter

try:                                    # Android-wheel есть не для всех ABI
    import pypdfium2 as pdfium
except Exception:                       # pragma: no cover — только Android x86
    pdfium = None

log = logging.getLogger("pdfLite")

PathLike = Union[str, Path]


def _require_pdfium() -> None:
    if pdfium is None:
        raise RuntimeError(
            "Рендер PDF недоступен на этом устройстве: в сборке нет pypdfium2")


def _reader(src: PathLike, password: Optional[str] = None) -> PdfReader:
    """PdfReader со снятой защитой (пароль обязателен для шифрованных файлов)."""
    reader = PdfReader(str(src))
    if reader.is_encrypted:
        if not password or reader.decrypt(password) == 0:
            raise ValueError("PDF защищён паролем — укажите правильный пароль")
    return reader


def _writer_from(reader: PdfReader, pages: Optional[Sequence[int]] = None) -> PdfWriter:
    writer = PdfWriter()
    targets = range(len(reader.pages)) if pages is None else pages
    for index in targets:
        writer.add_page(reader.pages[int(index)])
    return writer


def _save(writer: PdfWriter, out: Path, *, compress: bool = True) -> None:
    if compress and hasattr(writer, "compress_identical_objects"):
        try:
            writer.compress_identical_objects(remove_duplicates=True,
                                              remove_orphans=True)
        except Exception as exc:                    # не критично для результата
            log.debug("compress_identical_objects не сработал: %s", exc)
    with open(out, "wb") as fh:
        writer.write(fh)


def merge_pdfs(sources: Sequence[PathLike], out_path: PathLike,
               password: Optional[str] = None) -> Path:
    """Слияние нескольких PDF в один (порядок = порядок списка)."""
    if len(sources) < 2:
        raise ValueError("Для объединения нужно минимум два PDF-файла")
    writer = PdfWriter()
    for src in sources:
        writer.append(_reader(src, password))
    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    _save(writer, out)
    log.info("Объединено %d файлов -> %s (pdfLite)", len(sources), out)
    return out


def split_pdf(src: PathLike, out_dir: Optional[PathLike] = None,
              ranges: Optional[str] = None,
              password: Optional[str] = None) -> List[Path]:
    """
    Разделение PDF: ranges=None — каждый лист в отдельный файл (<имя>_p001.pdf);
    ranges='1-3,5' — каждый диапазон в свой файл (<имя>_part01.pdf).
    """
    from .coreConverter import _parse_ranges        # лениво: без цикла импорта

    reader = _reader(src, password)
    out = Path(out_dir) if out_dir else Path(src).parent
    out.mkdir(parents=True, exist_ok=True)
    stem = Path(src).stem
    total = len(reader.pages)
    created: List[Path] = []

    if ranges is None:
        for i in range(total):
            writer = _writer_from(reader, [i])
            path = out / f"{stem}_p{i + 1:03d}.pdf"
            _save(writer, path)
            created.append(path)
    else:
        for n, chunk in enumerate(_parse_ranges(ranges, total), start=1):
            writer = _writer_from(reader, chunk)
            path = out / f"{stem}_part{n:02d}.pdf"
            _save(writer, path)
            created.append(path)
    log.info("PDF разделён на %d частей -> %s (pdfLite)", len(created), out)
    return created


def delete_pages(src: PathLike, pages: Union[str, Sequence[int]],
                 out_path: PathLike, password: Optional[str] = None) -> Path:
    """Удаление страниц: pages='1,3-5' (1-базные) или список 0-базных индексов."""
    from .coreConverter import _pages_arg           # лениво: без цикла импорта

    reader = _reader(src, password)
    total = len(reader.pages)
    doomed = set(_pages_arg(pages, total))
    keep = [i for i in range(total) if i not in doomed]
    if not keep:
        raise ValueError("Нельзя удалить все страницы документа")
    writer = _writer_from(reader, keep)
    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    _save(writer, out)
    log.info("Удалено страниц: %d, осталось %d -> %s (pdfLite)",
             len(doomed), len(keep), out)
    return out


def rotate_pages(src: PathLike, out_path: PathLike, angle: int = 90,
                 pages: Union[None, str, Sequence[int]] = None,
                 password: Optional[str] = None) -> Path:
    """Поворот страниц на 90/180/270 (angle=-90 эквивалентен 270)."""
    from .coreConverter import _pages_arg           # лениво: без цикла импорта

    if angle % 90 != 0:
        raise ValueError("Угол поворота должен быть кратен 90")
    reader = _reader(src, password)
    total = len(reader.pages)
    targets = {int(i) for i in _pages_arg(pages, total)}
    writer = _writer_from(reader)                # копия страниц в writer
    for index in targets:
        writer.pages[index].rotate(angle)        # относительный, как в fitz
    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    _save(writer, out)
    log.info("Поворот на %d° применён -> %s (pdfLite)", angle, out)
    return out


def compress_pdf(src: PathLike, out_path: PathLike, level: str = "medium",
                 password: Optional[str] = None) -> Dict[str, float]:
    """
    Сжатие PDF (pdfLite). level='light' — оптимизация без перерендера;
    'medium'/'strong' — страницы перерисовываются в изображение (120/96 dpi,
    JPEG 80/65) и документ собирается заново, как в fitz-версии.
    Возвращает статистику {in_mb, out_mb, ratio}.
    """
    src_path, out = Path(src), Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    in_mb = src_path.stat().st_size / 1048576

    if level == "light":
        reader = _reader(src_path, password)
        writer = PdfWriter(clone_from=reader)
        try:                                        # сжатие потоков содержимого
            for page in writer.pages:
                page.compress_content_streams(level=9)
        except Exception as exc:
            log.debug("compress_content_streams не сработал: %s", exc)
        _save(writer, out, compress=True)
    else:
        from .coreConverter import COMPRESS_LEVELS
        if level not in COMPRESS_LEVELS:
            raise ValueError(f"level должен быть одним из {list(COMPRESS_LEVELS)}")
        spec = COMPRESS_LEVELS[level]
        dpi, quality = (spec if spec else (150, 85))
        _require_pdfium()
        images = _render_all(src_path, dpi=dpi, password=password)
        _build_pdf_from_images(images, out, quality=quality)
    out_mb = out.stat().st_size / 1048576
    stats = {"in_mb": round(in_mb, 3), "out_mb": round(out_mb, 3),
             "ratio": round(out_mb / in_mb, 3) if in_mb else 1.0}
    log.info("Сжатие PDF (%s, pdfLite): %.2f МБ -> %.2f МБ", level, in_mb, out_mb)
    return stats


def _render_all(src: PathLike, dpi: int = 150,
                password: Optional[str] = None) -> List[Image.Image]:
    """Все страницы документа как PIL-изображения (pypdfium2)."""
    _require_pdfium()
    images: List[Image.Image] = []
    with pdfium.PdfDocument(str(src), password=password or "") as doc:
        for page in doc:
            pil = page.render(scale=dpi / 72).to_pil()
            images.append(pil)
    return images


def iter_pdf_pages(src: PathLike, dpi: int = 150,
                   password: Optional[str] = None):
    """
    Генератор (изображение страницы, встроенный текст) для OCR-входа на
    Android: pdfium умеет извлекать текстовый слой, поэтому правило
    «OCR только если текста нет» работает и без fitz.
    """
    _require_pdfium()
    with pdfium.PdfDocument(str(src), password=password or "") as doc:
        for page in doc:
            text = page.get_textpage().get_text_bounded() or ""
            yield page.render(scale=dpi / 72).to_pil(), text.strip()


def render_page(src: PathLike, index: int = 0, dpi: int = 150,
                password: Optional[str] = None) -> Tuple[Image.Image, str]:
    """
    Страница PDF как изображение + встроенный текст страницы (может быть
    пустым). Используется OCR-веткой Android: pdfium умеет извлекать
    текстовый слой, поэтому «OCR только если текста нет» работает и без fitz.
    """
    _require_pdfium()
    with pdfium.PdfDocument(str(src), password=password or "") as doc:
        page = doc[int(index)]
        text = page.get_textpage().get_text_bounded() or ""
        pil = page.render(scale=dpi / 72).to_pil()
    return pil, text.strip()


def pdf_to_images(src: PathLike, out_dir: Optional[PathLike] = None,
                  fmt: str = "png", dpi: int = 150,
                  pages: Union[None, str, Sequence[int]] = None,
                  password: Optional[str] = None) -> List[Path]:
    """Рендер страниц PDF в PNG/JPG/WEBP (<имя>_p001.png и т.д.)."""
    from .coreConverter import _pages_arg           # лениво: без цикла импорта

    fmt = fmt.lower().strip(".")
    if fmt not in {"png", "jpg", "jpeg", "webp"}:
        raise ValueError("Поддерживаются форматы png, jpg, webp")
    _require_pdfium()
    src_path = Path(src)
    out = Path(out_dir) if out_dir else src_path.parent / src_path.stem
    out.mkdir(parents=True, exist_ok=True)
    stem, ext = src_path.stem, "jpg" if fmt == "jpeg" else fmt
    created: List[Path] = []

    with pdfium.PdfDocument(str(src_path), password=password or "") as doc:
        total = len(doc)
        for index in _pages_arg(pages, total):
            pil = doc[int(index)].render(scale=dpi / 72).to_pil()
            path = out / f"{stem}_p{index + 1:03d}.{ext}"
            pil.save(path, quality=90)
            created.append(path)
    log.info("PDF -> %d изображений (%d dpi, pdfLite)", len(created), dpi)
    return created


def _build_pdf_from_images(images: Sequence[Image.Image], out: Path,
                           quality: int = 88) -> None:
    """Сборка PDF: лист = картинка в полный размер (pypdfium2 raw API)."""
    import ctypes

    import pypdfium2.raw as pdfium_c

    doc = pdfium.PdfDocument.new()
    try:
        for page_number, image in enumerate(images):
            rgba = ImageOps.exif_transpose(image).convert("RGBA")
            width, height = rgba.size
            page = doc.new_page(width, height)
            buffer = rgba.tobytes()
            bitmap = pdfium_c.FPDFBitmap_CreateEx(
                width, height, pdfium_c.FPDFBitmap_BGRA, buffer, width * 4)
            image_obj = pdfium_c.FPDFPageObj_NewImageObj(doc.raw)
            # pdfium >=6: FPDFImageObj_SetBitmap принимает массив FPDF_PAGE
            pages_arr = (pdfium_c.FPDF_PAGE * 1)(page.raw)
            if not pdfium_c.FPDFImageObj_SetBitmap(pages_arr, 1,
                                                   image_obj, bitmap):
                raise RuntimeError("FPDFImageObj_SetBitmap не сработал")
            # матрица на всю страницу; d<0/f=h — Y-флип (pdfium снизу вверх)
            pdfium_c.FPDFPageObj_Transform(image_obj,
                                           float(width), 0.0, 0.0,
                                           float(-height), 0.0, float(height))
            pdfium_c.FPDFPage_InsertObject(page.raw, image_obj)
            if not pdfium_c.FPDFPage_GenerateContent(page.raw):
                raise RuntimeError("FPDFPage_GenerateContent не сработал")
        doc.save(str(out))
    finally:
        doc.close()


def images_to_pdf(sources: Sequence[PathLike], out_path: PathLike) -> Path:
    """Картинки (PNG/JPG/WEBP/BMP/TIFF/SVG/...) -> один PDF, лист = картинка."""
    if not sources:
        raise ValueError("Не передано ни одного изображения")
    images: List[Image.Image] = []
    for src in sources:
        path = Path(src)
        if not path.is_file():
            raise FileNotFoundError(f"Файл не найден: {path}")
        if path.suffix.lower() == ".svg":
            raise RuntimeError(
                "SVG недоступен на этом устройстве: в сборке нет cairosvg")
        images.append(Image.open(path))
    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    _build_pdf_from_images(images, out)
    log.info("Собран PDF из %d картинок -> %s (pdfLite)", len(images), out)
    return out

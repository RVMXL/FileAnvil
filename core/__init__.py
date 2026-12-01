# -*- coding: utf-8 -*-
"""
core — встроенное ядро конвертации (работает офлайн).

Публичный API Спринта 1 реэкспортируется здесь, чтобы GUI и кли runner
импортировали операции коротко: `from core import merge_pdfs, ...`.
"""
from core.coreConverter import (
    NeedsModuleError,
    compress_image,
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

__all__ = [
    "NeedsModuleError",
    "merge_pdfs",
    "split_pdf",
    "delete_pages",
    "rotate_pages",
    "compress_pdf",
    "pdf_to_images",
    "images_to_pdf",
    "protect_pdf",
    "decrypt_pdf",
    "convert_image",
    "resize_image",
    "compress_image",
    "extract_text_from_image_or_pdf",
]

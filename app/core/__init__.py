# -*- coding: utf-8 -*-
"""
core — встроенное ядро конвертации (работает офлайн).

Публичный API Спринтов 1 и 5 реэкспортируется здесь, чтобы GUI и cliRunner
импортировали операции коротко: `from app.core import merge_pdfs, ...`.
"""
from .coreConverter import (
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

__all__ = [
    "NeedsModuleError",
    "SubtitleError",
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
    "docs_to_pdf",
    "images_to_animation",
    "convert_table",
    "convert_subtitle",
]

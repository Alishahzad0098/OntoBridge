"""Rasterize the requested PDF page into inert image bytes in the parser subprocess."""

import pymupdf
from backend.connectors.policy import InputError


def pdf_page(raw, number):
    with pymupdf.open(stream=raw, filetype="pdf") as pdf:
        if pdf.needs_pass or not 1 <= number <= min(len(pdf), 200):
            raise InputError("Page unavailable.")
        page = pdf[number - 1]
        width, height = page.rect.width, page.rect.height
        if min(width, height) <= 0:
            raise InputError("Invalid page dimensions.")
        scale = min(1.6, 1200 / width, 1600 / height)
        return page.get_pixmap(
            matrix=pymupdf.Matrix(scale, scale), colorspace=pymupdf.csRGB, alpha=False
        ).tobytes("png")

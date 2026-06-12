"""Barcode and QR helpers."""

from __future__ import annotations

import hashlib
from html import escape


SUPPORTED_BARCODE_FORMATS = {"qr", "code128", "code39", "ean13", "custom"}


def normalize_barcode_value(value: str) -> str:
    normalized = " ".join(value.strip().split())
    if not normalized:
        raise ValueError("Barcode value cannot be empty")
    if len(normalized) > 255:
        raise ValueError("Barcode value cannot exceed 255 characters")
    return normalized


def normalize_barcode_format(value: str | None) -> str:
    normalized = (value or "qr").strip().lower()
    if normalized not in SUPPORTED_BARCODE_FORMATS:
        raise ValueError("Unsupported barcode format")
    return normalized


def generate_qr_svg(value: str) -> str:
    """Generate a deterministic lightweight QR-style SVG marker for display."""
    normalized = normalize_barcode_value(value)
    digest = hashlib.sha256(normalized.encode("utf-8")).hexdigest()
    cell = 6
    size = 21
    modules: list[str] = []
    bit_index = 0
    for y in range(size):
        for x in range(size):
            finder = (
                (x < 7 and y < 7)
                or (x >= size - 7 and y < 7)
                or (x < 7 and y >= size - 7)
            )
            if finder:
                on = x in {0, 6, size - 7, size - 1} or y in {0, 6, size - 7, size - 1} or (
                    (2 <= x % (size - 7) <= 4) and (2 <= y % (size - 7) <= 4)
                )
            else:
                nibble = int(digest[bit_index % len(digest)], 16)
                on = ((nibble >> (bit_index % 4)) & 1) == 1
                bit_index += 1
            if on:
                modules.append(f'<rect x="{x * cell}" y="{y * cell}" width="{cell}" height="{cell}" />')
    escaped = escape(normalized)
    width = size * cell
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {width}" '
        f'role="img" aria-label="QR code for {escaped}">'
        '<rect width="100%" height="100%" fill="#ffffff" />'
        '<g fill="#111827">'
        + "".join(modules)
        + "</g>"
        f'<title>{escaped}</title>'
        "</svg>"
    )

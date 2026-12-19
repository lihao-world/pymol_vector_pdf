# -*- coding: utf-8 -*-
"""Dependency-free PNG tonal quantisation for faithful VTracer tracing.

VTracer collapses a smooth continuous gradient into a single average-colour
path. Quantising each RGB channel to a regular grid (round-to-nearest, never
floor) turns smooth shading into discrete tonal bands first, so VTracer traces
every band as a real layer instead of flattening it. Rounding is unbiased and
pure background colours (e.g. 255) stay exact; alpha is left untouched.

Only 8-bit RGB/RGBA non-interlaced PNG files are handled (PyMOL and Pillow
both write that format). Unsupported PNGs raise :class:`UnsupportedPngError`
so the caller can fall back to tracing the original image unchanged.
"""

from __future__ import annotations

import struct
import zlib
from pathlib import Path

_PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"


class UnsupportedPngError(ValueError):
    """Raised when a PNG cannot be quantised by the stdlib reader."""


def quantize_channel(value: int, step: int) -> int:
    """Round one 0-255 channel value to the nearest multiple of *step* (clamped)."""
    if step <= 1:
        return max(0, min(255, int(value)))
    rounded = ((int(value) + step // 2) // step) * step
    return max(0, min(255, rounded))


def _translation_table(step: int) -> bytes:
    return bytes(quantize_channel(value, step) for value in range(256))


def _read_chunks(data: bytes):
    pos = 8
    while pos + 8 <= len(data):
        length = struct.unpack(">I", data[pos:pos + 4])[0]
        kind = data[pos + 4:pos + 8]
        payload = data[pos + 8:pos + 8 + length]
        pos += 12 + length
        yield kind, payload


def _write_chunk(out: bytearray, kind: bytes, payload: bytes) -> None:
    out += struct.pack(">I", len(payload)) + kind + payload
    out += struct.pack(">I", zlib.crc32(kind + payload) & 0xFFFFFFFF)


def _unfilter(raw: bytes, width: int, height: int, bpp: int) -> list[bytearray]:
    stride = width * bpp
    expected = height * (stride + 1)
    if len(raw) < expected:
        raise UnsupportedPngError("PNG image data is truncated")
    rows: list[bytearray] = []
    prev = bytearray(stride)
    pos = 0
    for _ in range(height):
        ftype = raw[pos]
        pos += 1
        row = bytearray(raw[pos:pos + stride])
        pos += stride
        if ftype == 0:
            pass
        elif ftype == 1:
            for i in range(bpp, stride):
                row[i] = (row[i] + row[i - bpp]) & 255
        elif ftype == 2:
            for i in range(stride):
                row[i] = (row[i] + prev[i]) & 255
        elif ftype == 3:
            for i in range(bpp):
                row[i] = (row[i] + (prev[i] >> 1)) & 255
            for i in range(bpp, stride):
                row[i] = (row[i] + ((row[i - bpp] + prev[i]) >> 1)) & 255
        elif ftype == 4:
            for i in range(bpp):
                row[i] = (row[i] + prev[i]) & 255
            for i in range(bpp, stride):
                a = row[i - bpp]
                b = prev[i]
                c = prev[i - bpp]
                p = a + b - c
                pa = p - a
                pb = p - b
                pc = p - c
                if pa < 0:
                    pa = -pa
                if pb < 0:
                    pb = -pb
                if pc < 0:
                    pc = -pc
                if pa <= pb and pa <= pc:
                    predictor = a
                elif pb <= pc:
                    predictor = b
                else:
                    predictor = c
                row[i] = (row[i] + predictor) & 255
        else:
            raise UnsupportedPngError(f"Unsupported PNG filter type {ftype}")
        rows.append(row)
        prev = row
    return rows


def quantize_png(src: str | Path, dst: str | Path, step: int) -> None:
    """Write a copy of 8-bit RGB/RGBA PNG *src* with RGB channels snapped to *step*."""
    data = Path(src).read_bytes()
    if not data.startswith(_PNG_SIGNATURE):
        raise UnsupportedPngError("Not a PNG file")
    width = height = 0
    bit_depth = color_type = interlace = -1
    idat = bytearray()
    for kind, payload in _read_chunks(data):
        if kind == b"IHDR":
            if len(payload) != 13:
                raise UnsupportedPngError("Invalid PNG header")
            width, height, bit_depth, color_type, _comp, _filt, interlace = struct.unpack(
                ">IIBBBBB", payload
            )
        elif kind == b"IDAT":
            idat += payload
        elif kind == b"IEND":
            break
    if width <= 0 or height <= 0:
        raise UnsupportedPngError("PNG has invalid dimensions")
    if bit_depth != 8 or color_type not in (2, 6) or interlace != 0:
        raise UnsupportedPngError(
            f"Unsupported PNG format (bit depth {bit_depth}, colour type {color_type}, interlace {interlace})"
        )
    try:
        raw = zlib.decompress(bytes(idat))
    except zlib.error as exc:
        raise UnsupportedPngError(f"Invalid PNG image data: {exc}") from exc

    bpp = 3 if color_type == 2 else 4
    rows = _unfilter(raw, width, height, bpp)
    table = _translation_table(step)

    encoded_rows = bytearray()
    if color_type == 2:
        for row in rows:
            encoded_rows.append(0)
            encoded_rows += row.translate(table)
    else:
        # Quantise R, G and B in C-speed translate calls; keep alpha untouched.
        for row in rows:
            out_row = bytearray(len(row))
            out_row[0::4] = row[0::4].translate(table)
            out_row[1::4] = row[1::4].translate(table)
            out_row[2::4] = row[2::4].translate(table)
            out_row[3::4] = row[3::4]
            encoded_rows.append(0)
            encoded_rows += out_row

    png = bytearray(_PNG_SIGNATURE)
    ihdr = struct.pack(">IIBBBBB", width, height, 8, color_type, 0, 0, 0)
    _write_chunk(png, b"IHDR", ihdr)
    _write_chunk(png, b"IDAT", zlib.compress(bytes(encoded_rows), 6))
    _write_chunk(png, b"IEND", b"")
    Path(dst).write_bytes(bytes(png))

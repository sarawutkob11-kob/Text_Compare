# -*- coding: utf-8 -*-
"""Pixel helpers for the visual-fidelity Robot suite (standard library only, no tkinter, no PIL).

* ``decode_png`` / ``encode_png``: 8-bit PNG reader/writer (all colour types, no interlace).
* ``Img``: an RGB raster with ``px``/``crop``/``block_means``.
* colour helpers and ``compare_images`` (tolerant whole-image comparison, block based so that
  font-rendering differences do not count).
* ``write_pair_html``: the mockup next to the app screenshot at CSS width 1200.

Nothing here reads user data.
"""
import base64
import struct
import zlib


class Img:
    def __init__(self, width, height, data):
        self.w, self.h, self.data = width, height, data  # data: RGB bytes, row major

    def px(self, x, y):
        if not (0 <= x < self.w and 0 <= y < self.h):
            raise IndexError(f"pixel ({x},{y}) outside {self.w}x{self.h}")
        i = (y * self.w + x) * 3
        return self.data[i], self.data[i + 1], self.data[i + 2]

    def crop(self, x, y, w, h):
        x0, y0 = max(0, x), max(0, y)
        x1, y1 = min(self.w, x + w), min(self.h, y + h)
        rows = [self.data[(r * self.w + x0) * 3:(r * self.w + x1) * 3] for r in range(y0, y1)]
        return Img(x1 - x0, y1 - y0, b"".join(rows))

    def block_means(self, block):
        """Mean colour of every block x block cell (float block allowed) -> (cols, rows, list)."""
        cols, rows = int(self.w // block), int(self.h // block)
        out = []
        for by in range(rows):
            y0, y1 = int(by * block), int((by + 1) * block)
            for bx in range(cols):
                x0, x1 = int(bx * block), int((bx + 1) * block)
                r = g = b = n = 0
                for y in range(y0, y1):
                    base = (y * self.w + x0) * 3
                    seg = self.data[base:base + (x1 - x0) * 3]
                    r += sum(seg[0::3])
                    g += sum(seg[1::3])
                    b += sum(seg[2::3])
                    n += x1 - x0
                out.append((r / n, g / n, b / n))
        return cols, rows, out


def _block_modes(self, block):
    """Most frequent colour of every block x block cell: text/antialiasing do not move it, a wrong
    fill, a missing card or a shifted band does."""
    from collections import Counter

    cols, rows = int(self.w // block), int(self.h // block)
    out = []
    for by in range(rows):
        y0, y1 = int(by * block), int((by + 1) * block)
        for bx in range(cols):
            x0, x1 = int(bx * block), int((bx + 1) * block)
            cnt = Counter()
            for y in range(y0, y1):
                base = (y * self.w + x0) * 3
                seg = self.data[base:base + (x1 - x0) * 3]
                cnt.update(zip(seg[0::3], seg[1::3], seg[2::3]))
            out.append(cnt.most_common(1)[0][0])
    return cols, rows, out


Img.block_modes = _block_modes


def _paeth(a, b, c):
    p = a + b - c
    pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
    return a if pa <= pb and pa <= pc else (b if pb <= pc else c)


def decode_png(path):
    with open(path, "rb") as f:
        raw = f.read()
    if raw[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError(f"{path} is not a PNG")
    pos, idat, plte, trns = 8, [], b"", b""
    width = height = depth = ctype = interlace = 0
    while pos < len(raw):
        n, kind = struct.unpack(">I4s", raw[pos:pos + 8])
        body = raw[pos + 8:pos + 8 + n]
        pos += 12 + n
        if kind == b"IHDR":
            width, height, depth, ctype, _c, _f, interlace = struct.unpack(">IIBBBBB", body)
        elif kind == b"PLTE":
            plte = body
        elif kind == b"IDAT":
            idat.append(body)
        elif kind == b"tRNS":
            trns = body
    if depth != 8 or interlace:
        raise ValueError("only 8-bit non-interlaced PNG is supported")
    chans = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}[ctype]
    stride = width * chans
    data = zlib.decompress(b"".join(idat))
    rows, prev = [], bytearray(stride)
    p = 0
    for _ in range(height):
        ft = data[p]
        line = bytearray(data[p + 1:p + 1 + stride])
        p += 1 + stride
        if ft == 1:
            for i in range(chans, stride):
                line[i] = (line[i] + line[i - chans]) & 255
        elif ft == 2:
            for i in range(stride):
                line[i] = (line[i] + prev[i]) & 255
        elif ft == 3:
            for i in range(stride):
                left = line[i - chans] if i >= chans else 0
                line[i] = (line[i] + ((left + prev[i]) >> 1)) & 255
        elif ft == 4:
            for i in range(stride):
                left = line[i - chans] if i >= chans else 0
                ul = prev[i - chans] if i >= chans else 0
                line[i] = (line[i] + _paeth(left, prev[i], ul)) & 255
        rows.append(line)
        prev = line
    out = bytearray(width * height * 3)
    for y, line in enumerate(rows):
        o = y * width * 3
        if ctype == 2:
            out[o:o + width * 3] = line
        elif ctype == 6:  # flatten alpha on white
            for x in range(width):
                a = line[x * 4 + 3]
                for k in range(3):
                    out[o + x * 3 + k] = (line[x * 4 + k] * a + 255 * (255 - a)) // 255
        elif ctype == 0:
            for x in range(width):
                out[o + x * 3:o + x * 3 + 3] = bytes((line[x],) * 3)
        elif ctype == 4:
            for x in range(width):
                a = line[x * 2 + 1]
                v = (line[x * 2] * a + 255 * (255 - a)) // 255
                out[o + x * 3:o + x * 3 + 3] = bytes((v,) * 3)
        elif ctype == 3:
            for x in range(width):
                i = line[x]
                out[o + x * 3:o + x * 3 + 3] = plte[i * 3:i * 3 + 3]
    return Img(width, height, bytes(out))


def encode_png(img, path):
    stride = img.w * 3
    raw = b"".join(b"\x00" + img.data[r * stride:(r + 1) * stride] for r in range(img.h))

    def chunk(kind, body):
        return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body) & 0xFFFFFFFF)

    png = (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", img.w, img.h, 8, 2, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(raw, 6)) + chunk(b"IEND", b""))
    with open(path, "wb") as f:
        f.write(png)


# ------------------------------------------------------------------ colours
def hex_rgb(value):
    value = value.strip().lstrip("#")
    return int(value[0:2], 16), int(value[2:4], 16), int(value[4:6], 16)


def rgb_hex(c):
    return "#%02X%02X%02X" % tuple(int(round(v)) for v in c)


def dist(a, b):
    """Largest per-channel difference (0-255)."""
    return max(abs(a[0] - b[0]), abs(a[1] - b[1]), abs(a[2] - b[2]))


def close(c, expected_hex, tol=3):
    return dist(c, hex_rgb(expected_hex)) <= tol


def count_close(img, box, expected_hex, tol=3):
    """How many pixels inside box=(x,y,w,h) are within tol of the colour."""
    x, y, w, h = box
    sub = img.crop(x, y, w, h)
    e = hex_rgb(expected_hex)
    d = sub.data
    n = 0
    for i in range(0, len(d), 3):
        if abs(d[i] - e[0]) <= tol and abs(d[i + 1] - e[1]) <= tol and abs(d[i + 2] - e[2]) <= tol:
            n += 1
    return n


def dominant(img, box):
    """Most frequent colour inside box (exact match)."""
    x, y, w, h = box
    sub = img.crop(x, y, w, h)
    counts = {}
    d = sub.data
    for i in range(0, len(d), 3):
        k = (d[i], d[i + 1], d[i + 2])
        counts[k] = counts.get(k, 0) + 1
    if not counts:
        raise ValueError(f"empty box {box}")
    k = max(counts, key=counts.get)
    return k, counts[k] / (len(d) // 3)


def farthest_from(img, box, bg):
    """Pixel inside box that is farthest from colour bg (the 'ink' colour of a text)."""
    x, y, w, h = box
    sub = img.crop(x, y, w, h)
    d = sub.data
    best, bd = None, -1
    for i in range(0, len(d), 3):
        c = (d[i], d[i + 1], d[i + 2])
        s = abs(c[0] - bg[0]) + abs(c[1] - bg[1]) + abs(c[2] - bg[2])
        if s > bd:
            best, bd = c, s
    return best


# --------------------------------------------------------------- comparison
def compare_images(app, mock, scale, block_logical=8, cell_tol=12):
    """Block-wise comparison tolerant to font rendering (dominant colour per cell).

    The app image is in physical pixels (logical * scale); the mockup is at 1 px = 1 logical px.
    Both are cut into the same grid of ``block_logical`` x ``block_logical`` logical-px cells; a cell
    differs when its dominant colours differ by more than ``cell_tol`` in any channel (text never
    changes the dominant colour, a wrong fill or a shifted band does).
    Returns dict(ratio, bad, total, cols, rows, bad_cells).
    """
    cols = min(int(mock.w // block_logical), int(app.w // (block_logical * scale)))
    rows = min(int(mock.h // block_logical), int(app.h // (block_logical * scale)))
    a_cols, a_rows, a = app.block_modes(block_logical * scale)
    m_cols, m_rows, m = mock.block_modes(block_logical)
    bad_cells, total = [], 0
    for r in range(rows):
        for c in range(cols):
            ca, cm = a[r * a_cols + c], m[r * m_cols + c]
            total += 1
            if dist(ca, cm) > cell_tol:
                bad_cells.append((c, r, rgb_hex(ca), rgb_hex(cm)))
    return {"ratio": len(bad_cells) / max(1, total), "bad": len(bad_cells), "total": total,
            "cols": cols, "rows": rows, "bad_cells": bad_cells}


def diff_image(app, mock, scale, block_logical=8):
    """Mockup-sized image where mismatching cells are tinted red (for the pair page)."""
    out = bytearray(mock.data)
    a_cols, _ar, a = app.block_modes(block_logical * scale)
    m_cols, m_rows, m = mock.block_modes(block_logical)
    rows = min(m_rows, int(app.h // (block_logical * scale)))
    cols = min(m_cols, a_cols)
    for r in range(rows):
        for c in range(cols):
            if dist(a[r * a_cols + c], m[r * m_cols + c]) > 12:
                for y in range(r * block_logical, (r + 1) * block_logical):
                    for x in range(c * block_logical, (c + 1) * block_logical):
                        i = (y * mock.w + x) * 3
                        out[i] = min(255, out[i] // 2 + 128)
                        out[i + 1] //= 2
                        out[i + 2] //= 2
    return Img(mock.w, mock.h, bytes(out))


def write_pair_html(path, title, mock_png, app_png, note=""):
    """Page with the mockup and the app image side by side at CSS width 1200 (images inlined)."""
    def inline(p):
        with open(p, "rb") as f:
            return "data:image/png;base64," + base64.b64encode(f.read()).decode("ascii")

    html = (f"<!doctype html><meta charset='utf-8'><title>{title}</title>"
            "<body style='font-family:Segoe UI,sans-serif;background:#ddd;margin:16px'>"
            f"<h2>{title}</h2><p>{note}</p>"
            "<div style='display:flex;gap:16px;align-items:flex-start'>"
            f"<div><b>Mockup</b><br><img style='width:1200px;border:1px solid #888' src='{inline(mock_png)}'></div>"
            f"<div><b>App</b><br><img style='width:1200px;border:1px solid #888' src='{inline(app_png)}'></div>"
            "</div></body>")
    with open(path, "w", encoding="utf-8") as f:
        f.write(html)

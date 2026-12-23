"""rounded_png fast path must give the same pixels as the original per-pixel renderer.

Digests were taken from the renderer before the fast path existed (pure function, no Tk)."""
import hashlib
import zlib

import pytest

import text_compare_tool_new as t

RAW = {
    "1100x90x3x1": "dab195eae3858be178d0f0eb2132704f",
    "1600x120x3x1": "3a09aba05a3fda2895c4207418563fe0",
    "2400x150x3x1": "dfd7b6c3f747908b06f709139b463f2a",
    "1650x135x5x2": "dc98eea7209ded1be1f20b148954feee",
    "300x40x3x1": "3a0e9ae4295bc73e295e91092af1506a",
    "c0": "9531ad9ae303ae631e13ba70d28eac9f",
    "c1": "b81a203cf9ee7bf01de8df9d926fef2b",
    "c2": "2201b34fcfc9088449fe24ac2f4df73b",
    "c3": "fc1760e7ae1eea2beff40130d6ada75d",
    "c4": "dd131f94cef10679f4d3eeae1c2cdb59"
}

SHAPES = {
    "1100x90x3x1": (1100, 90, 3, 1), "1600x120x3x1": (1600, 120, 3, 1),
    "2400x150x3x1": (2400, 150, 3, 1), "1650x135x5x2": (1650, 135, 5, 2),
    "300x40x3x1": (300, 40, 3, 1),
}
CFGS = [
    dict(width=34, height=34, radius=3, fill="#FFFFFF", border="#B8BEC7"),
    dict(width=40, height=34, radius=6, fill="#F4F5F7", border={"t": "#111111", "b": "#222222"},
         sides="tb", corners="tl tr"),
    dict(width=13, height=13, radius=0, fill="#FFFFFF", border="#B8BEC7", shape="circle", mark="dot"),
    dict(width=13, height=13, radius=2, fill="#1D4ED8", border="#1D4ED8", mark="check"),
    dict(width=37, height=34, radius=3, fill="#FFFFFF", border="#B8BEC7", margin_right=3),
]


@pytest.mark.parametrize("key", list(SHAPES))
def test_dashed_placeholder_pixels_unchanged(key):
    w, h, r, bw = SHAPES[key]
    p = t.rounded_png(w, h, r, None, t.COLOR_BORDER_STRONG, dash=(3, 2), border_width=bw)
    raw = zlib.decompress(p[p.index(b"IDAT") + 4:-12])
    assert hashlib.md5(raw).hexdigest() == RAW[key]


@pytest.mark.parametrize("i", range(len(CFGS)))
def test_element_png_unchanged(i):
    assert hashlib.md5(t.rounded_png(**CFGS[i])).hexdigest() == RAW["c%d" % i]


def test_cache_is_bounded():
    for w in range(60, 60 + 300):
        t.rounded_png(w, 20, 3, None, "#C3C8D0", dash=(3, 2))
    assert len(t.rounded_png.cache) <= 256

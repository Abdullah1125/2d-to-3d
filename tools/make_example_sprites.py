#!/usr/bin/env python3
"""``examples/`` altındaki örnek sprite PNG'lerini üretir (basit bloklu karakter).

Kullanım::

    python tools/make_example_sprites.py
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
from PIL import Image

EXAMPLES_DIR = Path(__file__).resolve().parent.parent / "examples"

SKIN = (240, 200, 160, 255)
SHIRT = (60, 120, 200, 255)
PANTS = (40, 40, 40, 255)
TRANSPARENT = (0, 0, 0, 0)


def _canvas(w: int, h: int) -> np.ndarray:
    arr = np.zeros((h, w, 4), dtype=np.uint8)
    arr[:, :, :] = TRANSPARENT
    return arr


def _fill(arr: np.ndarray, y0: int, y1: int, x0: int, x1: int, color: tuple[int, int, int, int]) -> None:
    arr[y0:y1, x0:x1, :] = color


def make_front() -> np.ndarray:
    arr = _canvas(16, 24)
    _fill(arr, 0, 6, 6, 10, SKIN)  # kafa
    _fill(arr, 6, 16, 4, 12, SHIRT)  # gövde
    _fill(arr, 16, 24, 5, 8, PANTS)  # sol bacak
    _fill(arr, 16, 24, 8, 11, PANTS)  # sağ bacak
    return arr


def make_side() -> np.ndarray:
    arr = _canvas(10, 24)
    _fill(arr, 0, 6, 2, 8, SKIN)
    _fill(arr, 6, 16, 1, 9, SHIRT)
    _fill(arr, 16, 24, 2, 8, PANTS)
    return arr


def make_top() -> np.ndarray:
    arr = _canvas(16, 10)
    _fill(arr, 2, 8, 6, 10, SKIN)  # kafanın üstten görünümü (gövdenin X aralığına yakın)
    return arr


def main() -> None:
    EXAMPLES_DIR.mkdir(parents=True, exist_ok=True)
    Image.fromarray(make_front(), "RGBA").save(EXAMPLES_DIR / "front.png")
    Image.fromarray(make_side(), "RGBA").save(EXAMPLES_DIR / "side.png")
    Image.fromarray(make_top(), "RGBA").save(EXAMPLES_DIR / "top.png")
    print(f"Yazıldı: {EXAMPLES_DIR}/front.png, side.png, top.png")


if __name__ == "__main__":
    main()

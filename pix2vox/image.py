"""PNG okuma, alfa eşikleme, kırpma, palet çıkarma.

Blender içinde Pillow bulunmazsa (`bpy` ortamı), `bpy.data.images` ile okuma
yoluna düşülür; çekirdek mantık (eşikleme/kırpma/palet) numpy üzerinde çalışır
ve Blender'dan bağımsızdır.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np

try:
    from PIL import Image as _PILImage

    _HAS_PIL = True
except ModuleNotFoundError:
    _HAS_PIL = False


@dataclass
class LoadedImage:
    """RGBA piksel verisi (H, W, 4) uint8, satır 0 = görüntünün üstü."""

    rgba: np.ndarray  # shape (H, W, 4), dtype uint8
    path: Path | None = None

    @property
    def width(self) -> int:
        return self.rgba.shape[1]

    @property
    def height(self) -> int:
        return self.rgba.shape[0]

    def opaque_mask(self, alpha_threshold: int) -> np.ndarray:
        """alfa >= threshold olan pikseller True (dolu)."""
        return self.rgba[:, :, 3] >= alpha_threshold

    def rgb(self) -> np.ndarray:
        return self.rgba[:, :, :3]


def load_image_pillow(path: str | Path) -> LoadedImage:
    if not _HAS_PIL:
        raise RuntimeError("Pillow kurulu değil; load_image_bpy kullanın.")
    img = _PILImage.open(path).convert("RGBA")
    arr = np.asarray(img, dtype=np.uint8)
    return LoadedImage(rgba=arr, path=Path(path))


def load_image_bpy(path: str | Path):
    """Blender içinde Pillow yoksa `bpy.data.images` ile PNG okur."""
    import bpy  # type: ignore

    img = bpy.data.images.load(str(path), check_existing=True)
    w, h = img.size
    pixels = np.array(img.pixels[:], dtype=np.float32).reshape(h, w, 4)
    pixels = np.flipud(pixels)  # bpy: satır 0 = alt; bizim sözleşme: satır 0 = üst
    arr = np.clip(pixels * 255.0 + 0.5, 0, 255).astype(np.uint8)
    bpy.data.images.remove(img)
    return LoadedImage(rgba=arr, path=Path(path))


def load_image(path: str | Path) -> LoadedImage:
    if _HAS_PIL:
        return load_image_pillow(path)
    return load_image_bpy(path)


def crop_to_content(img: LoadedImage, alpha_threshold: int) -> LoadedImage:
    """Tamamen şeffaf kenarları kırpar. İçerik yoksa görüntüyü değiştirmeden döner."""
    mask = img.opaque_mask(alpha_threshold)
    if not mask.any():
        return img
    rows = np.where(mask.any(axis=1))[0]
    cols = np.where(mask.any(axis=0))[0]
    top, bottom = rows[0], rows[-1]
    left, right = cols[0], cols[-1]
    return LoadedImage(rgba=img.rgba[top : bottom + 1, left : right + 1, :].copy(), path=img.path)


def extract_palette(images: list[LoadedImage], alpha_threshold: int, max_colors: int = 4096) -> np.ndarray:
    """Dolu piksellerin benzersiz RGB renklerini döndürür, shape (N, 3) uint8."""
    colors: set[tuple[int, int, int]] = set()
    for img in images:
        mask = img.opaque_mask(alpha_threshold)
        rgb = img.rgb()[mask]
        for c in np.unique(rgb.reshape(-1, 3), axis=0):
            colors.add((int(c[0]), int(c[1]), int(c[2])))
            if len(colors) > max_colors:
                raise ValueError(
                    f"Palet {max_colors} renkten fazla ({len(colors)}); "
                    "pixel-art için bu beklenmiyor, görüntüleri kontrol edin."
                )
    if not colors:
        return np.zeros((0, 3), dtype=np.uint8)
    return np.array(sorted(colors), dtype=np.uint8)

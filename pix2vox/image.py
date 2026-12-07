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


def _resize_bilinear(arr: np.ndarray, new_h: int, new_w: int) -> np.ndarray:
    """Saf numpy bilinear yeniden boyutlandırma (küçültme/büyütme), Pillow olmadan.

    ``arr``: (H, W, C) — herhangi bir kanal sayısı (RGBA dahil) kabul eder.
    """
    h, w = arr.shape[:2]
    src = arr.astype(np.float64)

    y = np.linspace(0, h - 1, new_h)
    x = np.linspace(0, w - 1, new_w)
    y0 = np.floor(y).astype(np.int64)
    x0 = np.floor(x).astype(np.int64)
    y1 = np.clip(y0 + 1, 0, h - 1)
    x1 = np.clip(x0 + 1, 0, w - 1)
    wy = (y - y0)[:, None, None]
    wx = (x - x0)[None, :, None]

    top = src[y0][:, x0] * (1 - wx) + src[y0][:, x1] * wx
    bottom = src[y1][:, x0] * (1 - wx) + src[y1][:, x1] * wx
    out = top * (1 - wy) + bottom * wy
    return out


def _kmeans_quantize(pixels: np.ndarray, k: int, iters: int = 12, seed: int = 0) -> np.ndarray:
    """``pixels`` (N,3) uint8/float dizisini ``k`` renge indirger; her satır için atanan merkez rengi döner."""
    n = pixels.shape[0]
    pixels_f = pixels.astype(np.float64)
    if n <= k:
        return pixels.astype(np.uint8)

    rng = np.random.default_rng(seed)
    centers = pixels_f[rng.choice(n, size=k, replace=False)].copy()
    labels = np.zeros(n, dtype=np.int64)
    for _ in range(iters):
        dist = ((pixels_f[:, None, :] - centers[None, :, :]) ** 2).sum(axis=2)
        new_labels = dist.argmin(axis=1)
        if np.array_equal(new_labels, labels):
            break
        labels = new_labels
        for j in range(k):
            sel = pixels_f[labels == j]
            if len(sel):
                centers[j] = sel.mean(axis=0)
    return np.clip(centers[labels].round(), 0, 255).astype(np.uint8)


def _auto_pixelate_pillow(cropped: LoadedImage, alpha_threshold: int, target_height: int, palette_size: int) -> LoadedImage:
    pil_img = _PILImage.fromarray(cropped.rgba, "RGBA")

    w, h = pil_img.size
    if h > target_height and target_height > 0:
        new_w = max(1, round(w * target_height / h))
        pil_img = pil_img.resize((new_w, target_height), _PILImage.LANCZOS)

    rgb_img = pil_img.convert("RGB")
    quantized = rgb_img.quantize(colors=palette_size, method=_PILImage.MEDIANCUT).convert("RGB")

    alpha = np.asarray(pil_img.split()[-1], dtype=np.uint8)
    alpha_bin = np.where(alpha >= alpha_threshold, 255, 0).astype(np.uint8)

    out = np.dstack([np.asarray(quantized, dtype=np.uint8), alpha_bin])
    return LoadedImage(rgba=out, path=cropped.path)


def _auto_pixelate_numpy(cropped: LoadedImage, alpha_threshold: int, target_height: int, palette_size: int) -> LoadedImage:
    """Pillow'suz (ör. Blender'ın kendi Python'u) ortamlar için yedek yol.

    Kalite Pillow (LANCZOS + median-cut) kadar iyi olmayabilir ama Blender'a
    ayrıca Pillow kurmaya gerek bırakmadan aynı sonucu (küçültülmüş, az
    renkli, temiz alfa) üretir.
    """
    h, w = cropped.height, cropped.width
    if h > target_height and target_height > 0:
        new_w = max(1, round(w * target_height / h))
        resized = _resize_bilinear(cropped.rgba, target_height, new_w)
    else:
        resized = cropped.rgba.astype(np.float64)

    alpha = np.clip(resized[:, :, 3].round(), 0, 255).astype(np.uint8)
    alpha_bin = np.where(alpha >= alpha_threshold, 255, 0).astype(np.uint8)
    rgb = np.clip(resized[:, :, :3].round(), 0, 255).astype(np.uint8)

    opaque = alpha_bin >= 1
    out_rgb = rgb.copy()
    if opaque.any():
        quantized_pixels = _kmeans_quantize(rgb[opaque], palette_size)
        out_rgb[opaque] = quantized_pixels

    out = np.dstack([out_rgb, alpha_bin])
    return LoadedImage(rgba=out, path=cropped.path)


def auto_pixelate(
    img: LoadedImage,
    alpha_threshold: int,
    target_height: int = 64,
    palette_size: int = 24,
) -> LoadedImage:
    """Pixel-art olmayan (gölgeli/yüksek çözünürlüklü) çizimleri bu araca uygun hâle getirir.

    Sırasıyla: şeffaf kenarları kırpar, ``target_height`` piksele küçültür
    (yalnızca mevcut yükseklik bundan büyükse — zaten küçük bir sprite'ı
    büyütmez), renk sayısını ``palette_size``'a indirger (posterize) ve
    kenar alfa'sını netleştirir (yarı şeffaf kenar pikselleri tek bir renge
    karışmasın diye ikili hâle getirir). Bu olmadan, yumuşak gölgeli bir
    illüstrasyon binlerce benzersiz renk içerir; bu da `.vox` çıkışının
    255 renk sınırını aşar ve greedy meshing hiç birleşemediği için
    `.fbx`/`.glb` çıkışında devasa bir poligon sayısına yol açar.

    Pillow varsa (normal CLI/venv) LANCZOS + median-cut kullanılır; yoksa
    (Blender'ın kendi Python'u) saf numpy yedek yoluna düşülür — Blender'a
    ayrıca Pillow kurmanız gerekmez.
    """
    if palette_size < 2 or palette_size > 255:
        raise ValueError("palette_size 2-255 aralığında olmalı.")

    cropped = crop_to_content(img, alpha_threshold)
    if _HAS_PIL:
        return _auto_pixelate_pillow(cropped, alpha_threshold, target_height, palette_size)
    return _auto_pixelate_numpy(cropped, alpha_threshold, target_height, palette_size)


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

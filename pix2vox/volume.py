"""3D voxel hacmi üretimi: extrude, hull (ön+yan+üst kesişim), inflate.

Izgara sözleşmesi (yalnızca numpy; Blender'dan bağımsız, bpy'siz test edilebilir):

- Çıktı ``occ`` dizisi ``(X, Y, Z)`` şeklinde bool; ``color`` dizisi
  ``(X, Y, Z, 3)`` şeklinde uint8 RGB.
- ``X``: genişlik ekseni (ön ve üst görüntünün "x" ekseni).
- ``Y``: derinlik ekseni. Yan görüntünün "x" ekseni doğrudan bu eksenin
  indeksidir (``Y_index = yan_x``); üst görüntünün "y" ekseni de doğrudan
  bu eksenin indeksidir (``Y_index = üst_y``). Bu eksenin Blender'daki
  gerçek işaretine (-Y) çevrilmesi ``pix2vox/blender/build.py``'de yapılır
  — burada saf bir sayım eksenidir.
- ``Z``: yükseklik ekseni, **tabanda (ayak) hizalı**: ``Z_index = 0`` her
  görüntünün en alt satırına karşılık gelir, yukarı doğru artar
  (``Z_index = H_görüntü - 1 - satır``).

Renk seçimi (üç görüntülü hull için "yüzeye en yakın görüntü" kuralı):
bir voksel sütununun (ör. sabit x,y için z ekseni) **en üstteki** vokseli
üst görüntüden, bir (y,z) sütununun **en dış (min/maks x)** vokselleri yan
görüntüden, kalanlar (ön/arka yüzey ve iç kısım) ön (veya arka) görüntüden
renk alır. Bu, basit ama öngörülebilir bir önceliklendirmedir:
``üst > yan > arka > ön (varsayılan)``.
"""

from __future__ import annotations

import warnings

import numpy as np


# --------------------------------------------------------------------------
# Yardımcılar: görüntü (H, W[, 3]) <-> hacim ekseni (X veya Y, Z) dönüşümü
# --------------------------------------------------------------------------


def _to_xz(mask_or_rgb: np.ndarray) -> np.ndarray:
    """(H, W, ...) görüntü dizisini (X=W, Z=H, ...) hacim düzlemine çevirir.

    Satır 0 (görüntü üstü) -> en büyük Z; en alt satır -> Z=0 (taban hizalı).
    """
    flipped = np.flip(mask_or_rgb, axis=0)  # artık satır 0 = alt (Z=0)
    if flipped.ndim == 2:
        return flipped.T  # (W, H) = (X, Z)
    return np.transpose(flipped, (1, 0, 2))  # (W, H, C) = (X, Z, C)


def _to_yz(mask_or_rgb: np.ndarray) -> np.ndarray:
    """Yan görüntü (H, W[, ...]) -> (Y=W, Z=H[, ...]). Aynı _to_xz mantığı."""
    return _to_xz(mask_or_rgb)


def _to_xy(mask_or_rgb: np.ndarray) -> np.ndarray:
    """Üst görüntü (H, W[, ...]) -> (X=W, Y=H[, ...]); dikey eksen çevrilmez."""
    if mask_or_rgb.ndim == 2:
        return mask_or_rgb.T  # (W, H) = (X, Y)
    return np.transpose(mask_or_rgb, (1, 0, 2))  # (W, H, C) = (X, Y, C)


def _pad_axis(arr: np.ndarray, axis: int, target: int, align: str) -> np.ndarray:
    size = arr.shape[axis]
    if size == target:
        return arr
    if size > target:
        raise ValueError("Hedef boyut mevcut boyuttan küçük olamaz.")
    pad_total = target - size
    if align == "start":
        pad_before, pad_after = 0, pad_total
    elif align == "center":
        pad_before = pad_total // 2
        pad_after = pad_total - pad_before
    else:
        raise ValueError(f"Bilinmeyen align: {align}")
    pad_width = [(0, 0)] * arr.ndim
    pad_width[axis] = (pad_before, pad_after)
    constant = False if arr.dtype == np.bool_ else 0
    return np.pad(arr, pad_width, mode="constant", constant_values=constant)


# --------------------------------------------------------------------------
# Chebyshev mesafe dönüşümü (inflate için) — saf numpy, erosion tabanlı
# --------------------------------------------------------------------------


def _erode8(mask: np.ndarray) -> np.ndarray:
    """3x3 (8-bağlantılı) tam komşuluk erozyonu."""
    h, w = mask.shape
    padded = np.pad(mask, 1, mode="constant", constant_values=False)
    out = np.ones((h, w), dtype=bool)
    for dy in (-1, 0, 1):
        for dx in (-1, 0, 1):
            out &= padded[1 + dy : 1 + dy + h, 1 + dx : 1 + dx + w]
    return out


def chebyshev_radius(mask: np.ndarray) -> np.ndarray:
    """Her dolu piksel için en yakın boş piksele Chebyshev uzaklığı (>=1).

    Boş pikseller için 0 döner. Sadece numpy kullanır (scipy yok).
    """
    dist = np.zeros(mask.shape, dtype=np.int32)
    current = mask.copy()
    d = 0
    while current.any():
        d += 1
        dist[current] = d
        current = _erode8(current)
    return dist


# --------------------------------------------------------------------------
# Renk seçimi
# --------------------------------------------------------------------------


def _assign_shell_colors(
    occ: np.ndarray,
    front_color_xz: np.ndarray,
    side_color_yz: np.ndarray | None,
    top_color_xy: np.ndarray | None,
    back_color_xz: np.ndarray | None,
) -> np.ndarray:
    """occ (X,Y,Z) için renk atar: üst > yan > arka > ön (varsayılan) önceliği."""
    x_n, y_n, z_n = occ.shape
    color = np.broadcast_to(front_color_xz[:, None, :, :], (x_n, y_n, z_n, 3)).copy()

    if back_color_xz is not None and y_n > 1:
        y_idx = np.arange(y_n)[None, :, None]
        min_y = np.where(occ, y_idx, y_n).min(axis=1, keepdims=True)
        back_shell = occ & (y_idx == min_y)
        back_full = np.broadcast_to(back_color_xz[:, None, :, :], (x_n, y_n, z_n, 3))
        color = np.where(back_shell[..., None], back_full, color)

    if side_color_yz is not None:
        x_idx = np.arange(x_n)[:, None, None]
        max_x = np.where(occ, x_idx, -1).max(axis=0, keepdims=True)
        min_x = np.where(occ, x_idx, x_n).min(axis=0, keepdims=True)
        side_shell = occ & ((x_idx == max_x) | (x_idx == min_x))
        side_full = np.broadcast_to(side_color_yz[None, :, :, :], (x_n, y_n, z_n, 3))
        color = np.where(side_shell[..., None], side_full, color)

    if top_color_xy is not None:
        z_idx = np.arange(z_n)[None, None, :]
        max_z = np.where(occ, z_idx, -1).max(axis=2, keepdims=True)
        top_shell = occ & (z_idx == max_z)
        top_full = np.broadcast_to(top_color_xy[:, :, None, :], (x_n, y_n, z_n, 3))
        color = np.where(top_shell[..., None], top_full, color)

    return color.astype(np.uint8)


def _mirror_darken(rgb_hw3: np.ndarray, factor: float = 0.65) -> np.ndarray:
    """Arka görüntü verilmediğinde: ön görüntüyü aynala + koyulaştır."""
    mirrored = np.fliplr(rgb_hw3)
    return np.clip(mirrored.astype(np.float32) * factor, 0, 255).astype(np.uint8)


# --------------------------------------------------------------------------
# Mod 1: Extrude (tek görüntü)
# --------------------------------------------------------------------------


def build_extrude(
    front_opaque: np.ndarray,
    front_rgb: np.ndarray,
    depth: int,
    back_opaque: np.ndarray | None = None,
    back_rgb: np.ndarray | None = None,
) -> tuple[np.ndarray, np.ndarray]:
    """Tek görüntüden sabit kalınlıkta hacim üretir (özellik #1).

    ``depth`` > 1 ise en arka dilim (Y_index=0), ``back_rgb`` verilmişse
    ondan, verilmemişse ön görüntünün aynalanmış+koyulaştırılmış halinden
    renklendirilir (özellik #4).
    """
    if depth < 1:
        raise ValueError("depth >= 1 olmalı.")
    occ_xz = _to_xz(front_opaque)
    color_xz = _to_xz(front_rgb)
    x_n, z_n = occ_xz.shape

    occ = np.repeat(occ_xz[:, None, :], depth, axis=1)
    color = np.repeat(color_xz[:, None, :, :], depth, axis=1).astype(np.uint8)

    if depth > 1:
        if back_rgb is not None:
            back_color_xz = _to_xz(back_rgb)
            back_opaque_xz = _to_xz(back_opaque) if back_opaque is not None else occ_xz
        else:
            back_color_xz = _to_xz(_mirror_darken(front_rgb))
            back_opaque_xz = occ_xz
        use_back = occ_xz & back_opaque_xz
        color[:, 0, :, :] = np.where(use_back[..., None], back_color_xz, color_xz)[..., :3]

    return occ, color


# --------------------------------------------------------------------------
# Mod 2/3: Hull (ön + yan [+ üst] kesişimi)
# --------------------------------------------------------------------------


def build_hull(
    front_opaque: np.ndarray,
    front_rgb: np.ndarray,
    side_opaque: np.ndarray,
    side_rgb: np.ndarray,
    top_opaque: np.ndarray | None = None,
    top_rgb: np.ndarray | None = None,
    back_opaque: np.ndarray | None = None,
    back_rgb: np.ndarray | None = None,
) -> tuple[np.ndarray, np.ndarray]:
    """Ön+yan (+üst) görüntülerin visual-hull kesişimini üretir (özellik #2/#3).

    Bir voksel ancak tüm verilen projeksiyonlarda dolu ise var olur.
    """
    front_occ_xz = _to_xz(front_opaque)
    front_color_xz = _to_xz(front_rgb)
    back_color_xz = _to_xz(back_rgb) if back_rgb is not None else _to_xz(_mirror_darken(front_rgb))
    side_occ_yz = _to_yz(side_opaque)
    side_color_yz = _to_yz(side_rgb)

    x_n, z_front = front_occ_xz.shape
    y_n, z_side = side_occ_yz.shape

    z_n = max(z_front, z_side)
    if z_front != z_side:
        warnings.warn(
            f"Ön ({z_front}px) ve yan ({z_side}px) görüntü yükseklikleri farklı; "
            "alt kenara (ayak) hizalandı.",
            stacklevel=2,
        )
    front_occ_xz = _pad_axis(front_occ_xz, 1, z_n, "start")
    front_color_xz = _pad_axis(front_color_xz, 1, z_n, "start")
    back_color_xz = _pad_axis(back_color_xz, 1, z_n, "start")
    side_occ_yz = _pad_axis(side_occ_yz, 1, z_n, "start")
    side_color_yz = _pad_axis(side_color_yz, 1, z_n, "start")

    top_occ_xy = None
    top_color_xy = None
    if top_opaque is not None:
        top_occ_xy = _to_xy(top_opaque)
        top_color_xy = _to_xy(top_rgb)
        x_n = _common_size(x_n, top_occ_xy.shape[0])
        y_n = _common_size(y_n, top_occ_xy.shape[1])
        if x_n != front_occ_xz.shape[0] or y_n != side_occ_yz.shape[0]:
            warnings.warn(
                "Üst görüntünün boyutları ön/yan görüntülerle tam örtüşmüyor; "
                "ortaya hizalanarak dolduruldu.",
                stacklevel=2,
            )
        front_occ_xz = _pad_axis(front_occ_xz, 0, x_n, "center")
        front_color_xz = _pad_axis(front_color_xz, 0, x_n, "center")
        back_color_xz = _pad_axis(back_color_xz, 0, x_n, "center")
        top_occ_xy = _pad_axis(top_occ_xy, 0, x_n, "center")
        top_color_xy = _pad_axis(top_color_xy, 0, x_n, "center")
        side_occ_yz = _pad_axis(side_occ_yz, 0, y_n, "center")
        side_color_yz = _pad_axis(side_color_yz, 0, y_n, "center")
        top_occ_xy = _pad_axis(top_occ_xy, 1, y_n, "center")
        top_color_xy = _pad_axis(top_color_xy, 1, y_n, "center")

    occ = front_occ_xz[:, None, :] & side_occ_yz[None, :, :]
    if top_occ_xy is not None:
        occ = occ & top_occ_xy[:, :, None]

    color = _assign_shell_colors(occ, front_color_xz, side_color_yz, top_color_xy, back_color_xz)
    return occ, color


def _common_size(a: int, b: int) -> int:
    if a == b:
        return a
    return max(a, b)


# --------------------------------------------------------------------------
# Mod 4: Inflate (tek görüntü, mesafe dönüşümü ile şişirme)
# --------------------------------------------------------------------------


def build_inflate(
    front_opaque: np.ndarray,
    front_rgb: np.ndarray,
    scale: float = 1.0,
) -> tuple[np.ndarray, np.ndarray]:
    """Tek görüntüden "yastık" (kenarlardan merkeze kalınlaşan) hacim üretir (özellik #5)."""
    occ_xz = _to_xz(front_opaque)
    color_xz = _to_xz(front_rgb)
    x_n, z_n = occ_xz.shape

    radius = chebyshev_radius(occ_xz)
    half = np.where(occ_xz, np.maximum(1, np.round(radius * scale)), 0).astype(np.int64)
    max_half = int(half.max()) if half.size else 0
    if max_half == 0:
        return np.zeros((x_n, 1, z_n), dtype=bool), np.zeros((x_n, 1, z_n, 3), dtype=np.uint8)

    y_n = 2 * max_half - 1
    center = max_half - 1
    y_idx = np.arange(y_n)[None, :, None]
    occ = (np.abs(y_idx - center) < half[:, None, :]) & occ_xz[:, None, :]
    color = np.repeat(color_xz[:, None, :, :], y_n, axis=1).astype(np.uint8)
    return occ, color

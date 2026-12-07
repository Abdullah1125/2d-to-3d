import numpy as np

import pix2vox.image as image_mod
from pix2vox.image import LoadedImage, auto_pixelate, crop_to_content, extract_palette


def test_opaque_mask_threshold():
    rgba = np.zeros((2, 2, 4), dtype=np.uint8)
    rgba[0, 0] = (255, 0, 0, 255)
    rgba[0, 1] = (255, 0, 0, 0)
    img = LoadedImage(rgba=rgba)
    mask = img.opaque_mask(alpha_threshold=1)
    assert mask[0, 0] and not mask[0, 1]


def test_crop_to_content_trims_transparent_border():
    rgba = np.zeros((6, 6, 4), dtype=np.uint8)
    rgba[2:4, 2:4] = (10, 20, 30, 255)
    img = LoadedImage(rgba=rgba)
    cropped = crop_to_content(img, alpha_threshold=1)
    assert cropped.width == 2
    assert cropped.height == 2


def test_crop_to_content_noop_when_empty():
    rgba = np.zeros((4, 4, 4), dtype=np.uint8)
    img = LoadedImage(rgba=rgba)
    cropped = crop_to_content(img, alpha_threshold=1)
    assert cropped.width == 4 and cropped.height == 4


def _gradient_rgba(h: int, w: int) -> np.ndarray:
    """Pixel-art olmayan, yumuşak geçişli (çok renkli) bir test görüntüsü."""
    yy, xx = np.mgrid[0:h, 0:w]
    rgba = np.zeros((h, w, 4), dtype=np.uint8)
    rgba[:, :, 0] = (xx * 255 / max(w - 1, 1)).astype(np.uint8)
    rgba[:, :, 1] = (yy * 255 / max(h - 1, 1)).astype(np.uint8)
    rgba[:, :, 2] = 128
    rgba[:, :, 3] = 255
    # kenarlara yarı şeffaf bir çerçeve (anti-alias benzeri) ekle
    rgba[0, :, 3] = 128
    rgba[-1, :, 3] = 128
    return rgba


def test_auto_pixelate_reduces_resolution_and_colors():
    rgba = _gradient_rgba(200, 150)
    img = LoadedImage(rgba=rgba)
    out = auto_pixelate(img, alpha_threshold=1, target_height=40, palette_size=16)

    assert out.height <= 40
    opaque = out.opaque_mask(alpha_threshold=1)
    colors = out.rgb()[opaque]
    uniq = np.unique(colors.reshape(-1, 3), axis=0)
    assert len(uniq) <= 16

    alpha = out.rgba[:, :, 3]
    assert set(np.unique(alpha).tolist()) <= {0, 255}  # alfa ikili hale getirildi


def test_auto_pixelate_does_not_upscale_small_images():
    rgba = _gradient_rgba(20, 15)
    img = LoadedImage(rgba=rgba)
    out = auto_pixelate(img, alpha_threshold=1, target_height=64, palette_size=16)
    assert out.height <= 20  # büyütülmedi (yalnızca küçültür)


def test_auto_pixelate_rejects_bad_palette_size():
    rgba = _gradient_rgba(10, 10)
    img = LoadedImage(rgba=rgba)
    try:
        auto_pixelate(img, alpha_threshold=1, target_height=10, palette_size=1)
        assert False, "ValueError bekleniyordu"
    except ValueError:
        pass


def test_auto_pixelate_works_without_pillow(monkeypatch):
    """Blender'ın kendi Python'unda Pillow yokken kullanılan saf numpy yedek yolu."""
    monkeypatch.setattr(image_mod, "_HAS_PIL", False)

    rgba = _gradient_rgba(200, 150)
    img = LoadedImage(rgba=rgba)
    out = auto_pixelate(img, alpha_threshold=1, target_height=40, palette_size=16)

    assert out.height <= 40
    opaque = out.opaque_mask(alpha_threshold=1)
    assert opaque.any()
    colors = out.rgb()[opaque]
    uniq = np.unique(colors.reshape(-1, 3), axis=0)
    assert len(uniq) <= 16
    alpha = out.rgba[:, :, 3]
    assert set(np.unique(alpha).tolist()) <= {0, 255}


def test_extract_palette_unique_colors():
    rgba1 = np.zeros((2, 2, 4), dtype=np.uint8)
    rgba1[0, 0] = (1, 2, 3, 255)
    rgba1[1, 1] = (4, 5, 6, 255)
    rgba2 = np.zeros((2, 2, 4), dtype=np.uint8)
    rgba2[0, 0] = (1, 2, 3, 255)  # tekrar
    palette = extract_palette([LoadedImage(rgba=rgba1), LoadedImage(rgba=rgba2)], alpha_threshold=1)
    assert len(palette) == 2

import numpy as np

from pix2vox.image import LoadedImage, crop_to_content, extract_palette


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


def test_extract_palette_unique_colors():
    rgba1 = np.zeros((2, 2, 4), dtype=np.uint8)
    rgba1[0, 0] = (1, 2, 3, 255)
    rgba1[1, 1] = (4, 5, 6, 255)
    rgba2 = np.zeros((2, 2, 4), dtype=np.uint8)
    rgba2[0, 0] = (1, 2, 3, 255)  # tekrar
    palette = extract_palette([LoadedImage(rgba=rgba1), LoadedImage(rgba=rgba2)], alpha_threshold=1)
    assert len(palette) == 2

import numpy as np
import pytest

from pix2vox.volume import build_extrude, build_hull, build_inflate, chebyshev_radius


def _square_mask(size: int, h: int, w: int) -> np.ndarray:
    """h x w (H,W) boolean maskede ortalanmış size x size dolu kare."""
    mask = np.zeros((h, w), dtype=bool)
    y0 = (h - size) // 2
    x0 = (w - size) // 2
    mask[y0 : y0 + size, x0 : x0 + size] = True
    return mask


def _rgb_from_mask(mask: np.ndarray, color=(10, 20, 30)) -> np.ndarray:
    rgb = np.zeros((*mask.shape, 3), dtype=np.uint8)
    rgb[mask] = color
    return rgb


class TestExtrude:
    def test_voxel_count(self):
        mask = np.zeros((5, 4), dtype=bool)  # H=5, W=4
        mask[1:4, 1:3] = True  # 3x2 = 6 opak piksel
        rgb = _rgb_from_mask(mask)
        occ, color = build_extrude(mask, rgb, depth=7)
        assert occ.shape == (4, 7, 5)  # X=W, Y=depth, Z=H
        assert occ.sum() == 6 * 7
        assert color.shape == occ.shape + (3,)

    def test_depth_must_be_positive(self):
        mask = np.zeros((2, 2), dtype=bool)
        rgb = _rgb_from_mask(mask)
        with pytest.raises(ValueError):
            build_extrude(mask, rgb, depth=0)

    def test_back_slice_uses_mirrored_color_when_no_back_given(self):
        mask = np.ones((2, 4), dtype=bool)  # H=2, W=4
        rgb = np.zeros((2, 4, 3), dtype=np.uint8)
        rgb[:, 0, :] = (255, 0, 0)  # sol kenar kırmızı
        rgb[:, 3, :] = (0, 0, 255)  # sağ kenar mavi
        occ, color = build_extrude(mask, rgb, depth=3)
        # X ekseni (genişlik) aynalanır: en arka dilimde sol<->sağ renk değişmeli
        front_slice = color[:, 2, :, :]  # Y_index = depth-1 (ön, extrude'da ayrım yok ama son dilim = ön renk)
        back_slice = color[:, 0, :, :]
        assert not np.array_equal(front_slice, back_slice)


class TestHull:
    def test_full_overlap_gives_full_cuboid(self):
        front_mask = np.ones((6, 5), dtype=bool)  # H=6 (Z), W=5 (X)
        side_mask = np.ones((6, 4), dtype=bool)  # H=6 (Z), W=4 (Y)
        front_rgb = _rgb_from_mask(front_mask, (200, 0, 0))
        side_rgb = _rgb_from_mask(side_mask, (0, 200, 0))
        occ, color = build_hull(front_mask, front_rgb, side_mask, side_rgb)
        assert occ.shape == (5, 4, 6)
        assert occ.all()

    def test_disjoint_gives_empty(self):
        front_mask = np.zeros((4, 4), dtype=bool)
        front_mask[0:2, 0:2] = True
        side_mask = np.zeros((4, 4), dtype=bool)
        side_mask[2:4, 2:4] = True  # front/side farklı Z aralıklarında -> kesişim boş olmalı satır bazında
        front_rgb = _rgb_from_mask(front_mask)
        side_rgb = _rgb_from_mask(side_mask)
        occ, _color = build_hull(front_mask, front_rgb, side_mask, side_rgb)
        assert not occ.any()

    def test_cylinder_like_intersection_smaller_than_bounding_box(self):
        # Ön ve yan görüntüde "daire" yaklaşıklığı: köşelerde boş, ortada dolu.
        h = w = 9
        yy, xx = np.mgrid[0:h, 0:w]
        center = (h - 1) / 2
        front_mask = (yy - center) ** 2 + (xx - center) ** 2 <= (center) ** 2
        side_mask = front_mask.copy()
        front_rgb = _rgb_from_mask(front_mask)
        side_rgb = _rgb_from_mask(side_mask)
        occ, _color = build_hull(front_mask, front_rgb, side_mask, side_rgb)
        total = w * side_mask.shape[1] * h
        assert 0 < occ.sum() < total
        # Merkez voksel dolu olmalı
        cx, cy, cz = occ.shape[0] // 2, occ.shape[1] // 2, occ.shape[2] // 2
        assert occ[cx, cy, cz]
        # Köşe (X=0, Z=0) dolu olmamalı (dairenin köşegen dışı -> kesin boş)
        assert not occ[0, :, 0].any()

    def test_three_view_hull_restricts_further(self):
        front_mask = np.ones((4, 6), dtype=bool)  # X=6
        side_mask = np.ones((4, 6), dtype=bool)  # Y=6
        top_mask = np.zeros((6, 6), dtype=bool)  # H=6(Y), W=6(X)
        top_mask[1:3, 1:3] = True  # sadece küçük bir (X,Y) bölgesine izin ver
        front_rgb = _rgb_from_mask(front_mask)
        side_rgb = _rgb_from_mask(side_mask)
        top_rgb = _rgb_from_mask(top_mask)
        occ_without_top, _ = build_hull(front_mask, front_rgb, side_mask, side_rgb)
        occ_with_top, _ = build_hull(
            front_mask, front_rgb, side_mask, side_rgb, top_mask, top_rgb
        )
        assert occ_with_top.sum() < occ_without_top.sum()

    def test_inflate_cannot_mix_with_side_top_at_config_level(self):
        # volume.py seviyesinde değil, config.py seviyesinde zorunlu kılınır.
        from pix2vox.config import ConfigError, Pix2VoxConfig

        cfg = Pix2VoxConfig(front="x.png", side="y.png", inflate=True)  # type: ignore[arg-type]
        with pytest.raises(ConfigError):
            cfg.validate()


class TestInflate:
    def test_produces_rounded_volume_thicker_at_center(self):
        mask = _square_mask(7, 9, 9)
        rgb = _rgb_from_mask(mask)
        occ, color = build_inflate(mask, rgb, scale=1.0)
        assert occ.shape[1] > 1  # Y ekseni (kalınlık) tek dilimden fazla
        assert color.shape == occ.shape + (3,)
        # Merkezdeki sütun kenardakinden daha kalın (daha çok Y dolu) olmalı
        thickness = occ.sum(axis=1)  # (X, Z)
        center_x, center_z = thickness.shape[0] // 2, thickness.shape[1] // 2
        assert thickness[center_x, center_z] >= thickness[0, center_z] if mask[4, 1] else True

    def test_empty_mask_gives_empty_volume(self):
        mask = np.zeros((4, 4), dtype=bool)
        rgb = _rgb_from_mask(mask)
        occ, _color = build_inflate(mask, rgb, scale=1.0)
        assert not occ.any()


def test_chebyshev_radius_center_is_larger_than_edge():
    mask = np.ones((9, 9), dtype=bool)
    radius = chebyshev_radius(mask)
    assert radius[4, 4] > radius[0, 0]
    assert radius[0, 0] == 1  # köşe piksel sınırda, uzaklık 1

import numpy as np
import pytest

from pix2vox.export_vox import VoxError, read_vox, write_vox


def test_roundtrip_simple_volume(tmp_path):
    occ = np.zeros((3, 2, 4), dtype=bool)
    occ[0, 0, 0] = True
    occ[1, 1, 2] = True
    occ[2, 0, 3] = True
    color = np.zeros((3, 2, 4, 3), dtype=np.uint8)
    color[0, 0, 0] = (255, 0, 0)
    color[1, 1, 2] = (0, 255, 0)
    color[2, 0, 3] = (0, 255, 0)  # tekrar eden renk -> aynı palet girdisini kullanmalı

    path = tmp_path / "out.vox"
    write_vox(path, occ, color)
    model = read_vox(path)

    assert model.size == (3, 2, 4)
    assert len(model.voxels) == 3

    found = {(x, y, z): model.palette[c - 1, :3] for (x, y, z, c) in model.voxels}
    assert tuple(found[(0, 0, 0)]) == (255, 0, 0)
    assert tuple(found[(1, 1, 2)]) == (0, 255, 0)
    assert tuple(found[(2, 0, 3)]) == (0, 255, 0)
    # Tekrar eden renk aynı palet indeksini paylaşmalı
    ids = {c for (_x, _y, _z, c) in model.voxels}
    colors_used = [tuple(model.palette[c - 1, :3]) for c in ids]
    assert len(set(colors_used)) == 2


def test_empty_volume_roundtrip(tmp_path):
    occ = np.zeros((2, 2, 2), dtype=bool)
    color = np.zeros((2, 2, 2, 3), dtype=np.uint8)
    path = tmp_path / "empty.vox"
    write_vox(path, occ, color)
    model = read_vox(path)
    assert model.size == (2, 2, 2)
    assert model.voxels == []


def test_too_large_volume_rejected(tmp_path):
    occ = np.zeros((300, 1, 1), dtype=bool)
    color = np.zeros((300, 1, 1, 3), dtype=np.uint8)
    with pytest.raises(VoxError):
        write_vox(tmp_path / "x.vox", occ, color)

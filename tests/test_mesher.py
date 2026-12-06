import numpy as np

from pix2vox.mesher import extract_mesh


def test_filled_cube_has_six_faces():
    occ = np.ones((2, 2, 2), dtype=bool)
    color = np.full((2, 2, 2, 3), (255, 0, 0), dtype=np.uint8)
    mesh = extract_mesh(occ, color)
    assert len(mesh.faces) == 6
    assert mesh.triangle_count == 12
    assert mesh.palette.shape == (1, 1, 4)
    assert tuple(mesh.palette[0, 0]) == (255, 0, 0, 255)


def test_no_internal_face_between_two_colored_blocks():
    # 1x2x1: Y ekseninde yan yana iki farklı renkli voksel.
    occ = np.ones((1, 2, 1), dtype=bool)
    color = np.zeros((1, 2, 1, 3), dtype=np.uint8)
    color[0, 0, 0] = (255, 0, 0)
    color[0, 1, 0] = (0, 255, 0)
    mesh = extract_mesh(occ, color)
    # Her voksel kendi aralarındaki ortak yüzeyi PAYLAŞMAZ (iç yüz yok):
    # voksel(y=0) -Y,+X,-X,+Z,-Z = 5 yüz; voksel(y=1) +Y,+X,-X,+Z,-Z = 5 yüz.
    assert len(mesh.faces) == 10


def test_empty_volume_gives_empty_mesh():
    occ = np.zeros((3, 3, 3), dtype=bool)
    color = np.zeros((3, 3, 3, 3), dtype=np.uint8)
    mesh = extract_mesh(occ, color)
    assert mesh.faces == []
    assert len(mesh.vertices) == 0
    assert mesh.palette.shape == (1, 0, 4)


def test_greedy_meshing_merges_coplanar_same_color_faces():
    # 1x1x1'lik iki bitişik aynı renkli küp -> dıştan bakınca büyük bir kutu,
    # her yüzü tek bir (birleştirilmiş) dörtgen olmalı -> toplam 6 yüz.
    occ = np.ones((2, 1, 1), dtype=bool)
    color = np.full((2, 1, 1, 3), (10, 20, 30), dtype=np.uint8)
    mesh = extract_mesh(occ, color)
    assert len(mesh.faces) == 6


def test_palette_uv_maps_to_correct_color():
    occ = np.zeros((2, 1, 1), dtype=bool)
    occ[0, 0, 0] = True
    occ[1, 0, 0] = True
    color = np.zeros((2, 1, 1, 3), dtype=np.uint8)
    color[0, 0, 0] = (111, 22, 33)
    color[1, 0, 0] = (44, 155, 66)
    mesh = extract_mesh(occ, color)

    palette_rgb = {i: tuple(mesh.palette[0, i, :3]) for i in range(mesh.palette.shape[1])}
    n = mesh.palette.shape[1]

    for face, uvs in zip(mesh.faces, mesh.face_uv):
        # Her köşe aynı dokuya (aynı renk sütununa) işaret etmeli (düz renkli kutu)
        u = uvs[0][0]
        assert all(abs(c[0] - u) < 1e-9 for c in uvs)
        color_id = round(u * n - 0.5)
        resolved = palette_rgb[color_id]
        # Bu yüzün ait olduğu vokselin rengiyle eşleşmeli
        xs = [mesh.vertices[i][0] for i in face]
        voxel_x = 0 if max(xs) <= 1.0 else 1
        expected = (111, 22, 33) if voxel_x == 0 else (44, 155, 66)
        assert resolved == expected

"""Dış yüz çıkarma + greedy meshing + palet dokusu/UV üretimi.

Girdi: ``volume.py`` çıktısı ``occ`` ``(X,Y,Z)`` bool, ``color`` ``(X,Y,Z,3)``
uint8. Çıktı: tek bir örgü (mesh) — paylaşılan köşe listesi + dörtgen
(quad) yüzler + yüz başına (per-loop) UV, hepsi **tek** 1×N palet
dokusuna bağlı (tek materyal, az poligon, Mixamo uyumlu).

Yalnızca dış yüzler üretilir: bir yüz, ilgili voksel dolu ve o yöndeki
komşu voksel boş (veya hacim dışı) olduğunda çizilir — iç yüz oluşmaz.
Greedy meshing: her katmanda (eksen + yön) aynı renkli bitişik yüzeyler
tek bir dikdörtgene birleştirilir.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np


@dataclass
class MeshData:
    vertices: np.ndarray  # (V, 3) float32, voksel ızgara birimi (1 voksel = 1 birim)
    faces: list[tuple[int, int, int, int]]  # her biri 4 köşe indeksi (CCW, dıştan bakışla)
    face_uv: list[tuple[tuple[float, float], tuple[float, float], tuple[float, float], tuple[float, float]]]
    palette: np.ndarray  # (1, N, 4) uint8 RGBA — N renklik tek satır doku

    @property
    def triangle_count(self) -> int:
        return len(self.faces) * 2


def _axis_others(axis: int) -> tuple[int, int]:
    return tuple(a for a in range(3) if a != axis)  # type: ignore[return-value]


def _greedy_rects(mask: np.ndarray) -> list[tuple[int, int, int, int, int]]:
    """2D int mask (-1 = boş, >=0 = renk id) üzerinde greedy dikdörtgen birleştirme.

    Döner: (u0, v0, w, h, color_id) listesi. ``mask`` tüketilerek (yerinde) değiştirilir.
    """
    mask = mask.copy()
    u_n, v_n = mask.shape
    rects: list[tuple[int, int, int, int, int]] = []
    for v in range(v_n):
        u = 0
        while u < u_n:
            c = mask[u, v]
            if c < 0:
                u += 1
                continue
            w = 1
            while u + w < u_n and mask[u + w, v] == c:
                w += 1
            h = 1
            grown = True
            while v + h < v_n and grown:
                row = mask[u : u + w, v + h]
                if np.all(row == c):
                    h += 1
                else:
                    grown = False
            mask[u : u + w, v : v + h] = -1
            rects.append((u, v, w, h, int(c)))
            u += w
    return rects


def _make_pos(axis: int, p: int, u: int, v: int) -> tuple[int, int, int]:
    others = _axis_others(axis)
    pos = [0, 0, 0]
    pos[axis] = p
    pos[others[0]] = u
    pos[others[1]] = v
    return (pos[0], pos[1], pos[2])


def _quad_corners(axis: int, sign: int, p: int, u0: int, v0: int, w: int, h: int) -> list[tuple[int, int, int]]:
    corners_uv = [(u0, v0), (u0 + w, v0), (u0 + w, v0 + h), (u0, v0 + h)]
    pts = [_make_pos(axis, p, u, v) for (u, v) in corners_uv]
    p0, p1, p2 = (np.array(pts[0]), np.array(pts[1]), np.array(pts[2]))
    normal = np.cross(p1 - p0, p2 - p0)
    desired = np.zeros(3)
    desired[axis] = sign
    if np.dot(normal, desired) < 0:
        pts = pts[::-1]
    return pts


def extract_mesh(occ: np.ndarray, color: np.ndarray) -> MeshData:
    if occ.shape != color.shape[:3]:
        raise ValueError("occ ve color şekilleri uyuşmuyor.")
    if not occ.any():
        return MeshData(vertices=np.zeros((0, 3), dtype=np.float32), faces=[], face_uv=[], palette=np.zeros((1, 0, 4), dtype=np.uint8))

    occupied_colors = color[occ]
    unique_colors = np.unique(occupied_colors.reshape(-1, 3), axis=0)
    n_colors = len(unique_colors)
    encoded_unique = (
        unique_colors[:, 0].astype(np.int64) << 16
        | unique_colors[:, 1].astype(np.int64) << 8
        | unique_colors[:, 2].astype(np.int64)
    )

    vertex_index: dict[tuple[int, int, int], int] = {}
    vertices: list[tuple[int, int, int]] = []
    faces: list[tuple[int, int, int, int]] = []
    face_uv: list[tuple] = []

    def vidx(pos: tuple[int, int, int]) -> int:
        idx = vertex_index.get(pos)
        if idx is None:
            idx = len(vertices)
            vertex_index[pos] = idx
            vertices.append(pos)
        return idx

    for axis in range(3):
        size = occ.shape[axis]
        for sign in (1, -1):
            shift = 1 if sign == 1 else -1
            neighbor = np.zeros_like(occ)
            src = [slice(None)] * 3
            dst = [slice(None)] * 3
            if shift == 1:
                src[axis] = slice(1, None)
                dst[axis] = slice(0, size - 1)
            else:
                src[axis] = slice(0, size - 1)
                dst[axis] = slice(1, None)
            neighbor[tuple(dst)] = occ[tuple(src)]
            exposed = occ & ~neighbor

            for p_layer in range(size):
                layer_idx = [slice(None)] * 3
                layer_idx[axis] = p_layer
                layer_idx = tuple(layer_idx)
                exposed_layer = exposed[layer_idx]
                if not exposed_layer.any():
                    continue
                color_layer = color[layer_idx]
                encoded_layer = (
                    color_layer[..., 0].astype(np.int64) << 16
                    | color_layer[..., 1].astype(np.int64) << 8
                    | color_layer[..., 2].astype(np.int64)
                )
                ids_layer = np.searchsorted(encoded_unique, encoded_layer)
                mask = np.where(exposed_layer, ids_layer, -1)
                plane_p = p_layer + 1 if sign == 1 else p_layer
                for (u0, v0, w, h, cid) in _greedy_rects(mask):
                    corners = _quad_corners(axis, sign, plane_p, u0, v0, w, h)
                    idxs = tuple(vidx(c) for c in corners)
                    faces.append(idxs)  # type: ignore[arg-type]
                    u_tex = (cid + 0.5) / n_colors
                    face_uv.append(((u_tex, 0.5), (u_tex, 0.5), (u_tex, 0.5), (u_tex, 0.5)))

    palette = np.zeros((1, n_colors, 4), dtype=np.uint8)
    palette[0, :, :3] = unique_colors
    palette[0, :, 3] = 255

    verts_arr = np.array(vertices, dtype=np.float32) if vertices else np.zeros((0, 3), dtype=np.float32)
    return MeshData(vertices=verts_arr, faces=faces, face_uv=face_uv, palette=palette)

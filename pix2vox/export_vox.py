"""MagicaVoxel ``.vox`` yazıcı (saf Python, harici bağımlılık yok).

Format: https://github.com/ephtracy/voxel-model/blob/master/MagicaVoxel-file-format-vox.txt
Yalnızca yazma için gereken alt küme (MAIN > SIZE, XYZI, RGBA) desteklenir.
Testler için aynı alt kümeyi okuyan küçük bir okuyucu (``read_vox``) da burada yer alır.
"""

from __future__ import annotations

import struct
from dataclasses import dataclass
from pathlib import Path

import numpy as np

_VERSION = 150
_MAX_DIM = 256  # MagicaVoxel sınırı


class VoxError(ValueError):
    pass


def _chunk(chunk_id: bytes, content: bytes, children: bytes = b"") -> bytes:
    return chunk_id + struct.pack("<ii", len(content), len(children)) + content + children


def write_vox(path: str | Path, occ: np.ndarray, color: np.ndarray) -> None:
    """``occ`` (X,Y,Z) bool ve ``color`` (X,Y,Z,3) uint8 dizilerini ``.vox`` olarak yazar."""
    if occ.ndim != 3 or color.shape != occ.shape + (3,):
        raise VoxError("occ (X,Y,Z) ve color (X,Y,Z,3) şekilleri uyuşmuyor.")
    x_n, y_n, z_n = occ.shape
    if max(x_n, y_n, z_n) > _MAX_DIM:
        raise VoxError(
            f"MagicaVoxel her eksende en çok {_MAX_DIM} voksel destekler "
            f"(mevcut: {x_n}x{y_n}x{z_n})."
        )

    xs, ys, zs = np.nonzero(occ)
    voxel_colors = color[xs, ys, zs]  # (K, 3)
    if len(xs) == 0:
        unique_colors = np.zeros((0, 3), dtype=np.uint8)
        color_ids = np.zeros((0,), dtype=np.int64)
    else:
        unique_colors, color_ids = np.unique(voxel_colors, axis=0, return_inverse=True)
    if len(unique_colors) > 255:
        raise VoxError(
            f"MagicaVoxel paleti en çok 255 renk destekler (mevcut: {len(unique_colors)})."
        )

    size_content = struct.pack("<iii", x_n, y_n, z_n)
    size_chunk = _chunk(b"SIZE", size_content)

    xyzi_parts = [struct.pack("<i", len(xs))]
    for x, y, z, cid in zip(xs.tolist(), ys.tolist(), zs.tolist(), color_ids.tolist()):
        xyzi_parts.append(struct.pack("<BBBB", x, y, z, cid + 1))  # renk indeksi 1-255
    xyzi_chunk = _chunk(b"XYZI", b"".join(xyzi_parts))

    palette = np.zeros((255, 4), dtype=np.uint8)
    palette[: len(unique_colors), :3] = unique_colors
    palette[: len(unique_colors), 3] = 255
    rgba_content = b"".join(
        struct.pack("<BBBB", *palette[i].tolist()) for i in range(255)
    ) + struct.pack("<BBBB", 0, 0, 0, 0)  # 256. girdi kullanılmaz
    rgba_chunk = _chunk(b"RGBA", rgba_content)

    children = size_chunk + xyzi_chunk + rgba_chunk
    main_chunk = _chunk(b"MAIN", b"", children)

    with Path(path).open("wb") as fp:
        fp.write(b"VOX ")
        fp.write(struct.pack("<i", _VERSION))
        fp.write(main_chunk)


@dataclass
class VoxModel:
    size: tuple[int, int, int]
    voxels: list[tuple[int, int, int, int]]  # x, y, z, color_index (1-255)
    palette: np.ndarray  # (255, 4) uint8, girdi i -> renk indeksi i+1


def read_vox(path: str | Path) -> VoxModel:
    """Yazılan ``.vox`` dosyasını geri okur (round-trip testi için)."""
    data = Path(path).read_bytes()
    if data[:4] != b"VOX ":
        raise VoxError("Geçersiz .vox dosyası (başlık eksik).")
    offset = 8  # 'VOX ' + version

    def read_chunk(off: int):
        chunk_id = data[off : off + 4]
        content_size, children_size = struct.unpack_from("<ii", data, off + 4)
        content_start = off + 12
        content = data[content_start : content_start + content_size]
        children_start = content_start + content_size
        children_end = children_start + children_size
        next_off = children_end
        return chunk_id, content, children_start, children_end, next_off

    chunk_id, content, children_start, children_end, _ = read_chunk(offset)
    if chunk_id != b"MAIN":
        raise VoxError("Beklenen MAIN chunk bulunamadı.")

    size: tuple[int, int, int] | None = None
    voxels: list[tuple[int, int, int, int]] = []
    palette = np.zeros((255, 4), dtype=np.uint8)

    off = children_start
    while off < children_end:
        cid, ccontent, _, _, off = read_chunk(off)
        if cid == b"SIZE":
            size = struct.unpack_from("<iii", ccontent, 0)
        elif cid == b"XYZI":
            (n,) = struct.unpack_from("<i", ccontent, 0)
            for i in range(n):
                x, y, z, c = struct.unpack_from("<BBBB", ccontent, 4 + i * 4)
                voxels.append((x, y, z, c))
        elif cid == b"RGBA":
            for i in range(255):
                r, g, b, a = struct.unpack_from("<BBBB", ccontent, i * 4)
                palette[i] = (r, g, b, a)

    if size is None:
        raise VoxError("SIZE chunk bulunamadı.")
    return VoxModel(size=size, voxels=voxels, palette=palette)

#!/usr/bin/env python3
"""``dist/pix2vox_addon.zip`` üretir: çekirdek ``pix2vox`` paketini
``blender_addon/pix2vox_addon/pix2vox/`` altına gömer, sonra tüm eklenti
klasörünü zip'ler. Kullanıcı Blender'a bu zip'i kurduğunda ayrıca
``pip install pix2vox`` yapmasına gerek kalmaz.

Kullanım::

    python tools/build_addon.py
"""

from __future__ import annotations

import shutil
import zipfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
SRC_PKG = REPO_ROOT / "pix2vox"
ADDON_DIR = REPO_ROOT / "blender_addon" / "pix2vox_addon"
VENDORED_PKG = ADDON_DIR / "pix2vox"
DIST_DIR = REPO_ROOT / "dist"
ZIP_PATH = DIST_DIR / "pix2vox_addon.zip"

_IGNORE = shutil.ignore_patterns("__pycache__", "*.pyc", "*.pyo")


def vendor_core_package() -> None:
    if VENDORED_PKG.exists():
        shutil.rmtree(VENDORED_PKG)
    shutil.copytree(SRC_PKG, VENDORED_PKG, ignore=_IGNORE)
    print(f"Gömüldü: {SRC_PKG} -> {VENDORED_PKG}")


def build_zip() -> None:
    DIST_DIR.mkdir(parents=True, exist_ok=True)
    if ZIP_PATH.exists():
        ZIP_PATH.unlink()

    with zipfile.ZipFile(ZIP_PATH, "w", zipfile.ZIP_DEFLATED) as zf:
        for path in sorted(ADDON_DIR.rglob("*")):
            if path.is_dir():
                continue
            if "__pycache__" in path.parts:
                continue
            arcname = Path("pix2vox_addon") / path.relative_to(ADDON_DIR)
            zf.write(path, arcname)
    print(f"Yazıldı: {ZIP_PATH}")


def main() -> None:
    vendor_core_package()
    build_zip()


if __name__ == "__main__":
    main()

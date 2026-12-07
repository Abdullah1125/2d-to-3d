"""Pix2Vox komut satırı arayüzü: ``build`` / ``preview`` / ``check``.

Örnekler::

    pix2vox build config.toml
    pix2vox build front.png --side side.png --out hero.fbx
    pix2vox check config.toml
    pix2vox preview config.toml --out preview.png
"""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
import warnings
from dataclasses import fields
from pathlib import Path

import numpy as np

from .config import ConfigError, Pix2VoxConfig
from .export_vox import VoxError, write_vox
from .image import LoadedImage, auto_pixelate, crop_to_content, load_image
from .mesher import MeshData, extract_mesh
from .volume import build_extrude, build_hull, build_inflate

_BLENDER_FORMATS = {".fbx", ".glb", ".gltf", ".obj", ".blend"}
_HEADLESS_SCRIPT = Path(__file__).parent / "blender" / "headless.py"


def _config_from_cli(args: argparse.Namespace) -> Pix2VoxConfig:
    first = Path(args.input)
    if first.suffix.lower() == ".toml":
        cfg = Pix2VoxConfig.from_toml(first)
    else:
        cfg = Pix2VoxConfig(front=first)

    overrides = {}
    for name in ("side", "top", "back", "out", "depth", "alpha_threshold", "inflate",
                 "inflate_scale", "pixel_size", "target_height", "crop",
                 "auto_pixelate", "pixelate_height", "palette_size"):
        value = getattr(args, name, None)
        if value is not None:
            overrides[name] = value
    if overrides:
        known = {f.name for f in fields(Pix2VoxConfig)}
        for key, value in overrides.items():
            if key not in known:
                continue
            if key in ("side", "top", "back", "out"):
                value = Path(value)
            setattr(cfg, key, value)

    # Blender alt-süreç olarak farklı bir çalışma dizininde başlayabilir
    # (özellikle Windows'ta); göreli yollar orada bulunamaz. Hepsini mutlak yola çevir.
    for name in ("front", "side", "top", "back", "out"):
        value = getattr(cfg, name)
        if value is not None:
            setattr(cfg, name, Path(value).resolve())
    return cfg


def _load_input_image(cfg: Pix2VoxConfig, path) -> LoadedImage:
    """``load_image`` + (gerekirse) ``auto_pixelate``/``crop_to_content`` ön-işlemi."""
    img = load_image(path)
    if cfg.auto_pixelate:
        return auto_pixelate(img, cfg.alpha_threshold, cfg.pixelate_height, cfg.palette_size)
    if cfg.crop and not cfg.side and not cfg.top:
        return crop_to_content(img, cfg.alpha_threshold)
    return img


def build_volume_and_mesh(cfg: Pix2VoxConfig) -> tuple[np.ndarray, np.ndarray, MeshData, float]:
    """Config'ten hacim (occ, color) ve örgüyü (mesh) üretir. ``pixel_size``'ı da döner."""
    cfg.validate()

    front = _load_input_image(cfg, cfg.front)  # type: ignore[arg-type]
    front_opaque = front.opaque_mask(cfg.alpha_threshold)
    front_rgb = front.rgb()

    back_opaque = back_rgb = None
    if cfg.back is not None:
        back = _load_input_image(cfg, cfg.back)
        back_opaque = back.opaque_mask(cfg.alpha_threshold)
        back_rgb = back.rgb()

    mode = cfg.mode()
    if mode == "inflate":
        occ, color = build_inflate(front_opaque, front_rgb, scale=cfg.inflate_scale)
    elif mode == "extrude":
        occ, color = build_extrude(front_opaque, front_rgb, cfg.depth, back_opaque, back_rgb)
    else:  # hull
        if cfg.side is None:
            raise ConfigError("hull modu için `side` (yan görüntü) zorunludur.")
        side = _load_input_image(cfg, cfg.side)
        side_opaque = side.opaque_mask(cfg.alpha_threshold)
        side_rgb = side.rgb()
        top_opaque = top_rgb = None
        if cfg.top is not None:
            top = _load_input_image(cfg, cfg.top)
            top_opaque = top.opaque_mask(cfg.alpha_threshold)
            top_rgb = top.rgb()
        occ, color = build_hull(
            front_opaque, front_rgb, side_opaque, side_rgb,
            top_opaque, top_rgb, back_opaque, back_rgb,
        )

    if not occ.any():
        raise ConfigError("Üretilen hacim boş (hiç dolu voksel yok); görüntüleri/eşiği kontrol edin.")

    pixel_size = cfg.resolved_pixel_size(front.height)
    mesh = extract_mesh(occ, color)
    return occ, color, mesh, pixel_size


def _run_blender_headless(extra_args: list[str]) -> int:
    blender_bin = os.environ.get("PIX2VOX_BLENDER") or shutil.which("blender")
    if not blender_bin:
        print(
            "HATA: `blender` çalıştırılabilir dosyası bulunamadı.\n"
            "  - Blender'ı PATH'e ekleyin, veya\n"
            "  - PIX2VOX_BLENDER ortam değişkenini blender.exe yoluna ayarlayın.\n"
            "  - Alternatif: --out dosya.vox ile Blender'sız (saf Python) dışa aktarın.",
            file=sys.stderr,
        )
        return 1
    cmd = [blender_bin, "-b", "--python", str(_HEADLESS_SCRIPT), "--"] + extra_args
    result = subprocess.run(cmd)
    return result.returncode


def cmd_build(args: argparse.Namespace) -> int:
    cfg = _config_from_cli(args)
    out = Path(cfg.out)
    suffix = out.suffix.lower()

    if suffix == ".vox":
        occ, color, _mesh, _px = build_volume_and_mesh(cfg)
        out.parent.mkdir(parents=True, exist_ok=True)
        write_vox(out, occ, color)
        print(f"Yazıldı: {out} ({int(occ.sum())} voksel)")
        return 0

    if suffix in _BLENDER_FORMATS:
        input_path = Path(args.input).resolve()
        toml_path = input_path if input_path.suffix.lower() == ".toml" else None
        extra = ["--out", str(out)]
        if toml_path:
            extra += ["--config", str(toml_path)]
        else:
            extra += ["--front", str(cfg.front)]
            if cfg.side:
                extra += ["--side", str(cfg.side)]
            if cfg.top:
                extra += ["--top", str(cfg.top)]
            if cfg.back:
                extra += ["--back", str(cfg.back)]
            extra += ["--depth", str(cfg.depth), "--alpha-threshold", str(cfg.alpha_threshold)]
            if cfg.inflate:
                extra += ["--inflate", "--inflate-scale", str(cfg.inflate_scale)]
            if cfg.pixel_size:
                extra += ["--pixel-size", str(cfg.pixel_size)]
            else:
                extra += ["--target-height", str(cfg.target_height)]
            if cfg.auto_pixelate:
                extra += [
                    "--auto-pixelate",
                    "--pixelate-height", str(cfg.pixelate_height),
                    "--palette-size", str(cfg.palette_size),
                ]
        return _run_blender_headless(extra)

    print(f"HATA: Desteklenmeyen çıkış uzantısı: {suffix}", file=sys.stderr)
    return 1


def cmd_check(args: argparse.Namespace) -> int:
    cfg = _config_from_cli(args)
    try:
        cfg.validate()
    except ConfigError as exc:
        print(f"GEÇERSİZ AYAR: {exc}", file=sys.stderr)
        return 1

    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        try:
            occ, color, mesh, pixel_size = build_volume_and_mesh(cfg)
        except ConfigError as exc:
            print(f"HATA: {exc}", file=sys.stderr)
            return 1
        for w in caught:
            print(f"UYARI: {w.message}")

    print(f"Mod: {cfg.mode()}")
    print(f"Hacim boyutu (X,Y,Z): {occ.shape}")
    print(f"Dolu voksel sayısı: {int(occ.sum())}")
    print(f"Yüz (quad) sayısı: {len(mesh.faces)} (üçgen: {mesh.triangle_count})")
    print(f"Palet renk sayısı: {mesh.palette.shape[1]}")
    print(f"pixel_size (m/piksel): {pixel_size:.5f}")
    print(f"Tahmini model yüksekliği: {occ.shape[2] * pixel_size:.3f} m")
    if cfg.auto_pixelate:
        print(f"auto_pixelate: açık (hedef yükseklik={cfg.pixelate_height}px, palet={cfg.palette_size} renk)")
    return 0


def cmd_preview(args: argparse.Namespace) -> int:
    cfg = _config_from_cli(args)
    out = Path(getattr(args, "out", None) or "preview.png").resolve()
    input_path = Path(args.input).resolve()
    toml_path = input_path if input_path.suffix.lower() == ".toml" else None
    extra = ["--preview", "--out", str(out)]
    if toml_path:
        extra += ["--config", str(toml_path)]
    else:
        extra += ["--front", str(cfg.front)]
        if cfg.side:
            extra += ["--side", str(cfg.side)]
        if cfg.top:
            extra += ["--top", str(cfg.top)]
        if cfg.auto_pixelate:
            extra += [
                "--auto-pixelate",
                "--pixelate-height", str(cfg.pixelate_height),
                "--palette-size", str(cfg.palette_size),
            ]
    return _run_blender_headless(extra)


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="pix2vox", description="2D sprite -> 3D voxel model")
    sub = parser.add_subparsers(dest="command", required=True)

    def add_common(p: argparse.ArgumentParser) -> None:
        p.add_argument("input", help="TOML config dosyası veya ön (front) PNG görüntüsü")
        p.add_argument("--side", help="Yan görüntü PNG")
        p.add_argument("--top", help="Üst görüntü PNG")
        p.add_argument("--back", help="Arka görüntü PNG (verilmezse ön görüntü aynalanır)")
        p.add_argument("--depth", type=int, help="Extrude kalınlığı (voksel)")
        p.add_argument("--alpha-threshold", dest="alpha_threshold", type=int, help="Alfa eşiği (0-255)")
        p.add_argument("--inflate", action="store_true", default=None, help="Şişirme modunu etkinleştir")
        p.add_argument("--inflate-scale", dest="inflate_scale", type=float, help="Şişirme çarpanı")
        p.add_argument("--pixel-size", dest="pixel_size", type=float, help="Metre/piksel")
        p.add_argument("--target-height", dest="target_height", type=float, help="Hedef model yüksekliği (m)")
        p.add_argument("--no-crop", dest="crop", action="store_false", default=None, help="Şeffaf kenarları kırpma")
        p.add_argument(
            "--auto-pixelate", dest="auto_pixelate", action="store_true", default=None,
            help="Pixel-art olmayan (gölgeli/yüksek çözünürlüklü) çizimleri otomatik küçült + renk azalt",
        )
        p.add_argument(
            "--pixelate-height", dest="pixelate_height", type=int,
            help="auto_pixelate: hedef piksel yüksekliği (varsayılan 64)",
        )
        p.add_argument(
            "--palette-size", dest="palette_size", type=int,
            help="auto_pixelate: hedef renk sayısı, 2-255 (varsayılan 24)",
        )

    p_build = sub.add_parser("build", help="Model üret ve dışa aktar")
    add_common(p_build)
    p_build.add_argument("--out", help="Çıkış dosyası (.vox / .fbx / .glb / .obj / .blend)")
    p_build.set_defaults(func=cmd_build)

    p_check = sub.add_parser("check", help="Ayarları ve görüntüleri doğrula (dışa aktarma yapmaz)")
    add_common(p_check)
    p_check.add_argument("--out", help="(check için yalnızca bilgi amaçlı)")
    p_check.set_defaults(func=cmd_check)

    p_preview = sub.add_parser("preview", help="Blender ile ortografik önizleme PNG'si üret")
    add_common(p_preview)
    p_preview.add_argument("--out", help="Önizleme PNG çıkış yolu (varsayılan: preview.png)")
    p_preview.set_defaults(func=cmd_preview)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_arg_parser()
    args = parser.parse_args(argv)
    try:
        return args.func(args)
    except (ConfigError, VoxError) as exc:
        print(f"HATA: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())

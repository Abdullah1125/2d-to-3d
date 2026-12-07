"""``blender -b --python pix2vox/blender/headless.py -- <argümanlar>`` giriş noktası.

Kullanım::

    blender -b --python pix2vox/blender/headless.py -- --config config.toml --out hero.fbx
    blender -b --python pix2vox/blender/headless.py -- --front front.png --side side.png --out hero.fbx
    blender -b --python pix2vox/blender/headless.py -- --front front.png --preview --out preview.png

``pix2vox/cli.py`` bu betiği ``PIX2VOX_BLENDER`` (veya PATH'teki ``blender``)
aracılığıyla kendisi çağırır; elle çalıştırmak yalnızca hata ayıklama içindir.

**Not:** FBX dışa aktarma yolu Blender 5.0.1'de elle doğrulandı. ``--preview``
ve ``.glb``/``.obj``/``.blend`` çıkışları henüz ayrıca doğrulanmadı.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

_THIS_FILE = Path(__file__).resolve()
_REPO_ROOT = _THIS_FILE.parents[2]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from pix2vox.blender import build as bbuild  # noqa: E402
from pix2vox.cli import build_volume_and_mesh  # noqa: E402
from pix2vox.config import Pix2VoxConfig  # noqa: E402


def _parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="pix2vox-headless")
    parser.add_argument("--config")
    parser.add_argument("--front")
    parser.add_argument("--side")
    parser.add_argument("--top")
    parser.add_argument("--back")
    parser.add_argument("--depth", type=int)
    parser.add_argument("--alpha-threshold", dest="alpha_threshold", type=int)
    parser.add_argument("--inflate", action="store_true", default=False)
    parser.add_argument("--inflate-scale", dest="inflate_scale", type=float)
    parser.add_argument("--pixel-size", dest="pixel_size", type=float)
    parser.add_argument("--target-height", dest="target_height", type=float)
    parser.add_argument("--auto-pixelate", dest="auto_pixelate", action="store_true", default=False)
    parser.add_argument("--pixelate-height", dest="pixelate_height", type=int)
    parser.add_argument("--palette-size", dest="palette_size", type=int)
    parser.add_argument("--out", required=True)
    parser.add_argument("--preview", action="store_true", default=False)
    return parser.parse_args(argv)


def _build_config(args: argparse.Namespace) -> Pix2VoxConfig:
    if args.config:
        cfg = Pix2VoxConfig.from_toml(args.config)
    else:
        if not args.front:
            raise SystemExit("--config veya --front zorunlu.")
        cfg = Pix2VoxConfig(front=Path(args.front))

    if args.side:
        cfg.side = Path(args.side)
    if args.top:
        cfg.top = Path(args.top)
    if args.back:
        cfg.back = Path(args.back)
    if args.depth is not None:
        cfg.depth = args.depth
    if args.alpha_threshold is not None:
        cfg.alpha_threshold = args.alpha_threshold
    if args.inflate:
        cfg.inflate = True
    if args.inflate_scale is not None:
        cfg.inflate_scale = args.inflate_scale
    if args.pixel_size is not None:
        cfg.pixel_size = args.pixel_size
    if args.target_height is not None:
        cfg.target_height = args.target_height
    if args.auto_pixelate:
        cfg.auto_pixelate = True
    if args.pixelate_height is not None:
        cfg.pixelate_height = args.pixelate_height
    if args.palette_size is not None:
        cfg.palette_size = args.palette_size
    return cfg


def main() -> None:
    argv = sys.argv
    if "--" in argv:
        argv = argv[argv.index("--") + 1 :]
    else:
        argv = []
    args = _parse_args(argv)
    cfg = _build_config(args)

    occ, _color, mesh, pixel_size = build_volume_and_mesh(cfg)
    obj = bbuild.build_object(mesh, occ.shape, pixel_size)

    out_path = Path(args.out)
    if args.preview:
        bbuild.render_preview(obj, out_path)
    else:
        bbuild.export(obj, out_path)


if __name__ == "__main__":
    main()

from pathlib import Path

import numpy as np
from PIL import Image

from pix2vox.cli import main

_EXAMPLES = Path(__file__).resolve().parent.parent / "examples"


def _make_sprite(path: Path, w: int, h: int) -> None:
    arr = np.zeros((h, w, 4), dtype=np.uint8)
    arr[2:-2, 2:-2] = (200, 50, 50, 255)
    Image.fromarray(arr, "RGBA").save(path)


def test_build_vox_from_single_image(tmp_path):
    front = tmp_path / "front.png"
    _make_sprite(front, 8, 10)
    out = tmp_path / "out.vox"
    code = main(["build", str(front), "--depth", "2", "--out", str(out)])
    assert code == 0
    assert out.exists()


def test_check_reports_mode(tmp_path, capsys):
    front = tmp_path / "front.png"
    _make_sprite(front, 8, 10)
    code = main(["check", str(front)])
    captured = capsys.readouterr()
    assert code == 0
    assert "Mod: extrude" in captured.out


def test_check_fails_on_missing_front(tmp_path, capsys):
    code = main(["check", str(tmp_path / "missing.png")])
    assert code == 1


def test_build_from_example_toml(tmp_path):
    toml_src = (_EXAMPLES / "hero.toml").read_text()
    work_dir = tmp_path / "ex"
    work_dir.mkdir()
    (work_dir / "front.png").write_bytes((_EXAMPLES / "front.png").read_bytes())
    (work_dir / "side.png").write_bytes((_EXAMPLES / "side.png").read_bytes())
    out = work_dir / "hero.vox"
    toml_text = toml_src.replace('out = "hero.vox"', f'out = "{out.name}"')
    toml_path = work_dir / "hero.toml"
    toml_path.write_text(toml_text)

    code = main(["build", str(toml_path)])
    assert code == 0
    assert out.exists()

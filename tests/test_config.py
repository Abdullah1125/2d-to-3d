from pathlib import Path

import pytest

from pix2vox.config import ConfigError, Pix2VoxConfig


def test_mode_detection():
    assert Pix2VoxConfig(front="f.png").mode() == "extrude"  # type: ignore[arg-type]
    assert Pix2VoxConfig(front="f.png", side="s.png").mode() == "hull"  # type: ignore[arg-type]
    assert Pix2VoxConfig(front="f.png", inflate=True).mode() == "inflate"  # type: ignore[arg-type]


def test_validate_requires_front():
    cfg = Pix2VoxConfig()
    with pytest.raises(ConfigError):
        cfg.validate()


def test_validate_rejects_missing_file(tmp_path):
    cfg = Pix2VoxConfig(front=tmp_path / "missing.png")
    with pytest.raises(ConfigError):
        cfg.validate()


def test_validate_rejects_bad_alpha_threshold(tmp_path):
    front = tmp_path / "f.png"
    front.write_bytes(b"\x89PNG")
    cfg = Pix2VoxConfig(front=front, alpha_threshold=300)
    with pytest.raises(ConfigError):
        cfg.validate()


def test_inflate_rejects_side_or_top(tmp_path):
    front = tmp_path / "f.png"
    front.write_bytes(b"\x89PNG")
    side = tmp_path / "s.png"
    side.write_bytes(b"\x89PNG")
    cfg = Pix2VoxConfig(front=front, side=side, inflate=True)
    with pytest.raises(ConfigError):
        cfg.validate()


def test_validate_rejects_bad_palette_size(tmp_path):
    front = tmp_path / "f.png"
    front.write_bytes(b"\x89PNG")
    cfg = Pix2VoxConfig(front=front, auto_pixelate=True, palette_size=1)
    with pytest.raises(ConfigError):
        cfg.validate()


def test_validate_rejects_bad_pixelate_height(tmp_path):
    front = tmp_path / "f.png"
    front.write_bytes(b"\x89PNG")
    cfg = Pix2VoxConfig(front=front, auto_pixelate=True, pixelate_height=0)
    with pytest.raises(ConfigError):
        cfg.validate()


def test_from_toml_resolves_paths_relative_to_config(tmp_path):
    (tmp_path / "front.png").write_bytes(b"\x89PNG")
    toml_path = tmp_path / "cfg.toml"
    toml_path.write_text('front = "front.png"\ntarget_height = 1.5\n')
    cfg = Pix2VoxConfig.from_toml(toml_path)
    assert cfg.front == tmp_path / "front.png"
    assert cfg.target_height == 1.5


def test_from_toml_rejects_unknown_key(tmp_path):
    toml_path = tmp_path / "cfg.toml"
    toml_path.write_text('front = "front.png"\nnot_a_real_option = 1\n')
    with pytest.raises(ConfigError):
        Pix2VoxConfig.from_toml(toml_path)


def test_resolved_pixel_size_from_target_height():
    cfg = Pix2VoxConfig(front="f.png", target_height=1.8)  # type: ignore[arg-type]
    assert abs(cfg.resolved_pixel_size(36) - 0.05) < 1e-9


def test_resolved_pixel_size_explicit_overrides_target_height():
    cfg = Pix2VoxConfig(front="f.png", pixel_size=0.1, target_height=1.8)  # type: ignore[arg-type]
    assert cfg.resolved_pixel_size(36) == 0.1

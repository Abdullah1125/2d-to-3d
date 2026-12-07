"""Pix2Vox ayarları: dataclass + TOML okuma + doğrulama."""

from __future__ import annotations

from dataclasses import dataclass, field, fields
from pathlib import Path
from typing import Any

try:
    import tomllib
except ModuleNotFoundError:  # Python 3.10
    import tomli as tomllib  # type: ignore[no-redef]


class ConfigError(ValueError):
    """Geçersiz/eksik ayar hatası."""


@dataclass
class Pix2VoxConfig:
    """Pix2Vox build ayarları.

    Her alan hem TOML dosyasında hem Blender eklenti panelinde aynı isimle
    görünür (tooltip açıklamaları için bkz. docs/KULLANIM.md).
    """

    # Girdi görüntüleri
    front: Path | None = None
    side: Path | None = None
    top: Path | None = None
    back: Path | None = None

    # Görüntü işleme
    alpha_threshold: int = 1  # bu değerin altındaki alfa = şeffaf (yok)
    crop: bool = True  # şeffaf kenarları kırp

    # Pixel-art olmayan (gölgeli/yüksek çözünürlüklü) çizimler için ön-işlem
    auto_pixelate: bool = False  # açılırsa küçült + renk sayısını azalt (posterize)
    pixelate_height: int = 64  # auto_pixelate: hedef piksel yüksekliği
    palette_size: int = 24  # auto_pixelate: hedef renk sayısı (2-255)

    # Hacim üretimi
    depth: int = 1  # yalnızca tek görüntü (extrude) modunda: kalınlık (piksel/voxel)
    inflate: bool = False  # tek görüntüde kenardan merkeze şişirme
    inflate_scale: float = 1.0  # şişirme gücü (mesafe dönüşümü çarpanı)

    # Ölçek
    pixel_size: float | None = None  # metre / piksel; verilmezse target_height'tan hesaplanır
    target_height: float = 1.8  # metre; pixel_size verilmediğinde kullanılır

    # Çıkış
    out: Path = Path("out.fbx")

    def mode(self) -> str:
        """Hangi hacim üretim modunun kullanılacağını belirler."""
        if self.inflate:
            return "inflate"
        if self.side is not None or self.top is not None:
            return "hull"
        return "extrude"

    def validate(self) -> None:
        if self.front is None:
            raise ConfigError("`front` (ön görüntü) zorunludur.")
        for name in ("front", "side", "top", "back"):
            p: Path | None = getattr(self, name)
            if p is not None and not Path(p).is_file():
                raise ConfigError(f"`{name}` dosyası bulunamadı: {p}")
        if not (0 <= self.alpha_threshold <= 255):
            raise ConfigError("`alpha_threshold` 0-255 aralığında olmalı.")
        if self.pixelate_height < 1:
            raise ConfigError("`pixelate_height` en az 1 olmalı.")
        if not (2 <= self.palette_size <= 255):
            raise ConfigError("`palette_size` 2-255 aralığında olmalı.")
        if self.depth < 1:
            raise ConfigError("`depth` en az 1 olmalı.")
        if self.inflate_scale <= 0:
            raise ConfigError("`inflate_scale` pozitif olmalı.")
        if self.pixel_size is not None and self.pixel_size <= 0:
            raise ConfigError("`pixel_size` pozitif olmalı.")
        if self.target_height <= 0:
            raise ConfigError("`target_height` pozitif olmalı.")
        if self.inflate and (self.side is not None or self.top is not None):
            raise ConfigError(
                "`inflate` modu yalnızca tek görüntü ile kullanılabilir "
                "(side/top ile birlikte desteklenmez)."
            )

    @classmethod
    def from_dict(cls, data: dict[str, Any], base_dir: Path | None = None) -> "Pix2VoxConfig":
        base_dir = base_dir or Path(".")
        known = {f.name for f in fields(cls)}
        unknown = set(data) - known
        if unknown:
            raise ConfigError(f"Tanınmayan ayar(lar): {', '.join(sorted(unknown))}")
        kwargs: dict[str, Any] = {}
        for key, value in data.items():
            if key in ("front", "side", "top", "back", "out") and value is not None:
                value = base_dir / value
            kwargs[key] = value
        return cls(**kwargs)

    @classmethod
    def from_toml(cls, path: str | Path) -> "Pix2VoxConfig":
        path = Path(path)
        with path.open("rb") as fp:
            data = tomllib.load(fp)
        return cls.from_dict(data, base_dir=path.parent)

    def resolved_pixel_size(self, front_height_px: int) -> float:
        """Metre/piksel ölçeğini döndürür (pixel_size verilmişse onu, yoksa target_height'tan hesaplar)."""
        if self.pixel_size is not None:
            return self.pixel_size
        if front_height_px <= 0:
            raise ConfigError("Ön görüntü yüksekliği 0 olamaz.")
        return self.target_height / front_height_px

"""Pix2Vox Blender eklentisi: N paneli ▸ Pix2Vox (Preview / Build / Export).

Bu dosya **gömülü** (vendored) bir ``pix2vox`` çekirdek paket kopyasına
bağımlıdır: ``tools/build_addon.py`` ile üretilen ``dist/pix2vox_addon.zip``
içinde bu paket zaten ``pix2vox_addon/pix2vox/`` altında bulunur, kullanıcı
ayrıca ``pip install`` yapmak zorunda kalmaz.

**Not:** Bu eklenti gerçek bir Blender içinde test edilmemiştir (bu depoda
``bpy`` yok). CLAUDE.md'deki Blender notlarına göre yazılmıştır; kullanmadan
önce Blender 4.2+ üzerinde deneyin ve hataları bildirin.
"""

from __future__ import annotations

import sys
from pathlib import Path

bl_info = {
    "name": "Pix2Vox",
    "author": "Pix2Vox",
    "version": (0, 1, 0),
    "blender": (4, 2, 0),
    "location": "3D Görünüm > N Paneli > Pix2Vox",
    "description": "2D pixel-art sprite'tan 3D voxel model üretir (extrude/hull/inflate).",
    "category": "Object",
}

_THIS_DIR = Path(__file__).resolve().parent
if str(_THIS_DIR) not in sys.path:
    sys.path.insert(0, str(_THIS_DIR))  # gömülü pix2vox/ paketini bulmak için

import bpy  # noqa: E402
from bpy.props import (  # noqa: E402
    BoolProperty,
    FloatProperty,
    IntProperty,
    PointerProperty,
    StringProperty,
)
from bpy.types import Operator, Panel, PropertyGroup  # noqa: E402

from pix2vox.blender import build as bbuild  # noqa: E402
from pix2vox.cli import build_volume_and_mesh  # noqa: E402
from pix2vox.config import ConfigError, Pix2VoxConfig  # noqa: E402

_PREVIEW_OBJ_NAME = "Pix2Vox_Preview"
_BUILD_OBJ_NAME = "Pix2Vox"


class Pix2VoxSettings(PropertyGroup):
    front: StringProperty(
        name="Ön Görüntü",
        description="Karakterin önden göründüğü PNG (zorunlu)",
        subtype="FILE_PATH",
    )
    side: StringProperty(
        name="Yan Görüntü",
        description="Karakterin sağa bakan yan görünümü PNG (verilirse 'hull' modu kullanılır)",
        subtype="FILE_PATH",
    )
    top: StringProperty(
        name="Üst Görüntü",
        description="Karakterin üstten göründüğü PNG (isteğe bağlı, yan görüntüyle birlikte)",
        subtype="FILE_PATH",
    )
    back: StringProperty(
        name="Arka Görüntü",
        description="Arka görünüm PNG (verilmezse ön görüntü aynalanıp koyulaştırılır)",
        subtype="FILE_PATH",
    )
    alpha_threshold: IntProperty(
        name="Alfa Eşiği",
        description="Bu değerin altındaki alfa (şeffaflık) değerleri boş piksel sayılır (0-255)",
        default=1,
        min=0,
        max=255,
    )
    depth: IntProperty(
        name="Kalınlık (Extrude)",
        description="Yalnızca tek görüntü (extrude) modunda: modelin voksel kalınlığı",
        default=1,
        min=1,
        max=256,
    )
    inflate: BoolProperty(
        name="Şişirme (Inflate)",
        description="Tek görüntüde kenarlardan merkeze doğru yuvarlak/yastık görünümü üretir "
        "(yan/üst görüntü ile birlikte kullanılamaz)",
        default=False,
    )
    inflate_scale: FloatProperty(
        name="Şişirme Çarpanı",
        description="Şişirme (inflate) gücü; 1.0 varsayılan, büyütmek daha yuvarlak yapar",
        default=1.0,
        min=0.01,
        max=10.0,
    )
    use_pixel_size: BoolProperty(
        name="Elle Ölçek",
        description="Açıksa 'Piksel Boyutu' kullanılır; kapalıysa 'Hedef Yükseklik'ten otomatik hesaplanır",
        default=False,
    )
    pixel_size: FloatProperty(
        name="Piksel Boyutu (m)",
        description="1 pikselin kaç metre olacağı (yalnızca 'Elle Ölçek' açıkken kullanılır)",
        default=0.02,
        min=0.0001,
        max=10.0,
    )
    target_height: FloatProperty(
        name="Hedef Yükseklik (m)",
        description="Modelin toplam yüksekliği bu değere gelecek şekilde ölçeklenir (varsayılan 1.8 m)",
        default=1.8,
        min=0.01,
        max=100.0,
    )
    out: StringProperty(
        name="Çıkış Dosyası",
        description="Dışa aktarma yolu (.fbx / .glb / .obj / .blend / .vox)",
        subtype="FILE_PATH",
        default="//pix2vox_export.fbx",
    )
    auto_pixelate: BoolProperty(
        name="Otomatik Pixel'leştir",
        description="Pixel-art olmayan (gölgeli/yüksek çözünürlüklü) çizimler için: "
        "görüntüyü otomatik küçültür ve renk sayısını azaltır (posterize)",
        default=False,
    )
    pixelate_height: IntProperty(
        name="Hedef Yükseklik (px)",
        description="Otomatik pixel'leştirme sonrası görüntü yüksekliği (piksel)",
        default=64,
        min=1,
        max=1024,
    )
    palette_size: IntProperty(
        name="Renk Sayısı",
        description="Otomatik pixel'leştirme sonrası hedef renk sayısı (az = daha bloklu/az poligon)",
        default=24,
        min=2,
        max=255,
    )


def _config_from_settings(s: Pix2VoxSettings) -> Pix2VoxConfig:
    cfg = Pix2VoxConfig(
        front=Path(bpy.path.abspath(s.front)) if s.front else None,
        side=Path(bpy.path.abspath(s.side)) if s.side else None,
        top=Path(bpy.path.abspath(s.top)) if s.top else None,
        back=Path(bpy.path.abspath(s.back)) if s.back else None,
        alpha_threshold=s.alpha_threshold,
        depth=s.depth,
        inflate=s.inflate,
        inflate_scale=s.inflate_scale,
        pixel_size=s.pixel_size if s.use_pixel_size else None,
        target_height=s.target_height,
        out=Path(bpy.path.abspath(s.out)) if s.out else Path("pix2vox_export.fbx"),
        auto_pixelate=s.auto_pixelate,
        pixelate_height=s.pixelate_height,
        palette_size=s.palette_size,
    )
    return cfg


def _remove_object_if_exists(name: str) -> None:
    obj = bpy.data.objects.get(name)
    if obj is None:
        return
    mesh = obj.data
    bpy.data.objects.remove(obj, do_unlink=True)
    if mesh and mesh.users == 0:
        bpy.data.meshes.remove(mesh)


def _build_common(self: Operator, settings: Pix2VoxSettings, obj_name: str):
    cfg = _config_from_settings(settings)
    try:
        occ, _color, mesh, pixel_size = build_volume_and_mesh(cfg)
    except ConfigError as exc:
        self.report({"ERROR"}, str(exc))
        return None
    except Exception as exc:  # noqa: BLE001 - kullanıcıya anlaşılır hata göster
        self.report({"ERROR"}, f"Beklenmeyen hata: {exc}")
        return None

    _remove_object_if_exists(obj_name)
    obj = bbuild.build_object(mesh, occ.shape, pixel_size, name=obj_name)
    self.report({"INFO"}, f"{int(occ.sum())} voksel, {len(mesh.faces)} yüz üretildi.")
    return obj


class PIX2VOX_OT_preview(Operator):
    bl_idname = "pix2vox.preview"
    bl_label = "Preview"
    bl_description = "Ayarlara göre geçici bir önizleme mesh'i oluşturur (sahneye eklenir, dışa aktarılmaz)"

    def execute(self, context):
        settings = context.scene.pix2vox
        _remove_object_if_exists(_BUILD_OBJ_NAME)
        obj = _build_common(self, settings, _PREVIEW_OBJ_NAME)
        if obj is None:
            return {"CANCELLED"}
        return {"FINISHED"}


class PIX2VOX_OT_build(Operator):
    bl_idname = "pix2vox.build"
    bl_label = "Build"
    bl_description = "Modeli kalıcı olarak sahneye ekler (dışa aktarmadan önce elle düzenleyebilirsiniz)"

    def execute(self, context):
        settings = context.scene.pix2vox
        _remove_object_if_exists(_PREVIEW_OBJ_NAME)
        obj = _build_common(self, settings, _BUILD_OBJ_NAME)
        if obj is None:
            return {"CANCELLED"}
        return {"FINISHED"}


class PIX2VOX_OT_export(Operator):
    bl_idname = "pix2vox.export"
    bl_label = "Export"
    bl_description = "Sahnedeki Pix2Vox nesnesini 'Çıkış Dosyası' yoluna dışa aktarır (.fbx/.glb/.obj/.blend)"

    def execute(self, context):
        settings = context.scene.pix2vox
        obj = bpy.data.objects.get(_BUILD_OBJ_NAME) or bpy.data.objects.get(_PREVIEW_OBJ_NAME)
        if obj is None:
            self.report({"ERROR"}, "Önce 'Build' ile bir model oluşturun.")
            return {"CANCELLED"}
        out_path = Path(bpy.path.abspath(settings.out))
        try:
            if out_path.suffix.lower() == ".vox":
                from pix2vox.export_vox import write_vox

                cfg = _config_from_settings(settings)
                occ, color, _mesh, _px = build_volume_and_mesh(cfg)
                write_vox(out_path, occ, color)
            else:
                bbuild.export(obj, out_path)
        except Exception as exc:  # noqa: BLE001
            self.report({"ERROR"}, f"Dışa aktarma hatası: {exc}")
            return {"CANCELLED"}
        self.report({"INFO"}, f"Dışa aktarıldı: {out_path}")
        return {"FINISHED"}


class PIX2VOX_PT_panel(Panel):
    bl_idname = "PIX2VOX_PT_panel"
    bl_label = "Pix2Vox"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "Pix2Vox"

    def draw(self, context):
        layout = self.layout
        s = context.scene.pix2vox

        col = layout.column()
        col.label(text="Görüntüler")
        col.prop(s, "front")
        col.prop(s, "side")
        col.prop(s, "top")
        col.prop(s, "back")

        col = layout.column()
        col.label(text="Pixel-Art Olmayan Çizimler İçin")
        col.prop(s, "auto_pixelate")
        if s.auto_pixelate:
            col.prop(s, "pixelate_height")
            col.prop(s, "palette_size")

        col = layout.column()
        col.label(text="Hacim Ayarları")
        col.prop(s, "alpha_threshold")
        col.prop(s, "depth")
        col.prop(s, "inflate")
        if s.inflate:
            col.prop(s, "inflate_scale")

        col = layout.column()
        col.label(text="Ölçek")
        col.prop(s, "use_pixel_size")
        if s.use_pixel_size:
            col.prop(s, "pixel_size")
        else:
            col.prop(s, "target_height")

        col = layout.column()
        col.label(text="Çıkış")
        col.prop(s, "out")

        row = layout.row(align=True)
        row.operator(PIX2VOX_OT_preview.bl_idname)
        row.operator(PIX2VOX_OT_build.bl_idname)
        layout.operator(PIX2VOX_OT_export.bl_idname)


_CLASSES = (
    Pix2VoxSettings,
    PIX2VOX_OT_preview,
    PIX2VOX_OT_build,
    PIX2VOX_OT_export,
    PIX2VOX_PT_panel,
)


def register() -> None:
    for cls in _CLASSES:
        bpy.utils.register_class(cls)
    bpy.types.Scene.pix2vox = PointerProperty(type=Pix2VoxSettings)


def unregister() -> None:
    del bpy.types.Scene.pix2vox
    for cls in reversed(_CLASSES):
        bpy.utils.unregister_class(cls)


if __name__ == "__main__":
    register()

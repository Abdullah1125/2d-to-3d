"""Mesh verisini bpy objesine çevirir, palet dokusu + materyal uygular, dışa aktarır.

**Not:** Bu modül yalnızca Blender içinde (``bpy``) çalışır. FBX dışa
aktarma yolu (``export_fbx``) Blender 5.0.1'de elle doğrulandı (hatasız
tamamlandı). ``export_glb``/``export_obj``/``export_blend`` ve
``render_preview`` henüz ayrıca doğrulanmadı; CLAUDE.md'deki Blender
notlarına (API farkları için try/except, palet dokusu + UV ile
renklendirme, FBX ayarları) göre yazılmıştır ama uçtan uca test edilmeden
"çalışıyor" diye sunulmamalıdır.

Izgara -> Blender koordinat dönüşümü (bkz. CLAUDE.md "Koordinat ve ölçek
kuralları"): ``mesher.py`` köşeleri voksel ızgara biriminde (köşe
koordinatları) verir; burada merkezlenip ölçeklenir:

- Blender X = (grid_x - X_n/2) * pixel_size           (sola/sağa ortalı)
- Blender Y = -(grid_y - Y_n/2) * pixel_size          (işaret ters: ön = -Y)
- Blender Z = grid_z * pixel_size                      (taban: Z=0)
"""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

import numpy as np

import bpy  # type: ignore

if TYPE_CHECKING:
    from pix2vox.mesher import MeshData


def grid_to_world(vertices: np.ndarray, occ_shape: tuple[int, int, int], pixel_size: float) -> np.ndarray:
    x_n, y_n, _z_n = occ_shape
    v = vertices.astype(np.float64)
    out = np.empty_like(v)
    out[:, 0] = (v[:, 0] - x_n / 2.0) * pixel_size
    out[:, 1] = -(v[:, 1] - y_n / 2.0) * pixel_size
    out[:, 2] = v[:, 2] * pixel_size
    return out


def create_palette_image(name: str, palette: np.ndarray) -> "bpy.types.Image":
    """``palette`` (1, N, 4) uint8 -> tek satırlık Blender görüntüsü."""
    n = palette.shape[1]
    img = bpy.data.images.new(name, width=max(n, 1), height=1, alpha=True)
    if n == 0:
        img.pixels.foreach_set([0.0, 0.0, 0.0, 1.0])
        return img
    flat = (palette[0].astype(np.float32) / 255.0).reshape(-1)
    img.pixels.foreach_set(flat.tolist())
    img.pack()
    return img


def create_material(name: str, image: "bpy.types.Image") -> "bpy.types.Material":
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links
    nodes.clear()

    bsdf = nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (200, 0)
    out = nodes.new("ShaderNodeOutputMaterial")
    out.location = (450, 0)
    links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    tex = nodes.new("ShaderNodeTexImage")
    tex.location = (-200, 0)
    tex.image = image
    tex.interpolation = "Closest"  # pixel-art bulanıklaşmasın
    links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])

    return mat


def build_mesh_data(mesh: "MeshData", occ_shape: tuple[int, int, int], pixel_size: float, name: str = "Pix2Vox") -> "bpy.types.Mesh":
    world_verts = grid_to_world(mesh.vertices, occ_shape, pixel_size)
    bpy_mesh = bpy.data.meshes.new(name)
    bpy_mesh.from_pydata(world_verts.tolist(), [], [list(f) for f in mesh.faces])
    bpy_mesh.update()

    uv_layer = bpy_mesh.uv_layers.new(name="PaletteUV")
    for poly in bpy_mesh.polygons:
        face_uvs = mesh.face_uv[poly.index]
        for local_i, loop_index in enumerate(poly.loop_indices):
            uv_layer.data[loop_index].uv = face_uvs[local_i]

    return bpy_mesh


def build_object(mesh: "MeshData", occ_shape: tuple[int, int, int], pixel_size: float, name: str = "Pix2Vox") -> "bpy.types.Object":
    bpy_mesh = build_mesh_data(mesh, occ_shape, pixel_size, name=name)

    image = create_palette_image(f"{name}_Palette", mesh.palette)
    material = create_material(f"{name}_Material", image)
    bpy_mesh.materials.append(material)

    obj = bpy.data.objects.new(name, bpy_mesh)
    bpy.context.scene.collection.objects.link(obj)
    bpy.context.view_layer.objects.active = obj
    obj.select_set(True)

    # Orijin: ayak tabanı (Z=0, X/Y merkez) zaten mesh verisinde doğru yerde;
    # obje orijini dünya orijiniyle çakışsın.
    obj.location = (0.0, 0.0, 0.0)
    return obj


# --------------------------------------------------------------------------
# Dışa aktarma
# --------------------------------------------------------------------------


def _try_ops(*callables):
    """Blender sürümleri arasında operatör adı/parametre farkları için sırayla dene."""
    last_exc: Exception | None = None
    for fn in callables:
        try:
            fn()
            return
        except Exception as exc:  # noqa: BLE001 - sürüm farkına toleranslı yeniden deneme
            last_exc = exc
    if last_exc is not None:
        raise last_exc


def export_fbx(path: Path) -> None:
    bpy.ops.export_scene.fbx(
        filepath=str(path),
        use_selection=True,
        apply_scale_options="FBX_SCALE_ALL",
        axis_forward="-Z",
        axis_up="Y",
        use_mesh_modifiers=True,
        path_mode="COPY",
        embed_textures=True,
        object_types={"MESH"},
    )


def export_glb(path: Path) -> None:
    bpy.ops.export_scene.gltf(
        filepath=str(path),
        use_selection=True,
        export_format="GLB",
    )


def export_obj(path: Path) -> None:
    def _new_obj():
        bpy.ops.wm.obj_export(filepath=str(path), export_selected_objects=True)

    def _old_obj():
        bpy.ops.export_scene.obj(filepath=str(path), use_selection=True)

    _try_ops(_new_obj, _old_obj)


def export_blend(path: Path) -> None:
    bpy.ops.wm.save_as_mainfile(filepath=str(path), copy=True)


def export(obj: "bpy.types.Object", path: Path) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    suffix = path.suffix.lower()
    for o in bpy.data.objects:
        o.select_set(o is obj)
    if suffix == ".fbx":
        export_fbx(path)
    elif suffix in (".glb", ".gltf"):
        export_glb(path)
    elif suffix == ".obj":
        export_obj(path)
    elif suffix == ".blend":
        export_blend(path)
    else:
        raise ValueError(f"Desteklenmeyen dışa aktarma uzantısı: {suffix}")


# --------------------------------------------------------------------------
# Önizleme (ortografik render)
# --------------------------------------------------------------------------


def render_preview(obj: "bpy.types.Object", out_path: Path, resolution: int = 512) -> None:
    scene = bpy.context.scene

    for engine in ("BLENDER_EEVEE_NEXT", "BLENDER_EEVEE", "BLENDER_WORKBENCH"):
        try:
            scene.render.engine = engine
            break
        except Exception:  # noqa: BLE001 - sürüme göre enum adı değişebilir
            continue

    dims = obj.dimensions
    cam_data = bpy.data.cameras.new("Pix2VoxPreviewCam")
    cam_data.type = "ORTHO"
    cam_data.ortho_scale = max(dims.x, dims.y, dims.z) * 1.4 + 0.01
    cam_obj = bpy.data.objects.new("Pix2VoxPreviewCam", cam_data)
    bpy.context.scene.collection.objects.link(cam_obj)
    cam_obj.location = (0.0, -max(dims.y, 1.0) * 3.0, dims.z / 2.0)
    cam_obj.rotation_euler = (1.5707963, 0.0, 0.0)  # +X etrafında 90°: -Y'ye bak
    scene.camera = cam_obj

    try:
        scene.view_settings.view_transform = "Standard"
    except Exception:  # noqa: BLE001 - sürüme göre enum adı değişebilir
        pass

    scene.render.resolution_x = resolution
    scene.render.resolution_y = resolution
    scene.render.filepath = str(out_path)
    scene.render.image_settings.file_format = "PNG"
    bpy.ops.render.render(write_still=True)

    bpy.data.objects.remove(cam_obj, do_unlink=True)
    bpy.data.cameras.remove(cam_data)

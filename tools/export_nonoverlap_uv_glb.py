import sys
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import math
from pathlib import Path
import bpy
from mathutils import Vector

WORK_DIR = Path(r"E:\Agent\TFTF-blender\build\toxitron_hunyuan")
FULL_OBJ = WORK_DIR / "nemesis_full_submesh.obj"
OUT_GLB = WORK_DIR / "toxitron_base_white_nonoverlap_uv.glb"


def main():
    bpy.ops.wm.read_factory_settings(use_empty=True)

    # Import with exact same orientation & normalization as toxitron_base_white_full.glb
    bpy.ops.wm.obj_import(
        filepath=str(FULL_OBJ),
        forward_axis='NEGATIVE_Z',
        up_axis='Y',
    )
    objs = [o for o in bpy.context.scene.objects if o.type == 'MESH']
    if not objs:
        raise RuntimeError(f"No mesh imported from {FULL_OBJ}")
    obj = objs[0]
    obj.name = "Toxitron_NonOverlapUV"

    bpy.context.view_layer.objects.active = obj
    obj.select_set(True)
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)

    bbox = [obj.matrix_world @ Vector(corner) for corner in obj.bound_box]
    xs = [p.x for p in bbox]
    ys = [p.y for p in bbox]
    zs = [p.z for p in bbox]
    cx = (min(xs) + max(xs)) * 0.5
    cy = (min(ys) + max(ys)) * 0.5
    min_z = min(zs)
    height = max(zs) - min_z

    obj.location = Vector((-cx, -cy, -min_z))
    bpy.ops.object.transform_apply(location=True, rotation=False, scale=False)

    s = 2.0 / height
    obj.scale = Vector((s, s, s))
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)

    # Assign a single clean white PBR material so Hunyuan 3D paints one unified non-overlapping atlas
    obj.data.materials.clear()
    mat = bpy.data.materials.new(name="mat_toxitron_unified")
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    if bsdf:
        bsdf.inputs["Base Color"].default_value = (0.85, 0.85, 0.85, 1.0)
        bsdf.inputs["Roughness"].default_value = 0.5
        bsdf.inputs["Metallic"].default_value = 0.0
    obj.data.materials.append(mat)
    for poly in obj.data.polygons:
        poly.material_index = 0

    # Ensure active UV layer exists and unwrap with Smart UV Project (zero overlapping islands)
    if not obj.data.uv_layers:
        obj.data.uv_layers.new(name="UVMap")
    obj.data.uv_layers.active_index = 0

    bpy.ops.object.mode_set(mode='EDIT')
    bpy.ops.mesh.select_all(action='SELECT')
    bpy.ops.uv.smart_project(
        angle_limit=math.radians(66.0),
        island_margin=0.008,
        area_weight=0.0,
        correct_aspect=True,
        scale_to_bounds=False,
    )
    bpy.ops.uv.select_all(action='SELECT')
    bpy.ops.uv.pack_islands(rotate=True, margin=0.006)
    bpy.ops.object.mode_set(mode='OBJECT')

    # Verify UV bounds
    uv_data = obj.data.uv_layers.active.data
    us = [l.uv.x for l in uv_data]
    vs = [l.uv.y for l in uv_data]
    print(f"[UV Check] Loops={len(uv_data)}, U=[{min(us):.4f}, {max(us):.4f}], V=[{min(vs):.4f}, {max(vs):.4f}]")

    # Export GLB
    bpy.ops.object.select_all(action='DESELECT')
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj
    bpy.ops.export_scene.gltf(
        filepath=str(OUT_GLB),
        export_format='GLB',
        use_selection=True,
        export_texcoords=True,
        export_normals=True,
        export_materials='EXPORT',
        export_yup=True,
    )
    print(f"[OK] Exported Non-Overlapping UV GLB: {OUT_GLB} ({OUT_GLB.stat().st_size} bytes)")


if __name__ == "__main__":
    main()

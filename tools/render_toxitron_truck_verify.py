import sys
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import math
from pathlib import Path
import bpy
from mathutils import Vector

ROOT = Path(r"E:\Agent\TFTF-blender")
VEH_DIR = ROOT / "build" / "toxitron_hunyuan" / "vehicle"
TRUCK_OBJ = VEH_DIR / "nemesis_truck_submesh.obj"
ROBOT_DIR = ROOT / "build" / "toxitron_hunyuan"

TEX_MAIN = ROOT / "assets_redeco" / "cha_toxitron_main_a.png"
TEX_MAIN_NM = ROOT / "assets_redeco" / "cha_toxitron_main_NM.png"
TEX_MISC = ROOT / "assets_redeco" / "cha_toxitron_tform_misc_A.png"
TEX_MISC_NM = ROBOT_DIR / "tform_misc_NM.png"
OUT_RENDER_DIR = VEH_DIR / "verify_renders"
OUT_RENDER_DIR.mkdir(parents=True, exist_ok=True)


def clear_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)


def make_mat(name, diff_path, nm_path, uv_scale=(1.0, 1.0), uv_offset=(0.0, 0.0)):
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Roughness"].default_value = 0.42
    bsdf.inputs["Metallic"].default_value = 0.18

    tc = nt.nodes.new("ShaderNodeTexCoord")
    mp = nt.nodes.new("ShaderNodeMapping")
    mp.inputs["Location"].default_value = (uv_offset[0], uv_offset[1], 0.0)
    mp.inputs["Scale"].default_value = (uv_scale[0], uv_scale[1], 1.0)
    nt.links.new(tc.outputs["UV"], mp.inputs["Vector"])

    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.image = bpy.data.images.load(str(diff_path))
    nt.links.new(mp.outputs["Vector"], tex.inputs["Vector"])
    nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])

    if nm_path and nm_path.exists():
        tex_nm = nt.nodes.new("ShaderNodeTexImage")
        im_nm = bpy.data.images.load(str(nm_path))
        im_nm.colorspace_settings.name = 'Non-Color'
        tex_nm.image = im_nm
        nt.links.new(mp.outputs["Vector"], tex_nm.inputs["Vector"])
        nmn = nt.nodes.new("ShaderNodeNormalMap")
        nmn.inputs["Strength"].default_value = 0.85
        nt.links.new(tex_nm.outputs["Color"], nmn.inputs["Color"])
        nt.links.new(nmn.outputs["Normal"], bsdf.inputs["Normal"])

    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    return mat


def main():
    clear_scene()
    bpy.ops.wm.obj_import(filepath=str(TRUCK_OBJ), forward_axis='NEGATIVE_Z', up_axis='Y')
    obj = [o for o in bpy.context.scene.objects if o.type == 'MESH'][0]
    bpy.context.view_layer.objects.active = obj
    obj.select_set(True)
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)

    pts = [obj.matrix_world @ Vector(c) for c in obj.bound_box]
    xs, ys, zs = [p.x for p in pts], [p.y for p in pts], [p.z for p in pts]
    cx, cy, min_z = (min(xs)+max(xs))*0.5, (min(ys)+max(ys))*0.5, min(zs)
    max_dim = max(max(xs)-min(xs), max(ys)-min(ys), max(zs)-min(zs))
    obj.location = Vector((-cx, -cy, -min_z))
    bpy.ops.object.transform_apply(location=True, rotation=False, scale=False)
    s = 2.0 / max_dim
    obj.scale = Vector((s, s, s))
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)

    m_tform = make_mat("Tform_609F", TEX_MISC, TEX_MISC_NM, (1.0, 0.5), (0.0, 0.5))
    m_main = make_mat("Main_8F8E", TEX_MAIN, TEX_MAIN_NM, (1.0, 1.0), (0.0, 0.0))
    m_extra = make_mat("Extra_1885", TEX_MISC, TEX_MISC_NM, (1.0, 0.5), (0.0, 0.0))
    for slot in obj.material_slots:
        sn = (slot.material.name if slot.material else "").lower()
        if "extra" in sn:
            slot.material = m_extra
        elif "main" in sn and "misc" not in sn:
            slot.material = m_main
        else:
            slot.material = m_tform

    scene = bpy.context.scene
    scene.render.engine = 'BLENDER_EEVEE'
    scene.eevee.use_gtao = True
    scene.eevee.taa_render_samples = 32
    scene.render.resolution_x = 1024
    scene.render.resolution_y = 768
    scene.view_settings.view_transform = 'Standard'

    world = bpy.data.worlds.new("W")
    scene.world = world
    world.use_nodes = True
    bg = world.node_tree.nodes.get("Background")
    if bg:
        bg.inputs["Color"].default_value = (0.35, 0.37, 0.42, 1.0)
        bg.inputs["Strength"].default_value = 1.0

    for lname, rot_deg, energy in [
        ("Key", (45, 0, -35), 2.4),
        ("Rim", (45, 0, 145), 1.8),
        ("SideL", (35, 0, 75), 1.4),
        ("SideR", (35, 0, -105), 1.4),
        ("Top", (10, 0, 0), 2.2),
    ]:
        ld = bpy.data.lights.new(lname, type='SUN')
        ld.energy = energy
        lo = bpy.data.objects.new(lname, ld)
        lo.rotation_euler = tuple(math.radians(a) for a in rot_deg)
        scene.collection.objects.link(lo)

    cdata = bpy.data.cameras.new("Cam")
    cdata.lens = 45
    cobj = bpy.data.objects.new("Cam", cdata)
    scene.collection.objects.link(cobj)
    scene.camera = cobj

    target = bpy.data.objects.new("Target", None)
    target.location = Vector((0.0, -0.05, 0.48))
    scene.collection.objects.link(target)
    con = cobj.constraints.new('TRACK_TO')
    con.target = target
    con.track_axis = 'TRACK_NEGATIVE_Z'
    con.up_axis = 'UP_Y'

    views = [
        ("front_3q", (-2.1, -2.4, 1.55), (0.0, -0.05, 0.48)),
        ("rear_3q",  (-2.1,  2.2, 1.35), (0.0, -0.05, 0.48)),
        ("top_cab",  (0.01, -0.55, 2.20), (0.0, -0.55, 0.89)),
    ]
    for vname, loc, tgt_loc in views:
        target.location = Vector(tgt_loc)
        cobj.location = Vector(loc)
        scene.render.filepath = str(OUT_RENDER_DIR / f"verify_{vname}.png")
        bpy.ops.render.render(write_still=True)
        print(f"[OK] Rendered verify_{vname}.png")


if __name__ == "__main__":
    main()

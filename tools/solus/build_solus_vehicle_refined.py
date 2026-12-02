import sys
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import math
from pathlib import Path
import numpy as np
import bpy
import bmesh
from mathutils import Matrix, Vector

REPO_ROOT = Path(r"E:\Agent\TFTF-blender")
SRC_GLB = Path(r"C:\Users\Xiangli496\Downloads\Solus-Vehicle.glb")
OUT_TEX_DIR = REPO_ROOT / "toolchain" / "unity_build_project" / "Assets" / "Solus" / "Textures"
OUT_BLEND = REPO_ROOT / "3rd-party-models" / "Solus" / "solus_vehicle_refined.blend"
OUT_RENDER_DIR = REPO_ROOT / "renders" / "solus_veh_refined"
OUT_TEX_DIR.mkdir(parents=True, exist_ok=True)
OUT_BLEND.parent.mkdir(parents=True, exist_ok=True)
OUT_RENDER_DIR.mkdir(parents=True, exist_ok=True)


def smoothstep(e0, e1, x):
    t = np.clip((x - e0) / max(1e-6, (e1 - e0)), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def rgb_to_hsv_np(rgb):
    r, g, b = rgb[..., 0], rgb[..., 1], rgb[..., 2]
    cmax = np.maximum(np.maximum(r, g), b)
    cmin = np.minimum(np.minimum(r, g), b)
    delta = cmax - cmin
    h = np.zeros_like(cmax)
    mask = delta > 1e-6
    mr = mask & (cmax == r)
    mg = mask & (cmax == g) & (~mr)
    mb = mask & (~mr) & (~mg)
    h[mr] = ((g[mr] - b[mr]) / delta[mr]) % 6.0
    h[mg] = ((b[mg] - r[mg]) / delta[mg]) + 2.0
    h[mb] = ((r[mb] - g[mb]) / delta[mb]) + 4.0
    h = (h / 6.0) % 1.0
    s = np.where(cmax > 1e-6, delta / np.maximum(cmax, 1e-6), 0.0)
    return h, s, cmax


def extract_and_build_kabam_textures(mat):
    S = 2048
    diff_img, nm_img = None, None
    if mat and mat.use_nodes:
        for node in mat.node_tree.nodes:
            if node.type == "TEX_IMAGE" and node.image:
                im = node.image
                lname = im.name.lower()
                if "normal" in lname:
                    nm_img = im
                elif diff_img is None:
                    diff_img = im

    def save_rgba_np(arr_u8, path):
        h_i, w_i = arr_u8.shape[:2]
        if arr_u8.ndim == 2:
            rgba = np.stack([arr_u8, arr_u8, arr_u8, np.full_like(arr_u8, 255)], axis=-1)
        elif arr_u8.shape[2] == 3:
            rgba = np.concatenate([arr_u8, np.full((h_i, w_i, 1), 255, dtype=np.uint8)], axis=-1)
        else:
            rgba = arr_u8
        im_out = bpy.data.images.new(path.name, width=w_i, height=h_i, alpha=True)
        im_out.pixels.foreach_set((rgba.astype(np.float32) / 255.0).ravel())
        im_out.filepath_raw = str(path)
        im_out.file_format = "PNG"
        im_out.save()
        bpy.data.images.remove(im_out)

    def bl_img_to_np(im):
        w, h = im.size
        arr = np.empty(w * h * 4, dtype=np.float32)
        im.pixels.foreach_get(arr)
        return arr.reshape((h, w, 4))[..., :3]

    assert diff_img is not None
    if diff_img.size[0] != S or diff_img.size[1] != S:
        diff_img.scale(S, S)
    rgb = np.clip(bl_img_to_np(diff_img), 0.0, 1.0)
    h, s, v = rgb_to_hsv_np(rgb)

    w_purple = smoothstep(0.68, 0.74, h) * (1.0 - smoothstep(0.86, 0.92, h)) * smoothstep(0.18, 0.30, s)
    w_gold = smoothstep(0.06, 0.11, h) * (1.0 - smoothstep(0.18, 0.23, h)) * smoothstep(0.35, 0.52, s) * smoothstep(0.35, 0.55, v)
    w_silver = (1.0 - smoothstep(0.10, 0.22, s)) * smoothstep(0.45, 0.65, v)
    w_dark = (1.0 - smoothstep(0.18, 0.30, v))

    # Sleek aerospace metallic finish
    metal = np.full((S, S), 0.52, dtype=np.float32)
    metal = metal * (1.0 - w_purple) + 0.48 * w_purple
    metal = metal * (1.0 - w_silver) + 0.82 * w_silver
    metal = metal * (1.0 - w_gold) + 0.70 * w_gold
    metal = metal * (1.0 - w_dark) + 0.55 * w_dark

    rough = np.full((S, S), 0.38, dtype=np.float32)
    rough = rough * (1.0 - w_purple) + 0.30 * w_purple
    rough = rough * (1.0 - w_silver) + 0.26 * w_silver
    rough = rough * (1.0 - w_gold) + 0.24 * w_gold
    rough = rough * (1.0 - w_dark) + 0.58 * w_dark

    # Warm golden energy glow on bright gold wing vents / intakes / thrusters
    w_glow = w_gold * smoothstep(0.68, 0.86, v)
    emis_luma = np.clip(w_glow * 165.0, 0, 255).astype(np.uint8)

    diff_path = OUT_TEX_DIR / "cha_solus_veh_Diffuse.png"
    save_rgba_np(np.clip(rgb * 255.0, 0, 255).astype(np.uint8), diff_path)

    kabam_nm = np.zeros((S, S, 4), dtype=np.uint8)
    if nm_img is not None:
        if nm_img.size[0] != S or nm_img.size[1] != S:
            nm_img.scale(S, S)
        nm_arr = np.clip(bl_img_to_np(nm_img) * 255.0, 0, 255).astype(np.float32)
        # Soften noisy micro-bumps (55% normal + 45% flat) for silky-smooth jet fuselage!
        kabam_nm[..., 0] = np.clip(nm_arr[..., 0] * 0.55 + 128.0 * 0.45, 0, 255).astype(np.uint8)
        kabam_nm[..., 1] = np.clip(nm_arr[..., 1] * 0.55 + 128.0 * 0.45, 0, 255).astype(np.uint8)
    else:
        kabam_nm[..., 0] = 128
        kabam_nm[..., 1] = 128
    kabam_nm[..., 2] = np.clip(metal * 255.0, 0, 255).astype(np.uint8)
    kabam_nm[..., 3] = 255
    nm_path = OUT_TEX_DIR / "cha_solus_veh_KabamNM.png"
    save_rgba_np(kabam_nm, nm_path)

    raoe = np.zeros((S, S, 4), dtype=np.uint8)
    raoe[..., 0] = np.clip(rough * 255.0, 0, 255).astype(np.uint8)
    raoe[..., 1] = 235
    raoe[..., 2] = emis_luma
    raoe[..., 3] = 255
    raoe_path = OUT_TEX_DIR / "cha_solus_veh_RAOE.png"
    save_rgba_np(raoe, raoe_path)

    met_path = OUT_TEX_DIR / "cha_solus_veh_Metallic.png"
    rgh_path = OUT_TEX_DIR / "cha_solus_veh_Roughness.png"
    emi_path = OUT_TEX_DIR / "cha_solus_veh_Emissive.png"
    save_rgba_np(kabam_nm[..., 2], met_path)
    save_rgba_np(raoe[..., 0], rgh_path)
    emi_rgb = np.zeros((S, S, 3), dtype=np.uint8)
    emi_rgb[..., 0] = np.clip(w_glow * 245.0, 0, 255).astype(np.uint8)
    emi_rgb[..., 1] = np.clip(w_glow * 190.0, 0, 255).astype(np.uint8)
    emi_rgb[..., 2] = np.clip(w_glow * 28.0, 0, 255).astype(np.uint8)
    save_rgba_np(emi_rgb, emi_path)
    return diff_path, met_path, rgh_path, emi_path


def make_cycles_material(diff_path, met_path, rgh_path, emi_path):
    mat = bpy.data.materials.new("cha_solus_veh_mat")
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    def add_tex(path, colorspace="sRGB"):
        n = nt.nodes.new("ShaderNodeTexImage")
        im = bpy.data.images.load(str(path), check_existing=True)
        im.colorspace_settings.name = colorspace
        n.image = im
        return n

    nt.links.new(add_tex(diff_path, "sRGB").outputs["Color"], bsdf.inputs["Base Color"])
    nt.links.new(add_tex(met_path, "Non-Color").outputs["Color"], bsdf.inputs["Metallic"])
    nt.links.new(add_tex(rgh_path, "Non-Color").outputs["Color"], bsdf.inputs["Roughness"])
    t_emi = add_tex(emi_path, "sRGB")
    if "Emission" in bsdf.inputs:
        nt.links.new(t_emi.outputs["Color"], bsdf.inputs["Emission"])
        bsdf.inputs["Emission Strength"].default_value = 1.4
    elif "Emission Color" in bsdf.inputs:
        nt.links.new(t_emi.outputs["Color"], bsdf.inputs["Emission Color"])
        bsdf.inputs["Emission Strength"].default_value = 1.4
    return mat


def main():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=str(SRC_GLB))
    veh = [o for o in bpy.data.objects if o.type == "MESH"][0]
    bpy.context.view_layer.objects.active = veh
    veh.select_set(True)
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)

    diff_p, met_p, rgh_p, emi_p = extract_and_build_kabam_textures(veh.data.materials[0])

    # 1. Clear Tripo's broken custom split normals & weld all fragmented UV islands
    bpy.ops.mesh.customdata_custom_splitnormals_clear()
    bm = bmesh.new()
    bm.from_mesh(veh.data)
    bm.verts.ensure_lookup_table()
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=0.0008)

    # 2. Bisect & mirror clean -X half onto +X for 100% razor aerodynamic symmetry!
    geom_all = list(bm.verts) + list(bm.edges) + list(bm.faces)
    bmesh.ops.bisect_plane(
        bm, geom=geom_all,
        plane_co=(0.0, 0.0, 0.0), plane_no=(1.0, 0.0, 0.0),
        clear_inner=False, clear_outer=True, dist=1e-5
    )
    bm.to_mesh(veh.data)
    bm.free()

    mir = veh.modifiers.new("SymMirror", "MIRROR")
    mir.use_axis = (True, False, False)
    mir.use_mirror_merge = True
    mir.merge_threshold = 0.0012
    bpy.ops.object.modifier_apply(modifier="SymMirror")

    # 3. Quad reconstruction + selective sharp-edge creasing + gentle Subsurf 1 for silky-smooth aerospace fuselage!
    bm = bmesh.new()
    bm.from_mesh(veh.data)
    bm.verts.ensure_lookup_table()
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=0.0006)
    bnd = [e for e in bm.edges if len(e.link_faces) == 1]
    if bnd:
        bmesh.ops.holes_fill(bm, edges=bnd, sides=64)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)

    # Convert triangles to clean quads where planar
    bmesh.ops.join_triangles(
        bm, faces=bm.faces,
        angle_face_threshold=math.radians(38.0),
        angle_shape_threshold=math.radians(40.0),
        cmp_uvs=True, cmp_sharp=False
    )
    # Mark sharp structural creases (> 34 deg) so Subsurf smooths curved panels while keeping razor wingtips/fins!
    crease_layer = bm.edges.layers.crease.verify()
    for e in bm.edges:
        if len(e.link_faces) == 2:
            ang = e.calc_face_angle(0.0)
            if ang > math.radians(34.0):
                e[crease_layer] = min(1.0, (ang - math.radians(30.0)) / math.radians(25.0))
                e.smooth = False
            else:
                e.smooth = True
    for f in bm.faces:
        f.smooth = True
    bm.to_mesh(veh.data)
    bm.free()

    # Apply 1 level of Catmull-Clark Subsurf (turns faceted Tripo hull into silky-smooth aerospace starfighter!)
    sub = veh.modifiers.new("AeroSmooth", "SUBSURF")
    sub.levels = 1
    sub.render_levels = 1
    bpy.ops.object.modifier_apply(modifier="AeroSmooth")

    # Gentle corrective smooth to remove any residual Tripo waviness while preserving silhouettes
    cs = veh.modifiers.new("FlowSmooth", "CORRECTIVE_SMOOTH")
    cs.factor = 0.30
    cs.iterations = 3
    bpy.ops.object.modifier_apply(modifier="FlowSmooth")

    # Auto-smooth + Weighted Normals for ultra-clean specular reflections across flat & curved panels
    veh.data.use_auto_smooth = True
    veh.data.auto_smooth_angle = math.radians(42.0)
    wn = veh.modifiers.new("WeightedNormal", "WEIGHTED_NORMAL")
    wn.keep_sharp = True
    bpy.ops.object.modifier_apply(modifier="WeightedNormal")

    # Rotate 180 deg around Z so nose points cleanly toward +Y (Unity +Z forward!) & scale to length 9.2
    ys = [v.co.y for v in veh.data.vertices]
    scale_f = 9.20 / (max(ys) - min(ys))
    veh.data.transform(Matrix.Scale(scale_f, 4) @ Matrix.Rotation(math.pi, 4, "Z"))
    zs = [v.co.z for v in veh.data.vertices]
    veh.data.transform(Matrix.Translation((0.0, 0.0, 0.20 - min(zs))))
    veh.data.update()

    mat_veh = make_cycles_material(diff_p, met_p, rgh_p, emi_p)
    veh.data.materials.clear()
    veh.data.materials.append(mat_veh)
    veh.name = "cha_solus_gs_01"

    bpy.ops.wm.save_as_mainfile(filepath=str(OUT_BLEND))
    print(f"[✓] Refined Solus Starfighter: verts={len(veh.data.vertices)}, polys={len(veh.data.polygons)}")

    # Render 4 studio showcase angles (nose at +Y!)
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = 64
    scene.cycles.use_denoising = True
    scene.render.resolution_x = 1024
    scene.render.resolution_y = 768
    scene.view_settings.view_transform = "Standard"

    world = bpy.data.worlds.new("Studio")
    scene.world = world
    world.use_nodes = True
    world.node_tree.nodes["Background"].inputs[0].default_value = (0.14, 0.15, 0.19, 1.0)
    world.node_tree.nodes["Background"].inputs[1].default_value = 0.85

    for name, loc, rot, energy in [
        ("Key",  (6,  8, 10), (math.radians(52), 0, math.radians(142)), 4.2),
        ("Fill", (-8, 5,  6), (math.radians(58), 0, math.radians(-125)), 2.2),
        ("Rim",  (0, -9,  7), (math.radians(50), 0, math.radians(0)),   2.8),
    ]:
        ld = bpy.data.lights.new(name, type="SUN")
        ld.energy = energy
        lo = bpy.data.objects.new(name, ld)
        lo.location = loc
        lo.rotation_euler = rot
        bpy.context.collection.objects.link(lo)

    cam_d = bpy.data.cameras.new("Cam")
    cam_d.lens = 50
    cam = bpy.data.objects.new("Cam", cam_d)
    bpy.context.collection.objects.link(cam)
    scene.camera = cam

    c = Vector((0.0, 0.0, 1.50))
    dist = 16.0
    for vname, pos in [
        ("34_front", (dist * 0.72,  dist * 0.72, 1.50 + dist * 0.36)),
        ("top",      (0.0,          0.02,        1.50 + dist * 1.15)),
        ("side",     (dist * 1.02,  0.0,         1.50 + dist * 0.14)),
        ("34_back",  (-dist * 0.72, -dist * 0.72, 1.50 + dist * 0.36)),
    ]:
        cam.location = Vector(pos)
        d = c - cam.location
        cam.rotation_euler = d.to_track_quat("-Z", "Y").to_euler()
        scene.render.filepath = str(OUT_RENDER_DIR / f"solus_veh_{vname}.png")
        bpy.ops.render.render(write_still=True)

    print(f"[✓] Rendered 4 refined Solus vehicle views in {OUT_RENDER_DIR}")


if __name__ == "__main__":
    main()

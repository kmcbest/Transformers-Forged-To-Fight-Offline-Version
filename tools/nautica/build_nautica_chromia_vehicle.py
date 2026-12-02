import sys
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import json
import math
from pathlib import Path
import numpy as np
import bpy
import bmesh
from mathutils import Matrix, Vector

REPO_ROOT = Path(r"E:\Agent\TFTF-blender")
SRC_GLB = Path(r"C:\Users\Xiangli496\Downloads\Nautica-Vehicle.glb")
BINDPOSE_JSON = REPO_ROOT / "tools" / "nautica" / "chromia_vehicle_bindposes.json"
OUT_TEX_DIR = REPO_ROOT / "toolchain" / "unity_build_project" / "Assets" / "Nautica" / "Textures"
OUT_FBX = REPO_ROOT / "toolchain" / "unity_build_project" / "Assets" / "Nautica" / "nautica_chromia_vehicle_prepared.fbx"
OUT_BLEND = REPO_ROOT / "3rd-party-models" / "Nautica" / "nautica_chromia_vehicle.blend"
OUT_RENDER_DIR = REPO_ROOT / "renders" / "nautica" / "vehicle_refined"
OUT_TEX_DIR.mkdir(parents=True, exist_ok=True)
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
    """Extract Tripo GLB textures and build crisp 2048x2048 Kabam PBR textures (Diffuse, KabamNM, RAOE)."""
    S = 2048
    diff_img = None
    nm_img = None
    rm_img = None

    if mat and mat.use_nodes:
        for node in mat.node_tree.nodes:
            if node.type == "TEX_IMAGE" and node.image:
                im = node.image
                lname = im.name.lower()
                # Check links to classify
                linked_names = []
                for out in node.outputs:
                    for lk in out.links:
                        linked_names.append(lk.to_socket.name.lower())
                        if lk.to_node.type == "NORMAL_MAP":
                            linked_names.append("normal")
                if "normal" in lname or "normal" in linked_names:
                    nm_img = im
                elif "rm" in lname or "rough" in lname or "metal" in lname or any("rough" in x or "metal" in x for x in linked_names):
                    rm_img = im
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

    assert diff_img is not None, "Could not find Diffuse texture in Nautica-Vehicle.glb!"
    # Scale image inside Blender cleanly if needed
    if diff_img.size[0] != S or diff_img.size[1] != S:
        diff_img.scale(S, S)
    rgb = np.clip(bl_img_to_np(diff_img), 0.0, 1.0)
    h, s, v = rgb_to_hsv_np(rgb)

    # Material masks for crisp Cybertronian PBR response
    w_purple = smoothstep(0.68, 0.74, h) * (1.0 - smoothstep(0.86, 0.92, h)) * smoothstep(0.18, 0.30, s)
    w_gold = smoothstep(0.06, 0.10, h) * (1.0 - smoothstep(0.17, 0.22, h)) * smoothstep(0.35, 0.50, s) * smoothstep(0.35, 0.55, v)
    w_silver = (1.0 - smoothstep(0.10, 0.22, s)) * smoothstep(0.48, 0.65, v)
    w_glass = (1.0 - smoothstep(0.12, 0.25, s)) * smoothstep(0.14, 0.22, v) * (1.0 - smoothstep(0.38, 0.48, v))
    w_dark = (1.0 - smoothstep(0.18, 0.28, v))

    # Rich satin-metallic hull, bright silver prow, glossy dark cockpit, metallic gold turbines
    metal = np.full((S, S), 0.45, dtype=np.float32)
    metal = metal * (1.0 - w_purple) + 0.42 * w_purple
    metal = metal * (1.0 - w_silver) + 0.78 * w_silver
    metal = metal * (1.0 - w_gold) + 0.68 * w_gold
    metal = metal * (1.0 - w_glass) + 0.18 * w_glass
    metal = metal * (1.0 - w_dark) + 0.52 * w_dark

    rough = np.full((S, S), 0.44, dtype=np.float32)
    rough = rough * (1.0 - w_purple) + 0.36 * w_purple
    rough = rough * (1.0 - w_silver) + 0.30 * w_silver
    rough = rough * (1.0 - w_gold) + 0.26 * w_gold
    rough = rough * (1.0 - w_glass) + 0.12 * w_glass
    rough = rough * (1.0 - w_dark) + 0.68 * w_dark

    # Soft warm golden-amber emissive on bright gold turbine cores / vents / thrusters
    w_glow = w_gold * smoothstep(0.65, 0.85, v)
    emis_luma = np.clip(w_glow * 155.0, 0, 255).astype(np.uint8)

    # Save Diffuse
    diff_path = OUT_TEX_DIR / "cha_nautica_veh_Diffuse.png"
    save_rgba_np(np.clip(rgb * 255.0, 0, 255).astype(np.uint8), diff_path)

    # Save Kabam Normal Map (R=Nx, G=Ny, B=Metallic per-pixel, A=255)
    kabam_nm = np.zeros((S, S, 4), dtype=np.uint8)
    if nm_img is not None:
        if nm_img.size[0] != S or nm_img.size[1] != S:
            nm_img.scale(S, S)
        nm_arr = np.clip(bl_img_to_np(nm_img) * 255.0, 0, 255).astype(np.float32)
        kabam_nm[..., 0] = np.clip(nm_arr[..., 0] * 0.75 + 128.0 * 0.25, 0, 255).astype(np.uint8)
        kabam_nm[..., 1] = np.clip(nm_arr[..., 1] * 0.75 + 128.0 * 0.25, 0, 255).astype(np.uint8)
    else:
        kabam_nm[..., 0] = 128
        kabam_nm[..., 1] = 128
    kabam_nm[..., 2] = np.clip(metal * 255.0, 0, 255).astype(np.uint8)
    kabam_nm[..., 3] = 255
    nm_path = OUT_TEX_DIR / "cha_nautica_veh_KabamNM.png"
    save_rgba_np(kabam_nm, nm_path)

    # Save RAOE (R=Roughness, G=AO=235, B=Emissive_luma, A=255)
    raoe = np.zeros((S, S, 4), dtype=np.uint8)
    raoe[..., 0] = np.clip(rough * 255.0, 0, 255).astype(np.uint8)
    raoe[..., 1] = 235
    raoe[..., 2] = emis_luma
    raoe[..., 3] = 255
    raoe_path = OUT_TEX_DIR / "cha_nautica_veh_RAOE.png"
    save_rgba_np(raoe, raoe_path)

    # Also save standalone Metallic / Roughness / Emissive for Cycles preview
    met_path = OUT_TEX_DIR / "cha_nautica_veh_Metallic.png"
    rgh_path = OUT_TEX_DIR / "cha_nautica_veh_Roughness.png"
    emi_path = OUT_TEX_DIR / "cha_nautica_veh_Emissive.png"
    save_rgba_np(kabam_nm[..., 2], met_path)
    save_rgba_np(raoe[..., 0], rgh_path)
    emi_rgb = np.zeros((S, S, 3), dtype=np.uint8)
    emi_rgb[..., 0] = np.clip(w_glow * 240.0, 0, 255).astype(np.uint8)
    emi_rgb[..., 1] = np.clip(w_glow * 185.0, 0, 255).astype(np.uint8)
    emi_rgb[..., 2] = np.clip(w_glow * 30.0, 0, 255).astype(np.uint8)
    save_rgba_np(emi_rgb, emi_path)

    print(f"[✓] Built 2048x2048 Nautica Vehicle Kabam PBR textures in {OUT_TEX_DIR}")
    return diff_path, nm_path, met_path, rgh_path, emi_path


def make_cycles_material(diff_path, nm_path, met_path, rgh_path, emi_path):
    mat = bpy.data.materials.new("cha_nautica_veh_mat")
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

    t_diff = add_tex(diff_path, "sRGB")
    t_met = add_tex(met_path, "Non-Color")
    t_rgh = add_tex(rgh_path, "Non-Color")
    t_emi = add_tex(emi_path, "sRGB")

    nt.links.new(t_diff.outputs["Color"], bsdf.inputs["Base Color"])
    nt.links.new(t_met.outputs["Color"], bsdf.inputs["Metallic"])
    nt.links.new(t_rgh.outputs["Color"], bsdf.inputs["Roughness"])
    if "Emission" in bsdf.inputs:
        nt.links.new(t_emi.outputs["Color"], bsdf.inputs["Emission"])
        if "Emission Strength" in bsdf.inputs:
            bsdf.inputs["Emission Strength"].default_value = 1.4
    elif "Emission Color" in bsdf.inputs:
        nt.links.new(t_emi.outputs["Color"], bsdf.inputs["Emission Color"])
        bsdf.inputs["Emission Strength"].default_value = 1.4
    return mat


def main():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=str(SRC_GLB))

    meshes = [o for o in bpy.data.objects if o.type == "MESH"]
    assert len(meshes) == 1, f"Expected 1 vehicle mesh, got {len(meshes)}"
    veh = meshes[0]
    bpy.context.view_layer.objects.active = veh
    veh.select_set(True)
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)

    # 1. Extract and build Kabam PBR textures from Tripo GLB
    src_mat = veh.data.materials[0] if veh.data.materials else None
    diff_p, nm_p, met_p, rgh_p, emi_p = extract_and_build_kabam_textures(src_mat)

    # 2. Weld UV-split vertices, clear bad split normals, bisect & mirror clean -X half onto +X!
    bpy.ops.mesh.customdata_custom_splitnormals_clear()
    bm = bmesh.new()
    bm.from_mesh(veh.data)
    bm.verts.ensure_lookup_table()
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=0.0006)

    # Bisect along X=0 and keep the spotless -X half (left turbine in top view has ZERO black artifact!)
    geom_all = list(bm.verts) + list(bm.edges) + list(bm.faces)
    bmesh.ops.bisect_plane(
        bm, geom=geom_all,
        plane_co=(0.0, 0.0, 0.0), plane_no=(1.0, 0.0, 0.0),
        clear_inner=False, clear_outer=True, dist=1e-5
    )
    bm.to_mesh(veh.data)
    bm.free()

    # Apply Mirror modifier across X with merge for 100% razor symmetry
    mir = veh.modifiers.new("SymMirror", "MIRROR")
    mir.use_axis = (True, False, False)
    mir.use_mirror_merge = True
    mir.merge_threshold = 0.001
    bpy.ops.object.modifier_apply(modifier="SymMirror")

    # Seal any open holes and ensure outward normals
    bm = bmesh.new()
    bm.from_mesh(veh.data)
    bm.verts.ensure_lookup_table()
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=0.0005)
    bnd = [e for e in bm.edges if len(e.link_faces) == 1]
    if bnd:
        bmesh.ops.holes_fill(bm, edges=bnd, sides=64)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    for f in bm.faces:
        f.smooth = True
    bnd_after = sum(1 for e in bm.edges if len(e.link_faces) == 1)
    vol = bm.calc_volume(signed=True)
    bm.to_mesh(veh.data)
    bm.free()
    veh.data.use_auto_smooth = True
    veh.data.auto_smooth_angle = math.radians(42.0)

    # 3. Orient prow toward +Y (Unity +Z forward!) & scale to Chromia vehicle dimensions (length ~ 8.40, hover Z_min = 0.16)
    xs = [v.co.x for v in veh.data.vertices]
    ys = [v.co.y for v in veh.data.vertices]
    zs = [v.co.z for v in veh.data.vertices]
    orig_len = max(ys) - min(ys)
    scale_f = 8.40 / orig_len  # ~8.59 -> Length=8.40, Width=8.14, Height=3.73
    # Rotate 180 deg around Z so prow (which was at -Y) now points toward +Y!
    M = Matrix.Scale(scale_f, 4) @ Matrix.Rotation(math.pi, 4, "Z")
    veh.data.transform(M)

    # Center X/Y around 0 and hover cleanly at Z_min = 0.16
    xs = [v.co.x for v in veh.data.vertices]
    ys = [v.co.y for v in veh.data.vertices]
    zs = [v.co.z for v in veh.data.vertices]
    dx = -0.5 * (min(xs) + max(xs))
    dy = -0.5 * (min(ys) + max(ys)) - 0.10
    dz = 0.16 - min(zs)
    veh.data.transform(Matrix.Translation((dx, dy, dz)))
    veh.data.update()

    # Assign clean Cycles preview material
    mat_veh = make_cycles_material(diff_p, nm_p, met_p, rgh_p, emi_p)
    veh.data.materials.clear()
    veh.data.materials.append(mat_veh)
    veh.name = "cha_nautica_gs_01"
    veh.data.name = "cha_nautica_gs_01"

    # 4. Build Chromia 26-bone vehicle armature and bind 100% to COG
    with open(BINDPOSE_JSON, "r", encoding="utf-8") as f:
        vbones = json.load(f)

    arm_data = bpy.data.armatures.new("Chromia_Vehicle_Skeleton")
    arm_obj = bpy.data.objects.new("Chromia_Vehicle_Armature", arm_data)
    bpy.context.collection.objects.link(arm_obj)
    bpy.context.view_layer.objects.active = arm_obj
    bpy.ops.object.mode_set(mode="EDIT")
    eb_map = {}
    for b in vbones:
        eb = arm_data.edit_bones.new(b["name"])
        p = Vector(b["blender_pos"])
        eb.head = p
        eb.tail = p + Vector((0.0, 0.35, 0.0))
        eb_map[b["name"]] = eb
    for b in vbones:
        pname = b["parent"]
        if pname and pname in eb_map:
            eb_map[b["name"]].parent = eb_map[pname]
    bpy.ops.object.mode_set(mode="OBJECT")

    # Bind 100% to COG (zero deformation tearing during hover/transform!)
    vg = veh.vertex_groups.new(name="COG")
    vg.add(list(range(len(veh.data.vertices))), 1.0, "REPLACE")
    for b in vbones:
        if b["name"] != "COG":
            veh.vertex_groups.new(name=b["name"])
    veh.parent = arm_obj
    mod = veh.modifiers.new("Armature", "ARMATURE")
    mod.object = arm_obj

    # Save blend & export FBX
    bpy.ops.wm.save_as_mainfile(filepath=str(OUT_BLEND))
    bpy.ops.object.select_all(action="DESELECT")
    arm_obj.select_set(True)
    veh.select_set(True)
    bpy.context.view_layer.objects.active = arm_obj
    bpy.ops.export_scene.fbx(
        filepath=str(OUT_FBX),
        use_selection=True,
        apply_scale_options="FBX_SCALE_ALL",
        bake_space_transform=False,
        object_types={"ARMATURE", "MESH"},
        use_mesh_modifiers=False,
        use_armature_deform_only=False,
        add_leaf_bones=False,
        bake_anim=False,
        mesh_smooth_type="FACE",
    )

    xs = [v.co.x for v in veh.data.vertices]
    ys = [v.co.y for v in veh.data.vertices]
    zs = [v.co.z for v in veh.data.vertices]
    print(f"[✓] Exported refined vehicle FBX: {OUT_FBX}")
    print(f"    verts={len(veh.data.vertices)}, polys={len(veh.data.polygons)}, bnd_after={bnd_after}, vol={vol:+.3f}")
    print(f"    BBox X=[{min(xs):+.2f},{max(xs):+.2f}] Y=[{min(ys):+.2f},{max(ys):+.2f}] Z=[{min(zs):+.2f},{max(zs):+.2f}]")

    # 5. Render 4-angle studio showcase (prow is at +Y!)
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

    c = Vector((0.0, 0.0, 1.85))
    dist = 15.5
    views = [
        ("34_front", (dist * 0.72,  dist * 0.72, 1.85 + dist * 0.40)),
        ("top",      (0.0,          0.02,        1.85 + dist * 1.15)),
        ("side",     (dist * 1.02,  0.0,         1.85 + dist * 0.15)),
        ("34_back",  (-dist * 0.72, -dist * 0.72, 1.85 + dist * 0.38)),
    ]
    rendered = []
    for vname, pos in views:
        cam.location = Vector(pos)
        d = c - cam.location
        cam.rotation_euler = d.to_track_quat("-Z", "Y").to_euler()
        out_p = OUT_RENDER_DIR / f"veh_{vname}.png"
        scene.render.filepath = str(out_p)
        bpy.ops.render.render(write_still=True)
        rendered.append(out_p)

    print(f"[✓] Rendered 4 vehicle showcase views in {OUT_RENDER_DIR}")


if __name__ == "__main__":
    main()

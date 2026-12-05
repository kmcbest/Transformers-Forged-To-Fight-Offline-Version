import sys
import math
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import bpy
import bmesh
import numpy as np
from mathutils import Vector, Matrix

ROOT = Path(r"E:\Agent\TFTF-blender")
NOVA_DIR = ROOT / "3rd-party-models" / "Novastar"
WORK_DIR = NOVA_DIR / "working"
RENDER_DIR = ROOT / "renders" / "novastar"
WORK_DIR.mkdir(parents=True, exist_ok=True)
RENDER_DIR.mkdir(parents=True, exist_ok=True)


def reset_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)


def save_packed_albedo(obj, out_png: Path, brighten_scarlet: bool = True):
    """Extract embedded albedo image from Hunyuan GLB material and optionally brighten red/orange metallic paint."""
    for ms in obj.material_slots:
        mat = ms.material
        if not mat or not mat.use_nodes:
            continue
        for nd in mat.node_tree.nodes:
            if nd.type == "TEX_IMAGE" and nd.image:
                # Find image linked to Base Color
                for lnk in nd.outputs["Color"].links:
                    if lnk.to_socket.name in ("Base Color", "Color"):
                        im = nd.image
                        w, h = im.size
                        arr = np.empty(w * h * 4, dtype=np.float32)
                        im.pixels.foreach_get(arr)
                        arr = arr.reshape((h, w, 4))
                        # Blender stores float pixels; brighten scarlet/orange paint cleanly
                        rgb = arr[:, :, :3]
                        if brighten_scarlet:
                            # Lift gamma gently & boost saturation so red/orange looks vibrant bright paint
                            rgb = np.power(np.clip(rgb, 0.0, 1.0), 0.86)
                            r, g, b = rgb[:, :, 0], rgb[:, :, 1], rgb[:, :, 2]
                            lum = 0.299 * r + 0.587 * g + 0.114 * b
                            # Boost saturation 1.18x for crisp bright scarlet/orange
                            rgb = np.clip(lum[:, :, None] + (rgb - lum[:, :, None]) * 1.18, 0.0, 1.0)
                            # Extra slight lift on red channel for bright vivid crimson-red
                            is_red = np.clip((r - b - 0.12) / 0.20, 0.0, 1.0)
                            rgb[:, :, 0] = np.clip(rgb[:, :, 0] + is_red * 0.08, 0.0, 1.0)
                        arr[:, :, :3] = rgb
                        arr[:, :, 3] = 1.0
                        out_im = bpy.data.images.new(out_png.stem, width=w, height=h, alpha=False)
                        out_im.pixels.foreach_set(arr.ravel())
                        out_im.filepath_raw = str(out_png)
                        out_im.file_format = "PNG"
                        out_im.save()
                        print(f"  [Tex] Saved brightened albedo -> {out_png.name} ({w}x{h})")
                        return out_im
    return None


def make_pbr_mat(name, base_color=(0.15, 0.15, 0.16, 1.0), metallic=0.85, roughness=0.26, tex_img=None):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Metallic"].default_value = metallic
    bsdf.inputs["Roughness"].default_value = roughness
    if "Coat Weight" in bsdf.inputs:
        bsdf.inputs["Coat Weight"].default_value = 0.35
    elif "Clearcoat" in bsdf.inputs:
        bsdf.inputs["Clearcoat"].default_value = 0.35
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    if tex_img is not None:
        ti = nt.nodes.new("ShaderNodeTexImage")
        ti.image = tex_img
        nt.links.new(ti.outputs["Color"], bsdf.inputs["Base Color"])
    else:
        bsdf.inputs["Base Color"].default_value = base_color
    return mat


def decimate_mesh(obj, target_faces: int):
    # CRITICAL for Hunyuan HighPoly GLBs: weld split vertices & clear broken custom normals BEFORE Decimate!
    bpy.context.view_layer.objects.active = obj
    obj.select_set(True)
    if obj.data.has_custom_normals:
        bpy.ops.mesh.customdata_custom_splitnormals_clear()
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.mesh.remove_doubles(threshold=0.0002)
    bpy.ops.object.mode_set(mode="OBJECT")
    print(f"  [Weld] {obj.name}: welded to {len(obj.data.vertices)} verts, {len(obj.data.polygons)} faces")

    cur_f = len(obj.data.polygons)
    if cur_f <= target_faces:
        return
    ratio = max(0.0005, float(target_faces) / float(cur_f))
    mod = obj.modifiers.new("Decimate", "DECIMATE")
    mod.decimate_type = "COLLAPSE"
    mod.ratio = ratio
    mod.use_collapse_triangulate = True
    bpy.ops.object.modifier_apply(modifier=mod.name)
    # Smooth shade + auto smooth for crisp hard-surface edges
    for p in obj.data.polygons:
        p.use_smooth = True
    print(f"  [Decimate] {obj.name}: {cur_f} -> {len(obj.data.polygons)} faces (ratio={ratio:.5f})")


def create_procedural_wheel(name, center_xyz, radius, width, side_sign, mat_tire, mat_rim, mat_hub):
    """Create a mathematically perfect 36-sided beveled tire + 3-ring concentric silver metallic rim."""
    # Wheel axle is along X; outer face is at side_sign * (+width/2)
    bm = bmesh.new()
    segs = 36
    hw = width * 0.5
    r_outer = radius
    r_shoulder = radius * 0.91
    r_rim1 = radius * 0.68
    r_rim2 = radius * 0.56
    r_hub = radius * 0.34

    # Profile points (x_local, r) from inner face -> tread -> outer face -> 3-ring concentric hub
    # x_local > 0 is the OUTER visible side (we'll mirror by side_sign at the end)
    profile = [
        (-hw, 0.0),
        (-hw, r_rim1),
        (-hw, r_shoulder),
        (-hw * 0.86, r_outer),
        (hw * 0.86, r_outer),
        (hw, r_shoulder),
        (hw, r_rim1),
        (hw * 0.78, r_rim1 * 0.96),
        (hw * 0.78, r_rim2),
        (hw * 0.94, r_rim2 * 0.96),
        (hw * 0.94, r_hub),
        (hw * 0.72, r_hub * 0.94),
        (hw * 0.72, r_hub * 0.70),
        (hw * 1.04, r_hub * 0.66),
        (hw * 1.04, 0.0),
    ]

    # Build rings around X-axis
    rings = []
    for px, pr in profile:
        if pr <= 1e-6:
            v = bm.verts.new((px * side_sign, 0.0, 0.0))
            rings.append([v])
        else:
            ring = []
            for i in range(segs):
                ang = 2.0 * math.pi * i / segs
                ring.append(bm.verts.new((px * side_sign, pr * math.cos(ang), pr * math.sin(ang))))
            rings.append(ring)

    # Material index per profile segment:
    # 0 = dark rubber tire, 1 = bright silver rim, 2 = gunmetal recessed hub groove
    seg_mats = [0, 0, 0, 0, 0, 0, 1, 2, 1, 1, 2, 2, 1, 1]

    for k in range(len(rings) - 1):
        r0, r1 = rings[k], rings[k + 1]
        midx = seg_mats[k] if k < len(seg_mats) else 0
        if len(r0) == 1 and len(r1) == segs:
            c = r0[0]
            for i in range(segs):
                ni = (i + 1) % segs
                verts_f = [c, r1[ni], r1[i]] if side_sign > 0 else [c, r1[i], r1[ni]]
                f = bm.faces.new(verts_f)
                f.material_index = midx
                f.smooth = True
        elif len(r0) == segs and len(r1) == 1:
            c = r1[0]
            for i in range(segs):
                ni = (i + 1) % segs
                verts_f = [r0[i], r0[ni], c] if side_sign > 0 else [r0[ni], r0[i], c]
                f = bm.faces.new(verts_f)
                f.material_index = midx
                f.smooth = True
        else:
            for i in range(segs):
                ni = (i + 1) % segs
                verts_f = [r0[i], r0[ni], r1[ni], r1[i]] if side_sign > 0 else [r0[ni], r0[i], r1[i], r1[ni]]
                f = bm.faces.new(verts_f)
                f.material_index = midx
                f.smooth = True

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()

    me.use_auto_smooth = True
    me.auto_smooth_angle = math.radians(42.0)

    obj = bpy.data.objects.new(name, me)
    bpy.context.collection.objects.link(obj)
    obj.location = Vector(center_xyz)
    obj.data.materials.append(mat_tire)
    obj.data.materials.append(mat_rim)
    obj.data.materials.append(mat_hub)
    return obj


def setup_studio_render(scene, targets, cam_pos, cam_target, out_png: Path, res=(1024, 768), lens=45.0):
    scene.render.engine = "BLENDER_EEVEE"
    scene.eevee.taa_render_samples = 32
    scene.eevee.use_gtao = True
    scene.render.resolution_x = res[0]
    scene.render.resolution_y = res[1]
    scene.render.filepath = str(out_png)
    scene.view_settings.view_transform = "Standard"
    scene.view_settings.exposure = 0.25

    if not scene.world:
        scene.world = bpy.data.worlds.new("StudioWorld")
    scene.world.use_nodes = True
    bg = scene.world.node_tree.nodes.get("Background")
    if bg:
        bg.inputs[0].default_value = (0.14, 0.15, 0.18, 1.0)
        bg.inputs[1].default_value = 0.9

    # Remove old lights/cams
    for o in list(bpy.data.objects):
        if o.type in ("CAMERA", "LIGHT"):
            bpy.data.objects.remove(o, do_unlink=True)

    # 3-point studio lighting
    for lname, lpos, energy, size, col in [
        ("Key", (2.5, -2.5, 3.0), 160.0, 2.0, (1.0, 0.98, 0.95)),
        ("Fill", (-2.5, -1.8, 1.8), 80.0, 2.5, (0.85, 0.92, 1.0)),
        ("Rim", (0.0, 2.8, 2.2), 110.0, 2.0, (1.0, 0.95, 0.90)),
    ]:
        ld = bpy.data.lights.new(lname, type="AREA")
        ld.energy = energy
        ld.size = size
        ld.color = col
        lo = bpy.data.objects.new(lname, ld)
        bpy.context.collection.objects.link(lo)
        lo.location = Vector(lpos)
        direction = Vector(cam_target) - lo.location
        lo.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()

    cd = bpy.data.cameras.new("Cam")
    cd.lens = lens
    co = bpy.data.objects.new("Cam", cd)
    bpy.context.collection.objects.link(co)
    co.location = Vector(cam_pos)
    direction = Vector(cam_target) - co.location
    co.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
    scene.camera = co

    bpy.ops.render.render(write_still=True)
    print(f"  [Render] Saved {out_png.name}")


def main():
    # ==================================================================
    # PART 1: Decimate & Save Clean Low-Poly Weapon
    # ==================================================================
    print("=== [1/2] Processing Novastar Weapon ===")
    reset_scene()
    bpy.ops.import_scene.gltf(filepath=str(NOVA_DIR / "HY-Novastar-Weapon-HighPoly.glb"))
    wpn = next(o for o in bpy.data.objects if o.type == "MESH")
    wpn.name = "Novastar_Weapon"
    bpy.context.view_layer.objects.active = wpn
    wpn.select_set(True)
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)

    wpn_tex = save_packed_albedo(wpn, WORK_DIR / "novastar_weapon_albedo.png", brighten_scarlet=False)
    decimate_mesh(wpn, target_faces=4500)
    wpn.data.use_auto_smooth = True
    wpn.data.auto_smooth_angle = math.radians(42.0)

    mat_wpn = make_pbr_mat("MAT_Novastar_Weapon", metallic=0.82, roughness=0.28, tex_img=wpn_tex)
    wpn.data.materials.clear()
    wpn.data.materials.append(mat_wpn)

    wpn_blend = WORK_DIR / "novastar_weapon_lowpoly.blend"
    bpy.ops.wm.save_as_mainfile(filepath=str(wpn_blend))
    print(f"[✓] Saved weapon lowpoly -> {wpn_blend} ({len(wpn.data.polygons)} faces)")

    # Render weapon closeup
    setup_studio_render(
        bpy.context.scene, [wpn],
        cam_pos=(1.1, -1.1, 0.75), cam_target=(0.0, -0.05, 0.40),
        out_png=RENDER_DIR / "novastar_weapon_preview.png", res=(800, 600), lens=50.0,
    )

    # ==================================================================
    # PART 2: Decimate Vehicle, Cut Deformed AI Wheels, Build 4 Perfect
    #         Procedural Wheels, and Mount Turret Gun on Rear Circular Socket!
    # ==================================================================
    print("\n=== [2/2] Processing Novastar Vehicle + Procedural Wheels + Roof Turret ===")
    reset_scene()
    bpy.ops.import_scene.gltf(filepath=str(NOVA_DIR / "HY-Novastar-Vehicle-HighPoly.glb"))
    veh = next(o for o in bpy.data.objects if o.type == "MESH")
    veh.name = "Novastar_Vehicle_Body"
    bpy.context.view_layer.objects.active = veh
    veh.select_set(True)
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)

    veh_tex = save_packed_albedo(veh, WORK_DIR / "novastar_vehicle_albedo.png", brighten_scarlet=True)
    decimate_mesh(veh, target_faces=16000)

    # Color-aware surgical wheel cutout: NEVER delete any red/orange fender face!
    # Load albedo pixels to check each face's color so red wheel arches stay 100% intact.
    veh_tex_reloaded = bpy.data.images.load(str(WORK_DIR / "novastar_vehicle_albedo.png"))
    tw, th = veh_tex_reloaded.size
    tex_arr = np.empty(tw * th * 4, dtype=np.float32)
    veh_tex_reloaded.pixels.foreach_get(tex_arr)
    tex_arr = tex_arr.reshape((th, tw, 4))[:, :, :3]

    R_CUT = 0.114
    R_WHEEL = 0.101
    W_WHEEL = 0.104
    X_CENTER = 0.256
    CUT_AXLES = (-0.3680, 0.2764)
    AXLES = (-0.3680, 0.2840)

    bm = bmesh.new()
    bm.from_mesh(veh.data)
    uv_lay = bm.loops.layers.uv.active
    del_faces = []
    for f in bm.faces:
        c = f.calc_center_median()
        if abs(c.x) > 0.196 and c.z < 0.220:
            in_wheel = False
            for ay in CUT_AXLES:
                # Strictly protect the silver exhaust canister (rear: Y < 0.183) & front silver bumper lip (front: Y < -0.470)!
                if ay > 0.0 and c.y < 0.183:
                    continue
                if ay < 0.0 and c.y < -0.470:
                    continue
                if math.hypot(c.y - ay, c.z - R_CUT) < R_CUT * 1.07:
                    in_wheel = True
                    break
            if not in_wheel:
                continue
            # Sample face UV color — strictly protect red/orange body paint!
            if uv_lay is not None:
                u = sum(l[uv_lay].uv.x for l in f.loops) / len(f.loops)
                v = sum(l[uv_lay].uv.y for l in f.loops) / len(f.loops)
                px = int(max(0, min(tw - 1, (u % 1.0) * (tw - 1))))
                py = int(max(0, min(th - 1, (v % 1.0) * (th - 1))))
                r, g, b = tex_arr[py, px]
                if (r - b) > 0.10:
                    continue  # Red/orange fender arch — DO NOT DELETE!
            del_faces.append(f)
    bmesh.ops.delete(bm, geom=del_faces, context="FACES")
    bm.to_mesh(veh.data)
    bm.free()
    veh.data.use_auto_smooth = True
    veh.data.auto_smooth_angle = math.radians(42.0)
    print(f"  [WheelCut] Color-protected cutout removed {len(del_faces)} grey/black AI wheel faces (0 red fender faces touched!)")

    mat_veh = make_pbr_mat("MAT_Novastar_Vehicle", metallic=0.52, roughness=0.24, tex_img=veh_tex_reloaded)
    veh.data.materials.clear()
    veh.data.materials.append(mat_veh)

    # Build 4 mathematically perfect 36-sided procedural wheels!
    mat_tire = make_pbr_mat("MAT_Tire_Rubber", base_color=(0.06, 0.06, 0.07, 1.0), metallic=0.05, roughness=0.72)
    mat_rim = make_pbr_mat("MAT_Wheel_Rim_Silver", base_color=(0.76, 0.78, 0.82, 1.0), metallic=0.92, roughness=0.22)
    mat_hub = make_pbr_mat("MAT_Wheel_Hub_Dark", base_color=(0.22, 0.23, 0.26, 1.0), metallic=0.85, roughness=0.35)

    wheels = []
    for label, sx in [("L", 1.0), ("R", -1.0)]:
        for fb, ay in [("Front", AXLES[0]), ("Rear", AXLES[1])]:
            wobj = create_procedural_wheel(
                f"Wheel_{label}_{fb}",
                (sx * X_CENTER, ay, R_WHEEL),
                radius=R_WHEEL,
                width=W_WHEEL,
                side_sign=sx,
                mat_tire=mat_tire,
                mat_rim=mat_rim,
                mat_hub=mat_hub,
            )
            wheels.append(wobj)
    print(f"  [Wheels] Created 4 procedural 36-sided wheels (R={R_WHEEL:.3f}, W={W_WHEEL:.3f}, Z_min=0.000)")

    # Append our low-poly Weapon and mount it into the rear circular roof socket!
    # Socket is at (X=0.0, Y=+0.225, Z=+0.322), handle sinks cleanly into socket, barrel points -Y (forward)
    with bpy.data.libraries.load(str(wpn_blend), link=False) as (data_from, data_to):
        data_to.objects = ["Novastar_Weapon"]
    turret = data_to.objects[0]
    turret.name = "Novastar_Roof_Turret"
    bpy.context.collection.objects.link(turret)

    # Scale weapon to comic proportion (length ~0.40m vs car length 1.085m) and drop handle into rear circular socket
    turret.scale = (0.36, 0.36, 0.36)
    # Weapon handle bottom is at local Y=+0.34, Z=0.0 -> after scale 0.36, handle is at Y=+0.122, Z=0.0
    # Place handle centered at socket Y=+0.225, Z=+0.235 (handle sinks cleanly into socket, receiver rests right on top!)
    turret.location = (0.0, 0.225 - 0.122, 0.235)
    print(f"  [Turret] Mounted Novastar_Roof_Turret on rear circular socket at {tuple(round(x,3) for x in turret.location)}")

    veh_blend = WORK_DIR / "novastar_vehicle_assembled.blend"
    bpy.ops.wm.save_as_mainfile(filepath=str(veh_blend))
    print(f"[✓] Saved assembled vehicle -> {veh_blend}")

    # Render 4 clear inspection angles of the Vehicle (Front 3/4, Side, Rear 3/4, Wheel Closeup)
    all_objs = [veh, turret] + wheels
    setup_studio_render(
        bpy.context.scene, all_objs,
        cam_pos=(1.15, -1.25, 0.62), cam_target=(0.0, -0.05, 0.22),
        out_png=RENDER_DIR / "novastar_veh_front34.png", res=(1024, 720), lens=48.0,
    )
    setup_studio_render(
        bpy.context.scene, all_objs,
        cam_pos=(1.55, -0.05, 0.26), cam_target=(0.0, -0.05, 0.22),
        out_png=RENDER_DIR / "novastar_veh_side.png", res=(1024, 640), lens=50.0,
    )
    setup_studio_render(
        bpy.context.scene, all_objs,
        cam_pos=(-1.10, 1.20, 0.68), cam_target=(0.0, 0.05, 0.24),
        out_png=RENDER_DIR / "novastar_veh_rear34.png", res=(1024, 720), lens=48.0,
    )
    setup_studio_render(
        bpy.context.scene, all_objs,
        cam_pos=(0.82, -0.58, 0.18), cam_target=(0.26, -0.368, 0.114),
        out_png=RENDER_DIR / "novastar_veh_wheel_closeup.png", res=(800, 640), lens=55.0,
    )


if __name__ == "__main__":
    main()

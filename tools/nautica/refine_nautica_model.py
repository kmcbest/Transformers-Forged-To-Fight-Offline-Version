import math
import sys
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import bpy
import bmesh
from mathutils import Matrix, Vector

SRC_GLB = Path(r"c:\Users\Xiangli496\Downloads\Nautica.glb")
OUT_DIR = Path(r"E:\Agent\TFTF-blender\3rd-party-models\Nautica\refined")
RENDER_DIR = OUT_DIR / "renders"
OUT_DIR.mkdir(parents=True, exist_ok=True)
RENDER_DIR.mkdir(parents=True, exist_ok=True)

_IMAGE_PIXEL_CACHE = {}


def srgb_to_linear(c):
    return tuple(pow(max(0.0, min(1.0, v)), 2.2) for v in c[:3]) + ((c[3],) if len(c) > 3 else ())


def clear_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)


def make_pbr_mat(name, base_rgba, metallic=0.2, roughness=0.45, emission_rgba=None, emission_strength=0.0, alpha=1.0, specular=0.45):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    mat.use_backface_culling = True
    nt = mat.node_tree
    bsdf = nt.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = base_rgba
    bsdf.inputs["Metallic"].default_value = metallic
    bsdf.inputs["Roughness"].default_value = roughness
    if "Specular" in bsdf.inputs:
        bsdf.inputs["Specular"].default_value = specular
    if "Emission" in bsdf.inputs and emission_rgba is not None:
        bsdf.inputs["Emission"].default_value = emission_rgba
        bsdf.inputs["Emission Strength"].default_value = emission_strength
    if alpha < 1.0:
        bsdf.inputs["Alpha"].default_value = alpha
        mat.blend_method = "BLEND"
        mat.shadow_method = "NONE"
        mat.use_backface_culling = False
    return mat


def clean_and_weld_object(obj, remove_small_islands_under=20, auto_smooth_deg=42.0):
    me = obj.data
    bm = bmesh.new()
    bm.from_mesh(me)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5)

    if remove_small_islands_under > 0:
        bm.verts.ensure_lookup_table()
        visited = set()
        islands = []
        for v in bm.verts:
            if v.index in visited:
                continue
            comp = []
            stack = [v]
            visited.add(v.index)
            while stack:
                cur = stack.pop()
                comp.append(cur)
                for e in cur.link_edges:
                    ov = e.other_vert(cur)
                    if ov.index not in visited:
                        visited.add(ov.index)
                        stack.append(ov)
            islands.append(comp)
        if len(islands) > 1:
            to_del = []
            for comp in islands:
                if len(comp) < remove_small_islands_under:
                    to_del.extend(comp)
            if to_del:
                bmesh.ops.delete(bm, geom=to_del, context="VERTS")

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    for f in bm.faces:
        f.smooth = True
    bm.to_mesh(me)
    bm.free()

    me.use_auto_smooth = True
    me.auto_smooth_angle = math.radians(auto_smooth_deg)
    for mat in me.materials:
        if mat:
            mat.use_backface_culling = True


def sample_image_rgba(img, u, v):
    w, h = img.size[0], img.size[1]
    if img.name not in _IMAGE_PIXEL_CACHE:
        _IMAGE_PIXEL_CACHE[img.name] = list(img.pixels[:])
    px = _IMAGE_PIXEL_CACHE[img.name]
    x = int(max(0, min(w - 1, u * w)))
    y = int(max(0, min(h - 1, v * h)))
    idx = (y * w + x) * 4
    return (px[idx], px[idx + 1], px[idx + 2], px[idx + 3])


def get_basecolor_image(obj):
    if not obj.data.materials:
        return None
    mat = obj.data.materials[0]
    if not mat or not mat.use_nodes:
        return None
    for n in mat.node_tree.nodes:
        if n.type == "TEX_IMAGE" and n.image and "basecolor" in n.image.name.lower():
            if n.image.name not in _IMAGE_PIXEL_CACHE:
                _IMAGE_PIXEL_CACHE[n.image.name] = list(n.image.pixels[:])
            return n.image
    for n in mat.node_tree.nodes:
        if n.type == "TEX_IMAGE" and n.image:
            if n.image.name not in _IMAGE_PIXEL_CACHE:
                _IMAGE_PIXEL_CACHE[n.image.name] = list(n.image.pixels[:])
            return n.image
    return None


def refine_head(head_obj):
    mw = head_obj.matrix_world
    inv_mw = mw.inverted()
    img = get_basecolor_image(head_obj)

    bm = bmesh.new()
    bm.from_mesh(head_obj.data)
    uv_layer = bm.loops.layers.uv.active

    def world_co(v):
        return mw @ v.co

    def avg_face_rgb(f):
        if not img or not f.loops:
            return (0.5, 0.5, 0.5)
        r = g = b = 0.0
        for lp in f.loops:
            uv = lp[uv_layer].uv
            cr, cg, cb, _ = sample_image_rgba(img, uv.x, uv.y)
            r += cr
            g += cg
            b += cb
        n = len(f.loops)
        return (r / n, g / n, b / n)

    # 1) Remove crumpled Tripo antenna cleanly above ear pod top
    ant_del = [
        v for v in bm.verts
        if world_co(v).x < -0.050 and world_co(v).y > -0.028 and world_co(v).z > 0.928
    ]
    if ant_del:
        bmesh.ops.delete(bm, geom=ant_del, context="VERTS")
        b_edges = [
            e for e in bm.edges
            if e.is_boundary and any(world_co(v).x < -0.048 and world_co(v).z > 0.918 for v in e.verts)
        ]
        if b_edges:
            try:
                bmesh.ops.holes_fill(bm, edges=b_edges, sides=0)
            except Exception:
                pass

    # 2) Tag old visor & old bumpy facial skin patches on Tripo head
    skin_faces = set()
    visor_faces = set()
    for f in bm.faces:
        c = mw @ f.calc_center_median()
        if c.y < -0.050 and abs(c.x) < 0.046:
            r, g, b = avg_face_rgb(f)
            if 0.880 <= c.z <= 0.928 and b > r + 0.045 and b > 0.30:
                visor_faces.add(f)
            elif 0.842 <= c.z <= 0.892 and abs(c.x) < 0.028 and r > 0.45 and g > 0.35 and b > 0.40 and abs(r - b) < 0.18:
                skin_faces.add(f)

    # 3) Tuck BOTH old visor AND old bumpy Tripo face skin neatly backward so new sculpted face & visor sit cleanly over dark backing
    visor_verts = {v for f in visor_faces for v in f.verts}
    skin_verts = {v for f in skin_faces for v in f.verts}
    for v in visor_verts | skin_verts:
        co = world_co(v)
        co.y += 0.0080
        v.co = inv_mw @ co

    # Recolor recessed visor/eye cavity dark slate blue
    eye_cavity_mat = make_pbr_mat(
        "Nautica_Eye_Cavity", (0.015, 0.022, 0.045, 1.0), metallic=0.25, roughness=0.80, specular=0.15
    )
    head_obj.data.materials.append(eye_cavity_mat)  # slot 1
    for f in visor_faces | skin_faces:
        f.material_index = 1

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    for f in bm.faces:
        f.smooth = True
    bm.to_mesh(head_obj.data)
    bm.free()

    # Build clean sculpted female face plate, mechanical antenna, 3D glowing eyes, and curved translucent visor
    build_sculpted_face_plate(head_obj)
    build_head_antenna(head_obj)
    build_eyes_and_visor(head_obj)


def build_sculpted_face_plate(parent_obj):
    """
    Build a silky-smooth, 100% symmetrical sculpted female Cybertronian face plate
    matching Reference Image 2 (porcelain-lavender skin, delicate petite nose, gentle smile).
    """
    me = bpy.data.meshes.new("Nautica_Face_Plate_Mesh")
    obj = bpy.data.objects.new("Nautica_Face_Plate", me)
    bpy.context.scene.collection.objects.link(obj)
    obj.parent = parent_obj

    # Generate crisp 512x512 procedural face texture matching Reference Image 2
    tex_w, tex_h = 512, 512
    tex_img = bpy.data.images.new("Nautica_Face_Porcelain_Tex", width=tex_w, height=tex_h, alpha=False)
    # Build pixel array in sRGB-like calibrated values converted to linear
    base_srgb = (0.88, 0.80, 0.89)
    cheek_blush = (0.87, 0.72, 0.84)
    lip_upper_srgb = (0.66, 0.44, 0.59)
    lip_lower_srgb = (0.79, 0.61, 0.74)
    lip_crease_srgb = (0.28, 0.16, 0.25)
    nostril_shadow_srgb = (0.68, 0.56, 0.69)

    pixels = [0.0] * (tex_w * tex_h * 4)
    # UV mapping: u in [0,1] maps x in [-0.031, +0.031]; v in [0,1] maps z in [0.842, 0.891]
    for py in range(tex_h):
        v_coord = py / (tex_h - 1)
        z = 0.842 + v_coord * (0.891 - 0.842)
        for px_i in range(tex_w):
            u_coord = px_i / (tex_w - 1)
            x = (u_coord - 0.5) * 2.0 * 0.031

            r, g, b = base_srgb

            # Subtle soft cheek blush
            for cx_s in (-0.0150, 0.0150):
                d_cheek = math.sqrt(((x - cx_s) / 0.009) ** 2 + ((z - 0.872) / 0.008) ** 2)
                if d_cheek < 1.3:
                    w_blush = 0.36 * math.exp(-(d_cheek ** 2) * 1.6)
                    r = r * (1 - w_blush) + cheek_blush[0] * w_blush
                    g = g * (1 - w_blush) + cheek_blush[1] * w_blush
                    b = b * (1 - w_blush) + cheek_blush[2] * w_blush

            # Soft under-nose shadow & delicate nostril curve (z ~ 0.876, |x| ~ 0.0020)
            d_nose_under = math.sqrt((x / 0.0040) ** 2 + ((z - 0.8752) / 0.0014) ** 2)
            if d_nose_under < 1.4:
                w_n = 0.42 * math.exp(-(d_nose_under ** 2) * 1.8)
                r = r * (1 - w_n) + nostril_shadow_srgb[0] * w_n
                g = g * (1 - w_n) + nostril_shadow_srgb[1] * w_n
                b = b * (1 - w_n) + nostril_shadow_srgb[2] * w_n

            # Subtle upper-rim shading directly under visor (z > 0.885) so no bright edge peeks through glass
            if z > 0.885:
                w_top = min(1.0, (z - 0.885) / 0.0055) * 0.65
                r = r * (1 - w_top) + 0.14 * w_top
                g = g * (1 - w_top) + 0.18 * w_top
                b = b * (1 - w_top) + 0.28 * w_top

            # Subtle chin shadow right above chin guard (z ~ 0.850)
            d_chin = math.sqrt((x / 0.008) ** 2 + ((z - 0.850) / 0.0025) ** 2)
            if d_chin < 1.3:
                w_c = 0.24 * math.exp(-(d_chin ** 2) * 1.8)
                r = r * (1 - w_c) + nostril_shadow_srgb[0] * w_c
                g = g * (1 - w_c) + nostril_shadow_srgb[1] * w_c
                b = b * (1 - w_c) + nostril_shadow_srgb[2] * w_c

            # Delicate smiling lips (z ~ 0.863, slightly higher & sweeter like Reference Image 2)
            ax = abs(x)
            if ax < 0.0102:
                t_mouth = ax / 0.0092
                z_smile = 0.8630 + 0.0016 * (t_mouth ** 2)
                half_w_fade = math.exp(-max(0.0, (ax - 0.0062) / 0.0025) ** 2)

                bow = 0.0005 * math.cos(min(1.0, ax / 0.0038) * math.pi)
                z_up_top = z_smile + 0.0020 - bow
                if z_smile <= z <= z_up_top + 0.0012:
                    dist_u = abs(z - (z_smile + 0.0009)) / 0.0013
                    w_ul = half_w_fade * math.exp(-(dist_u ** 2) * 1.8) * 0.70
                    r = r * (1 - w_ul) + lip_upper_srgb[0] * w_ul
                    g = g * (1 - w_ul) + lip_upper_srgb[1] * w_ul
                    b = b * (1 - w_ul) + lip_upper_srgb[2] * w_ul

                z_low_bot = z_smile - 0.0028 * max(0.0, 1.0 - 0.55 * (t_mouth ** 2))
                if z_low_bot - 0.0012 <= z <= z_smile:
                    dist_l = abs(z - (z_smile - 0.0013)) / 0.0017
                    w_ll = half_w_fade * math.exp(-(dist_l ** 2) * 1.6) * 0.65
                    r = r * (1 - w_ll) + lip_lower_srgb[0] * w_ll
                    g = g * (1 - w_ll) + lip_lower_srgb[1] * w_ll
                    b = b * (1 - w_ll) + lip_lower_srgb[2] * w_ll

                crease_w = 0.00050 * (1.0 - 0.3 * t_mouth)
                d_crease = abs(z - z_smile) / crease_w
                if d_crease < 2.2:
                    w_cr = half_w_fade * math.exp(-(d_crease ** 2) * 1.4) * 0.88
                    r = r * (1 - w_cr) + lip_crease_srgb[0] * w_cr
                    g = g * (1 - w_cr) + lip_crease_srgb[1] * w_cr
                    b = b * (1 - w_cr) + lip_crease_srgb[2] * w_cr

            lin = srgb_to_linear((r, g, b))
            idx = (py * tex_w + px_i) * 4
            pixels[idx] = lin[0]
            pixels[idx + 1] = lin[1]
            pixels[idx + 2] = lin[2]
            pixels[idx + 3] = 1.0

    tex_img.pixels[:] = pixels
    tex_img.pack()

    mat = bpy.data.materials.new("Nautica_Sculpted_Face")
    mat.use_nodes = True
    mat.use_backface_culling = True
    nt = mat.node_tree
    bsdf = nt.nodes.get("Principled BSDF")
    bsdf.inputs["Metallic"].default_value = 0.04
    bsdf.inputs["Roughness"].default_value = 0.52
    if "Specular" in bsdf.inputs:
        bsdf.inputs["Specular"].default_value = 0.25
    tex_node = nt.nodes.new("ShaderNodeTexImage")
    tex_node.image = tex_img
    nt.links.new(tex_node.outputs["Color"], bsdf.inputs["Base Color"])
    me.materials.append(mat)

    # Build 36x32 sculpted quad surface seating flush inside purple cheek-guards (zero side gaps!)
    bm = bmesh.new()
    uv_layer = bm.loops.layers.uv.new("UVMap")
    nx, nz = 36, 32
    grid = []
    for j in range(nz + 1):
        v_t = j / nz  # 0 = chin (0.842), 1 = tucked behind visor rim (0.890)
        z = 0.842 + v_t * (0.890 - 0.842)
        half_x = 0.0125 + (0.0305 - 0.0125) * (math.sin(min(1.0, v_t * 1.15) * math.pi * 0.5) ** 0.82)
        row = []
        for i in range(nx + 1):
            u_t = (i / nx) * 2.0 - 1.0
            x = u_t * half_x
            ax = abs(x)

            # Wraps smoothly back into cheek-guards (0.018 wrap) & tucks top rim gently back under visor
            top_tuck = 0.0038 * max(0.0, (z - 0.883) / 0.007)
            y = -0.0815 + 0.016 * ((ax / 0.029) ** 2) - 0.0020 * math.sin(v_t * math.pi) + top_tuck
            cheek_bump = 0.0018 * math.exp(-((ax - 0.013) / 0.008) ** 2 - ((z - 0.878) / 0.010) ** 2)
            y -= cheek_bump

            # Delicate petite feminine nose (z ~ 0.878)
            if z > 0.873 and ax < 0.0068:
                nose_w = 0.0026 + 0.0012 * math.exp(-((z - 0.879) / 0.004) ** 2)
                x_prof = math.exp(-((ax / nose_w) ** 2))
                z_prof = math.exp(-((z - 0.8795) / 0.0058) ** 2)
                if z > 0.885:
                    z_prof *= max(0.0, 1.0 - (z - 0.885) / 0.005)
                y -= 0.0042 * x_prof * z_prof

            # Subtle philtrum & sweet smiling lips (z ~ 0.863)
            if 0.857 <= z <= 0.869 and ax < 0.011:
                mouth_x = math.exp(-((ax / 0.0066) ** 2))
                z_smile = 0.8630 + 0.0016 * ((ax / 0.0092) ** 2)
                crease_ind = -0.0009 * math.exp(-(((z - z_smile) / 0.0007) ** 2))
                upper_lip = 0.0011 * math.exp(-(((z - (z_smile + 0.0013)) / 0.0012) ** 2))
                lower_lip = 0.0014 * math.exp(-(((z - (z_smile - 0.0015)) / 0.0015) ** 2))
                y -= (crease_ind + upper_lip + lower_lip) * mouth_x

            chin_proj = 0.0012 * math.exp(-((ax / 0.007) ** 2) - ((z - 0.847) / 0.004) ** 2)
            y -= chin_proj

            row.append(bm.verts.new((x, y, z)))
        grid.append(row)

    for j in range(nz):
        for i in range(nx):
            f = bm.faces.new((grid[j][i], grid[j][i + 1], grid[j + 1][i + 1], grid[j + 1][i]))
            f.smooth = True
            for lp in f.loops:
                co = lp.vert.co
                u = (co.x / (2.0 * 0.031)) + 0.5
                v = (co.z - 0.842) / (0.891 - 0.842)
                lp[uv_layer].uv = (max(0.0, min(1.0, u)), max(0.0, min(1.0, v)))

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(me)
    bm.free()


def build_head_antenna(parent_obj):
    me = bpy.data.meshes.new("Nautica_Antenna_Mesh")
    obj = bpy.data.objects.new("Nautica_Antenna", me)
    bpy.context.scene.collection.objects.link(obj)
    obj.parent = parent_obj

    mat_dark = make_pbr_mat("Nautica_Gunmetal", srgb_to_linear((0.30, 0.31, 0.35, 1.0)), metallic=0.80, roughness=0.32)
    mat_silver = make_pbr_mat("Nautica_Silver_Trim", srgb_to_linear((0.68, 0.70, 0.74, 1.0)), metallic=0.85, roughness=0.25)
    me.materials.append(mat_dark)
    me.materials.append(mat_silver)

    bm = bmesh.new()
    base = Vector((-0.0555, -0.014, 0.922))
    axis = Vector((-0.0045, 0.0, 0.064))
    dir_v = axis.normalized()
    rot = Vector((0, 0, 1)).rotation_difference(dir_v).to_matrix().to_4x4()

    m0 = Matrix.Translation(base + dir_v * 0.005) @ rot
    bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=16, radius1=0.0046, radius2=0.0038, depth=0.012, matrix=m0)
    m1 = Matrix.Translation(base + dir_v * 0.022) @ rot
    res1 = bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=16, radius1=0.0032, radius2=0.0025, depth=0.026, matrix=m1)
    m2 = Matrix.Translation(base + dir_v * 0.049) @ rot
    res2 = bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=16, radius1=0.0021, radius2=0.0012, depth=0.032, matrix=m2)
    m3 = Matrix.Translation(base + dir_v * 0.065) @ rot
    bmesh.ops.create_uvsphere(bm, u_segments=12, v_segments=8, radius=0.0014, matrix=m3)

    silver_verts = set(res1["verts"] + res2["verts"])
    for f in bm.faces:
        f.smooth = True
        f.material_index = 1 if all(v in silver_verts for v in f.verts) else 0

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(me)
    bm.free()
    me.use_auto_smooth = True
    me.auto_smooth_angle = math.radians(40)


def build_eyes_and_visor(parent_obj):
    me_eyes = bpy.data.meshes.new("Nautica_Eyes_Mesh")
    obj_eyes = bpy.data.objects.new("Nautica_Eyes", me_eyes)
    bpy.context.scene.collection.objects.link(obj_eyes)
    obj_eyes.parent = parent_obj

    mat_eye = make_pbr_mat(
        "Nautica_Eyes_Glow",
        (0.75, 0.96, 1.0, 1.0),
        metallic=0.0,
        roughness=0.12,
        emission_rgba=(0.55, 0.92, 1.0, 1.0),
        emission_strength=2.2,
    )
    mat_liner = make_pbr_mat(
        "Nautica_Eye_Liner",
        (0.02, 0.03, 0.07, 1.0),
        metallic=0.1,
        roughness=0.45,
        specular=0.25,
    )
    me_eyes.materials.append(mat_eye)    # 0
    me_eyes.materials.append(mat_liner)  # 1

    bm = bmesh.new()
    for sign in (+1.0, -1.0):
        cx, cy, cz = sign * 0.0150, -0.0795, 0.9035
        tilt = sign * math.radians(7.0)
        rot_y = Matrix.Rotation(-tilt, 3, "Y")

        res = bmesh.ops.create_uvsphere(bm, u_segments=24, v_segments=14, radius=1.0)
        for v in res["verts"]:
            p = Vector((v.co.x * 0.0085, v.co.y * 0.0022, v.co.z * 0.0035))
            p.z *= max(0.22, 1.0 - 0.60 * (abs(v.co.x) ** 1.6))
            p.y += 0.0020 * ((v.co.x * sign + 0.3) ** 2)
            p = rot_y @ p
            v.co = Vector((cx + p.x, cy + p.y, cz + p.z))
            for f in v.link_faces:
                f.material_index = 0
                f.smooth = True

        res_l = bmesh.ops.create_uvsphere(bm, u_segments=24, v_segments=12, radius=1.0)
        liner_verts = set(res_l["verts"])
        for v in res_l["verts"]:
            p = Vector((v.co.x * 0.0098, v.co.y * 0.0022, v.co.z * 0.0046))
            p.z *= max(0.22, 1.0 - 0.56 * (abs(v.co.x) ** 1.6))
            p.y += 0.0020 * ((v.co.x * sign + 0.3) ** 2) + 0.0010
            p.z += 0.0007
            p = rot_y @ p
            v.co = Vector((cx + p.x, cy + p.y, cz + p.z))
        for f in bm.faces:
            if all(v in liner_verts for v in f.verts):
                f.material_index = 1
                f.smooth = True

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(me_eyes)
    bm.free()

    # Sleek Clear-Glass Translucent Cyan Visor
    me_visor = bpy.data.meshes.new("Nautica_Visor_Mesh")
    obj_visor = bpy.data.objects.new("Nautica_Visor", me_visor)
    bpy.context.scene.collection.objects.link(obj_visor)
    obj_visor.parent = parent_obj

    mat_visor = make_pbr_mat(
        "Nautica_Visor_Glass",
        (0.20, 0.58, 0.94, 1.0),
        metallic=0.05,
        roughness=0.05,
        emission_rgba=(0.04, 0.22, 0.48, 1.0),
        emission_strength=0.05,
        alpha=0.28,
        specular=0.85,
    )
    me_visor.materials.append(mat_visor)

    bm = bmesh.new()
    nx, nz = 28, 12
    grid = []
    for j in range(nz + 1):
        v_t = j / nz
        row = []
        for i in range(nx + 1):
            u_t = (i / nx) * 2.0 - 1.0
            x = u_t * 0.0385
            wrap_y = 0.0185 * (u_t ** 2) + 0.0025 * (abs(u_t) ** 3)
            z_top = 0.9200 - 0.0045 * (u_t ** 2)
            abs_u = abs(u_t)
            nose_dip = -0.0032 * math.exp(-((abs_u / 0.16) ** 2))
            cheek_sweep = 0.0034 * (abs_u ** 1.8)
            z_bot = 0.8924 + nose_dip + cheek_sweep
            z = z_bot * (1.0 - v_t) + z_top * v_t
            y = -0.0862 + wrap_y - 0.0018 * v_t
            row.append(bm.verts.new((x, y, z)))
        grid.append(row)

    for j in range(nz):
        for i in range(nx):
            bm.faces.new((grid[j][i], grid[j][i + 1], grid[j + 1][i + 1], grid[j + 1][i]))

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    for f in bm.faces:
        f.smooth = True
    bm.to_mesh(me_visor)
    bm.free()

    sol = obj_visor.modifiers.new("Solidify", "SOLIDIFY")
    sol.thickness = 0.0008
    sol.offset = 0.0
    sub = obj_visor.modifiers.new("Subsurf", "SUBSURF")
    sub.levels = 1
    sub.render_levels = 2
    bpy.context.view_layer.objects.active = obj_visor
    bpy.ops.object.modifier_apply(modifier="Solidify")
    bpy.ops.object.modifier_apply(modifier="Subsurf")


def remove_old_mitten_hand(arm_obj, is_left=True):
    """Surgically remove fused hand AND dangling lower purple cuff flap below Z=0.517 (preserving outer gun X>0.198)."""
    mw = arm_obj.matrix_world
    bm = bmesh.new()
    bm.from_mesh(arm_obj.data)

    to_del = []
    for v in bm.verts:
        co = mw @ v.co
        ax = co.x if is_left else -co.x
        # Cut cleanly across wrist cuff bottom Z=0.517 inside ax < 0.198 (outer wrench gun sits at ax > 0.200)
        if co.z < 0.517 and ax < 0.198:
            to_del.append(v)

    if to_del:
        bmesh.ops.delete(bm, geom=to_del, context="VERTS")

    bm.verts.ensure_lookup_table()
    visited = set()
    islands = []
    for v in bm.verts:
        if v.index in visited:
            continue
        comp = []
        stack = [v]
        visited.add(v.index)
        while stack:
            cur = stack.pop()
            comp.append(cur)
            for e in cur.link_edges:
                ov = e.other_vert(cur)
                if ov.index not in visited:
                    visited.add(ov.index)
                    stack.append(ov)
        islands.append(comp)
    if len(islands) > 1:
        small = [v for comp in islands if len(comp) < 25 for v in comp]
        if small:
            bmesh.ops.delete(bm, geom=small, context="VERTS")

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    for f in bm.faces:
        f.smooth = True
    bm.to_mesh(arm_obj.data)
    bm.free()


def add_beveled_segment(bm, p0, p1, r_base_x, r_base_y, r_tip_x, r_tip_y, mat_idx=0, vgroup_name=None, vg_map=None):
    vec = p1 - p0
    if vec.length < 1e-6:
        return
    z_dir = vec.normalized()
    up_ref = Vector((1, 0, 0)) if abs(z_dir.x) < 0.9 else Vector((0, 1, 0))
    y_dir = z_dir.cross(up_ref).normalized()
    x_dir = y_dir.cross(z_dir).normalized()

    angles_offsets = [
        (0.85, 0.45), (0.45, 0.85), (-0.45, 0.85), (-0.85, 0.45),
        (-0.85, -0.45), (-0.45, -0.85), (0.45, -0.85), (0.85, -0.45),
    ]
    rings = []
    for t, (rx, ry) in [
        (0.03, (r_base_x * 0.82, r_base_y * 0.82)),
        (0.14, (r_base_x, r_base_y)),
        (0.86, (r_tip_x, r_tip_y)),
        (0.97, (r_tip_x * 0.80, r_tip_y * 0.80)),
    ]:
        center = p0 + vec * t
        ring = [bm.verts.new(center + x_dir * (ox * rx) + y_dir * (oy * ry)) for ox, oy in angles_offsets]
        rings.append(ring)

    created_faces = []
    for ri in range(len(rings) - 1):
        r0, r1 = rings[ri], rings[ri + 1]
        for i in range(8):
            ni = (i + 1) % 8
            created_faces.append(bm.faces.new((r0[i], r0[ni], r1[ni], r1[i])))
    created_faces.append(bm.faces.new(list(reversed(rings[0]))))
    created_faces.append(bm.faces.new(rings[-1]))

    for f in created_faces:
        f.material_index = mat_idx
        f.smooth = True

    if vgroup_name and vg_map is not None:
        vg_map.setdefault(vgroup_name, []).extend([v for r in rings for v in r])


def add_joint_pin(bm, center, radius, mat_idx=2, vgroup_name=None, vg_map=None):
    res = bmesh.ops.create_uvsphere(bm, u_segments=10, v_segments=6, radius=radius, matrix=Matrix.Translation(center))
    for v in res["verts"]:
        for f in v.link_faces:
            f.material_index = mat_idx
            f.smooth = True
    if vgroup_name and vg_map is not None:
        vg_map.setdefault(vgroup_name, []).extend(res["verts"])


def build_articulated_hand(side_sign, parent_arm):
    side_tag = "L" if side_sign > 0 else "R"
    side_word = "Left" if side_sign > 0 else "Right"
    me = bpy.data.meshes.new(f"Nautica_Hand_{side_tag}_Mesh")
    obj = bpy.data.objects.new(f"Nautica_Hand_{side_tag}", me)
    bpy.context.scene.collection.objects.link(obj)
    obj.parent = parent_arm

    mat_silver = make_pbr_mat(f"Nautica_Hand_Silver_{side_tag}", srgb_to_linear((0.52, 0.53, 0.56, 1.0)), metallic=0.62, roughness=0.38)
    mat_purple = make_pbr_mat(f"Nautica_Hand_Purple_{side_tag}", srgb_to_linear((0.41, 0.16, 0.45, 1.0)), metallic=0.18, roughness=0.42)
    mat_joint = make_pbr_mat(f"Nautica_Hand_Joint_{side_tag}", srgb_to_linear((0.22, 0.23, 0.26, 1.0)), metallic=0.72, roughness=0.44)
    me.materials.append(mat_silver)  # 0
    me.materials.append(mat_purple)  # 1
    me.materials.append(mat_joint)   # 2

    bm = bmesh.new()
    vg_map = {}

    def pt(x, y, z):
        return Vector((side_sign * x, y, z))

    # Wrist cuff bridge tucking neatly up into forearm sleeve (Z=0.517..0.536)
    wrist_top = pt(0.165, -0.043, 0.536)
    wrist_bot = pt(0.163, -0.044, 0.516)
    add_beveled_segment(bm, wrist_top, wrist_bot, 0.0130, 0.0175, 0.0110, 0.0165, mat_idx=2, vgroup_name=f"{side_word}Hand", vg_map=vg_map)

    # Full-proportioned Palm core (Z=0.520..0.488)
    palm_top = pt(0.162, -0.044, 0.520)
    palm_bot = pt(0.160, -0.045, 0.488)
    add_beveled_segment(bm, palm_top, palm_bot, 0.0108, 0.0185, 0.0098, 0.0205, mat_idx=0, vgroup_name=f"{side_word}Hand", vg_map=vg_map)

    # Purple dorsal hand-back armor plate (snug over outer +X side of palm, matching Reference Image 2)
    plate_top = pt(0.1685, -0.0445, 0.520)
    plate_bot = pt(0.1665, -0.0455, 0.490)
    add_beveled_segment(bm, plate_top, plate_bot, 0.0070, 0.0175, 0.0068, 0.0195, mat_idx=1, vgroup_name=f"{side_word}Hand", vg_map=vg_map)

    fingers_spec = [
        ("Index",  -0.0292, 0.4878, (0.0155, 0.0125, 0.0105), 0.0042, (12.0, 22.0, 20.0), -3.5),
        ("Middle", -0.0398, 0.4868, (0.0172, 0.0138, 0.0112), 0.0043, (14.0, 24.0, 22.0), -0.5),
        ("Ring",   -0.0504, 0.4875, (0.0155, 0.0125, 0.0102), 0.0041, (16.0, 26.0, 22.0),  2.0),
        ("Pinky",  -0.0604, 0.4892, (0.0125, 0.0102, 0.0088), 0.0037, (18.0, 28.0, 24.0),  4.5),
    ]

    for fname, y_k, z_k, lengths, r0, curls, splay_y in fingers_spec:
        cur = pt(0.1595, y_k, z_k)
        cum_curl = 0.0
        for si, (seg_len, curl_deg) in enumerate(zip(lengths, curls), start=1):
            cum_curl += curl_deg
            rad_c = math.radians(cum_curl)
            rad_s = math.radians(splay_y)
            dir_local = Vector((-math.sin(rad_c), math.sin(rad_s) * 0.4, -math.cos(rad_c))).normalized()
            dir_world = Vector((side_sign * dir_local.x, dir_local.y, dir_local.z))
            nxt = cur + dir_world * seg_len

            r_a = r0 * (1.0 - 0.12 * (si - 1))
            r_b = r0 * (1.0 - 0.14 * si)
            vg = f"{side_word}Hand{fname}{si}"
            add_joint_pin(bm, cur, r_a * 0.85, mat_idx=2, vgroup_name=vg, vg_map=vg_map)
            add_beveled_segment(bm, cur, nxt, r_a, r_a * 0.92, r_b, r_b * 0.90, mat_idx=0, vgroup_name=vg, vg_map=vg_map)
            cur = nxt

    thumb_root = pt(0.1530, -0.0610, 0.5055)
    thumb_dirs = [
        (0.0135, Vector((-0.42, -0.62, -0.66)).normalized()),
        (0.0120, Vector((-0.55, -0.45, -0.70)).normalized()),
        (0.0105, Vector((-0.62, -0.25, -0.74)).normalized()),
    ]
    cur = thumb_root
    for si, (seg_len, d_loc) in enumerate(thumb_dirs, start=1):
        d_w = Vector((side_sign * d_loc.x, d_loc.y, d_loc.z))
        nxt = cur + d_w * seg_len
        r_a = 0.0047 * (1.0 - 0.10 * (si - 1))
        r_b = 0.0047 * (1.0 - 0.14 * si)
        vg = f"{side_word}HandThumb{si}"
        add_joint_pin(bm, cur, r_a * 0.85, mat_idx=2, vgroup_name=vg, vg_map=vg_map)
        add_beveled_segment(bm, cur, nxt, r_a, r_a * 0.95, r_b, r_b * 0.92, mat_idx=0, vgroup_name=vg, vg_map=vg_map)
        cur = nxt

    bm.verts.ensure_lookup_table()
    vert_idx_groups = {
        gname: list({v.index for v in vlist if v.is_valid})
        for gname, vlist in vg_map.items()
    }

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(me)
    bm.free()

    me.use_auto_smooth = True
    me.auto_smooth_angle = math.radians(40)

    for gname, indices in vert_idx_groups.items():
        vg = obj.vertex_groups.new(name=gname)
        if indices:
            vg.add(indices, 1.0, "REPLACE")

    return obj


def merge_left_foot():
    p8 = bpy.data.objects.get("tripo_part_8")
    p10 = bpy.data.objects.get("tripo_part_10")
    if not p8 or not p10:
        return
    bpy.ops.object.select_all(action="DESELECT")
    p8.select_set(True)
    p10.select_set(True)
    bpy.context.view_layer.objects.active = p8
    bpy.ops.object.join()
    clean_and_weld_object(p8, remove_small_islands_under=10, auto_smooth_deg=42.0)


def setup_render(res_x=1200, res_y=900):
    scene = bpy.context.scene
    scene.render.engine = "BLENDER_EEVEE"
    scene.render.resolution_x = res_x
    scene.render.resolution_y = res_y
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.eevee.use_bloom = True
    scene.eevee.bloom_intensity = 0.08

    world = bpy.data.worlds.new("StudioWorld")
    scene.world = world
    world.use_nodes = True
    world.node_tree.nodes["Background"].inputs[0].default_value = (0.18, 0.20, 0.24, 1.0)

    for name, energy, rot_deg in [
        ("KeyLight", 3.6, (45, 0, 35)),
        ("FillLight", 1.8, (60, 0, -45)),
        ("RimLight", 2.5, (55, 0, 180)),
    ]:
        ld = bpy.data.lights.new(name, type="SUN")
        ld.energy = energy
        lo = bpy.data.objects.new(name, ld)
        scene.collection.objects.link(lo)
        lo.rotation_euler = [math.radians(a) for a in rot_deg]


def snap_cam(name, cpos, tgt, lens=55.0):
    scene = bpy.context.scene
    cd = bpy.data.cameras.new(name)
    cd.lens = lens
    cd.clip_start = 0.01
    cd.clip_end = 100.0
    co = bpy.data.objects.new(name, cd)
    scene.collection.objects.link(co)
    co.location = Vector(cpos)
    co.rotation_euler = (Vector(tgt) - co.location).to_track_quat("-Z", "Y").to_euler()
    scene.camera = co
    scene.render.filepath = str(RENDER_DIR / f"{name}.png")
    bpy.ops.render.render(write_still=True)
    bpy.data.objects.remove(co, do_unlink=True)


def main():
    clear_scene()
    bpy.ops.import_scene.gltf(filepath=str(SRC_GLB))

    for obj in list(bpy.context.scene.objects):
        if obj.type == "MESH":
            clean_and_weld_object(obj, remove_small_islands_under=20, auto_smooth_deg=42.0)

    merge_left_foot()

    head_obj = bpy.data.objects["tripo_part_7"]
    refine_head(head_obj)

    arm_l = bpy.data.objects["tripo_part_4"]
    arm_r = bpy.data.objects["tripo_part_5"]
    remove_old_mitten_hand(arm_l, is_left=True)
    remove_old_mitten_hand(arm_r, is_left=False)
    build_articulated_hand(+1.0, arm_l)
    build_articulated_hand(-1.0, arm_r)

    blend_out = OUT_DIR / "Nautica_refined.blend"
    glb_out = OUT_DIR / "Nautica_refined.glb"
    bpy.ops.wm.save_as_mainfile(filepath=str(blend_out))
    bpy.ops.export_scene.gltf(
        filepath=str(glb_out),
        export_format="GLB",
        export_apply=True,
        export_materials="EXPORT",
    )
    print(f"Saved: {blend_out}")
    print(f"Exported: {glb_out}")

    setup_render()
    snap_cam("refined_head_closeup", (0.0, -0.35, 0.905), (0.0, -0.02, 0.898), lens=65)
    snap_cam("refined_head_34", (0.14, -0.32, 0.92), (0.0, -0.02, 0.898), lens=60)
    snap_cam("refined_hand_l_front", (0.155, -0.22, 0.490), (0.158, -0.045, 0.490), lens=65)
    snap_cam("refined_hand_l_inner", (0.04, -0.17, 0.490), (0.158, -0.045, 0.490), lens=65)
    snap_cam("refined_full_front", (0.0, -1.75, 0.50), (0.0, 0.0, 0.49), lens=50)
    snap_cam("refined_full_34", (0.95, -1.45, 0.65), (0.0, 0.0, 0.49), lens=50)
    print("DONE_REFINE_V3")


if __name__ == "__main__":
    main()

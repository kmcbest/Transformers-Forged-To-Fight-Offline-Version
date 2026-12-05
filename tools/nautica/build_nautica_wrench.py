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

ROOT = Path(r"E:\Agent\TFTF-blender")
OUT_BLEND = ROOT / "3rd-party-models" / "Nautica" / "nautica_wrench.blend"
OUT_OBJ = ROOT / "3rd-party-models" / "Nautica" / "nautica_wrench.obj"
TEX_DIR = ROOT / "toolchain" / "unity_build_project" / "Assets" / "Nautica" / "Textures"
RENDER_DIR = ROOT / "renders" / "nautica"
TEX_DIR.mkdir(parents=True, exist_ok=True)
RENDER_DIR.mkdir(parents=True, exist_ok=True)


def save_rgba_np(arr_u8: np.ndarray, path: Path):
    h, w = arr_u8.shape[:2]
    if arr_u8.ndim == 2:
        rgba = np.stack([arr_u8, arr_u8, arr_u8, np.full_like(arr_u8, 255)], axis=-1)
    elif arr_u8.shape[2] == 3:
        rgba = np.concatenate([arr_u8, np.full((h, w, 1), 255, dtype=np.uint8)], axis=-1)
    else:
        rgba = arr_u8
    im = bpy.data.images.new(path.name, width=w, height=h, alpha=True)
    im.pixels.foreach_set((rgba.astype(np.float32) / 255.0).ravel())
    im.filepath_raw = str(path)
    im.file_format = "PNG"
    im.save()
    bpy.data.images.remove(im)


def build_brushed_steel_textures():
    """Generate crisp 1024x1024 brushed titanium-steel PBR textures with subtle wear, edge sheen & oil patina."""
    S = 1024
    rng = np.random.default_rng(42)

    # Vertical fine brushed metal streaks (along wrench length V)
    col_noise = rng.normal(0.0, 0.022, size=(1, S)).astype(np.float32)
    fine_noise = rng.normal(0.0, 0.015, size=(S, S)).astype(np.float32)
    # Smooth vertically for brushed grain
    grain = np.zeros((S, S), dtype=np.float32)
    for k in range(-4, 5):
        grain += np.roll(fine_noise, k, axis=0) / 9.0
    grain += col_noise

    # Subtle large-scale steel mottling / hand patina
    low = rng.normal(0.0, 0.06, size=(32, 32)).astype(np.float32)
    yy = np.linspace(0, 31, S)
    xx = np.linspace(0, 31, S)
    y0 = np.floor(yy).astype(int)
    x0 = np.floor(xx).astype(int)
    y1 = np.minimum(y0 + 1, 31)
    x1 = np.minimum(x0 + 1, 31)
    fy = (yy - y0)[:, None]
    fx = (xx - x0)[None, :]
    mottle = (
        low[y0[:, None], x0[None, :]] * (1 - fy) * (1 - fx)
        + low[y0[:, None], x1[None, :]] * (1 - fy) * fx
        + low[y1[:, None], x0[None, :]] * fy * (1 - fx)
        + low[y1[:, None], x1[None, :]] * fy * fx
    )

    # Add a few crisp micro-scratches & tiny oil specks matching the 3-view reference
    scratches = np.zeros((S, S), dtype=np.float32)
    for _ in range(45):
        sx = rng.integers(40, S - 40)
        sy = rng.integers(40, S - 40)
        ang = rng.uniform(-0.8, 0.8)
        length = rng.integers(14, 52)
        val = rng.choice([-0.14, 0.12])
        for t in range(length):
            px = int(sx + t * math.cos(ang))
            py = int(sy + t * math.sin(ang))
            if 1 <= px < S - 1 and 1 <= py < S - 1:
                scratches[py, px] = val
                scratches[py, px + 1] = val * 0.5

    # U in [0.0..0.5]: bright outer beveled steel; U in [0.5..0.78]: slightly darker satin recessed pocket;
    # U in [0.78..1.0]: darker machined jaw inner socket & bevel shadows!
    u_grid = np.linspace(0.0, 1.0, S)[None, :]
    base_val = np.where(u_grid < 0.52, 0.72, np.where(u_grid < 0.78, 0.56, 0.46)).astype(np.float32)
    luma = np.clip(base_val + grain + mottle + scratches, 0.20, 0.92)

    # Cool silver-steel tint (very slightly cool titanium grey, matching the 3-view)
    diff = np.zeros((S, S, 3), dtype=np.float32)
    diff[..., 0] = np.clip(luma * 0.98, 0.0, 1.0)
    diff[..., 1] = np.clip(luma * 0.99, 0.0, 1.0)
    diff[..., 2] = np.clip(luma * 1.03, 0.0, 1.0)

    # Metallic: high brushed steel (0.86 outer, 0.76 recessed pocket)
    met = np.where(u_grid < 0.52, 0.86, np.where(u_grid < 0.78, 0.76, 0.72)).astype(np.float32)
    met = np.clip(met + grain * 0.5, 0.55, 0.94)

    # Roughness: crisp satin-machined steel (0.26 outer, 0.40 recessed pocket)
    rgh = np.where(u_grid < 0.52, 0.25, np.where(u_grid < 0.78, 0.39, 0.44)).astype(np.float32)
    rgh = np.clip(rgh - scratches * 0.4 + mottle * 0.6, 0.14, 0.65)

    # AO: clean 240 outer, 185 recessed pocket, 170 inner socket
    ao = np.where(u_grid < 0.52, 240, np.where(u_grid < 0.78, 190, 175)).astype(np.uint8)
    ao = np.broadcast_to(ao, (S, S))

    diff_p = TEX_DIR / "cha_nautica_wrench_Diffuse.png"
    nm_p = TEX_DIR / "cha_nautica_wrench_KabamNM.png"
    raoe_p = TEX_DIR / "cha_nautica_wrench_RAOE.png"
    met_p = TEX_DIR / "cha_nautica_wrench_Metallic.png"
    rgh_p = TEX_DIR / "cha_nautica_wrench_Roughness.png"

    save_rgba_np(np.clip(diff * 255.0, 0, 255).astype(np.uint8), diff_p)

    kabam_nm = np.zeros((S, S, 4), dtype=np.uint8)
    kabam_nm[..., 0] = 128
    kabam_nm[..., 1] = 128
    kabam_nm[..., 2] = np.clip(met * 255.0, 0, 255).astype(np.uint8)
    kabam_nm[..., 3] = 255
    save_rgba_np(kabam_nm, nm_p)

    raoe = np.zeros((S, S, 4), dtype=np.uint8)
    raoe[..., 0] = np.clip(rgh * 255.0, 0, 255).astype(np.uint8)
    raoe[..., 1] = ao
    raoe[..., 2] = 0
    raoe[..., 3] = 255
    save_rgba_np(raoe, raoe_p)

    save_rgba_np(kabam_nm[..., 2], met_p)
    save_rgba_np(raoe[..., 0], rgh_p)
    print(f"[✓] Built 1024x1024 Nautica Wrench brushed steel PBR textures in {TEX_DIR}")
    return diff_p, met_p, rgh_p


def build_wrench_mesh(total_len: float = 2.75):
    """Hand-craft Nautica's 100% symmetric single-jaw engineering wrench matching the comic & 3-view reference:
      - Total length = 2.75m (ergonomic single-hand proportion matching comic art: ~2.2x Nautica's head height!)
      - Sleek tapered handle (72% length) with double-sided recessed I-beam pocket & chamfered butt
      - Stepped-thicker straight hexagonal/U-jaw head (28% length) with crisp faceted outer shoulders & bevels
      - Clean UV zones: outer steel (U<0.5), recessed handle pocket (0.52..0.76), inner jaw socket (0.80..0.98)
    """
    L = total_len
    # Coordinate system for building:
    #   X = width (symmetric across X=0)
    #   Z = length (0.0 at bottom handle butt -> L at top jaw tips)
    #   Y = thickness (symmetric across Y=0)
    t_handle = 0.038 * L      # half-thickness = 0.019 * L
    t_head = 0.056 * L        # jaw head is ~47% thicker than handle (matches side 3-view!)
    pocket_depth = 0.009 * L  # crisp recessed pocket depth on front & back of handle

    # 1. Build Handle Shaft (Z from 0.0 to 0.725 * L) with double-sided recessed pocket!
    #    Use a clean symmetric 2D profile + bevels via bmesh!
    bm = bmesh.new()

    def make_handle_part():
        # Clean solid handle blank with chamfered butt, gently tapering from bottom (w=0.118*L) to neck (w=0.094*L)
        z0 = 0.0
        z1 = 0.022 * L  # bottom chamfer corner
        z2 = 0.715 * L  # neck junction (tucks slightly inside thicker jaw head!)
        w0 = 0.044 * L  # butt flat half-width
        w1 = 0.060 * L  # lower handle half-width
        w2 = 0.047 * L  # upper neck half-width
        hy = t_handle * 0.5

        # Create clean 8-point symmetric handle outline in XZ, extruded in Y
        outline = [
            (-w0, z0),
            ( w0, z0),
            ( w1, z1),
            ( w2, z2),
            (-w2, z2),
            (-w1, z1),
        ]
        front_vs = [bm.verts.new((x, -hy, z)) for x, z in outline]
        back_vs = [bm.verts.new((x,  hy, z)) for x, z in outline]

        # Side perimeter faces
        n = len(outline)
        for i in range(n):
            ni = (i + 1) % n
            bm.faces.new((front_vs[i], front_vs[ni], back_vs[ni], back_vs[i]))

        # Front & back faces with recessed I-beam pocket inset!
        # Pocket rectangle (tapered matching handle!)
        pz0 = 0.045 * L
        pz1 = 0.675 * L
        pw0_out = 0.039 * L
        pw1_out = 0.030 * L
        pw0_in = 0.031 * L
        pw1_in = 0.023 * L

        for side_sign in (-1.0, 1.0):
            outer_ring = front_vs if side_sign < 0 else back_vs
            y_surf = side_sign * hy
            y_deep = side_sign * (hy - pocket_depth)

            # Outer pocket rim (on surface y_surf)
            rim_pts = [
                (-pw0_out, pz0),
                ( pw0_out, pz0),
                ( pw1_out, pz1),
                (-pw1_out, pz1),
            ]
            # Inner pocket floor (recessed to y_deep)
            flr_pts = [
                (-pw0_in, pz0 + 0.012 * L),
                ( pw0_in, pz0 + 0.012 * L),
                ( pw1_in, pz1 - 0.012 * L),
                (-pw1_in, pz1 - 0.012 * L),
            ]
            rim_vs = [bm.verts.new((x, y_surf, z)) for x, z in rim_pts]
            flr_vs = [bm.verts.new((x, y_deep, z)) for x, z in flr_pts]

            # Connect outer handle boundary (6 verts) to pocket rim (4 verts) cleanly
            # outer_ring: 0=(-w0,z0), 1=(w0,z0), 2=(w1,z1), 3=(w2,z2), 4=(-w2,z2), 5=(-w1,z1)
            # rim_vs:     0=(-pw0,pz0), 1=(pw0,pz0), 2=(pw1,pz1), 3=(-pw1,pz1)
            quads_frame = [
                (outer_ring[0], outer_ring[1], rim_vs[1], rim_vs[0]),       # bottom butt
                (outer_ring[1], outer_ring[2], rim_vs[1],),                 # right bottom corner tri
                (outer_ring[2], outer_ring[3], rim_vs[2], rim_vs[1]),       # right rail
                (outer_ring[3], outer_ring[4], rim_vs[3], rim_vs[2]),       # top neck bridge
                (outer_ring[4], outer_ring[5], rim_vs[0], rim_vs[3]),       # left rail
                (outer_ring[5], outer_ring[0], rim_vs[0],),                 # left bottom corner tri
            ]
            for q in quads_frame:
                f = bm.faces.new(q if side_sign < 0 else tuple(reversed(q)))
                f.material_index = 0

            # Beveled pocket side walls (material_index = 1 -> recessed pocket UV!)
            for k in range(4):
                nk = (k + 1) % 4
                q = (rim_vs[k], rim_vs[nk], flr_vs[nk], flr_vs[k])
                f = bm.faces.new(q if side_sign < 0 else tuple(reversed(q)))
                f.material_index = 1

            # Pocket floor (material_index = 1)
            q_flr = (flr_vs[0], flr_vs[1], flr_vs[2], flr_vs[3])
            f = bm.faces.new(q_flr if side_sign < 0 else tuple(reversed(q_flr)))
            f.material_index = 1

    make_handle_part()
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me_handle = bpy.data.meshes.new("Wrench_Handle")
    bm.to_mesh(me_handle)
    bm.free()

    obj_handle = bpy.data.objects.new("Wrench_Handle", me_handle)
    bpy.context.collection.objects.link(obj_handle)
    bpy.context.view_layer.objects.active = obj_handle
    obj_handle.select_set(True)
    bev_h = obj_handle.modifiers.new("BevelHandle", "BEVEL")
    bev_h.width = 0.0055 * L
    bev_h.segments = 2
    bev_h.limit_method = "ANGLE"
    bev_h.angle_limit = math.radians(32.0)
    bpy.ops.object.modifier_apply(modifier="BevelHandle")

    # 2. Build Stepped-Thicker Single-Jaw Wrench Head (Z from 0.695 * L to 1.000 * L)
    #    Exact symmetric silhouette from the 3-view reference!
    #    14-point closed symmetric polygon in XZ plane (CCW order):
    jaw_poly = [
        (-0.050 * L, 0.692 * L),  # 0: left neck base (tapered into handle!)
        ( 0.050 * L, 0.692 * L),  # 1: right neck base
        ( 0.145 * L, 0.752 * L),  # 2: right lower jaw flare corner
        ( 0.152 * L, 0.892 * L),  # 3: right outer jaw shoulder
        ( 0.122 * L, 0.962 * L),  # 4: right upper outer jaw bevel
        ( 0.068 * L, 1.000 * L),  # 5: right jaw tip (outer)
        ( 0.054 * L, 0.996 * L),  # 6: right jaw tip (inner edge)
        ( 0.084 * L, 0.935 * L),  # 7: right inner jaw throat corner
        ( 0.078 * L, 0.818 * L),  # 8: right inner hex floor corner
        ( 0.000 * L, 0.775 * L),  # 9: center V-hex nut seat floor!
        (-0.078 * L, 0.818 * L),  # 10: left inner hex floor corner
        (-0.084 * L, 0.935 * L),  # 11: left inner jaw throat corner
        (-0.054 * L, 0.996 * L),  # 12: left jaw tip (inner edge)
        (-0.068 * L, 1.000 * L),  # 13: left jaw tip (outer)
        (-0.122 * L, 0.962 * L),  # 14: left upper outer jaw bevel
        (-0.152 * L, 0.892 * L),  # 15: left outer jaw shoulder
        (-0.145 * L, 0.752 * L),  # 16: left lower jaw flare corner
    ]

    bm_head = bmesh.new()
    hy_h = t_head * 0.5
    f_vs = [bm_head.verts.new((x, -hy_h, z)) for x, z in jaw_poly]
    b_vs = [bm_head.verts.new((x,  hy_h, z)) for x, z in jaw_poly]

    # Perimeter walls (mark inner jaw walls indices 6..11 as material_index=2 -> darker machined inner socket!)
    nh = len(jaw_poly)
    for i in range(nh):
        ni = (i + 1) % nh
        f = bm_head.faces.new((f_vs[i], f_vs[ni], b_vs[ni], b_vs[i]))
        f.material_index = 2 if (6 <= i <= 11) else 0

    # Front & back faces of the non-convex U-jaw using clean quads/tris (100% quad-friendly strip decomposition!)
    # Decompose symmetric U-jaw into clean convex quads so Bevel works with ZERO artifacts:
    jaw_quads = [
        # Center collar bridge (bottom of U-jaw)
        (0, 1, 8, 9),
        (0, 9, 10),
        (1, 2, 8),
        (0, 10, 16),
        # Right jaw arm
        (2, 3, 7, 8),
        (3, 4, 6, 7),
        (4, 5, 6),
        # Left jaw arm (exact mirror!)
        (16, 10, 11, 15),
        (15, 11, 12, 14),
        (14, 12, 13),
    ]
    for q in jaw_quads:
        ff = bm_head.faces.new(tuple(f_vs[idx] for idx in q))
        ff.material_index = 0
        fb = bm_head.faces.new(tuple(b_vs[idx] for idx in reversed(q)))
        fb.material_index = 0

    bmesh.ops.recalc_face_normals(bm_head, faces=bm_head.faces)
    me_head = bpy.data.meshes.new("Wrench_Head")
    bm_head.to_mesh(me_head)
    bm_head.free()

    obj_head = bpy.data.objects.new("Wrench_Head", me_head)
    bpy.context.collection.objects.link(obj_head)
    bpy.ops.object.select_all(action="DESELECT")
    obj_head.select_set(True)
    bpy.context.view_layer.objects.active = obj_head
    bev_hd = obj_head.modifiers.new("BevelHead", "BEVEL")
    bev_hd.width = 0.0085 * L
    bev_hd.segments = 2
    bev_hd.limit_method = "ANGLE"
    bev_hd.angle_limit = math.radians(28.0)
    bpy.ops.object.modifier_apply(modifier="BevelHead")

    # 3. Join Handle + Head into unified mesh `cha_nautica_wrench`
    bpy.ops.object.select_all(action="DESELECT")
    obj_handle.select_set(True)
    obj_head.select_set(True)
    bpy.context.view_layer.objects.active = obj_handle
    bpy.ops.object.join()
    wrench = obj_handle
    wrench.name = "cha_nautica_wrench"
    wrench.data.name = "cha_nautica_wrench"

    # 4. Generate clean planar/box UV mapped into our 3 brushed-steel material zones!
    #    Zone 0 (outer steel): U in [0.04..0.48]
    #    Zone 1 (recessed pocket): U in [0.54..0.76]
    #    Zone 2 (inner jaw socket): U in [0.80..0.96]
    me = wrench.data
    uv_lay = me.uv_layers.new(name="UVMap")
    for p in me.polygons:
        midx = p.material_index
        u0, u1 = (0.04, 0.48) if midx == 0 else ((0.54, 0.76) if midx == 1 else (0.80, 0.96))
        for li in p.loop_indices:
            co = me.vertices[me.loops[li].vertex_index].co
            v_norm = max(0.02, min(0.98, co.z / L))
            u_local = max(0.0, min(1.0, (co.x / (0.32 * L)) + 0.5))
            uv_lay.data[li].uv = (u0 + u_local * (u1 - u0), v_norm)
        p.material_index = 0
        p.use_smooth = True

    # Crisp hard-surface Weighted Normal + 32° Auto Smooth
    me.use_auto_smooth = True
    me.auto_smooth_angle = math.radians(32.0)
    bpy.ops.object.select_all(action="DESELECT")
    wrench.select_set(True)
    bpy.context.view_layer.objects.active = wrench
    wn = wrench.modifiers.new("WN", "WEIGHTED_NORMAL")
    wn.weight = 50
    wn.keep_sharp = True
    bpy.ops.object.modifier_apply(modifier="WN")
    print(f"[✓] Built Nautica Single-Jaw Wrench: verts={len(me.vertices)}, polys={len(me.polygons)}, length={L:.2f}m")
    return wrench


def make_steel_material(diff_p: Path, met_p: Path, rgh_p: Path):
    mat = bpy.data.materials.new("MAT_Nautica_Wrench")
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    def add_tex(p, cs="sRGB"):
        n = nt.nodes.new("ShaderNodeTexImage")
        im = bpy.data.images.load(str(p), check_existing=False)
        im.colorspace_settings.name = cs
        n.image = im
        return n

    nt.links.new(add_tex(diff_p, "sRGB").outputs["Color"], bsdf.inputs["Base Color"])
    nt.links.new(add_tex(met_p, "Non-Color").outputs["Color"], bsdf.inputs["Metallic"])
    nt.links.new(add_tex(rgh_p, "Non-Color").outputs["Color"], bsdf.inputs["Roughness"])
    return mat


def render_previews(wrench, mat_steel, L: float):
    scene = bpy.context.scene
    scene.render.engine = "BLENDER_EEVEE"
    scene.eevee.taa_render_samples = 32
    scene.eevee.use_gtao = True
    scene.view_settings.view_transform = "Standard"
    scene.view_settings.exposure = 0.20

    w = bpy.data.worlds.new("Studio")
    scene.world = w
    w.use_nodes = True
    w.node_tree.nodes["Background"].inputs[0].default_value = (0.16, 0.18, 0.21, 1.0)
    w.node_tree.nodes["Background"].inputs[1].default_value = 1.0

    for lname, loc, energy in [
        ("Key",  ( 2.8, -3.5, 3.2), 280.0),
        ("Fill", (-3.2, -2.5, 1.6), 160.0),
        ("Rim",  ( 0.0,  3.8, 2.8), 220.0),
    ]:
        ld = bpy.data.lights.new(lname, type="AREA")
        ld.energy = energy
        ld.size = 2.6
        lo = bpy.data.objects.new(lname, ld)
        lo.location = Vector(loc)
        lo.rotation_euler = (Vector((0, 0, L * 0.5)) - lo.location).to_track_quat("-Z", "Y").to_euler()
        bpy.context.collection.objects.link(lo)

    cd = bpy.data.cameras.new("Cam")
    cd.lens = 55
    cam = bpy.data.objects.new("Cam", cd)
    bpy.context.collection.objects.link(cam)
    scene.camera = cam

    def shoot(fname, pos, tgt, rx=960, ry=800):
        scene.render.resolution_x = rx
        scene.render.resolution_y = ry
        cam.location = Vector(pos)
        cam.rotation_euler = (Vector(tgt) - cam.location).to_track_quat("-Z", "Y").to_euler()
        scene.render.filepath = str(RENDER_DIR / fname)
        bpy.ops.render.render(write_still=True)

    # 1. Create a 3-view studio showcase (Front, Side, 3/4) in one single shot!
    w_side = wrench.copy()
    w_side.data = wrench.data.copy()
    bpy.context.collection.objects.link(w_side)
    w_side.location = Vector((1.15, 0.0, 0.0))
    w_side.rotation_euler = (0.0, 0.0, math.radians(90.0))

    w_34 = wrench.copy()
    w_34.data = wrench.data.copy()
    bpy.context.collection.objects.link(w_34)
    w_34.location = Vector((-1.25, 0.0, 0.0))
    w_34.rotation_euler = (math.radians(-12.0), math.radians(15.0), math.radians(38.0))

    shoot("nautica_wrench_3view.png", (0.0, -L * 2.65, L * 0.50), (0.0, 0.0, L * 0.50), 1200, 800)

    # Remove duplicates & render close-up 3/4 of the jaw head + handle
    bpy.data.objects.remove(w_side, do_unlink=True)
    bpy.data.objects.remove(w_34, do_unlink=True)
    shoot("nautica_wrench_closeup.png", (L * 0.55, -L * 1.15, L * 0.60), (0.0, 0.0, L * 0.54), 900, 900)

    # 2. Scale-check shot right next to Nautica's hand & upper body!
    nau_blend = ROOT / "3rd-party-models" / "Nautica" / "hy_nautica_chromia_aligned.blend"
    if nau_blend.is_file():
        with bpy.data.libraries.load(str(nau_blend), link=False) as (data_from, data_to):
            data_to.objects = ["cha_nautica_chromia_00"]
        nau_obj = data_to.objects[0]
        bpy.context.collection.objects.link(nau_obj)
        # Position wrench right beside Nautica's left chest/shoulder (matching comic art pose! Nautica faces +Y!)
        wrench.location = Vector((-1.15, 0.85, 5.55))
        wrench.rotation_euler = (math.radians(8.0), math.radians(-10.0), math.radians(180.0))
        # Reposition camera & lights to +Y (Nautica front!)
        bpy.data.objects["Key"].location = Vector((4.0, 8.0, 10.0))
        bpy.data.objects["Key"].data.energy = 600.0
        bpy.data.objects["Key"].rotation_euler = (Vector((0, 0, 6.2)) - Vector((4, 8, 10))).to_track_quat("-Z", "Y").to_euler()
        bpy.data.objects["Fill"].location = Vector((-5.0, 7.0, 7.0))
        bpy.data.objects["Fill"].data.energy = 320.0
        bpy.data.objects["Fill"].rotation_euler = (Vector((0, 0, 6.2)) - Vector((-5, 7, 7))).to_track_quat("-Z", "Y").to_euler()
        shoot("nautica_wrench_scale_check.png", (0.2, 8.8, 6.7), (-0.2, 0.2, 6.4), 900, 960)
        bpy.data.objects.remove(nau_obj, do_unlink=True)
        wrench.location = Vector((0, 0, 0))
        wrench.rotation_euler = (0, 0, 0)


def main():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    diff_p, met_p, rgh_p = build_brushed_steel_textures()
    L = 2.06
    wrench = build_wrench_mesh(total_len=L)
    mat = make_steel_material(diff_p, met_p, rgh_p)
    wrench.data.materials.clear()
    wrench.data.materials.append(mat)

    # Save clean blend & OBJ
    bpy.ops.wm.save_as_mainfile(filepath=str(OUT_BLEND))
    bpy.ops.object.select_all(action="DESELECT")
    wrench.select_set(True)
    bpy.ops.wm.obj_export(filepath=str(OUT_OBJ), export_selected_objects=True)
    print(f"[✓] Saved {OUT_BLEND.name} and {OUT_OBJ.name}")

    render_previews(wrench, mat, L)
    print("[✓] All Nautica Wrench preview renders complete!")


if __name__ == "__main__":
    main()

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
from mathutils import Vector

REPO_ROOT = Path(r"E:\Agent\TFTF-blender")
TEXTURED_LOW_GLB = REPO_ROOT / "3rd-party-models" / "Nautica" / "HY-Nautica-textured-low.glb"
LOW_GLB = Path(r"C:\Users\Xiangli496\Downloads\HY-Nautica-Lowpoly.glb")
HIGH_GLB = Path(r"C:\Users\Xiangli496\Downloads\HY-Nautica-Highpoly.glb")
OUT_TEX_DIR = REPO_ROOT / "toolchain" / "unity_build_project" / "Assets" / "Nautica" / "Textures"
OUT_BLEND = REPO_ROOT / "3rd-party-models" / "Nautica" / "hy_nautica_baked.blend"
OUT_TEX_DIR.mkdir(parents=True, exist_ok=True)
OUT_BLEND.parent.mkdir(parents=True, exist_ok=True)

BAKE_RES = 4096


def delete_extra_antenna(bm, is_high=False):
    """Keep -X antenna (viewer's LEFT in front view = character's RIGHT ear, per Nautica-Character.jpg & Image 2),
    and delete ONLY the thin protruding +X antenna rod using exact cylinder-segment distance (ZERO helmet ear damage!).
    """
    bm.verts.ensure_lookup_table()
    # Measured exact +X antenna rod centerline in raw HY coordinates:
    a = Vector((0.0605, 0.0045, 1.081))
    b = Vector((0.0695, 0.0600, 1.139))
    ab = b - a
    ab_len2 = ab.length_squared
    rad = 0.0085 if is_high else 0.0080
    to_del = []
    for v in bm.verts:
        p = v.co
        if p.x < 0.055 or p.z < 1.078 or p.y < 0.002:
            continue
        t = (p - a).dot(ab) / ab_len2
        if -0.05 <= t <= 1.15:
            proj = a + ab * max(0.0, min(1.0, t))
            if (p - proj).length <= rad:
                to_del.append(v)
    if to_del:
        bmesh.ops.delete(bm, geom=to_del, context="VERTS")
    print(f"  [{'High' if is_high else 'Low '}] Deleted {len(to_del)} extra +X antenna verts (rod-only, helmet intact)")


def clean_lowpoly_mesh(low_obj, unwrap_uv=True):
    bpy.context.view_layer.objects.active = low_obj
    low_obj.select_set(True)
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    bpy.ops.mesh.customdata_custom_splitnormals_clear()

    bm = bmesh.new()
    bm.from_mesh(low_obj.data)
    bm.verts.ensure_lookup_table()
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=0.0005)
    delete_extra_antenna(bm, is_high=False)

    # Fill open holes cleanly (including where +X antenna was cut)
    bm.edges.ensure_lookup_table()
    bnd = [e for e in bm.edges if len(e.link_faces) == 1]
    if bnd:
        bmesh.ops.holes_fill(bm, edges=bnd, sides=64)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    for f in bm.faces:
        f.smooth = True

    bnd_after = sum(1 for e in bm.edges if len(e.link_faces) == 1)
    bm.to_mesh(low_obj.data)
    bm.free()

    low_obj.data.use_auto_smooth = True
    low_obj.data.auto_smooth_angle = math.radians(44.0)

    if unwrap_uv:
        # Smart UV Project cleanly in Edit Mode, then boost Head/Helmet/Ear UV texel density 2.6x!
        if not low_obj.data.uv_layers:
            low_obj.data.uv_layers.new(name="UVMap")
        bpy.ops.object.mode_set(mode="EDIT")
        bpy.ops.mesh.select_all(action="SELECT")
        bpy.ops.uv.smart_project(angle_limit=math.radians(52.0), island_margin=0.003, area_weight=0.75, correct_aspect=True, scale_to_bounds=False)
        bpy.ops.object.mode_set(mode="OBJECT")

        me = low_obj.data
        uv_layer = me.uv_layers.active.data
        for poly in me.polygons:
            zc = sum(me.vertices[vi].co.z for vi in poly.vertices) / len(poly.vertices)
            if zc > 0.94:
                for li in poly.loop_indices:
                    uv_layer[li].uv.x *= 2.6
                    uv_layer[li].uv.y *= 2.6

        bpy.ops.object.mode_set(mode="EDIT")
        bpy.ops.mesh.select_all(action="SELECT")
        bpy.ops.uv.select_all(action="SELECT")
        bpy.ops.uv.pack_islands(rotate=True, margin=0.002)
        bpy.ops.object.mode_set(mode="OBJECT")

    print(f"[✓] Cleaned Lowpoly (keep_native_uv={not unwrap_uv}): verts={len(low_obj.data.vertices)}, polys={len(low_obj.data.polygons)}, uvs={[u.name for u in low_obj.data.uv_layers]}, bnd_after={bnd_after}")


def bake_pass(high_obj, low_obj, pass_type, out_path, colorspace="sRGB"):
    scene = bpy.context.scene
    img = bpy.data.images.new(out_path.stem, width=BAKE_RES, height=BAKE_RES, alpha=False, float_buffer=False)
    img.colorspace_settings.name = colorspace

    # Ensure active Image Texture node on low_obj's bake material points to img
    mat = low_obj.data.materials[0]
    nt = mat.node_tree
    tex_node = nt.nodes.get("BakeTarget")
    if tex_node is None:
        tex_node = nt.nodes.new("ShaderNodeTexImage")
        tex_node.name = "BakeTarget"
    tex_node.image = img
    nt.nodes.active = tex_node

    bpy.ops.object.select_all(action="DESELECT")
    high_obj.select_set(True)
    low_obj.select_set(True)
    bpy.context.view_layer.objects.active = low_obj

    scene.render.bake.use_selected_to_active = True
    scene.render.bake.cage_extrusion = 0.0014
    scene.render.bake.max_ray_distance = 0.0085
    scene.render.bake.margin = 16
    scene.render.bake.use_clear = True

    if pass_type == "DIFFUSE":
        scene.render.bake.use_pass_direct = False
        scene.render.bake.use_pass_indirect = False
        scene.render.bake.use_pass_color = True
        bpy.ops.object.bake(type="DIFFUSE")
    elif pass_type == "EMIT":
        bpy.ops.object.bake(type="EMIT")
    elif pass_type == "NORMAL":
        scene.render.bake.normal_space = "TANGENT"
        bpy.ops.object.bake(type="NORMAL")
    elif pass_type == "AO":
        bpy.ops.object.bake(type="AO")

    img.filepath_raw = str(out_path)
    img.file_format = "PNG"
    img.save()
    print(f"  [Baked] {pass_type:8s} -> {out_path.name}")
    return img


def main():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = 16
    scene.cycles.use_denoising = False

    p_diff = OUT_TEX_DIR / "hy_nautica_Diffuse.png"
    p_norm = OUT_TEX_DIR / "hy_nautica_Normal.png"
    p_rgh  = OUT_TEX_DIR / "hy_nautica_Roughness.png"
    p_met  = OUT_TEX_DIR / "hy_nautica_Metallic.png"
    p_ao   = OUT_TEX_DIR / "hy_nautica_AO.png"

    if TEXTURED_LOW_GLB.is_file():
        print(f"[*] Using native UV-textured Lowpoly GLB directly (ZERO raycast bake artifacts!): {TEXTURED_LOW_GLB.name}")
        bpy.ops.import_scene.gltf(filepath=str(TEXTURED_LOW_GLB))
        low_obj = [o for o in bpy.data.objects if o.type == "MESH"][0]
        low_obj.name = "HY_Nautica_Low"
        clean_lowpoly_mesh(low_obj, unwrap_uv=False)

        # Extract native 4K Diffuse, Normal, ORM (G=Roughness, B=Metallic) directly from GLB!
        mat = low_obj.data.materials[0]
        nt = mat.node_tree
        bsdf = next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED")
        diff_img = orm_img = nm_img = None
        for n in nt.nodes:
            if n.type == "TEX_IMAGE" and n.image:
                for out in n.outputs:
                    for lk in out.links:
                        if lk.to_node == bsdf and lk.to_socket.name == "Base Color":
                            diff_img = n.image
                        elif lk.to_node.type == "SEPARATE_COLOR":
                            orm_img = n.image
                        elif lk.to_node.type == "NORMAL_MAP":
                            nm_img = n.image
        assert diff_img and orm_img and nm_img, "Missing native PBR maps in HY-Nautica-textured-low.glb!"

        diff_img.filepath_raw = str(p_diff); diff_img.file_format = "PNG"; diff_img.save()
        nm_img.filepath_raw   = str(p_norm); nm_img.file_format   = "PNG"; nm_img.save()

        w, h = orm_img.size[0], orm_img.size[1]
        orm_arr = np.array(orm_img.pixels[:], dtype=np.float32).reshape(h, w, 4)

        def save_gray(ch_arr, out_p):
            g_im = bpy.data.images.new(out_p.stem, width=w, height=h, alpha=False, float_buffer=False)
            g_im.colorspace_settings.name = "Non-Color"
            rgba = np.ones((h, w, 4), dtype=np.float32)
            rgba[..., 0] = ch_arr; rgba[..., 1] = ch_arr; rgba[..., 2] = ch_arr
            g_im.pixels.foreach_set(rgba.ravel())
            g_im.filepath_raw = str(out_p); g_im.file_format = "PNG"; g_im.save()

        save_gray(orm_arr[..., 0], p_ao)   # R = Hunyuan native clean AO (zero Cycles noise/black triangles!)
        save_gray(orm_arr[..., 1], p_rgh)  # G = Roughness
        save_gray(orm_arr[..., 2], p_met)  # B = Metallic
        print(f"[✓] Extracted native 4K Diffuse/Normal/AO/Roughness/Metallic cleanly from GLB!")

        bake_mat = bpy.data.materials.new("LowBakeMat")
        bake_mat.use_nodes = True
        low_obj.data.materials.clear()
        low_obj.data.materials.append(bake_mat)
    else:
        # Fallback: bake Highpoly -> Lowpoly
        bpy.ops.import_scene.gltf(filepath=str(LOW_GLB))
        low_obj = [o for o in bpy.data.objects if o.type == "MESH"][0]
        low_obj.name = "HY_Nautica_Low"
        clean_lowpoly_mesh(low_obj, unwrap_uv=True)

        bake_mat = bpy.data.materials.new("LowBakeMat")
        bake_mat.use_nodes = True
        low_obj.data.materials.clear()
        low_obj.data.materials.append(bake_mat)

        before = set(bpy.data.objects)
        bpy.ops.import_scene.gltf(filepath=str(HIGH_GLB))
        high_obj = [o for o in bpy.data.objects if o not in before and o.type == "MESH"][0]
        high_obj.name = "HY_Nautica_High"
        bpy.context.view_layer.objects.active = high_obj
        high_obj.select_set(True)
        bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
        high_obj.select_set(False)

        bm_h = bmesh.new()
        bm_h.from_mesh(high_obj.data)
        delete_extra_antenna(bm_h, is_high=True)
        bm_h.to_mesh(high_obj.data)
        bm_h.free()

        def bbox_center(obj):
            pts = [v.co for v in obj.data.vertices]
            xs = [p.x for p in pts]; ys = [p.y for p in pts]; zs = [p.z for p in pts]
            return Vector(((min(xs)+max(xs))*0.5, (min(ys)+max(ys))*0.5, (min(zs)+max(zs))*0.5))

        delta = bbox_center(low_obj) - bbox_center(high_obj)
        high_obj.location += delta
        bpy.context.view_layer.objects.active = high_obj
        high_obj.select_set(True)
        bpy.ops.object.transform_apply(location=True, rotation=False, scale=False)
        high_obj.select_set(False)

        h_mat = high_obj.data.materials[0]
        h_nt = h_mat.node_tree
        bsdf = next(n for n in h_nt.nodes if n.type == "BSDF_PRINCIPLED")
        out_node = next(n for n in h_nt.nodes if n.type == "OUTPUT_MATERIAL")
        diff_node = orm_node = nm_node = None
        for n in [n for n in h_nt.nodes if n.type == "TEX_IMAGE" and n.image]:
            for out in n.outputs:
                for lk in out.links:
                    if lk.to_node == bsdf and lk.to_socket.name == "Base Color":
                        diff_node = n
                    elif lk.to_node.type == "SEPARATE_COLOR":
                        orm_node = n
                    elif lk.to_node.type == "NORMAL_MAP":
                        nm_node = n
        assert diff_node is not None and orm_node is not None and nm_node is not None

        emis = h_nt.nodes.new("ShaderNodeEmission")
        h_nt.links.new(diff_node.outputs["Color"], emis.inputs["Color"])
        h_nt.links.new(emis.outputs["Emission"], out_node.inputs["Surface"])
        bake_pass(high_obj, low_obj, "EMIT", p_diff, colorspace="sRGB")

        h_nt.links.new(bsdf.outputs["BSDF"], out_node.inputs["Surface"])
        bake_pass(high_obj, low_obj, "NORMAL", p_norm, colorspace="Non-Color")

        sep = next(n for n in h_nt.nodes if n.type == "SEPARATE_COLOR")
        h_nt.links.new(sep.outputs["Green"], emis.inputs["Color"])
        h_nt.links.new(emis.outputs["Emission"], out_node.inputs["Surface"])
        bake_pass(high_obj, low_obj, "EMIT", p_rgh, colorspace="Non-Color")

        h_nt.links.new(sep.outputs["Blue"], emis.inputs["Color"])
        bake_pass(high_obj, low_obj, "EMIT", p_met, colorspace="Non-Color")

        scene.cycles.samples = 24
        bake_pass(high_obj, low_obj, "AO", p_ao, colorspace="Non-Color")
        bpy.data.objects.remove(high_obj, do_unlink=True)
    nt = bake_mat.node_tree
    nt.nodes.clear()
    mo = nt.nodes.new("ShaderNodeOutputMaterial")
    mb = nt.nodes.new("ShaderNodeBsdfPrincipled")
    nt.links.new(mb.outputs["BSDF"], mo.inputs["Surface"])
    for path, sock, cs in [
        (p_diff, "Base Color", "sRGB"),
        (p_met,  "Metallic",   "Non-Color"),
        (p_rgh,  "Roughness",  "Non-Color"),
    ]:
        tn = nt.nodes.new("ShaderNodeTexImage")
        im = bpy.data.images.load(str(path), check_existing=True)
        im.colorspace_settings.name = cs
        tn.image = im
        nt.links.new(tn.outputs["Color"], mb.inputs[sock])
    tn_n = nt.nodes.new("ShaderNodeTexImage")
    im_n = bpy.data.images.load(str(p_norm), check_existing=True)
    im_n.colorspace_settings.name = "Non-Color"
    tn_n.image = im_n
    nm_map = nt.nodes.new("ShaderNodeNormalMap")
    nt.links.new(tn_n.outputs["Color"], nm_map.inputs["Color"])
    nt.links.new(nm_map.outputs["Normal"], mb.inputs["Normal"])

    bpy.ops.wm.save_as_mainfile(filepath=str(OUT_BLEND))
    print(f"[✓] Saved baked lowpoly blend: {OUT_BLEND}")


if __name__ == "__main__":
    main()

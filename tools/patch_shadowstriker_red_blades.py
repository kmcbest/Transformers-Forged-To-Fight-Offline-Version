import sys
if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8')
if hasattr(sys.stderr, 'reconfigure'):
    sys.stderr.reconfigure(encoding='utf-8')

import io
from collections import deque
from pathlib import Path
import UnityPy

BUNDLE_PATH = Path(r"e:\Agent\TFTF-upstream\assets_custom\bundles\shadowstriker_gs.assetbundle")

MESH_SWORD_L_PID = -3048018155486093919
MESH_SWORD_R_PID = 1120310793879201257
MESH_DAGGER_L_PID = -2805490483583613606
MESH_DAGGER_R_PID = -2597085958065502112
MAT_WPNS_PID = 3434193358425223444

# (smr_pid, mesh_pid_or_0, default_enabled, label)
# Keep rightsword/leftsword unlinked (mesh=0) so Drift's move_heavy_drift_donut
# (PropMoveEvent p=rightsword en=False -> OnEnd restores True!) NEVER shows a blade!
# S1 & S2 draw leftdagger & rightdagger via prop_renames in runtime_kitbash.json.
WEAPON_SMR_MAP = [
    (-8915958846442967386, 0, False, "Drift_Cin_AOE/.../rightsword (kept hidden for heavy fix)"),
    (-567815532867073536,  0, False, "Drift_Cin_AOE_lw/.../rightsword (kept hidden for heavy fix)"),
    (-259453419863430100,  0, False, "Drift_Cin_AOE/.../leftsword (kept hidden)"),
    (-4618306008093101663, 0, False, "Drift_Cin_AOE_lw/.../leftsword (kept hidden)"),
    # Active S1/S2 dual red blades (leftdagger & rightdagger, InitFlags=0)
    (-6535731034135969862, MESH_DAGGER_L_PID, False, "Drift_Cin_AOE/.../leftdagger"),
    (-8729580052134925271, MESH_DAGGER_L_PID, False, "Drift_Cin_AOE_lw/.../leftdagger"),
    (1837884954039705856,  MESH_DAGGER_R_PID, False, "Drift_Cin_AOE/.../rightdagger"),
    (5264332122651338786,  MESH_DAGGER_R_PID, False, "Drift_Cin_AOE_lw/.../rightdagger"),
    # Ranged thrown projectile (visible immediately when spawned & spinning)
    (-6991985695687300105, MESH_DAGGER_L_PID, True, "projectile_drift_shuriken/.../dagger_left[Instance]"),
    (-4052334120265647864, MESH_DAGGER_L_PID, True, "cha_drift_cin_aoe_wpns_dagger_left"),
    # Thrown sword projectile & SP3 sword prop
    (3881206043382709320,  MESH_SWORD_R_PID, True, "projectile_drift_sword/.../sword_right_SP2[Instance]"),
    (2437586581068111785,  MESH_SWORD_R_PID, True, "cha_drift_cin_aoe_wpns_sword_right_SP2"),
    (-3446835168857216992, MESH_SWORD_R_PID, False, "cha_drift_cin_aoe_wpns_sword_right"),
    (1299747187254718563,  MESH_SWORD_R_PID, False, "TFormStage_Drift_Cin_Special3/sword_prop"),
]

PROPS_CTRL_PIDS = (-2981846015316035323, -5908264034671909043)


def iter_pptrs(node):
    if isinstance(node, dict):
        if "m_FileID" in node and "m_PathID" in node:
            yield node
        else:
            for v in node.values():
                yield from iter_pptrs(v)
    elif isinstance(node, (list, tuple)):
        for x in node:
            yield from iter_pptrs(x)


def collect_closure(sf, root_pids):
    visited = set()
    all_pptrs = set()
    q = deque()
    for r in root_pids:
        all_pptrs.add((0, r))
        visited.add(r)
        q.append(r)
    while q:
        cur = q.popleft()
        obj = sf.objects.get(cur)
        if obj is None:
            continue
        try:
            tree = obj.read_typetree()
        except Exception:
            continue
        for pptr in iter_pptrs(tree):
            fid, tpid = int(pptr.get("m_FileID", 0)), int(pptr.get("m_PathID", 0))
            if tpid == 0:
                continue
            all_pptrs.add((fid, tpid))
            if fid == 0 and tpid not in visited:
                visited.add(tpid)
                q.append(tpid)
    return visited, all_pptrs


def main():
    assert BUNDLE_PATH.is_file(), f"Missing bundle: {BUNDLE_PATH}"
    env = UnityPy.load(str(BUNDLE_PATH))
    obj_map = {o.path_id: o for o in env.objects}

    for pid in (MESH_SWORD_L_PID, MESH_SWORD_R_PID, MESH_DAGGER_L_PID, MESH_DAGGER_R_PID, MAT_WPNS_PID):
        assert pid in obj_map, f"Required asset PID {pid} missing in bundle!"

    # 1. Align red blade bindPose[0]: rotate +X_bone -> +Z_bone via Ry(-90 deg) so S1/S2 grip
    #    matches Drift & Primal forward blade axis (+Z_bone), centered cleanly in palm.
    #    Left blade additionally rolls 180 deg around Z_bone (Rz(180)) so cutting edge faces same way as right hand.
    blade_bp_targets = {
        MESH_DAGGER_L_PID: {
            "r0": (0.0, 0.0, 1.0, -0.17),
            "r1": (-1.0, 0.0, 0.0, -0.470),
            "r2": (0.0, -1.0, 0.0, -0.051),
        },
        MESH_DAGGER_R_PID: {
            "r0": (0.0, 0.0, -1.0, -0.109),
            "r1": (1.0, 0.0, 0.0, 0.393),
            "r2": (0.0, -1.0, 0.0, 0.230),
        },
    }
    for mpid, rows in blade_bp_targets.items():
        mobj = obj_map[mpid]
        mtt = mobj.read_typetree()
        bp = mtt["m_BindPose"][0]
        bp["e00"], bp["e01"], bp["e02"], bp["e03"] = rows["r0"]
        bp["e10"], bp["e11"], bp["e12"], bp["e13"] = rows["r1"]
        bp["e20"], bp["e21"], bp["e22"], bp["e23"] = rows["r2"]
        bp["e30"], bp["e31"], bp["e32"], bp["e33"] = 0.0, 0.0, 0.0, 1.0
        mobj.save_typetree(mtt)
        print(f"  [BindPose] Aligned {mtt['m_Name']} ({mpid}) blade axis -> +Z_bone")

    # 2. Ground & center vehicle (cha_shadowstriker_gs_01) AND rebind from Drift's
    #    chop1_torso_chest_center chest-flap bone to the rigid COG chassis bone!
    #    Why: all 26,260 vertices of cha_shadowstriker_gs_01 were skinned to bone[0]
    #    (chop1_torso_chest_center), which pitches +131.8 deg nose-down at heavy start
    #    and flips (-167.7, -24.5, +50.5) upside-down at heavy end — causing both the
    #    heavy-attack nose-dive/flip AND leaving a residual upside-down/tilted pose in SP3!
    #    COG is CONST pos=(0,0,0), rot=(0,0,0) across all vehicle clips; with BindPose[0]=I
    #    and Reference=(0,0,0), the car sits cleanly at ground Y=0, centered at Z=0, never flips.
    tf_to_go, go_to_tf, tf_parent, tf_name = {}, {}, {}, {}
    for o in env.objects:
        if o.type.name == "GameObject":
            tf_name[o.path_id] = o.read_typetree().get("m_Name", "")
    for o in env.objects:
        if o.type.name == "Transform":
            t = o.read_typetree()
            gp = t.get("m_GameObject", {}).get("m_PathID", 0)
            tf_to_go[o.path_id] = gp
            go_to_tf[gp] = o.path_id
            tf_parent[o.path_id] = t.get("m_Father", {}).get("m_PathID", 0)

    def get_path(gp):
        parts, cur, seen = [], go_to_tf.get(gp, 0), set()
        while cur and cur not in seen:
            seen.add(cur)
            parts.append(tf_name.get(tf_to_go.get(cur, 0), "?"))
            cur = tf_parent.get(cur, 0)
        return "/".join(reversed(parts))

    cog_by_prefix = {}
    for o in env.objects:
        if o.type.name == "Transform":
            t = o.read_typetree()
            p = get_path(t["m_GameObject"]["m_PathID"])
            if p.endswith("Hips/transformed/Reference"):
                t["m_LocalPosition"] = {"x": 0.0, "y": 0.0, "z": 0.0}
                o.save_typetree(t)
                print(f"  [Vehicle] Zeroed {p} -> (0.0, 0.0, 0.0)")
            elif p.endswith("Hips/transformed/cha_shadowstriker_gs_01"):
                t["m_LocalPosition"] = {"x": 0.0, "y": 0.0, "z": 0.0}
                o.save_typetree(t)
                print(f"  [Vehicle] Zeroed {p} -> (0.0, 0.0, 0.0)")
            elif p.endswith("Hips/transformed/Reference/COG"):
                prefix = p.rsplit("/Reference/COG", 1)[0]
                cog_by_prefix[prefix] = o.path_id

    veh_mesh_pids = set()
    for o in env.objects:
        if o.type.name == "SkinnedMeshRenderer":
            t = o.read_typetree()
            p = get_path(t["m_GameObject"]["m_PathID"])
            if p.endswith("Hips/transformed/cha_shadowstriker_gs_01"):
                prefix = p.rsplit("/cha_shadowstriker_gs_01", 1)[0]
                cog_pid = cog_by_prefix.get(prefix)
                assert cog_pid, f"Missing COG transform for {p}"
                t["m_RootBone"] = {"m_FileID": 0, "m_PathID": cog_pid}
                t["m_Bones"][0] = {"m_FileID": 0, "m_PathID": cog_pid}
                t["m_UpdateWhenOffscreen"] = True
                t["m_AABB"] = {
                    "m_Center": {"x": 0.0, "y": 1.25, "z": 0.0},
                    "m_Extent": {"x": 5.0, "y": 5.0, "z": 5.0},
                }
                o.save_typetree(t)
                veh_mesh_pids.add(t["m_Mesh"]["m_PathID"])
                print(f"  [Vehicle] Rebound {p} bones[0] & rootBone -> COG ({cog_pid})")

    for mpid in veh_mesh_pids:
        mobj = obj_map[mpid]
        mtt = mobj.read_typetree()
        bp0 = mtt["m_BindPose"][0]
        bp0["e00"], bp0["e01"], bp0["e02"], bp0["e03"] = 1.0, 0.0, 0.0, 0.0
        bp0["e10"], bp0["e11"], bp0["e12"], bp0["e13"] = 0.0, 1.0, 0.0, 0.0
        bp0["e20"], bp0["e21"], bp0["e22"], bp0["e23"] = 0.0, 0.0, 1.0, 0.0
        bp0["e30"], bp0["e31"], bp0["e32"], bp0["e33"] = 0.0, 0.0, 0.0, 1.0
        mobj.save_typetree(mtt)
        print(f"  [Vehicle] Set {mtt['m_Name']} ({mpid}) m_BindPose[0] -> Identity")

    # 3. Update weapon SMRs
    generous_aabb = {
        "m_Center": {"x": 0.0, "y": 0.0, "z": 0.0},
        "m_Extent": {"x": 6.0, "y": 6.0, "z": 6.0},
    }
    for smr_pid, mesh_pid, enabled, label in WEAPON_SMR_MAP:
        obj = obj_map.get(smr_pid)
        assert obj is not None, f"Missing weapon SMR PID {smr_pid} ({label})"
        tt = obj.read_typetree()
        tt["m_Enabled"] = enabled
        tt["m_Mesh"] = {"m_FileID": 0, "m_PathID": mesh_pid}
        tt["m_Materials"] = ([{"m_FileID": 0, "m_PathID": MAT_WPNS_PID}] if mesh_pid != 0 else [])
        tt["m_AABB"] = generous_aabb
        tt["m_UpdateWhenOffscreen"] = True
        obj.save_typetree(tt)
        print(f"  [SMR] {label}: mesh={mesh_pid}, enabled={enabled}")

    # 4. Ensure all 4 weapon prop slots have InitFlags=0
    for pc_pid in PROPS_CTRL_PIDS:
        obj = obj_map.get(pc_pid)
        assert obj is not None, f"Missing PropsController PID {pc_pid}"
        tt = obj.read_typetree()
        for k, v in zip(tt["_props"]["_serializedKeys"], tt["_props"]["_serializedValues"]):
            if k in ("rightsword", "leftsword", "rightdagger", "leftdagger"):
                v["InitFlags"] = 0
        obj.save_typetree(tt)

    # 5. Flush & rebuild AssetBundle m_PreloadTable
    raw = env.file.save(packer="none")
    env2 = UnityPy.load(io.BytesIO(raw))
    sf = [f for f in env2.file.files.values() if hasattr(f, "objects")][0]
    ab_obj = next(o for o in sf.objects.values() if o.type.name == "AssetBundle")
    ab_tree = ab_obj.read_typetree()

    new_preload = []
    for cname, cinfo in ab_tree.get("m_Container", []):
        rpid = int(cinfo["asset"]["m_PathID"])
        _, closure = collect_closure(sf, [rpid])
        sorted_pptrs = sorted(closure)
        cinfo["preloadIndex"] = len(new_preload)
        cinfo["preloadSize"] = len(sorted_pptrs)
        for fid, pid in sorted_pptrs:
            new_preload.append({"m_FileID": fid, "m_PathID": pid})
        print(f"  [Preload] {cname}: {len(sorted_pptrs)} refs")
    ab_tree["m_PreloadTable"] = new_preload
    ab_obj.save_typetree(ab_tree)

    with open(BUNDLE_PATH, "wb") as f:
        f.write(env2.file.save(packer="lz4"))

    size_mb = BUNDLE_PATH.stat().st_size / (1024 * 1024)
    print(f"\n[OK] Patched & saved {BUNDLE_PATH.name} ({size_mb:.2f} MB, lz4)")


if __name__ == "__main__":
    main()

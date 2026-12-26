import sys
if hasattr(sys.stdout, 'reconfigure'): sys.stdout.reconfigure(encoding='utf-8')
if hasattr(sys.stderr, 'reconfigure'): sys.stderr.reconfigure(encoding='utf-8')
import UnityPy

BUNDLE_PATH = r"E:\Agent\TFTF-upstream\assets_custom\bundles\sideswipe_cin_rotf.assetbundle"
CAR_SCALE = 0.821  # G1 Sideswipe length 9.194 / ROTF Sideswipe length 11.200

SWORD_AUDIO_OVERRIDES = {
    "gen_attack_4": "gen_attack_1_swd",
    "gen_attack_hit_4": "gen_attack_hit_1_swd",
    "gen_attack_5": "gen_attack_1_swd",
    "gen_attack_hit_5": "gen_attack_hit_1_swd",
    "gen_attack_6": "gen_attack_1_swd",
    "gen_attack_hit_6": "gen_attack_hit_1_swd",
}

env = UnityPy.load(BUNDLE_PATH)
by_id = {o.path_id: o for o in env.objects}

audio_updated = 0
props_updated = 0
tf_updated = 0

for o in env.objects:
    if o.type.name == "MonoBehaviour":
        try:
            tr = o.read_typetree()
        except Exception:
            continue
        if "_categories" in tr and "_events" in tr:
            tr["_categories"] = ["Swords", "Cinematic"]
            for ep in tr["_events"]:
                ge = ep.get("_genEvent", "")
                if ge in SWORD_AUDIO_OVERRIDES:
                    ep["_override"] = SWORD_AUDIO_OVERRIDES[ge]
            o.save_typetree(tr)
            audio_updated += 1
        elif "_props" in tr:
            changed = False
            for k, v in zip(tr["_props"]["_serializedKeys"], tr["_props"]["_serializedValues"]):
                if k == "transformed":
                    v["Scale"] = {"x": CAR_SCALE, "y": CAR_SCALE, "z": CAR_SCALE}
                    changed = True
                    props_updated += 1
            if changed:
                o.save_typetree(tr)
    elif o.type.name == "Transform":
        tr = o.read_typetree()
        gid = tr.get("m_GameObject", {}).get("m_PathID", 0)
        if gid in by_id and by_id[gid].read().m_Name == "transformed":
            tr["m_LocalScale"] = {"x": CAR_SCALE, "y": CAR_SCALE, "z": CAR_SCALE}
            o.save_typetree(tr)
            tf_updated += 1

print(f"Updated CharacterAudio={audio_updated}, PropsController.transformed={props_updated}, Transform.transformed={tf_updated}")
assert audio_updated >= 1 and props_updated >= 1 and tf_updated >= 1

data = env.file.save(packer="lz4")
with open(BUNDLE_PATH, "wb") as f:
    f.write(data)
print(f"Saved {BUNDLE_PATH} ({len(data)/1024/1024:.2f} MB) with packer='lz4'")

# Verify
env2 = UnityPy.load(BUNDLE_PATH)
for o in env2.objects:
    if o.type.name == "MonoBehaviour":
        try:
            tr = o.read_typetree()
        except Exception:
            continue
        if "_categories" in tr and "_events" in tr:
            ov = {ep["_genEvent"]: ep["_override"] for ep in tr["_events"] if ep["_genEvent"] in SWORD_AUDIO_OVERRIDES}
            print("VERIFY CharacterAudio overrides:", ov)
        elif "_props" in tr:
            for k, v in zip(tr["_props"]["_serializedKeys"], tr["_props"]["_serializedValues"]):
                if k == "transformed":
                    print("VERIFY Prop transformed Scale:", v["Scale"])
    elif o.type.name == "Mesh" and o.read().m_Name == "cha_sideswipe_cin_rotf_00":
        tr = o.read_typetree()
        print("VERIFY Mesh submeshes:", len(tr["m_SubMeshes"]), "m_IsReadable:", tr.get("m_IsReadable"), "platform:", getattr(o.assets_file, "target_platform", "?"))

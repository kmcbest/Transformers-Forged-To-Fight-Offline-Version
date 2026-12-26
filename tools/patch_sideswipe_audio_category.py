import sys
if hasattr(sys.stdout, 'reconfigure'): sys.stdout.reconfigure(encoding='utf-8')
if hasattr(sys.stderr, 'reconfigure'): sys.stderr.reconfigure(encoding='utf-8')
import UnityPy

BUNDLE_PATH = r"E:\Agent\TFTF-upstream\assets_custom\bundles\sideswipe_cin_rotf.assetbundle"
env = UnityPy.load(BUNDLE_PATH)

updated = 0
for o in env.objects:
    if o.type.name == "MonoBehaviour":
        try:
            tr = o.read_typetree()
        except Exception:
            continue
        if "_categories" in tr and "_events" in tr:
            old_cats = list(tr["_categories"])
            tr["_categories"] = ["Swords", "Cinematic"]
            o.save_typetree(tr)
            updated += 1
            print(f"Updated CharacterAudio._categories: {old_cats} -> {tr['_categories']}")

assert updated >= 1, "No CharacterAudio MonoBehaviour found!"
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
            print("VERIFY CharacterAudio._categories:", tr["_categories"])
    elif o.type.name == "Mesh" and o.read().m_Name == "cha_sideswipe_cin_rotf_00":
        tr = o.read_typetree()
        print("VERIFY Mesh submeshes:", len(tr["m_SubMeshes"]), "m_IsReadable:", tr.get("m_IsReadable"), "platform:", getattr(o.assets_file, "target_platform", "?"))

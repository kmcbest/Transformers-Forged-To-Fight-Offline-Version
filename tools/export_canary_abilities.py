# -*- coding: utf-8 -*-
"""Export the 3 canary bots' StatModifier & Appearance definitions from the reverse-engineering
ability definitions (read-only) into E:\\Agent\\TFTF-upstream\\Server\\data\\stat_modifiers.json.
"""
import sys, os, json, inspect
if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8')
if hasattr(sys.stderr, 'reconfigure'):
    sys.stderr.reconfigure(encoding='utf-8')

REV_ABILITIES = r"E:\Agent\TFTF\Server"
UPSTREAM_DATA = r"E:\Agent\TFTF-upstream\Server\data"
UPSTREAM_STAT_MODS = os.path.join(UPSTREAM_DATA, "stat_modifiers.json")

sys.path.insert(0, REV_ABILITIES)
import abilities.bots.arcee as m_arcee
import abilities.bots.motormaster as m_motormaster
import abilities.bots.ironhide as m_ironhide

with open(UPSTREAM_STAT_MODS, "r", encoding="utf-8") as f:
    data = json.load(f)

added = {}
bot_ids_map = {}

def call_bot_builder(mod):
    for name, fn in vars(mod).items():
        if not callable(fn) or getattr(fn, "__module__", "") != mod.__name__:
            continue
        sig = inspect.signature(fn)
        req = [p for p in sig.parameters.values() if p.default is inspect.Parameter.empty]
        if len(req) == 0:
            res = fn()
            if isinstance(res, tuple) and len(res) >= 2 and isinstance(res[0], dict):
                return res[0], res[1]
    return {}, {}

for label, mod in [("arcee", m_arcee), ("motormaster", m_motormaster), ("ironhide", m_ironhide)]:
    mods, appears = call_bot_builder(mod)
    ids = []
    for k, v in mods.items():
        if label == "ironhide" and "ironhide_gs" in k:
            continue
        data[k] = v
        added[k] = label
        ids.append(k)
    bot_ids_map[label] = ids
    print(f"[EXPORT] {label}: {len(ids)} stat modifiers, {len(appears)} appears")

if "gp_evade_callout" not in data:
    data["gp_evade_callout"] = {
        "id": "gp_evade_callout", "t": "evade_callout", "tm": "", "tr": [], "uit": [],
        "pri": 0, "trm": 0.0, "trs": "", "trr": "none", "c": 1.0, "m": 1.0, "d": 1.0,
        "s": "none", "ta": "self", "mt": "buff", "v": "", "ms": "", "st": 1, "g": "",
        "gc": 0.0, "gcv": "", "rcv": "", "ti": 0, "a": ["规避"], "au": [], "rh": 0.0, "ra": 0.0
    }
    added["gp_evade_callout"] = "common"

with open(UPSTREAM_STAT_MODS, "w", encoding="utf-8") as f:
    f.write("{\n")
    items = list(data.items())
    for i, (k, v) in enumerate(items):
        comma = "," if i < len(items) - 1 else ""
        f.write(f'{json.dumps(k, ensure_ascii=False)}:{json.dumps(v, ensure_ascii=False, separators=(",", ":"))}{comma}\n')
    f.write("}\n")

print(f"\nTotal stat_modifiers.json entries: {len(data)} (exported {len(added)} canary entries)")
for label, ids in bot_ids_map.items():
    print(f"  {label}: {ids}")

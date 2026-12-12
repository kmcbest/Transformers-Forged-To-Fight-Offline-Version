# -*- coding: utf-8 -*-
"""Export exact per-bot 5-star max stats (HP, ATK, PI, crit_chance, crit_damage)
from E:\\Agent\\TFTF\\Server\\gamedata.py + tftf_database.db into
E:\\Agent\\TFTF-upstream\\Server\\data\\bot_stats.json, AND export canary
stat_mod_appears into E:\\Agent\\TFTF-upstream\\Server\\data\\stat_mod_appears.json.
"""
import sys, os, json, inspect
if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8')
if hasattr(sys.stderr, 'reconfigure'):
    sys.stderr.reconfigure(encoding='utf-8')

REV_SRV = r"E:\Agent\TFTF\Server"
UP_DATA = r"E:\Agent\TFTF-upstream\Server\data"
sys.path.insert(0, REV_SRV)

import gamedata as rev_gd

# 1. Export exact per-bot 5-star max stats (rank=6, level=60, sig_lvl=100, flvl=100)
bot_stats = {}
for bid, (faction, klass, star) in rev_gd.ROSTER.items():
    hp, atk = rev_gd.base_stats(bid, rank=6, level=60)
    pi, r_hp, r_atk, r_hp_b, r_atk_b = rev_gd.calculate_hero_rating(hp, atk, sig_lvl=100)
    cls_st = rev_gd._CLASS_STATS.get(klass, {"crit_chance": 0.16, "crit_damage": 1.50})
    cc = cls_st["crit_chance"]
    cd = cls_st["crit_damage"]
    if bid in rev_gd._BASE_STATS_OVERRIDE:
        cc = rev_gd._BASE_STATS_OVERRIDE[bid].get("crit_chance", cc)
        cd = rev_gd._BASE_STATS_OVERRIDE[bid].get("crit_damage", cd)
    bot_stats[bid] = {
        "hp": int(hp),
        "atk": int(atk),
        "pi": int(pi),
        "r_hp": int(r_hp),
        "r_atk": int(r_atk),
        "cc": round(float(cc), 4),
        "cd": round(float(cd), 4),
    }

out_stats = os.path.join(UP_DATA, "bot_stats.json")
with open(out_stats, "w", encoding="utf-8") as f:
    f.write("{\n")
    items = list(bot_stats.items())
    for i, (k, v) in enumerate(items):
        comma = "," if i < len(items) - 1 else ""
        f.write(f'{json.dumps(k, ensure_ascii=False)}:{json.dumps(v, ensure_ascii=False, separators=(",", ":"))}{comma}\n')
    f.write("}\n")

print(f"[BOT_STATS] Exported {len(bot_stats)} bots to {out_stats}")
for sample in ("optimusprime_cin_tf", "arcee_gs_deluxe2014", "motormaster_gs_voyager2015", "ironhide_cin_rotf"):
    print(f"  {sample}: {bot_stats.get(sample)}")

# 2. Export canary stat_mod_appears into Server/data/stat_mod_appears.json
import abilities.bots.arcee as m_arcee
import abilities.bots.motormaster as m_motormaster
import abilities.bots.ironhide as m_ironhide

appr_path = os.path.join(UP_DATA, "stat_mod_appears.json")
with open(appr_path, "r", encoding="utf-8") as f:
    appr_data = json.load(f)

def get_appears(mod):
    for name, fn in vars(mod).items():
        if not callable(fn) or getattr(fn, "__module__", "") != mod.__name__:
            continue
        sig = inspect.signature(fn)
        req = [p for p in sig.parameters.values() if p.default is inspect.Parameter.empty]
        if len(req) == 0:
            res = fn()
            if isinstance(res, tuple) and len(res) >= 2 and isinstance(res[1], dict):
                return res[1]
    return {}

added_appr = 0
for label, mod in [("arcee", m_arcee), ("motormaster", m_motormaster), ("ironhide", m_ironhide)]:
    ap = get_appears(mod)
    for k, v in ap.items():
        if label == "ironhide" and "ironhide_gs" in k:
            continue
        appr_data[k] = v
        added_appr += 1

# Add gp_evade_callout appearance
if "appr_gp_evade_callout" not in appr_data:
    appr_data["appr_gp_evade_callout"] = {
        "id": "appr_gp_evade_callout", "a": "规避", "s": "规避", "l": "规避",
        "ss": "规避", "t": "", "f": "", "st": "规避", "ps": "规避", "pl": "规避",
        "tc": "#55FF55", "gt": "#55FF55", "gb": "#22AA22"
    }
    added_appr += 1

with open(appr_path, "w", encoding="utf-8") as f:
    f.write("{\n")
    items = list(appr_data.items())
    for i, (k, v) in enumerate(items):
        comma = "," if i < len(items) - 1 else ""
        f.write(f'{json.dumps(k, ensure_ascii=False)}:{json.dumps(v, ensure_ascii=False, separators=(",", ":"))}{comma}\n')
    f.write("}\n")

print(f"[APPEARS] Total stat_mod_appears.json entries: {len(appr_data)} (+{added_appr} canary entries)")

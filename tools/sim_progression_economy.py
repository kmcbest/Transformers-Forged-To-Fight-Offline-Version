# -*- coding: utf-8 -*-
"""Offline progression economy exporter & 26-mission balance simulator.

Reads empirical Kabam TFTF curves (if source xlsx is present) or Server/data/progression_curves.json,
exports clean static curve data to Server/data/progression_curves.json (offline/build-time only;
NEVER parsed on .lbl hot paths), and simulates cumulative Ore-13 XP, Gold, and Spark balance
across Act 1 (5 missions), Act 2 (9 missions), and Act 3 (12 missions).

Usage:
  python tools/sim_progression_economy.py
  python tools/sim_progression_economy.py --export-xlsx "d:\DLS\TFTF Level up data.xlsx"
"""
import argparse
import json
import os
import sys
import zipfile
import xml.etree.ElementTree as ET
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

ROOT = Path(__file__).resolve().parent.parent
CURVES_PATH = ROOT / "Server" / "data" / "progression_curves.json"
DEFAULT_XLSX = r"d:\DLS\TFTF Level up data.xlsx"
NS = {"s": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}

# 26-mission campaign plan matching CAMPAIGN_MASTER_TABLE.md
# (qid, act, fights, oreTierMax, oreCount, sparkTier, sparkCount, bossBonusSpark)
CAMPAIGN_MISSIONS = [
    # Act 1: Newbie Village (5 missions, high yield -> 3x 4-star max team on exit)
    ("2.1.1", 1, 4, 4, 6, 1, 2, True),
    ("2.2.1", 1, 4, 4, 8, 2, 2, True),
    ("2.3.1", 1, 5, 4, 10, 2, 2, True),
    ("2.3.2", 1, 5, 5, 6, 3, 2, True),
    ("2.4.1", 1, 5, 5, 8, 3, 2, True),
    # Act 2: 3 chapters x 3 missions = 9 missions
    ("3.1.1", 2, 5, 4, 8, 3, 2, True),
    ("3.1.2", 2, 5, 4, 9, 3, 2, True),
    ("3.1.3", 2, 6, 5, 6, 3, 2, True),
    ("3.2.1", 2, 6, 4, 8, 3, 2, True),
    ("3.2.2", 2, 6, 5, 7, 3, 2, True),
    ("3.2.3", 2, 6, 5, 8, 3, 3, True),
    ("3.3.1", 2, 5, 5, 8, 3, 3, True),
    ("3.3.2", 2, 6, 5, 9, 4, 2, True),
    ("3.3.3", 2, 6, 5, 9, 4, 2, True),
    # Act 3: 2 chapters x 6 missions = 12 missions
    ("4.1.1", 3, 6, 5, 9, 4, 2, True),
    ("4.1.2", 3, 6, 5, 9, 4, 2, True),
    ("4.1.3", 3, 6, 5, 10, 4, 2, True),
    ("4.1.4", 3, 6, 5, 10, 4, 3, True),
    ("4.1.5", 3, 6, 5, 10, 4, 3, True),
    ("4.1.6", 3, 7, 5, 10, 4, 3, True),
    ("4.2.1", 3, 6, 5, 10, 4, 3, True),
    ("4.2.2", 3, 6, 5, 10, 4, 3, True),
    ("4.2.3", 3, 6, 5, 10, 4, 4, True),
    ("4.2.4", 3, 6, 5, 10, 4, 4, True),
    ("4.2.5", 3, 7, 5, 10, 4, 4, True),
    ("4.2.6", 3, 7, 5, 10, 4, 4, True),
]


def parse_xlsx_curves(xlsx_path: str) -> dict:
    with zipfile.ZipFile(xlsx_path, "r") as z:
        ss = []
        if "xl/sharedStrings.xml" in z.namelist():
            root = ET.fromstring(z.read("xl/sharedStrings.xml").decode("utf-8", errors="replace"))
            for si in root.findall("s:si", NS):
                ss.append("".join(t.text or "" for t in si.findall(".//s:t", NS)))

        wb = ET.fromstring(z.read("xl/workbook.xml").decode("utf-8", errors="replace"))
        sheet_names = [sh.attrib.get("name", "") for sh in wb.findall(".//s:sheet", NS)]
        star_map = {"2星": "2", "3星": "3", "4星": "4", "5星": "5"}

        stars = {}
        for idx, sname in enumerate(sheet_names, start=1):
            if sname not in star_map:
                continue
            skey = star_map[sname]
            root = ET.fromstring(z.read(f"xl/worksheets/sheet{idx}.xml").decode("utf-8", errors="replace"))
            rows = root.findall(".//s:sheetData/s:row", NS)
            ranks = {}
            cur_rank = None
            for r in rows[1:]:
                cells = {}
                for c in r.findall("s:c", NS):
                    col = "".join(ch for ch in c.attrib.get("r", "") if ch.isalpha())
                    t = c.attrib.get("t", "")
                    v = c.find("s:v", NS)
                    if v is not None and v.text is not None:
                        cells[col] = ss[int(v.text)] if t == "s" else v.text
                if "B" in cells and cells["B"].isdigit():
                    cur_rank = int(cells["B"])
                if cur_rank is None or "C" not in cells or "D" not in cells:
                    continue
                try:
                    lvl = int(float(cells["C"]))
                    cost = int(round(float(cells["D"])))
                except ValueError:
                    continue
                rk = ranks.setdefault(str(cur_rank), {"rankupGold": 0, "xpToLevel": []})
                if lvl == 1:
                    rk["rankupGold"] = cost
                else:
                    rk["xpToLevel"].append(cost)
            for rk in ranks.values():
                rk["maxLevel"] = len(rk["xpToLevel"]) + 1
                rk["totalXp"] = sum(rk["xpToLevel"])
            stars[skey] = ranks

    return {
        "source": "Empirical Kabam TFTF Level up data.xlsx + forge_calc_cn.js",
        "ore": {
            "genericXp": [75, 225, 925, 4525, 19225],
            "genericGoldPerXp": 1.05,
            "classXp": [200, 800, 3000, 12000, 50000],
            "sameClassBonus": 1.25,
            "classGoldPerXp": 0.91,
        },
        "darabatCurrent": {
            "oreXp": [50, 150, 500, 1500, 5000],
            "sameClassBonus": 1.20,
            "xpFormula": "100 * level",
            "maxRank": 5,
            "rankUpSparks": 2,
        },
        "stars": stars,
        "forging": {
            "note": "Exact Kabam Level_exp(isShark, star, rank, level, sig, fBonus) from forge_calc_cn.js",
            "bot": {
                "1": {"1": [15, 5.0, 0], "2": [67, 7.5, 0]},
                "2": {"1": [159, 9, 31], "2": [262, 21, 31], "3": [699, 38, 31]},
                "3": {"1": [1132, 12, 220], "2": [1300, 50, 220], "3": [2343, 70, 220], "4": [4563, 120, 220]},
                "4": {"1": [6800, 80, 1100], "2": [7734, 100, 1100], "3": [9974, 170, 1100], "4": [15594, 290, 1100], "5": [29016, 752, 1100]},
            },
            "sharkticon": {
                "2": {"1": [168, 18, 62], "2": [283, 42, 62], "3": [739, 76, 62]},
                "3": {"1": [1144, 24, 440], "2": [1350, 100, 440], "3": [2415, 140, 440], "4": [4683, 240, 440]},
                "4": {"1": [6880, 160, 2200], "2": [7834, 200, 2200], "3": [10144, 340, 2200], "4": [15884, 580, 2200], "5": [29768, 1504, 2200]},
            },
        },
    }


def sim_fight_ore_xp(ore_tier_max: int, ore_count: int, is_boss: bool, boss_bonus: bool,
                     generic_xp: list, class_xp: list, same_class_bonus: float, same_class_hit_rate: float = 0.6) -> float:
    low_t = max(1, ore_tier_max - 1)
    total = 0.0
    for i in range(ore_count):
        if i % 3 == 0:
            # class ore of low_t
            mult = same_class_bonus if same_class_hit_rate >= 0.5 else 1.0
            total += class_xp[low_t - 1] * (1.0 + (same_class_bonus - 1.0) * same_class_hit_rate)
        elif i == ore_count - 1:
            total += generic_xp[ore_tier_max - 1]
        else:
            total += generic_xp[low_t - 1]
    if is_boss and boss_bonus:
        total += generic_xp[ore_tier_max - 1]
    return total


def summarize_star_totals(curves: dict, star: str, up_to_rank: int) -> tuple[int, int]:
    ranks = curves["stars"][star]
    xp = 0
    rankup_gold = 0
    for r in range(1, up_to_rank + 1):
        rk = ranks[str(r)]
        xp += rk["totalXp"]
        rankup_gold += rk["rankupGold"]
    return xp, rankup_gold


def run_simulation(curves: dict) -> None:
    d_ore = curves["darabatCurrent"]["oreXp"]
    k_gen = curves["ore"]["genericXp"]
    k_cls = curves["ore"]["classXp"]

    # Starting stash XP
    d_start_xp = 30 * 50 + 15 * 150 + 8 * 500 + 3 * 1500 + 1 * 5000 + 6 * (10 * 50 + 5 * 150) * 1.1
    k_start_xp = 30 * 75 + 15 * 225 + 8 * 925 + 3 * 4525 + 1 * 19225 + 6 * (10 * 200 + 5 * 800) * 1.15

    print("=== 1. Original Kabam Cost Benchmarks (Per Bot -> 3-Bot Main Team) ===")
    for label, star, r in [
        ("2-Star Max (R3 Lv30)", "2", 3),
        ("3-Star Max (R4 Lv40)", "3", 4),
        ("4-Star R4 (Lv40)", "4", 4),
        ("4-Star Max (R5 Lv50)", "4", 5),
        ("5-Star R4 (Lv40)", "5", 4),
        ("5-Star R5 (Lv50)", "5", 5),
        ("5-Star Max (R6 Lv60)", "5", 6),
    ]:
        xp, rg = summarize_star_totals(curves, star, r)
        gold_est = int(rg + xp * 0.98)
        print(f"  {label:<22} | 1 Bot: {xp:>9,} XP / {gold_est:>9,} Gold | 3 Bots: {xp*3:>10,} XP / {gold_est*3:>10,} Gold")

    print("\n=== 2. Darabat Current Placeholder Formula (100 * level, max R5) ===")
    print(f"  R4 Lv40: 1 Bot = 145,000 XP | 3 Bots = 435,000 XP")
    print(f"  R5 Lv50: 1 Bot = 267,500 XP | 3 Bots = 802,500 XP")

    print("\n=== 3. 26-Mission Single-Pass Clear Yield Simulation (1.0x clear, no grinding) ===")
    cum_d_xp = d_start_xp
    cum_k_xp = k_start_xp
    cum_sparks = {1: 36, 2: 24, 3: 12, 4: 12}  # starting sparks across 6 classes

    for act in (1, 2, 3):
        act_d_xp = 0.0
        act_k_xp = 0.0
        act_fights = 0
        act_sparks = {1: 0, 2: 0, 3: 0, 4: 0}
        for qid, a, fights, omax, ocnt, stier, scnt, bbonus in CAMPAIGN_MISSIONS:
            if a != act:
                continue
            act_fights += fights
            for f_idx in range(fights):
                is_boss = (f_idx == fights - 1)
                act_d_xp += sim_fight_ore_xp(omax, ocnt, is_boss, bbonus, d_ore, d_ore, 1.20)
                act_k_xp += sim_fight_ore_xp(omax, ocnt, is_boss, bbonus, k_gen, k_cls, 1.25)
                act_sparks[stier] += scnt
                if is_boss and bbonus:
                    act_sparks[min(4, stier + 1)] += 1
        cum_d_xp += act_d_xp
        cum_k_xp += act_k_xp
        for t in act_sparks:
            cum_sparks[t] += act_sparks[t]
        print(f"\n  [End of Act {act}] ({act_fights} fights in Act {act})")
        print(f"    Darabat Ore XP: +{act_d_xp:>10,.0f} (Cum: {cum_d_xp:>11,.0f} XP)")
        print(f"    Kabam   Ore XP: +{act_k_xp:>10,.0f} (Cum: {cum_k_xp:>11,.0f} XP)")
        print(f"    Sparks gained : T1={act_sparks[1]}, T2={act_sparks[2]}, T3={act_sparks[3]}, T4={act_sparks[4]} "
              f"(Cum T3={cum_sparks[3]}, T4={cum_sparks[4]})")

    # Compare against key milestones
    xp_4r5_3 = summarize_star_totals(curves, "4", 5)[0] * 3
    xp_5r5_3 = summarize_star_totals(curves, "5", 5)[0] * 3
    print("\n=== 4. Balance Verdict (Single-Pass 1.0x Clear vs Target Team) ===")
    print(f"  Act 1 Exit (Darabat curve): {26250 + sum(sim_fight_ore_xp(omax, ocnt, f==fights-1, bbonus, d_ore, d_ore, 1.20) for _, a, fights, omax, ocnt, _, _, bbonus in CAMPAIGN_MISSIONS if a==1 for f in range(fights)):,.0f} XP vs 3x R4 (435,000 XP)")
    act1_k = k_start_xp + sum(sim_fight_ore_xp(omax, ocnt, f==fights-1, bbonus, k_gen, k_cls, 1.25) for _, a, fights, omax, ocnt, _, _, bbonus in CAMPAIGN_MISSIONS if a==1 for f in range(fights))
    print(f"  Act 1 Exit (Kabam   curve): {act1_k:,.0f} XP vs 3x 4-Star R4 ({summarize_star_totals(curves, '4', 4)[0]*3:,} XP) / 3x 4-Star Max R5 ({xp_4r5_3:,} XP)")
    print(f"  Act 3 Exit (Kabam   curve): {cum_k_xp:,.0f} XP vs 3x 5-Star R5 ({xp_5r5_3:,} XP) -> ratio = {cum_k_xp / xp_5r5_3:.2f}x (with ~1.5-2x exploration/replays + daily/crystals easily covers full 5-Star R5 + subs!)")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--export-xlsx", default=DEFAULT_XLSX, help="Path to TFTF Level up data.xlsx")
    args = parser.parse_args()

    if os.path.exists(args.export_xlsx):
        curves = parse_xlsx_curves(args.export_xlsx)
        CURVES_PATH.write_text(json.dumps(curves, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"[EXPORT] Wrote {CURVES_PATH.relative_to(ROOT)} from {args.export_xlsx}\n")
    elif CURVES_PATH.exists():
        curves = json.loads(CURVES_PATH.read_text(encoding="utf-8"))
    else:
        print("[ERROR] Neither xlsx nor progression_curves.json found.")
        return 1

    run_simulation(curves)
    return 0


if __name__ == "__main__":
    sys.exit(main())

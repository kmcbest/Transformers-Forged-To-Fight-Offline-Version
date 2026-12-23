#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Generate balanced 59-quest Progression economy into Server/data/custom_stories_index.json
and sync preview completionRewards into GET__quests_quest-list{.mono310}.json.

Design target (WITHOUT modifying upgrade_curves.json or forge_tables.json):
- Starting spark_generic_t1 bumped from 6 -> 18 (covers starter 3x1★ + 3x2★)
- Clearing all 59 missions (first clear + 100% exploration) cleanly funds:
  * 3 bots of DIFFERENT classes -> 4★ R5 L50 (with modest spare sparks for bench)
  * Balanced class sparks across ALL 6 classes (never starves any trio choice)
  * Act 3 finale (4.6.6) drops EXACTLY 1× crystal_5star_bot
  * Total crystal_4star_bot kept at <= 18 (matches user expectation: <20 4★ dupes!)
  * Difficulty-scaled repair_kit, team_repair_kit, and revive_kit drops
"""
import sys
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import json
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
INDEX_PATH = ROOT / "Server" / "data" / "custom_stories_index.json"
RESP_DIR = ROOT / "Server" / "responses"

CLASSES = ["brawler", "tactician", "scout", "demolitions", "warrior", "tech"]

def build_quest_reward(qid: str, idx: int) -> dict:
    is_a1 = qid.startswith("2.")
    is_a2 = qid.startswith("3.")
    is_a3 = qid.startswith("4.")
    _, ch_s, m_s = qid.split(".")
    ch_n, m_n = int(ch_s), int(m_s)
    is_ch_end = (qid == "2.4.1") or (is_a2 and m_n == 3) or (is_a3 and m_n == 6)

    # Ore / XP / Spark base tier
    if is_a1:
        xp_win = 140 + ch_n * 35
        ore_t, ore_c = (2 if ch_n <= 2 else 3), 4 + ch_n
        spk_t, spk_c = 1, 1
        repair, team_repair, revive = 1, 0, 0
    elif is_a2:
        xp_win = 220 + ch_n * 45 + m_n * 15
        ore_t = 3 if ch_n <= 2 else 4
        ore_c = 4 + min(3, ch_n)
        spk_t = 1 if ch_n == 1 else (2 if ch_n <= 4 else 3)
        spk_c = 1
        repair = 2 if ch_n <= 3 else 3
        team_repair = 0 if ch_n <= 3 else 1
        revive = 1 if is_ch_end else 0
    else:
        xp_win = 420 + ch_n * 80 + m_n * 25
        ore_t = 4 if ch_n <= 3 else 5
        ore_c = 6 if ore_t == 4 else 4
        spk_t = 2 if ch_n == 1 else (3 if ch_n <= 4 else 4)
        spk_c = 1
        repair = 3 if ch_n <= 3 else 4
        team_repair = 1 if ch_n <= 2 else 2
        revive = 1 if ch_n <= 3 else 2

    cls_p = CLASSES[idx % 6]
    cls_s = CLASSES[(idx + 3) % 6]
    first_items = defaultdict(int)
    mastery_items = defaultdict(int)

    # --- Spark bundles (tuned tightly for 3× 4★ R5 L50 across ANY 3 classes!) ---
    if is_a1:
        first_items["spark_generic_t1"] += 2
        mastery_items["spark_generic_t1"] += 1
        first_items[f"spark_{cls_p}_t1"] += 1
        if qid == "2.4.1":
            first_items["spark_generic_t2"] += 2
            first_items["spark_alpha_t1"] += 1
    elif is_a2:
        if ch_n == 1:
            first_items["spark_generic_t1"] += 1
            first_items["spark_generic_t2"] += 1
            mastery_items["spark_generic_t2"] += 1
        elif ch_n == 2:
            first_items["spark_generic_t2"] += 1
            mastery_items["spark_generic_t2"] += 1
        elif ch_n <= 4:
            first_items["spark_generic_t2"] += 1
            if is_ch_end:
                mastery_items["spark_generic_t3"] += 1
        else:
            first_items["spark_generic_t3"] += 1
            if is_ch_end:
                mastery_items["spark_generic_t3"] += 1
        c_t = 1 if ch_n <= 2 else 2
        first_items[f"spark_{cls_p}_t{c_t}"] += 1
        mastery_items[f"spark_{cls_s}_t{c_t}"] += 1
        if ch_n >= 2 and is_ch_end:
            first_items["spark_alpha_t1"] += 1
            if ch_n >= 4:
                mastery_items["spark_alpha_t1"] += 1
    else:
        # Act 3: 36 quests — feed B2, B3, C2, C3, A1, A2 smoothly (+ preview B4/C4/A3 in Ch5-6)
        if ch_n == 1:
            first_items["spark_generic_t2"] += 1
            if m_n % 2 == 0:
                mastery_items["spark_generic_t2"] += 1
        elif ch_n <= 3:
            if m_n % 2 == 1:
                first_items["spark_generic_t2"] += 1
            else:
                first_items["spark_generic_t3"] += 1
            if is_ch_end:
                mastery_items["spark_generic_t3"] += 2
        elif ch_n == 4:
            if m_n % 2 == 0:
                first_items["spark_generic_t3"] += 1
            if is_ch_end:
                first_items["spark_generic_t4"] += 1
                mastery_items["spark_generic_t3"] += 1
        else:
            if is_ch_end:
                first_items["spark_generic_t4"] += 2
                mastery_items["spark_generic_t4"] += 1
            elif m_n == 3:
                first_items["spark_generic_t3"] += 1
                first_items["spark_generic_t4"] += 1

        c_t = 2 if ch_n <= 4 else 3
        first_items[f"spark_{cls_p}_t{c_t}"] += 1
        if ch_n <= 4:
            mastery_items[f"spark_{cls_s}_t2"] += 1
        else:
            mastery_items[f"spark_{cls_s}_t3"] += 1
        if is_ch_end:
            for c in CLASSES:
                mastery_items[f"spark_{c}_t{c_t}"] += 1
        # Alpha sparks: target ~22 A1, ~12 A2, ~2 A3 total
        if ch_n <= 3:
            if m_n in (2, 4, 6):
                first_items["spark_alpha_t1"] += 1
            if is_ch_end:
                mastery_items["spark_alpha_t1"] += 2
        elif ch_n <= 5:
            if m_n in (2, 3, 6):
                first_items["spark_alpha_t2"] += 1
            if is_ch_end:
                mastery_items["spark_alpha_t2"] += 1
        else:
            if m_n in (2, 4, 6):
                first_items["spark_alpha_t2"] += 1
            if m_n in (3, 6):
                mastery_items["spark_alpha_t3"] += 1

    # --- Milestone crystals (trimmed slightly since forge shards + programs generate bonus fragments!) ---
    first_crystals = {"crystal_premium_bot": 1}
    mastery_crystals = {}
    if qid == "2.4.1":
        first_crystals["crystal_3star_bot"] = 1
    elif is_a2 and is_ch_end:
        if ch_n in (2, 4, 6):
            first_crystals["crystal_3star_bot"] = 1
        if qid == "3.6.3":
            first_crystals["crystal_4star_bot"] = 1
            mastery_crystals["crystal_4star_bot"] = 1
    elif is_a3:
        if m_n == 3:
            first_crystals["crystal_3star_bot"] = 1
            if ch_n in (2, 4, 6):
                first_crystals["crystal_4star_bot"] = 1
        if is_ch_end:
            first_crystals["crystal_3star_bot"] = 2
            if ch_n in (1, 3, 5):
                first_crystals["crystal_4star_bot"] = 1
                mastery_crystals["crystal_4star_bot"] = 1
            else:
                mastery_crystals["crystal_4star_bot"] = 1
        if qid == "4.6.6":
            first_crystals["crystal_4star_bot"] = 1
            first_crystals["crystal_5star_bot"] = 1  # Exactly 1× 5★ crystal at Act 3 finale!

    # --- Generic Awakening & Signature Upgrade Programs (simplified universal type!) ---
    first_programs = {}
    mastery_programs = {}
    if is_a2:
        if ch_n in (3, 4, 5, 6) and is_ch_end:
            first_programs["generic_awaken_3s"] = 1
        if ch_n >= 3:
            first_programs["generic_sig_3s"] = 2 if is_ch_end else 1
    elif is_a3:
        if ch_n in (2, 4, 6) and is_ch_end:
            first_programs["generic_awaken_4s"] = 1
        if ch_n <= 3:
            first_programs["generic_sig_3s"] = 2 if is_ch_end else 1
            if m_n == 3:
                mastery_programs["generic_sig_3s"] = 4
        if ch_n >= 2:
            first_programs["generic_sig_4s"] = 2 if is_ch_end else 1
            if m_n == 3:
                mastery_programs["generic_sig_4s"] = 5

    return {
        "xpWin": xp_win,
        "xpLoss": max(40, xp_win // 3),
        "xpBoss": int(xp_win * 1.6),
        "oreTierMax": ore_t,
        "oreCount": ore_c,
        "sparkTier": spk_t,
        "sparkCount": spk_c,
        "bossBonusSpark": True,
        "repairCount": repair,
        "teamRepairCount": team_repair,
        "reviveCount": revive,
        "firstSparks": dict(sorted(first_items.items())),
        "masterySparks": dict(sorted(mastery_items.items())),
        "firstCrystals": first_crystals,
        "masteryCrystals": mastery_crystals,
        "firstPrograms": first_programs,
        "masteryPrograms": mastery_programs,
    }

def main() -> None:
    idx = json.loads(INDEX_PATH.read_text(encoding="utf-8"))
    order = idx["progressionOrder"]
    rewards = {}
    tot_b = defaultdict(int)
    tot_c = defaultdict(int)
    tot_a = defaultdict(int)
    tot_cry = defaultdict(int)
    tot_kit = defaultdict(int)
    tot_prg = defaultdict(int)

    for i, qid in enumerate(order):
        r = build_quest_reward(qid, i)
        rewards[qid] = r
        for d in (r["firstSparks"], r["masterySparks"]):
            for k, v in d.items():
                if k.startswith("spark_generic_"):
                    tot_b[k] += v
                elif k.startswith("spark_alpha_"):
                    tot_a[k] += v
                else:
                    tot_c[k] += v
        for d in (r["firstCrystals"], r["masteryCrystals"]):
            for k, v in d.items():
                tot_cry[k] += v
        for d in (r["firstPrograms"], r["masteryPrograms"]):
            for k, v in d.items():
                tot_prg[k] += v
        tot_kit["repair_kit"] += r["repairCount"]
        tot_kit["team_repair_kit"] += r["teamRepairCount"]
        tot_kit["revive_kit"] += r["reviveCount"]

    idx["questRewards"] = rewards
    INDEX_PATH.write_text(json.dumps(idx, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    # Sync preview completionRewards into quest-list{.mono310}.json
    for fname in ("GET__quests_quest-list.json", "GET__quests_quest-list.mono310.json"):
        p = RESP_DIR / fname
        if not p.exists():
            continue
        doc = json.loads(p.read_text(encoding="utf-8"))
        for s in doc.get("result") or []:
            if not isinstance(s, dict):
                continue
            for q in s.get("availableQuests") or []:
                qid = q.get("id")
                if qid not in rewards:
                    continue
                r = rewards[qid]
                first_red = [{"t": "hevl", "n": k, "q": v} for k, v in r["firstSparks"].items()]
                for k, v in r["firstCrystals"].items():
                    first_red.append({"t": "gs", "n": k, "q": v})
                mast_red = [{"t": "hevl", "n": k, "q": v} for k, v in r["masterySparks"].items()]
                for k, v in r["masteryCrystals"].items():
                    mast_red.append({"t": "gs", "n": k, "q": v})
                cr = q.get("completionRewards") or {}
                cr["firstXP"] = r["xpBoss"]
                cr["masteryXP"] = int(r["xpBoss"] * 1.5)
                cr["_firstItemAwards"] = [{"redeems": first_red}] if first_red else []
                cr["_masteryItemAwards"] = [{"redeems": mast_red}] if mast_red else []
                q["completionRewards"] = cr
        p.write_text(json.dumps(doc, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")

    print(f"[OK] Wrote balanced 59-quest economy to {INDEX_PATH.name}")
    print("  Basic sparks (quest bundles):", dict(sorted(tot_b.items())))
    print("  Alpha sparks (quest bundles):", dict(sorted(tot_a.items())))
    print("  Class sparks per class (range):")
    for c in CLASSES:
        print(f"    {c:<12}: t1={tot_c[f'spark_{c}_t1']}, t2={tot_c[f'spark_{c}_t2']}, t3={tot_c[f'spark_{c}_t3']}, t4={tot_c[f'spark_{c}_t4']}")
    print("  Total crystals:", dict(sorted(tot_cry.items())))
    print("  Total programs:", dict(sorted(tot_prg.items())))
    print("  Total kits (first clear):", dict(sorted(tot_kit.items())))

if __name__ == "__main__":
    main()

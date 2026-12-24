#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Rebalance all 54 expanded Progression story quests (3.1.1-3.6.3, 4.1.1-4.6.6)
to a smooth difficulty curve targeting a 3-bot 4★ R5 L50 max-forge graduation team.
"""
import sys
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import json
import math
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
COMPILED_DIR = REPO / "Server" / "data" / "stories_compiled"
INDEX_PATH = REPO / "Server" / "data" / "custom_stories_index.json"
RESP_DIR = REPO / "Server" / "responses"

# (min_star, min_rank, min_lvl_base, min_flvl, min_sig, boss_star, boss_rank, boss_lvl, boss_flvl, boss_sig, boss_ai)
CURVE = {
    # Act 2 Chapter 1 (心智畸变)
    "3.1.1": (3, 1, 6,  0,  0,  3, 2, 16,  0,  0, "Hard"),
    "3.1.2": (3, 1, 8,  0,  0,  3, 2, 20,  0,  0, "Hard"),
    "3.1.3": (3, 2, 8,  0,  0,  3, 3, 14,  0,  5, "Hard"),
    # Act 2 Chapter 2 (金盘与霸王)
    "3.2.1": (3, 2, 10, 0,  0,  3, 3, 18,  0,  5, "Hard"),
    "3.2.2": (3, 2, 12, 0,  0,  3, 3, 24,  0, 10, "Hard"),
    "3.2.3": (3, 2, 15, 0,  0,  3, 3, 30,  5, 10, "Hard"),
    # Act 2 Chapter 3 (霸天虎铁幕)
    "3.3.1": (3, 3, 10, 0,  5,  3, 4, 18,  5, 10, "Hard"),
    "3.3.2": (3, 3, 14, 0,  5,  3, 4, 26, 10, 15, "Hard"),
    "3.3.3": (3, 3, 18, 5, 10,  3, 4, 34, 10, 15, "Harder"),
    # Act 2 Chapter 4 (空间门封锁线)
    "3.4.1": (3, 3, 22, 5, 10,  4, 2, 12, 10, 15, "Hard"),
    "3.4.2": (3, 4, 16, 10, 10, 4, 2, 16, 15, 20, "Hard"),
    "3.4.3": (3, 4, 20, 10, 15, 4, 2, 20, 15, 20, "Harder"),
    # Act 2 Chapter 5 (天空霸权·雨师军团)
    "3.5.1": (3, 4, 24, 10, 15, 4, 3, 14, 20, 20, "Harder"),
    "3.5.2": (3, 4, 28, 15, 15, 4, 3, 20, 20, 25, "Harder"),
    "3.5.3": (3, 4, 32, 15, 20, 4, 3, 26, 25, 25, "Harder"),
    # Act 2 Chapter 6 (深渊闸门·星海远征)
    "3.6.1": (4, 1, 8,  15, 20, 4, 3, 30, 30, 30, "Harder"),
    "3.6.2": (4, 2, 10, 20, 20, 4, 4, 18, 35, 35, "Harder"),
    "3.6.3": (4, 2, 14, 20, 25, 4, 4, 24, 40, 40, "Harder"),

    # Act 3 Chapter 1 (赛博坦裂隙)
    "4.1.1": (4, 2, 14, 20, 20, 4, 3, 28, 30, 30, "Harder"),
    "4.1.2": (4, 2, 16, 20, 20, 4, 4, 20, 30, 35, "Harder"),
    "4.1.3": (4, 3, 14, 25, 25, 4, 4, 24, 35, 35, "Harder"),
    "4.1.4": (4, 3, 16, 25, 25, 4, 4, 28, 35, 40, "Harder"),
    "4.1.5": (4, 3, 18, 30, 30, 4, 4, 32, 40, 40, "Harder"),
    "4.1.6": (4, 3, 20, 30, 30, 4, 4, 38, 45, 45, "Harder"),
    # Act 3 Chapter 2 (元祖觉醒·初醒投影)
    "4.2.1": (4, 3, 24, 30, 30, 4, 5, 22, 45, 45, "Harder"),
    "4.2.2": (4, 3, 26, 35, 30, 4, 5, 28, 50, 50, "Harder"),
    "4.2.3": (4, 4, 22, 35, 35, 4, 5, 34, 50, 55, "Harder"),
    "4.2.4": (4, 4, 26, 40, 35, 4, 5, 40, 55, 60, "Harder"),
    "4.2.5": (4, 4, 30, 40, 40, 4, 5, 45, 60, 65, "Harder"),
    "4.2.6": (4, 4, 34, 45, 45, 4, 5, 50, 75, 80, "Hardest"),  # 投影震天尊

    # Act 3 Chapter 3 (铁堡试炼·心智拷问) — smooth ramp into 4★ R4-R5
    "4.3.1": (4, 3, 28, 30, 30, 4, 5, 42, 60, 60, "Harder"),
    "4.3.2": (4, 4, 18, 35, 35, 4, 5, 46, 65, 65, "Harder"),
    "4.3.3": (4, 4, 22, 35, 35, 4, 5, 50, 70, 70, "Harder"),
    "4.3.4": (4, 4, 26, 40, 40, 5, 2, 16, 60, 60, "Harder"),
    "4.3.5": (4, 4, 30, 40, 40, 5, 2, 20, 65, 65, "Harder"),
    "4.3.6": (4, 4, 34, 45, 45, 5, 3, 20, 70, 70, "Hardest"),  # 暗天陨

    # Act 3 Chapter 4 (原始狂澜)
    "4.4.1": (4, 4, 32, 45, 45, 5, 3, 22, 70, 70, "Harder"),
    "4.4.2": (4, 4, 36, 50, 45, 5, 3, 26, 75, 75, "Harder"),
    "4.4.3": (4, 5, 26, 50, 50, 5, 3, 30, 80, 80, "Harder"),
    "4.4.4": (4, 5, 30, 55, 50, 5, 4, 24, 80, 80, "Harder"),
    "4.4.5": (4, 5, 34, 55, 55, 5, 4, 30, 85, 85, "Harder"),
    "4.4.6": (4, 5, 38, 60, 55, 5, 4, 36, 90, 90, "Hardest"),  # 电影威震天

    # Act 3 Chapter 5 (五面怪的清算)
    "4.5.1": (4, 5, 38, 60, 55, 5, 4, 38, 85, 85, "Harder"),
    "4.5.2": (4, 5, 42, 65, 60, 5, 4, 40, 90, 90, "Harder"),
    "4.5.3": (4, 5, 45, 70, 65, 5, 5, 30, 90, 90, "Hardest"),
    "4.5.4": (5, 2, 18, 65, 65, 5, 5, 36, 95, 95, "Hardest"),
    "4.5.5": (5, 2, 20, 70, 70, 5, 5, 42, 95, 95, "Hardest"),
    "4.5.6": (5, 3, 18, 70, 70, 5, 5, 48, 100, 100, "Hardest"),  # 惊破天

    # Act 3 Chapter 6 (元祖终局·堕落之火) — minions stay fair (~3.6k-4.6k avg), Megatronus finale stays 7,589 PI!
    "4.6.1": (5, 3, 20, 70, 70, 5, 5, 50, 100, 95, "Hardest"),
    "4.6.2": (5, 3, 22, 75, 70, 5, 6, 38, 95, 95, "Hardest"),
    "4.6.3": (5, 3, 24, 75, 75, 5, 6, 44, 100, 100, "Hardest"),
    "4.6.4": (5, 3, 26, 80, 75, 5, 6, 50, 100, 100, "Hardest"),
    "4.6.5": (5, 3, 28, 80, 80, 5, 6, 55, 100, 100, "Hardest"),
    "4.6.6": (5, 4, 24, 80, 80, 5, 6, 60, 100, 100, "Hardest"),  # 完全体震天尊 (~7,589 PI)
}

def base_bid(bid: str) -> str:
    for suf in ("_1s", "_2s", "_3s", "_4s", "_5s"):
        if bid.endswith(suf):
            return bid[:-len(suf)]
    return bid

def star_bid(bid: str, star: int) -> str:
    b = base_bid(bid)
    return b if star >= 5 else f"{b}_{star}s"

def est_pi(star: int, rank: int, level: int, flvl: int, sig: int, hp5: int = 45833, atk5: int = 3096) -> int:
    # Match server_go/internal/gamedata/gamedata.go StatAt + CalcRatingParts
    s_hp = {1: 0.0625, 2: 0.125, 3: 0.25, 4: 0.5, 5: 1.0}[star]
    s_atk = {1: 1/12, 2: 1/6, 3: 1/3, 4: 2/3, 5: 1.0}[star]
    ms = {1: 1.0, 2: 1.63, 3: 2.33, 4: 3.03, 5: 3.73, 6: 4.43}[rank]
    me = {1: 1.63, 2: 2.33, 3: 3.03, 4: 3.73, 5: 4.43, 6: 5.20}[rank]
    lmax = 10 * rank
    l = max(1, min(lmax, level))
    lmult = ms + ((l - 1) / (lmax - 1)) * (me - ms)
    if star == 5 and rank == 6 and level >= 60 and flvl == 100:
        hp, atk = hp5, atk5
    else:
        scale = lmult * (1.0 + 0.003 * flvl)
        hp = round(round(hp5 / 6.76) * s_hp * scale)
        atk = round(round(atk5 / 6.76) * s_atk * scale)
    base_hp = math.ceil(hp * 0.075)
    sig_bonus = 0.035 * math.log(sig) if sig > 0 else 0.0
    r_hp = base_hp + (math.ceil(base_hp * sig_bonus) if sig > 0 else 0)
    r_atk = atk + (math.ceil(atk * sig_bonus) if sig > 0 else 0)
    return r_hp + r_atk

def rebalance_compiled() -> None:
    total_enc = 0
    for qid, (ms, mr, ml, mfl, msig, bs, br, bl, bfl, bsig, bai) in CURVE.items():
        meta_p = COMPILED_DIR / f"{qid}.meta.json"
        board_p = COMPILED_DIR / f"{qid}.board.json"
        if not meta_p.exists() or not board_p.exists():
            print(f"[SKIP] {qid}: missing compiled file")
            continue
        meta = json.loads(meta_p.read_text(encoding="utf-8"))
        board = json.loads(board_p.read_text(encoding="utf-8"))
        enc_map = meta.get("encounters") or {}
        for idx, (coord, enc) in enumerate(enc_map.items()):
            is_final = bool(enc.get("final_boss"))
            st = bs if is_final else ms
            rk = br if is_final else mr
            lvl = bl if is_final else min(10 * rk, ml + (idx % 6))
            flvl = bfl if is_final else mfl
            sig = bsig if is_final else msig
            enc["enemyStar"] = st
            enc["enemyRank"] = rk
            enc["enemyLevel"] = lvl
            enc["enemyFlvl"] = flvl
            enc["enemySig"] = sig
            if is_final:
                enc["aiProfile"] = bai
            enc["key"] = base_bid(enc["key"])
            total_enc += 1

        grid = board.get("grid") or []
        for x, col in enumerate(grid):
            for y, tile in enumerate(col):
                if not isinstance(tile, dict):
                    continue
                ents = tile.get("entities")
                if not isinstance(ents, dict) or not ents:
                    continue
                enc = enc_map.get(f"{x},{y}")
                if enc is None:
                    continue
                st = int(enc["enemyStar"])
                rk = int(enc["enemyRank"])
                lvl = int(enc["enemyLevel"])
                flvl = int(enc["enemyFlvl"])
                sig = int(enc["enemySig"])
                ai = str(enc.get("aiProfile", "Hard"))
                new_ents = {}
                new_boss = None
                for k, ent in ents.items():
                    if not isinstance(ent, dict):
                        new_ents[k] = ent
                        continue
                    sb = star_bid(k, st)
                    ent["key"] = sb
                    ent["character"] = sb
                    ent["characters"] = [sb]
                    ent["rank"] = rk
                    ent["level"] = lvl
                    ent["flvl"] = flvl
                    ent["sig_lvl"] = sig
                    ent["aiString"] = ai
                    new_ents[sb] = ent
                    if new_boss is None:
                        new_boss = sb
                tile["entities"] = new_ents
                if new_boss:
                    tile["boss"] = new_boss

        meta_p.write_text(json.dumps(meta, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        board_p.write_text(json.dumps(board, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"[OK] Rebalanced {len(CURVE)} compiled missions ({total_enc} encounter tiles)")
    # Print key milestone Boss PIs
    for qid in ("3.1.1", "3.3.3", "3.6.3", "4.1.6", "4.2.6", "4.3.6", "4.4.6", "4.5.6", "4.6.6"):
        _, _, _, _, _, bs, br, bl, bfl, bsig, _ = CURVE[qid]
        print(f"  Boss PI milestone {qid}: {bs}★ R{br} L{bl} flvl={bfl} sig={bsig} -> ~{est_pi(bs, br, bl, bfl, bsig):,} PI")

def sync_quest_list_metadata() -> None:
    idx = json.loads(INDEX_PATH.read_text(encoding="utf-8"))
    order = idx["progressionOrder"]
    rewards = idx["questRewards"]
    ql_path = RESP_DIR / "GET__quests_quest-list.json"
    ql_doc = json.loads(ql_path.read_text(encoding="utf-8"))

    # Add recommendedPartyPI / recommendedMasteryPI / preview completionRewards
    classes = ["brawler", "tactician", "warrior", "scout", "tech", "demolitions"]
    for s in ql_doc.get("result") or []:
        if not isinstance(s, dict):
            continue
        for q in s.get("availableQuests") or []:
            qid = q.get("id")
            if isinstance(qid, str):
                meta_p = COMPILED_DIR / f"{qid}.meta.json"
                if meta_p.is_file():
                    meta_doc = json.loads(meta_p.read_text(encoding="utf-8"))
                    wc = int(meta_doc.get("walkableCount") or 0)
                    if wc > 0:
                        q["walkableCount"] = wc
                        q["visibleWalkableCount"] = wc
            if qid not in rewards:
                continue
            cfg = rewards[qid]
            oi = order.index(qid) if qid in order else 0
            if qid in CURVE:
                _, _, _, _, _, bs, br, bl, bfl, bsig, _ = CURVE[qid]
                boss_pi = est_pi(bs, br, bl, bfl, bsig)
                rec_pi = round(boss_pi * 1.35 / 50) * 50
            else:
                rec_pi = {"2.1.1": 350, "2.2.1": 650, "2.3.1": 1100, "2.3.2": 1500, "2.4.1": 2100}.get(qid, 1500)
            cls = classes[oi % len(classes)]
            ore_t = max(1, min(5, int(cfg.get("oreTierMax", 3))))
            ore_c = max(1, int(cfg.get("oreCount", 6)))
            spk_t = max(1, min(4, int(cfg.get("sparkTier", 2))))
            spk_c = max(1, int(cfg.get("sparkCount", 2)))
            xp_boss = int(cfg.get("xpBoss", 300))
            gold_first = 500 + oi * 150
            q["recommendedPartyPI"] = rec_pi
            q["recommendedMasteryPI"] = int(rec_pi * 1.25)
            q["completionRewards"] = {
                "firstXP": xp_boss,
                "firstGold": gold_first,
                "masteryXP": int(xp_boss * 1.5),
                "masteryGold": int(gold_first * 1.5),
                "_firstItemAwards": [{"redeems": [
                    {"t": "ebp", "n": f"ore_generic_t{ore_t}", "q": ore_c},
                    {"t": "ebp", "n": f"spark_{cls}_t{spk_t}", "q": spk_c},
                ]}],
                "_masteryItemAwards": [{"redeems": [
                    {"t": "ebp", "n": f"ore_{cls}_t{ore_t}", "q": ore_c},
                    {"t": "ebp", "n": f"spark_{cls}_t{min(4, spk_t + 1)}", "q": spk_c},
                ]}],
                "_potentialItemAwards": [{"redeems": [
                    {"t": "ebp", "n": f"ore_generic_t{max(1, ore_t - 1)}", "q": max(2, ore_c // 2)},
                    {"t": "ebp", "n": f"spark_{cls}_t{spk_t}", "q": 1},
                ]}],
            }

    serialized = json.dumps(ql_doc, ensure_ascii=False, separators=(",", ":"))
    ql_path.write_text(serialized, encoding="utf-8")
    mono_path = RESP_DIR / "GET__quests_quest-list.mono310.json"
    if mono_path.exists():
        mono_path.write_text(serialized, encoding="utf-8")
    print(f"[OK] Synced quest-list.json & quest-list.mono310.json ({len(order)} quests)")

def main() -> None:
    rebalance_compiled()
    sync_quest_list_metadata()

if __name__ == "__main__":
    main()

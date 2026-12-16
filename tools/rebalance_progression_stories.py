#!/usr/bin/env python3
"""Rebalance Progression Act 3-4 compiled story encounters (3.1.1-4.2.6) to a smooth
15-30h difficulty curve (3★ R2 -> 4★ R5 -> 5★ R4 finale, <= 2.5-3x player PI) and
update custom_stories_index.json (unlockAll=false + monotonic questRewards).
"""
import json
import sys
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

REPO = Path(__file__).resolve().parent.parent
COMPILED_DIR = REPO / "Server" / "data" / "stories_compiled"
INDEX_PATH = REPO / "Server" / "data" / "custom_stories_index.json"

# (minion_star, minion_rank, minion_lvl_base, boss_star, boss_rank, boss_lvl)
ACT34_CURVE = {
    "3.1.1": (3, 2, 6,  3, 3, 12),
    "3.1.2": (3, 2, 9,  3, 3, 15),
    "3.1.3": (3, 2, 12, 3, 3, 18),
    "3.2.1": (3, 3, 14, 4, 1, 8),
    "3.2.2": (3, 3, 17, 4, 1, 10),
    "3.2.3": (3, 3, 20, 4, 2, 8),
    "3.3.1": (4, 1, 8,  4, 2, 12),
    "3.3.2": (4, 2, 8,  4, 3, 12),
    "3.3.3": (4, 2, 12, 4, 3, 18),
    "4.1.1": (4, 3, 14, 4, 4, 22),
    "4.1.2": (4, 3, 18, 4, 4, 26),
    "4.1.3": (4, 3, 22, 4, 4, 30),
    "4.1.4": (4, 4, 18, 4, 4, 34),
    "4.1.5": (4, 4, 24, 4, 4, 38),
    "4.1.6": (4, 4, 28, 4, 5, 30),
    "4.2.1": (4, 5, 25, 5, 2, 18),
    "4.2.2": (4, 5, 32, 5, 2, 24),
    "4.2.3": (4, 5, 38, 5, 3, 22),
    "4.2.4": (5, 2, 18, 5, 3, 28),
    "4.2.5": (5, 2, 24, 5, 3, 34),
    "4.2.6": (5, 3, 32, 5, 4, 45),
}


def base_bid(bid: str) -> str:
    for suf in ("_1s", "_2s", "_3s", "_4s"):
        if bid.endswith(suf):
            return bid[: -len(suf)]
    return bid


def star_bid(bid: str, star: int) -> str:
    b = base_bid(bid)
    if star >= 5:
        return b
    return f"{b}_{star}s"


def rebalance_compiled() -> None:
    for qid, (ms, mr, ml, bs, br, bl) in ACT34_CURVE.items():
        meta_p = COMPILED_DIR / f"{qid}.meta.json"
        board_p = COMPILED_DIR / f"{qid}.board.json"
        if not meta_p.exists() or not board_p.exists():
            print(f"[SKIP] {qid}: missing meta or board")
            continue
        meta = json.loads(meta_p.read_text(encoding="utf-8"))
        board = json.loads(board_p.read_text(encoding="utf-8"))

        enc_map = meta.get("encounters") or {}
        for idx, (coord, enc) in enumerate(enc_map.items()):
            is_final = bool(enc.get("final_boss"))
            st = bs if is_final else ms
            rk = br if is_final else mr
            lvl = bl if is_final else min(10 * rk, ml + idx)
            enc["enemyStar"] = st
            enc["enemyRank"] = rk
            enc["enemyLevel"] = lvl
            enc["key"] = base_bid(enc["key"])

        grid = board.get("grid") or []
        for x, col in enumerate(grid):
            for y, tile in enumerate(col):
                if not isinstance(tile, dict):
                    continue
                ents = tile.get("entities")
                if not isinstance(ents, dict) or not ents:
                    continue
                coord = f"{x},{y}"
                enc = enc_map.get(coord)
                if enc is None:
                    continue
                st = int(enc["enemyStar"])
                rk = int(enc["enemyRank"])
                lvl = int(enc["enemyLevel"])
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
                    new_ents[sb] = ent
                    if new_boss is None:
                        new_boss = sb
                tile["entities"] = new_ents
                if new_boss:
                    tile["boss"] = new_boss

        meta_p.write_text(json.dumps(meta, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        board_p.write_text(json.dumps(board, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        print(f"[OK] {qid}: minion={ms}★ R{mr} L{ml}+, boss={bs}★ R{br} L{bl} ({len(enc_map)} encounters)")


def rebalance_index() -> None:
    idx = json.loads(INDEX_PATH.read_text(encoding="utf-8"))
    # Lock unplayed chapters by progress by default (set true or TFTF_DEBUG_UNLOCK_ALL_STORIES=1 for debug)
    idx["unlockAll"] = False

    rewards = {
        "2.1.1": {"xpWin": 120, "xpLoss": 40,  "xpBoss": 200, "oreTierMax": 2, "oreCount": 4, "sparkTier": 1, "sparkCount": 1, "bossBonusSpark": True},
        "2.2.1": {"xpWin": 160, "xpLoss": 55,  "xpBoss": 260, "oreTierMax": 2, "oreCount": 6, "sparkTier": 1, "sparkCount": 2, "bossBonusSpark": True, "milestoneCrystal": "premium_3"},
        "2.3.1": {"xpWin": 210, "xpLoss": 70,  "xpBoss": 340, "oreTierMax": 3, "oreCount": 5, "sparkTier": 2, "sparkCount": 1, "bossBonusSpark": True},
        "2.3.2": {"xpWin": 250, "xpLoss": 85,  "xpBoss": 400, "oreTierMax": 3, "oreCount": 6, "sparkTier": 2, "sparkCount": 2, "bossBonusSpark": True},
        "2.4.1": {"xpWin": 310, "xpLoss": 105, "xpBoss": 500, "oreTierMax": 3, "oreCount": 8, "sparkTier": 2, "sparkCount": 2, "bossBonusSpark": True, "milestoneCrystal": "4star_1"},
    }
    act34_order = list(ACT34_CURVE.keys())
    for i, qid in enumerate(act34_order):
        is_act4 = qid.startswith("4.")
        xp_win = 350 + i * 35
        ore_tier = 3 if qid.startswith("3.1.") else (4 if not is_act4 or qid.startswith("4.1.") else 5)
        ore_cnt = 6 + (i % 3) * 2
        spark_tier = 2 if qid.startswith("3.1.") else (3 if not qid.startswith("4.2.") else 4)
        spark_cnt = 2 if not is_act4 else (3 if qid.startswith("4.1.") else 4)
        entry = {
            "xpWin": xp_win,
            "xpLoss": xp_win // 3,
            "xpBoss": int(xp_win * 1.6),
            "oreTierMax": ore_tier,
            "oreCount": ore_cnt,
            "sparkTier": spark_tier,
            "sparkCount": spark_cnt,
            "bossBonusSpark": True,
        }
        if qid in ("3.1.3", "3.2.3", "3.3.3"):
            entry["milestoneCrystal"] = "4star_1"
        elif qid in ("4.1.6", "4.2.3", "4.2.6"):
            entry["milestoneCrystal"] = "5star_1"
        rewards[qid] = entry

    idx["questRewards"] = rewards
    INDEX_PATH.write_text(json.dumps(idx, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"[OK] updated {INDEX_PATH.name}: unlockAll=False, {len(rewards)} questRewards")
    patch_quest_lists(rewards)


def build_completion_rewards_obj(qid: str, cfg: dict, order_idx: int) -> tuple:
    classes = ["brawler", "tactician", "warrior", "scout", "tech", "demolitions"]
    cls = classes[order_idx % len(classes)]
    ore_t = max(1, min(5, int(cfg.get("oreTierMax", 2))))
    ore_c = max(1, int(cfg.get("oreCount", 4)))
    spk_t = max(1, min(4, int(cfg.get("sparkTier", 1))))
    spk_c = max(1, int(cfg.get("sparkCount", 1)))
    xp_boss = int(cfg.get("xpBoss", 200))
    gold_first = 300 + order_idx * 120
    # Recommended party PI (3-5 bots combined) matching our 15-30h curve
    rec_pi_table = {
        "2.1.1": 350, "2.2.1": 650, "2.3.1": 1100, "2.3.2": 1500, "2.4.1": 2100,
    }
    rec_pi = rec_pi_table.get(qid, 2800 + max(0, order_idx - 5) * 650)
    cr = {
        "firstXP": xp_boss,
        "firstGold": gold_first,
        "masteryXP": int(xp_boss * 1.5),
        "masteryGold": int(gold_first * 1.5),
        "_firstItemAwards": [
            {"redeems": [
                {"t": "ebp", "n": f"ore_generic_t{ore_t}", "q": ore_c},
                {"t": "ebp", "n": f"spark_{cls}_t{spk_t}", "q": spk_c},
            ]}
        ],
        "_masteryItemAwards": [
            {"redeems": [
                {"t": "ebp", "n": f"ore_{cls}_t{ore_t}", "q": ore_c},
                {"t": "ebp", "n": f"spark_{cls}_t{min(4, spk_t + 1)}", "q": max(1, spk_c)},
            ]}
        ],
        "_potentialItemAwards": [
            {"redeems": [
                {"t": "ebp", "n": f"ore_generic_t{max(1, ore_t - 1)}", "q": max(2, ore_c // 2)},
                {"t": "ebp", "n": f"spark_{cls}_t{spk_t}", "q": 1},
            ]}
        ],
    }
    return rec_pi, int(rec_pi * 1.35), cr


def patch_quest_lists(rewards: dict) -> None:
    order = list(rewards.keys())
    resp_dir = REPO / "Server" / "responses"
    for fname in ("GET__quests_quest-list.json", "GET__quests_quest-list.mono310.json"):
        p = resp_dir / fname
        if not p.exists():
            continue
        doc = json.loads(p.read_text(encoding="utf-8"))
        changed = 0
        for s in doc.get("result") or []:
            if not isinstance(s, dict):
                continue
            for q in s.get("availableQuests") or []:
                qid = q.get("id")
                if qid in rewards:
                    rec_pi, rec_m_pi, cr = build_completion_rewards_obj(qid, rewards[qid], order.index(qid))
                    q["recommendedPartyPI"] = rec_pi
                    q["recommendedMasteryPI"] = rec_m_pi
                    q["completionRewards"] = cr
                    changed += 1
        p.write_text(json.dumps(doc, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        print(f"[OK] patched {fname}: {changed} quests with completionRewards + recommendedPartyPI")


def main() -> None:
    rebalance_compiled()
    rebalance_index()


if __name__ == "__main__":
    main()

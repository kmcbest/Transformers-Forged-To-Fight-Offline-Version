import sys
if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8')
if hasattr(sys.stderr, 'reconfigure'):
    sys.stderr.reconfigure(encoding='utf-8')

import copy
import json
import sqlite3
import urllib.request
from pathlib import Path

ROOT = Path(r"e:\Agent\TFTF-upstream")
UPSTASH_URL = "https://deciding-bulldog-136761.upstash.io"
WRITE_TOKEN = "gQAAAAAAAhY5AAIgcDEyZGMwZDRhNzRlZGQ0MDI2YWM2YmI3ZDExNTc3ZjZmNA"

BOT_ID = "solus_gs"
DONOR_ID = "megatronus_gs_kabam"


def fetch_solus_upstash() -> dict:
    req = urllib.request.Request(
        f"{UPSTASH_URL}/get/tftf:char:{BOT_ID}",
        headers={"Authorization": f"Bearer {WRITE_TOKEN}"},
    )
    with urllib.request.urlopen(req, timeout=15) as resp:
        raw = json.loads(resp.read().decode("utf-8")).get("result")
        return json.loads(raw) if isinstance(raw, str) else raw


def update_bot_names():
    p = ROOT / "Server" / "data" / "bot_names.json"
    d = json.loads(p.read_text(encoding="utf-8"))
    d[BOT_ID] = {"en": "Solus Prime", "zh": "赛天骄"}
    p.write_text(json.dumps(d, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Updated {p.name}")


def update_bot_stats():
    p = ROOT / "Server" / "data" / "bot_stats.json"
    d = json.loads(p.read_text(encoding="utf-8"))
    d[BOT_ID] = {"hp": 45833, "atk": 3096, "pi": 7589, "r_hp": 3993, "r_atk": 3596, "cc": 0.16, "cd": 1.5}
    p.write_text(json.dumps(d, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Updated {p.name}")


def update_stat_modifiers_and_appears():
    sm_path = ROOT / "Server" / "data" / "stat_modifiers.json"
    ap_path = ROOT / "Server" / "data" / "stat_mod_appears.json"
    sm = json.loads(sm_path.read_text(encoding="utf-8"))
    ap = json.loads(ap_path.read_text(encoding="utf-8"))

    def make_sm(mid, t, mt, d, m, st, ta, g="", s="none"):
        return {
            "id": mid,
            "t": t,
            "tm": "",
            "tr": [],
            "uit": [],
            "pri": 0,
            "trm": 0.0,
            "trs": "",
            "trr": "repeat",
            "c": 1.0,
            "m": float(m),
            "d": float(d),
            "s": s,
            "ta": ta,
            "mt": mt,
            "v": "",
            "ms": "",
            "st": int(st),
            "g": g,
            "gc": 0.0,
            "gcv": "",
            "a": [f"appr_{mid}"],
            "au": [],
            "rh": 0.0,
            "ra": 0.0,
        }

    def make_ap(mid, title_zh, pua_hex, tc, gt, gb, show_icon=True):
        glyph = chr(int(pua_hex, 16)) if (show_icon and pua_hex) else ""
        return {
            "id": f"appr_{mid}",
            "a": title_zh,
            "s": "",
            "l": "",
            "ss": title_zh,
            "t": glyph,
            "f": "",
            "st": title_zh,
            "ps": title_zh,
            "pl": f"{title_zh}生效中" if show_icon else "",
            "tc": tc,
            "gt": gt,
            "gb": gb,
        }

    defs = [
        # (id, t, mt, d, m, st, ta, g, title_zh, pua_hex, tc, gt, gb, show_icon)
        ("solus_rune_eternal_night", "heal_block", "debuff", -1.0, 1.0, 1, "opponent", "solus_rune_eternal_night", "永夜符文", "E938", "9B4DFF", "9B4DFF", "6D28D9", True),
        ("solus_rune_flowing_legacy", "heal", "buff", 3.0, 0.0, 1, "self", "solus_rune_flowing_legacy", "流芳符文", "E515", "7C5CFF", "38BDF8", "6D28D9", True),
        ("solus_rune_flowing_cd", "armor_break", "debuff", 6.0, 0.0, 1, "self", "solus_rune_flowing_cd", "抗性降低", "E60A", "EF4444", "EF4444", "B91C1C", True),
        ("solus_rune_anti_crit", "crit_rate_debuff", "debuff", -1.0, 1.0, 1, "opponent", "solus_rune_anti_crit", "防暴符文", "E912", "F59E0B", "F59E0B", "B45309", True),
        ("solus_rune_forbidden", "power_lock", "debuff", -1.0, 1.0, 1, "opponent", "solus_rune_forbidden", "禁断符文", "E523", "EF4444", "EF4444", "B91C1C", True),
        ("solus_rune_nightingale", "debuff", "debuff", 20.0, 1.0, 1, "opponent", "solus_rune_nightingale", "夜莺符文", "E901", "22D3EE", "22D3EE", "0891B2", True),
        ("solus_blue_shield", "armor_up", "buff", -1.0, 0.0, 3, "self", "solus_blue_shield", "减伤护盾", "E515", "29EBF4", "29EBF4", "00C5E8", True),
        ("solus_purple_shield", "force_shield", "buff", -1.0, 0.0, 5, "self", "solus_purple_shield", "能量晶体护盾", "E515", "A855F7", "A855F7", "7C3AED", True),
        ("solus_heavy_range_immune", "evade_ranged", "buff", 1.5, 1.0, 1, "self", "solus_heavy_range_immune", "重击远程穿透", "E518", "F59E0B", "FACC15", "D97706", True),
        ("solus_ranged_crit_shock", "dmg_shock", "debuff", 5.0, 1393.0, 10, "opponent", "shock_debuff", "震击", "E914", "EF4444", "EF4444", "B91C1C", True),
        ("solus_sp1_shock", "dmg_shock", "debuff", 6.0, 1858.0, 10, "opponent", "shock_debuff", "震击", "E914", "EF4444", "EF4444", "B91C1C", True),
        ("solus_sp1_purify", "combat", "buff", 0.5, 1.0, 1, "self", "", "净化", "E602", "10B981", "10B981", "059669", False),
        ("solus_sp2_power_lock", "power_lock", "debuff", 6.0, 1.0, 1, "opponent", "power_lock_debuff", "能量锁定", "E523", "EF4444", "EF4444", "B91C1C", True),
        ("solus_sig_dot_heal", "heal", "buff", 0.8, 0.0, 1, "self", "", "天元印记", "E503", "F59E0B", "F59E0B", "B45309", False),
        ("solus_nightingale_execute", "combat", "debuff", 0.8, 1.0, 1, "opponent", "", "归源裁决", "E901", "22D3EE", "22D3EE", "0891B2", False),
    ]

    for mid, t, mt, d, m, st, ta, g, title_zh, pua_hex, tc, gt, gb, show_icon in defs:
        sm[mid] = make_sm(mid, t, mt, d, m, st, ta, g=g, s="stack" if st > 1 else "none")
        ap[f"appr_{mid}"] = make_ap(mid, title_zh, pua_hex, tc, gt, gb, show_icon=show_icon)

    sm_path.write_text(json.dumps(sm, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    ap_path.write_text(json.dumps(ap, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"Updated stat_modifiers.json ({len(sm)}) and stat_mod_appears.json ({len(ap)})")


def update_ui_profiles_and_strings(up_data: dict):
    ui_path = ROOT / "Server" / "data" / "ui_profiles.json"
    str_path = ROOT / "Server" / "data" / "museum_custom_strings.txt"
    ui = json.loads(ui_path.read_text(encoding="utf-8"))

    # Add concise UI profile
    abilities = up_data.get("abilities", [])
    ui_ids = [f"ability_{BOT_ID}_{i}" for i in range(len(abilities))]
    ui[BOT_ID] = {"sig": [f"sig_{BOT_ID}"], "ui": ui_ids}
    ui_path.write_text(json.dumps(ui, ensure_ascii=False, indent=2), encoding="utf-8")

    # Add custom strings for museum_custom_strings.txt
    existing = {}
    lines = []
    if str_path.exists():
        for raw in str_path.read_text(encoding="utf-8").splitlines():
            lines.append(raw)
            if "\t" in raw:
                k, _ = raw.split("\t", 1)
                existing[k.strip()] = True

    new_pairs = [
        ("ID_SOLUS_GS_NAME", "赛天骄"),
        ("ID_SOLUS_GS_NAME_SHORT", "赛天骄"),
        ("ID_BOT_NAME_SOLUS_GS", "赛天骄"),
        ("ID_BOT_DESC_SOLUS_GS", up_data.get("desc_zh", "")),
        ("ID_SPECIAL_ATTACK_SOLUS_0", up_data.get("sp1_name_zh", "星辰锻击")),
        ("ID_SPECIAL_ATTACK_SOLUS_1", up_data.get("sp2_name_zh", "符文烙印")),
        ("ID_SPECIAL_ATTACK_SOLUS_2", up_data.get("sp3_name_zh", "归源裁决")),
        ("ID_SPECIAL_ATTACK_SOLUS_GS_0", up_data.get("sp1_name_zh", "星辰锻击")),
        ("ID_SPECIAL_ATTACK_SOLUS_GS_1", up_data.get("sp2_name_zh", "符文烙印")),
        ("ID_SPECIAL_ATTACK_SOLUS_GS_2", up_data.get("sp3_name_zh", "归源裁决")),
    ]
    added = 0
    for k, v in new_pairs:
        if k not in existing and v:
            lines.append(f"{k}\t{v}")
            added += 1
    if added > 0:
        str_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"Updated ui_profiles.json and museum_custom_strings.txt (+{added} strings)")


def update_museum_login_data():
    p = ROOT / "Server" / "responses" / "GET__bcg_getLoginData_museum.json"
    d = json.loads(p.read_text(encoding="utf-8"))
    res = d["result"]

    # 1. heroes stats (clone Megatronus)
    if DONOR_ID in res["heroes"]:
        h_entry = copy.deepcopy(res["heroes"][DONOR_ID])
        for rk, rv in h_entry.items():
            if isinstance(rv, dict):
                rv["id"] = BOT_ID
                rv["sig_mods"] = []
                rv["stat_mods"] = []
        res["heroes"][BOT_ID] = h_entry

    # 2. blueprints
    if DONOR_ID in res["blueprints"]:
        bp = copy.deepcopy(res["blueprints"][DONOR_ID])
        bp["id"] = BOT_ID
        bp["c"] = BOT_ID
        bp["a"] = "autobot"
        bp["cl"] = "tech"
        bp["name"] = "Solus Prime"
        bp["name_s"] = "Solus Prime"
        bp["name_loc"] = {"en": "Solus Prime", "zh-CN": "赛天骄", "zh-TW": "賽天驕"}
        bp["name_s_loc"] = {"en": "Solus Prime", "zh-CN": "赛天骄", "zh-TW": "賽天驕"}
        bp["m"] = BOT_ID
        bp["mdl"] = BOT_ID
        bp["i"] = BOT_ID
        bp["img"] = BOT_ID
        bp["ma"] = BOT_ID
        bp["map_asset"] = BOT_ID
        res["blueprints"][BOT_ID] = bp

    # 3. characters
    if DONOR_ID in res["characters"]:
        ch = copy.deepcopy(res["characters"][DONOR_ID])
        ch["id"] = BOT_ID
        ch["name"] = "Solus Prime"
        ch["name_s"] = "Solus Prime"
        ch["name_loc"] = {"en": "Solus Prime", "zh-CN": "赛天骄", "zh-TW": "賽天驕"}
        ch["name_s_loc"] = {"en": "Solus Prime", "zh-CN": "赛天骄", "zh-TW": "賽天驕"}
        ch["i"] = BOT_ID
        ch["img"] = BOT_ID
        ch["m"] = BOT_ID
        ch["mdl"] = BOT_ID
        ch["ma"] = BOT_ID
        ch["map_asset"] = BOT_ID
        ch["hc"] = "autobot"
        ch["hero_colour"] = "autobot"
        res["characters"][BOT_ID] = ch

    p.write_text(json.dumps(d, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"Updated {p.name}: heroes={len(res['heroes'])} blueprints={len(res['blueprints'])} characters={len(res['characters'])}")


def update_database(up_data: dict):
    db_path = ROOT / "Server" / "tftf_database.db"
    if not db_path.exists():
        print("WARN: tftf_database.db not found, skipping")
        return
    conn = sqlite3.connect(str(db_path))
    cur = conn.cursor()
    cur.execute("PRAGMA table_info(characters)")
    cols = [r[1] for r in cur.fetchall()]
    row_data = {
        "bot_id": BOT_ID,
        "name_zh": up_data.get("name_zh", "赛天骄"),
        "name_en": up_data.get("name_en", "Solus Prime"),
        "faction": up_data.get("faction", "autobot"),
        "class": up_data.get("class", "tech"),
        "star_default": up_data.get("star_default", 5),
        "source": up_data.get("source", "Revival"),
        "hp": up_data.get("hp", 45833),
        "attack": up_data.get("attack", 3096),
        "rating": up_data.get("rating", 7589),
        "desc_zh": up_data.get("desc_zh", ""),
        "desc_en": up_data.get("desc_en", ""),
        "sp1_name_zh": up_data.get("sp1_name_zh", "星辰锻击"),
        "sp2_name_zh": up_data.get("sp2_name_zh", "符文烙印"),
        "sp3_name_zh": up_data.get("sp3_name_zh", "归源裁决"),
    }
    valid_cols = [c for c in row_data if c in cols]
    placeholders = ",".join("?" for _ in valid_cols)
    cur.execute(
        f"INSERT OR REPLACE INTO characters ({','.join(valid_cols)}) VALUES ({placeholders})",
        [row_data[c] for c in valid_cols],
    )
    cur.execute("DELETE FROM character_abilities WHERE bot_id = ?", (BOT_ID,))
    cur.execute("PRAGMA table_info(character_abilities)")
    ab_cols = [r[1] for r in cur.fetchall()]
    for idx, ab in enumerate(up_data.get("abilities", [])):
        ab_row = {
            "bot_id": BOT_ID,
            "category": ab.get("category", "passive"),
            "title_zh": ab.get("title_zh", ""),
            "title_en": ab.get("title_en", ""),
            "desc_zh": ab.get("desc_zh", ""),
            "desc_en": ab.get("desc_en", ""),
            "sort_order": idx,
        }
        vc = [c for c in ab_row if c in ab_cols]
        ph = ",".join("?" for _ in vc)
        cur.execute(
            f"INSERT INTO character_abilities ({','.join(vc)}) VALUES ({ph})",
            [ab_row[c] for c in vc],
        )
    conn.commit()
    conn.close()
    print(f"Updated tftf_database.db with {BOT_ID} ({len(up_data.get('abilities', []))} abilities)")


def main():
    up_data = fetch_solus_upstash()
    update_bot_names()
    update_bot_stats()
    update_stat_modifiers_and_appears()
    update_ui_profiles_and_strings(up_data)
    update_museum_login_data()
    update_database(up_data)
    print("DONE registering solus_gs into Museum Edition!")


if __name__ == "__main__":
    main()

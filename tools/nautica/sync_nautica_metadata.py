import sys
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import json
import sqlite3
import subprocess
from pathlib import Path

ROOT = Path(r"E:\Agent\TFTF-blender")
SERVER_DIR = ROOT / "Server"
DB_PATH = SERVER_DIR / "tftf_database.db"


def update_database():
    conn = sqlite3.connect(str(DB_PATH))
    cur = conn.cursor()
    cur.execute(
        """
        INSERT INTO characters (
            bot_id, name_zh, name_en, faction, class, star_default, source,
            health_mult, attack_mult, crit_chance, crit_damage,
            crit_chance_ranged, crit_chance_melee, block_proficiency, mana_gain_mult,
            origin, desc_zh, desc_en, note, pua_faction_icon, pua_class_icon,
            hp, attack, rating,
            sp1_name_zh, sp1_name_en, sp2_name_zh, sp2_name_en, sp3_name_zh, sp3_name_en
        ) VALUES (
            ?, ?, ?, ?, ?, ?, ?,
            ?, ?, NULL, NULL,
            NULL, NULL, ?, ?,
            ?, ?, ?, ?, '', '',
            ?, ?, ?,
            ?, ?, ?, ?, ?, ?
        )
        ON CONFLICT(bot_id) DO UPDATE SET
            name_zh=excluded.name_zh,
            name_en=excluded.name_en,
            faction=excluded.faction,
            class=excluded.class,
            star_default=excluded.star_default,
            source=excluded.source,
            desc_zh=excluded.desc_zh,
            desc_en=excluded.desc_en,
            note=excluded.note,
            hp=excluded.hp,
            attack=excluded.attack,
            rating=excluded.rating,
            sp1_name_zh=excluded.sp1_name_zh,
            sp1_name_en=excluded.sp1_name_en,
            sp2_name_zh=excluded.sp2_name_zh,
            sp2_name_en=excluded.sp2_name_en,
            sp3_name_zh=excluded.sp3_name_zh,
            sp3_name_en=excluded.sp3_name_en
        """,
        (
            "nautica_gs",
            "小淘气",
            "Nautica",
            "autobot",
            "tech",
            5,
            "Revival",
            1.0,
            1.0,
            0.5,
            1.0,
            "IDW",
            "来自卡米纳斯的才华横溢的汽车人量子工程师，装备双肩高能涡轮推进器与前臂量子脉冲枪。",
            "A brilliant Autobot quantum engineer from Caminus equipped with twin shoulder turbines and forearm pulse blasters.",
            "量子工程师·科技系",
            44500,
            2985,
            7344,
            "量子脉冲疾射",
            "Quantum Pulse Burst",
            "涡轮旋风突击",
            "Turbine Cyclone Rush",
            "量子超载终结",
            "Quantum Overdrive",
        ),
    )
    cur.execute("DELETE FROM character_abilities WHERE bot_id = ?", ("nautica_gs",))
    abilities = [
        ("basic", "基础特长", "Basic Abilities", "量子脉冲压制、高机动格斗与科技干扰。", "Quantum Pulse Pressure, High Mobility & Tech Disruption.", 0),
        ("sp1", "超强必杀 1 - 量子脉冲疾射", "SP1 - Quantum Pulse Burst", "前臂脉冲枪连射高能量子束打击目标。", "Unleashes rapid quantum energy blasts from forearm blasters.", 1),
        ("sp2", "超强必杀 2 - 涡轮旋风突击", "SP2 - Turbine Cyclone Rush", "启动双肩涡轮加速近身连击压制对手。", "Ignites shoulder turbines for a high-speed melee combo.", 2),
        ("sp3", "超强必杀 3 - 量子超载终结", "SP3 - Quantum Overdrive", "全力释放量子涡轮过载能量重创敌手。", "Unleashes full quantum overdrive energy to devastate the opponent.", 3),
    ]
    for cat, tz, te, dz, de, order in abilities:
        cur.execute(
            "INSERT INTO character_abilities (bot_id, category, title_zh, title_en, desc_zh, desc_en, sort_order) VALUES (?, ?, ?, ?, ?, ?, ?)",
            ("nautica_gs", cat, tz, te, dz, de, order),
        )
    conn.commit()
    conn.close()
    print("[✓] Updated Server/tftf_database.db with nautica_gs")


def update_bot_names_zh():
    entry = {
        "en": "Nautica",
        "zh": "小淘气",
        "faction": "汽车人",
        "note": "量子工程师·科技系",
        "desc": "小淘气（诺蒂卡）是来自卡米纳斯的才华横溢的汽车人量子工程师，装备双肩高能涡轮推进器与前臂量子脉冲枪。",
    }
    for p in (ROOT / "bot_names_zh.json", SERVER_DIR / "bot_names_zh.json"):
        if not p.is_file():
            continue
        data = json.loads(p.read_text(encoding="utf-8"))
        data["nautica_gs"] = entry
        data["nautica"] = entry
        p.write_text(json.dumps(data, ensure_ascii=False, indent=4) + "\n", encoding="utf-8")
        print(f"[✓] Updated {p.relative_to(ROOT)} with nautica_gs")


def update_special_attacks():
    p = ROOT / "assets" / "xlate" / "custom_special_attacks.json"
    if not p.is_file():
        return
    data = json.loads(p.read_text(encoding="utf-8"))
    bots = data.setdefault("bots", {})
    nautica_entry = {
        "display_name": "小淘气",
        "specials": [
            {"name": "量子脉冲疾射", "desc": "前臂脉冲枪连射高能量子束打击目标。"},
            {"name": "涡轮旋风突击", "desc": "启动双肩涡轮加速近身连击压制对手。"},
            {"name": "量子超载终结", "desc": "全力释放量子涡轮过载能量重创敌手。"},
        ],
    }
    bots["nautica"] = nautica_entry
    bots["nautica_gs"] = nautica_entry
    p.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("[✓] Updated assets/xlate/custom_special_attacks.json with nautica_gs")


def update_hook_c():
    p = ROOT / "tools" / "nativehook" / "hook.c"
    text = p.read_text(encoding="utf-8")
    if '{ "nautica_gs", "nautica_gs" }' not in text:
        target = '{ "brawl_gs", "brawl_gs" },'
        replacement = target + '\n    { "nautica_gs", "nautica_gs" },\n    { "nautica", "nautica_gs" },'
        assert target in text, "ART_BASE_MAP anchor not found in hook.c"
        text = text.replace(target, replacement, 1)
        print("[✓] Added nautica_gs to ART_BASE_MAP in hook.c")
    if 'strstr(bot_id, "nautica")' not in text:
        target = 'else if (strstr(bot_id, "brawl") != NULL) hero = "吵闹";'
        if target in text:
            replacement = target + '\n            else if (strstr(bot_id, "nautica") != NULL) hero = "小淘气";'
            text = text.replace(target, replacement, 1)
            print("[✓] Added nautica Chinese name mapping to hook.c")
    p.write_text(text, encoding="utf-8")


def main():
    update_database()
    update_bot_names_zh()
    update_special_attacks()
    update_hook_c()
    print("[*] Regenerating Server/gamedata.py (updating bot_info.h BEFORE hook build)...")
    subprocess.run([sys.executable, str(SERVER_DIR / "gamedata.py")], check=True, cwd=str(SERVER_DIR))
    gen_sp = ROOT / "tools" / "generate_special_attacks.py"
    if gen_sp.is_file():
        print("[*] Regenerating special_attacks_zh.h...")
        subprocess.run([sys.executable, str(gen_sp)], check=True, cwd=str(ROOT))
    print("[✓] Nautica metadata sync complete!")


if __name__ == "__main__":
    main()

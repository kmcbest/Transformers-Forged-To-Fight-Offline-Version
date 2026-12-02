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
            "solus_gs",
            "赛天骄",
            "Solus Prime",
            "autobot",
            "tech",
            5,
            "Revival",
            1.0,
            1.0,
            0.5,
            1.0,
            "Thirteen Primes",
            "创世十三元祖之一、塞伯坦传奇女匠神。赛天骄执掌神兵“赛天骄之锤”，兼具神圣科技锻造之力与高机动空战形态。",
            "One of the Thirteen Primes and legendary Cybertronian artificer wielding the Forge of Solus Prime, transforming into a sleek Cybertronian jet.",
            "创世十三元祖·科技系",
            44800,
            3120,
            7450,
            "锻魂震击",
            "Forge Shockwave",
            "天骄连斩",
            "Solus Whirlwind",
            "星神降临",
            "Prime Tempest",
        ),
    )
    cur.execute("DELETE FROM character_abilities WHERE bot_id = ?", ("solus_gs",))
    abilities = [
        ("basic", "基础特长", "Basic Abilities", "全套战斗及特技动作暂借风刃模板，手中神兵为赛天骄之锤。", "Tech class combatant inheriting Windblade moveset with Forge of Solus Prime.", 0),
        ("sp1", "超强必杀 1 - 锻魂震击", "SP1 - Forge Shockwave", "挥动赛天骄之锤打出高速斩击与能量喷发（动作沿用风刃SP1一套）。", "High-speed melee slashes and shock blast using Windblade SP1 moveset.", 1),
        ("sp2", "超强必杀 2 - 天骄连斩", "SP2 - Solus Whirlwind", "腾跃回旋重锤突击，造成高额近战连击伤害（动作沿用风刃SP2一套）。", "Acrobatic whirlwind hammer strike using Windblade SP2 moveset.", 2),
        ("sp3", "超强必杀 3 - 星神降临", "SP3 - Prime Tempest", "切换塞伯坦战机俯冲扫射并重锤终结对手（动作沿用风刃SP3一套）。", "Transforms into Cybertronian jet for aerial barrage using Windblade SP3 moveset.", 3),
    ]
    for cat, tz, te, dz, de, order in abilities:
        cur.execute(
            "INSERT INTO character_abilities (bot_id, category, title_zh, title_en, desc_zh, desc_en, sort_order) VALUES (?, ?, ?, ?, ?, ?, ?)",
            ("solus_gs", cat, tz, te, dz, de, order),
        )
    conn.commit()
    conn.close()
    print("[✓] Updated Server/tftf_database.db with solus_gs (tech)")


def update_bot_names_zh():
    entry = {
        "en": "Solus Prime",
        "zh": "赛天骄",
        "faction": "汽车人",
        "note": "创世十三元祖·科技系",
        "desc": "创世十三元祖之一、塞伯坦传奇女匠神。赛天骄执掌神兵“赛天骄之锤”，兼具神圣科技锻造之力与高机动空战形态。",
    }
    for p in (ROOT / "bot_names_zh.json", SERVER_DIR / "bot_names_zh.json"):
        if not p.is_file():
            continue
        data = json.loads(p.read_text(encoding="utf-8"))
        data["solus_gs"] = entry
        data["solus"] = entry
        p.write_text(json.dumps(data, ensure_ascii=False, indent=4) + "\n", encoding="utf-8")
        print(f"[✓] Updated {p.relative_to(ROOT)} with solus_gs")


def update_special_attacks():
    p = ROOT / "assets" / "xlate" / "custom_special_attacks.json"
    if not p.is_file():
        return
    data = json.loads(p.read_text(encoding="utf-8"))
    bots = data.setdefault("bots", {})
    solus_entry = {
        "display_name": "赛天骄",
        "specials": [
            {"name": "锻魂震击", "desc": "挥动赛天骄之锤打出高速斩击与能量喷发。"},
            {"name": "天骄连斩", "desc": "腾跃回旋重锤突击，造成高额近战连击伤害。"},
            {"name": "星神降临", "desc": "切换塞伯坦战机俯冲扫射并重锤终结对手。"},
        ],
    }
    bots["solus"] = solus_entry
    bots["solus_gs"] = solus_entry
    p.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("[✓] Updated assets/xlate/custom_special_attacks.json with solus_gs")


def main():
    update_database()
    update_bot_names_zh()
    update_special_attacks()
    print("[*] Regenerating Server/gamedata.py (updating bot_info.h BEFORE hook build)...")
    subprocess.run([sys.executable, str(SERVER_DIR / "gamedata.py")], check=True, cwd=str(SERVER_DIR))
    gen_sp = ROOT / "tools" / "generate_special_attacks.py"
    if gen_sp.is_file():
        print("[*] Regenerating special_attacks_zh.h...")
        subprocess.run([sys.executable, str(gen_sp)], check=True, cwd=str(ROOT))
    print("[✓] Solus Prime metadata sync complete!")


if __name__ == "__main__":
    main()

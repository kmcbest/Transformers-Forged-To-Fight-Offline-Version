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
            "novastar_gs",
            "火翼星",
            "Novastar",
            "autobot",
            "demo",
            5,
            "Revival",
            1.0,
            1.0,
            0.5,
            1.0,
            "G1",
            "艾丽塔麾下骁勇善战的汽车人女战士，装备高能离子步枪与车顶炮台，以炽烈火力撕裂敌阵。",
            "A fearless Autobot warrior under Elita-One, armed with high-energy plasma blasters and a roof-mounted turret.",
            "炙炎炮手·爆破系",
            45200,
            3060,
            7410,
            "炽炎连射",
            "Solar Burst",
            "烈焰突袭",
            "Blazing Assault",
            "新星爆裂",
            "Nova Detonation",
        ),
    )
    cur.execute("DELETE FROM character_abilities WHERE bot_id = ?", ("novastar_gs",))
    abilities = [
        ("basic", "基础特长", "Basic Abilities", "高能火力压制、持续燃烧与爆破重击。", "High-Energy Firepower, Burn & Explosive Strikes.", 0),
        ("sp1", "超强必杀 1 - 炽炎连射", "SP1 - Solar Burst", "举起高能步枪倾泻炽热等离子弹幕打击目标。", "Unleashes rapid solar plasma blasts from her rifle.", 1),
        ("sp2", "超强必杀 2 - 烈焰突袭", "SP2 - Blazing Assault", "高速突进配合连环爆破打击粉碎对手防御。", "Charges forward with blazing explosive combos.", 2),
        ("sp3", "超强必杀 3 - 新星爆裂", "SP3 - Nova Detonation", "火力全开释放新星级高能冲击重创敌手。", "Unleashes full nova-level firepower to obliterate the opponent.", 3),
    ]
    for cat, tz, te, dz, de, order in abilities:
        cur.execute(
            "INSERT INTO character_abilities (bot_id, category, title_zh, title_en, desc_zh, desc_en, sort_order) VALUES (?, ?, ?, ?, ?, ?, ?)",
            ("novastar_gs", cat, tz, te, dz, de, order),
        )
    conn.commit()
    conn.close()
    print("[✓] Updated Server/tftf_database.db with novastar_gs (class=demo)")


def update_bot_names_zh():
    entry = {
        "en": "Novastar",
        "zh": "火翼星",
        "faction": "汽车人",
        "note": "炙炎炮手·爆破系",
        "desc": "火翼星（Novastar）是艾丽塔麾下骁勇善战的汽车人女战士，装备高能离子步枪与车顶炮台，以炽烈火力撕裂敌阵。",
    }
    for p in (ROOT / "bot_names_zh.json", SERVER_DIR / "bot_names_zh.json"):
        if not p.is_file():
            continue
        data = json.loads(p.read_text(encoding="utf-8"))
        data["novastar_gs"] = entry
        data["novastar"] = entry
        p.write_text(json.dumps(data, ensure_ascii=False, indent=4) + "\n", encoding="utf-8")
        print(f"[✓] Updated {p.relative_to(ROOT)} with novastar_gs")


def update_special_attacks():
    p = ROOT / "assets" / "xlate" / "custom_special_attacks.json"
    if not p.is_file():
        return
    data = json.loads(p.read_text(encoding="utf-8"))
    bots = data.setdefault("bots", {})
    novastar_entry = {
        "display_name": "火翼星",
        "specials": [
            {"name": "炽炎连射", "desc": "举起高能步枪倾泻炽热等离子弹幕打击目标。"},
            {"name": "烈焰突袭", "desc": "高速突进配合连环爆破打击粉碎对手防御。"},
            {"name": "新星爆裂", "desc": "火力全开释放新星级高能冲击重创敌手。"},
        ],
    }
    bots["novastar"] = novastar_entry
    bots["novastar_gs"] = novastar_entry
    p.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("[✓] Updated assets/xlate/custom_special_attacks.json with novastar_gs")


def update_hook_c():
    p = ROOT / "tools" / "nativehook" / "hook.c"
    text = p.read_text(encoding="utf-8")
    if '{ "novastar_gs", "novastar_gs" }' not in text:
        target = '{ "nautica", "nautica_gs" },'
        replacement = target + '\n    { "novastar_gs", "novastar_gs" },\n    { "novastar", "novastar_gs" },'
        assert target in text, "ART_BASE_MAP anchor not found in hook.c"
        text = text.replace(target, replacement, 1)
        print("[✓] Added novastar_gs to ART_BASE_MAP in hook.c")
    if 'strstr(bot_id, "novastar")' not in text:
        target = 'else if (strstr(bot_id, "nautica") != NULL) hero = "小淘气";'
        if target in text:
            replacement = target + '\n            else if (strstr(bot_id, "novastar") != NULL) hero = "火翼星";'
            text = text.replace(target, replacement, 1)
            print("[✓] Added novastar Chinese name mapping to hook.c")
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
    print("[✓] Novastar metadata sync complete!")


if __name__ == "__main__":
    main()

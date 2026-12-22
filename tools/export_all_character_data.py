import sys, os, sqlite3, json
if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8')

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB_PATH = os.path.join(ROOT, "Server", "tftf_database.db")
OUTPUT_DIR = os.path.join(ROOT, "Server", "character_data")
os.makedirs(OUTPUT_DIR, exist_ok=True)

conn = sqlite3.connect(DB_PATH)
cur = conn.cursor()

# Get all characters
cur.execute("SELECT bot_id, name_zh, name_en, faction, class, sp1_name_zh, sp1_name_en, sp2_name_zh, sp2_name_en, sp3_name_zh, sp3_name_en FROM characters")
chars = cur.fetchall()

def clean_comment(text: str) -> str:
    if not text:
        return ""
    lines = text.split("\n")
    cleaned_lines = []
    for line in lines:
        if "//" in line:
            line = line.split("//")[0]
        cleaned_lines.append(line.rstrip())
    import re
    return re.sub(r'\n{3,}', '\n\n', "\n".join(cleaned_lines)).strip()

for c in chars:
    bid, name_zh, name_en, faction, bot_class, sp1_zh, sp1_en, sp2_zh, sp2_en, sp3_zh, sp3_en = c

    # Read signature
    cur.execute("SELECT title_zh, title_en, desc_zh, pua_icon FROM character_abilities WHERE bot_id=? AND category='signature'", (bid,))
    sig_row = cur.fetchone()
    sig_data = {
        "title_zh": sig_row[0] if sig_row else "",
        "title_en": sig_row[1] if sig_row else "",
        "desc_zh": clean_comment(sig_row[2]) if sig_row else "",
        "pua_icon": sig_row[3].strip() if (sig_row and sig_row[3]) else "",
        "ui_trigger": "none"
    }

    # Read SP1, SP2, SP3 descriptions
    specials = {}
    for idx, (cat, name_z, name_e) in enumerate([( "sp1", sp1_zh, sp1_en), ("sp2", sp2_zh, sp2_en), ("sp3", sp3_zh, sp3_en)], start=1):
        cur.execute("SELECT title_zh, title_en, desc_zh, pua_icon FROM character_abilities WHERE bot_id=? AND category=?", (bid, cat))
        sp_row = cur.fetchone()
        specials[cat] = {
            "name_zh": name_z or (sp_row[0] if sp_row else ""),
            "name_en": name_e or (sp_row[1] if sp_row else ""),
            "desc_zh": clean_comment(sp_row[2]) if sp_row else "",
            "pua_icon": sp_row[3].strip() if (sp_row and sp_row[3]) else "",
            "ui_trigger": f"onSpecial{idx}Hit"
        }

    # Read basic and passive abilities
    cur.execute("SELECT category, title_zh, title_en, desc_zh, pua_icon FROM character_abilities WHERE bot_id=? AND category IN ('basic', 'passive') ORDER BY sort_order", (bid,))
    ab_rows = cur.fetchall()
    abilities_list = []
    for ab_cat, t_zh, t_en, d_zh, p_icon in ab_rows:
        if not t_zh or "基础特长" in t_zh:
            continue
        # Deduce natural trigger section
        ui_tr = "none"
        desc_c = clean_comment(d_zh)
        t_lower = (t_zh + " " + desc_c).lower()
        if "重击" in t_zh or "重击必定" in desc_c:
            ui_tr = "onHeavyHit"
        elif "远程" in t_zh or "爆头" in t_zh:
            ui_tr = "onBasicRange"
        elif "格挡" in t_zh:
            ui_tr = "onBlock"
        elif "后退" in t_zh or "躲闪" in t_zh or "规避" in t_zh:
            ui_tr = "onDodge"

        abilities_list.append({
            "title_zh": t_zh,
            "title_en": t_en or "",
            "desc_zh": desc_c,
            "pua_icon": p_icon.strip() if p_icon else "",
            "category": ab_cat,
            "ui_trigger": ui_tr,
            "show_on_main_screen": True
        })

    # Read synergies
    cur.execute("SELECT title_zh, title_en, desc_zh, pua_icon, synergy_bots FROM character_abilities WHERE bot_id=? AND category='synergy' ORDER BY sort_order", (bid,))
    syn_rows = cur.fetchall()
    synergies_list = []
    for s_zh, s_en, sd_zh, sp_icon, sb_json in syn_rows:
        try:
            b_heroes = json.loads(sb_json) if sb_json else []
        except Exception:
            b_heroes = []
        synergies_list.append({
            "title_zh": s_zh,
            "title_en": s_en or "",
            "desc_zh": clean_comment(sd_zh),
            "pua_icon": sp_icon.strip() if sp_icon else "",
            "bonus_heroes": b_heroes
        })

    bot_payload = {
        "bot_id": bid,
        "name_zh": name_zh,
        "name_en": name_en,
        "faction": faction,
        "class": bot_class,
        "signature": sig_data,
        "special_attacks": specials,
        "abilities": abilities_list,
        "synergies": synergies_list
    }

    out_file = os.path.join(OUTPUT_DIR, f"{bid}.json")
    with open(out_file, "w", encoding="utf-8") as f:
        json.dump(bot_payload, f, ensure_ascii=False, indent=2)

print(f"Successfully exported {len(chars)} bots to {OUTPUT_DIR}")

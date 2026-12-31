"""
TFTF Dual-Track Character Data Exporter (Safe & Idempotent)
============================================================
Exports Server/tftf_database.db -> Server/character_data/{bot_id}.json
using the dual-track schema expected by tools/ability_editor_gui.py:
  - basic_abilities: category == 'basic' (GUI displays as 被动 / main screen)
  - game_abilities:  category == 'passive' (preserves existing ui_trigger; defaults to title_zh)
  - special_attacks.sp{1,2,3}: multi-effect `effects[]` + independent `flavor_zh` / `flavor_en`

Safety guarantees:
  - Never downgrades existing dual-track JSONs into the legacy flat `abilities[]` format.
  - Preserves existing per-ability `ui_trigger` and `show_on_main_screen` overrides.
  - Preserves `//` comments and multi-effect special attacks verbatim.
"""

import json
import os
import sqlite3
import sys
from pathlib import Path

if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8')
if hasattr(sys.stderr, 'reconfigure'):
    sys.stderr.reconfigure(encoding='utf-8')

ROOT = Path(__file__).resolve().parent.parent
DB_PATH = Path(os.environ["TFTF_DB_PATH"]) if os.environ.get("TFTF_DB_PATH") else (ROOT / "Server" / "tftf_database.db")
OUTPUT_DIR = ROOT / "Server" / "character_data"
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)


def load_existing_metadata(out_file: Path):
    """Preserve existing ui_trigger/show_on_main_screen & ability classification if file already uses dual-track."""
    meta = {
        "has_dual_track": False,
        "sig_ui_trigger": "none",
        "basic_titles": set(),
        "game_meta": {},   # title_zh -> {"ui_trigger": ..., "show_on_main_screen": ...}
        "basic_meta": {},  # title_zh -> {"show_on_main_screen": ...}
    }
    if not out_file.exists():
        return meta
    try:
        old = json.loads(out_file.read_text(encoding="utf-8", errors="replace"))
    except Exception:
        return meta

    if "basic_abilities" in old or "game_abilities" in old:
        meta["has_dual_track"] = True
        meta["sig_ui_trigger"] = (old.get("signature") or {}).get("ui_trigger") or "none"
        for b in old.get("basic_abilities", []):
            tz = b.get("title_zh") or ""
            if tz:
                meta["basic_titles"].add(tz)
                meta["basic_meta"][tz] = {
                    k: b[k] for k in ("show_on_main_screen", "ui_trigger") if k in b
                }
        for g in old.get("game_abilities", []):
            tz = g.get("title_zh") or ""
            if tz:
                meta["game_meta"][tz] = {
                    k: g[k] for k in ("ui_trigger", "show_on_main_screen") if k in g
                }
    return meta


def export_all():
    conn = sqlite3.connect(str(DB_PATH))
    cur = conn.cursor()

    char_cols = {r[1] for r in cur.execute("PRAGMA table_info(characters)").fetchall()}
    has_sp_desc = "sp1_desc_zh" in char_cols

    if has_sp_desc:
        cur.execute(
            "SELECT bot_id, name_zh, name_en, faction, class, "
            "sp1_name_zh, sp1_name_en, sp2_name_zh, sp2_name_en, sp3_name_zh, sp3_name_en, "
            "sp1_desc_zh, sp1_desc_en, sp2_desc_zh, sp2_desc_en, sp3_desc_zh, sp3_desc_en "
            "FROM characters ORDER BY bot_id"
        )
    else:
        cur.execute(
            "SELECT bot_id, name_zh, name_en, faction, class, "
            "sp1_name_zh, sp1_name_en, sp2_name_zh, sp2_name_en, sp3_name_zh, sp3_name_en "
            "FROM characters ORDER BY bot_id"
        )
    chars = cur.fetchall()

    exported = 0
    for c in chars:
        if has_sp_desc:
            (bid, name_zh, name_en, faction, bot_class,
             sp1_zh, sp1_en, sp2_zh, sp2_en, sp3_zh, sp3_en,
             sp1_dz, sp1_de, sp2_dz, sp2_de, sp3_dz, sp3_de) = c
        else:
            (bid, name_zh, name_en, faction, bot_class,
             sp1_zh, sp1_en, sp2_zh, sp2_en, sp3_zh, sp3_en) = c
            sp1_dz = sp1_de = sp2_dz = sp2_de = sp3_dz = sp3_de = ""

        out_file = OUTPUT_DIR / f"{bid}.json"
        meta = load_existing_metadata(out_file)

        # Signature
        sig_row = cur.execute(
            "SELECT title_zh, title_en, desc_zh, pua_icon FROM character_abilities "
            "WHERE bot_id=? AND category='signature' ORDER BY sort_order, id LIMIT 1",
            (bid,),
        ).fetchone()
        sig_data = {
            "title_zh": (sig_row[0] or "") if sig_row else "",
            "title_en": (sig_row[1] or "") if sig_row else "",
            "desc_zh": (sig_row[2] or "") if sig_row else "",
            "pua_icon": (sig_row[3] or "").strip() if sig_row else "",
            "ui_trigger": meta["sig_ui_trigger"],
        }

        # Special attacks (multi-effect + independent flavor fields)
        specials = {}
        sp_tuples = [
            ("sp1", sp1_zh, sp1_en, sp1_dz, sp1_de, 1),
            ("sp2", sp2_zh, sp2_en, sp2_dz, sp2_de, 2),
            ("sp3", sp3_zh, sp3_en, sp3_dz, sp3_de, 3),
        ]
        for cat, nz, ne, dz, de, idx in sp_tuples:
            eff_rows = cur.execute(
                "SELECT title_zh, title_en, desc_zh, pua_icon FROM character_abilities "
                "WHERE bot_id=? AND category=? ORDER BY sort_order, id",
                (bid, cat),
            ).fetchall()
            effects = [
                {
                    "title_zh": r[0] or "",
                    "title_en": r[1] or "",
                    "desc_zh": r[2] or "",
                    "pua_icon": (r[3] or "").strip(),
                }
                for r in eff_rows
            ]
            specials[cat] = {
                "name_zh": nz or (effects[0]["title_zh"] if effects else ""),
                "name_en": ne or (effects[0]["title_en"] if effects else ""),
                "desc_zh": effects[0]["desc_zh"] if effects else "",
                "pua_icon": effects[0]["pua_icon"] if effects else "",
                "ui_trigger": f"onSpecial{idx}Hit",
                "effects": effects,
                "flavor_zh": dz or "",
                "flavor_en": de or "",
            }

        # Basic & Game abilities (dual-track)
        ab_rows = cur.execute(
            "SELECT category, title_zh, title_en, desc_zh, pua_icon FROM character_abilities "
            "WHERE bot_id=? AND category IN ('basic', 'passive') ORDER BY sort_order, id",
            (bid,),
        ).fetchall()
        basic_abilities = []
        game_abilities = []
        for ab_cat, t_zh, t_en, d_zh, p_icon in ab_rows:
            tz = t_zh or ""
            if not tz or "基础特长" in tz:
                continue
            item = {
                "title_zh": tz,
                "title_en": t_en or "",
                "desc_zh": d_zh or "",
                "pua_icon": (p_icon or "").strip(),
            }
            # Preserve existing dual-track bucket when file already had one
            is_basic = (tz in meta["basic_titles"]) if meta["has_dual_track"] else (ab_cat == "basic")
            if is_basic:
                bm = meta["basic_meta"].get(tz, {})
                item.update(bm)
                basic_abilities.append(item)
            else:
                gm = meta["game_meta"].get(tz, {})
                item["ui_trigger"] = gm.get("ui_trigger") or tz
                if "show_on_main_screen" in gm:
                    item["show_on_main_screen"] = gm["show_on_main_screen"]
                game_abilities.append(item)

        # Synergies
        syn_rows = cur.execute(
            "SELECT title_zh, title_en, desc_zh, pua_icon, synergy_bots FROM character_abilities "
            "WHERE bot_id=? AND category='synergy' ORDER BY sort_order, id",
            (bid,),
        ).fetchall()
        synergies = []
        for s_zh, s_en, sd_zh, sp_icon, sb_json in syn_rows:
            try:
                b_heroes = json.loads(sb_json) if sb_json else []
            except Exception:
                b_heroes = []
            synergies.append({
                "title_zh": s_zh or "",
                "title_en": s_en or "",
                "desc_zh": sd_zh or "",
                "pua_icon": (sp_icon or "").strip(),
                "bonus_heroes": b_heroes if isinstance(b_heroes, list) else [],
            })

        bot_payload = {
            "bot_id": bid,
            "name_zh": name_zh or "",
            "name_en": name_en or "",
            "faction": faction or "",
            "class": bot_class or "",
            "signature": sig_data,
            "special_attacks": specials,
            "basic_abilities": basic_abilities,
            "game_abilities": game_abilities,
            "synergies": synergies,
        }
        out_file.write_text(json.dumps(bot_payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        exported += 1

    conn.close()
    print(f"Successfully exported {exported} dual-track bots to {OUTPUT_DIR}")


if __name__ == "__main__":
    export_all()

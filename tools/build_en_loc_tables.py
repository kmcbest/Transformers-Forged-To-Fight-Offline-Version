#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Build English custom localization tables for dynamic in-game language switching:
  - Server/data/museum_custom_strings_en.txt  (ID_SPECIAL_ATTACK_*, ID_UI_STAT_ATTRIBUTE_TRIGGER_SUBTITLE_*, etc.)
  - Server/data/i18n_zh_to_en.tsv             (zh -> en lookup used by TftfMuseumOverlay.TryLocalize for statModAppears)
Sources (all local, no external repo required):
  - Server/tftf_database.db (1,497 title_en + 1,142 desc_en + sp{1,2,3}_name_en + sp{1,2,3}_desc_en)
  - Server/character_data/*.json
  - Server/data/bot_names.json
  - Common combat buff/debuff/status terms
"""
import sys
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import json
import re
import sqlite3
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
ZH_RE = re.compile(r"[\u4e00-\u9fff]")

TRIGGER_SUBTITLE_EN = {
    "none": "PASSIVE",
    "always": "PASSIVE",
    "onstart": "START OF FIGHT",
    "onintrostart": "START OF FIGHT",
    "onhit": "ON HIT",
    "onplayerstateenter": "ON STATE",
    "onspecialactivate": "SPECIAL ATTACKS",
    "onspecial1activate": "SPECIAL 1",
    "onspecial1hit": "SPECIAL 1",
    "onspecial2activate": "SPECIAL 2",
    "onspecial2hit": "SPECIAL 2",
    "onspecial3activate": "SPECIAL 3",
    "onspecial3hit": "SPECIAL 3",
    "onspecial3expiry": "SPECIAL 3",
    "onheavyhit": "HEAVY ATTACK",
    "oncrit": "CRITICAL HIT",
    "ondash": "DASH",
    "onblock": "BLOCK",
}

COMMON_TERMS = {
    # Buffs / Debuffs / Callouts
    "流血": "Bleed",
    "燃烧": "Burn",
    "震击": "Shock",
    "破甲": "Armor Break",
    "护甲增益": "Armor Up",
    "护甲穿透": "Armor Piercing",
    "护甲": "Armor",
    "眩晕": "Stun",
    "目眩": "Daze",
    "净化": "Purify",
    "驱散": "Nullify",
    "规避": "Evade",
    "近战规避": "Melee Evade",
    "远程规避": "Ranged Evade",
    "不可阻挡": "Unstoppable",
    "不可防御": "Unblockable",
    "能量获取": "Power Gain",
    "能量流失": "Power Leak",
    "能量锁定": "Power Lock",
    "能量燃烧": "Power Burn",
    "能量窃取": "Power Steal",
    "能量功率": "Power Rate",
    "暴击率增益": "Crit Rate Buff",
    "暴击伤害增益": "Crit Damage Buff",
    "暴击几率": "Crit Rate",
    "暴击伤害": "Crit Damage",
    "暴击降低": "Crit Rate Down",
    "暴击": "Critical",
    "攻击增益": "Attack Buff",
    "攻击降低": "Attack Down",
    "攻击力": "Attack",
    "近战增益": "Melee Buff",
    "远程增益": "Ranged Buff",
    "修复阻止": "Heal Block",
    "维修": "Repair",
    "自我修复": "Self-Repair",
    "再生": "Regeneration",
    "护盾": "Shield",
    "力场护盾": "Force Shield",
    "抵抗": "Resistance",
    "物理抗性": "Physical Resistance",
    "能量抗性": "Energy Resistance",
    "酸蚀": "Acid",
    "逆火": "Backfire",
    "失明": "Blind",
    "干扰": "Disrupt",
    "狂暴": "Frenzy",
    "追猎": "Hunt",
    "无尽怒火": "Endless Fury",
    "减伤护盾": "Damage Shield",
    "能量晶体护盾": "Crystal Shield",
    "重击远程穿透": "Heavy Range Immune",
    "特殊伤害": "Special Damage",
    "被动": "Passive",
    "重击": "Heavy",
    "特殊攻击1": "Special 1",
    "特殊攻击2": "Special 2",
    "特殊攻击3": "Special 3",
    "战斗开始": "Start of Fight",
    "命中时": "On Hit",
    "状态触发": "On State",
    "暴击时": "On Crit",
    "冲刺": "Dash",
    "格挡": "Block",
    "完美": "PERFECT",
    "任务": "MISSION",
    "已探索": "EXPLORED",
    # Official 6 classes (standard zh -> en)
    "侦查": "Scout",
    "战士": "Warrior",
    "斗士": "Brawler",
    "战术": "Tactician",
    "爆破": "Demolitions",
    "科技": "Tech",
    # Common bot shop & store labels
    "机器人": "BOTS",
    "修复套件": "Repair Kit",
    "小队修复套件": "Team Repair Kit",
    "复活套件": "Revive Kit",
    "机器人货币": "Bot Chips",
    "3星机器人水晶": "3-Star Bot Crystal",
    "4星机器人水晶": "4-Star Bot Crystal",
    "5星机器人水晶": "5-Star Bot Crystal",
    "高等机器人水晶": "Premium Bot Crystal",
    "斗士机器人水晶": "Brawler Bot Crystal",
    "爆破机器人水晶": "Demolitions Bot Crystal",
    "侦查机器人水晶": "Scout Bot Crystal",
    "战术机器人水晶": "Tactician Bot Crystal",
    "科技机器人水晶": "Tech Bot Crystal",
    "战士机器人水晶": "Warrior Bot Crystal",
    "猛兽侠水晶": "Beast Wars Crystal",
    "G1 世代水晶": "G1 Bot Crystal",
    "电影水晶": "Movie Bot Crystal",
    "3星通用觉醒程序": "3-Star Generic Awakening Program",
    "4星通用觉醒程序": "4-Star Generic Awakening Program",
    "3星通用招牌升级程序": "3-Star Generic Signature Upgrade",
    "4星通用招牌升级程序": "4-Star Generic Signature Upgrade",
}


def clean_desc(text: str) -> str:
    if not text:
        return ""
    kept = []
    for line in str(text).splitlines():
        s = line.strip()
        if s.startswith("//"):
            continue
        if "//" in line:
            line = line.split("//", 1)[0].rstrip()
        kept.append(line)
    return "\n".join(kept).strip()


def esc_tsv(s: str) -> str:
    return s.replace("\r\n", "\n").replace("\r", "\n").replace("\t", " ").replace("\n", "\\n").strip()


def has_zh(s: str) -> bool:
    return bool(s and ZH_RE.search(s))


def is_bad_en(e: str) -> bool:
    return ("{var_" in e) or ("<s>" in e) or ("</s>" in e) or ("//" in e)


def add_pair(zh_to_en: dict, zh: str, en: str) -> None:
    if not zh or not en:
        return
    z = zh.strip()
    e = en.strip()
    if not z or not e or not has_zh(z):
        return
    if is_bad_en(e):
        return
    if z not in zh_to_en:
        zh_to_en[z] = e


def main() -> None:
    en_kv: dict[str, str] = {}
    zh_to_en: dict[str, str] = {}

    for z, e in COMMON_TERMS.items():
        add_pair(zh_to_en, z, e)
        # Also map "<term>生效中" pause long strings automatically
        add_pair(zh_to_en, f"{z}生效中", f"{e} Active")

    # Trigger subtitle keys (English)
    for trig_key, en_label in TRIGGER_SUBTITLE_EN.items():
        en_kv[f"ID_UI_STAT_ATTRIBUTE_TRIGGER_SUBTITLE_{trig_key.upper()}"] = en_label

    # Bot names
    bn_path = REPO / "Server" / "data" / "bot_names.json"
    if bn_path.exists():
        bn = json.loads(bn_path.read_text(encoding="utf-8"))
        for bid, rec in bn.items():
            if isinstance(rec, dict):
                add_pair(zh_to_en, rec.get("zh", ""), rec.get("en", ""))

    # SQLite characters & character_abilities
    db_path = REPO / "Server" / "tftf_database.db"
    if db_path.exists():
        conn = sqlite3.connect(str(db_path))
        cur = conn.cursor()
        cur.execute("""
            SELECT bot_id, name_zh, name_en, desc_zh, desc_en,
                   sp1_name_zh, sp1_name_en, sp2_name_zh, sp2_name_en, sp3_name_zh, sp3_name_en,
                   sp1_desc_zh, sp1_desc_en, sp2_desc_zh, sp2_desc_en, sp3_desc_zh, sp3_desc_en
            FROM characters
        """)
        for row in cur.fetchall():
            (bid, n_zh, n_en, d_zh, d_en,
             s1n_zh, s1n_en, s2n_zh, s2n_en, s3n_zh, s3n_en,
             s1d_zh, s1d_en, s2d_zh, s2d_en, s3d_zh, s3d_en) = row
            add_pair(zh_to_en, n_zh or "", n_en or "")
            add_pair(zh_to_en, d_zh or "", d_en or "")

            full_stem = str(bid).upper()
            short_stem = full_stem if str(bid).startswith("sharkticon_gs_") else (full_stem[:full_stem.rfind("_")] if "_" in full_stem else full_stem)

            for i, (nz, ne, dz, de) in enumerate([
                (s1n_zh, s1n_en, s1d_zh, s1d_en),
                (s2n_zh, s2n_en, s2d_zh, s2d_en),
                (s3n_zh, s3n_en, s3d_zh, s3d_en),
            ]):
                if ne and str(ne).strip():
                    clean_ne = str(ne).replace("\t", " ").replace("\n", " ").strip()
                    en_kv[f"ID_SPECIAL_ATTACK_{short_stem}_{i}"] = clean_ne
                    en_kv[f"ID_SPECIAL_ATTACK_{full_stem}_{i}"] = clean_ne
                    add_pair(zh_to_en, nz or "", clean_ne)
                if de and str(de).strip():
                    clean_de = str(de).replace("\t", " ").replace("\n", " ").strip()
                    en_kv[f"ID_SPECIAL_ATTACK_DESCRIPTION_{short_stem}_{i}"] = clean_de
                    en_kv[f"ID_SPECIAL_ATTACK_DESCRIPTION_{full_stem}_{i}"] = clean_de
                    add_pair(zh_to_en, dz or "", clean_de)

        cur.execute("SELECT title_zh, title_en, desc_zh, desc_en FROM character_abilities")
        for tz, te, dz, de in cur.fetchall():
            add_pair(zh_to_en, tz or "", te or "")
            add_pair(zh_to_en, f"{tz or ''}生效中", f"{te or ''} Active")
            cz = clean_desc(dz or "")
            ce = clean_desc(de or "")
            if cz and ce:
                add_pair(zh_to_en, cz, ce)
                # Also map raw (uncleaned) desc_zh just in case
                if (dz or "").strip() != cz:
                    add_pair(zh_to_en, (dz or "").strip(), ce)
        conn.close()

    # Also scan Server/character_data/*.json for any additional title/desc pairs
    cd_dir = REPO / "Server" / "character_data"
    if cd_dir.is_dir():
        for jp in sorted(cd_dir.glob("*.json")):
            try:
                doc = json.loads(jp.read_text(encoding="utf-8"))
            except Exception:
                continue
            sig = doc.get("signature")
            if isinstance(sig, dict):
                add_pair(zh_to_en, sig.get("title_zh", ""), sig.get("title_en", ""))
                add_pair(zh_to_en, clean_desc(sig.get("desc_zh", "")), clean_desc(sig.get("desc_en", "")))
            for ab in (doc.get("abilities") or []):
                if isinstance(ab, dict):
                    add_pair(zh_to_en, ab.get("title_zh", ""), ab.get("title_en", ""))
                    add_pair(zh_to_en, clean_desc(ab.get("desc_zh", "")), clean_desc(ab.get("desc_en", "")))

    # Merge curated extra zh->en overrides (battle Buff/pause tooltips, custom appearances, etc.)
    extra_path = REPO / "Server" / "data" / "i18n_extra_zh_to_en.tsv"
    if extra_path.exists():
        for raw in extra_path.read_text(encoding="utf-8").splitlines():
            if "\t" not in raw:
                continue
            k, v = raw.split("\t", 1)
            k = k.replace("\\n", "\n").strip()
            v = v.replace("\\n", "\n").strip()
            if k and v and not is_bad_en(v):
                zh_to_en[k] = v

    bad_out = [k for k, v in zh_to_en.items() if is_bad_en(v)]
    if bad_out:
        raise RuntimeError(f"Quality gate failed: {len(bad_out)} entries still contain bad tokens ({{var_}}/<s>///): {bad_out[:3]}")

    out_en = REPO / "Server" / "data" / "museum_custom_strings_en.txt"
    out_en.write_text("\n".join(f"{k}\t{en_kv[k]}" for k in sorted(en_kv.keys())) + "\n", encoding="utf-8")

    out_map = REPO / "Server" / "data" / "i18n_zh_to_en.tsv"
    out_map.write_text("\n".join(f"{esc_tsv(k)}\t{esc_tsv(v)}" for k, v in sorted(zh_to_en.items())) + "\n", encoding="utf-8")

    print(f"[OK] {out_en.name}: {len(en_kv)} English custom keys")
    print(f"[OK] {out_map.name}: {len(zh_to_en)} zh->en lookup entries")


if __name__ == "__main__":
    main()

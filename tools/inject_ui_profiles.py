#!/usr/bin/env python3
"""Inject reverse-eng character_profiles (abilities, signatures, synergies) into prebaked loginData JSONs,
export Server/data/ui_profiles.json for fast /bcg/getUserData, and export museum_custom_strings.txt
for 28 Museum-exclusive bots' special attack names/descriptions.
Reads E:\\Agent\\TFTF\\Server\\character_profiles.py & assets\\xlate\\custom_special_attacks.json READ-ONLY.
"""
import json
import sys
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

REPO = Path(__file__).resolve().parent.parent
REV_ROOT = next((p for p in (Path(r"E:\Agent\TFTF"), Path(r"d:\Agent\tftf")) if p.is_dir()), Path(r"E:\Agent\TFTF"))
REV_SERVER = REV_ROOT / "Server"
REV_XLATE = REV_ROOT / "assets" / "xlate" / "custom_special_attacks.json"

sys.path.insert(0, str(REV_SERVER))
import character_profiles  # type: ignore

character_profiles._init_profiles()

all_profile_mods = dict(character_profiles.get_profile_stat_modifiers())
all_appears = dict(character_profiles.get_profile_stat_mod_appears())
all_synergies = character_profiles.build_all_synergy_bonuses(lang="zh")
local_sig_ids: dict[str, str] = {}
local_ui_mod_ids: dict[str, list[str]] = {}

TRIGGER_SUBTITLE_ZH = {
    "none": "被动",
    "always": "被动",
    "onstart": "战斗开始",
    "onhit": "命中时",
    "onplayerstateenter": "状态触发",
    "onspecial1activate": "特殊攻击1",
    "onspecial1hit": "特殊攻击1",
    "onspecial2activate": "特殊攻击2",
    "onspecial2hit": "特殊攻击2",
    "onspecial3activate": "特殊攻击3",
    "onspecial3hit": "特殊攻击3",
    "onheavyhit": "重击",
    "oncrit": "暴击时",
    "ondash": "冲刺",
    "onblock": "格挡",
}


def _clean_desc(text: str) -> str:
    if not text:
        return ""
    kept = []
    for line in str(text).splitlines():
        s = line.strip()
        if s.startswith("//"):
            continue
        if "//" in line:
            line = line.split("//", 1)[0].rstrip()
        if line.strip():
            kept.append(line)
    return "\n".join(kept).strip()


def _pua_glyph(hex_str: str) -> str:
    s = (hex_str or "").strip()
    if not s:
        return ""
    try:
        return chr(int(s, 16))
    except Exception:
        return ""


def _map_ui_trigger(raw: str) -> str:
    t = (raw or "").strip()
    if not t:
        return "被动"
    return TRIGGER_SUBTITLE_ZH.get(t.lower(), t)


LOCAL_AUTHORITATIVE_BOTS = {"starsaber_gs_leader2014"}


def build_local_character_data_fallbacks() -> None:
    """Fill UI profiles from local Server/character_data/*.json for bots missing in external character_profiles."""
    char_dir = REPO / "Server" / "character_data"
    if not char_dir.is_dir():
        return
    added_bots = []
    for jp in sorted(char_dir.glob("*.json")):
        try:
            doc = json.loads(jp.read_text(encoding="utf-8"))
        except Exception:
            continue
        bid = str(doc.get("bot_id") or doc.get("bid") or jp.stem).strip()
        if not bid:
            continue
        force_local = bid in LOCAL_AUTHORITATIVE_BOTS
        has_sig = (not force_local) and bool(character_profiles.get_bot_sig_mod_id(bid))
        has_ui = (not force_local) and bool(character_profiles._BOT_UI_MOD_IDS.get(bid))
        if has_sig and has_ui:
            continue

        # 1. Signature
        if not has_sig:
            sig = doc.get("signature")
            if isinstance(sig, dict) and (sig.get("title_zh") or sig.get("desc_zh")):
                sig_id = f"sig_{bid}"
                ap_id = f"appr_{sig_id}"
                title = str(sig.get("title_zh") or sig.get("title_en") or "招牌能力").strip()
                desc = _clean_desc(sig.get("desc_zh") or sig.get("desc_en") or "")
                uit = _map_ui_trigger(sig.get("ui_trigger") or "none")
                all_profile_mods[sig_id] = {
                    "id": sig_id,
                    "AppearanceID": ap_id,
                    "Type": "combat",
                    "t": "combat",
                    "d": 0.0,
                    "m": 0.0,
                    "p": 1.0,
                    "tr": ["always"],
                    "uit": [uit],
                    "a": [ap_id],
                    "au": [],
                    "rh": 0.0,
                    "ra": 0.0,
                }
                all_appears[ap_id] = {
                    "id": ap_id,
                    "a": title,
                    "s": title,
                    "ss": desc,
                    "l": desc,
                    "t": _pua_glyph(sig.get("pua_icon") or "E503"),
                    "tc": "F59E0B",
                    "gt": "F59E0B",
                    "gb": "B45309",
                }
                local_sig_ids[bid] = sig_id

        # 2. Special attack UI cards + Abilities
        if not has_ui:
            ui_list: list[str] = []
            sp_map = doc.get("special_attacks") or {}
            for sp_idx, spk in enumerate(("sp1", "sp2", "sp3"), start=1):
                sp = sp_map.get(spk)
                if not isinstance(sp, dict):
                    continue
                effects = sp.get("effects")
                if not isinstance(effects, list) or not effects:
                    if sp.get("desc_zh") or sp.get("name_zh"):
                        effects = [{"title_zh": sp.get("name_zh", ""), "desc_zh": sp.get("desc_zh", ""), "pua_icon": sp.get("pua_icon", "")}]
                    else:
                        effects = []
                default_trig = f"特殊攻击{sp_idx}"
                for ef_idx, ef in enumerate(effects):
                    if not isinstance(ef, dict):
                        continue
                    mid = f"sp_ui_{bid}_{sp_idx}_{ef_idx}"
                    ap_id = f"appr_{mid}"
                    title = str(ef.get("title_zh") or ef.get("title_en") or default_trig).strip()
                    desc = _clean_desc(ef.get("desc_zh") or ef.get("desc_en") or "")
                    all_profile_mods[mid] = {
                        "id": mid,
                        "AppearanceID": ap_id,
                        "Type": "combat",
                        "t": "combat",
                        "d": 0.0,
                        "m": 0.0,
                        "p": 1.0,
                        "tr": [f"onSpecial{sp_idx}Hit"],
                        "uit": [default_trig],
                        "a": [ap_id],
                        "au": [],
                        "rh": 0.0,
                        "ra": 0.0,
                    }
                    all_appears[ap_id] = {
                        "id": ap_id,
                        "a": title,
                        "s": "",
                        "ss": "",
                        "l": desc,
                        "t": _pua_glyph(ef.get("pua_icon") or sp.get("pua_icon") or ""),
                        "tc": "38BDF8",
                        "gt": "38BDF8",
                        "gb": "0284C7",
                    }
                    ui_list.append(mid)

            abilities = doc.get("abilities") or []
            for ab_idx, ab in enumerate(abilities):
                if not isinstance(ab, dict):
                    continue
                mid = f"ability_{bid}_{ab_idx}"
                ap_id = f"appr_{mid}"
                title = str(ab.get("title_zh") or ab.get("title_en") or "").strip()
                desc = _clean_desc(ab.get("desc_zh") or ab.get("desc_en") or "")
                if not title and not desc:
                    continue
                show_main = bool(ab.get("show_on_main_screen", ab.get("category") == "basic"))
                uit = "none" if show_main else _map_ui_trigger(ab.get("ui_trigger") or title or "none")
                all_profile_mods[mid] = {
                    "id": mid,
                    "AppearanceID": ap_id,
                    "Type": "combat",
                    "t": "combat",
                    "d": 0.0,
                    "m": 0.0,
                    "p": 1.0,
                    "tr": [] if show_main else [uit],
                    "uit": [uit],
                    "a": [ap_id],
                    "au": [],
                    "rh": 0.0,
                    "ra": 0.0,
                }
                all_appears[ap_id] = {
                    "id": ap_id,
                    "a": title,
                    "s": title if show_main else "",
                    "ss": desc if show_main else "",
                    "l": "" if show_main else desc,
                    "t": _pua_glyph(ab.get("pua_icon") or ""),
                    "tc": "38BDF8",
                    "gt": "38BDF8",
                    "gb": "0284C7",
                }
                ui_list.append(mid)

            if ui_list:
                local_ui_mod_ids[bid] = ui_list

        if bid in local_sig_ids or bid in local_ui_mod_ids:
            added_bots.append(bid)

    if added_bots:
        print(f"[OK] Built local character_data fallback profiles for {len(added_bots)} bots: {', '.join(added_bots)}")


build_local_character_data_fallbacks()


def base_bid(bid: str) -> str:
    for suf in ("_1s", "_2s", "_3s", "_4s"):
        if bid.endswith(suf) and len(bid) > 3:
            return bid[:-3]
    return bid


def inject_login_json(path: Path) -> None:
    if not path.exists():
        print(f"[SKIP] {path} not found")
        return
    doc = json.loads(path.read_text(encoding="utf-8"))
    res = doc.get("result")
    if not isinstance(res, dict):
        raise RuntimeError(f"Invalid loginData envelope in {path}")

    stat_mods = res.setdefault("statMods", {})
    stat_appears = res.setdefault("statModAppears", {})
    synergies = res.setdefault("synergyBonuses", {})
    blueprints = res.get("blueprints", {})
    heroes = res.get("heroes", {})

    stat_mods.update(all_profile_mods)
    stat_appears.update(all_appears)
    synergies.update(all_synergies)

    bp_updated = 0
    for bid, bp in blueprints.items():
        if not isinstance(bp, dict) or bp.get("et") != "bot":
            continue
        cbid = base_bid(bid)
        sb = character_profiles.get_bot_synergy_ids(cbid)
        if sb:
            bp["sb"] = sb
            bp["synergy_bonuses"] = sb
            bp_updated += 1

    hero_updated = 0
    for bid, ranks in heroes.items():
        if not isinstance(ranks, dict):
            continue
        cbid = base_bid(bid)
        sig_id = local_sig_ids.get(cbid) if cbid in LOCAL_AUTHORITATIVE_BOTS else (character_profiles.get_bot_sig_mod_id(cbid) or local_sig_ids.get(cbid))
        ui_ids = local_ui_mod_ids.get(cbid, []) if cbid in LOCAL_AUTHORITATIVE_BOTS else (character_profiles._BOT_UI_MOD_IDS.get(cbid) or local_ui_mod_ids.get(cbid, []))
        for _r, rec in ranks.items():
            if not isinstance(rec, dict):
                continue
            if sig_id:
                rec["sig_mods"] = [sig_id]
            if ui_ids:
                existing = rec.get("stat_mods") or []
                merged = list(existing)
                for mid in ui_ids:
                    if mid not in merged:
                        merged.append(mid)
                rec["stat_mods"] = merged
            hero_updated += 1

    path.write_text(json.dumps(doc, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(
        f"[OK] {path.name}: +{len(all_profile_mods)} profile_mods, "
        f"+{len(all_appears)} appears, +{len(all_synergies)} synergies, "
        f"bp_sb={bp_updated}, hero_ranks={hero_updated} ({path.stat().st_size}B)"
    )


def export_ui_profiles() -> None:
    out_path = REPO / "Server" / "data" / "ui_profiles.json"
    profiles = {}
    all_bids = set(character_profiles._SIG_MODS.keys()) | set(character_profiles._BOT_UI_MOD_IDS.keys())
    # Keys in _SIG_MODS are "sig_<bid>"; collect from both
    canon_bids = set(character_profiles._BOT_UI_MOD_IDS.keys()) | set(local_ui_mod_ids.keys()) | set(local_sig_ids.keys())
    for k in character_profiles._SIG_MODS.keys():
        if k.startswith("sig_"):
            canon_bids.add(k[4:])
    for cbid in sorted(canon_bids):
        sig_id = local_sig_ids.get(cbid) if cbid in LOCAL_AUTHORITATIVE_BOTS else (character_profiles.get_bot_sig_mod_id(cbid) or local_sig_ids.get(cbid))
        ui_ids = local_ui_mod_ids.get(cbid, []) if cbid in LOCAL_AUTHORITATIVE_BOTS else (character_profiles._BOT_UI_MOD_IDS.get(cbid) or local_ui_mod_ids.get(cbid, []))
        if sig_id or ui_ids:
            profiles[cbid] = {
                "sig": [sig_id] if sig_id else [],
                "ui": ui_ids or [],
            }
    out_path.write_text(json.dumps(profiles, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"[OK] {out_path.name}: {len(profiles)} bots ({out_path.stat().st_size}B)")


def export_custom_strings() -> None:
    out_path = REPO / "Server" / "data" / "museum_custom_strings.txt"
    kv: dict[str, str] = {}
    if REV_XLATE.exists():
        raw = json.loads(REV_XLATE.read_text(encoding="utf-8"))
        entries = {}
        if isinstance(raw, dict):
            for k, v in raw.items():
                if isinstance(v, dict) and "specials" in v:
                    entries[k] = v
                elif isinstance(v, dict):
                    for k2, v2 in v.items():
                        if isinstance(v2, dict) and "specials" in v2:
                            entries[k2] = v2
        for bid, rec in sorted(entries.items()):
            if bid.startswith("sharkticon_gs_"):
                stem = bid.upper()
            else:
                idx = bid.rfind("_")
                stem = bid[:idx].upper() if idx > 0 else bid.upper()
            specs = rec.get("specials") or []
            for i, sp in enumerate(specs[:3]):
                name = str(sp.get("name") or "").replace("\t", " ").replace("\n", " ").strip()
                desc = str(sp.get("desc") or "").replace("\t", " ").replace("\n", " ").strip()
                if name:
                    kv[f"ID_SPECIAL_ATTACK_{stem}_{i}"] = name
                if desc:
                    kv[f"ID_SPECIAL_ATTACK_DESCRIPTION_{stem}_{i}"] = desc

    # Overlay authoritative special_attacks.sp{1,2,3}.{name_zh,flavor_zh} from Server/character_data/*.json
    char_dir = REPO / "Server" / "character_data"
    flavor_applied = 0
    if char_dir.is_dir():
        for jp in sorted(char_dir.glob("*.json")):
            try:
                doc = json.loads(jp.read_text(encoding="utf-8"))
            except Exception:
                continue
            bid = str(doc.get("bid") or jp.stem).strip()
            if not bid:
                continue
            full_stem = bid.upper()
            if bid.startswith("sharkticon_gs_"):
                short_stem = full_stem
            else:
                idx = bid.rfind("_")
                short_stem = bid[:idx].upper() if idx > 0 else full_stem
            sp_map = doc.get("special_attacks") or {}
            for i, spk in enumerate(("sp1", "sp2", "sp3")):
                sp = sp_map.get(spk)
                if not isinstance(sp, dict):
                    continue
                name = str(sp.get("name_zh") or "").replace("\t", " ").replace("\n", " ").strip()
                flavor = str(sp.get("flavor_zh") or "").replace("\t", " ").replace("\n", " ").strip()
                if name:
                    kv[f"ID_SPECIAL_ATTACK_{short_stem}_{i}"] = name
                    kv[f"ID_SPECIAL_ATTACK_{full_stem}_{i}"] = name
                if flavor:
                    kv[f"ID_SPECIAL_ATTACK_DESCRIPTION_{short_stem}_{i}"] = flavor
                    kv[f"ID_SPECIAL_ATTACK_DESCRIPTION_{full_stem}_{i}"] = flavor
                    flavor_applied += 1

    # Localize all ASCII trigger subtitle keys so detail popups never show NONE / ONSPECIAL2HIT etc.
    for trig_key, zh_label in TRIGGER_SUBTITLE_ZH.items():
        kv[f"ID_UI_STAT_ATTRIBUTE_TRIGGER_SUBTITLE_{trig_key.upper()}"] = zh_label

    lines = [f"{k}\t{kv[k]}" for k in sorted(kv.keys())]
    out_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"[OK] {out_path.name}: {len(lines)} localized special attack lines ({flavor_applied} flavor_zh overlaid)")


def main() -> None:
    inject_login_json(REPO / "Server" / "responses" / "GET__bcg_getLoginData_museum.json")
    inject_login_json(REPO / "Server" / "responses" / "GET__bcg_getLoginData_progression.json")
    export_ui_profiles()
    export_custom_strings()


if __name__ == "__main__":
    main()

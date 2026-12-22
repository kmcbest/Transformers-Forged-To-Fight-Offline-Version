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

all_profile_mods = character_profiles.get_profile_stat_modifiers()
all_appears = character_profiles.get_profile_stat_mod_appears()
all_synergies = character_profiles.build_all_synergy_bonuses(lang="zh")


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
        sig_id = character_profiles.get_bot_sig_mod_id(cbid)
        ui_ids = character_profiles._BOT_UI_MOD_IDS.get(cbid, [])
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
    canon_bids = set(character_profiles._BOT_UI_MOD_IDS.keys())
    for k in character_profiles._SIG_MODS.keys():
        if k.startswith("sig_"):
            canon_bids.add(k[4:])
    for cbid in sorted(canon_bids):
        sig_id = character_profiles.get_bot_sig_mod_id(cbid)
        ui_ids = character_profiles._BOT_UI_MOD_IDS.get(cbid, [])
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

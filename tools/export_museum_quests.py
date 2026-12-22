#!/usr/bin/env python3
"""Export reverse-eng Museum Edition Special Missions (1.1.3-1.1.7), Museum quest-list,
and Museum offline Arena events_refresh from E:\\Agent\\TFTF\\Server\\gamedata.py (read-only).
"""
import argparse
import json
import os
import sys
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

REPO = Path(__file__).resolve().parent.parent


def _resolve_rev_server() -> Path:
    env_p = os.environ.get("TFTF_REV_SERVER", "").strip()
    candidates = [Path(env_p)] if env_p else []
    candidates += [REPO.parent / "tftf" / "Server", Path(r"E:\Agent\TFTF\Server")]
    for c in candidates:
        if (c / "gamedata.py").is_file():
            return c
    raise FileNotFoundError(f"Could not find reverse-eng gamedata.py in: {[str(c) for c in candidates]}")


REV_SERVER = _resolve_rev_server()
COMPILED_DIR = REPO / "Server" / "data" / "stories_compiled"
RESP_DIR = REPO / "Server" / "responses"

sys.path.insert(0, str(REV_SERVER))
import gamedata as rev_gd  # type: ignore

SPECIAL_QIDS = ("1.1.3", "1.1.4", "1.1.5", "1.1.6", "1.1.7")
ENC_MAPS = {
    "1.1.3": rev_gd.MENASOR_ENCOUNTERS,
    "1.1.4": rev_gd.SUPREME_OPTIMUS_ENCOUNTERS,
    "1.1.5": rev_gd.MATRIX_WAR_ENCOUNTERS,
    "1.1.6": rev_gd.FEMBOTS_ENCOUNTERS,
    "1.1.7": rev_gd.SEEKER_PICNIC_ENCOUNTERS,
}


def export_special_compiled() -> None:
    COMPILED_DIR.mkdir(parents=True, exist_ok=True)
    for idx, qid in enumerate(SPECIAL_QIDS, start=2):
        qmap = rev_gd.build_quest_map(qid)
        tiles = list(rev_gd.quest_walkable_tiles(qid))
        sx, sy = rev_gd.quest_start(qid)
        enc_by_idx = ENC_MAPS[qid]
        encounters = {}
        for step_i, pos in enumerate(tiles):
            if step_i in enc_by_idx:
                key, is_final, label = enc_by_idx[step_i]
                arena = rev_gd.encounter_arena_for(qid, step_i)
                encounters[f"{pos[0]},{pos[1]}"] = {
                    "key": key,
                    "final_boss": bool(is_final),
                    "label": label,
                    "enemyLevel": 50,
                    "aiProfile": "Hard",
                    "arena": arena.get("theme", "karnak"),
                    "arenaTod": int(arena.get("todIndex", 0)),
                }

        meta = {
            "qid": qid,
            "act": 1,
            "chapter": 1,
            "chapterSlot": 1,
            "mission": idx,
            "friendlyName": rev_gd.quest_name(qid, lang="zh"),
            "description": rev_gd.quest_description(qid, lang="zh"),
            "portraitImage": "",
            "dim": int(qmap["gridDimension"]),
            "startX": int(sx),
            "startY": int(sy),
            "walkableCount": len(tiles),
            "revealed": [{"x": int(p[0]), "y": int(p[1])} for p in tiles],
            "encounters": encounters,
        }
        path_pts = qmap["pathData"][0]["path"] if qmap.get("pathData") else [{"x": int(p[0]), "y": int(p[1])} for p in tiles]
        board = {
            "dim": int(qmap["gridDimension"]),
            "walkableCount": len(tiles),
            "grid": qmap["grid"],
            "path": path_pts,
        }
        (COMPILED_DIR / f"{qid}.meta.json").write_text(json.dumps(meta, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        (COMPILED_DIR / f"{qid}.board.json").write_text(json.dumps(board, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        (COMPILED_DIR / f"{qid}.dialogue.json").write_text("{}", encoding="utf-8")
        print(f"[OK] compiled {qid} ({meta['friendlyName']}): dim={meta['dim']} tiles={len(tiles)} encounters={len(encounters)}")


def export_museum_quest_list() -> None:
    src = json.loads((RESP_DIR / "GET__quests_quest-list.mono310.json").read_text(encoding="utf-8"))
    sets = src.get("result") or []
    # Keep ONLY story_act1 (1.1.1 宿命降临), special_karmasix (1.1.2-1.1.7), and offline raid; drop AvE
    kept = []
    for s in sets:
        sid = s.get("setId")
        if sid not in ("story_act1", "special_karmasix", "raid"):
            continue
        s_copy = json.loads(json.dumps(s))
        if sid == "story_act1":
            for act in s_copy.get("acts") or []:
                act["image"] = "fightlanding/FightStoryImgLrg"
        elif sid == "special_karmasix":
            for act in s_copy.get("acts") or []:
                act["image"] = "questboard/poster_special_act"
            for ch in s_copy.get("chapters") or []:
                ch["image"] = "questboard/poster_karmasix"
        kept.append(s_copy)
    out = {"error": None, "result": kept}
    out_path = RESP_DIR / "GET__quests_quest-list_museum.json"
    out_path.write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"[OK] {out_path.name}: {[s.get('setId') for s in kept]} ({out_path.stat().st_size}B)")


def export_museum_events_refresh() -> None:
    src = json.loads((RESP_DIR / "GET__events_refresh.json").read_text(encoding="utf-8"))
    res = src.get("result") or {}
    events = res.get("events") or []
    kept = []
    for ev in events:
        if ev.get("_id") == "arena_versus" or ev.get("eventtype") == "arena":
            ev_copy = json.loads(json.dumps(ev))
            ev_copy["messaging"] = {
                "cdn": "",
                "name": "离线竞技场",
                "short": "3v3 离线机器人竞技场对决。",
                "long": "组建三人小队挑战离线竞技场，无需联网即可自由开战。",
                "banner": "",
                "banner2": "",
            }
            kept.append(ev_copy)
    out = {
        "error": None,
        "result": {
            "check": "museum-arena-v1",
            "refresh": 0,
            "cache": False,
            "events": kept,
        },
    }
    out_path = RESP_DIR / "GET__events_refresh_museum.json"
    out_path.write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"[OK] {out_path.name}: {len(kept)} offline arena event(s) ({out_path.stat().st_size}B)")


def main() -> None:
    parser = argparse.ArgumentParser(description="Export museum special missions from reverse-eng gamedata.py.")
    parser.add_argument("--special-only", action="store_true", help="Only re-export 1.1.3-1.1.7 compiled story JSONs.")
    args = parser.parse_args()
    export_special_compiled()
    if not args.special_only:
        export_museum_quest_list()
        export_museum_events_refresh()


if __name__ == "__main__":
    main()

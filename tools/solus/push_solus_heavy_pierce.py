import sys
if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8')
if hasattr(sys.stderr, 'reconfigure'):
    sys.stderr.reconfigure(encoding='utf-8')

import json
import urllib.request
from pathlib import Path

UPSTASH_URL = "https://deciding-bulldog-136761.upstash.io"
WRITE_TOKEN = "gQAAAAAAAhY5AAIgcDEyZGMwZDRhNzRlZGQ0MDI2YWM2YmI3ZDExNTc3ZjZmNA"
BOT_ID = "solus_gs"
CHAR_JSON = Path(r"d:\docforall\GitHub\kmcbest.github.io\tftfr\data\characters\solus_gs.json")

NEW_ABILITY = {
    "id": 1796780521707,
    "bot_id": BOT_ID,
    "category": "passive",
    "title_zh": "重击远程穿透",
    "title_en": "Heavy Range Immune",
    "desc_zh": "重击全程不会被远程普通攻击和远程重击击中。//对方的远程普通攻击和远程重击会直接从赛天骄身边飞过，这个过程显示一个黄色的图标，重击完成后消失。",
    "desc_en": "Immune to ranged basic and ranged heavy attacks throughout the Heavy Attack animation.",
    "pua_icon": "E518",
    "raw_data_json": '{"ui_trigger": "重击远程穿透", "show_on_main_screen": false}',
    "sort_order": 112,
    "status": "implemented",
}


def main():
    req = urllib.request.Request(
        f"{UPSTASH_URL}/get/tftf:char:{BOT_ID}",
        headers={"Authorization": f"Bearer {WRITE_TOKEN}"},
    )
    with urllib.request.urlopen(req, timeout=15) as resp:
        raw = json.loads(resp.read().decode("utf-8")).get("result")
        data = json.loads(raw) if isinstance(raw, str) else raw

    abilities = data.get("abilities", [])
    exists = any((a.get("title_zh") == "重击远程穿透") for a in abilities)
    if not exists:
        # Insert right after 震击与能量流失 (before synergy)
        insert_idx = len(abilities)
        for i, a in enumerate(abilities):
            if a.get("category") == "synergy":
                insert_idx = i
                break
        abilities.insert(insert_idx, NEW_ABILITY)
        data["abilities"] = abilities
        data["abilities_count"] = len(abilities)

        payload = json.dumps(["SET", f"tftf:char:{BOT_ID}", json.dumps(data, ensure_ascii=False)]).encode("utf-8")
        req_set = urllib.request.Request(
            f"{UPSTASH_URL}/",
            headers={"Authorization": f"Bearer {WRITE_TOKEN}", "Content-Type": "application/json"},
            data=payload,
            method="POST",
        )
        with urllib.request.urlopen(req_set, timeout=15) as resp2:
            print("Upstash SET result:", resp2.read().decode("utf-8"))
    else:
        print("Upstash already contains 重击远程穿透")

    if CHAR_JSON.parent.exists():
        CHAR_JSON.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"Updated local site JSON: {CHAR_JSON}")


if __name__ == "__main__":
    main()

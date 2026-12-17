# -*- coding: utf-8 -*-
"""Generate Server/data/upgrade_curves.json from forgeData.json + verified 1-star and 5-star R6 data."""
import json
import math
import sys
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

REPO_ROOT = Path(__file__).resolve().parent.parent
FORGE_DATA_CANDIDATES = [
    Path(r"d:\#E\Personal\kmcbest.github.io\forgeData.json"),
    REPO_ROOT / "Server" / "data" / "forgeData.json",
]
OUT_PATH = REPO_ROOT / "Server" / "data" / "upgrade_curves.json"


def load_forge_data() -> dict:
    for p in FORGE_DATA_CANDIDATES:
        if p.exists():
            return json.loads(p.read_text(encoding="utf-8"))
    raise FileNotFoundError("forgeData.json not found")


def main() -> int:
    fdata = load_forge_data()

    # 1. Per-(star, rank) XP curves: array length = 10 * rank, index 0 = 0, index L = XP from L to L+1
    xp = {
        "1": {
            # Verified from 2017 rookie video (1* Optimus Prime & Sideswipe): sum = 1,194
            "1": [0, 62, 87, 107, 124, 138, 151, 163, 176, 186],
            # L1->2 = 91 verified; extrapolated via round(91 * sqrt(k)), sum = 5,204
            "2": [0] + [round(91 * math.sqrt(k)) for k in range(1, 20)],
        }
    }

    for star in ("2", "3", "4", "5"):
        xp[star] = {}
        max_rk = int(star) + 1
        for rk in range(1, max_rk + 1):
            rk_key = str(rk)
            if rk_key in fdata.get(star, {}):
                costs = [int(x) for x in fdata[star][rk_key]["cost"]]
                xp[star][rk_key] = [0] + costs[1:]
            elif star == "5" and rk == 6:
                # 5* R1..R5 sums follow ~75k, 180k, 330k, 525k, 825k -> R6 ~1.25M via base=4088 * sqrt(k)
                xp[star][rk_key] = [0] + [round(4088 * math.sqrt(k)) for k in range(1, 60)]
            else:
                raise RuntimeError(f"Missing XP curve for {star}* R{rk}")

    # Sanity check lengths
    for star, ranks in xp.items():
        for rk, arr in ranks.items():
            assert len(arr) == 10 * int(rk), f"{star}* R{rk} len={len(arr)} != {10 * int(rk)}"

    # 2. Rank-up Gold costs (spend when evolving from `rank` -> `rank + 1`)
    rankup_gold = {
        "1": {"1": 2000},
        "2": {"1": int(fdata["2"]["2"]["cost"][0]), "2": int(fdata["2"]["3"]["cost"][0])},
        "3": {
            "1": int(fdata["3"]["2"]["cost"][0]),
            "2": int(fdata["3"]["3"]["cost"][0]),
            "3": int(fdata["3"]["4"]["cost"][0]),
        },
        "4": {
            "1": int(fdata["4"]["2"]["cost"][0]),
            "2": int(fdata["4"]["3"]["cost"][0]),
            "3": int(fdata["4"]["4"]["cost"][0]),
            "4": int(fdata["4"]["5"]["cost"][0]),
        },
        "5": {
            "1": int(fdata["5"]["2"]["cost"][0]),
            "2": int(fdata["5"]["3"]["cost"][0]),
            "3": int(fdata["5"]["4"]["cost"][0]),
            "4": int(fdata["5"]["5"]["cost"][0]),
            "5": 1148175,
        },
    }

    # 3. Rank-up Spark recipes: list of {"k": "B"|"C"|"A", "t": tier, "n": count}
    def parse_sparks(sp_dict: dict) -> list:
        order = {"B": 0, "C": 1, "A": 2}
        items = []
        for code, count in sp_dict.items():
            tier = int(code[1:-1])
            kind = code[-1]
            items.append({"k": kind, "t": tier, "n": int(count)})
        items.sort(key=lambda x: (order[x["k"]], x["t"]))
        return items

    rankup_sparks = {
        "1": {"1": [{"k": "B", "t": 1, "n": 1}]},
        "2": {
            "1": parse_sparks(fdata["2"]["2"]["sparks"]),
            "2": parse_sparks(fdata["2"]["3"]["sparks"]),
        },
        "3": {
            "1": parse_sparks(fdata["3"]["2"]["sparks"]),
            "2": parse_sparks(fdata["3"]["3"]["sparks"]),
            "3": parse_sparks(fdata["3"]["4"]["sparks"]),
        },
        "4": {
            "1": parse_sparks(fdata["4"]["2"]["sparks"]),
            "2": parse_sparks(fdata["4"]["3"]["sparks"]),
            "3": parse_sparks(fdata["4"]["4"]["sparks"]),
            "4": parse_sparks(fdata["4"]["5"]["sparks"]),
        },
        "5": {
            "1": parse_sparks(fdata["5"]["2"]["sparks"]),
            "2": parse_sparks(fdata["5"]["3"]["sparks"]),
            "3": parse_sparks(fdata["5"]["4"]["sparks"]),
            "4": parse_sparks(fdata["5"]["5"]["sparks"]),
            # Verified official R5->R6: T5B*1 + T4C*2 + T3A*3
            "5": [{"k": "B", "t": 5, "n": 1}, {"k": "C", "t": 4, "n": 2}, {"k": "A", "t": 3, "n": 3}],
        },
    }

    out = {
        "xp": xp,
        "rankup_gold": rankup_gold,
        "rankup_sparks": rankup_sparks,
    }
    OUT_PATH.write_text(json.dumps(out, separators=(",", ":")), encoding="utf-8")
    print(f"Wrote {OUT_PATH} ({OUT_PATH.stat().st_size} bytes)")
    return 0


if __name__ == "__main__":
    sys.exit(main())

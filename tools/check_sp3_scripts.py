#!/usr/bin/env python3
"""Static validator for Server/data/sp3_scripts/*.json against SP3 DSL rules and the 680 FX encyclopedia."""
import json
import sys
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

REPO = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = REPO / "Server" / "data" / "sp3_scripts"
ENCYC_PATH = REPO / "docs" / "sp3" / "sp3_encyclopedia_data.json"


def load_known_fx() -> set[str]:
    known: set[str] = set()
    if not ENCYC_PATH.is_file():
        return known
    doc = json.loads(ENCYC_PATH.read_text(encoding="utf-8"))
    for fx in doc.get("fx_catalog", []) or []:
        if isinstance(fx, dict) and fx.get("name"):
            known.add(fx["name"].lower())
    for st in doc.get("stages", []) or []:
        for fx in st.get("fx_nodes", []) or []:
            if isinstance(fx, str):
                known.add(fx.lower())
            elif isinstance(fx, dict) and fx.get("name"):
                known.add(fx["name"].lower())
    return known


def main() -> int:
    known_fx = load_known_fx()
    if not SCRIPTS_DIR.is_dir():
        print(f"[SP3 GATE] No scripts directory yet at {SCRIPTS_DIR} (0 scripts, PASS).")
        return 0

    files = sorted(SCRIPTS_DIR.glob("*.json"))
    errors: list[str] = []
    for p in files:
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
        except Exception as e:
            errors.append(f"[{p.name}] Invalid JSON: {e}")
            continue

        hits = data.get("hits")
        if hits is not None:
            if not isinstance(hits, list) or len(hits) == 0:
                errors.append(f"[{p.name}] 'hits' must be a non-empty list")
            else:
                total_dp = sum(float(h.get("dp", 0.0)) for h in hits)
                if abs(total_dp - 1.0) > 0.005:
                    errors.append(f"[{p.name}] sum(hits.dp)={total_dp:.4f}, expected 1.00")

        for idx, fx in enumerate(data.get("extra_fx") or []):
            name = (fx.get("fx") or "").strip()
            if not name:
                errors.append(f"[{p.name}] extra_fx[{idx}] missing 'fx' name")
            elif known_fx and name.lower() not in known_fx:
                print(f"  WARN [{p.name}] extra_fx[{idx}] '{name}' not in 680 FX encyclopedia (may be PrefabLib FX)")

    if errors:
        print("[SP3 GATE FAIL]")
        for e in errors:
            print("  -", e)
        return 1
    print(f"[SP3 GATE PASS] Validated {len(files)} SP3 script(s) (encyclopedia FX indexed: {len(known_fx)}).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

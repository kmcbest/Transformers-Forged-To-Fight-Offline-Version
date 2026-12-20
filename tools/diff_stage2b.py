#!/usr/bin/env python3
"""Black-box stateful parity diff between Go and Legible for Stage 2B (gacha, gamestore, inventory)."""
import json
import os
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

REPO = Path(__file__).resolve().parent.parent
GO_BIN = REPO / "build" / "go_server" / "win-amd64" / "tftf_server.exe"
LEGIBLE_BIN = REPO / "build" / "mono310" / "ShellProject" / "win" / "legible.exe"


def wait_port(port: int, timeout: float = 15.0) -> None:
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=0.3):
                return
        except OSError:
            time.sleep(0.1)
    raise RuntimeError(f"Port {port} did not open within {timeout}s")


def call_json(port: int, method: str, path: str, body: dict | None = None) -> tuple[object, float]:
    data = json.dumps(body).encode("utf-8") if body is not None else None
    headers = {"Content-Type": "application/json"} if data is not None else {}
    req = urllib.request.Request(f"http://127.0.0.1:{port}{path}", data=data, headers=headers, method=method)
    t0 = time.perf_counter()
    with urllib.request.urlopen(req, timeout=30) as resp:
        raw = resp.read().decode("utf-8")
        ms = (time.perf_counter() - t0) * 1000
        return json.loads(raw), ms


def diff_json(a, b, prefix="$", diffs=None, limit=25, tol_keys=None):
    if diffs is None:
        diffs = []
    if tol_keys is None:
        tol_keys = {"refresh", "free"}
    if len(diffs) >= limit:
        return diffs
    if type(a) is not type(b):
        if isinstance(a, (int, float)) and isinstance(b, (int, float)) and not isinstance(a, bool) and not isinstance(b, bool):
            if abs(float(a) - float(b)) < 1e-6:
                return diffs
        diffs.append(f"{prefix}: type mismatch Go={type(a).__name__}({a!r}) vs Legible={type(b).__name__}({b!r})")
        return diffs
    if isinstance(a, dict):
        ka, kb = set(a.keys()), set(b.keys())
        for k in sorted(ka - kb):
            diffs.append(f"{prefix}.{k}: extra key in Go")
        for k in sorted(kb - ka):
            diffs.append(f"{prefix}.{k}: missing key in Go")
        for k in sorted(ka & kb):
            if k in tol_keys and isinstance(a[k], int) and isinstance(b[k], int):
                if abs(a[k] - b[k]) <= 3:
                    continue
            diff_json(a[k], b[k], f"{prefix}.{k}", diffs, limit, tol_keys)
    elif isinstance(a, list):
        if len(a) != len(b):
            diffs.append(f"{prefix}: len mismatch Go={len(a)} vs Legible={len(b)}")
            return diffs
        for i, (xa, xb) in enumerate(zip(a, b)):
            diff_json(xa, xb, f"{prefix}[{i}]", diffs, limit, tol_keys)
    else:
        if isinstance(a, float) and isinstance(b, float):
            if abs(a - b) < 1e-6:
                return diffs
        if a != b:
            diffs.append(f"{prefix}: Go={a!r} vs Legible={b!r}")
    return diffs


def seed_profile(prof_dir: Path) -> None:
    prof_dir.mkdir(parents=True, exist_ok=True)
    (prof_dir / ".fakeserver-owned").write_text(
        "fte_optimus_gs_t3_2s\nratchet_gs_kabam_2s\nironhide_cin_rotf_2s\n",
        encoding="utf-8",
        newline="\n",
    )
    (prof_dir / ".fakeserver-hp").write_text(
        "T|fte_optimus_gs_t3_2s|0.4\nT|ratchet_gs_kabam_2s|0.0\nT|ironhide_cin_rotf_2s|0.6\n",
        encoding="utf-8",
        newline="\n",
    )
    (prof_dir / ".fakeserver-state").write_text(
        "S|fte_optimus_gs_t3_2s,ratchet_gs_kabam_2s,ironhide_cin_rotf_2s\nA|3.1.1\n",
        encoding="utf-8",
        newline="\n",
    )
    (prof_dir / ".fakeserver-gacha").write_text(
        "T|crystal_3star_bot|1\nT|crystal_premium_bot|10\nS|crystal_3star_bot|2500\nS|crystal_5star_bot|10500\n",
        encoding="utf-8",
        newline="\n",
    )
    (prof_dir / ".fakeserver-pvpcur").write_text("1200\n", encoding="utf-8", newline="\n")
    (prof_dir / ".fakeserver-xp").write_text("250\n", encoding="utf-8", newline="\n")


def main() -> None:
    go_port, leg_port = 18080, 18082
    with tempfile.TemporaryDirectory(prefix="tftf_diff2b_") as tmp:
        go_dir = Path(tmp) / "go_prof"
        leg_dir = Path(tmp) / "leg_prof"
        seed_profile(go_dir)
        seed_profile(leg_dir)

        go_env = os.environ.copy()
        go_env.update({
            "HTTP_PORT": str(go_port),
            "LEGIBLE_BIND": "127.0.0.1",
            "TFTF_LOG_DIR": str(go_dir),
            "TFTF_EDITION": "progression",
            "TFTF_LEGIBLE_BIN": "",
        })
        leg_env = os.environ.copy()
        leg_env.update({
            "HTTP_PORT": str(leg_port),
            "LEGIBLE_BIND": "127.0.0.1",
            "TFTF_LOG_DIR": str(leg_dir),
            "TFTF_EDITION": "progression",
        })

        go_proc = subprocess.Popen(
            [str(GO_BIN)], cwd=REPO, env=go_env,
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            creationflags=subprocess.CREATE_NEW_PROCESS_GROUP,
        )
        leg_proc = subprocess.Popen(
            [str(LEGIBLE_BIN), "run", "Server/run_local.lbl"], cwd=REPO, env=leg_env,
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            creationflags=subprocess.CREATE_NEW_PROCESS_GROUP,
        )
        try:
            wait_port(go_port)
            wait_port(leg_port)

            steps = [
                ("GET", "/autorefresh/gacha/refresh", None),
                ("GET", "/autorefresh/gamestore/refresh", None),
                ("GET", "/inventory", None),
                ("POST", "/gacha/claimfree", {"box": "free_4hour"}),
                ("POST", "/gamestore/buy", {"items": [{"pricing_id": "shard_crystal_3star_bot", "quantity": 1}]}),
                ("POST", "/gamestore/buy", {"items": [{"pricing_id": "shard_crystal_5star_bot", "quantity": 1}]}),
                ("POST", "/quests/use/3.1.1-0", {"items": [{"item_name": "repair_kit", "context": {"bid": "fte_optimus_gs_t3_2s"}}]}),
                ("POST", "/quests/use/3.1.1-0", {"items": [{"item_name": "revive_kit", "context": {"bid": "ratchet_gs_kabam_2s"}}]}),
                ("POST", "/gamestore/use", {"items": [{"item_name": "team_repair_kit"}]}),
                ("GET", "/inventory", None),
            ]
            for method, path, body in steps:
                go_res, go_ms = call_json(go_port, method, path, body)
                leg_res, leg_ms = call_json(leg_port, method, path, body)
                diffs = diff_json(go_res, leg_res)
                if diffs:
                    print(f"[FAIL] {method} {path} has {len(diffs)} diff(s):")
                    for d in diffs:
                        print("  ", d)
                    raise SystemExit(1)
                print(f"[PASS] {method} {path}: 100% JSON parity | Go={go_ms:.1f}ms vs Legible={leg_ms:.1f}ms")

            # Test live 10-spin gacha/pick on Go (random rolls; verify structure & persistence)
            pick_res, pick_ms = call_json(go_port, "POST", "/gacha/pick", {
                "box": "crystal_premium_bot",
                "payment": "token",
                "spins": 10,
            })
            assert pick_res.get("error") is None, pick_res
            assert pick_res["result"]["spins"] == 10, pick_res
            assert len(pick_res["result"]["items"]) >= 10, pick_res
            print(f"[PASS] POST /gacha/pick (10x crystal_premium_bot): Go={pick_ms:.1f}ms ({len(pick_res['result']['items'])} redeemer items)")

            print("\nALL STAGE-2B STATEFUL PARITY CHECKS PASSED!")
        finally:
            for p in (go_proc, leg_proc):
                try:
                    p.kill()
                    p.wait(timeout=5)
                except Exception:
                    pass


if __name__ == "__main__":
    main()

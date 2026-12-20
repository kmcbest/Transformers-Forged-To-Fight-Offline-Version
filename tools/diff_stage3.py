#!/usr/bin/env python3
"""Black-box stateful parity diff between Go and Legible for Stage 3 (base/* + 10x base gold + raid/*)."""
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


def call_json(port: int, method: str, path: str, body: dict | None = None) -> tuple[dict, float]:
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
        tol_keys = {"expiry", "t", "startTime", "expiryTime", "endTime", "time", "ts", "version"}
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
                if abs(a[k] - b[k]) <= 10:
                    continue
            diff_json(a[k], b[k], f"{prefix}.{k}", diffs, limit, tol_keys)
    elif isinstance(a, list):
        if len(a) != len(b):
            diffs.append(f"{prefix}: len Go={len(a)} vs Legible={len(b)}")
            return diffs
        for i, (x, y) in enumerate(zip(a, b)):
            diff_json(x, y, f"{prefix}[{i}]", diffs, limit, tol_keys)
    else:
        if a != b:
            diffs.append(f"{prefix}: Go={a!r} vs Legible={b!r}")
    return diffs


def seed_dir(d: Path) -> None:
    d.mkdir(parents=True, exist_ok=True)
    # Seed owned bots so base/place and raid team tests work identically on both servers.
    (d / ".fakeserver-owned").write_text(
        "optimusprime_cin_tf\nbumblebee_gs_kabam\nmegatron_gs_leader2015\n",
        encoding="utf-8",
        newline="\n",
    )
    (d / ".fakeserver-gold").write_text("25000\n", encoding="utf-8", newline="\n")


def main() -> int:
    with tempfile.TemporaryDirectory(prefix="tftf_diff_s3_") as tmp:
        go_dir = Path(tmp) / "go_logs"
        leg_dir = Path(tmp) / "leg_logs"
        seed_dir(go_dir)
        seed_dir(leg_dir)

        go_port, leg_port = 18380, 18381
        go_env = os.environ.copy()
        go_env.update({
            "HTTP_PORT": str(go_port),
            "LEGIBLE_BIND": "127.0.0.1",
            "TFTF_LOG_DIR": str(go_dir),
            "TFTF_EDITION": "progression",
        })
        leg_env = os.environ.copy()
        leg_env.update({
            "HTTP_PORT": str(leg_port),
            "LEGIBLE_BIND": "127.0.0.1",
            "TFTF_LOG_DIR": str(leg_dir),
            "TFTF_EDITION": "progression",
        })

        go_proc = subprocess.Popen(
            [str(GO_BIN)], cwd=str(REPO), env=go_env,
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
        leg_proc = subprocess.Popen(
            [str(LEGIBLE_BIN), "run", "Server/run_local.lbl"],
            cwd=str(REPO), env=leg_env,
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
        try:
            wait_port(go_port)
            wait_port(leg_port)

            failed = 0

            def check(name: str, method: str, path: str, body: dict | None = None, ignore_top_async: bool = False):
                nonlocal failed
                ga, gms = call_json(go_port, method, path, body)
                la, lms = call_json(leg_port, method, path, body)
                ga_cmp = {k: v for k, v in ga.items() if not (ignore_top_async and k == "async")}
                la_cmp = {k: v for k, v in la.items() if not (ignore_top_async and k == "async")}
                diffs = diff_json(ga_cmp, la_cmp)
                status = "OK" if not diffs else "DIFF"
                print(f"[{status}] {name:42s} Go={gms:5.1f}ms  Legible={lms:6.1f}ms")
                if diffs:
                    failed += 1
                    for d in diffs[:10]:
                        print("   ", d)
                return ga, la

            # 1. Base active + edit lifecycle
            ga_base, _ = check("GET /base/active (initial)", "GET", "/base/active", ignore_top_async=True)
            assert "async" in ga_base and ga_base["async"][0]["component"] == "ResourcesManager", "Go /base/active missing ResourcesManager gold async!"
            gold_upd = ga_base["async"][0]["payload"][0]
            assert gold_upd["resource"] == "gold" and gold_upd["max"] > 0 and gold_upd["growthInterval"] == 10, f"Unexpected gold update: {gold_upd}"
            print(f"   [10x Gold Sync] balance={gold_upd['balance']} max={gold_upd['max']} interval={gold_upd['growthInterval']}s nextAmt={gold_upd['nextGrowthAmount']}")

            check("POST /base/place (optimus)", "POST", "/base/place/user/boss/optimusprime_cin_tf/user_base_1/25/30/sock_boss_25_30", {}, ignore_top_async=True)
            check("POST /base/swap (25_30 <-> 22_33)", "POST", "/base/swap/user/user_base_1/sock_boss_25_30/sock_boss_22_33", {}, ignore_top_async=True)
            check("POST /base/remove (22_33 optimus)", "POST", "/base/remove/user/user_base_1/sock_boss_22_33/optimusprime_cin_tf", {}, ignore_top_async=True)
            check("GET /base/active (after edits)", "GET", "/base/active", ignore_top_async=True)

            # 2. Go-only 10x base gold collection verification
            claim_resp, claim_ms = call_json(go_port, "POST", "/base/claim/user/user_base_1/generator/gold", {})
            redeemers = claim_resp["result"]["redeemers"]
            claimed_q = redeemers[0]["q"] if redeemers else 0
            gold_after = int((go_dir / ".fakeserver-gold").read_text(encoding="utf-8").strip())
            assert claimed_q > 0 and gold_after == 25000 + claimed_q, f"Gold claim mismatch: claimed={claimed_q}, gold_after={gold_after}"
            res_payload = claim_resp["async"][0]["payload"]
            assert res_payload[0]["resource"] == "sc" and res_payload[0]["balance"] == gold_after
            assert res_payload[1]["resource"] == "gold" and res_payload[1]["balance"] == 0
            print(f"[OK] POST /base/claim (10x gold)              Go={claim_ms:5.1f}ms  claimed=+{claimed_q} sc={gold_after}")

            # 3. Raid bridge & NPC details & refresh
            ga_f, gms_f = call_json(go_port, "GET", "/tftf/raid/fields")
            la_f, lms_f = call_json(leg_port, "GET", "/tftf/raid/fields")
            # Normalize defender list ordering (map iteration order in Go vs insertion order in Legible)
            ga_f["result"]["defenders"] = sorted(ga_f["result"]["defenders"], key=lambda d: d["key"])
            la_f["result"]["defenders"] = sorted(la_f["result"]["defenders"], key=lambda d: d["key"])
            f_diffs = diff_json(ga_f, la_f)
            print(f"[{'OK' if not f_diffs else 'DIFF'}] {'GET /tftf/raid/fields':42s} Go={gms_f:5.1f}ms  Legible={lms_f:6.1f}ms")
            if f_diffs:
                failed += 1
                for d in f_diffs[:10]:
                    print("   ", d)
            check("GET /autorefresh/raid/refresh (empty)", "GET", "/autorefresh/raid/refresh")
            check("GET /quests/quest-detail/raid-npc-1", "GET", "/quests/quest-detail/raid-npc-1")
            check("GET /quests/quest-detail/raid-npc-2", "GET", "/quests/quest-detail/raid-npc-2")
            check("GET /quests/quest-detail/raid-npc-3", "GET", "/quests/quest-detail/raid-npc-3")

            # 4. Full stateful Raid lifecycle (NPC 0: 2 defenders)
            check("POST /matches/find-match/raid", "POST", "/matches/find-match/raid", {})
            check("POST /matches/activate-match/raid (0)", "POST", "/matches/activate-match/raid", {"midx": 0, "tm0": "optimusprime_cin_tf", "tm1": "bumblebee_gs_kabam"})
            check("POST /quests/quest-join/raid.1-0", "POST", "/quests/quest-join/raid.1-0", {"tm0": "optimusprime_cin_tf", "tm1": "bumblebee_gs_kabam"})
            check("POST /quests/quest-movedir/raid.1-0/1/0 (1)", "POST", "/quests/quest-movedir/raid.1-0/1/0", {})
            check("POST /matches/resolve-match (fight 1 W)", "POST", "/matches/resolve-match/quests_fight", {
                "qid": "raid.1-0", "id": "b1", "nonce": "n1", "results": {"result": "WON"},
                "game_stats": {"player_0_stats": {"char": "optimusprime_cin_tf", "hp_percent": 0.85}, "player_1_stats": {"hp_percent": 0.0}},
            })
            check("POST /quests/quest-movedir/raid.1-0/1/0 (2)", "POST", "/quests/quest-movedir/raid.1-0/1/0", {})
            check("POST /matches/resolve-match (boss W)", "POST", "/matches/resolve-match/quests_fight", {
                "qid": "raid.1-0", "id": "b2", "nonce": "n2", "results": {"result": "WON"},
                "game_stats": {"player_0_stats": {"char": "optimusprime_cin_tf", "hp_percent": 0.6}, "player_1_stats": {"hp_percent": 0.0}},
            })
            check("GET /autorefresh/raid/refresh (history)", "GET", "/autorefresh/raid/refresh")
            check("POST /raid/claim/raid-result-1", "POST", "/raid/claim/raid-result-1", {})

            # 5. Raid quit lifecycle
            check("POST /matches/activate-match/raid (1)", "POST", "/matches/activate-match/raid", {"midx": 1})
            check("POST /quests/quest-quit/raid.2-0", "POST", "/quests/quest-quit/raid.2-0", {})

            print(f"\nStage 3 parity summary: {failed} failed check(s).")
            return 1 if failed else 0
        finally:
            go_proc.terminate()
            leg_proc.terminate()
            go_proc.wait(timeout=5)
            leg_proc.wait(timeout=5)


if __name__ == "__main__":
    raise SystemExit(main())

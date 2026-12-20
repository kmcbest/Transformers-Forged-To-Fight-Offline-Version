#!/usr/bin/env python3
"""Black-box stateful parity diff between Go and Legible for Stage 2A (upgrades & forging)."""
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


def diff_json(a, b, prefix="$", diffs=None, limit=25):
    if diffs is None:
        diffs = []
    if len(diffs) >= limit:
        return diffs
    if type(a) is not type(b):
        if isinstance(a, (int, float)) and isinstance(b, (int, float)) and not isinstance(a, bool) and not isinstance(b, bool):
            if abs(float(a) - float(b)) < 1e-9:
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
            diff_json(a[k], b[k], f"{prefix}.{k}", diffs, limit)
    elif isinstance(a, list):
        if len(a) != len(b):
            diffs.append(f"{prefix}: len mismatch Go={len(a)} vs Legible={len(b)}")
            return diffs
        for i, (xa, xb) in enumerate(zip(a, b)):
            diff_json(xa, xb, f"{prefix}[{i}]", diffs, limit)
    else:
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
    (prof_dir / ".fakeserver-heroes").write_text(
        "fte_optimus_gs_t3_2s|1|10|0|5\nratchet_gs_kabam_2s|1|1|0|0\n",
        encoding="utf-8",
        newline="\n",
    )
    (prof_dir / ".fakeserver-gold").write_text("50000\n", encoding="utf-8", newline="\n")


def main() -> None:
    go_port, leg_port = 18080, 18082
    with tempfile.TemporaryDirectory(prefix="tftf_diff2a_") as tmp:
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
                ("GET", "/bcg/getHeroXPCurve?bid=fte_optimus_gs_t3_2s&rank=1", None),
                ("POST", "/bcg/upgrade-hero", {
                    "hero": "ratchet_gs_kabam_2s",
                    "evos": ["ore_generic_t1", "ore_tech_t1", "ore_generic_t2"],
                }),
                ("POST", "/bcg/evolve-hero", {
                    "hero": "fte_optimus_gs_t3_2s",
                }),
                ("POST", "/bcg/sell-hero", {
                    "target": "fte_optimus_gs_t3_2s",
                    "fodder": "sharkticon_gs_tactician",
                    "targetStar": 3,
                    "fodderStar": 2,
                    "fodderRank": 2,
                    "fodderLevel": 15,
                    "fodderSig": 10,
                    "fodderFlvl": 5,
                    "fodderRemain": 20,
                }),
                ("GET", "/bcg/getUserData", None),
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

            for fname in (".fakeserver-heroes", ".fakeserver-gold", ".fakeserver-forge", ".fakeserver-evos"):
                ga = (go_dir / fname).read_text(encoding="utf-8").strip()
                lb = (leg_dir / fname).read_text(encoding="utf-8").strip()
                assert ga == lb, f"Save file {fname} mismatch:\nGo:\n{ga}\nLegible:\n{lb}"
                print(f"[PASS] Save file {fname}: byte-for-byte identical")
            print("\nALL STAGE-2A STATEFUL PARITY CHECKS PASSED!")
        finally:
            for p in (go_proc, leg_proc):
                try:
                    p.kill()
                    p.wait(timeout=5)
                except Exception:
                    pass


if __name__ == "__main__":
    main()

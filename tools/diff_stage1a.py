#!/usr/bin/env python3
"""Black-box JSON parity diff between Go (18080) and Legible (18081) for Stage 1A endpoints."""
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


def fetch_json(port: int, path: str) -> tuple[object, float]:
    t0 = time.perf_counter()
    with urllib.request.urlopen(f"http://127.0.0.1:{port}{path}", timeout=30) as resp:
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


def run_edition_check(edition: str) -> None:
    print(f"\n=== Checking edition={edition} ===")
    go_port, leg_port = 18080, 18081
    with tempfile.TemporaryDirectory(prefix=f"tftf_diff1a_{edition}_") as tmp:
        odr_dir = Path(tmp) / "odr"
        prof_dir = Path(tmp) / "profile"
        odr_dir.mkdir(parents=True, exist_ok=True)
        prof_dir.mkdir(parents=True, exist_ok=True)

        # Seed realistic save files to test full .fakeserver-* compatibility
        (prof_dir / ".fakeserver-owned").write_text(
            "fte_optimus_gs_t3_1s\nfte_optimus_gs_t3_2s\nratchet_gs_kabam_2s\nironhide_cin_rotf_2s\narcee_gs_deluxe2014_3s\n",
            encoding="utf-8",
        )
        (prof_dir / ".fakeserver-heroes").write_text(
            "fte_optimus_gs_t3_2s|2|15|420|15\nratchet_gs_kabam_2s|1|10|0|5\narcee_gs_deluxe2014_3s|3|22|1500|20\n",
            encoding="utf-8",
        )
        (prof_dir / ".fakeserver-hp").write_text(
            "T|fte_optimus_gs_t3_2s|0.625\nT|ratchet_gs_kabam_2s|0.0\n",
            encoding="utf-8",
        )
        (prof_dir / ".fakeserver-team-quest").write_text(
            "fte_optimus_gs_t3_2s,ratchet_gs_kabam_2s,arcee_gs_deluxe2014_3s",
            encoding="utf-8",
        )
        (prof_dir / ".fakeserver-evos").write_text(
            "ore_generic_t1|42\nspark_generic_t1|9\n_wins|7\n",
            encoding="utf-8",
        )

        env = os.environ.copy()
        env.update({
            "HTTP_PORT": str(go_port),
            "LEGIBLE_BIND": "127.0.0.1",
            "TFTF_TUTORIAL_BLOCKLIST": "",
            "TFTF_ODR_DIR": str(odr_dir),
            "TFTF_LOG_DIR": str(prof_dir),
            "TFTF_EDITION": edition,
            "TFTF_LEGIBLE_BIN": str(LEGIBLE_BIN),
            "TFTF_LEGIBLE_PORT": str(leg_port),
        })
        proc = subprocess.Popen(
            [str(GO_BIN)],
            cwd=REPO,
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
            creationflags=subprocess.CREATE_NEW_PROCESS_GROUP,
        )
        try:
            wait_port(go_port, timeout=20.0)
            wait_port(leg_port, timeout=20.0)
            for path in ("/odr/get-manifest", "/bcg/getLoginData", "/bcg/getUserData"):
                go_data, go_ms = fetch_json(go_port, path)
                leg_data, leg_ms = fetch_json(leg_port, path)
                diffs = diff_json(go_data, leg_data)
                if diffs:
                    print(f"[FAIL] {path} ({edition}) has {len(diffs)} diff(s):")
                    for d in diffs:
                        print("  ", d)
                    raise SystemExit(1)
                print(f"[PASS] {path}: 100% JSON parity | Go={go_ms:.1f}ms vs Legible={leg_ms:.1f}ms")
        finally:
            try:
                proc.send_signal(subprocess.signal.CTRL_BREAK_EVENT)
                proc.wait(timeout=5)
            except Exception:
                proc.kill()
                proc.wait(timeout=5)


def main() -> None:
    run_edition_check("progression")
    run_edition_check("museum")
    print("\nALL STAGE-1A PARITY CHECKS PASSED!")


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""End-to-end Stage-0 verification: Go server (18080) -> reverse proxy -> Legible (18081)."""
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


def http_get_json(url: str) -> tuple[int, dict]:
    t0 = time.perf_counter()
    with urllib.request.urlopen(url, timeout=15) as resp:
        raw = resp.read().decode("utf-8")
        ms = (time.perf_counter() - t0) * 1000
        data = json.loads(raw)
        print(f"  GET {url} -> {resp.status} ({len(raw)} bytes, {ms:.1f}ms)")
        return resp.status, data


def main() -> None:
    if not GO_BIN.is_file():
        raise FileNotFoundError(f"Missing {GO_BIN}; run tools/build_go_server.py first")
    if not LEGIBLE_BIN.is_file():
        raise FileNotFoundError(f"Missing {LEGIBLE_BIN}")

    go_port = 18080
    leg_port = 18081
    with tempfile.TemporaryDirectory(prefix="tftf_go_stage0_") as tmp:
        env = os.environ.copy()
        env.update({
            "HTTP_PORT": str(go_port),
            "LEGIBLE_BIND": "127.0.0.1",
            "TFTF_TUTORIAL_BLOCKLIST": "",
            "TFTF_ODR_DIR": str(Path(tmp) / "odr"),
            "TFTF_LOG_DIR": str(Path(tmp) / "profile"),
            "TFTF_EDITION": "museum",
            "TFTF_LEGIBLE_BIN": str(LEGIBLE_BIN),
            "TFTF_LEGIBLE_PORT": str(leg_port),
        })
        (Path(tmp) / "odr").mkdir(parents=True, exist_ok=True)
        (Path(tmp) / "profile").mkdir(parents=True, exist_ok=True)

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
            print("[OK] Go server listening on 127.0.0.1:18080")

            status, health = http_get_json(f"http://127.0.0.1:{go_port}/_go/health")
            assert status == 200 and health.get("status") == "ok" and health.get("engine") == "go", health
            assert health.get("legible_ready") is True, health
            print(f"[OK] /_go/health -> {health}")

            status, manifest = http_get_json(f"http://127.0.0.1:{go_port}/odr/get-manifest")
            assert status == 200 and isinstance(manifest, dict), type(manifest)

            status, login = http_get_json(f"http://127.0.0.1:{go_port}/bcg/getLoginData")
            assert status == 200 and isinstance(login, dict), type(login)
            print("[OK] Proxied /odr/get-manifest and /bcg/getLoginData succeeded")
        finally:
            try:
                proc.send_signal(subprocess.signal.CTRL_BREAK_EVENT)
                proc.wait(timeout=5)
            except Exception:
                proc.kill()
                proc.wait(timeout=5)
            out = proc.stdout.read() if proc.stdout else ""
            if out:
                print("--- Server output (tail) ---")
                for line in out.strip().splitlines()[-12:]:
                    print(" ", line)

    # Confirm upstream 18081 was also cleaned up
    time.sleep(0.3)
    try:
        with socket.create_connection(("127.0.0.1", leg_port), timeout=0.3):
            raise RuntimeError(f"Upstream Legible on {leg_port} is still listening after Go shutdown!")
    except OSError:
        print(f"[OK] Upstream Legible on {leg_port} cleanly terminated")


if __name__ == "__main__":
    main()

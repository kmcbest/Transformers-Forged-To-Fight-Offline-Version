#!/usr/bin/env python3
"""One-shot baker: exports legacy procedural quests (1.1.1, 2.1.1..2.4.1, 9.1.1) from Legible into Server/data/stories_compiled/."""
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
LEGIBLE_BIN = REPO / "build" / "mono310" / "ShellProject" / "win" / "legible.exe"
OUT_DIR = REPO / "Server" / "data" / "stories_compiled"
LEGACY_QIDS = ["1.1.1", "1.1.2", "2.1.1", "2.2.1", "2.3.1", "2.3.2", "2.4.1", "9.1.1"]
MUSEUM_QIDS = ["1.1.3", "1.1.4", "1.1.5", "1.1.6", "1.1.7"]


def wait_port(port: int, timeout: float = 15.0) -> None:
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=0.3):
                return
        except OSError:
            time.sleep(0.1)
    raise RuntimeError(f"Port {port} did not open within {timeout}s")


def call(port: int, method: str, path: str, body=None) -> dict:
    data = json.dumps(body).encode("utf-8") if body is not None else None
    headers = {"Content-Type": "application/json"} if data is not None else {}
    req = urllib.request.Request(f"http://127.0.0.1:{port}{path}", data=data, headers=headers, method=method)
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read().decode("utf-8"))


def bake_batch(qids: list[str], edition: str, port: int) -> None:
    with tempfile.TemporaryDirectory(prefix=f"tftf_bake_{edition}_") as tmp:
        env = os.environ.copy()
        env.update({
            "HTTP_PORT": str(port),
            "LEGIBLE_BIND": "127.0.0.1",
            "TFTF_LOG_DIR": tmp,
            "TFTF_EDITION": edition,
        })
        proc = subprocess.Popen(
            [str(LEGIBLE_BIN), "run", "Server/run_local.lbl"],
            cwd=str(REPO), env=env,
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
        try:
            wait_port(port)
            for qid in qids:
                det = call(port, "POST", f"/quests/quest-detail/{qid}", {})["result"]["data"]
                mp = call(port, "GET", f"/quests/quest-map/{qid}")["result"][qid]["map"]
                grid = mp["grid"]
                dim = mp.get("gridDimension", len(grid))
                start_x, start_y = 0, 1
                revealed = []
                encounters = {}
                for x, row in enumerate(grid):
                    for y, tile in enumerate(row):
                        if tile.get("walkable"):
                            revealed.append({"x": x, "y": y})
                        if tile.get("start"):
                            start_x, start_y = x, y
                        if tile.get("boss"):
                            encounters[f"{x},{y}"] = {
                                "key": tile["boss"],
                                "final_boss": bool(tile.get("final", False)),
                                "label": tile.get("lab", ""),
                            }
                path = []
                if mp.get("pathData") and isinstance(mp["pathData"], list) and mp["pathData"]:
                    path = mp["pathData"][0].get("path", [])
                meta = {
                    "qid": qid,
                    "act": det.get("act", 1),
                    "chapter": det.get("chapter", 1),
                    "chapterSlot": det.get("chapter", 1),
                    "mission": det.get("mission", 1),
                    "friendlyName": det.get("friendlyName", qid),
                    "description": det.get("description", ""),
                    "portraitImage": det.get("image", ""),
                    "dim": dim,
                    "startX": start_x,
                    "startY": start_y,
                    "walkableCount": mp.get("walkableCount", len(revealed)),
                    "revealed": revealed,
                    "encounters": encounters,
                }
                board = {
                    "dim": dim,
                    "walkableCount": mp.get("walkableCount", len(revealed)),
                    "grid": grid,
                    "path": path,
                }
                dialogue = det.get("dialogueTable") or {}
                (OUT_DIR / f"{qid}.meta.json").write_text(json.dumps(meta, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
                (OUT_DIR / f"{qid}.board.json").write_text(json.dumps(board, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
                (OUT_DIR / f"{qid}.dialogue.json").write_text(json.dumps(dialogue, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
                print(f"[BAKED:{edition}] {qid}: dim={dim} walkable={meta['walkableCount']} encounters={len(encounters)} name={meta['friendlyName']}")
        finally:
            proc.terminate()
            proc.wait(timeout=5)


def main() -> int:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    bake_batch(LEGACY_QIDS, "progression", 18581)
    bake_batch(MUSEUM_QIDS, "museum", 18582)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

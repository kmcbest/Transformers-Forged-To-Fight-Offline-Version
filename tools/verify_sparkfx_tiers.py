#!/usr/bin/env python3
"""
Automated 3-tier SparkFX verifier for MuMu emulator (127.0.0.1:7555).

1. Hot-deploys libdothook-autotest.so via tools/deploy_autotest_mumu.py (--skip-payload).
2. Runs 3 deterministic combat scenarios (tier 0 / tier 1 / tier 2) by switching
   user_settings.json and launching directly into a scripted Optimus vs Megatronus fight.
3. Verifies SPARKFX_QUALITY, SPARKFX_EBRB_INIT, SPARKFX_RB_EMIT, SPARKFX_PS_SCALE logs.
4. Records short combat clips / extracts hit frames and stitches a labeled 3-tier
   comparison PNG at build/sparkfx_3tier_compare.png.
5. Restores original user_settings.json on exit.
"""
import sys
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import argparse
import json
import re
import shutil
import subprocess
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PKG = "com.kabam.bigrobot"
ACTIVITY = f"{PKG}/com.explodingbarrel.Activity"
SETTINGS_PATHS = [
    f"/data/data/{PKG}/files/user_settings.json",
    f"/sdcard/Android/data/{PKG}/files/user_settings.json",
]

TIERS = [
    {
        "key": "tier0_soft",
        "label": "Tier 0: Soft Stock",
        "fx_spark_tier": 0,
        "graphics_glow": 0,
        "graphics_added_lights": 0,
        "expect_emitters": {1},
        "expect_ps_scale": "0.42",
        "expect_bloom_substr": "->1.10",
    },
    {
        "key": "tier1_balanced",
        "label": "Tier 1: Balanced",
        "fx_spark_tier": 1,
        "graphics_glow": 2,
        "graphics_added_lights": 2,
        "expect_emitters": {2, 3},
        "expect_ps_scale": "0.68",
        "expect_bloom_substr": "->1.24",
    },
    {
        "key": "tier2_cinematic",
        "label": "Tier 2: V10 Cinematic",
        "fx_spark_tier": 2,
        "graphics_glow": 3,
        "graphics_added_lights": 3,
        "expect_emitters": {4, 5, 6, 7},
        "expect_ps_scale": "1.00",
        "expect_bloom_substr": "->1.38",
    },
]

COMBAT_SCENARIO = {
    "active": True,
    "name": "sparkfx_tier_verify",
    "qid": "1.1.1",
    "player_invincible": 1,
    "p0": {"bid": "optimusprime_cin_tf", "mana": 3.0},
    "p1": {"bid": "megatronus_gs_kabam", "freeze_ai": True, "invincible_dummy": True},
    "auto_fight": False,
    "max_duration_ms": 14000,
    "p0_script": [
        {"action": "WAIT", "duration_ms": 800},
        {"action": "DASH", "repeat": 1},
        {"action": "LIGHT", "repeat": 4},
        {"action": "WAIT", "duration_ms": 500},
        {"action": "HEAVY", "repeat": 1},
        {"action": "WAIT", "duration_ms": 1400},
        {"action": "DASH", "repeat": 1},
        {"action": "LIGHT", "repeat": 3},
        {"action": "HEAVY", "repeat": 1},
        {"action": "WAIT", "duration_ms": 1200},
    ],
}


def find_adb() -> str:
    for cand in [
        str(ROOT / "toolchain/android-sdk/platform-tools/adb.exe"),
        shutil.which("adb"),
        "D:/Android/Sdk/platform-tools/adb.exe",
    ]:
        if cand and Path(cand).exists():
            return str(cand)
    raise FileNotFoundError("adb.exe not found")


def adb(adb_bin: str, serial: str, *args: str, check: bool = False) -> subprocess.CompletedProcess:
    return subprocess.run(
        [adb_bin, "-s", serial, *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=check,
    )


def http_post_json(url: str, payload: dict) -> str:
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(url, data=data, method="POST", headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=4) as resp:
        return resp.read().decode("utf-8", errors="replace")


def write_settings_on_device(adb_bin: str, serial: str, settings: dict) -> None:
    tmp = ROOT / "build" / "tmp_sparkfx_settings.json"
    tmp.parent.mkdir(parents=True, exist_ok=True)
    tmp.write_text(json.dumps(settings, ensure_ascii=False, indent=2), encoding="utf-8")
    adb(adb_bin, serial, "push", str(tmp), "/sdcard/tmp_sparkfx_settings.json", check=True)
    for p in SETTINGS_PATHS:
        adb(adb_bin, serial, "shell", f"su 0 sh -c 'cp /sdcard/tmp_sparkfx_settings.json {p} && chmod 666 {p}' 2>/dev/null || cp /sdcard/tmp_sparkfx_settings.json {p}")


def run_tier(adb_bin: str, serial: str, port: int, base_settings: dict, tier_cfg: dict, out_dir: Path) -> dict:
    key = tier_cfg["key"]
    print(f"\n==================== [{key}] ({tier_cfg['label']}) ====================")
    s = dict(base_settings)
    s["fx_spark_tier"] = tier_cfg["fx_spark_tier"]
    s["graphics_glow"] = tier_cfg["graphics_glow"]
    s["graphics_added_lights"] = tier_cfg["graphics_added_lights"]
    s["skip_launcher_next_time"] = True
    s["freeze_enemy_ai"] = True
    s["start_full_power"] = True
    write_settings_on_device(adb_bin, serial, s)

    adb(adb_bin, serial, "shell", "am", "force-stop", PKG)
    adb(adb_bin, serial, "logcat", "-c")
    adb(adb_bin, serial, "forward", f"tcp:{port}", "tcp:8080")
    adb(adb_bin, serial, "shell", "am", "start", "-n", ACTIVITY)

    sc = dict(COMBAT_SCENARIO)
    sc["name"] = f"sparkfx_{key}"
    pushed = False
    for _ in range(50):
        try:
            res = http_post_json(f"http://127.0.0.1:{port}/__autotest/run", sc)
            print(f"  [*] Queued scenario: {res.strip()}")
            pushed = True
            break
        except Exception:
            time.sleep(0.25)
    if not pushed:
        print("  [!] Failed to queue scenario via HTTP!")
        return {"key": key, "ok": False, "error": "http_queue_failed"}

    # Wait until first RB_EMIT or RUN_START, then capture 4 quick hit screenshots!
    t0 = time.time()
    combat_seen = False
    shots: list[Path] = []
    while time.time() - t0 < 45:
        logs = adb(adb_bin, serial, "logcat", "-d", "-s", "TFTFHOOK").stdout
        if not combat_seen and "SPARKFX_RB_EMIT" in logs:
            combat_seen = True
            print("  [*] First hit spark emitted — capturing hit-frame burst...")
            for idx in range(5):
                r_path = f"/sdcard/spark_{key}_{idx}.png"
                l_path = out_dir / f"{key}_hit_{idx}.png"
                adb(adb_bin, serial, "shell", "screencap", "-p", r_path)
                adb(adb_bin, serial, "pull", r_path, str(l_path))
                if l_path.exists() and l_path.stat().st_size > 10000:
                    shots.append(l_path)
                time.sleep(0.18)
        if "[AUTOTEST] SCENARIO_DONE" in logs:
            break
        time.sleep(0.4)

    all_logs = adb(adb_bin, serial, "logcat", "-d", "-s", "TFTFHOOK").stdout
    spark_lines = [l for l in all_logs.splitlines() if "SPARKFX_" in l]
    for l in spark_lines[:18]:
        print("  LOG:", l.split("TFTFHOOK:", 1)[-1].strip())

    # Validate assertions
    ebrb_init_ok = any(f"SPARKFX_EBRB_INIT:" in l and f"tier={tier_cfg['fx_spark_tier']}" in l and "inited=1" in l and "lod=1800" in l for l in spark_lines)
    bloom_ok = any("EBPostFXBloom.Init" in l and tier_cfg["expect_bloom_substr"] in l for l in spark_lines)
    ps_ok = any("SPARKFX_PS_SCALE:" in l and f"localScale={tier_cfg['expect_ps_scale']}" in l for l in spark_lines)
    emit_nums = set()
    for l in spark_lines:
        m = re.search(r"SPARKFX_RB_EMIT:.*numEmitters=(\d+)", l)
        if m:
            emit_nums.add(int(m.group(1)))
    emit_ok = bool(emit_nums) and emit_nums.issubset(tier_cfg["expect_emitters"])

    ok = ebrb_init_ok and bloom_ok and ps_ok and emit_ok
    print(f"  [RESULT {key}] ok={ok} | ebrb_init={ebrb_init_ok} bloom={bloom_ok} ps_scale={ps_ok} emit_nums={sorted(emit_nums)} (expect subset of {sorted(tier_cfg['expect_emitters'])})")
    return {
        "key": key,
        "ok": ok,
        "ebrb_init": ebrb_init_ok,
        "bloom": bloom_ok,
        "ps_scale": ps_ok,
        "emit_nums": sorted(emit_nums),
        "shots": [str(p) for p in shots],
    }


def stitch_compare(results: list[dict], out_png: Path) -> None:
    try:
        from PIL import Image, ImageDraw
    except ImportError:
        print("[!] Pillow not available; skipping comparison stitch.")
        return
    rows = []
    for r in results:
        shots = [Path(p) for p in r.get("shots", []) if Path(p).exists()]
        if not shots:
            continue
        # Pick up to 3 shots per tier
        imgs = [Image.open(p).convert("RGB").resize((640, 270)) for p in shots[:3]]
        row_w = 640 * len(imgs)
        row = Image.new("RGB", (row_w, 300), (18, 18, 22))
        draw = ImageDraw.Draw(row)
        draw.text((12, 6), f"{r['key']} | ok={r['ok']} | emitters={r['emit_nums']}", fill=(255, 200, 90))
        for i, im in enumerate(imgs):
            row.paste(im, (i * 640, 30))
        rows.append(row)
    if not rows:
        return
    max_w = max(r.width for r in rows)
    canvas = Image.new("RGB", (max_w, 300 * len(rows)), (12, 12, 16))
    for i, r in enumerate(rows):
        canvas.paste(r, (0, i * 300))
    canvas.save(out_png)
    print(f"\n[✓] Saved 3-tier comparison sheet -> {out_png}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--serial", default="127.0.0.1:7555")
    ap.add_argument("--port", type=int, default=8080)
    ap.add_argument("--skip-deploy", action="store_true")
    ap.add_argument("--tier", type=int, default=-1, help="Run only a single tier (0, 1, or 2)")
    args = ap.parse_args()

    adb_bin = find_adb()
    subprocess.run([adb_bin, "connect", args.serial], capture_output=True)

    if not args.skip_deploy:
        print(f">>> Hot-deploying libdothook-autotest.so to {args.serial}...")
        subprocess.run(
            [sys.executable, str(ROOT / "tools" / "deploy_autotest_mumu.py"), "--serial", args.serial, "--so-only", "--skip-build"],
            cwd=str(ROOT),
            check=True,
        )

    # Backup original user_settings.json
    orig_raw = adb(adb_bin, args.serial, "shell", f"cat {SETTINGS_PATHS[0]} 2>/dev/null || cat {SETTINGS_PATHS[1]} 2>/dev/null").stdout.strip()
    try:
        orig_settings = json.loads(orig_raw) if orig_raw else {}
    except Exception:
        orig_settings = {}

    out_dir = ROOT / "build" / "sparkfx_verify"
    out_dir.mkdir(parents=True, exist_ok=True)
    tiers_to_run = [t for t in TIERS if args.tier < 0 or t["fx_spark_tier"] == args.tier]
    results = []
    try:
        for t in tiers_to_run:
            results.append(run_tier(adb_bin, args.serial, args.port, orig_settings, t, out_dir))
    finally:
        if orig_settings:
            write_settings_on_device(adb_bin, args.serial, orig_settings)
            print("\n[*] Restored original user_settings.json on MuMu.")

    stitch_compare(results, ROOT / "build" / "sparkfx_3tier_compare.png")
    all_ok = all(r["ok"] for r in results)
    print(f"\n=== SUMMARY: {sum(r['ok'] for r in results)}/{len(results)} tiers PASSED ===")
    sys.exit(0 if all_ok else 1)


if __name__ == "__main__":
    main()

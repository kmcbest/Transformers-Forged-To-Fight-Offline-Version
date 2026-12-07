#!/usr/bin/env python3
"""
Automated 5-preset Graphics + FPS + SparkFX verifier for MuMu emulator (127.0.0.1:7555).

Runs all 5 launcher presets (smooth, stock, apple_cool, enhanced, ultra) against
the installed autotest APK on MuMu, verifies every nativehook log line, captures
hit frames, stitches a 5-row comparison PNG at build/sparkfx_5preset_compare.png,
and restores the original user_settings.json.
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

PRESETS = [
    {
        "key": "smooth",
        "label": "1. smooth (30fps / 75% / NoRefl / Spark0)",
        "settings": {
            "target_fps": 30, "fx_spark_tier": 0, "graphics_render_scale": 75, "graphics_msaa": 1,
            "graphics_shadows": 3, "graphics_reflections": 1, "graphics_effects": 2, "graphics_postfx": 2,
            "graphics_filtering": 1, "graphics_reflection_resolution": 0, "graphics_bloom_resolution": 0,
            "graphics_fx_resolution": 0, "graphics_lighting": 0, "graphics_glow": 0, "graphics_added_lights": 0,
        },
        "expect_apply": "Applying target_fps=30, gfx(scale=75 msaa=1 shd=3 refl=1 fx=2 postfx=2 filter=1)",
        "expect_refl": None,  # refl=1 (Off) skips InitQuality override
        "expect_part_rt": "RT=256x192",
        "expect_bloom": "glow=0 intensity=1.00->1.10",
        "expect_emitters": {1},
        "expect_ps_scale": "0.42",
    },
    {
        "key": "stock",
        "label": "2. stock (30fps / 85% / Refl256 / Spark0)",
        "settings": {
            "target_fps": 30, "fx_spark_tier": 0, "graphics_render_scale": 0, "graphics_msaa": 0,
            "graphics_shadows": 0, "graphics_reflections": 0, "graphics_effects": 0, "graphics_postfx": 0,
            "graphics_filtering": 0, "graphics_reflection_resolution": 0, "graphics_bloom_resolution": 0,
            "graphics_fx_resolution": 0, "graphics_lighting": 0, "graphics_glow": 0, "graphics_added_lights": 0,
        },
        "expect_apply": "Applying target_fps=30, gfx(scale=85 msaa=1 shd=4 refl=3 fx=3 postfx=2 filter=2)",
        "expect_refl": "_ReflectionSize=[128,256]",
        "expect_part_rt": "RT=256x192",
        "expect_bloom": "glow=0 intensity=1.00->1.10",
        "expect_emitters": {1},
        "expect_ps_scale": "0.42",
    },
    {
        "key": "apple_cool",
        "label": "3. apple_cool (60fps / 85% / HDR16 / Spark1)",
        "settings": {
            "target_fps": 60, "fx_spark_tier": 1, "graphics_render_scale": 85, "graphics_msaa": 1,
            "graphics_shadows": 4, "graphics_reflections": 3, "graphics_effects": 3, "graphics_postfx": 2,
            "graphics_filtering": 2, "graphics_reflection_resolution": 256, "graphics_bloom_resolution": 1,
            "graphics_fx_resolution": 0, "graphics_lighting": 1, "graphics_glow": 2, "graphics_added_lights": 0,
        },
        "expect_apply": "Applying target_fps=60, gfx(scale=85 msaa=1 shd=4 refl=3 fx=3 postfx=2 filter=2)",
        "expect_refl": "_ReflectionSize=[128,256]",
        "expect_part_rt": "RT=256x192",
        "expect_bloom": "hdr=1 glow=2 intensity=1.00->0.68",
        "expect_emitters": {2, 3},
        "expect_ps_scale": "0.68",
    },
    {
        "key": "enhanced",
        "label": "4. enhanced (120fps / 100% / MSAA2 / Refl512 / Spark1)",
        "settings": {
            "target_fps": 120, "fx_spark_tier": 1, "graphics_render_scale": 100, "graphics_msaa": 2,
            "graphics_shadows": 4, "graphics_reflections": 3, "graphics_effects": 3, "graphics_postfx": 2,
            "graphics_filtering": 2, "graphics_reflection_resolution": 512, "graphics_bloom_resolution": 1,
            "graphics_fx_resolution": 1, "graphics_lighting": 2, "graphics_glow": 2, "graphics_added_lights": 2,
        },
        "expect_apply": "Applying target_fps=120, gfx(scale=100 msaa=2 shd=4 refl=3 fx=3 postfx=2 filter=2)",
        "expect_refl": "_ReflectionSize=[256,512]",
        "expect_part_rt": "RT=512x384",
        "expect_bloom": "hdr=1 glow=2 intensity=1.00->0.68",
        "expect_emitters": {2, 3},
        "expect_ps_scale": "0.68",
    },
    {
        "key": "ultra",
        "label": "5. ultra (120fps / 100% / MSAA4 / Refl512 / Spark2)",
        "settings": {
            "target_fps": 120, "fx_spark_tier": 2, "graphics_render_scale": 100, "graphics_msaa": 4,
            "graphics_shadows": 4, "graphics_reflections": 3, "graphics_effects": 3, "graphics_postfx": 2,
            "graphics_filtering": 2, "graphics_reflection_resolution": 512, "graphics_bloom_resolution": 1,
            "graphics_fx_resolution": 1, "graphics_lighting": 2, "graphics_glow": 3, "graphics_added_lights": 3,
        },
        "expect_apply": "Applying target_fps=120, gfx(scale=100 msaa=4 shd=4 refl=3 fx=3 postfx=2 filter=2)",
        "expect_refl": "_ReflectionSize=[256,512]",
        "expect_part_rt": "RT=512x384",
        "expect_bloom": "hdr=1 glow=3 intensity=1.00->0.82",
        "expect_emitters": {4, 5, 6, 7},
        "expect_ps_scale": "1.00",
    },
]

COMBAT_SCENARIO = {
    "active": True,
    "name": "gfx_preset_verify",
    "qid": "1.1.1",
    "player_invincible": 1,
    "p0": {"bid": "optimusprime_cin_tf", "mana": 3.0},
    "p1": {"bid": "megatronus_gs_kabam", "freeze_ai": True, "invincible_dummy": True},
    "auto_fight": False,
    "max_duration_ms": 11000,
    "p0_script": [
        {"action": "WAIT", "duration_ms": 700},
        {"action": "DASH", "repeat": 1},
        {"action": "LIGHT", "repeat": 4},
        {"action": "WAIT", "duration_ms": 400},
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
    tmp = ROOT / "build" / "tmp_preset_settings.json"
    tmp.parent.mkdir(parents=True, exist_ok=True)
    tmp.write_text(json.dumps(settings, ensure_ascii=False, indent=2), encoding="utf-8")
    adb(adb_bin, serial, "push", str(tmp), "/sdcard/tmp_preset_settings.json", check=True)
    for p in SETTINGS_PATHS:
        adb(adb_bin, serial, "shell", f"su 0 sh -c 'cp /sdcard/tmp_preset_settings.json {p} && chmod 666 {p}' 2>/dev/null || cp /sdcard/tmp_preset_settings.json {p}")


def run_preset(adb_bin: str, serial: str, port: int, base_settings: dict, preset: dict, out_dir: Path) -> dict:
    key = preset["key"]
    print(f"\n==================== [{key}] {preset['label']} ====================")
    s = dict(base_settings)
    s.update(preset["settings"])
    s["skip_launcher_next_time"] = True
    s["freeze_enemy_ai"] = True
    s["start_full_power"] = True
    write_settings_on_device(adb_bin, serial, s)

    adb(adb_bin, serial, "shell", "am", "force-stop", PKG)
    adb(adb_bin, serial, "logcat", "-c")
    adb(adb_bin, serial, "forward", f"tcp:{port}", "tcp:8080")
    adb(adb_bin, serial, "shell", "am", "start", "-n", ACTIVITY)

    sc = dict(COMBAT_SCENARIO)
    sc["name"] = f"gfx_{key}"
    pushed = False
    for _ in range(50):
        try:
            http_post_json(f"http://127.0.0.1:{port}/__autotest/run", sc)
            pushed = True
            break
        except Exception:
            time.sleep(0.25)
    if not pushed:
        return {"key": key, "label": preset["label"], "ok": False, "error": "http_queue_failed", "shots": []}

    t0 = time.time()
    combat_seen = False
    shots: list[Path] = []
    while time.time() - t0 < 40:
        logs = adb(adb_bin, serial, "logcat", "-d", "-s", "TFTFHOOK").stdout
        if not combat_seen and "SPARKFX_RB_EMIT" in logs:
            combat_seen = True
            for idx in range(3):
                r_path = f"/sdcard/preset_{key}_{idx}.png"
                l_path = out_dir / f"{key}_hit_{idx}.png"
                adb(adb_bin, serial, "shell", "screencap", "-p", r_path)
                adb(adb_bin, serial, "pull", r_path, str(l_path))
                if l_path.exists() and l_path.stat().st_size > 10000:
                    shots.append(l_path)
                time.sleep(0.20)
        if "[AUTOTEST] SCENARIO_DONE" in logs:
            break
        time.sleep(0.35)

    all_logs = adb(adb_bin, serial, "logcat", "-d", "-s", "TFTFHOOK").stdout
    lines = all_logs.splitlines()

    apply_ok = any(preset["expect_apply"] in l for l in lines)
    if preset["expect_refl"] is None:
        refl_ok = not any("EBPlanarReflectionManager.InitQuality" in l for l in lines)
    else:
        refl_ok = any("EBPlanarReflectionManager.InitQuality" in l and preset["expect_refl"] in l for l in lines)
    part_rt_ok = any("EBPostFXParticleLowRes.Init" in l and preset["expect_part_rt"] in l for l in lines)
    bloom_ok = any("EBPostFXBloom.Init" in l and preset["expect_bloom"] in l for l in lines)
    tier = preset["settings"]["fx_spark_tier"]
    ebrb_ok = any(f"SPARKFX_EBRB_INIT:" in l and f"tier={tier}" in l and "inited=1" in l and "lod=1800" in l for l in lines)
    ps_ok = any("SPARKFX_PS_SCALE:" in l and f"localScale={preset['expect_ps_scale']}" in l for l in lines)
    emit_nums = set()
    for l in lines:
        m = re.search(r"SPARKFX_RB_EMIT:.*numEmitters=(\d+)", l)
        if m:
            emit_nums.add(int(m.group(1)))
    emit_ok = bool(emit_nums) and emit_nums.issubset(preset["expect_emitters"])

    ok = apply_ok and refl_ok and part_rt_ok and bloom_ok and ebrb_ok and ps_ok and emit_ok
    print(f"  [RESULT {key}] ok={ok} | apply={apply_ok} refl={refl_ok} partRT={part_rt_ok} bloom={bloom_ok} ebrb={ebrb_ok} ps={ps_ok} emits={sorted(emit_nums)}")
    return {
        "key": key,
        "label": preset["label"],
        "ok": ok,
        "checks": {
            "apply": apply_ok, "refl": refl_ok, "part_rt": part_rt_ok,
            "bloom": bloom_ok, "ebrb": ebrb_ok, "ps": ps_ok, "emit": emit_ok,
        },
        "emit_nums": sorted(emit_nums),
        "shots": [str(p) for p in shots],
    }


def stitch_compare(results: list[dict], out_png: Path) -> None:
    from PIL import Image, ImageDraw
    rows = []
    for r in results:
        shots = [Path(p) for p in r.get("shots", []) if Path(p).exists()]
        if not shots:
            continue
        imgs = [Image.open(p).convert("RGB").resize((640, 270)) for p in shots[:3]]
        row = Image.new("RGB", (640 * len(imgs), 300), (18, 18, 22))
        draw = ImageDraw.Draw(row)
        status = "PASS" if r["ok"] else "FAIL"
        draw.text((12, 6), f"[{status}] {r['label']} | emits={r['emit_nums']}", fill=(120, 255, 140) if r["ok"] else (255, 100, 100))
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
    print(f"\n[✓] Saved 5-preset comparison sheet -> {out_png}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--serial", default="127.0.0.1:7555")
    ap.add_argument("--port", type=int, default=8080)
    ap.add_argument("--presets", default="", help="Comma-separated preset keys (e.g. apple_cool,enhanced,ultra)")
    args = ap.parse_args()

    adb_bin = find_adb()
    subprocess.run([adb_bin, "connect", args.serial], capture_output=True)

    orig_raw = adb(adb_bin, args.serial, "shell", f"cat {SETTINGS_PATHS[0]} 2>/dev/null || cat {SETTINGS_PATHS[1]} 2>/dev/null").stdout.strip()
    try:
        orig_settings = json.loads(orig_raw) if orig_raw else {}
    except Exception:
        orig_settings = {}

    out_dir = ROOT / "build" / "sparkfx_5preset"
    out_dir.mkdir(parents=True, exist_ok=True)
    want = {k.strip() for k in args.presets.split(",") if k.strip()}
    selected = [p for p in PRESETS if not want or p["key"] in want]
    results = []
    try:
        for p in selected:
            results.append(run_preset(adb_bin, args.serial, args.port, orig_settings, p, out_dir))
    finally:
        if orig_settings:
            write_settings_on_device(adb_bin, args.serial, orig_settings)
            print("\n[*] Restored original user_settings.json on MuMu.")

    stitch_compare(results, ROOT / "build" / "sparkfx_5preset_compare.png")
    passed = sum(1 for r in results if r["ok"])
    print(f"\n=== 5-PRESET SUMMARY: {passed}/{len(results)} PASSED ===")
    sys.exit(0 if passed == len(results) else 1)


if __name__ == "__main__":
    main()

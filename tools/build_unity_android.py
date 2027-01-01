#!/usr/bin/env python3
"""
Unity ARM64 IL2CPP build wrapper with real-time timestamped progress streaming.

Usage:
    python tools/build_unity_android.py           # Unity ARM64 build only
    python tools/build_unity_android.py --beta    # Unity ARM64 + Beta standalone APK
    python tools/build_unity_android.py --pack    # Unity ARM64 + Release standalone APK
"""
import argparse
import os
import re
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

REPO_ROOT = Path(__file__).resolve().parent.parent
UNITY_EXE = Path(r"E:\Agent\TFTF-blender\toolchain\Unity_2020.3.31f1\Editor\Unity.exe")
PROJECT_DIR = Path(r"C:\tftf_nvme_cache\ShellProject")
UNITY_APK = PROJECT_DIR / "tftf-launcher-arm64-unity.apk"
UNITY_LOG = PROJECT_DIR / "unity-android-build.log"

MILESTONE_RE = re.compile(
    r"(DisplayProgressbar:|"
    r"Build completed|"
    r"Build succeeded|"
    r"Build failed|"
    r"BuildFailedException|"
    r"Recompile310Build|"
    r"error CS\d+|"
    r"Scripts have compiler errors|"
    r"IL2CPP|"
    r"il2cpp\.exe|"
    r"Building libil2cpp|"
    r"> Task :|"
    r"BUILD SUCCESSFUL|"
    r"BUILD FAILED|"
    r"Exiting batchmode|"
    r"Unloading \d+ unused Assets)",
    re.IGNORECASE,
)
SHADER_RE = re.compile(r'^Compiling shader "([^"]+)"')


def fmt_prefix(start_ts: float) -> str:
    now = datetime.now().strftime("%H:%M:%S")
    elapsed = int(time.monotonic() - start_ts)
    mm, ss = divmod(elapsed, 60)
    return f"[{now} +{mm:02d}:{ss:02d}]"


def log_line(start_ts: float, msg: str) -> None:
    print(f"{fmt_prefix(start_ts)} {msg}", flush=True)


def run_unity_build(all_logs: bool = False) -> int:
    start_ts = time.monotonic()
    env = os.environ.copy()
    env["TFTF_SHELL"] = "1"
    env["TFTF_ANDROID_ABI"] = "arm64-v8a"
    env["TFTF_310_OUTPUT"] = str(UNITY_APK)

    # Remove old log so tail starts cleanly on the new run
    if UNITY_LOG.exists():
        try:
            UNITY_LOG.unlink()
        except OSError:
            pass

    cmd = [
        str(UNITY_EXE),
        "-batchmode",
        "-nographics",
        "-quit",
        "-disable-assembly-updater",
        "-projectPath",
        str(PROJECT_DIR),
        "-buildTarget",
        "Android",
        "-executeMethod",
        "Recompile310Build.BuildAndroid",
        "-logFile",
        str(UNITY_LOG),
    ]

    log_line(start_ts, f"Launching Unity ARM64 IL2CPP build -> {UNITY_APK.name}")
    proc = subprocess.Popen(cmd, cwd=r"C:\\", env=env)

    pos = 0
    last_stage = "Initializing Unity"
    last_print_ts = start_ts
    last_milestone = ""
    shader_count = 0
    error_lines = []

    def process_new_lines() -> None:
        nonlocal pos, last_stage, last_print_ts, last_milestone, shader_count
        if not UNITY_LOG.exists():
            return
        try:
            with open(UNITY_LOG, "r", encoding="utf-8", errors="replace") as f:
                f.seek(pos)
                chunk = f.read()
                pos = f.tell()
        except OSError:
            return
        if not chunk:
            return

        for raw in chunk.splitlines():
            line = raw.strip()
            if not line:
                continue

            if "error CS" in line or "BuildFailedException" in line or "BUILD FAILED" in line:
                error_lines.append(line)

            if all_logs:
                log_line(start_ts, line)
                last_print_ts = time.monotonic()
                continue

            sm = SHADER_RE.match(line)
            if sm:
                shader_count += 1
                if shader_count == 1 or shader_count % 25 == 0:
                    last_stage = f"Compiling shaders ({shader_count} passes)"
                    log_line(start_ts, f"Compiling shaders... ({shader_count} passes, latest: {sm.group(1)})")
                    last_print_ts = time.monotonic()
                continue

            if MILESTONE_RE.search(line):
                if line.startswith("DisplayProgressbar:"):
                    stage = line.split(":", 1)[1].strip()
                    if stage and stage != last_stage:
                        last_stage = stage
                        log_line(start_ts, f"Stage: {stage}")
                        last_print_ts = time.monotonic()
                        last_milestone = line
                elif line != last_milestone:
                    # Keep output concise
                    display = line if len(line) <= 180 else line[:177] + "..."
                    log_line(start_ts, display)
                    last_print_ts = time.monotonic()
                    last_milestone = line

    while proc.poll() is None:
        process_new_lines()
        now_m = time.monotonic()
        if now_m - last_print_ts >= 15.0:
            log_line(start_ts, f"... running ({last_stage})")
            last_print_ts = now_m
        time.sleep(0.3)

    # Flush remaining log lines after Unity exits
    process_new_lines()
    rc = proc.returncode
    elapsed = time.monotonic() - start_ts
    log_line(start_ts, f"Unity finished with exit code {rc} in {elapsed:.1f}s (log: {UNITY_LOG})")
    if rc != 0 and error_lines:
        log_line(start_ts, "=== Error summary ===")
        for e in error_lines[-20:]:
            print(f"  {e}", flush=True)
    return rc


def run_apk_pack(beta: bool, start_ts: float) -> int:
    cmd = [sys.executable, str(REPO_ROOT / "tools" / "build_standalone_1_0.py")]
    if beta:
        cmd.append("--beta")
    label = "Beta" if beta else "Release"
    log_line(start_ts, f"Starting {label} standalone APK packaging...")
    env = os.environ.copy()
    env["PYTHONIOENCODING"] = "utf-8"
    proc = subprocess.Popen(
        cmd,
        cwd=str(REPO_ROOT),
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        encoding="utf-8",
        errors="replace",
        bufsize=1,
    )
    assert proc.stdout is not None
    for line in proc.stdout:
        text = line.rstrip()
        if text:
            log_line(start_ts, text)
    rc = proc.wait()
    log_line(start_ts, f"APK packaging finished with exit code {rc}")
    return rc


def main() -> int:
    parser = argparse.ArgumentParser(description="Build Unity ARM64 IL2CPP with timestamped logs.")
    parser.add_argument("--beta", action="store_true", help="Also package Beta standalone APK.")
    parser.add_argument("--pack", action="store_true", help="Also package Release standalone APK.")
    parser.add_argument("--all-logs", action="store_true", help="Stream all Unity log lines unfiltered.")
    args = parser.parse_args()

    total_start = time.monotonic()
    rc = run_unity_build(all_logs=args.all_logs)
    if rc != 0:
        return rc

    if args.beta or args.pack:
        rc = run_apk_pack(beta=args.beta, start_ts=total_start)
        if rc != 0:
            return rc

    total_elapsed = time.monotonic() - total_start
    log_line(total_start, f"ALL DONE in {total_elapsed:.1f}s")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

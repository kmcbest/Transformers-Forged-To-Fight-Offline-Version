# -*- coding: utf-8 -*-
"""Automated quality gate for forward-engineering C# bot skills (Tftf.Skills).

Checks:
  1. Pure C# hygiene (no UnityEngine, C# 5 compile via csc.exe, OnFightReset, Evade dual-branch).
  2. Dispatcher registration & unit test coverage in tools/test_skills_csharp.cs.
  3. Cross-layer closure: every ApplyBuff(..., "literal") exists in Server/data/stat_modifiers.json,
     every bot modifier's appearance exists in Server/data/stat_mod_appears.json,
     6-char hex color without '#' on appr_* entries, and DOT per-tick >= 1.0.
  4. Runs build/test_skills.exe and requires 0 failed assertions.

Usage:
  python tools/check_csharp_skills.py
"""
import sys
import os
import re
import json
import glob
import shutil
import subprocess
from pathlib import Path

if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8')
if hasattr(sys.stderr, 'reconfigure'):
    sys.stderr.reconfigure(encoding='utf-8')

REPO_ROOT = Path(__file__).resolve().parent.parent
SKILLS_DIR = REPO_ROOT / "mono310" / "launcher" / "shell" / "Tftf" / "Skills"
BOTS_DIR = SKILLS_DIR / "Bots"
DISPATCHER_CS = SKILLS_DIR / "TftfSkillDispatcher.cs"
TEST_CS = REPO_ROOT / "tools" / "test_skills_csharp.cs"
STAT_MODS_JSON = REPO_ROOT / "Server" / "data" / "stat_modifiers.json"
STAT_APPEARS_JSON = REPO_ROOT / "Server" / "data" / "stat_mod_appears.json"

LEGACY_MODS = {
    "my_test_mod", "kit_bleed", "kit_shock", "kit_burn", "gp_evade_callout"
}
LEGACY_APPEARS = {
    "my_test_app", "kit_bleed", "kit_shock", "kit_burn",
    "dmg_bleed", "dmg_shock", "dmg_burn", "appr_gp_evade_callout"
}
HEX6_RE = re.compile(r"^[0-9A-Fa-f]{6}$")


def strip_c_comments(text: str) -> str:
    text = re.sub(r"/\*.*?\*/", "", text, flags=re.S)
    text = re.sub(r"//.*", "", text)
    return text


def find_csc() -> str:
    win_csc = r"C:\Windows\Microsoft.NET\Framework64\v4.0.30319\csc.exe"
    if os.path.exists(win_csc):
        return win_csc
    for name in ("csc.exe", "csc", "mcs"):
        found = shutil.which(name)
        if found:
            return found
    return ""


def main() -> int:
    errors = []
    warnings = []

    if not STAT_MODS_JSON.exists() or not STAT_APPEARS_JSON.exists():
        print("[GATE FAIL] Missing Server/data/stat_modifiers.json or stat_mod_appears.json")
        return 1

    stat_mods = json.loads(STAT_MODS_JSON.read_text(encoding="utf-8", errors="replace"))
    stat_appears = json.loads(STAT_APPEARS_JSON.read_text(encoding="utf-8", errors="replace"))
    dispatcher_txt = strip_c_comments(DISPATCHER_CS.read_text(encoding="utf-8", errors="replace"))
    test_txt = TEST_CS.read_text(encoding="utf-8", errors="replace")

    bot_files = sorted(BOTS_DIR.glob("*.cs"))
    if not bot_files:
        errors.append("No bot skill files found in Skills/Bots/")

    checked_classes = []

    # 1. Static checks on every Skills/Bots/*.cs
    for cs_path in bot_files:
        raw = cs_path.read_text(encoding="utf-8", errors="replace")
        nc = strip_c_comments(raw)
        rel = cs_path.relative_to(REPO_ROOT).as_posix()

        # 1a. No UnityEngine dependency
        if re.search(r"\busing\s+UnityEngine\b", nc):
            errors.append(f"[{rel}] Forbidden 'using UnityEngine' in pure C# skill file.")

        # 1b. Find BotSkillBase subclass
        m_cls = re.search(r"\bclass\s+([A-Za-z0-9_]+)\s*:\s*BotSkillBase\b", nc)
        if not m_cls:
            errors.append(f"[{rel}] Does not declare a subclass of BotSkillBase.")
            continue
        cls_name = m_cls.group(1)
        checked_classes.append(cls_name)

        # 1c. Registered in TftfSkillDispatcher.cs
        if f"new {cls_name}()" not in dispatcher_txt:
            errors.append(f"[{rel}] Class '{cls_name}' is not registered in TftfSkillDispatcher.cs.")

        # 1d. State fields require OnFightReset
        has_state_arr = bool(re.search(r"\bnew\s+[A-Za-z0-9_]+\s*\[\s*2\s*\]", nc))
        has_reset = bool(re.search(r"\boverride\s+void\s+OnFightReset\s*\(", nc))
        if has_state_arr and not has_reset:
            errors.append(f"[{rel}] Declares per-player [2] state arrays without overriding OnFightReset.")

        # 1e. Evade dual-branch & callout check
        if re.search(r"\boverride\s+bool\s+OnEvadeCheck\s*\(", nc):
            if not re.search(r"\boverride\s+void\s+OnEvadeTriggered\s*\(", nc):
                errors.append(f"[{rel}] Overrides OnEvadeCheck without overriding OnEvadeTriggered.")
            elif "gp_evade_callout" not in nc:
                errors.append(f"[{rel}] Overrides OnEvadeCheck/OnEvadeTriggered without applying 'gp_evade_callout'.")

        # 1f. Every ApplyBuff(..., "literal") must exist in stat_modifiers.json
        for m_apply in re.finditer(r'\bApplyBuff\s*\([^,]+,\s*"([^"]+)"', nc):
            mod_id = m_apply.group(1)
            if mod_id not in stat_mods:
                errors.append(f"[{rel}] ApplyBuff references missing stat_modifiers.json key: '{mod_id}'.")

        # 1g. Unit test presence check (class prefix or display name in test_skills_csharp.cs)
        m_prefix = re.search(r'BotPrefix\s*\{\s*get\s*\{\s*return\s*"([^"]+)"', nc)
        prefix = m_prefix.group(1) if m_prefix else cls_name.lower()
        if prefix.lower() not in test_txt.lower() and cls_name not in test_txt:
            errors.append(f"[{rel}] No unit test coverage found for '{cls_name}' (prefix '{prefix}') in tools/test_skills_csharp.cs.")

    # 2. Validate stat_modifiers.json & stat_mod_appears.json contracts
    for mod_id, row in stat_mods.items():
        if not isinstance(row, dict) or mod_id in LEGACY_MODS:
            continue
        # Appearance reference closure
        apprs = row.get("a", [])
        if isinstance(apprs, str):
            errors.append(f"[stat_modifiers.json:{mod_id}] Field 'a' must be a list, got string '{apprs}'.")
        elif isinstance(apprs, list):
            for aid in apprs:
                if aid and aid not in stat_appears:
                    errors.append(f"[stat_modifiers.json:{mod_id}] Missing appearance '{aid}' in stat_mod_appears.json.")
        # List-type checks
        for list_key in ("tr", "uit", "au"):
            val = row.get(list_key)
            if val is not None and not isinstance(val, list):
                errors.append(f"[stat_modifiers.json:{mod_id}] Field '{list_key}' must be a list.")
        # DOT per-tick >= 1.0 check
        btype = str(row.get("t", ""))
        dur = float(row.get("d", 0.0) or 0.0)
        mag = float(row.get("m", 0.0) or 0.0)
        if btype.startswith("dmg_") and dur > 0.0:
            per_tick = mag / (dur * 2.0)
            if per_tick < 1.0:
                errors.append(
                    f"[stat_modifiers.json:{mod_id}] DOT '{btype}' per-tick damage {per_tick:.3f} < 1.0 "
                    f"(m={mag}, d={dur}) will truncate to 0 in client!"
                )

    for aid, arow in stat_appears.items():
        if not isinstance(arow, dict) or aid in LEGACY_APPEARS:
            continue
        for ckey in ("tc", "gt", "gb"):
            cval = arow.get(ckey)
            if cval is not None and cval != "":
                if not isinstance(cval, str) or not HEX6_RE.match(cval):
                    errors.append(f"[stat_mod_appears.json:{aid}] Color '{ckey}'='{cval}' must be 6-char hex without '#'.")

    # 3. Compile & run C# headless unit tests
    csc = find_csc()
    if not csc:
        errors.append("C# compiler (csc.exe / mcs) not found in PATH or .NET Framework64.")
    else:
        build_dir = REPO_ROOT / "build"
        build_dir.mkdir(parents=True, exist_ok=True)
        out_exe = build_dir / "test_skills.exe"
        cs_inputs = (
            [str(p) for p in sorted(SKILLS_DIR.glob("*.cs"))]
            + [str(p) for p in bot_files]
            + [str(TEST_CS)]
        )
        cmd_compile = [csc, "/nologo", f"/out:{out_exe}"] + cs_inputs
        comp = subprocess.run(cmd_compile, capture_output=True, text=True, encoding="utf-8", errors="replace")
        if comp.returncode != 0:
            errors.append(f"[csc compile failed]\n{comp.stdout}\n{comp.stderr}")
        else:
            run_res = subprocess.run([str(out_exe)], capture_output=True, text=True, encoding="utf-8", errors="replace")
            print(run_res.stdout.strip())
            if run_res.returncode != 0:
                errors.append(f"[test_skills.exe failed with exit code {run_res.returncode}]\n{run_res.stderr}")

    print("\n--- C# Skill Gate Summary ---")
    print(f"Bot skills checked: {len(checked_classes)} ({', '.join(checked_classes)})")
    print(f"stat_modifiers entries: {len(stat_mods)} | stat_mod_appears entries: {len(stat_appears)}")
    if warnings:
        for w in warnings:
            print(f"[WARN] {w}")
    if errors:
        for e in errors:
            print(f"[FAIL] {e}")
        print(f"\n[GATE FAIL] {len(errors)} error(s) found.")
        return 1

    print("\n[GATE PASS] All static contracts, cross-layer IDs, and C# unit tests passed!")
    return 0


if __name__ == "__main__":
    sys.exit(main())

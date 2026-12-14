import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

WIN64_DIR = Path(r"E:\Agent\TFTF-upstream\build\TFTF-Revival-Win64")
TFTF_EXE = WIN64_DIR / "TFTF.exe"
APPDATA_BASE = Path(os.environ["USERPROFILE"]) / "AppData" / "LocalLow" / "Unicron's Lair" / "Transformers Forged to Fight Revival"
CFG_PATH = APPDATA_BASE / "tftf" / "autotest.txt"
LOG_DIR = Path(r"C:\tftf_nvme_cache\pc_autotest_logs")


def encode_script(steps):
    if not steps:
        return ""
    out = []
    for st in steps:
        act = str(st.get("action", "")).upper()
        if act in ("WAIT", "BLOCK"):
            ms = int(st.get("duration_ms", 500))
            out.append(f"{act}:{ms}")
        elif act == "SET_HP":
            ratio = float(st.get("hp_ratio", st.get("value", 0.5)))
            out.append(f"SET_HP:{ratio}")
        elif act == "SET_MANA":
            val = float(st.get("mana", st.get("value", 1.0)))
            out.append(f"SET_MANA:{val}")
        elif act == "APPLY_BUFF":
            mod_id = str(st.get("mod_id", st.get("buff_id", st.get("id", "")))).strip()
            if mod_id:
                out.append(f"APPLY_BUFF:{mod_id}")
        else:
            rep = int(st.get("repeat", 1))
            out.append(f"{act}:{rep}")
    return ",".join(out)


def encode_initial_buffs(buffs):
    if not buffs:
        return ""
    out = []
    for b in buffs:
        bid = str(b.get("id", b.get("mod_id", ""))).strip()
        if not bid:
            continue
        dur = float(b.get("dur", b.get("duration", 0.0)))
        stacks = int(b.get("stacks", b.get("count", 1)))
        out.append(f"{bid}:{dur}:{stacks}")
    return ";".join(out)


def write_cfg(sc):
    p0 = sc.get("p0", {})
    p1 = sc.get("p1", {})
    lines = [
        f"name={sc.get('name', 'scenario')}",
        f"p0={p0.get('bid', 'motormaster_gs_voyager2015')}",
        f"p1={p1.get('bid', 'optimusprime_cin_tf')}",
        f"p0_mana={p0.get('mana', 0.0)}",
        f"p1_mana={p1.get('mana', 0.0)}",
        f"p0_hp={p0.get('hp_ratio', 1.0)}",
        f"p1_hp={p1.get('hp_ratio', 1.0)}",
        f"p0_invincible={1 if sc.get('player_invincible', 1) else 0}",
        f"p1_invincible={1 if p1.get('invincible_dummy', 1) else 0}",
        f"p1_freeze_ai={1 if p1.get('freeze_ai', 1) else 0}",
        f"p0_initial_buffs={encode_initial_buffs(p0.get('initial_buffs', []))}",
        f"p1_initial_buffs={encode_initial_buffs(p1.get('initial_buffs', []))}",
        f"p0_script={encode_script(sc.get('p0_script', []))}",
        f"p1_script={encode_script(sc.get('p1_script', []))}",
    ]
    CFG_PATH.parent.mkdir(parents=True, exist_ok=True)
    CFG_PATH.write_text("\n".join(lines) + "\n", encoding="utf-8")


def parse_log(log_text):
    hits = []
    buffs = []
    dots = []
    for line in log_text.splitlines():
        if "[AUTOTEST_HIT]" in line:
            kv = dict(re.findall(r"(\w+)=([^\s]+)", line))
            hits.append(kv)
        elif "[AUTOTEST_BUFF]" in line:
            kv = dict(re.findall(r"(\w+)=([^\s]+)", line))
            buffs.append(kv)
        elif "[AUTOTEST_DOT]" in line:
            kv = dict(re.findall(r"(\w+)=([^\s]+)", line))
            dots.append(kv)
    return hits, buffs, dots


def check_assertions(sc, log_text):
    ass = sc.get("assertions", {})
    hits, buffs, dots = parse_log(log_text)
    failures = []

    for req in ass.get("must_hit_connected", []):
        matched = []
        for h in hits:
            if "attacker" in req and h.get("attacker") != req["attacker"]:
                continue
            if "sp" in req and int(h.get("sp", -1)) != int(req["sp"]):
                continue
            if "heavy" in req and int(h.get("heavy", 0)) != int(req["heavy"]):
                continue
            if "ranged" in req and int(h.get("ranged", 0)) != int(req["ranged"]):
                continue
            if "blocked" in req and int(h.get("blocked", 0)) != int(req["blocked"]):
                continue
            matched.append(h)
        min_c = int(req.get("min_count", 1))
        if len(matched) < min_c:
            failures.append(f"must_hit_connected {req} got {len(matched)} < {min_c}")

    for req in ass.get("must_crit", []):
        matched = []
        for h in hits:
            if int(h.get("crit", 0)) != 1:
                continue
            if "attacker" in req and h.get("attacker") != req["attacker"]:
                continue
            if "sp" in req and int(h.get("sp", -1)) != int(req["sp"]):
                continue
            matched.append(h)
        min_c = int(req.get("min_count", 1))
        if len(matched) < min_c:
            failures.append(f"must_crit {req} got {len(matched)} < {min_c}")

    for req in ass.get("must_apply_buffs", []):
        tgt = req.get("target")
        sub = req.get("mod_substr", "")
        min_c = int(req.get("min_count", 1))
        cnt = sum(1 for b in buffs if (not tgt or b.get("target") == tgt) and sub in b.get("mod", ""))
        if cnt < min_c:
            failures.append(f"must_apply_buffs target={tgt} substr={sub} got {cnt} < {min_c}")

    for req in ass.get("must_not_apply_buffs", []):
        tgt = req.get("target")
        sub = req.get("mod_substr", "")
        cnt = sum(1 for b in buffs if (not tgt or b.get("target") == tgt) and sub in b.get("mod", ""))
        if cnt > 0:
            failures.append(f"must_not_apply_buffs target={tgt} substr={sub} got {cnt} > 0")

    for req in ass.get("must_dot_tick", []):
        tgt = req.get("target")
        min_t = int(req.get("min_ticks", 1))
        min_d = float(req.get("min_dmg", 0.0))
        matched = [d for d in dots if (not tgt or d.get("target") == tgt) and float(d.get("dmg", 0)) >= min_d]
        if len(matched) < min_t:
            failures.append(f"must_dot_tick target={tgt} got {len(matched)} < {min_t}")

    if "min_p1_damage" in ass:
        total = sum(float(h.get("dmg", 0)) for h in hits if h.get("target") == "P1")
        total += sum(float(d.get("dmg", 0)) for d in dots if d.get("target") == "P1")
        if total < float(ass["min_p1_damage"]):
            failures.append(f"min_p1_damage got {total:.1f} < {ass['min_p1_damage']}")

    return failures, len(hits), len(buffs), len(dots)


def run_one(json_path, gui=False):
    sc = json.loads(Path(json_path).read_text(encoding="utf-8"))
    name = sc.get("name", Path(json_path).stem)
    subprocess.run(["taskkill", "/F", "/IM", "TFTF.exe"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    write_cfg(sc)

    if gui:
        print(f"🎬 Launching GUI scenario: {name} ({sc.get('banner', '')})")
        subprocess.run(["schtasks", "/run", "/tn", "LaunchTFTF_GUI"], check=False)
        return True

    LOG_DIR.mkdir(parents=True, exist_ok=True)
    log_path = LOG_DIR / f"{name}.log"
    if log_path.exists():
        log_path.unlink()

    timeout_s = max(45, int(sc.get("max_duration_ms", 25000) / 1000) + 25)
    t0 = time.time()
    proc = subprocess.Popen(
        [str(TFTF_EXE), "-batchmode", "-nographics", "-logFile", str(log_path)],
        cwd=str(WIN64_DIR),
    )
    try:
        proc.wait(timeout=timeout_s)
    except subprocess.TimeoutExpired:
        proc.kill()
        print(f"❌ {name}: TIMEOUT ({timeout_s}s)")
        return False

    elapsed = time.time() - t0
    log_text = log_path.read_text(encoding="utf-8", errors="replace") if log_path.exists() else ""
    failures, n_hits, n_buffs, n_dots = check_assertions(sc, log_text)
    if not failures:
        print(f"✅ PASS {name} ({elapsed:.1f}s) | hits={n_hits} buffs={n_buffs} dots={n_dots}")
        return True
    print(f"❌ FAIL {name} ({elapsed:.1f}s) | hits={n_hits} buffs={n_buffs} dots={n_dots}")
    for f in failures:
        print(f"   - {f}")
    return False


def main():
    args = sys.argv[1:]
    gui = False
    if "--gui" in args:
        gui = True
        args.remove("--gui")
    if not args:
        print("Usage: python tools/run_pc_autotest.py [--gui] <scenario1.json> [scenario2.json ...]")
        sys.exit(2)
    ok_all = True
    for p in args:
        if not run_one(p, gui=gui):
            ok_all = False
    sys.exit(0 if ok_all else 1)


if __name__ == "__main__":
    main()

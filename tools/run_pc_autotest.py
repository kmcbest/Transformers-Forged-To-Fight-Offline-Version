import argparse
import hashlib
import json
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

UPSTREAM_ROOT = Path(r"E:\Agent\TFTF-upstream")
WIN64_DIR = UPSTREAM_ROOT / "build" / "TFTF-Revival-Win64"
TFTF_EXE = WIN64_DIR / "TFTF.exe"
SKILLS_BOTS_DIR = UPSTREAM_ROOT / "mono310" / "launcher" / "shell" / "Tftf" / "Skills" / "Bots"
SCENARIOS_DIR = Path(r"E:\Agent\TFTF\tools\autotest_scenarios")
APPDATA_BASE = (
    Path(os.environ["USERPROFILE"])
    / "AppData"
    / "LocalLow"
    / "Unicron's Lair"
    / "Transformers Forged to Fight Revival"
)
CFG_PATH = APPDATA_BASE / "tftf" / "autotest.txt"
APPDATA_SERVER_DIR = APPDATA_BASE / "tftf" / "Server"
WIN64_SERVER_ZIP = WIN64_DIR / "TFTF_Data" / "StreamingAssets" / "tftf_server.zip"
SERVER_SHA_MARK = APPDATA_BASE / "tftf" / ".autotest_server_zip_sha"
LOG_DIR = Path(r"C:\tftf_nvme_cache\pc_autotest_logs")
STATUS_PATH = LOG_DIR / "pc_autotest_status.json"
FAIL_REPORT_PATH = LOG_DIR / "last_run_failures.json"

# 48 migrated C# skills with existing reverse-eng scenarios (Chromia has 0 scenarios yet).
# Ordered alphabetically by bot key and split into 5 batches (~10 bots/batch).
BOT_REGISTRY = [
    # (bot_key, skill_cs_filename, zh_name, scenario_glob_prefix)
    ("arcee", "ArceeSkill.cs", "阿尔茜", "arcee_test_"),
    ("barricade", "BarricadeSkill.cs", "路障", "barricade_test_"),
    ("blaster", "BlasterSkill.cs", "录音机", "blaster_test_"),
    ("bludgeon", "BludgeonSkill.cs", "雷震", "bludgeon_test_"),
    ("bonecrusher", "BonecrusherSkill.cs", "碎骨魔", "bonecrusher_test_"),
    ("bumblebee_dotm", "MovieBumblebeeSkill.cs", "电影大黄蜂", "bumblebee_dotm_test_"),
    ("bumblebee_g1", "G1BumblebeeSkill.cs", "小黄蜂", "bumblebee_g1_test_"),
    ("cheetor", "CheetorSkill.cs", "黄豹", "cheetor_test_"),
    ("cliffjumper", "CliffjumperSkill.cs", "飞过山", "cliffjumper_test_"),
    ("cyclonus", "CyclonusSkill.cs", "狂飙", "cyclonus_test_"),
    ("dinobot_bw", "DinobotSkill.cs", "恐龙勇士", "dinobot_bw_test_"),
    ("dirge", "DirgeSkill.cs", "挽歌", "dirge_test_"),
    ("drift", "DriftSkill.cs", "漂移", "drift_test_"),
    ("grimlock", "GrimlockSkill.cs", "钢锁", "grimlock_test_"),
    ("grindor", "GrindorSkill.cs", "碾碎器", "grindor_test_"),
    ("hotrod", "HotRodSkill.cs", "热破", "hotrod_test_"),
    ("hound", "HoundSkill.cs", "探长", "hound_test_"),
    ("ironhide_cin", "MovieIronhideSkill.cs", "电影铁皮", "ironhide_cin_test_"),
    ("ironhide_gs", "G1IronhideSkill.cs", "G1铁皮", "ironhide_gs_test_"),
    ("jazz", "JazzSkill.cs", "爵士", "jazz_test_"),
    ("jetfire", "JetfireSkill.cs", "天火", "jetfire_test_"),
    ("kickback", "KickbackSkill.cs", "反冲", "kickback_test_"),
    ("megatron_rotf", "MovieMegatronSkill.cs", "电影威震天", "megatron_rotf_test_"),
    ("mirage", "MirageSkill.cs", "幻影", "mirage_test_"),
    ("mixmaster", "MixmasterSkill.cs", "搅拌者", "mixmaster_test_"),
    ("motormaster", "MotormasterSkill.cs", "汽车大师", "motormaster_test_"),
    ("necrotronus", "NecrotronusSkill.cs", "亡灵天尊", "necrotronus_test_"),
    ("optimus_g1", "G1OptimusSkill.cs", "G1擎天柱", "optimus_g1_test_"),
    ("optimus_mv", "MovieOptimusSkill.cs", "电影擎天柱", "optimus_mv_test_"),
    ("optimusprimal", "OptimusPrimalSkill.cs", "猩猩队长", "optimusprimal_test_"),
    ("ramjet", "RamjetSkill.cs", "喷气机", "ramjet_test_"),
    ("ratchet", "RatchetSkill.cs", "救护车", "ratchet_test_"),
    ("rhinox", "RhinoxSkill.cs", "犀牛", "rhinox_test_"),
    ("rodimusprime", "RodimusSkill.cs", "补天士", "rodimusprime_test_"),
    ("scorponok", "ScorponokSkill.cs", "巨蝎勇士", "scorponok_test_"),
    ("shockwave", "ShockwaveSkill.cs", "震荡波", "shockwave_test_"),
    ("sideswipe", "G1SideswipeSkill.cs", "横炮", "sideswipe_test_"),
    ("sideswipe_cin", "MovieSideswipeSkill.cs", "电影横炮", "sideswipe_cin_test_"),
    ("skywarp", "SkywarpSkill.cs", "闹翻天", "skywarp_test_"),
    ("slipstream", "SlipstreamSkill.cs", "滑流", "slipstream_test_"),
    ("soundblaster", "SoundblasterSkill.cs", "音板", "soundblaster_test_"),
    ("soundwave", "SoundwaveSkill.cs", "声波", "soundwave_test_"),
    ("starscream", "StarscreamSkill.cs", "红蜘蛛", "starscream_test_"),
    ("sunstreaker", "SunstreakerSkill.cs", "飞毛腿", "sunstreaker_test_"),
    ("tantrum", "TantrumSkill.cs", "野牛", "tantrum_test_"),
    ("thundercracker", "ThundercrackerSkill.cs", "惊天雷", "thundercracker_test_"),
    ("ultramagnus", "UltraMagnusSkill.cs", "通天晓", "ultramagnus_test_"),
    ("windblade", "WindbladeSkill.cs", "风刃", "windblade_test_"),
]

BATCH_SIZE = 10
BOT_BY_KEY = {b[0]: b for b in BOT_REGISTRY}
BOT_BY_PREFIX = sorted(BOT_REGISTRY, key=lambda x: len(x[3]), reverse=True)


def sha256_file(path: Path) -> str:
    if not path or not path.exists():
        return ""
    return hashlib.sha256(path.read_bytes()).hexdigest()[:16]


def get_batch_bots(batch_idx: int):
    start = (batch_idx - 1) * BATCH_SIZE
    return BOT_REGISTRY[start : start + BATCH_SIZE]


def get_num_batches() -> int:
    return (len(BOT_REGISTRY) + BATCH_SIZE - 1) // BATCH_SIZE


def find_bot_for_scenario(json_path: Path):
    name = json_path.name.lower()
    for entry in BOT_BY_PREFIX:
        if name.startswith(entry[3]):
            return entry
    return None


def scenarios_for_bot(bot_entry):
    prefix = bot_entry[3]
    if not SCENARIOS_DIR.exists():
        return []
    return sorted(SCENARIOS_DIR.glob(f"{prefix}*.json"))


def load_status() -> dict:
    if STATUS_PATH.exists():
        try:
            return json.loads(STATUS_PATH.read_text(encoding="utf-8"))
        except Exception:
            pass
    return {"scenarios": {}}


def save_status(status: dict):
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    STATUS_PATH.write_text(json.dumps(status, ensure_ascii=False, indent=2), encoding="utf-8")


def encode_script(steps):
    if not steps:
        return ""
    out = []
    for st in steps:
        act = str(st.get("action", "")).upper()
        if act == "WAIT":
            ms = int(st.get("duration_ms", 500))
            out.append(f"WAIT:{ms}")
        elif act == "BLOCK":
            ms = int(st.get("hold_ms", st.get("duration_ms", 500)))
            out.append(f"BLOCK:{ms}")
        elif act == "SET_HP":
            ratio = float(st.get("hp_ratio", st.get("value", 0.5)))
            out.append(f"SET_HP:{ratio}")
        elif act == "SET_MANA":
            val = float(st.get("mana", st.get("value", 1.0)))
            out.append(f"SET_MANA:{val}")
        elif act == "APPLY_BUFF":
            mod_id = str(st.get("mod_id", st.get("buff_id", st.get("id", "")))).strip()
            if mod_id:
                tgt = str(st.get("target", "")).strip().upper()
                dur = float(st.get("dur", st.get("duration", 0.0)))
                stacks = int(st.get("stacks", st.get("count", 1)))
                out.append(f"APPLY_BUFF:{mod_id}|{tgt}|{dur}|{stacks}")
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
    evades = []
    lines = log_text.splitlines()
    for line in lines:
        if "[AUTOTEST_HIT]" in line:
            hits.append(dict(re.findall(r"(\w+)=([^\s]+)", line)))
        elif "[AUTOTEST_BUFF]" in line:
            buffs.append(dict(re.findall(r"(\w+)=([^\s]+)", line)))
        elif "[AUTOTEST_DOT]" in line:
            dots.append(dict(re.findall(r"(\w+)=([^\s]+)", line)))
        elif "[AUTOTEST_EVADE]" in line:
            evades.append(dict(re.findall(r"(\w+)=([^\s]+)", line)))
    return hits, buffs, dots, evades, lines


def check_assertions(sc, log_text, check_log_substrings=True):
    ass = sc.get("assertions", {})
    hits, buffs, dots, evades, lines = parse_log(log_text)
    failures = []

    if "[AUTOTEST] FAIL missing hero" in log_text:
        failures.append("missing hero in LaunchDirectFight")

    for req in ass.get("must_hit_connected", []):
        matched = []
        for h in hits:
            if "attacker" in req and h.get("attacker") != req["attacker"]:
                continue
            if "target" in req and h.get("target") != req["target"]:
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
        if "max_count" in req and len(matched) > int(req["max_count"]):
            failures.append(f"must_hit_connected {req} got {len(matched)} > {req['max_count']}")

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
        default_min = 0 if "max_count" in req else 1
        min_c = int(req.get("min_count", default_min))
        cnt = sum(1 for b in buffs if (not tgt or b.get("target") == tgt) and sub in b.get("mod", ""))
        if cnt < min_c:
            failures.append(f"must_apply_buffs {tgt}:{sub} got {cnt} < {min_c}")
        if "max_count" in req and cnt > int(req["max_count"]):
            failures.append(f"must_apply_buffs {tgt}:{sub} got {cnt} > {req['max_count']}")

    for key in ("must_not_apply_buffs", "forbid_apply_buffs"):
        for req in ass.get(key, []):
            tgt = req.get("target")
            sub = req.get("mod_substr", "")
            cnt = sum(1 for b in buffs if (not tgt or b.get("target") == tgt) and sub in b.get("mod", ""))
            if cnt > 0:
                failures.append(f"{key} {tgt}:{sub} got {cnt} > 0")

    for req in ass.get("must_dot_tick", []):
        tgt = req.get("target")
        min_t = int(req.get("min_ticks", 1))
        min_d = float(req.get("min_dmg", 0.0))
        matched = [d for d in dots if (not tgt or d.get("target") == tgt) and float(d.get("dmg", 0)) >= min_d]
        if len(matched) < min_t:
            failures.append(f"must_dot_tick {tgt} got {len(matched)} < {min_t}")

    if "min_p1_damage" in ass:
        total = sum(float(h.get("dmg", 0)) for h in hits if h.get("target") == "P1")
        total += sum(float(d.get("dmg", 0)) for d in dots if d.get("target") == "P1")
        if total < float(ass["min_p1_damage"]):
            failures.append(f"min_p1_damage got {total:.1f} < {ass['min_p1_damage']}")

    for req in ass.get("must_evade", []):
        tgt = req.get("target")
        ranged = req.get("ranged")
        min_c = int(req.get("min_count", 1))
        matched = [
            e
            for e in evades
            if (not tgt or e.get("target") == tgt)
            and (ranged is None or int(e.get("ranged", -1)) == int(ranged))
        ]
        if len(matched) < min_c:
            failures.append(f"must_evade tgt={tgt} ranged={ranged} got {len(matched)} < {min_c}")

    if check_log_substrings:
        for req in ass.get("must_log_substrings", []):
            if isinstance(req, str):
                substr, min_c, max_c = req, 1, None
            else:
                substr = req.get("substr", "")
                default_min = 0 if "max_count" in req else 1
                min_c = int(req.get("min_count", default_min))
                max_c = req.get("max_count")
            if substr == "blk=1":
                cnt = sum(1 for ln in lines if "blk=1" in ln or "blocked=1" in ln)
            else:
                cnt = sum(1 for ln in lines if substr and substr in ln)
            if cnt < min_c:
                failures.append(f"must_log '{substr}' got {cnt} < {min_c}")
            if max_c is not None and cnt > int(max_c):
                failures.append(f"must_log '{substr}' got {cnt} > {int(max_c)}")

        for key in ("must_not_log_substrings", "forbid_log_substrings"):
            for req in ass.get(key, []):
                substr = req if isinstance(req, str) else req.get("substr", "")
                cnt = sum(1 for ln in lines if substr and substr in ln)
                if cnt > 0:
                    failures.append(f"{key} '{substr}' got {cnt} > 0")

    return failures, {"hits": len(hits), "buffs": len(buffs), "dots": len(dots), "evades": len(evades)}


def should_skip_passed(json_path: Path, status: dict) -> bool:
    rec = status.get("scenarios", {}).get(json_path.name)
    if not rec or rec.get("status") != "PASS":
        return False
    cur_sc_sha = sha256_file(json_path)
    if rec.get("scenario_sha") != cur_sc_sha:
        return False
    bot = find_bot_for_scenario(json_path)
    if bot:
        cur_sk_sha = sha256_file(SKILLS_BOTS_DIR / bot[1])
        if rec.get("skill_sha") != cur_sk_sha:
            return False
    return True


def run_one(json_path: Path, status: dict, gui=False, check_log_substrings=True):
    sc = json.loads(json_path.read_text(encoding="utf-8"))
    name = sc.get("name", json_path.stem)
    subprocess.run(["taskkill", "/F", "/IM", "TFTF.exe"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    write_cfg(sc)

    if gui:
        print(f"🎬 GUI: {name} ({sc.get('banner', '')})")
        subprocess.run(["schtasks", "/run", "/tn", "LaunchTFTF_GUI"], check=False)
        return "GUI", [], 0.0

    LOG_DIR.mkdir(parents=True, exist_ok=True)
    log_path = LOG_DIR / f"{name}.log"
    if log_path.exists():
        log_path.unlink()

    timeout_s = max(55, int(sc.get("max_duration_ms", 25000) / 1000) + 40)
    t0 = time.time()
    proc = subprocess.Popen(
        [str(TFTF_EXE), "-batchmode", "-nographics", "-logFile", str(log_path)],
        cwd=str(WIN64_DIR),
    )
    bot = find_bot_for_scenario(json_path)
    sc_sha = sha256_file(json_path)
    sk_sha = sha256_file(SKILLS_BOTS_DIR / bot[1]) if bot else ""

    try:
        proc.wait(timeout=timeout_s)
    except subprocess.TimeoutExpired:
        proc.kill()
        elapsed = time.time() - t0
        rec = {
            "status": "TIMEOUT",
            "elapsed_s": round(elapsed, 1),
            "scenario_sha": sc_sha,
            "skill_sha": sk_sha,
            "bot": bot[0] if bot else "",
            "failures": [f"TIMEOUT ({timeout_s}s)"],
            "log": str(log_path),
            "ts": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        }
        status["scenarios"][json_path.name] = rec
        save_status(status)
        print(f"⏱️ TIMEOUT {json_path.name} ({elapsed:.1f}s)")
        return "TIMEOUT", rec["failures"], elapsed

    elapsed = time.time() - t0
    log_text = log_path.read_text(encoding="utf-8", errors="replace") if log_path.exists() else ""
    failures, stats = check_assertions(sc, log_text, check_log_substrings=check_log_substrings)
    st_label = "PASS" if not failures else "FAIL"
    rec = {
        "status": st_label,
        "elapsed_s": round(elapsed, 1),
        "scenario_sha": sc_sha,
        "skill_sha": sk_sha,
        "bot": bot[0] if bot else "",
        "stats": stats,
        "failures": failures,
        "log": str(log_path),
        "ts": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    }
    status["scenarios"][json_path.name] = rec
    save_status(status)

    stat_str = f"h={stats['hits']} b={stats['buffs']} d={stats['dots']} e={stats['evades']}"
    if st_label == "PASS":
        print(f"✅ PASS {json_path.name} ({elapsed:.1f}s) [{stat_str}]")
    else:
        brief = "; ".join(failures[:3])
        if len(failures) > 3:
            brief += f" (+{len(failures) - 3} more)"
        print(f"❌ FAIL {json_path.name} ({elapsed:.1f}s) [{stat_str}] -> {brief}")
    return st_label, failures, elapsed


def print_batches(status: dict):
    total_sc = 0
    total_pass = 0
    for b_idx in range(1, get_num_batches() + 1):
        bots = get_batch_bots(b_idx)
        b_total = 0
        b_pass = 0
        b_fail = 0
        names = []
        for entry in bots:
            scs = scenarios_for_bot(entry)
            p_cnt = sum(1 for s in scs if should_skip_passed(s, status))
            f_cnt = sum(
                1
                for s in scs
                if status.get("scenarios", {}).get(s.name, {}).get("status") in ("FAIL", "TIMEOUT")
            )
            b_total += len(scs)
            b_pass += p_cnt
            b_fail += f_cnt
            names.append(f"{entry[0]}({p_cnt}/{len(scs)})")
        total_sc += b_total
        total_pass += b_pass
        print(f"Batch {b_idx} [{b_pass}/{b_total} pass, {b_fail} fail]: " + ", ".join(names))
    print(f"Total: {len(BOT_REGISTRY)} bots, {total_sc} scenarios ({total_pass} passed)")


def main():
    parser = argparse.ArgumentParser(description="Headless Win64 TFTF skill autotest runner")
    parser.add_argument("scenarios", nargs="*", help="Explicit scenario JSON paths")
    parser.add_argument("--batch", type=int, help=f"Run batch 1..{get_num_batches()} of migrated bots")
    parser.add_argument("--bots", type=str, help="Comma-separated bot keys (e.g. arcee,barricade)")
    parser.add_argument("--canary", action="store_true", help="Run canary_*.json scenarios")
    parser.add_argument("--skip-passed", action="store_true", help="Skip scenarios already PASS with matching SHA")
    parser.add_argument("--only-failed", action="store_true", help="Only re-run scenarios previously FAIL/TIMEOUT")
    parser.add_argument("--strict-logs", action="store_true", help="Enable legacy reverse-eng must_log_substrings checks")
    parser.add_argument("--no-log-substrings", action="store_true", help="Deprecated alias (already default)")
    parser.add_argument("--list-batches", action="store_true", help="List all 5 batches and current status")
    parser.add_argument("--status", action="store_true", help="Show ledger summary and current failures")
    parser.add_argument("--gui", action="store_true", help="Launch first scenario in GUI mode")
    args = parser.parse_args()

    status = load_status()

    if args.list_batches or args.status:
        print_batches(status)
        if args.status:
            fails = [
                (k, v)
                for k, v in sorted(status.get("scenarios", {}).items())
                if v.get("status") in ("FAIL", "TIMEOUT")
            ]
            if fails:
                print(f"\nCurrent failures ({len(fails)}):")
                for k, v in fails:
                    brief = "; ".join(v.get("failures", [])[:2])
                    print(f"  - {k}: {brief}")
        sys.exit(0)

    targets = []
    if args.batch is not None:
        if args.batch < 1 or args.batch > get_num_batches():
            print(f"Invalid --batch {args.batch}; valid range 1..{get_num_batches()}")
            sys.exit(2)
        for entry in get_batch_bots(args.batch):
            targets.extend(scenarios_for_bot(entry))

    if args.bots:
        for raw_k in args.bots.split(","):
            k = raw_k.strip().lower()
            if not k:
                continue
            if k not in BOT_BY_KEY:
                print(f"Unknown bot key: {k}. Run --list-batches to inspect valid keys.")
                sys.exit(2)
            targets.extend(scenarios_for_bot(BOT_BY_KEY[k]))

    if args.canary:
        targets.extend(sorted(SCENARIOS_DIR.glob("canary_*.json")))

    for p in args.scenarios:
        path = Path(p)
        if not path.exists() and (SCENARIOS_DIR / p).exists():
            path = SCENARIOS_DIR / p
        targets.append(path)

    # Deduplicate preserving order
    seen = set()
    uniq_targets = []
    for t in targets:
        rt = t.resolve()
        if rt not in seen:
            seen.add(rt)
            uniq_targets.append(t)

    if not uniq_targets:
        parser.print_help()
        sys.exit(2)

    if not TFTF_EXE.exists():
        print(f"ERROR: Win64 binary not found: {TFTF_EXE}")
        sys.exit(1)

    # Auto-invalidate stale AppData/tftf/Server cache when tftf_server.zip changes
    if WIN64_SERVER_ZIP.exists():
        cur_zip_sha = sha256_file(WIN64_SERVER_ZIP)
        old_zip_sha = SERVER_SHA_MARK.read_text(encoding="utf-8").strip() if SERVER_SHA_MARK.exists() else ""
        if cur_zip_sha != old_zip_sha:
            if APPDATA_SERVER_DIR.exists():
                import shutil
                shutil.rmtree(APPDATA_SERVER_DIR, ignore_errors=True)
            SERVER_SHA_MARK.parent.mkdir(parents=True, exist_ok=True)
            SERVER_SHA_MARK.write_text(cur_zip_sha, encoding="utf-8")
            print(f"🔄 Refreshed AppData Server cache (zip sha={cur_zip_sha})")

    # Sync latest Go Win64 server binary & live skill tables so edits take effect immediately
    import shutil
    go_win_src = UPSTREAM_ROOT / "build" / "go_server" / "win-amd64" / "tftf_server.exe"
    go_win_dst = WIN64_DIR / "tftf_server.exe"
    if go_win_src.exists() and sha256_file(go_win_src) != sha256_file(go_win_dst):
        shutil.copy2(go_win_src, go_win_dst)
        print(f"🔄 Synced tftf_server.exe into {WIN64_DIR}")
    appdata_data_dir = APPDATA_SERVER_DIR / "data"
    if appdata_data_dir.exists():
        for fname in ("stat_modifiers.json", "stat_mod_appears.json"):
            src = UPSTREAM_ROOT / "Server" / "data" / fname
            dst = appdata_data_dir / fname
            if src.exists() and sha256_file(src) != sha256_file(dst):
                shutil.copy2(src, dst)
                print(f"🔄 Synced live {fname} into AppData Server cache")

    passed = 0
    failed = 0
    skipped = 0
    timeouts = 0
    consecutive_timeouts = 0
    fail_records = []
    t_all = time.time()

    for idx, sc_path in enumerate(uniq_targets, 1):
        if args.skip_passed and should_skip_passed(sc_path, status):
            skipped += 1
            continue
        if args.only_failed:
            prev_st = status.get("scenarios", {}).get(sc_path.name, {}).get("status")
            if prev_st not in ("FAIL", "TIMEOUT"):
                skipped += 1
                continue
        st, failures, _ = run_one(
            sc_path,
            status,
            gui=args.gui,
            check_log_substrings=bool(args.strict_logs and not args.no_log_substrings),
        )
        if st == "PASS":
            passed += 1
            consecutive_timeouts = 0
        elif st == "TIMEOUT":
            timeouts += 1
            consecutive_timeouts += 1
            fail_records.append({"scenario": sc_path.name, "status": st, "failures": failures})
            if consecutive_timeouts >= 3:
                print("🛑 Circuit breaker triggered: 3 consecutive TIMEOUTs, aborting batch!")
                break
        elif st == "FAIL":
            failed += 1
            consecutive_timeouts = 0
            fail_records.append({"scenario": sc_path.name, "status": st, "failures": failures})

    total_s = time.time() - t_all
    print(
        f"\n=== SUMMARY ({total_s:.1f}s) | PASS={passed} FAIL={failed} TIMEOUT={timeouts} SKIP={skipped} / TOTAL={len(uniq_targets)} ==="
    )
    if fail_records:
        FAIL_REPORT_PATH.write_text(json.dumps(fail_records, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"Failure report saved: {FAIL_REPORT_PATH}")
    sys.exit(0 if (failed == 0 and timeouts == 0) else 1)


if __name__ == "__main__":
    main()

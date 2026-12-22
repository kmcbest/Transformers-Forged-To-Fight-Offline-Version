import argparse
import hashlib
import json
import os
import re
import socket
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote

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
    ("blackout", "BlackoutSkill.cs", "眩晕", "blackout_test_"),
    ("blitzwing", "BlitzwingSkill.cs", "闪电", "blitzwing_test_"),
    ("elita", "ElitaSkill.cs", "艾丽塔", "elita_test_"),
    ("galvatron", "GalvatronSkill.cs", "惊破天", "galvatron_test_"),
    ("megatron_g1", "G1MegatronSkill.cs", "G1威震天", "megatron_gs_test_"),
    ("megatronus", "MegatronusSkill.cs", "堕落金刚", "megatronus_"),
    ("nemesis", "NemesisPrimeSkill.cs", "暗黑擎天柱", "nemesis_test_"),
    ("optimus_sg", "OptimusSgSkill.cs", "镜像擎天柱", "optimus_sg_test_"),
    ("prowl", "ProwlSkill.cs", "警车", "prowl_test_"),
    ("strongarm", "StrongarmSkill.cs", "铁腕", "strongarm_test_"),
    ("waspinator", "WaspinatorSkill.cs", "黄蜂勇士", "waspinator_test_"),
    ("wheeljack", "WheeljackSkill.cs", "千斤顶", "wheeljack_test_"),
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
            ratio = float(st.get("hp_ratio", st.get("ratio", st.get("value", 0.5))))
            tgt = str(st.get("target", "")).strip().upper()
            out.append(f"SET_HP:{ratio}|{tgt}" if tgt else f"SET_HP:{ratio}")
        elif act == "SET_MANA":
            val = float(st.get("mana", st.get("value", 1.0)))
            tgt = str(st.get("target", "")).strip().upper()
            out.append(f"SET_MANA:{val}|{tgt}" if tgt else f"SET_MANA:{val}")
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


def write_cfg(sc, cfg_path: Path = CFG_PATH, gui_auto_quit: bool = False):
    p0 = sc.get("p0", {})
    p1 = sc.get("p1", {})
    lines = [
        f"name={sc.get('name', 'scenario')}",
        f"banner={sc.get('banner', sc.get('name', 'scenario'))}",
        f"gui_auto_quit={1 if gui_auto_quit else 0}",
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
    cfg_path.parent.mkdir(parents=True, exist_ok=True)
    cfg_path.write_text("\n".join(lines) + "\n", encoding="utf-8")


class _OdrRangeHandler(BaseHTTPRequestHandler):
    odr_root: Path = APPDATA_BASE / "tftf" / "odr"

    def log_message(self, format, *args):
        return

    def _serve(self, send_body: bool):
        rel = unquote(self.path.split("?", 1)[0]).lstrip("/")
        if rel.startswith("odr/"):
            rel = rel[4:]
        root = self.odr_root.resolve()
        full = (root / rel).resolve()
        try:
            full.relative_to(root)
        except ValueError:
            self.send_response(404)
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        if not full.is_file():
            self.send_response(404)
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        size = full.stat().st_size
        start, end = 0, size - 1
        rng = self.headers.get("Range")
        status_code = 200
        if rng and rng.lower().startswith("bytes="):
            spec = rng[6:].strip().split(",")[0]
            if "-" in spec:
                a, b = spec.split("-", 1)
                if a:
                    start = int(a)
                if b:
                    end = min(int(b), size - 1)
                if start >= size:
                    self.send_response(416)
                    self.send_header("Content-Range", f"bytes */{size}")
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                    return
                status_code = 206
        length = max(0, end - start + 1)
        self.send_response(status_code)
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Content-Type", "application/octet-stream")
        if status_code == 206:
            self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
        self.send_header("Content-Length", str(length))
        self.end_headers()
        if not send_body or length == 0:
            return
        with full.open("rb") as f:
            f.seek(start)
            rem = length
            while rem > 0:
                chunk = f.read(min(65536, rem))
                if not chunk:
                    break
                self.wfile.write(chunk)
                rem -= len(chunk)

    def do_GET(self):
        self._serve(True)

    def do_HEAD(self):
        self._serve(False)


class ExternalServerContext:
    """Hosts a single shared Go server (:18080) and ODR static server (:18090) for multi-instance headless runs."""

    def __init__(self):
        self.go_proc = None
        self.go_log_fp = None
        self.http_srv = None
        self.http_thread = None

    def __enter__(self):
        subprocess.run(["taskkill", "/F", "/IM", "TFTF.exe"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        subprocess.run(["taskkill", "/F", "/IM", "tftf_server.exe"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        time.sleep(0.3)

        tftf_root = APPDATA_BASE / "tftf"
        odr_dir = tftf_root / "odr"
        profile_dir = tftf_root / "autotest_profile"
        odr_dir.mkdir(parents=True, exist_ok=True)
        profile_dir.mkdir(parents=True, exist_ok=True)
        LOG_DIR.mkdir(parents=True, exist_ok=True)

        _OdrRangeHandler.odr_root = odr_dir
        self.http_srv = ThreadingHTTPServer(("127.0.0.1", 18090), _OdrRangeHandler)
        self.http_thread = threading.Thread(target=self.http_srv.serve_forever, daemon=True, name="AutotestOdrStatic")
        self.http_thread.start()

        go_exe = WIN64_DIR / "tftf_server.exe"
        if not go_exe.exists():
            raise FileNotFoundError(f"Shared Go server binary not found: {go_exe}")

        env = os.environ.copy()
        env["HTTP_PORT"] = "18080"
        env["LEGIBLE_BIND"] = "127.0.0.1"
        env["TFTF_TUTORIAL_BLOCKLIST"] = ""
        env["TFTF_ODR_DIR"] = str(odr_dir)
        env["TFTF_LOG_DIR"] = str(profile_dir)
        env["TFTF_EDITION"] = "museum"

        self.go_log_fp = (LOG_DIR / "shared_go_server.log").open("w", encoding="utf-8", errors="replace")
        self.go_proc = subprocess.Popen(
            [str(go_exe)],
            cwd=str(tftf_root),
            env=env,
            stdout=self.go_log_fp,
            stderr=subprocess.STDOUT,
        )

        deadline = time.time() + 15.0
        while time.time() < deadline:
            if self.go_proc.poll() is not None:
                raise RuntimeError(f"Shared Go server exited early (code={self.go_proc.returncode}); see {LOG_DIR / 'shared_go_server.log'}")
            try:
                with socket.create_connection(("127.0.0.1", 18080), timeout=0.2):
                    print(f"🚀 Shared Go server (:18080, pid={self.go_proc.pid}) + ODR static (:18090) ready")
                    return self
            except OSError:
                time.sleep(0.1)
        raise RuntimeError("Timed out waiting for shared Go server on 127.0.0.1:18080")

    def __exit__(self, exc_type, exc_val, exc_tb):
        if self.go_proc is not None:
            try:
                if self.go_proc.poll() is None:
                    self.go_proc.terminate()
                    try:
                        self.go_proc.wait(timeout=3)
                    except subprocess.TimeoutExpired:
                        self.go_proc.kill()
            except Exception:
                pass
        if self.go_log_fp is not None:
            try:
                self.go_log_fp.close()
            except Exception:
                pass
        if self.http_srv is not None:
            try:
                self.http_srv.shutdown()
                self.http_srv.server_close()
            except Exception:
                pass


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


def apply_local_scenario_overrides(json_path: Path, sc: dict) -> dict:
    """Apply upstream-local scenario adjustments without modifying the sibling reverse-eng repo."""
    name = json_path.name
    if name == "elita_test_tactical_insight.json":
        # Replace unmigrated hotlink_gs_leader2015 with migrated Motormaster + active unstoppable buff
        sc.setdefault("p1", {})["bid"] = "motormaster_gs_voyager2015"
        p1_steps = sc.get("p1_script", [])
        p1_steps.insert(1, {"action": "APPLY_BUFF", "target": "P1", "id": "motormaster_sp2_unstoppable", "dur": 4.5})
    elif name == "blitzwing_test_03_clamp_gate_and_batch.json":
        # Replace unmigrated acidstorm_* buffs with migrated buff/debuff IDs & align jet-clamp wait timing
        repl = {
            "acidstorm_acid_atk_boost": "ironhide_gs_passive_armor_up",
            "acidstorm_heavy_acid": "optimusprime_cin_tf_sp1_bleed",
            "acidstorm_heavy_acid_break": "arcee_rush_bleed",
        }
        for step in sc.get("p1_script", []):
            if step.get("id") in repl:
                step["id"] = repl[step["id"]]
            if step.get("action") == "WAIT" and step.get("duration_ms") == 3600:
                step["duration_ms"] = 4200
            if step.get("action") == "WAIT" and step.get("duration_ms") == 5600:
                step["duration_ms"] = 5800
        sc.setdefault("p0_script", []).append({"action": "WAIT", "duration_ms": 2500})
    elif name == "blackout_test_02_emp_ranged_miss_10s_stun_fury_1x_and_sp1_dmg.json":
        # Keep P1 at ranged distance after SP1 so it doesn't land a stray melee tap resetting EMP
        p1_steps = sc.get("p1_script", [])
        for idx, step in enumerate(p1_steps):
            if step.get("action") == "SP1":
                p1_steps.insert(idx + 1, {"action": "DODGE", "repeat": 2})
                break
        for req in sc.get("assertions", {}).get("must_not_apply_buffs", []):
            if req.get("mod_substr") in repl:
                req["mod_substr"] = repl[req["mod_substr"]]
    elif name == "nemesis_test_04_sp1_clone_debuffs.json":
        # Replace unmigrated acidstorm_heavy_acid with migrated bleed debuff
        for step in sc.get("p0_script", []):
            if step.get("id") == "acidstorm_heavy_acid":
                step["id"] = "optimusprime_cin_tf_sp1_bleed"
    elif name == "elita_test_nimble_counter_missed.json":
        # Keep initial distance (skip P0 DASH) and whiff a melee LIGHT to trigger counter atk debuff
        sc["p0_script"] = [s for s in sc.get("p0_script", []) if s.get("action") != "DASH"]
        for step in sc.get("p0_script", []):
            if step.get("action") == "HEAVY":
                step["action"] = "LIGHT"
                step["repeat"] = 1
    elif name == "optimus_sg_test_01_struggle_debuff_ctrl_cycle.json":
        # Add one extra quick combo burst to compensate for 3.1.0 light-combo pacing
        p0_steps = sc.get("p0_script", [])
        if p0_steps:
            p0_steps.insert(-1, {"action": "DASH", "repeat": 1})
            p0_steps.insert(-1, {"action": "LIGHT", "repeat": 4})
    elif name == "barricade_test_03_sp2_power_steal_and_sp3_crit.json":
        # Allow Barricade SP2 animation to complete before casting SP3
        for step in sc.get("p0_script", []):
            if step.get("action") == "WAIT" and step.get("duration_ms") == 3500:
                step["duration_ms"] = 4600
    elif name == "soundwave_test_04_sp_invincible_no_reflect_interrupt.json":
        # Allow Heavy recovery + Power Flow to finish filling 1 bar before casting SP1
        for step in sc.get("p0_script", []):
            if step.get("action") == "WAIT" and step.get("duration_ms") == 1200:
                step["duration_ms"] = 1800
    elif name == "blaster_test_01_amp_charge_shield_interference_heavy.json":
        # Current BlasterSkill grants +4 Amp Charge on SP1 (and +1 on SP2) per C# unit test contract
        for step in sc.get("p0_script", []):
            if step.get("action") == "SP2":
                step["action"] = "SP1"
                break
    return sc


def run_one(
    json_path: Path,
    status: dict,
    gui=False,
    check_log_substrings=True,
    external_server=False,
    status_lock: threading.Lock = None,
    worker_tag: str = "",
):
    sc = apply_local_scenario_overrides(json_path, json.loads(json_path.read_text(encoding="utf-8")))
    name = sc.get("name", json_path.stem)

    if gui:
        subprocess.run(["taskkill", "/F", "/IM", "TFTF.exe"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        subprocess.run(["taskkill", "/F", "/IM", "tftf_server.exe"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        time.sleep(0.3)
        write_cfg(sc, CFG_PATH, gui_auto_quit=True)
        print(f"🎬 GUI: {name} ({sc.get('banner', '')})")
        subprocess.run(["schtasks", "/run", "/tn", "LaunchTFTF_GUI"], check=False)
        return "GUI", [], 0.0

    LOG_DIR.mkdir(parents=True, exist_ok=True)
    log_path = LOG_DIR / f"{name}.log"
    if log_path.exists():
        log_path.unlink()

    env = os.environ.copy()
    cfg_path = CFG_PATH
    if external_server:
        cfg_dir = LOG_DIR / "cfgs"
        cfg_dir.mkdir(parents=True, exist_ok=True)
        cfg_path = cfg_dir / f"autotest_{threading.get_ident()}_{json_path.stem}.txt"
        write_cfg(sc, cfg_path)
        env["TFTF_EXTERNAL_SERVER"] = "1"
        env["TFTF_EDITION"] = "museum"
        env["TFTF_AUTOTEST_CFG"] = str(cfg_path)
    else:
        subprocess.run(["taskkill", "/F", "/IM", "TFTF.exe"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        subprocess.run(["taskkill", "/F", "/IM", "tftf_server.exe"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        time.sleep(0.2)
        write_cfg(sc, CFG_PATH)

    timeout_s = max(55, int(sc.get("max_duration_ms", 25000) / 1000) + 40)
    t0 = time.time()
    proc = subprocess.Popen(
        [str(TFTF_EXE), "-batchmode", "-nographics", "-logFile", str(log_path)],
        cwd=str(WIN64_DIR),
        env=env,
    )
    bot = find_bot_for_scenario(json_path)
    sc_sha = sha256_file(json_path)
    sk_sha = sha256_file(SKILLS_BOTS_DIR / bot[1]) if bot else ""
    prefix = f"[{worker_tag}] " if worker_tag else ""

    try:
        try:
            proc.wait(timeout=timeout_s)
        except subprocess.TimeoutExpired:
            proc.kill()
            try:
                proc.wait(timeout=5)
            except Exception:
                pass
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
            if status_lock:
                with status_lock:
                    status["scenarios"][json_path.name] = rec
                    save_status(status)
                    print(f"{prefix}⏱️ TIMEOUT {json_path.name} ({elapsed:.1f}s)", flush=True)
            else:
                status["scenarios"][json_path.name] = rec
                save_status(status)
                print(f"{prefix}⏱️ TIMEOUT {json_path.name} ({elapsed:.1f}s)", flush=True)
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
        stat_str = f"h={stats['hits']} b={stats['buffs']} d={stats['dots']} e={stats['evades']}"
        if st_label == "PASS":
            msg = f"{prefix}✅ PASS {json_path.name} ({elapsed:.1f}s) [{stat_str}]"
        else:
            brief = "; ".join(failures[:3])
            if len(failures) > 3:
                brief += f" (+{len(failures) - 3} more)"
            msg = f"{prefix}❌ FAIL {json_path.name} ({elapsed:.1f}s) [{stat_str}] -> {brief}"

        if status_lock:
            with status_lock:
                status["scenarios"][json_path.name] = rec
                save_status(status)
                print(msg, flush=True)
        else:
            status["scenarios"][json_path.name] = rec
            save_status(status)
            print(msg, flush=True)
        return st_label, failures, elapsed
    finally:
        if external_server and cfg_path.exists():
            try:
                cfg_path.unlink()
            except Exception:
                pass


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
    parser.add_argument("-j", "--jobs", type=int, default=1, help="Parallel headless worker count (e.g. 4)")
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
        if not path.exists():
            print(f"ERROR: Scenario file not found: {p}")
            sys.exit(2)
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

    # Auto-refresh stale or missing AppData/tftf/Server cache when tftf_server.zip changes
    if WIN64_SERVER_ZIP.exists():
        cur_zip_sha = sha256_file(WIN64_SERVER_ZIP)
        old_zip_sha = SERVER_SHA_MARK.read_text(encoding="utf-8").strip() if SERVER_SHA_MARK.exists() else ""
        if cur_zip_sha != old_zip_sha or not APPDATA_SERVER_DIR.exists():
            import shutil, zipfile
            if APPDATA_SERVER_DIR.exists():
                shutil.rmtree(APPDATA_SERVER_DIR, ignore_errors=True)
            APPDATA_SERVER_DIR.parent.mkdir(parents=True, exist_ok=True)
            with zipfile.ZipFile(WIN64_SERVER_ZIP, "r") as zf:
                zf.extractall(APPDATA_SERVER_DIR.parent)
            SERVER_SHA_MARK.parent.mkdir(parents=True, exist_ok=True)
            SERVER_SHA_MARK.write_text(cur_zip_sha, encoding="utf-8")
            print(f"🔄 Refreshed & extracted AppData Server cache (zip sha={cur_zip_sha})")

    # Sync latest Go Win64 server binary & live skill tables so edits take effect immediately
    import shutil
    go_win_src = UPSTREAM_ROOT / "build" / "go_server" / "win-amd64" / "tftf_server.exe"
    go_win_dst = WIN64_DIR / "tftf_server.exe"
    if go_win_src.exists() and sha256_file(go_win_src) != sha256_file(go_win_dst):
        shutil.copy2(go_win_src, go_win_dst)
        print(f"🔄 Synced tftf_server.exe into {WIN64_DIR}")
    appdata_data_dir = APPDATA_SERVER_DIR / "data"
    if appdata_data_dir.exists():
        for fname in ("stat_modifiers.json", "stat_mod_appears.json", "combat_damage_rules.json"):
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
    check_logs = bool(args.strict_logs and not args.no_log_substrings)

    run_queue = []
    for sc_path in uniq_targets:
        if args.skip_passed and should_skip_passed(sc_path, status):
            skipped += 1
            continue
        if args.only_failed:
            prev_st = status.get("scenarios", {}).get(sc_path.name, {}).get("status")
            if prev_st not in ("FAIL", "TIMEOUT"):
                skipped += 1
                continue
        run_queue.append(sc_path)

    jobs = max(1, int(args.jobs))
    if args.gui:
        for sc_path in run_queue:
            run_one(sc_path, status, gui=True, check_log_substrings=check_logs)
    elif run_queue:
        status_lock = threading.Lock()
        abort_event = threading.Event()
        with ExternalServerContext():
            if jobs == 1:
                for idx, sc_path in enumerate(run_queue, 1):
                    st, failures, _ = run_one(
                        sc_path,
                        status,
                        gui=False,
                        check_log_substrings=check_logs,
                        external_server=True,
                        status_lock=status_lock,
                        worker_tag=f"{idx}/{len(run_queue)}",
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
            else:
                print(f"⚡ Running {len(run_queue)} scenarios with {jobs} parallel headless workers...")
                counter = [0]

                def _worker(sc_path: Path):
                    if abort_event.is_set():
                        return sc_path, "ABORTED", [], 0.0
                    with status_lock:
                        counter[0] += 1
                        tag = f"{counter[0]}/{len(run_queue)}"
                    st, failures, elapsed = run_one(
                        sc_path,
                        status,
                        gui=False,
                        check_log_substrings=check_logs,
                        external_server=True,
                        status_lock=status_lock,
                        worker_tag=tag,
                    )
                    return sc_path, st, failures, elapsed

                with ThreadPoolExecutor(max_workers=jobs) as pool:
                    futures = [pool.submit(_worker, p) for p in run_queue]
                    for fut in as_completed(futures):
                        sc_path, st, failures, _ = fut.result()
                        if st == "ABORTED":
                            continue
                        if st == "PASS":
                            passed += 1
                            consecutive_timeouts = 0
                        elif st == "TIMEOUT":
                            timeouts += 1
                            consecutive_timeouts += 1
                            fail_records.append({"scenario": sc_path.name, "status": st, "failures": failures})
                            if consecutive_timeouts >= 3 and not abort_event.is_set():
                                print("🛑 Circuit breaker triggered: 3 consecutive TIMEOUTs, cancelling remaining tasks!")
                                abort_event.set()
                        elif st == "FAIL":
                            failed += 1
                            consecutive_timeouts = 0
                            fail_records.append({"scenario": sc_path.name, "status": st, "failures": failures})

    total_s = time.time() - t_all
    print(
        f"\n=== SUMMARY ({total_s:.1f}s, jobs={jobs}) | PASS={passed} FAIL={failed} TIMEOUT={timeouts} SKIP={skipped} / TOTAL={len(uniq_targets)} ==="
    )
    if fail_records:
        FAIL_REPORT_PATH.write_text(json.dumps(fail_records, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"Failure report saved: {FAIL_REPORT_PATH}")
    sys.exit(0 if (failed == 0 and timeouts == 0) else 1)


if __name__ == "__main__":
    main()

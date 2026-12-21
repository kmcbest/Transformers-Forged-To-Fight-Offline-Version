import json
import sys
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

sys.path.insert(0, str(Path(r"e:\Agent\TFTF-upstream\tools")))
import run_pc_autotest as rpa

SCENARIOS = [
    Path(r"e:\Agent\TFTF-upstream\tools\solus\solus_test_01_eternal_night_anticrit_vs_megatronus.json"),
    Path(r"e:\Agent\TFTF-upstream\tools\solus\solus_test_02_shields_flowing_legacy_heavy_pierce_and_darkburn.json"),
    Path(r"e:\Agent\TFTF-upstream\tools\solus\solus_test_03_forbidden_sp3_lock_and_nightingale_execute.json"),
    Path(r"e:\Agent\TFTF-upstream\tools\solus\solus_test_04_specials_shock_purify_and_sig_dot_heal.json"),
    Path(r"e:\Agent\TFTF-upstream\tools\solus\solus_test_05_heavy_ranged_pierce.json"),
]

for idx, sc_path in enumerate(SCENARIOS, 1):
    log_path = Path(rf"C:\tftf_nvme_cache\pc_autotest_logs\gui_solus_{idx}.log")
    print(f"\n==================== [{idx}/4] {sc_path.name} ====================")
    if not log_path.is_file():
        print(f"MISSING LOG: {log_path}")
        continue
    text = log_path.read_text(encoding="utf-8", errors="replace")
    sc = json.loads(sc_path.read_text(encoding="utf-8"))
    failures, stats = rpa.check_assertions(sc, text, check_log_substrings=True)
    print(f"STATUS: {'PASS' if not failures else 'FAIL'} | stats={stats}")
    for f in failures:
        print(f"  FAIL: {f}")
    print("--- Key lines ([SOLUS] / [AUTOTEST] / [SKILL] HIT / [RUNE_FX] / bundle) ---")
    for ln in text.splitlines():
        if any(k in ln for k in ("[SOLUS]", "[RUNE_FX]", "[AUTOTEST] step", "[AUTOTEST] done", "[AUTOTEST] finish", "[SKILL] HIT", "[SKILL] BUFF")):
            print(" ", ln[:200])

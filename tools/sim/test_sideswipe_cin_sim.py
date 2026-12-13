#!/usr/bin/env python3
"""
电影横炮 (sideswipe_cin_rotf) 全套技能自动化门禁测试 (基于 sim_skills.dll)
==========================================================================
"""
import sys
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

SIM_DIR = Path(__file__).resolve().parent
REPO_ROOT = SIM_DIR.parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))
if str(SIM_DIR) not in sys.path:
    sys.path.insert(0, str(SIM_DIR))

from sim_server import g_engine


FAILS = 0


def check(cond: bool, msg: str):
    global FAILS
    if cond:
        print(f"  ✅ [PASS] {msg}")
    else:
        FAILS += 1
        print(f"  ❌ [FAIL] {msg}")


def get_buff_ids(pidx: int):
    st = g_engine.get_state()
    return [b["id"] for b in st[f"p{pidx}"]["buffs"]]


def get_buff_stacks(pidx: int, mod_id: str) -> int:
    st = g_engine.get_state()
    for b in st[f"p{pidx}"]["buffs"]:
        if b["id"] == mod_id:
            return int(b["stacks"])
    return 0


def reset_fight(p0="sideswipe_cin_rotf", p1="sharkticon_gs_brawler"):
    g_engine.set_authentic_mode(1)
    g_engine.init(p0, p1, 36098.0, 200000.0, 3488.0, 2500.0)
    g_engine.tick(100)
    g_engine.pop_floaters()
    g_engine.pop_logs()


def main():
    print("===========================================================================")
    print("🤖 电影横炮 (Sideswipe ROTF) 全套技能自动化门禁测试")
    print("===========================================================================")

    # --- TEST 1: 觉醒技“我真酷”避开敌方特技 +140%暴伤 & 100%规避克制(8s可刷新, SP暂停并在结束后消耗) & L4/M2必暴 ---
    print("\n--- [TEST 1] 觉醒技“我真酷”(+140%暴伤 & 100%规避克制 8s, SP冻结消耗) 与 L4/M2 必暴 ---")
    reset_fight()
    # 躲过普攻不触发
    g_engine.dodge(0, 0)
    g_engine.fire_attack_ended(1, 2, 0, 0x0202, 0.0)
    g_engine.tick(100)
    check(get_buff_stacks(0, "sideswipe_cin_sig_cool") == 0, "躲过普攻不触发觉醒技“我真酷”")

    # 站桩未闪避时敌方远距离空放 SP1 (仅 Missed=0x0002, 无 Avoided 且超出 850ms 窗) 绝不触发
    g_engine.tick(1000)
    g_engine.fire_attack_ended(1, 16, 0, 0x0002, 0.0)
    g_engine.tick(100)
    check(get_buff_stacks(0, "sideswipe_cin_sig_cool") == 0, "站桩让敌方空放 SP1 绝不触发觉醒技“我真酷”")

    # 躲过敌方 SP1 第 1 段 -> 自身 +140% 暴伤 & 对手侧红图标 100% 规避克制 (8s)
    g_engine.dodge(0, 0)
    g_engine.fire_attack_ended(1, 16, 0, 0x0202, 0.0)
    g_engine.tick(100)
    check(get_buff_stacks(0, "sideswipe_cin_sig_cool") == 1, "避开敌方 SP1 首段即触发 1 层 sideswipe_cin_sig_cool")
    check("sideswipe_cin_sig_anti_evade" in get_buff_ids(1), "同时在对手侧挂载红色 100% 规避克制图标 (sideswipe_cin_sig_anti_evade)")

    # 4 秒后再次避开敌方 SP2 -> 不可叠加但刷新 8 秒
    g_engine.tick(4000)
    g_engine.dodge(0, 1)
    g_engine.fire_attack_ended(1, 32, 0, 0x0202, 0.0)
    g_engine.tick(100)
    check(get_buff_stacks(0, "sideswipe_cin_sig_cool") == 1, "再次避开特技不叠加层数 (actual=1)")
    g_engine.tick(5000)
    check(get_buff_stacks(0, "sideswipe_cin_sig_cool") == 1, "刷新后经过 5s 仍处于 8s 有效期内")

    # 在招牌激活下以 M2 打中：3488 * 0.40 * (1.50 + 1.40) = 4046.08 (L4/M2 不再有额外 +75% 暴伤)
    dmg_m2 = g_engine.attack(0, 2, 1, 1, 0)
    check(3900 <= dmg_m2 <= 4200, f"招牌(+140%) + M2必暴打出 ~2.90x 伤害 (dmg={dmg_m2})")

    # 8s 内发动 SP1 -> 暂停倒计时，延续至 SP1 结束后消耗
    g_engine.set_mana(0, 1.0)
    g_engine.exec_special(0, 1)
    check(get_buff_stacks(0, "sideswipe_cin_sig_cool") == 0, "8秒内发动 SP1 结束后消耗 sideswipe_cin_sig_cool")
    check("sideswipe_cin_sig_anti_evade" not in get_buff_ids(1), "SP1 结束后同步消耗对手侧 sideswipe_cin_sig_anti_evade")

    # 单独测 L4 (无招牌无流血): 3488 * 0.20 * 1.50 = 1046.4
    reset_fight()
    dmg_l4 = g_engine.attack(0, 1, 3, 1, 0)
    check(1000 <= dmg_l4 <= 1100, f"L4 必定暴击按基础 1.50x 结算 (dmg={dmg_l4})")

    # --- TEST 2: 前冲 / 重击远程 35% 穿透 + 100% 规避 ---
    print("\n--- [TEST 2] 前冲/重击远程穿透与 100% 规避门禁 ---")
    reset_fight()
    evaded_or_pierced = 0
    evade_callouts = 0
    for _ in range(60):
        g_engine.dash(0)
        g_engine.pop_floaters()
        d = g_engine.attack(1, 8, 0, 1, 0)
        if d == 0:
            evaded_or_pierced += 1
        fls = g_engine.pop_floaters()
        if any(f.get("text", "") == "规避" for f in fls):
            evade_callouts += 1
        g_engine.tick(400)
    check(evaded_or_pierced == 60, f"前冲期间 60 次远程打击 100% 免疫 (35%穿透/65%规避, count={evaded_or_pierced}/60)")
    check(10 <= evade_callouts <= 55, f"前冲期间部分穿透、未穿透触发绿字“规避” (callout={evade_callouts}/60)")

    # --- TEST 3: 近战暴击流血 + 流血目标联动 (+75%暴伤黄图标 & 对手侧 -75%规避克制红图标乘法) ---
    print("\n--- [TEST 3] 近战暴击流血与流血联动(+75%暴伤 / -75%乘法规避克制) ---")
    reset_fight(p0="sideswipe_cin_rotf", p1="bumblebee_dotm_deluxe2011")
    for _ in range(40):
        g_engine.attack(0, 2, 1, 1, 0)  # M2 必暴
        if "sideswipe_cin_crit_bleed" in get_buff_ids(1):
            break
    g_engine.tick(100)
    check("sideswipe_cin_crit_bleed" in get_buff_ids(1), "近战暴击成功施加 sideswipe_cin_crit_bleed")
    check("sideswipe_cin_bleed_crit_dmg" in get_buff_ids(0), "对手流血时激活自身黄色 +75% 暴击伤害")
    check("sideswipe_cin_anti_evade_passive" in get_buff_ids(1), "对手流血时激活对手侧红色 -75% 规避克制图标")
    g_engine.tick(4500)
    check("sideswipe_cin_crit_bleed" not in get_buff_ids(1), "4秒后流血自然结束")
    check("sideswipe_cin_bleed_crit_dmg" not in get_buff_ids(0), "对手流血结束后立即移除自身 +75% 暴击伤害图标")
    check("sideswipe_cin_anti_evade_passive" not in get_buff_ids(1), "对手流血结束后立即移除对手侧规避克制图标")

    # --- TEST 4: SP1/SP2/SP3 流血与觉醒 100% 规避克制 ---
    print("\n--- [TEST 4] SP1 末击必暴流血 / SP3 过程击+末击史诗流血 / 觉醒 100% 克规避 ---")
    reset_fight(p0="sideswipe_cin_rotf", p1="bumblebee_dotm_deluxe2011")
    g_engine.inject_buff(1, "bumblebee_dodge_evade_melee", -1.0, 1)
    # 触发觉醒 100% 规避克制后放 SP1 -> 全程命中带 100% 近战规避的小黄蜂
    g_engine.dodge(0, 0)
    g_engine.fire_attack_ended(1, 16, 0, 0x0202, 0.0)
    g_engine.set_mana(0, 1.0)
    sp1_dmg = g_engine.exec_special(0, 1)
    check(sp1_dmg > 0, f"觉醒 100% 规避克制压制小黄蜂近战规避并命中 SP1 (sp1_dmg={sp1_dmg})")
    check("sideswipe_cin_sp1_bleed" in get_buff_ids(1), "SP1 末击必暴并 100% 施加 2s 110% ATK 流血")

    # SP3 末击必暴 + 10s 史诗级流血 + 联动双图标
    reset_fight()
    g_engine.set_mana(0, 3.0)
    g_engine.exec_special(0, 3)
    check("sideswipe_cin_sp3_bleed" in get_buff_ids(1), "SP3 末击必暴并 100% 施加 10s 史诗级流血")
    check("sideswipe_cin_bleed_crit_dmg" in get_buff_ids(0), "SP3 流血后立即激活 +75% 暴击伤害黄图标")
    check("sideswipe_cin_anti_evade_passive" in get_buff_ids(1), "SP3 流血后立即激活对手侧 -75% 规避克制红图标")

    print("\n===========================================================================")
    if FAILS == 0:
        print("✨ 恭喜！电影横炮 (Sideswipe ROTF) 全部门禁测试 PASSED！")
    else:
        print(f"❌ 有 {FAILS} 项测试失败！")
        sys.exit(1)


if __name__ == "__main__":
    main()

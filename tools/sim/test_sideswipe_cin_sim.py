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
    g_engine.init(p0, p1, 39343.0, 200000.0, 3366.0, 2500.0)
    g_engine.tick(100)
    g_engine.pop_floaters()
    g_engine.pop_logs()


def main():
    print("===========================================================================")
    print("🤖 电影横炮 (Sideswipe ROTF) 全套技能自动化门禁测试")
    print("===========================================================================")

    # --- TEST 1: 觉醒技“我真酷！”避开敌方特技 +300% 暴伤(6s, 不叠可刷新) & L4/M2 +75% 暴伤叠加 ---
    print("\n--- [TEST 1] 觉醒技“我真酷！”(避开特技+300%暴伤6s) 与 L4/M2 终结暴伤(+75%)叠加 ---")
    reset_fight()
    # 躲过普通中攻/远程不应触发觉醒技
    g_engine.dodge(0, 0)
    g_engine.fire_attack_ended(1, 2, 0, 0x0202, 0.0)
    g_engine.tick(100)
    check(get_buff_stacks(0, "sideswipe_cin_sig_cool") == 0, "躲过普攻不触发觉醒技“我真酷！”")

    # 躲过敌方 SP1 第 1 段 -> 获得 1 层 +300% 暴伤 (6s)
    g_engine.dodge(0, 0)
    g_engine.fire_attack_ended(1, 16, 0, 0x0202, 0.0)
    g_engine.tick(100)
    stacks1 = get_buff_stacks(0, "sideswipe_cin_sig_cool")
    check(stacks1 == 1, f"避开敌方 SP1 首段即触发 1 层 sideswipe_cin_sig_cool (actual={stacks1})")

    # 3 秒后再次避开敌方 SP2 -> 不可叠加(仍为 1 层)，但刷新 6 秒倒计时
    g_engine.tick(3000)
    g_engine.dodge(0, 1)
    g_engine.fire_attack_ended(1, 32, 0, 0x0202, 0.0)
    g_engine.tick(100)
    stacks2 = get_buff_stacks(0, "sideswipe_cin_sig_cool")
    check(stacks2 == 1, f"再次避开特技不叠加层数 (actual={stacks2})")
    g_engine.tick(4000)
    check(get_buff_stacks(0, "sideswipe_cin_sig_cool") == 1, "刷新后经过 4s 仍处于 6s 有效期内")

    # 在招牌激活下以 M2 收招打中：1.50 + 3.00(招牌) + 0.75(M2) = 5.25x
    # 3366 * 0.40 * 5.25 = 7068.6
    dmg_m2 = g_engine.attack(0, 2, 1, 1, 0)
    check(6800 <= dmg_m2 <= 7300, f"招牌(+300%) + M2(+75%) 必定暴击打出 ~5.25x 爆发伤害 (dmg={dmg_m2})")

    # 6s 到期后消失
    g_engine.tick(2500)
    check(get_buff_stacks(0, "sideswipe_cin_sig_cool") == 0, "6 秒到期后 sideswipe_cin_sig_cool 自动消失")

    # 单独测 L4 (无招牌无流血): 3366 * 0.20 * (1.50 + 0.75) = 1514.7
    reset_fight()
    dmg_l4 = g_engine.attack(0, 1, 3, 1, 0)
    check(1450 <= dmg_l4 <= 1600, f"L4 终结击无招牌时必定暴击并享受 +75% (2.25x) 暴伤 (dmg={dmg_l4})")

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

    # --- TEST 3: 被动近战暴击流血(45%) 与 对流血目标 +75% 暴击伤害黄图标联动 ---
    print("\n--- [TEST 3] 近战暴击流血与对流血目标 +75% 暴击伤害图标联动 ---")
    reset_fight()
    for _ in range(40):
        g_engine.attack(0, 2, 1, 1, 0)  # M2 必定暴击
        if "sideswipe_cin_crit_bleed" in get_buff_ids(1):
            break
    g_engine.tick(100)
    check("sideswipe_cin_crit_bleed" in get_buff_ids(1), "近战暴击成功施加 sideswipe_cin_crit_bleed")
    check("sideswipe_cin_bleed_crit_dmg" in get_buff_ids(0), "对手流血时激活黄色 +75% 暴击伤害 (sideswipe_cin_bleed_crit_dmg)")
    g_engine.tick(4500)
    check("sideswipe_cin_crit_bleed" not in get_buff_ids(1), "4秒后流血自然结束")
    check("sideswipe_cin_bleed_crit_dmg" not in get_buff_ids(0), "对手流血结束后立即移除 +75% 暴击伤害图标")

    # --- TEST 4: SP1 末击必暴流血+全程克规避, SP2 末击克规避, SP3 末击必暴史诗流血 ---
    print("\n--- [TEST 4] SP1/SP2/SP3 效果与技能期增益回收 ---")
    reset_fight(p0="sideswipe_cin_rotf", p1="bumblebee_dotm_deluxe2011")
    g_engine.inject_buff(1, "bumblebee_dodge_evade_melee", -1.0, 1)
    g_engine.set_mana(0, 1.0)
    sp1_dmg = g_engine.exec_special(0, 1)
    check(sp1_dmg > 0, f"SP1 全程克制规避并命中带近战规避的小黄蜂 (sp1_dmg={sp1_dmg})")
    check("sideswipe_cin_sp1_bleed" in get_buff_ids(1), "SP1 末击必暴并 100% 施加 2s 110% ATK 流血")
    check("sideswipe_cin_sp_crit_dmg" not in get_buff_ids(0), "SP1 结束后立即清除 +75% 暴击伤害增益")
    check("sideswipe_cin_sp_anti_evade" not in get_buff_ids(0), "SP1 结束后立即清除规避克制图标")

    # SP2 末击不可规避
    reset_fight(p0="sideswipe_cin_rotf", p1="bumblebee_dotm_deluxe2011")
    g_engine.inject_buff(1, "bumblebee_dodge_evade_melee", -1.0, 1)
    g_engine.set_mana(0, 2.0)
    sp2_dmg = g_engine.exec_special(0, 2)
    check(sp2_dmg > 0, f"SP2 末击不可规避命中带近战规避的小黄蜂 (sp2_dmg={sp2_dmg})")

    # SP3 末击必暴并 100% 史诗级流血 (10s)
    reset_fight()
    g_engine.set_mana(0, 3.0)
    g_engine.exec_special(0, 3)
    check("sideswipe_cin_sp3_bleed" in get_buff_ids(1), "SP3 末击必暴并 100% 施加 10s 史诗级流血")
    check("sideswipe_cin_bleed_crit_dmg" in get_buff_ids(0), "SP3 流血后立即激活 +75% 暴击伤害黄图标")

    print("\n===========================================================================")
    if FAILS == 0:
        print("✨ 恭喜！电影横炮 (Sideswipe ROTF) 全部门禁测试 PASSED！")
    else:
        print(f"❌ 有 {FAILS} 项测试失败！")
        sys.exit(1)


if __name__ == "__main__":
    main()

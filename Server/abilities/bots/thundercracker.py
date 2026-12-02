#!/usr/bin/env python3
"""
Bot Ability Implementation: 惊天雷 (Thundercracker)
===================================================
Bot ID: thundercracker_gs_leader2015
阵营: 霸天虎 (Decepticon) | 职业: 格斗系 (Brawler)

【官方技能真理源对照 (Server/tftf_database.db)】：
-----------------------------------------------------------------------------
1. [被动 - 近战0暴] (无图标)
   - 所有攻击不产生暴击，强制以白字结算，不触发敌方暴击被动
2. [被动 - 近战刷新]
   - 成功的近战攻击刷新所有近战增益倒计时
3. [被动 - 侧闪] (pua_icon: 0xe915)
   - 近战距离侧闪刷新所有近战增益倒计时；侧闪时敌人使用近战攻击，获 0.2s 不可阻挡
4. [被动 - 净化并燃烧] (pua_icon: 0xe41d)
   - 重击开始时净化身上所有流血/燃烧/震击/酸液/逆火/目眩减益；
     重击命中后，每净化 1 个减益施加 1 层 7 秒 80% ATK 燃烧 (未命中不施加)
5. [被动 - 近战增益] (pua_icon: 0xe412)
   - 远程攻击命中时获得 1 层 10% 近战增益，持续 0.9 秒
6. [被动 - 格挡宗师] (pua_icon: 0xe984)
   - 格挡近战增加 15% 格挡精通 (-15% 格挡伤害)；地面车辆额外 +15%；
     HP > 14% 时可格挡地面车辆重击；即时格挡刷新所有近战增益；
     即时格挡地面车辆重击获 1 层 10% 近战增益
7. [觉醒 - 上升]
   - 无减益时每 5 次连续近战攻击获 1 层 17% 近战增益 (7s)；
   - 近战攻击 20% 概率净化减益；
   - 战斗开始若敌人有攻击力增益，获 1 层 20% 永久攻击力增益
8. [SP1 - 近战增益] (pua_icon: 0xe412)
   - 除第一击外所有攻击获得 1 层 10% 近战增益，持续 2 秒
9. [SP2 - 特殊伤害] (pua_icon: 0xe41c)
   - 每层近战增益额外增加 2% 特殊伤害
10. [SP3 - 震击] (pua_icon: 0xe914)
   - 最后一击施加 1 层 6 秒 110% ATK 震击，每层自身近战增益+2%，每层对手增益+5%
-----------------------------------------------------------------------------
"""

from ..core import (
    AbilityColor,
    make_attack_boost_statmod,
    make_burn_statmod,
    make_shock_statmod,
    make_unstoppable_statmod,
    validate_color_code,
    validate_statmod,
    validate_appear,
)
from ..registry import register_bot

BOT_ID = "thundercracker_gs_leader2015"


def _make_melee_buff(mod_id: str, duration: float, bonus: float, appr_id: str):
    mods, appears = make_attack_boost_statmod(
        mod_id=mod_id,
        duration=duration,
        attack_bonus=bonus,
        chance=1.0,
        trigger="",
        trigger_scope="",
        appr_id=appr_id,
        callout_text="近战增益",
        show_callout=True,
        pua_icon="\uE412",
        stackable=True,
        max_stacks=20,
    )
    mods[mod_id]["t"] = "passive"
    mods[mod_id]["g"] = "melee_buff"
    mods[mod_id]["s"] = "stack"
    validate_statmod(mods[mod_id])
    return mods, appears


@register_bot(BOT_ID, name_zh="惊天雷", desc="爆破系重型战机，全攻击纯白字零暴击，重击强力净化全减益并反噬高额燃烧")
def build_thundercracker_abilities(base_hp: float = 29000.0, base_atk: float = 2500.0):
    mods = {}
    appears = {}

    # 1. 被动近战0暴：常驻无图标被动 (实际白字拦截由 C on_crit_chance_mod / on_hit_connected 强制执行)
    mod_zero = {
        "id": "thundercracker_zero_crit",
        "t": "passive",
        "tm": "",
        "tr": ["always"],
        "uit": [],
        "pri": 0,
        "trm": 0.0,
        "trs": "",
        "trr": "repeat",
        "c": 1.0,
        "m": 1.0,
        "d": -1.0,
        "s": "none",
        "ta": "self",
        "mt": "passive",
        "v": "",
        "ms": "",
        "st": 1,
        "g": "zero_crit",
        "gc": 0.0,
        "gcv": "",
        "rcv": "",
        "ti": 0,
        "a": [],
        "au": [],
        "rh": 0.0,
        "ra": 0.0,
    }
    validate_statmod(mod_zero)
    mods["thundercracker_zero_crit"] = mod_zero

    # 2. 被动净化转燃烧：重击命中后按净化减益数量施加燃烧 (7s 80% ATK/层, 由 C 驱动)
    m_burn, a_burn = make_burn_statmod(
        mod_id="thundercracker_purify_burn",
        duration=7.0,
        total_dmg=float(round(base_atk * 0.80)),
        chance=1.0,
        trigger="",
        trigger_scope="",
        appr_id="appr_thundercracker_purify_burn",
        callout_text="燃烧",
        pua_icon="\uE41D",
        stackable=True,
    )
    m_burn["thundercracker_purify_burn"]["s"] = "stack"
    mods.update(m_burn)
    appears.update(a_burn)

    # 3. 远程命中 -> 1 层 10% 近战增益 (0.9s)
    m_rng, a_rng = _make_melee_buff(
        "thundercracker_ranged_melee_buff",
        duration=0.9,
        bonus=0.10,
        appr_id="appr_thundercracker_ranged_melee_buff",
    )
    mods.update(m_rng)
    appears.update(a_rng)

    # 4. 侧闪防近战 -> 0.2s 不可阻挡
    m_side, a_side = make_unstoppable_statmod(
        mod_id="thundercracker_sidestep_unstoppable",
        duration=0.2,
        trigger="",
        trigger_scope="",
        appr_id="appr_thundercracker_sidestep_unstoppable",
        callout_text="不可阻挡",
        show_callout=True,
        pua_icon="\uE915",
        color_hex=AbilityColor.YELLOW_STATUS_TC,
        gradient_bottom=AbilityColor.YELLOW_STATUS_GB,
    )
    mods.update(m_side)
    appears.update(a_side)

    # 5. 格挡宗师：即时格挡地面车辆重击 -> 10% 近战增益 (6s) + 格挡宗师指示器
    m_parry, a_parry = _make_melee_buff(
        "thundercracker_parry_melee_buff",
        duration=6.0,
        bonus=0.10,
        appr_id="appr_thundercracker_parry_melee_buff",
    )
    mods.update(m_parry)
    appears.update(a_parry)

    validate_color_code(AbilityColor.BLUE_DEFENSE_TC, "tc_bm_tc")
    validate_color_code(AbilityColor.BLUE_DEFENSE_GB, "tc_bm_gb")
    appr_bm = {
        "id": "appr_thundercracker_block_master",
        "a": "格挡宗师",
        "s": "",
        "l": "强化近战与车辆防御能力",
        "ss": "格挡宗师",
        "t": "\uE984",
        "f": "",
        "st": "格挡宗师",
        "ps": "格挡宗师",
        "pl": "格挡宗师生效中",
        "tc": AbilityColor.BLUE_DEFENSE_TC,
        "gt": AbilityColor.BLUE_DEFENSE_TC,
        "gb": AbilityColor.BLUE_DEFENSE_GB,
    }
    validate_appear(appr_bm)
    appears["appr_thundercracker_block_master"] = appr_bm
    mod_bm = {
        "id": "thundercracker_block_master",
        "t": "passive",
        "tm": "",
        "tr": [],
        "uit": [],
        "pri": 0,
        "trm": 0.0,
        "trs": "",
        "trr": "repeat",
        "c": 1.0,
        "m": 0.15,
        "d": 1.5,
        "s": "none",
        "ta": "self",
        "mt": "buff",
        "v": "",
        "ms": "",
        "st": 1,
        "g": "block_master",
        "gc": 0.0,
        "gcv": "",
        "rcv": "",
        "ti": 0,
        "a": ["appr_thundercracker_block_master"],
        "au": [],
        "rh": 0.0,
        "ra": 0.0,
    }
    validate_statmod(mod_bm)
    mods["thundercracker_block_master"] = mod_bm

    # 6. 觉醒 上升：连续 5 次近战得 17% 近战增益 (7s)；开局敌方有攻增得 20% 永久攻击力增益
    m_sig_m, a_sig_m = _make_melee_buff(
        "thundercracker_sig_melee_buff",
        duration=7.0,
        bonus=0.17,
        appr_id="appr_thundercracker_sig_melee_buff",
    )
    mods.update(m_sig_m)
    appears.update(a_sig_m)

    m_sig_a, a_sig_a = make_attack_boost_statmod(
        mod_id="thundercracker_sig_atk_buff",
        duration=-1.0,
        attack_bonus=0.20,
        chance=1.0,
        trigger="",
        trigger_scope="",
        appr_id="appr_thundercracker_sig_atk_buff",
        callout_text="攻击增益",
        show_callout=True,
        pua_icon="\uE406",
        stackable=False,
        max_stacks=1,
    )
    mods.update(m_sig_a)
    appears.update(a_sig_a)

    # 7. SP1：除第一击外所有攻击获 1 层 10% 近战增益 (2s)
    m_sp1, a_sp1 = _make_melee_buff(
        "thundercracker_sp1_melee_buff",
        duration=2.0,
        bonus=0.10,
        appr_id="appr_thundercracker_sp1_melee_buff",
    )
    mods.update(m_sp1)
    appears.update(a_sp1)

    # 8. SP3 震击：末击施加 6s 110% ATK 震击 (自身每层近战+2%, 对手每层增益+5%)
    m_sp3, a_sp3 = make_shock_statmod(
        mod_id="thundercracker_sp3_shock",
        duration=6.0,
        total_dmg=float(round(base_atk * 1.10)),
        chance=1.0,
        trigger="",
        trigger_scope="",
        appr_id="appr_thundercracker_sp3_shock",
        callout_text="震击",
        show_callout=True,
        pua_icon="\uE914",
        stackable=True,
    )
    m_sp3["thundercracker_sp3_shock"]["s"] = "stack"
    mods.update(m_sp3)
    appears.update(a_sp3)

    return mods, appears

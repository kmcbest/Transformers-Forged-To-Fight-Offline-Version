#!/usr/bin/env python3
"""
Bot Ability Implementation: 热破 (Hot Rod)
=========================================
Bot ID: hotrod_cin_tlk
阵营: 汽车人 (Autobot) | 职业: 战士系 (Warrior)

【官方技能真理源对照 (来自 character_abilities 数据库)】：
-----------------------------------------------------------------------------
1. [被动 - 减速] (pua_icon: 0xe952):
   - "远程攻击命中或被防御时，有60%的概率施加减速，持续3.2秒。减速状态下的对手无法触发任何规避。每层减速减益降低对手37.5%的能量功率（3层无法通过攻击获能）。"
2. [被动 - 暴击几率增益] (pua_icon: 0xe40d):
   - "成功施加1层减速，热破自己获得1层暴击几率增益，提升18%的暴击几率，持续2.8秒，可叠加。"
3. [被动 - 眩晕] (pua_icon: 0xe605):
   - "重击暴击时有40%的概率造成眩晕，持续1.5秒" & "重击命中有40%的概率眩晕，持续1.2秒"
4. [觉醒技 - 加速] (pua_icon: 0xe952 / 0xe518):
   - "任意特殊技发动瞬间：热破所有攻击能量功率增加120%，持续7秒。在此期间有30%几率规避远程攻击。"
5. [SP1 - 暴击伤害] (pua_icon: 0xe906):
   - "有76%的概率获得暴击伤害增益，增加75%的暴击伤害，持续4秒"
6. [SP2 / SP3 - 减速] (pua_icon: 0xe952):
   - SP2 最后1击命中施加减速 8 秒；SP3 最后1击命中施加减速 23.6 秒。
-----------------------------------------------------------------------------
"""

from ..core import (
    AbilityColor,
    make_statmod_appearance,
    make_stun_statmod,
    make_crit_rate_statmod,
    make_crit_damage_statmod,
    make_evade_grant_statmod,
    validate_statmod,
)
from ..registry import register_bot

BOT_ID = "hotrod_cin_tlk"


@register_bot(BOT_ID, name_zh="热破", desc="战士系时间停滞者，远程/SP减速封锁规避并压制能量功率、施加减速叠加暴击、重击双判定眩晕与觉醒超频加速")
def build_hotrod_abilities(base_hp: float = 29500.0, base_atk: float = 2420.0):
    mods = {}
    appears = {}

    # 1. 重击眩晕 (重击暴击 40% 1.5s & 重击命中 40% 1.2s)
    m_stun_crit, a_stun_crit = make_stun_statmod(
        mod_id="hotrod_heavy_crit_stun",
        duration=1.5,
        chance=1.0,
        trigger="",
        trigger_scope="",
        appr_id="appr_hotrod_heavy_crit_stun",
        callout_text="眩晕",
        pua_icon="\uE605",
    )
    mods.update(m_stun_crit)
    appears.update(a_stun_crit)

    m_stun_hit, a_stun_hit = make_stun_statmod(
        mod_id="hotrod_heavy_hit_stun",
        duration=1.2,
        chance=1.0,
        trigger="",
        trigger_scope="",
        appr_id="appr_hotrod_heavy_hit_stun",
        callout_text="眩晕",
        pua_icon="\uE605",
    )
    mods.update(m_stun_hit)
    appears.update(a_stun_hit)

    # 2. 时空减速 (可叠加，每层降低 37.5% 能量功率并彻底封锁规避；3.2s / 8s / 23.6s)
    appr_decel = make_statmod_appearance(
        appr_id="appr_hotrod_deceleration",
        callout_text="减速",
        desc="",
        short_desc="减速",
        pua_icon="\uE952",
        color=AbilityColor.LIGHT_PURPLE_POWER,
        show_callout=True,
        active_desc="无法规避且能量功率降低37.5%/层",
    )
    appr_decel["l"] = ""
    appears["appr_hotrod_deceleration"] = appr_decel
    mod_decel = {
        "id": "hotrod_deceleration",
        "t": "debuff",
        "tm": "",
        "tr": [],
        "uit": [],
        "pri": 0,
        "trm": 0.0,
        "trs": "",
        "trr": "repeat",
        "c": 1.0,
        "m": 0.375,
        "d": 3.2,
        "s": "stack",
        "ta": "opponent",
        "mt": "debuff",
        "v": "",
        "ms": "",
        "st": 5,
        "g": "deceleration",
        "gc": 0.0,
        "gcv": "",
        "rcv": "",
        "ti": 0,
        "a": ["appr_hotrod_deceleration"],
        "au": [],
        "rh": 0.0,
        "ra": 0.0,
    }
    validate_statmod(mod_decel)
    mods["hotrod_deceleration"] = mod_decel

    # 3. 施加减速后自身获得 +18% 暴击几率增益 (2.8s, 可叠加)
    m_crit, a_crit = make_crit_rate_statmod(
        mod_id="hotrod_decel_crit_rate",
        duration=2.8,
        crit_bonus=0.18,
        chance=1.0,
        trigger="",
        trigger_scope="",
        appr_id="appr_hotrod_decel_crit",
        callout_text="暴击率增益",
        pua_icon="\uE40D",
    )
    m_crit["hotrod_decel_crit_rate"]["s"] = "stack"
    m_crit["hotrod_decel_crit_rate"]["st"] = 10
    mods.update(m_crit)
    appears.update(a_crit)

    # 4. 觉醒技 - 加速 (+120% 能量功率 7s + 30% 远程规避 7s)
    appr_accel = make_statmod_appearance(
        appr_id="appr_hotrod_accel_power",
        callout_text="加速",
        desc="",
        short_desc="加速",
        pua_icon="\uE952",
        color=AbilityColor.LIGHT_PURPLE_POWER,
        show_callout=True,
        active_desc="能量功率+120%",
    )
    appr_accel["l"] = ""
    appears["appr_hotrod_accel_power"] = appr_accel
    mod_accel = {
        "id": "hotrod_sig_accel_power",
        "t": "power_rate",
        "tm": "",
        "tr": [],
        "uit": [],
        "pri": 0,
        "trm": 0.0,
        "trs": "",
        "trr": "repeat",
        "c": 1.0,
        "m": 1.20,
        "d": 7.0,
        "s": "none",
        "ta": "self",
        "mt": "buff",
        "v": "",
        "ms": "",
        "st": 1,
        "g": "hotrod_accel",
        "gc": 0.0,
        "gcv": "",
        "rcv": "",
        "ti": 0,
        "a": ["appr_hotrod_accel_power"],
        "au": [],
        "rh": 0.0,
        "ra": 0.0,
    }
    validate_statmod(mod_accel)
    mods["hotrod_sig_accel_power"] = mod_accel

    m_accel_evade, a_accel_evade = make_evade_grant_statmod(
        mod_id="hotrod_sig_accel_evade",
        evade_type="ranged",
        duration=7.0,
        evade_chance=0.30,
        trigger="",
        trigger_scope="",
        appr_id="appr_hotrod_accel_evade",
        callout_text="远程规避",
        pua_icon="\uE518",
        color_hex=AbilityColor.GREEN_HEALTH_TC,
        gradient_bottom=AbilityColor.GREEN_HEALTH_GB,
    )
    mods.update(m_accel_evade)
    appears.update(a_accel_evade)

    # 5. SP1 暴击伤害增益 (76% 概率 +75% 暴击伤害, 4s)
    m_sp1_cd, a_sp1_cd = make_crit_damage_statmod(
        mod_id="hotrod_sp1_crit_dmg",
        duration=4.0,
        crit_dmg_bonus=0.75,
        chance=1.0,
        trigger="",
        trigger_scope="",
        appr_id="appr_hotrod_sp1_crit_dmg",
        callout_text="暴击伤害",
        pua_icon="\uE906",
        color_hex=AbilityColor.YELLOW_STATUS_TC,
        gradient_bottom=AbilityColor.YELLOW_STATUS_GB,
    )
    mods.update(m_sp1_cd)
    appears.update(a_sp1_cd)

    for a_dict in (a_stun_crit, a_stun_hit, a_crit, a_accel_evade, a_sp1_cd):
        for app in a_dict.values():
            app["l"] = ""

    return mods, appears

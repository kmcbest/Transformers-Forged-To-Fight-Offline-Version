#!/usr/bin/env python3
"""
Bot Ability Implementation: 飞毛腿 (Sunstreaker Deluxe 2008)
==========================================================
Bot ID: sunstreaker_gs_deluxe2008
职业: 侦察系 (Scout)

【官方技能真理源对照 (来自 character_abilities 数据库)】：
-----------------------------------------------------------------------------
1. [被动 - 能量获取 / Power Gain] (pua_icon: 0xe608)
   - "L4或者M2命中对手的时候，在1秒内获得最大能量槽的5%。"
2. [被动 - 近战增益 / Melee Buff] (pua_icon: 0xe412)
   - "重击发起时，有30%的概率获得14%的近战增益，持续5秒"
3. [被动 - 整洁状态 / Pristine State] (pua_icon: 0xe602 / 0xe517)
   - "生命值在60%以上时处于整洁状态，获得10%概率的近战规避和20%的护甲增益 //无倒计时，直到体力少于60%两个增益消失。规避对方近战暴击的概率升至30%"
4. [被动 - 污损状态 / Blemish State] (pua_icon: 0xe915)
   - "生命值掉到40%以下时进入污损状态，得到5秒的不可阻挡增益。"
5. [被动 - 净化 / Purify] (pua_icon: 0xe602)
   - "远程攻击命中时，有20%概率净化自身1个减益"
6. [觉醒技 - 超模 / Premium Model]
   - "当飞毛腿身上的近战增益或护甲增益到期时：有60%几率获得1层永久的10%近战增益(上限10层)；有60%几率获得1层永久的10%护甲增益(上限10层)。"
7. [SP1 / SP2 / SP3 - 状态增益]
   - SP1 发动：整洁->4秒不可阻挡；污损->末击不可防御；均无->4秒不可阻挡+20%护甲+10%近战规避。
   - SP2 发动：整洁->末击不可防御；污损->6秒20%护甲+10%近战规避；均无->6秒不可阻挡+20%护甲+10%近战规避。
   - SP3 结束：6秒不可阻挡+20%护甲+10%近战规避。
-----------------------------------------------------------------------------
"""

from ..core import (
    AbilityColor,
    make_statmod_appearance,
    make_attack_boost_statmod,
    make_armor_up_statmod,
    make_evade_grant_statmod,
    make_unstoppable_statmod,
    validate_statmod,
    validate_appear,
)
from ..registry import register_bot

BOT_ID = "sunstreaker_gs_deluxe2008"


@register_bot(BOT_ID, name_zh="飞毛腿", desc="侦察系，L4/M2回能、整洁/污损双态切换、超模永久叠层与SP全能状态增益")
def build_sunstreaker_abilities(base_hp: float = 30000.0, base_atk: float = 3000.0):
    mods = {}
    appears = {}
    buffs = {}

    # 1. L4 / M2 命中：1秒内获得最大能量槽 5% (C 层精准控制 hit_index)
    appr_power = make_statmod_appearance(
        appr_id="appr_sunstreaker_power",
        callout_text="能量获取",
        desc="",
        short_desc="能量获取",
        pua_icon="\uE608",
        color=AbilityColor.LIGHT_PURPLE_POWER,
        show_callout=True,
        active_desc="获得5%能量",
    )
    appr_power["l"] = ""
    statmod_power = {
        "id": "sunstreaker_combo_power_gain",
        "t": "power_gain",
        "tm": "",
        "tr": [],
        "uit": [],
        "pri": 0,
        "trm": 0.0,
        "trs": "",
        "trr": "repeat",
        "c": 1.0,
        "m": 0.05,
        "d": 1.0,
        "s": "none",
        "ta": "self",
        "mt": "buff",
        "v": "",
        "ms": "",
        "st": 1,
        "g": "sunstreaker_power",
        "gc": 0.0,
        "gcv": "",
        "rcv": "",
        "ti": 0,
        "a": ["appr_sunstreaker_power"],
        "au": [],
        "rh": 0.0,
        "ra": 0.0,
    }
    validate_statmod(statmod_power)
    validate_appear(appr_power)
    mods["sunstreaker_combo_power_gain"] = statmod_power
    appears["appr_sunstreaker_power"] = appr_power

    # 2. 重击发起：30% 概率获得 14% 近战增益 5.0s
    m_melee, a_melee = make_attack_boost_statmod(
        mod_id="sunstreaker_heavy_melee_buff",
        duration=5.0,
        attack_bonus=0.14,
        chance=1.0,
        trigger="",
        trigger_scope="",
        appr_id="appr_sunstreaker_melee",
        callout_text="近战增益",
        pua_icon="\uE412",
        color_hex=AbilityColor.ORANGE_DAMAGE_TC,
        gradient_bottom=AbilityColor.ORANGE_DAMAGE_GB,
        stackable=True,
        max_stacks=5,
    )
    mods.update(m_melee)
    appears.update(a_melee)

    # 3. 整洁状态 (HP > 60%)：无倒计时 10% 近战规避 (绿色) + 20% 护甲增益 (蓝色)
    m_pristine_evade, a_pristine_evade = make_evade_grant_statmod(
        mod_id="sunstreaker_pristine_evade",
        duration=-1.0,
        evade_chance=0.10,
        trigger="",
        trigger_scope="",
        appr_id="appr_sunstreaker_pristine_evade",
        callout_text="整洁状态",
        pua_icon="\uE602",
        color_hex=AbilityColor.GREEN_HEALTH_TC,
        gradient_bottom=AbilityColor.GREEN_HEALTH_GB,
    )
    mods.update(m_pristine_evade)
    appears.update(a_pristine_evade)

    m_pristine_armor, a_pristine_armor = make_armor_up_statmod(
        mod_id="sunstreaker_pristine_armor",
        duration=-1.0,
        armor_bonus=0.20,
        chance=1.0,
        trigger="",
        trigger_scope="",
        appr_id="appr_sunstreaker_pristine_armor",
        callout_text="护甲增益",
        pua_icon="\uE517",
        color_hex=AbilityColor.BLUE_DEFENSE_TC,
        gradient_bottom=AbilityColor.BLUE_DEFENSE_GB,
        stackable=False,
        max_stacks=1,
    )
    mods.update(m_pristine_armor)
    appears.update(a_pristine_armor)

    # 4. 污损状态 (HP < 40%)：5s 不可阻挡
    m_unstopp, a_unstopp = make_unstoppable_statmod(
        mod_id="sunstreaker_low_hp_unstoppable",
        duration=5.0,
        trigger="",
        trigger_scope="",
        appr_id="appr_sunstreaker_unstoppable",
        callout_text="污损状态",
        show_callout=True,
        play_vfx=True,
        pua_icon="\uE915",
        color_hex=AbilityColor.YELLOW_STATUS_TC,
    )
    mods.update(m_unstopp)
    appears.update(a_unstopp)

    # 5. SP1 / SP2 / SP3 临时状态增益
    m_sp_unstop, a_sp_unstop = make_unstoppable_statmod(
        mod_id="sunstreaker_sp_unstoppable",
        duration=4.0,
        trigger="",
        trigger_scope="",
        appr_id="appr_sunstreaker_sp_unstoppable",
        callout_text="不可阻挡",
        show_callout=True,
        play_vfx=True,
        pua_icon="\uE915",
        color_hex=AbilityColor.YELLOW_STATUS_TC,
    )
    mods.update(m_sp_unstop)
    appears.update(a_sp_unstop)

    m_sp_armor, a_sp_armor = make_armor_up_statmod(
        mod_id="sunstreaker_sp_armor",
        duration=4.0,
        armor_bonus=0.20,
        chance=1.0,
        trigger="",
        trigger_scope="",
        appr_id="appr_sunstreaker_sp_armor",
        callout_text="护甲增益",
        pua_icon="\uE517",
        color_hex=AbilityColor.BLUE_DEFENSE_TC,
        gradient_bottom=AbilityColor.BLUE_DEFENSE_GB,
        stackable=True,
        max_stacks=5,
    )
    mods.update(m_sp_armor)
    appears.update(a_sp_armor)

    m_sp_evade, a_sp_evade = make_evade_grant_statmod(
        mod_id="sunstreaker_sp_evade",
        duration=4.0,
        evade_chance=0.10,
        trigger="",
        trigger_scope="",
        appr_id="appr_sunstreaker_sp_evade",
        callout_text="近战规避",
        pua_icon="\uE602",
        color_hex=AbilityColor.GREEN_HEALTH_TC,
        gradient_bottom=AbilityColor.GREEN_HEALTH_GB,
    )
    mods.update(m_sp_evade)
    appears.update(a_sp_evade)

    # 6. 觉醒技 - 超模 (Premium Model)：近战/护甲增益到期时各 60% 几率叠永久 +10% (上限 10 层)
    m_sig_melee, a_sig_melee = make_attack_boost_statmod(
        mod_id="sunstreaker_sig_perm_melee",
        duration=-1.0,
        attack_bonus=0.10,
        chance=1.0,
        trigger="",
        trigger_scope="",
        appr_id="appr_sunstreaker_sig_melee",
        callout_text="超模",
        pua_icon="\uE412",
        color_hex=AbilityColor.ORANGE_DAMAGE_TC,
        gradient_bottom=AbilityColor.ORANGE_DAMAGE_GB,
        stackable=True,
        max_stacks=10,
    )
    mods.update(m_sig_melee)
    appears.update(a_sig_melee)

    m_sig_armor, a_sig_armor = make_armor_up_statmod(
        mod_id="sunstreaker_sig_perm_armor",
        duration=-1.0,
        armor_bonus=0.10,
        chance=1.0,
        trigger="",
        trigger_scope="",
        appr_id="appr_sunstreaker_sig_armor",
        callout_text="超模",
        pua_icon="\uE517",
        color_hex=AbilityColor.BLUE_DEFENSE_TC,
        gradient_bottom=AbilityColor.BLUE_DEFENSE_GB,
        stackable=True,
        max_stacks=10,
    )
    mods.update(m_sig_armor)
    appears.update(a_sig_armor)

    # 7. 净化提示图标 (远程命中 20% 概率净化 1 个减益)
    appr_purify = make_statmod_appearance(
        appr_id="appr_sunstreaker_purify",
        callout_text="净化",
        desc="",
        short_desc="净化",
        pua_icon="\uE602",
        color=AbilityColor.GREEN_HEALTH,
        show_callout=True,
        active_desc="净化1个减益",
    )
    appr_purify["l"] = ""
    appears["appr_sunstreaker_purify"] = appr_purify
    mod_purify = {
        "id": "sunstreaker_purify",
        "t": "buff",
        "tm": "",
        "tr": [],
        "uit": [],
        "pri": 0,
        "trm": 0.0,
        "trs": "",
        "trr": "repeat",
        "c": 1.0,
        "m": 0.0,
        "d": 1.5,
        "s": "none",
        "ta": "self",
        "mt": "buff",
        "v": "",
        "ms": "",
        "st": 1,
        "g": "sunstreaker_purify",
        "gc": 0.0,
        "gcv": "",
        "rcv": "",
        "ti": 0,
        "a": ["appr_sunstreaker_purify"],
        "au": [],
        "rh": 0.0,
        "ra": 0.0,
    }
    validate_statmod(mod_purify)
    mods["sunstreaker_purify"] = mod_purify

    for a_dict in (
        a_melee, a_pristine_evade, a_pristine_armor, a_unstopp,
        a_sp_unstop, a_sp_armor, a_sp_evade, a_sig_melee, a_sig_armor,
    ):
        for app in a_dict.values():
            app["l"] = ""

    return mods, appears, buffs

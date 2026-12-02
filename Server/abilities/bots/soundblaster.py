#!/usr/bin/env python3
"""
Bot Ability Implementation: 音板 (Soundblaster MP-13B)
====================================================
Bot ID: soundblaster_gs_mp13b
阵营: 雇佣兵 (Mercenary) | 职业: 战术系 (Tactician)

【官方技能真理源对照 (Server/tftf_database.db)】：
-----------------------------------------------------------------------------
1. [被动 - 连击保护] (0xE50B):
   音板的连击数只有在受到远程暴击和特殊攻击中的暴击时才被重置，其他攻击不会重置连击。
2. [被动 - 驱散] (0xE950):
   远程攻击和重击有30%的概率驱散对方身上一个护甲或近战增益。连击数每多5，概率增加10%。
3. [觉醒 - 信号扰乱] (0xE909):
   远程攻击或远程重击命中：施加1层概率减益，使敌人触发增益效果的几率降低10%。//不可叠加，可刷新。
4. [被动 - 眩晕] (0xE605):
   重击命中不可阻挡状态下的对手，立即造成2.5秒的眩晕
5. [被动 - 攻击增益 / 攻击减益] (0xE406 / 0xE916):
   任何特殊技结束后，如果音板的连击数为偶数，获得25%攻击增益(10s)；
   如果连击数为奇数，向对手施加1层30%攻击减益(10s)。
6. [SP1 - 破甲 & 增伤] (0xE516 / 0xE406):
   最后一击命中80%概率施加20%破甲(8s)；连击槽每多20，此技能伤害增加10%（无图标，立即结算）。
7. [SP2 - 震击] (0xE914):
   100%概率施加震击，造成攻击120%的伤害，持续3秒；连击槽每多10，震击时间延长1秒。
8. [SP3 - 增益控制 & 破甲] (0xE50B / 0xE516):
   技能结束时施加增益控制，缩短对手50%的增益有效时间，持续45秒(红标在对手侧)；
   每1击有5%概率施加1层20%破甲(20s)，连击数每多1概率提升1%。
-----------------------------------------------------------------------------
"""

from ..core import (
    AbilityColor,
    make_armor_break_statmod,
    make_attack_boost_statmod,
    make_nullify_statmod,
    make_shock_statmod,
    make_statmod_appearance,
    make_stun_statmod,
    validate_appear,
    validate_statmod,
)
from ..registry import register_bot

BOT_ID = "soundblaster_gs_mp13b"


@register_bot(BOT_ID, name_zh="音板", desc="雇佣兵战术系干扰者，受非特暴/非远暴连击保护、连击驱动驱散/破甲/延长震击、奇偶特技攻防转换与信号/增益控制")
def build_soundblaster_abilities(base_hp: float = 34850.0, base_atk: float = 3485.0):
    mods = {}
    appears = {}
    buffs = {}

    # 1. 被动 连击保护 (0xE50B, 蓝银色叠加计层，C 层仅在受远程暴击或SP暴击时清零)
    appr_combo = make_statmod_appearance(
        appr_id="appr_soundblaster_combo_guard",
        callout_text="连击保护",
        desc="仅在受到远程暴击或特殊技暴击时重置连击数",
        pua_icon="\uE50B",
        color=AbilityColor.BLUE_DEFENSE,
        show_callout=False,
    )
    validate_appear(appr_combo)
    appears["appr_soundblaster_combo_guard"] = appr_combo
    mod_combo = {
        "id": "soundblaster_combo_guard",
        "t": "passive",
        "tm": "",
        "tr": [],
        "uit": [],
        "pri": 0,
        "trm": 0.0,
        "trs": "",
        "trr": "repeat",
        "c": 1.0,
        "m": 1.0,
        "d": -1.0,
        "s": "stack",
        "ta": "self",
        "mt": "buff",
        "v": "",
        "ms": "",
        "st": 100,
        "g": "soundblaster_combo_guard",
        "gc": 0.0,
        "gcv": "",
        "rcv": "",
        "ti": 0,
        "a": ["appr_soundblaster_combo_guard"],
        "au": [],
        "rh": 0.0,
        "ra": 0.0,
    }
    validate_statmod(mod_combo)
    mods["soundblaster_combo_guard"] = mod_combo

    # 2. 被动 驱散 (远程与重击基础 30% + 连击每5+10% 驱散护甲/近战增益, C 驱动)
    m_null, a_null = make_nullify_statmod(
        mod_id="soundblaster_ranged_nullify",
        target_categories=["armor_up", "melee", "melee_buff"],
        max_stacks_per_cat=1,
        chance=1.0,
        trigger="",
        trigger_scope="",
        appr_id="appr_soundblaster_nullify",
        callout_text="驱散",
        pua_icon="\uE950",
    )
    mods.update(m_null)
    appears.update(a_null)

    # 3. 觉醒 信号扰乱 (不可叠加、可刷新: 降低敌人触发增益几率 10%, 0xE909)
    appr_sig = make_statmod_appearance(
        appr_id="appr_soundblaster_sig_scramble",
        callout_text="信号扰乱",
        desc="降低敌人触发增益效果的几率 10%（可刷新，不叠加）",
        pua_icon="\uE909",
        color=AbilityColor.RED_DEBUFF,
        show_callout=True,
    )
    validate_appear(appr_sig)
    appears["appr_soundblaster_sig_scramble"] = appr_sig
    mod_sig = {
        "id": "soundblaster_sig_signal_scramble",
        "t": "passive",
        "tm": "",
        "tr": [],
        "uit": [],
        "pri": 0,
        "trm": 0.0,
        "trs": "",
        "trr": "repeat",
        "c": 1.0,
        "m": 0.10,
        "d": 8.0,
        "s": "refresh",
        "ta": "opponent",
        "mt": "debuff",
        "v": "",
        "ms": "",
        "st": 1,
        "g": "soundblaster_sig_signal_scramble",
        "gc": 0.0,
        "gcv": "",
        "rcv": "",
        "ti": 0,
        "a": ["appr_soundblaster_sig_scramble"],
        "au": [],
        "rh": 0.0,
        "ra": 0.0,
    }
    validate_statmod(mod_sig)
    mods["soundblaster_sig_signal_scramble"] = mod_sig

    # 4. 被动 重击命中不可阻挡对手 -> 2.5s 眩晕 (0xE605)
    m_stun, a_stun = make_stun_statmod(
        mod_id="soundblaster_heavy_stun",
        duration=2.5,
        chance=1.0,
        trigger="",
        trigger_scope="",
        appr_id="appr_soundblaster_heavy_stun",
        callout_text="眩晕",
        target_actor="opponent",
        pua_icon="\uE605",
    )
    mods.update(m_stun)
    appears.update(a_stun)

    # 5a. 被动 特殊技结束偶数连击 -> 25% 攻击增益 (10s, 橙色 0xE406)
    m_even_atk, a_even_atk = make_attack_boost_statmod(
        mod_id="soundblaster_even_atk_buff",
        duration=10.0,
        attack_bonus=0.25,
        chance=1.0,
        trigger="",
        trigger_scope="",
        appr_id="appr_soundblaster_even_atk",
        callout_text="攻击增益",
        show_callout=True,
        pua_icon="\uE406",
        color_hex=AbilityColor.ORANGE_DAMAGE_TC,
        gradient_bottom=AbilityColor.ORANGE_DAMAGE_GB,
        stackable=False,
        max_stacks=1,
    )
    m_even_atk["soundblaster_even_atk_buff"]["t"] = "passive"
    m_even_atk["soundblaster_even_atk_buff"]["g"] = "attack_buff"
    validate_statmod(m_even_atk["soundblaster_even_atk_buff"])
    mods.update(m_even_atk)
    appears.update(a_even_atk)

    # 5b. 被动 特殊技结束奇数连击 -> 1 层 30% 攻击减益 (10s, 0xE916)
    appr_odd = make_statmod_appearance(
        appr_id="appr_soundblaster_odd_atk_debuff",
        callout_text="攻击减益",
        desc="降低攻击力 30%，持续 10 秒",
        pua_icon="\uE916",
        color=AbilityColor.RED_DEBUFF,
        show_callout=True,
    )
    validate_appear(appr_odd)
    appears["appr_soundblaster_odd_atk_debuff"] = appr_odd
    mod_odd = {
        "id": "soundblaster_odd_atk_debuff",
        "t": "passive",
        "tm": "",
        "tr": [],
        "uit": [],
        "pri": 0,
        "trm": 0.0,
        "trs": "",
        "trr": "repeat",
        "c": 1.0,
        "m": 0.30,
        "d": 10.0,
        "s": "none",
        "ta": "opponent",
        "mt": "debuff",
        "v": "",
        "ms": "",
        "st": 1,
        "g": "attack_debuff",
        "gc": 0.0,
        "gcv": "",
        "rcv": "",
        "ti": 0,
        "a": ["appr_soundblaster_odd_atk_debuff"],
        "au": [],
        "rh": 0.0,
        "ra": 0.0,
    }
    validate_statmod(mod_odd)
    mods["soundblaster_odd_atk_debuff"] = mod_odd

    # 6. SP1 最后一击 80% 施加 20% 破甲 (8s) + 连击每20+10%增伤(C无图标即时结算)
    m_sp1_brk, a_sp1_brk = make_armor_break_statmod(
        mod_id="soundblaster_sp1_armor_break",
        duration=8.0,
        break_amount=0.20,
        chance=1.0,
        trigger="",
        trigger_scope="",
        appr_id="appr_soundblaster_sp1_armor_break",
        callout_text="破甲",
        pua_icon="\uE516",
        stackable=True,
        max_stacks=10,
    )
    m_sp1_brk["soundblaster_sp1_armor_break"]["s"] = "stack"
    validate_statmod(m_sp1_brk["soundblaster_sp1_armor_break"])
    mods.update(m_sp1_brk)
    appears.update(a_sp1_brk)

    mod_sp1_dmg = {
        "id": "soundblaster_sp1_dmg_boost",
        "t": "passive",
        "tm": "",
        "tr": [],
        "uit": [],
        "pri": 0,
        "trm": 0.0,
        "trs": "",
        "trr": "repeat",
        "c": 1.0,
        "m": 0.10,
        "d": -1.0,
        "s": "none",
        "ta": "self",
        "mt": "buff",
        "v": "",
        "ms": "",
        "st": 1,
        "g": "soundblaster_sp1_dmg_boost",
        "gc": 0.0,
        "gcv": "",
        "rcv": "",
        "ti": 0,
        "a": [],
        "au": [],
        "rh": 0.0,
        "ra": 0.0,
    }
    validate_statmod(mod_sp1_dmg)
    mods["soundblaster_sp1_dmg_boost"] = mod_sp1_dmg

    # 7. SP2 100% 施加震击 (120% ATK, 基础 3s + 连击每10延长1s, C 驱动)
    m_sp2_shock, a_sp2_shock = make_shock_statmod(
        mod_id="soundblaster_sp2_shock",
        duration=3.0,
        total_dmg=float(round(base_atk * 1.20, 2)),
        chance=1.0,
        trigger="",
        trigger_scope="",
        appr_id="appr_soundblaster_sp2_shock",
        callout_text="震击",
        stackable=True,
        pua_icon="\uE914",
    )
    mods.update(m_sp2_shock)
    appears.update(a_sp2_shock)

    # 8. SP3 增益控制 (缩短对手 50% 增益有效时间 45s) + 每击 5%+1%/连击 施加 20% 破甲 (20s)
    appr_ctrl = make_statmod_appearance(
        appr_id="appr_soundblaster_sp3_buff_control",
        callout_text="增益控制",
        desc="缩短对手 50% 的增益有效时间，持续 45 秒",
        pua_icon="\uE50B",
        color=AbilityColor.RED_DEBUFF,
        show_callout=True,
    )
    validate_appear(appr_ctrl)
    appears["appr_soundblaster_sp3_buff_control"] = appr_ctrl
    mod_ctrl = {
        "id": "soundblaster_sp3_buff_control",
        "t": "passive",
        "tm": "",
        "tr": [],
        "uit": [],
        "pri": 0,
        "trm": 0.0,
        "trs": "",
        "trr": "repeat",
        "c": 1.0,
        "m": 0.50,
        "d": 45.0,
        "s": "none",
        "ta": "opponent",
        "mt": "debuff",
        "v": "",
        "ms": "",
        "st": 1,
        "g": "soundblaster_sp3_buff_control",
        "gc": 0.0,
        "gcv": "",
        "rcv": "",
        "ti": 0,
        "a": ["appr_soundblaster_sp3_buff_control"],
        "au": [],
        "rh": 0.0,
        "ra": 0.0,
    }
    validate_statmod(mod_ctrl)
    mods["soundblaster_sp3_buff_control"] = mod_ctrl

    m_sp3_brk, a_sp3_brk = make_armor_break_statmod(
        mod_id="soundblaster_sp3_armor_break",
        duration=20.0,
        break_amount=0.20,
        chance=1.0,
        trigger="",
        trigger_scope="",
        appr_id="appr_soundblaster_sp3_armor_break",
        callout_text="破甲",
        pua_icon="\uE516",
        stackable=True,
        max_stacks=20,
    )
    m_sp3_brk["soundblaster_sp3_armor_break"]["s"] = "stack"
    validate_statmod(m_sp3_brk["soundblaster_sp3_armor_break"])
    mods.update(m_sp3_brk)
    appears.update(a_sp3_brk)

    return mods, appears, buffs

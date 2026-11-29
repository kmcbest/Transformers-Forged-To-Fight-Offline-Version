#!/usr/bin/env python3
"""
Bot Ability Implementation: 路障 (Barricade)
============================================
Bot ID: barricade_cin_dotm
阵营: 霸天虎 (Decepticon) | 职业: 格斗系 (Brawler)

【官方技能真理源对照 (Server/tftf_database.db character_abilities)】：
-----------------------------------------------------------------------------
1. [被动] 近战规避 [0xe509]: 被击倒时，有85%的概率获得3秒的近战规避，可规避基础近战和SP1/SP2中的近战攻击
2. [被动] 远程规避 [0xe518]: 被击倒时，有85%的概率获得3秒的远程规避，可规避基础近战和SP1/SP2中的远程攻击
3. [被动] 暴击几率 [0xe40d]: 被击倒时，有40%的概率获得暴击几率增益，持续7.5秒
4. [被动] 暴击伤害 [0xe906]: 根据对手当前的能量比例提升近战功能的暴击伤害，提升比例为144%*对方能量百分比
   (//用例，对方1.5格能量（50%）提升72%的暴击伤害。每次近战攻击出暴击的时候增加伤害，但全程不显示图标)
5. [被动] 逆火 [0xe901]: 远程普通攻击命中或被防时，20%的概率施加1层逆火，持续6秒 (觉醒坏警察+70% -> 10.2秒)。
   在对方使用任意特殊技时，每1层逆火造成路障攻击力100%的瞬时伤害。
6. [觉醒] 坏警察 [0xe901]: 施加的逆火可叠加，持续时间增加70%.
7. [SP1] 逆火 [0xe901]: 最后一击命中，施加1层逆火，持续9秒 (觉醒坏警察+70% -> 15.3秒)。
   在对方使用任意特殊技时，造成路障攻击力100%的瞬时伤害。
8. [SP2] 能量窃取 [0xe607]: 最后一击命中时，立即盗取对手当前储存的能量值的36%，并将其转移给自己。
   (//对方侧红字“能量窃取”，不显示图标)
9. [SP3] 暴击几率 [0xe40d]: 技能发动时获得25%的暴击几率增益，持续25秒
-----------------------------------------------------------------------------
"""

from ..core import (
    AbilityColor,
    make_evade_grant_statmod,
    make_crit_rate_statmod,
    make_statmod_appearance,
    validate_color_code,
    validate_statmod,
)
from ..registry import register_bot

BOT_ID = "barricade_cin_dotm"


def _make_backfire_statmod(mod_id: str, duration: float, atk_mult: float = 1.00):
    tc = AbilityColor.RED_DEBUFF_TC
    gb = AbilityColor.RED_DEBUFF_GB
    validate_color_code(tc, f"{mod_id}_tc")
    validate_color_code(gb, f"{mod_id}_gb")
    appr_id = f"appr_{mod_id}"
    appr = make_statmod_appearance(
        appr_id=appr_id,
        callout_text="逆火",
        desc=f"对方使用特殊技时承受路障攻击力{int(round(atk_mult * 100))}%的瞬时伤害",
        pua_icon="\uE901",
        color=AbilityColor.RED_DEBUFF,
        show_callout=True,
    )
    mod = {
        "id": mod_id,
        "t": "debuff",
        "tm": "",
        "tr": [],
        "uit": [],
        "pri": 0,
        "trm": 0.0,
        "trs": "",
        "trr": "repeat",
        "c": 1.0,
        "m": float(atk_mult),
        "d": float(duration),
        "s": "none",
        "ta": "opponent",
        "mt": "debuff",
        "v": "",
        "ms": "",
        "st": 10,  # 觉醒【坏警察】允许逆火叠加
        "g": "backfire",
        "gc": 0.0,
        "gcv": "",
        "rcv": "",
        "ti": 0,
        "a": [appr_id],
        "au": [],
        "rh": 0.0,
        "ra": 0.0,
    }
    validate_statmod(mod)
    return {mod_id: mod}, {appr_id: appr}


@register_bot(BOT_ID, name_zh="路障", desc="格斗系，倒地起身规避暴击、对敌高能近战增暴伤，远程/SP1叠加逆火，SP2能量窃取")
def build_barricade_abilities(base_hp: float = 30000.0, base_atk: float = 3000.0):
    mods = {}
    appears = {}

    # 1. 被击倒起身后 85% 概率获得 3 秒近战规避
    m_evade_melee, a_evade_melee = make_evade_grant_statmod(
        mod_id="barricade_knockdown_evade_melee",
        evade_type="melee",
        grant_chance=0.85,
        evade_chance=0.85,
        duration=3.0,
        trigger="",
        trigger_scope="",
        appr_id="appr_barricade_knockdown_evade_melee",
        callout_text="近战规避",
        pua_icon="\uE509",
        color_hex="10B981",
        gradient_bottom="059669",
        show_callout=False,
    )
    mods.update(m_evade_melee)
    appears.update(a_evade_melee)

    # 2. 被击倒起身后 85% 概率获得 3 秒远程规避
    m_evade_ranged, a_evade_ranged = make_evade_grant_statmod(
        mod_id="barricade_knockdown_evade_ranged",
        evade_type="ranged",
        grant_chance=0.85,
        evade_chance=0.85,
        duration=3.0,
        trigger="",
        trigger_scope="",
        appr_id="appr_barricade_knockdown_evade_ranged",
        callout_text="远程规避",
        pua_icon="\uE518",
        color_hex="10B981",
        gradient_bottom="059669",
        show_callout=False,
    )
    mods.update(m_evade_ranged)
    appears.update(a_evade_ranged)

    # 3. 被击倒起身后 40% 概率获得 7.5 秒暴击几率增益
    m_crit, a_crit = make_crit_rate_statmod(
        mod_id="barricade_knockdown_crit_rate",
        duration=7.5,
        crit_bonus=0.30,
        chance=0.40,
        trigger="",
        trigger_scope="",
        appr_id="appr_barricade_knockdown_crit_rate",
        callout_text="暴击几率",
        pua_icon="\uE40D",
        color_hex="F59E0B",
        gradient_bottom="D97706",
    )
    mods.update(m_crit)
    appears.update(a_crit)

    # 4. 远程普通攻击逆火 (基础 6s * 坏警察 +70% = 10.2s，可叠加)
    m_bf_ranged, a_bf_ranged = _make_backfire_statmod("barricade_backfire_ranged", 10.2, 1.00)
    mods.update(m_bf_ranged)
    appears.update(a_bf_ranged)

    # 5. SP1 最后一击逆火 (基础 9s * 坏警察 +70% = 15.3s，可叠加)
    m_bf_sp1, a_bf_sp1 = _make_backfire_statmod("barricade_backfire_sp1", 15.3, 1.00)
    mods.update(m_bf_sp1)
    appears.update(a_bf_sp1)

    # 6. SP2 最后一击能量窃取 (对方侧红字“能量窃取”，不显示图标)
    appr_steal = make_statmod_appearance(
        appr_id="appr_barricade_sp2_power_steal",
        callout_text="能量窃取",
        desc="立即盗取对手当前储存能量的36%并转移给路障",
        pua_icon="",
        color=AbilityColor.RED_DEBUFF,
        show_callout=True,
    )
    mod_steal = {
        "id": "barricade_sp2_power_steal",
        "t": "debuff",
        "tm": "",
        "tr": [],
        "uit": [],
        "pri": 0,
        "trm": 0.0,
        "trs": "",
        "trr": "repeat",
        "c": 1.0,
        "m": 0.36,
        "d": 0.05,
        "s": "none",
        "ta": "opponent",
        "mt": "debuff",
        "v": "",
        "ms": "",
        "st": 1,
        "g": "power_steal",
        "gc": 0.0,
        "gcv": "",
        "rcv": "",
        "ti": 0,
        "a": ["appr_barricade_sp2_power_steal"],
        "au": [],
        "rh": 0.0,
        "ra": 0.0,
    }
    validate_statmod(mod_steal)
    mods["barricade_sp2_power_steal"] = mod_steal
    appears["appr_barricade_sp2_power_steal"] = appr_steal

    # 7. SP3 发动时获得 +25% 暴击几率增益，持续 25 秒
    m_sp3_crit, a_sp3_crit = make_crit_rate_statmod(
        mod_id="barricade_sp3_crit_rate",
        duration=25.0,
        crit_bonus=0.25,
        chance=1.0,
        trigger="",
        trigger_scope="",
        appr_id="appr_barricade_sp3_crit_rate",
        callout_text="暴击几率",
        pua_icon="\uE40D",
        color_hex=AbilityColor.ORANGE_DAMAGE_TC,
        gradient_bottom=AbilityColor.ORANGE_DAMAGE_GB,
    )
    mods.update(m_sp3_crit)
    appears.update(a_sp3_crit)

    return mods, appears

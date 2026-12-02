#!/usr/bin/env python3
"""
Bot Ability Implementation: 狂飙 (Cyclonus UW-06)
================================================
Bot ID: cyclonus_gs_uw06
职业: 战术系 (Tactician)

【官方技能真理源对照 (Server/tftf_database.db)】：
-----------------------------------------------------------------------------
1. [被动 - 黑暗能量] (0xE90A):
   每次填满一格能量，狂飙获得一层黑暗能量，提升攻击力30%，持续6秒
2. [被动 - 黑暗场] (0xE701):
   当狂飙获得一层黑暗能量或在拥有黑暗能量的情况下使用L4或者M2命中对手时，他会放出黑暗场脉冲。
   黑暗场对对方造成黑暗燃烧，立即造成攻击力20%的伤害，并有70%的概率驱散对方一个增益（对手不可阻挡时变为100%）。
   //对方侧出现红字“黑暗燃烧”和/或“驱散”，黑暗场图标本身不在战斗中出现
   如果具有不可阻挡增益的对手冲向狂飙，他会立即获得黑暗能量，驱散不可阻挡增益，并造成1.5秒眩晕。
3. [觉醒 - 黑暗奴役] (0xE810):
   黑暗场造成的黑暗燃烧伤害提升120% (即 20% * 2.2 = 44% ATK 即时伤害)。
4. [SP1 - 护甲穿透] (0xE409):
   100%护甲穿透
5. [SP2 - 不可防御] (0xE41F):
   技能最后一击不可防御。
6. [被动 - 训诫1] (0xE507):
   被对手近战攻击击中5次后，获得1层28%抗性增益，持续9秒（灰标计数1~4 -> 满5变蓝9秒）。
7. [被动 - 训诫2] (0xE41B):
   远程普通攻击命中对手6次后，获得1层+25%远程伤害/+40%射速远程增益，持续7秒（灰标计数1~5 -> 满6变橙7秒）。
8. [被动 - 训诫3] (0xE412):
   近战攻击命中对手10次后，获得1层25%近战增益，持续7秒（灰标计数1~9 -> 满10变橙7秒）。
9. [SP3 - 黑暗场] (0xE90A):
   狂飙获得黑暗能量，并且在10秒内连续释放黑暗场脉冲（每秒1次，放完黑暗能量图标也消失）。
-----------------------------------------------------------------------------
"""

from ..core import (
    AbilityColor,
    make_attack_boost_statmod,
    make_direct_dmg_statmod,
    make_nullify_statmod,
    make_ranged_boost_statmod,
    make_statmod_appearance,
    make_stun_statmod,
    validate_appear,
    validate_statmod,
)
from ..registry import register_bot

BOT_ID = "cyclonus_gs_uw06"

ALL_DISPELLABLE_CATEGORIES = [
    "attack_buff", "melee", "melee_buff", "ranged", "ranged_buff",
    "special", "armor_up", "shield", "crit_rate", "crit_damage",
    "power_gain", "heal", "unstoppable", "evade_melee", "evade_ranged",
]


def _make_gray_counter(mod_id: str, appr_id: str, label: str, pua_icon: str, max_stacks: int):
    appr = make_statmod_appearance(
        appr_id=appr_id,
        callout_text=label,
        desc=f"{label} 蓄能计数",
        pua_icon=pua_icon,
        color=AbilityColor.GRAY_COOLDOWN,
        show_callout=False,
    )
    mod = {
        "id": mod_id,
        "t": "passive",
        "tm": "",
        "tr": [],
        "uit": [],
        "pri": 0,
        "trm": 0.0,
        "trs": "",
        "trr": "repeat",
        "c": 1.0,
        "m": 0.0,
        "d": -1.0,
        "s": "stack",
        "ta": "self",
        "mt": "buff",
        "v": "",
        "ms": "",
        "st": max_stacks,
        "g": mod_id,
        "gc": 0.0,
        "gcv": "",
        "rcv": "",
        "ti": 0,
        "a": [appr_id],
        "au": [],
        "rh": 0.0,
        "ra": 0.0,
    }
    validate_appear(appr)
    validate_statmod(mod)
    return {mod_id: mod}, {appr_id: appr}


@register_bot(BOT_ID, name_zh="狂飙", desc="战术系，黑暗能量/黑暗场脉冲反制霸体、训诫三段蓄力、SP1破防与SP2不可防御")
def build_cyclonus_abilities(base_hp: float = 32000.0, base_atk: float = 2950.0):
    mods = {}
    appears = {}
    buffs = {}

    # 1. 被动 黑暗能量: 填满一格能量获得 1 层黑暗能量 (+30% ATK, 6s, 上限3层)
    m_dark_pwr, a_dark_pwr = make_attack_boost_statmod(
        mod_id="cyclonus_dark_energy_power_fill",
        duration=6.0,
        attack_bonus=0.30,
        chance=1.0,
        trigger="",
        trigger_scope="",
        appr_id="appr_cyclonus_dark_energy",
        callout_text="黑暗能量",
        show_callout=True,
        pua_icon="\uE90A",
        color_hex=AbilityColor.DARK_PURPLE_SPECIAL_TC,
        gradient_bottom=AbilityColor.DARK_PURPLE_SPECIAL_GB,
        stackable=True,
        max_stacks=3,
    )
    m_dark_pwr["cyclonus_dark_energy_power_fill"]["s"] = "stack"
    m_dark_pwr["cyclonus_dark_energy_power_fill"]["g"] = "attack_buff"
    validate_statmod(m_dark_pwr["cyclonus_dark_energy_power_fill"])
    mods.update(m_dark_pwr)
    appears.update(a_dark_pwr)

    # 2. 被动 黑暗场 + 觉醒 黑暗奴役: 黑暗燃烧即时伤害 (20% * 2.2 = 44% ATK) 与红字呼出
    dark_burn_dmg = float(round(base_atk * 0.44, 2))
    m_dmg, _ = make_direct_dmg_statmod(
        mod_id="cyclonus_dark_burn_dmg",
        dmg=dark_burn_dmg,
        chance=1.0,
        trigger="",
        trigger_scope="",
        buff_id="dmg_burn",
    )
    mods.update(m_dmg)

    appr_dark_burn = make_statmod_appearance(
        appr_id="appr_cyclonus_dark_burn",
        callout_text="黑暗燃烧",
        desc="黑暗场脉冲造成的黑暗燃烧即时伤害",
        pua_icon="\uE41D",
        color=AbilityColor.RED_DEBUFF,
        show_callout=True,
    )
    appears["appr_cyclonus_dark_burn"] = appr_dark_burn
    mod_dark_callout = {
        "id": "cyclonus_dark_burn_callout",
        "t": "passive",
        "tm": "",
        "tr": [],
        "uit": [],
        "pri": 0,
        "trm": 0.0,
        "trs": "",
        "trr": "repeat",
        "c": 1.0,
        "m": 0.0,
        "d": 0.5,
        "s": "none",
        "ta": "opponent",
        "mt": "debuff",
        "v": "",
        "ms": "",
        "st": 1,
        "g": "cyclonus_dark_burn_callout",
        "gc": 0.0,
        "gcv": "",
        "rcv": "",
        "ti": 0,
        "a": ["appr_cyclonus_dark_burn"],
        "au": [],
        "rh": 0.0,
        "ra": 0.0,
    }
    validate_statmod(mod_dark_callout)
    mods["cyclonus_dark_burn_callout"] = mod_dark_callout

    # 黑暗场驱散: 70% 概率驱散 1 个增益 (对手不可阻挡时 100%, 对手侧红字“驱散”)
    m_null, a_null = make_nullify_statmod(
        mod_id="cyclonus_dark_field_nullify",
        target_categories=list(ALL_DISPELLABLE_CATEGORIES),
        max_stacks_per_cat=1,
        chance=1.0,
        trigger="",
        trigger_scope="",
        appr_id="appr_cyclonus_nullify",
        callout_text="驱散",
        color_hex=AbilityColor.RED_DEBUFF_TC,
        gradient_bottom=AbilityColor.RED_DEBUFF_GB,
    )
    mods.update(m_null)
    appears.update(a_null)

    # 黑暗场反制霸体前冲: 1.5s 眩晕
    m_stun, a_stun = make_stun_statmod(
        mod_id="cyclonus_unstoppable_counter_stun",
        duration=1.5,
        chance=1.0,
        trigger="",
        trigger_scope="",
        appr_id="appr_cyclonus_stun",
        callout_text="眩晕",
        target_actor="opponent",
    )
    mods.update(m_stun)
    appears.update(a_stun)

    # 3. 觉醒 黑暗奴役: 黑暗燃烧伤害提升 120% (无战斗常驻图标，C 计入 2.20 倍率)
    mod_sig = {
        "id": "cyclonus_sig_dark_slavery",
        "t": "passive",
        "tm": "",
        "tr": [],
        "uit": [],
        "pri": 0,
        "trm": 0.0,
        "trs": "",
        "trr": "repeat",
        "c": 1.0,
        "m": 1.20,
        "d": -1.0,
        "s": "none",
        "ta": "self",
        "mt": "buff",
        "v": "",
        "ms": "",
        "st": 1,
        "g": "cyclonus_sig_dark_slavery",
        "gc": 0.0,
        "gcv": "",
        "rcv": "",
        "ti": 0,
        "a": [],
        "au": [],
        "rh": 0.0,
        "ra": 0.0,
    }
    validate_statmod(mod_sig)
    mods["cyclonus_sig_dark_slavery"] = mod_sig

    # 4. SP1 护甲穿透 100% (C on_special_state + armor_penetration=1.0)
    appr_sp1 = make_statmod_appearance(
        appr_id="appr_cyclonus_sp1_armor_pierce",
        callout_text="护甲穿透",
        desc="SP1 100% 护甲穿透",
        pua_icon="\uE409",
        color=AbilityColor.ORANGE_DAMAGE,
        show_callout=True,
    )
    appears["appr_cyclonus_sp1_armor_pierce"] = appr_sp1
    mod_sp1 = {
        "id": "cyclonus_sp1_armor_pierce",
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
        "d": 2.5,
        "s": "none",
        "ta": "self",
        "mt": "buff",
        "v": "",
        "ms": "",
        "st": 1,
        "g": "cyclonus_sp1_armor_pierce",
        "gc": 0.0,
        "gcv": "",
        "rcv": "",
        "ti": 0,
        "a": ["appr_cyclonus_sp1_armor_pierce"],
        "au": [],
        "rh": 0.0,
        "ra": 0.0,
    }
    validate_statmod(mod_sp1)
    mods["cyclonus_sp1_armor_pierce"] = mod_sp1

    # 5. SP2 不可防御: 最后一击不可防御 (C on_unblockable_check 驱动)
    appr_sp2 = make_statmod_appearance(
        appr_id="appr_cyclonus_sp2_unblockable",
        callout_text="不可防御",
        desc="SP2 最后一击不可防御",
        pua_icon="\uE41F",
        color=AbilityColor.ORANGE_DAMAGE,
        show_callout=True,
    )
    appears["appr_cyclonus_sp2_unblockable"] = appr_sp2
    mod_sp2 = {
        "id": "cyclonus_sp2_unblockable",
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
        "d": 2.5,
        "s": "none",
        "ta": "self",
        "mt": "buff",
        "v": "",
        "ms": "",
        "st": 1,
        "g": "cyclonus_sp2_unblockable",
        "gc": 0.0,
        "gcv": "",
        "rcv": "",
        "ti": 0,
        "a": ["appr_cyclonus_sp2_unblockable"],
        "au": [],
        "rh": 0.0,
        "ra": 0.0,
    }
    validate_statmod(mod_sp2)
    mods["cyclonus_sp2_unblockable"] = mod_sp2

    # 6. 训诫1 (0xE507): 受近战击中 1~4 灰标计数 -> 5 次获得蓝色 28% 抗性增益 (9s)
    m_d1c, a_d1c = _make_gray_counter("cyclonus_disc1_counter", "appr_cyclonus_disc1_counter", "训诫1", "\uE507", 5)
    mods.update(m_d1c)
    appears.update(a_d1c)

    appr_d1 = make_statmod_appearance(
        appr_id="appr_cyclonus_disc1_resistance",
        callout_text="抗性",
        desc="训诫1：降低受到伤害 28%",
        pua_icon="\uE507",
        color=AbilityColor.BLUE_DEFENSE,
        show_callout=True,
    )
    appears["appr_cyclonus_disc1_resistance"] = appr_d1
    mod_d1 = {
        "id": "cyclonus_disc1_resistance",
        "t": "passive",
        "tm": "",
        "tr": [],
        "uit": [],
        "pri": 0,
        "trm": 0.0,
        "trs": "",
        "trr": "repeat",
        "c": 1.0,
        "m": 0.28,
        "d": 9.0,
        "s": "none",
        "ta": "self",
        "mt": "buff",
        "v": "",
        "ms": "",
        "st": 1,
        "g": "cyclonus_disc1_resistance",
        "gc": 0.0,
        "gcv": "",
        "rcv": "",
        "ti": 0,
        "a": ["appr_cyclonus_disc1_resistance"],
        "au": [],
        "rh": 0.0,
        "ra": 0.0,
    }
    validate_statmod(mod_d1)
    mods["cyclonus_disc1_resistance"] = mod_d1

    # 7. 训诫2 (0xE41B): 远程普攻命中 1~5 灰标计数 -> 6 次获得橙色 +25% 伤害/+40% 射速远程增益 (7s)
    m_d2c, a_d2c = _make_gray_counter("cyclonus_disc2_counter", "appr_cyclonus_disc2_counter", "训诫2", "\uE41B", 6)
    mods.update(m_d2c)
    appears.update(a_d2c)

    m_d2, a_d2 = make_ranged_boost_statmod(
        mod_id="cyclonus_disc2_ranged_buff",
        duration=7.0,
        damage_bonus=0.25,
        speed_bonus=0.40,
        trigger="",
        trigger_scope="",
        appr_id="appr_cyclonus_disc2_ranged",
        callout_text="远程增益",
        show_callout=True,
        pua_icon="\uE41B",
    )
    mods.update(m_d2)
    appears.update(a_d2)

    # 8. 训诫3 (0xE412): 近战命中 1~9 灰标计数 -> 10 次获得橙色 +25% 近战增益 (7s)
    m_d3c, a_d3c = _make_gray_counter("cyclonus_disc3_counter", "appr_cyclonus_disc3_counter", "训诫3", "\uE412", 10)
    mods.update(m_d3c)
    appears.update(a_d3c)

    m_d3, a_d3 = make_attack_boost_statmod(
        mod_id="cyclonus_disc3_melee_buff",
        duration=7.0,
        attack_bonus=0.25,
        chance=1.0,
        trigger="",
        trigger_scope="",
        appr_id="appr_cyclonus_disc3_melee",
        callout_text="近战增益",
        show_callout=True,
        pua_icon="\uE412",
        stackable=False,
        max_stacks=1,
    )
    m_d3["cyclonus_disc3_melee_buff"]["t"] = "passive"
    m_d3["cyclonus_disc3_melee_buff"]["g"] = "melee_buff"
    validate_statmod(m_d3["cyclonus_disc3_melee_buff"])
    mods.update(m_d3)
    appears.update(a_d3)

    # 9. SP3 黑暗场: 获得黑暗能量并在 10s 内每秒释放 1 次黑暗场脉冲 (由 C 驱动，不额外显示黑暗场图标)
    statmod_sp3 = {
        "id": "cyclonus_sp3_dark_field",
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
        "d": 10.0,
        "s": "none",
        "ta": "self",
        "mt": "buff",
        "v": "",
        "ms": "",
        "st": 1,
        "g": "cyclonus_sp3_dark_field",
        "gc": 0.0,
        "gcv": "",
        "rcv": "",
        "ti": 0,
        "a": [],
        "au": [],
        "rh": 0.0,
        "ra": 0.0,
    }
    validate_statmod(statmod_sp3)
    mods["cyclonus_sp3_dark_field"] = statmod_sp3

    return mods, appears, buffs

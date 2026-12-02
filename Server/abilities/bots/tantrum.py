#!/usr/bin/env python3
"""
Bot Ability Implementation: 野牛 (Tantrum)
=========================================
Bot ID: tantrum_gs_kabam
阵营: 霸天虎 (Decepticon) | 职业: 格斗系 (Brawler)

【官方技能真理源对照 (Server/tftf_database.db)】：
-----------------------------------------------------------------------------
1. [被动 - 不可阻挡] (pua_icon: 0xe915)
   - 进入防御状态 1.5 秒后，获得 4.5 秒不可阻挡增益 (灰色 1.5s 后变黄色)
   - 每多 1 个近战增益，充能时间减少 8% (10 层 -> 0.3 秒)
2. [被动 - 近战增益] (pua_icon: 0xe412)
   - 前冲时 100% 获得 1 层近战增益 (+24% 近战伤害, 无倒计时, max 10 层)
   - 若后闪且身上没有不可阻挡状态，则失去所有近战增益
3. [被动 - 天然护甲] (无图标)
   - +10% 永久护甲增益，无图标，不可被破甲移除
4. [觉醒 - 狂暴] (pua_icon: 0xe951)
   - 获得 3 个近战增益后触发狂暴 (6 秒)：+70% 暴击几率，20% 概率不可阻挡，
     净化所有伤害减益，狂暴期间免疫施加任何伤害减益 (仅显示橙色 E951，不出黄暴击图标)
5. [SP1 - 燃烧] (pua_icon: 0xe41d)
   - 每个近战增益 +10% 概率施加 1 层 4 秒 70% ATK 燃烧 (无近战增益不施加)
6. [SP2 - 眩晕] (pua_icon: 0xe605)
   - 每个近战增益 +10% 概率施加 3 秒眩晕 (无近战增益不施加)
7. [SP3 - 不可阻挡 & 近战增益] (pua_icon: 0xe915 / 0xe412)
   - 技能结束后获得 7.5 秒不可阻挡增益 + 3 层 24% 近战增益 (无倒计时, max 10 层)
-----------------------------------------------------------------------------
"""

from ..core import (
    AbilityColor,
    make_attack_boost_statmod,
    make_burn_statmod,
    make_stun_statmod,
    make_unstoppable_statmod,
    validate_color_code,
    validate_statmod,
    validate_appear,
)
from ..registry import register_bot

BOT_ID = "tantrum_gs_kabam"


@register_bot(BOT_ID, name_zh="野牛", desc="格斗系狂暴冲锋者，防御蓄力爆发霸体，前冲叠加巨额近战伤害，天然重甲")
def build_tantrum_abilities(base_hp: float = 36000.0, base_atk: float = 2150.0):
    mods = {}
    appears = {}

    # 1a. 防御蓄力 (灰色 0xe915，由 C 按近战增益层数动态覆盖时长)
    validate_color_code(AbilityColor.GRAY_COOLDOWN_TC, "tantrum_charge_tc")
    validate_color_code(AbilityColor.GRAY_COOLDOWN_GB, "tantrum_charge_gb")
    appr_charge = {
        "id": "appr_tantrum_block_charge",
        "a": "",
        "s": "",
        "l": "坚守防御蓄力获得不可阻挡",
        "ss": "不可阻挡充能",
        "t": "\uE915",
        "f": "",
        "st": "",
        "ps": "不可阻挡充能",
        "pl": "蓄力中",
        "tc": AbilityColor.GRAY_COOLDOWN_TC,
        "gt": AbilityColor.GRAY_COOLDOWN_TC,
        "gb": AbilityColor.GRAY_COOLDOWN_GB,
    }
    validate_appear(appr_charge)
    appears["appr_tantrum_block_charge"] = appr_charge

    mod_charge = {
        "id": "tantrum_block_charge",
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
        "d": 1.5,
        "s": "none",
        "ta": "self",
        "mt": "buff",
        "v": "",
        "ms": "",
        "st": 1,
        "g": "tantrum_charge",
        "gc": 0.0,
        "gcv": "",
        "rcv": "",
        "ti": 0,
        "a": ["appr_tantrum_block_charge"],
        "au": [],
        "rh": 0.0,
        "ra": 0.0,
    }
    validate_statmod(mod_charge)
    mods["tantrum_block_charge"] = mod_charge

    # 1b. 黄色不可阻挡 (防御 4.5s / 狂暴 6.0s 通过 override_dur 共用)
    m_unstop, a_unstop = make_unstoppable_statmod(
        mod_id="tantrum_block_unstoppable",
        duration=4.5,
        trigger="",
        trigger_scope="",
        appr_id="appr_tantrum_block_unstoppable",
        callout_text="不可阻挡",
        show_callout=True,
        pua_icon="\uE915",
        color_hex=AbilityColor.YELLOW_STATUS_TC,
        gradient_bottom=AbilityColor.YELLOW_STATUS_GB,
    )
    mods.update(m_unstop)
    appears.update(a_unstop)

    # 2. 前冲近战增益：前冲 100% 得 1 层 +24% 近战增益 (无倒计时, max 10 层)
    m_dash, a_dash = make_attack_boost_statmod(
        mod_id="tantrum_dash_melee_buff",
        duration=-1.0,
        attack_bonus=0.24,
        chance=1.0,
        trigger="",
        trigger_scope="",
        appr_id="appr_tantrum_dash_melee_buff",
        callout_text="近战增益",
        show_callout=True,
        pua_icon="\uE412",
        stackable=True,
        max_stacks=10,
    )
    m_dash["tantrum_dash_melee_buff"]["t"] = "passive"
    m_dash["tantrum_dash_melee_buff"]["g"] = "melee_buff"
    m_dash["tantrum_dash_melee_buff"]["s"] = "stack"
    validate_statmod(m_dash["tantrum_dash_melee_buff"])
    mods.update(m_dash)
    appears.update(a_dash)

    # 3. 天然护甲：+10% 永久护甲，无图标，不可被破甲移除 (t="passive" 避开原生 armor_break 移除)
    mod_innate = {
        "id": "tantrum_innate_armor",
        "t": "passive",
        "tm": "",
        "tr": ["always"],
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
        "g": "innate_armor",
        "gc": 0.0,
        "gcv": "",
        "rcv": "",
        "ti": 0,
        "a": [],
        "au": [],
        "rh": 0.0,
        "ra": 0.0,
    }
    validate_statmod(mod_innate)
    mods["tantrum_innate_armor"] = mod_innate

    # 4. 觉醒 狂暴 (Frenzy): 仅显示橙色 E951 图标，+70% 暴击几率在 C on_crit_chance_mod 结算
    validate_color_code(AbilityColor.ORANGE_DAMAGE_TC, "tantrum_frenzy_tc")
    validate_color_code(AbilityColor.ORANGE_DAMAGE_GB, "tantrum_frenzy_gb")
    appr_frenzy = {
        "id": "appr_tantrum_sig_frenzy",
        "a": "狂暴",
        "s": "",
        "l": "获得70%暴击几率并净化与免疫伤害减益持续6秒",
        "ss": "狂暴",
        "t": "\uE951",
        "f": "",
        "st": "狂暴",
        "ps": "狂暴",
        "pl": "狂暴生效中",
        "tc": AbilityColor.ORANGE_DAMAGE_TC,
        "gt": AbilityColor.ORANGE_DAMAGE_TC,
        "gb": AbilityColor.ORANGE_DAMAGE_GB,
    }
    validate_appear(appr_frenzy)
    appears["appr_tantrum_sig_frenzy"] = appr_frenzy
    mod_frenzy = {
        "id": "tantrum_sig_frenzy",
        "t": "passive",
        "tm": "",
        "tr": [],
        "uit": [],
        "pri": 0,
        "trm": 0.0,
        "trs": "",
        "trr": "repeat",
        "c": 1.0,
        "m": 0.70,
        "d": 6.0,
        "s": "none",
        "ta": "self",
        "mt": "buff",
        "v": "",
        "ms": "",
        "st": 1,
        "g": "frenzy",
        "gc": 0.0,
        "gcv": "",
        "rcv": "",
        "ti": 0,
        "a": ["appr_tantrum_sig_frenzy"],
        "au": [],
        "rh": 0.0,
        "ra": 0.0,
    }
    validate_statmod(mod_frenzy)
    mods["tantrum_sig_frenzy"] = mod_frenzy

    # 5. SP1 燃烧：每个近战增益 +10% 概率施加 4s 70% ATK 燃烧
    m_sp1_burn, a_sp1_burn = make_burn_statmod(
        mod_id="tantrum_sp1_burn",
        duration=4.0,
        total_dmg=float(round(base_atk * 0.70)),
        chance=1.0,
        trigger="",
        trigger_scope="",
        appr_id="appr_tantrum_sp1_burn",
        callout_text="燃烧",
        pua_icon="\uE41D",
        stackable=True,
    )
    m_sp1_burn["tantrum_sp1_burn"]["s"] = "stack"
    mods.update(m_sp1_burn)
    appears.update(a_sp1_burn)

    # 6. SP2 眩晕：每个近战增益 +10% 概率施加 3s 眩晕
    m_sp2_stun, a_sp2_stun = make_stun_statmod(
        mod_id="tantrum_sp2_stun",
        duration=3.0,
        chance=1.0,
        trigger="",
        trigger_scope="",
        appr_id="appr_tantrum_sp2_stun",
        callout_text="眩晕",
        pua_icon="\uE605",
    )
    mods.update(m_sp2_stun)
    appears.update(a_sp2_stun)

    # 7a. SP3 不可阻挡：技能结束获得 7.5s 不可阻挡 (由 C 驱动)
    m_sp3_u, a_sp3_u = make_unstoppable_statmod(
        mod_id="tantrum_sp3_unstoppable",
        duration=7.5,
        trigger="",
        trigger_scope="",
        appr_id="appr_tantrum_sp3_unstoppable",
        callout_text="不可阻挡",
        show_callout=True,
        pua_icon="\uE915",
        color_hex=AbilityColor.YELLOW_STATUS_TC,
        gradient_bottom=AbilityColor.YELLOW_STATUS_GB,
    )
    mods.update(m_sp3_u)
    appears.update(a_sp3_u)

    # 7b. SP3 近战增益：技能结束获得 3 层 +24% 近战增益 (无倒计时, max 10 层)
    m_sp3_atk, a_sp3_atk = make_attack_boost_statmod(
        mod_id="tantrum_sp3_melee_buff",
        duration=-1.0,
        attack_bonus=0.24,
        chance=1.0,
        trigger="",
        trigger_scope="",
        appr_id="appr_tantrum_sp3_melee_buff",
        callout_text="近战增益",
        show_callout=True,
        pua_icon="\uE412",
        stackable=True,
        max_stacks=10,
    )
    m_sp3_atk["tantrum_sp3_melee_buff"]["t"] = "passive"
    m_sp3_atk["tantrum_sp3_melee_buff"]["g"] = "melee_buff"
    m_sp3_atk["tantrum_sp3_melee_buff"]["s"] = "stack"
    validate_statmod(m_sp3_atk["tantrum_sp3_melee_buff"])
    mods.update(m_sp3_atk)
    appears.update(a_sp3_atk)

    return mods, appears

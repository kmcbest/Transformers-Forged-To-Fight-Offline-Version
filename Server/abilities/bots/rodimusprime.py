#!/usr/bin/env python3
"""
Bot Ability Implementation: 补天士 / 热破 (Rodimus Prime MP-09)
=================================================================
Bot ID: rodimusprime_gs_mp09
阵营: 汽车人 (Autobot) | 职业: 战术系 (Tactician)

【官方技能真理源对照 (Server/tftf_database.db)】：
-----------------------------------------------------------------------------
1. [被动 - 前冲净化] (无图标):
   前冲时有70%的概率净化补天士身上的一个减益。//无图标，净化成功显示文字“净化！”
2. [被动 - 近战驱散] (0xE950):
   近战组合的最后一击（M2或者L2）命中时：50%概率驱散对方一个近战增益，50%概率驱散对方一个护甲增益
3. [被动 - 重击破甲] (0xE516):
   重击命中时，对方身上有几个增益，就施加几层破甲，每层强度15%，持续7秒。同时移除对方身上所有的护甲增益。
4. [觉醒 - 补天士崛起] (0xE406):
   每失去10%生命值，补天士就会获得1层10%的攻击增益。
5. [SP1 - 驱散 & 护甲增益] (0xE950 / 0xE517):
   技能发动时驱散对手不可阻挡增益（无论是否命中）；技能命中 50% 概率驱散对手 1 个增益；
   技能结束时若对手身上有任何增益，获得 1 层 50% 护甲增益（8秒）。
6. [SP2 - 驱散 & 修复] (0xE950 / 0xE503):
   每1击 100% 概率驱散对手身上 1 个近战增益和 1 个护甲增益；
   若技能发动时生命低于 5%，则在 3 秒内修复最大生命值的 5%。
7. [SP3 - 修复 & 护甲穿透] (0xE503 / 0xE409):
   若技能发动时生命低于 10%，则在 3 秒内修复最大生命值的 10%；100% 护甲穿透。
-----------------------------------------------------------------------------
"""

from ..core import (
    AbilityColor,
    make_armor_break_statmod,
    make_armor_up_statmod,
    make_attack_boost_statmod,
    make_heal_statmod,
    make_nullify_statmod,
    make_statmod_appearance,
    validate_appear,
    validate_statmod,
)
from ..registry import register_bot

BOT_ID = "rodimusprime_gs_mp09"

ALL_DISPELLABLE_CATEGORIES = [
    "attack_buff", "melee", "melee_buff", "ranged", "ranged_buff",
    "special", "armor_up", "shield", "crit_rate", "crit_damage",
    "power_gain", "heal", "unstoppable", "evade_melee", "evade_ranged",
]


@register_bot(BOT_ID, name_zh="补天士", desc="战术系领袖，前冲净化、重击按增益叠破甲清护甲、崛起残血加攻与SP全能驱散护甲修复")
def build_rodimusprime_abilities(base_hp: float = 33000.0, base_atk: float = 3100.0):
    mods = {}
    appears = {}
    buffs = {}

    # 1. 被动 前冲净化 (70% 净化自身一个减益，无图标，仅显示文字“净化！”)
    appr_purify = {
        "id": "appr_rodimus_purify",
        "a": "净化！",
        "s": "",
        "l": "净化负面状态",
        "ss": "净化",
        "t": "",
        "f": "",
        "st": "净化！",
        "ps": "净化",
        "pl": "净化生效",
        "tc": AbilityColor.GREEN_HEALTH_TC,
        "gt": AbilityColor.GREEN_HEALTH_TC,
        "gb": AbilityColor.GREEN_HEALTH_GB,
    }
    statmod_purify = {
        "id": "rodimus_dash_purify",
        "t": "remove",
        "tm": "",
        "tr": [],
        "uit": [],
        "pri": 0,
        "trm": 0.0,
        "trs": "",
        "trr": "repeat",
        "c": 1.0,
        "m": 1.0,
        "d": 0.0,
        "s": "none",
        "ta": "self",
        "mt": "buff",
        "v": "",
        "ms": "",
        "st": 0,
        "g": "",
        "gc": 0.0,
        "gcv": "",
        "rcv": "",
        "ti": 0,
        "a": ["appr_rodimus_purify"],
        "au": [],
        "rh": 0.0,
        "ra": 0.0,
    }
    validate_statmod(statmod_purify)
    validate_appear(appr_purify)
    mods["rodimus_dash_purify"] = statmod_purify
    appears["appr_rodimus_purify"] = appr_purify

    # 2. 被动 近战组合最后一击驱散 (50% 近战增益 + 50% 护甲增益, C 驱动)
    m_null1, a_null1 = make_nullify_statmod(
        mod_id="rodimus_melee_nullify_melee",
        chance=1.0,
        trigger="",
        trigger_scope="",
        appr_id="appr_rodimus_nullify",
        callout_text="驱散",
        target_categories=["melee", "melee_buff", "attack_buff"],
    )
    m_null2, a_null2 = make_nullify_statmod(
        mod_id="rodimus_melee_nullify_armor",
        chance=1.0,
        trigger="",
        trigger_scope="",
        appr_id="appr_rodimus_nullify",
        callout_text="驱散",
        target_categories=["armor_up"],
    )
    mods.update(m_null1)
    mods.update(m_null2)
    appears.update(a_null1)
    appears.update(a_null2)

    # 3. 被动 重击破甲: 对方身上有几个增益就施加几层 15% 破甲 (7s) 并移除全部护甲增益 (C 驱动)
    m_break, a_break = make_armor_break_statmod(
        mod_id="rodimus_heavy_armor_break",
        duration=7.0,
        break_amount=0.15,
        chance=1.0,
        trigger="",
        trigger_scope="",
        appr_id="appr_rodimus_armor_break",
        callout_text="破甲",
        stackable=True,
        max_stacks=20,
    )
    m_break["rodimus_heavy_armor_break"]["s"] = "stack"
    validate_statmod(m_break["rodimus_heavy_armor_break"])
    mods.update(m_break)
    appears.update(a_break)

    # 4. 觉醒 补天士崛起: 每失去 10% 生命值获 1 层 10% 攻击增益 (C 按血线同步)
    m_arise, a_arise = make_attack_boost_statmod(
        mod_id="rodimus_sig_arise_atk",
        duration=-1.0,
        attack_bonus=0.10,
        chance=1.0,
        trigger="",
        trigger_scope="",
        appr_id="appr_rodimus_sig_arise",
        callout_text="攻击增益",
        show_callout=True,
        pua_icon="\uE406",
        stackable=True,
        max_stacks=10,
    )
    m_arise["rodimus_sig_arise_atk"]["t"] = "passive"
    m_arise["rodimus_sig_arise_atk"]["s"] = "stack"
    validate_statmod(m_arise["rodimus_sig_arise_atk"])
    mods.update(m_arise)
    appears.update(a_arise)

    # 5. SP1 驱散 + 结束护甲增益 (50%, 8s)
    m_sp1_null, a_sp1_null = make_nullify_statmod(
        mod_id="rodimus_sp1_nullify",
        target_categories=list(ALL_DISPELLABLE_CATEGORIES),
        max_stacks_per_cat=1,
        chance=1.0,
        trigger="",
        trigger_scope="",
        appr_id="appr_rodimus_sp1_nullify",
        callout_text="驱散",
        pua_icon="\uE950",
    )
    mods.update(m_sp1_null)
    appears.update(a_sp1_null)

    m_sp1_arm, a_sp1_arm = make_armor_up_statmod(
        mod_id="rodimus_sp1_armor_up",
        duration=8.0,
        armor_bonus=0.50,
        chance=1.0,
        trigger="",
        trigger_scope="",
        appr_id="appr_rodimus_sp1_armor_up",
        callout_text="护甲增益",
        pua_icon="\uE517",
        stackable=False,
        max_stacks=1,
    )
    mods.update(m_sp1_arm)
    appears.update(a_sp1_arm)

    # 6. SP2 每击 100% 驱散近战+护甲增益 + 低于 5% 生命时 3s 修复 5% 最大生命值
    m_sp2_null, a_sp2_null = make_nullify_statmod(
        mod_id="rodimus_sp2_nullify",
        target_categories=["melee", "melee_buff", "armor_up"],
        max_stacks_per_cat=1,
        chance=1.0,
        trigger="",
        trigger_scope="",
        appr_id="appr_rodimus_sp2_nullify",
        callout_text="驱散",
        pua_icon="\uE950",
    )
    mods.update(m_sp2_null)
    appears.update(a_sp2_null)

    m_sp2_heal, a_sp2_heal = make_heal_statmod(
        mod_id="rodimus_sp2_repair",
        duration=3.0,
        heal_amount=float(round(base_hp * 0.05, 2)),
        chance=1.0,
        trigger="",
        trigger_scope="",
        appr_id="appr_rodimus_sp2_repair",
        callout_text="修复",
        pua_icon="\uE503",
        stackable=False,
        max_stacks=1,
    )
    mods.update(m_sp2_heal)
    appears.update(a_sp2_heal)

    # 7. SP3 低于 10% 生命时 3s 修复 10% 最大生命值 + 100% 护甲穿透
    m_sp3_heal, a_sp3_heal = make_heal_statmod(
        mod_id="rodimus_sp3_repair",
        duration=3.0,
        heal_amount=float(round(base_hp * 0.10, 2)),
        chance=1.0,
        trigger="",
        trigger_scope="",
        appr_id="appr_rodimus_sp3_repair",
        callout_text="修复",
        pua_icon="\uE503",
        stackable=False,
        max_stacks=1,
    )
    mods.update(m_sp3_heal)
    appears.update(a_sp3_heal)

    appr_sp3_ap = make_statmod_appearance(
        appr_id="appr_rodimus_sp3_armor_pierce",
        callout_text="护甲穿透",
        desc="SP3 100% 护甲穿透",
        pua_icon="\uE409",
        color=AbilityColor.ORANGE_DAMAGE,
        show_callout=True,
    )
    validate_appear(appr_sp3_ap)
    appears["appr_rodimus_sp3_armor_pierce"] = appr_sp3_ap
    mod_sp3_ap = {
        "id": "rodimus_sp3_armor_pierce",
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
        "g": "rodimus_sp3_armor_pierce",
        "gc": 0.0,
        "gcv": "",
        "rcv": "",
        "ti": 0,
        "a": ["appr_rodimus_sp3_armor_pierce"],
        "au": [],
        "rh": 0.0,
        "ra": 0.0,
    }
    validate_statmod(mod_sp3_ap)
    mods["rodimus_sp3_armor_pierce"] = mod_sp3_ap

    return mods, appears, buffs

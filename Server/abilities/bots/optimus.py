#!/usr/bin/env python3
"""
Bot Ability Implementation: G1 擎天柱 (G1 Optimus Prime)
======================================================
Bot ID: fte_optimus_gs_t3
阵营: 汽车人 (Autobot) | 职业: 战术系 (Tactician)

【官方技能真理源对照 (Server/tftf_database.db)】：
-----------------------------------------------------------------------------
1. [被动 - 护甲增益] (pua_icon: 0xe517)
   - 进入格挡姿态 100% 获 2.5s 护甲增益 (基础 16.5%, 每个小队成员额外 +15%)
2. [被动 - 攻击增益] (pua_icon: 0xe406)
   - 发动重击时获 7s 攻击增益 (+28.8%*小队人数, 4人=+115.2%)
3. [SP1 - 攻击增益 & 破甲] (pua_icon: 0xe406 / 0xe516)
   - 激活获 6s +20% 攻击增益；第2与第3击 92% 概率移除 1 层护甲并施加 3.5s 20% 破甲
4. [SP2 - 破甲] (pua_icon: 0xe516)
   - 每一击 92% 概率移除 1 层护甲并施加 6s 35% 破甲
5. [SP3 - 永久破甲] (pua_icon: 0xe516)
   - 最后一击 100% 移除 1 层护甲并施加 35% 永久破甲
6. [觉醒 - 突破口] (Breach, pua_icon: 0xe401)
   - 对手身上有破甲减益时，暴击 100% 造成 4s 140% 攻击力流血
-----------------------------------------------------------------------------
"""

from ..core import (
    AbilityColor,
    make_armor_up_statmod,
    make_armor_break_statmod,
    make_attack_boost_statmod,
    make_bleed_statmod,
    validate_statmod,
)
from ..registry import register_bot

BOT_ID = "fte_optimus_gs_t3"


@register_bot(BOT_ID, name_zh="G1擎天柱", desc="战术系，拥有格挡护甲、多段破甲、攻击增益与破甲暴击流血【突破口】")
def build_optimus_abilities(base_hp: float = 30000.0, base_atk: float = 3000.0):
    mods = {}
    appears = {}

    # 1. 进入格挡姿态 100% 获 16.5% 减伤护甲 2.5s
    m_armor, a_armor = make_armor_up_statmod(
        mod_id="optimus_block_armor",
        duration=2.5,
        armor_bonus=0.165,
        chance=1.0,
        trigger="onPlayerStateEnter",
        trigger_scope="state=Block",
        appr_id="appr_optimus_block_armor",
        callout_text="护甲",
        show_callout=True,
        pua_icon="\uE517",
        color_hex=AbilityColor.BLUE_DEFENSE_TC,
        gradient_bottom=AbilityColor.BLUE_DEFENSE_GB,
        stackable=False,
        max_stacks=1,
    )
    mods.update(m_armor)
    appears.update(a_armor)

    # 2. SP1 后两击 (hit >= 1) 92% 施加 20% 破甲 3.5s (C 驱动)
    m_sp1_break, a_sp1_break = make_armor_break_statmod(
        mod_id="optimus_sp1_armor_break",
        duration=3.5,
        break_amount=0.20,
        chance=1.0,
        trigger="",
        trigger_scope="",
        appr_id="appr_optimus_sp1_armor_break",
        callout_text="破甲",
        show_callout=True,
        pua_icon="\uE516",
        stackable=True,
        max_stacks=10,
    )
    m_sp1_break["optimus_sp1_armor_break"]["s"] = "stack"
    validate_statmod(m_sp1_break["optimus_sp1_armor_break"])
    mods.update(m_sp1_break)
    appears.update(a_sp1_break)

    # 3. SP1 激活 100% 获 6s +20% 攻击增益
    m_sp1_atk, a_sp1_atk = make_attack_boost_statmod(
        mod_id="optimus_sp1_atk_buff",
        duration=6.0,
        attack_bonus=0.20,
        chance=1.0,
        trigger="onSpecial1Activate",
        trigger_scope="",
        appr_id="appr_optimus_sp1_atk_buff",
        callout_text="攻击增益",
        show_callout=True,
        pua_icon="\uE406",
        stackable=True,
        max_stacks=5,
    )
    m_sp1_atk["optimus_sp1_atk_buff"]["s"] = "stack"
    validate_statmod(m_sp1_atk["optimus_sp1_atk_buff"])
    mods.update(m_sp1_atk)
    appears.update(a_sp1_atk)

    # 4. SP2 每一击 92% 施加 35% 破甲 6.0s (C 驱动)
    m_sp2_break, a_sp2_break = make_armor_break_statmod(
        mod_id="optimus_sp2_armor_break",
        duration=6.0,
        break_amount=0.35,
        chance=1.0,
        trigger="",
        trigger_scope="",
        appr_id="appr_optimus_sp2_armor_break",
        callout_text="破甲",
        show_callout=True,
        pua_icon="\uE516",
        stackable=True,
        max_stacks=10,
    )
    m_sp2_break["optimus_sp2_armor_break"]["s"] = "stack"
    validate_statmod(m_sp2_break["optimus_sp2_armor_break"])
    mods.update(m_sp2_break)
    appears.update(a_sp2_break)

    # 5. SP3 最后一击 100% 移除1层护甲并施加 35% 永久破甲 (-1.0, C 驱动)
    m_sp3_break, a_sp3_break = make_armor_break_statmod(
        mod_id="optimus_sp3_armor_break",
        duration=-1.0,
        break_amount=0.35,
        chance=1.0,
        trigger="",
        trigger_scope="",
        appr_id="appr_optimus_sp3_armor_break",
        callout_text="破甲",
        show_callout=True,
        pua_icon="\uE516",
        stackable=True,
        max_stacks=10,
    )
    m_sp3_break["optimus_sp3_armor_break"]["s"] = "stack"
    validate_statmod(m_sp3_break["optimus_sp3_armor_break"])
    mods.update(m_sp3_break)
    appears.update(a_sp3_break)

    # 6. 觉醒【突破口】对手有破甲减益时，暴击 100% 造成 4s 140% ATK 流血 (C 驱动)
    sig_bleed_dmg = float(round(1.40 * base_atk, 2))
    m_sig_bleed, a_sig_bleed = make_bleed_statmod(
        mod_id="optimus_sig_armor_break_bleed",
        duration=4.0,
        total_dmg=sig_bleed_dmg,
        chance=1.0,
        trigger="",
        trigger_scope="",
        appr_id="appr_optimus_sig_armor_break_bleed",
        callout_text="突破口",
        stackable=True,
        pua_icon="\uE401",
    )
    m_sig_bleed["optimus_sig_armor_break_bleed"]["s"] = "stack"
    validate_statmod(m_sig_bleed["optimus_sig_armor_break_bleed"])
    mods.update(m_sig_bleed)
    appears.update(a_sig_bleed)

    # 7. 发动重击时获 7s 攻击增益 (+115.2% ATK = 28.8% * 4 队友, C on_attack_start 驱动)
    m_heavy_atk, a_heavy_atk = make_attack_boost_statmod(
        mod_id="optimus_heavy_atk_buff",
        duration=7.0,
        attack_bonus=1.152,
        chance=1.0,
        trigger="",
        trigger_scope="",
        appr_id="appr_optimus_heavy_atk_buff",
        callout_text="攻击增益",
        show_callout=True,
        pua_icon="\uE406",
        stackable=False,
        max_stacks=1,
    )
    mods.update(m_heavy_atk)
    appears.update(a_heavy_atk)

    return mods, appears

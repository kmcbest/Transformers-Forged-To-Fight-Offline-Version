#!/usr/bin/env python3
"""
Bot Ability Implementation: 猩猩队长 / 原始擎天柱 (Optimus Primal)
=================================================================
Bot ID: optimusprimal_bw_mp32
阵营: 巨无霸 (Maximal) | 职业: 格斗系 (Brawler)

【官方技能真理源对照 (Server/tftf_database.db)】：
-----------------------------------------------------------------------------
1. [被动 - 护甲增益] (pua_icon: 0xe517)
   - 受击时 20% 概率获得 4% 永久护甲增益 (黄图标, max 10 层, 100% 暴击抗性)
   - 没有护甲增益也没有破甲减益时，6 秒后获得 1 层护甲增益
2. [被动 - 近战增益] (pua_icon: 0xe412)
   - 格挡近战攻击时 30% 概率获得 1 层 18% 近战增益，持续 6 秒
3. [被动 - 增益转换] (pua_icon: 0xe412)
   - 发动重击时将所有护甲增益转化为近战增益 (每层 +18% 近战伤害, 6 秒)
4. [觉醒 - 猩猩队长赛高] (pua_icon: 0xe90c)
   - 每层护甲增益减少身上伤害减益有效时间 8%
   - 流血减益在自身过期时修复 5% 最大生命值
5. [SP1 - 血债血偿] (pua_icon: 0xe401)
   - 战斗中受过任何流血减益时，SP1 末击命中施加 4 秒 40% 攻击力流血；
     每多受 1 层流血，流血强度增加 20%
6. [SP2 - 流血] (pua_icon: 0xe401)
   - 除第 1 击外每击 50% 概率施加 5 秒 60% 攻击力流血
7. [SP3 - 野兽战士 & 攻击减益] (pua_icon: 0xe517 / 0xe916)
   - 获 10 层护甲增益 (黄图标)；100% 施加 32 秒 -20% 攻击减益
-----------------------------------------------------------------------------
"""

from ..core import (
    AbilityColor,
    make_armor_up_statmod,
    make_attack_boost_statmod,
    make_bleed_statmod,
    validate_color_code,
    validate_statmod,
    validate_appear,
)
from ..registry import register_bot

BOT_ID = "optimusprimal_bw_mp32"


@register_bot(BOT_ID, name_zh="猩猩队长", desc="巨无霸最高领袖，受创叠加上限10层永久护甲，格挡近战反击增益，重击瞬间全护甲转近战增益")
def build_optimusprimal_abilities(base_hp: float = 33000.0, base_atk: float = 2200.0):
    mods = {}
    appears = {}

    # 1. 被动护甲增益：黄图标 4% 永久护甲 (max 10 层)，由 skill_optimusprimal.c 驱动
    m_arm, a_arm = make_armor_up_statmod(
        mod_id="optimusprimal_passive_armor_up",
        duration=-1.0,
        armor_bonus=0.04,
        chance=1.0,
        trigger="",
        trigger_scope="",
        appr_id="appr_optimusprimal_passive_armor_up",
        callout_text="护甲",
        show_callout=True,
        pua_icon="\uE517",
        color_hex=AbilityColor.YELLOW_STATUS_TC,
        gradient_bottom=AbilityColor.YELLOW_STATUS_GB,
        stackable=True,
        max_stacks=10,
    )
    m_arm["optimusprimal_passive_armor_up"]["s"] = "stack"
    mods.update(m_arm)
    appears.update(a_arm)

    # 2. 格挡近战攻击 -> 18% 近战增益 6s (C 侧限定近战命中结算，避免 buff 双倍或 BUFF 增伤溢出到 SP)
    m_blk, a_blk = make_attack_boost_statmod(
        mod_id="optimusprimal_block_melee_buff",
        duration=6.0,
        attack_bonus=0.18,
        chance=1.0,
        trigger="",
        trigger_scope="",
        appr_id="appr_optimusprimal_block_melee_buff",
        callout_text="近战增益",
        show_callout=True,
        pua_icon="\uE412",
        stackable=True,
        max_stacks=10,
    )
    m_blk["optimusprimal_block_melee_buff"]["t"] = "passive"
    m_blk["optimusprimal_block_melee_buff"]["g"] = "melee_buff"
    m_blk["optimusprimal_block_melee_buff"]["s"] = "stack"
    validate_statmod(m_blk["optimusprimal_block_melee_buff"])
    mods.update(m_blk)
    appears.update(a_blk)

    # 3. 增益转换 -> 重击将每层护甲转化为 18% 近战增益 6s
    m_conv, a_conv = make_attack_boost_statmod(
        mod_id="optimusprimal_convert_melee_buff",
        duration=6.0,
        attack_bonus=0.18,
        chance=1.0,
        trigger="",
        trigger_scope="",
        appr_id="appr_optimusprimal_convert_melee_buff",
        callout_text="近战增益",
        show_callout=True,
        pua_icon="\uE412",
        stackable=True,
        max_stacks=10,
    )
    m_conv["optimusprimal_convert_melee_buff"]["t"] = "passive"
    m_conv["optimusprimal_convert_melee_buff"]["g"] = "melee_buff"
    m_conv["optimusprimal_convert_melee_buff"]["s"] = "stack"
    validate_statmod(m_conv["optimusprimal_convert_melee_buff"])
    mods.update(m_conv)
    appears.update(a_conv)

    # 4. 觉醒：猩猩队长赛高 - 流血过期修复 5% 最大生命 (视觉提示，数值由 skill_heal 精确结算)
    validate_color_code(AbilityColor.GREEN_HEALTH_TC, "primal_sig_heal_tc")
    validate_color_code(AbilityColor.GREEN_HEALTH_GB, "primal_sig_heal_gb")
    appr_heal = {
        "id": "appr_optimusprimal_sig_heal",
        "a": "修复",
        "s": "",
        "l": "流血减益过期后修复5%最大生命值",
        "ss": "赛高修复",
        "t": "\uE503",
        "f": "",
        "st": "修复",
        "ps": "修复",
        "pl": "流血过期修复生效中",
        "tc": AbilityColor.GREEN_HEALTH_TC,
        "gt": AbilityColor.GREEN_HEALTH_TC,
        "gb": AbilityColor.GREEN_HEALTH_GB,
    }
    validate_appear(appr_heal)
    mod_heal = {
        "id": "optimusprimal_sig_heal",
        "t": "passive",
        "tm": "",
        "tr": [],
        "uit": [],
        "pri": 0,
        "trm": 0.0,
        "trs": "",
        "trr": "repeat",
        "c": 1.0,
        "m": 0.05,
        "d": 1.5,
        "s": "none",
        "ta": "self",
        "mt": "buff",
        "v": "",
        "ms": "",
        "st": 1,
        "g": "heal",
        "gc": 0.0,
        "gcv": "",
        "rcv": "",
        "ti": 0,
        "a": ["appr_optimusprimal_sig_heal"],
        "au": [],
        "rh": 0.0,
        "ra": 0.0,
    }
    validate_statmod(mod_heal)
    mods["optimusprimal_sig_heal"] = mod_heal
    appears["appr_optimusprimal_sig_heal"] = appr_heal

    # 5. SP1 血债血偿：最后1击命中施加 4s 40% ATK 流血 (强度按受流血层数+20%/层)
    m_sp1, a_sp1 = make_bleed_statmod(
        mod_id="optimusprimal_sp1_bleed",
        duration=4.0,
        total_dmg=float(round(base_atk * 0.40)),
        chance=1.0,
        trigger="",
        trigger_scope="",
        appr_id="appr_optimusprimal_sp1_bleed",
        callout_text="流血",
        stackable=True,
        pua_icon="\uE401",
    )
    m_sp1["optimusprimal_sp1_bleed"]["s"] = "stack"
    mods.update(m_sp1)
    appears.update(a_sp1)

    # 6. SP2 流血：除第1击外每击 50% 施加 5s 60% ATK 流血
    m_sp2, a_sp2 = make_bleed_statmod(
        mod_id="optimusprimal_sp2_bleed",
        duration=5.0,
        total_dmg=float(round(base_atk * 0.60)),
        chance=1.0,
        trigger="",
        trigger_scope="",
        appr_id="appr_optimusprimal_sp2_bleed",
        callout_text="流血",
        stackable=True,
        pua_icon="\uE401",
    )
    m_sp2["optimusprimal_sp2_bleed"]["s"] = "stack"
    mods.update(m_sp2)
    appears.update(a_sp2)

    # 7. SP3 攻击减益：100% 施加降低对手 20% 攻击力，持续 32s (由 C SP3 状态结算施加)
    validate_color_code(AbilityColor.RED_DEBUFF_TC, "primal_sp3_tc")
    validate_color_code(AbilityColor.RED_DEBUFF_GB, "primal_sp3_gb")
    appr_sp3 = {
        "id": "appr_optimusprimal_sp3_atk_debuff",
        "a": "攻击减益",
        "s": "",
        "l": "降低对手20%攻击力持续32秒",
        "ss": "攻击减益",
        "t": "\uE916",
        "f": "",
        "st": "攻击减益",
        "ps": "攻击减益",
        "pl": "攻击减益生效中",
        "tc": AbilityColor.RED_DEBUFF_TC,
        "gt": AbilityColor.RED_DEBUFF_TC,
        "gb": AbilityColor.RED_DEBUFF_GB,
    }
    validate_appear(appr_sp3)
    mod_sp3 = {
        "id": "optimusprimal_sp3_atk_debuff",
        "t": "attack_debuff",
        "tm": "",
        "tr": [],
        "uit": [],
        "pri": 0,
        "trm": 0.0,
        "trs": "",
        "trr": "repeat",
        "c": 1.0,
        "m": 0.20,
        "d": 32.0,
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
        "a": ["appr_optimusprimal_sp3_atk_debuff"],
        "au": [],
        "rh": 0.0,
        "ra": 0.0,
    }
    validate_statmod(mod_sp3)
    mods["optimusprimal_sp3_atk_debuff"] = mod_sp3
    appears["appr_optimusprimal_sp3_atk_debuff"] = appr_sp3

    return mods, appears

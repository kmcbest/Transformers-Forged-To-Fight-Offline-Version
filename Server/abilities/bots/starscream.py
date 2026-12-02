#!/usr/bin/env python3
"""
Bot Ability Implementation: 红蜘蛛 (Starscream G1)
=================================================
Bot ID: fte_stars_gs_t3
职业: 战术系 (Tactician)

【官方技能真理源对照 (Server/tftf_database.db)】：
-----------------------------------------------------------------------------
1. [被动 - 零射线 / Null Ray] (0xE950):
   基础远程攻击命中时100%概率驱散1个护甲、近战或者攻击增益。成功驱散时造成攻击力95%的即时震击伤害。
2. [被动 - 规避近战重击] (0xE509):
   20%的概率机规避近战重击。//无图标，天然技能，在敌人近战重击即将命中时计算概率
3. [觉醒 - 驱散所有希望] (0xE950):
   远程普通攻击有70%驱散任何类型的增益，除了来自模块或增益道具的增益，每次驱散时造成攻击力95%的即时震击伤害
4. [SP3 - 狡猾的背叛] (0xE950):
   驱散5个任意类型的增益，每次驱散造成攻击力95%的即时震击伤害。
5. [被动 - 暴击几率] (0xE40D):
   远程普通攻击暴击几率提升40%
6. [SP1 - 远程伤害] (0xE41B):
   远程伤害提升70%，远程射速提升40%，持续10秒
7. [SP2 - 破甲] (0xE516):
   最后一击命中时有85%的概率施加70%的破甲减益，持续7秒
8. [被动 - 燃烧] (0xE41D):
   重击命中时有20%几率造成燃烧，施加攻击力40%的伤害，持续4秒。
-----------------------------------------------------------------------------
"""

from ..core import (
    make_armor_break_statmod,
    make_burn_statmod,
    make_crit_rate_statmod,
    make_direct_dmg_statmod,
    make_evade_statmod,
    make_nullify_statmod,
    make_ranged_boost_statmod,
    validate_statmod,
)
from ..registry import register_bot

BOT_ID = "fte_stars_gs_t3"

ALL_DISPELLABLE_CATEGORIES = [
    "attack_buff", "melee", "melee_buff", "ranged", "ranged_buff",
    "special", "armor_up", "shield", "crit_rate", "crit_damage",
    "power_gain", "heal", "unstoppable", "evade_melee", "evade_ranged",
]


@register_bot(BOT_ID, name_zh="红蜘蛛", desc="战术系空中指挥官，零射线驱散震击、远程高暴增伤、SP2破甲与重击燃烧")
def build_starscream_abilities(base_hp: float = 34626.0, base_atk: float = 2859.0):
    mods = {}
    appears = {}
    buffs = {}

    shock_dmg = float(round(base_atk * 0.95, 2))

    # 1. 被动 零射线: 基础远程攻击命中 100% 驱散 1 个护甲/近战/攻击增益 (C 驱动条件与即时伤害)
    m_null, a_null = make_nullify_statmod(
        mod_id="starscream_null_ray_dispel",
        target_categories=["armor_up", "melee", "melee_buff", "attack_buff"],
        max_stacks_per_cat=1,
        chance=1.0,
        trigger="",
        trigger_scope="",
        appr_id="appr_starscream_null_ray",
        callout_text="驱散",
        pua_icon="\uE950",
    )
    mods.update(m_null)
    appears.update(a_null)

    # 驱散成功即时造成 95% ATK 震击伤害 (C 调用 skill_deal_damage)
    m_shock, _ = make_direct_dmg_statmod(
        mod_id="starscream_null_ray_shock_dmg",
        dmg=shock_dmg,
        chance=1.0,
        trigger="",
        trigger_scope="",
        buff_id="dmg_shock",
    )
    mods.update(m_shock)

    # 2. 觉醒 驱散所有希望: 远程普攻 70% 驱散任意战斗增益 (每次造成 95% ATK 震击伤害, C 驱动)
    m_sig_null, a_sig_null = make_nullify_statmod(
        mod_id="starscream_sig_nullify",
        target_categories=list(ALL_DISPELLABLE_CATEGORIES),
        max_stacks_per_cat=1,
        chance=1.0,
        trigger="",
        trigger_scope="",
        appr_id="appr_starscream_sig_nullify",
        callout_text="驱散",
        pua_icon="\uE950",
    )
    mods.update(m_sig_null)
    appears.update(a_sig_null)

    # 3. SP3 狡猾的背叛: 驱散至多 5 个任意类型增益 (每次造成 95% ATK 震击伤害, C 驱动)
    m_sp3_null, a_sp3_null = make_nullify_statmod(
        mod_id="starscream_sp3_nullify",
        target_categories=list(ALL_DISPELLABLE_CATEGORIES),
        max_stacks_per_cat=5,
        chance=1.0,
        trigger="",
        trigger_scope="",
        appr_id="appr_starscream_sp3_nullify",
        callout_text="驱散",
        pua_icon="\uE950",
    )
    mods.update(m_sp3_null)
    appears.update(a_sp3_null)

    # 4. 被动 规避近战重击: 20% 概率规避 (无图标，C on_evade_check 驱动)
    m_evade, _ = make_evade_statmod(
        mod_id="starscream_evade_heavy_melee",
        evade_type="melee",
        duration=0.5,
        chance=0.20,
        trigger="",
        trigger_scope="",
        appr_id="appr_starscream_evade",
        callout_text="",
        show_callout=False,
    )
    m_evade["starscream_evade_heavy_melee"]["a"] = []
    validate_statmod(m_evade["starscream_evade_heavy_melee"])
    mods.update(m_evade)

    # 5. 被动 远程普通攻击暴击几率 +40% (C on_crit_chance_mod atk_level==8 驱动)
    m_rcrit, _ = make_crit_rate_statmod(
        mod_id="starscream_ranged_crit_passive",
        duration=-1.0,
        crit_bonus=0.40,
        chance=1.0,
        trigger="",
        trigger_scope="",
        callout_text="暴击几率",
        pua_icon="\uE40D",
    )
    m_rcrit["starscream_ranged_crit_passive"]["a"] = []
    validate_statmod(m_rcrit["starscream_ranged_crit_passive"])
    mods.update(m_rcrit)

    # 6. SP1 远程伤害 +70%, 射速 +40%, 持续 10 秒 (原生 SP1 激活 + C skill_set_ranged_boost)
    m_sp1_ranged, a_sp1_ranged = make_ranged_boost_statmod(
        mod_id="starscream_sp1_ranged_buff",
        duration=10.0,
        damage_bonus=0.70,
        speed_bonus=0.40,
        trigger="onSpecial1Activate",
        trigger_scope="",
        appr_id="appr_starscream_sp1_ranged",
        callout_text="远程伤害",
        show_callout=True,
        pua_icon="\uE41B",
    )
    mods.update(m_sp1_ranged)
    appears.update(a_sp1_ranged)

    # 7. SP2 最后一击命中 85% 概率施加 70% 破甲, 持续 7 秒 (C 末击判定)
    m_sp2_break, a_sp2_break = make_armor_break_statmod(
        mod_id="starscream_sp2_armor_break",
        duration=7.0,
        break_amount=0.70,
        chance=1.0,
        trigger="",
        trigger_scope="",
        appr_id="appr_starscream_sp2_armor_break",
        callout_text="破甲",
        show_callout=True,
        pua_icon="\uE516",
        stackable=True,
        max_stacks=5,
    )
    m_sp2_break["starscream_sp2_armor_break"]["s"] = "stack"
    validate_statmod(m_sp2_break["starscream_sp2_armor_break"])
    mods.update(m_sp2_break)
    appears.update(a_sp2_break)

    # 8. 被动 重击燃烧: 20% 几率施加 4 秒燃烧 (40% ATK, C 重击命中驱动)
    m_burn, a_burn = make_burn_statmod(
        mod_id="starscream_heavy_burn",
        duration=4.0,
        total_dmg=float(round(base_atk * 0.40, 2)),
        chance=1.0,
        trigger="",
        trigger_scope="",
        callout_text="燃烧",
        stackable=True,
        pua_icon="\uE41D",
    )
    mods.update(m_burn)
    appears.update(a_burn)

    return mods, appears, buffs

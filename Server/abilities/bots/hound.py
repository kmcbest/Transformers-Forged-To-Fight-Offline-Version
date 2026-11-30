#!/usr/bin/env python3
"""
Bot Ability Implementation: 探长 (Hound)
========================================
Bot ID: hound_cin_tlk
阵营: 汽车人 (Autobot) | 职业: 战士系 (Warrior)

【官方技能真理源对照 (来自 character_abilities 数据库)】：
-----------------------------------------------------------------------------
1. [被动 - 弹药种类 / Ammo Type] (pua_icon: 0xe14a):
   - 远程距离按住防御 0.6 秒切换弹药（地狱弹药 ↔ 精准弹药），松开前只切换一次。
2. [被动 - 地狱弹药 / Inferno Ammo] (pua_icon: 0xe41d):
   - 远程暴击命中施加燃烧 (35% ATK, 10s)；远程连射第3发(命中或被防)100%刷新燃烧与流血。
3. [被动 - 精准弹药 / Precision Ammo] (pua_icon: 0xe40d):
   - 远程暴击率 +50%、远程无法被规避；切换时净化目眩/眩晕；第2发60%/第3发80%驱散护盾类增益。
4. [被动 - 暴击伤害] (pua_icon: 0xe906): 对手处于燃烧时被探长暴击击中，+80% 暴击伤害。
5. [被动 - 护甲增益 & 暴击抗性减益] (pua_icon: 0xe517 / 0xe409):
   - 重击命中获得 10% 护甲 (6s, 可叠加)，50% 概率施加暴击抗性减益 (+27.2% 被暴击率, 8s)。
6. [觉醒技 - 战士系芭蕾舞者] (pua_icon: 0xe41b):
   - 极限闪避远程攻击时获得远程增益：+200% 远程伤害 +40% 射速 (5s, 不可叠加可刷新)。
7. [SP1] 精准弹药末击 -> -100% 暴击率减益 (20s)；地狱弹药末击 -> 燃烧 (80% ATK, 8s)。
8. [SP2] 除末击外每击 50% 流血 (40% ATK, 5s)；末击 50% 燃烧 (40% ATK, 5s)。
9. [SP3] 结束获 10% 护甲 (30s) + 对手暴击抗性减益 (+40% 被暴击率, 被对手近战击中后开始 20s 倒计时)。
-----------------------------------------------------------------------------
"""

from ..core import (
    AbilityColor,
    make_statmod_appearance,
    make_armor_up_statmod,
    make_burn_statmod,
    make_bleed_statmod,
    make_ranged_boost_statmod,
    validate_statmod,
)
from ..registry import register_bot

BOT_ID = "hound_cin_tlk"


@register_bot(BOT_ID, name_zh="探长", desc="战士系火力专家，双弹药切换、地狱燃烧刷新、精准破盾必中、燃烧高爆伤与极限闪避远程翻滚")
def build_hound_abilities(base_hp: float = 31000.0, base_atk: float = 2600.0):
    mods = {}
    appears = {}

    # 1. 弹药切换读条图标 (白色 E14A, 0.6s) & 弹药类型提示
    appr_ammo = make_statmod_appearance(
        appr_id="appr_hound_ammo_switch",
        callout_text="切换弹药",
        desc="",
        short_desc="切换弹药",
        pua_icon="\uE14A",
        color={"tc": "FFFFFF", "gt": "FFFFFF", "gb": "CBD5E1"},
        show_callout=False,
        active_desc="按住格挡切换弹药",
    )
    appr_ammo["l"] = ""
    appears["appr_hound_ammo_switch"] = appr_ammo
    mod_ammo = {
        "id": "hound_ammo_switching",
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
        "d": 0.6,
        "s": "none",
        "ta": "self",
        "mt": "buff",
        "v": "",
        "ms": "",
        "st": 1,
        "g": "hound_ammo_sw",
        "gc": 0.0,
        "gcv": "",
        "rcv": "",
        "ti": 0,
        "a": ["appr_hound_ammo_switch"],
        "au": [],
        "rh": 0.0,
        "ra": 0.0,
    }
    validate_statmod(mod_ammo)
    mods["hound_ammo_switching"] = mod_ammo

    appr_inferno_mode = make_statmod_appearance(
        appr_id="appr_hound_inferno_mode",
        callout_text="地狱弹药",
        desc="",
        short_desc="地狱弹药",
        pua_icon="\uE41D",
        color=AbilityColor.ORANGE_DAMAGE,
        show_callout=True,
        active_desc="远程暴击燃烧并刷新DOT",
    )
    appr_inferno_mode["l"] = ""
    appears["appr_hound_inferno_mode"] = appr_inferno_mode
    mod_inferno_mode = {
        "id": "hound_mode_inferno",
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
        "d": -1.0,
        "s": "none",
        "ta": "self",
        "mt": "buff",
        "v": "",
        "ms": "",
        "st": 1,
        "g": "hound_ammo_mode",
        "gc": 0.0,
        "gcv": "",
        "rcv": "",
        "ti": 0,
        "a": ["appr_hound_inferno_mode"],
        "au": [],
        "rh": 0.0,
        "ra": 0.0,
    }
    validate_statmod(mod_inferno_mode)
    mods["hound_mode_inferno"] = mod_inferno_mode

    appr_prec_mode = make_statmod_appearance(
        appr_id="appr_hound_precision_mode",
        callout_text="精准弹药",
        desc="",
        short_desc="精准弹药",
        pua_icon="\uE40D",
        color=AbilityColor.YELLOW_STATUS,
        show_callout=True,
        active_desc="远程+50%暴击/不可规避/驱散护盾",
    )
    appr_prec_mode["l"] = ""
    appears["appr_hound_precision_mode"] = appr_prec_mode
    mod_prec_mode = {
        "id": "hound_mode_precision",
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
        "d": -1.0,
        "s": "none",
        "ta": "self",
        "mt": "buff",
        "v": "",
        "ms": "",
        "st": 1,
        "g": "hound_ammo_mode",
        "gc": 0.0,
        "gcv": "",
        "rcv": "",
        "ti": 0,
        "a": ["appr_hound_precision_mode"],
        "au": [],
        "rh": 0.0,
        "ra": 0.0,
    }
    validate_statmod(mod_prec_mode)
    mods["hound_mode_precision"] = mod_prec_mode

    # 2. 地狱弹药燃烧 (35% ATK, 10s) & SP1 燃烧 (80% ATK, 8s) & SP2 燃烧 (40% ATK, 5s)
    m_inf_burn, a_inf_burn = make_burn_statmod(
        mod_id="hound_inferno_burn",
        duration=10.0,
        total_dmg=float(round(base_atk * 0.35)),
        chance=1.0,
        trigger="",
        trigger_scope="",
        appr_id="appr_hound_inferno_burn",
        callout_text="燃烧",
        pua_icon="\uE41D",
        stackable=True,
        max_stacks=5,
    )
    mods.update(m_inf_burn)
    appears.update(a_inf_burn)

    m_sp1_burn, a_sp1_burn = make_burn_statmod(
        mod_id="hound_sp1_burn",
        duration=8.0,
        total_dmg=float(round(base_atk * 0.80)),
        chance=1.0,
        trigger="",
        trigger_scope="",
        appr_id="appr_hound_sp1_burn",
        callout_text="燃烧",
        pua_icon="\uE41D",
        stackable=True,
        max_stacks=5,
    )
    mods.update(m_sp1_burn)
    appears.update(a_sp1_burn)

    m_sp2_burn, a_sp2_burn = make_burn_statmod(
        mod_id="hound_sp2_burn",
        duration=5.0,
        total_dmg=float(round(base_atk * 0.40)),
        chance=1.0,
        trigger="",
        trigger_scope="",
        appr_id="appr_hound_sp2_burn",
        callout_text="燃烧",
        pua_icon="\uE41D",
        stackable=True,
        max_stacks=5,
    )
    mods.update(m_sp2_burn)
    appears.update(a_sp2_burn)

    # 3. SP2 流血 (40% ATK, 5s)
    m_sp2_bleed, a_sp2_bleed = make_bleed_statmod(
        mod_id="hound_sp2_bleed",
        duration=5.0,
        total_dmg=float(round(base_atk * 0.40)),
        chance=1.0,
        trigger="",
        trigger_scope="",
        appr_id="appr_hound_sp2_bleed",
        callout_text="流血",
        pua_icon="\uE401",
        stackable=True,
    )
    mods.update(m_sp2_bleed)
    appears.update(a_sp2_bleed)

    # 4. 觉醒技 战士系芭蕾舞者 (+200% 远程伤害, +40% 射速, 5s)
    m_rng_boost, a_rng_boost = make_ranged_boost_statmod(
        mod_id="hound_sig_ranged_boost",
        duration=5.0,
        damage_bonus=2.00,
        speed_bonus=0.40,
        trigger="",
        trigger_scope="",
        appr_id="appr_hound_sig_ranged",
        callout_text="战士系芭蕾舞者",
        pua_icon="\uE41B",
        color_hex=AbilityColor.ORANGE_DAMAGE_TC,
        gradient_bottom=AbilityColor.ORANGE_DAMAGE_GB,
    )
    mods.update(m_rng_boost)
    appears.update(a_rng_boost)

    # 5. 重击/SP3 护甲增益 (+10%, 6s/30s, 可叠加)
    m_arm, a_arm = make_armor_up_statmod(
        mod_id="hound_armor_up",
        duration=6.0,
        armor_bonus=0.10,
        chance=1.0,
        trigger="",
        trigger_scope="",
        appr_id="appr_hound_armor_up",
        callout_text="护甲增益",
        pua_icon="\uE517",
        stackable=True,
        max_stacks=10,
    )
    mods.update(m_arm)
    appears.update(a_arm)

    # 6. 暴击抗性减益 (重击 +27.2% 被暴击率 8s; SP3 +40% 被暴击率 永久/20s)
    appr_cr_deb = make_statmod_appearance(
        appr_id="appr_hound_crit_res_debuff",
        callout_text="暴击抗性减益",
        desc="",
        short_desc="暴击抗性减益",
        pua_icon="\uE409",
        color=AbilityColor.RED_DEBUFF,
        show_callout=True,
        active_desc="被暴击几率提升",
    )
    appr_cr_deb["l"] = ""
    appears["appr_hound_crit_res_debuff"] = appr_cr_deb
    mod_heavy_cr = {
        "id": "hound_heavy_crit_res_debuff",
        "t": "crit_resistance",
        "tm": "",
        "tr": [],
        "uit": [],
        "pri": 0,
        "trm": 0.0,
        "trs": "",
        "trr": "repeat",
        "c": 1.0,
        "m": -0.272,
        "d": 8.0,
        "s": "stack",
        "ta": "opponent",
        "mt": "debuff",
        "v": "",
        "ms": "",
        "st": 5,
        "g": "hound_crit_res",
        "gc": 0.0,
        "gcv": "",
        "rcv": "",
        "ti": 0,
        "a": ["appr_hound_crit_res_debuff"],
        "au": [],
        "rh": 0.0,
        "ra": 0.0,
    }
    validate_statmod(mod_heavy_cr)
    mods["hound_heavy_crit_res_debuff"] = mod_heavy_cr

    mod_sp3_cr = dict(mod_heavy_cr)
    mod_sp3_cr["id"] = "hound_sp3_crit_res_debuff"
    mod_sp3_cr["m"] = -0.40
    mod_sp3_cr["d"] = -1.0
    validate_statmod(mod_sp3_cr)
    mods["hound_sp3_crit_res_debuff"] = mod_sp3_cr

    # 7. SP1 精准弹药：-100% 暴击率减益 (20s)
    appr_sp1_cd = make_statmod_appearance(
        appr_id="appr_hound_sp1_crit_debuff",
        callout_text="暴击几率减益",
        desc="",
        short_desc="暴击几率减益",
        pua_icon="\uE40D",
        color=AbilityColor.RED_DEBUFF,
        show_callout=True,
        active_desc="暴击几率降低100%",
    )
    appr_sp1_cd["l"] = ""
    appears["appr_hound_sp1_crit_debuff"] = appr_sp1_cd
    mod_sp1_cd = {
        "id": "hound_sp1_crit_debuff",
        "t": "crit_rate",
        "tm": "",
        "tr": [],
        "uit": [],
        "pri": 0,
        "trm": 0.0,
        "trs": "",
        "trr": "repeat",
        "c": 1.0,
        "m": -1.00,
        "d": 20.0,
        "s": "none",
        "ta": "opponent",
        "mt": "debuff",
        "v": "",
        "ms": "",
        "st": 1,
        "g": "hound_sp1_crit_debuff",
        "gc": 0.0,
        "gcv": "",
        "rcv": "",
        "ti": 0,
        "a": ["appr_hound_sp1_crit_debuff"],
        "au": [],
        "rh": 0.0,
        "ra": 0.0,
    }
    validate_statmod(mod_sp1_cd)
    mods["hound_sp1_crit_debuff"] = mod_sp1_cd

    for a_dict in (a_inf_burn, a_sp1_burn, a_sp2_burn, a_sp2_bleed, a_rng_boost, a_arm):
        for app in a_dict.values():
            app["l"] = ""

    return mods, appears

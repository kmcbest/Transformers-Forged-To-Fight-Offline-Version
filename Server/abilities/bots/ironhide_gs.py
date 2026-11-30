#!/usr/bin/env python3
"""
Bot Ability Implementation: G1 铁皮 (Ironhide G1)
=================================================
Bot ID: ironhide_gs_kabam
阵营: 汽车人 (Autobot) | 职业: 爆破系 (Demolition)

【官方技能真理源对照 (来自 character_abilities 数据库)】：
-----------------------------------------------------------------------------
1. [被动 - 护甲增益] (pua_icon: 0xe517): 开场后获得 5 层护甲增益，每层 4%，持续 10 秒。
2. [被动 - 暴击抗性]: 天然自带 15% 暴击抗性（无图标）。
3. [被动 - 获得护甲 & 刷新增益] (pua_icon: 0xe517):
   - 受击时 30% 概率获得 12% 护甲增益，持续 10 秒。
   - M2 击中对手时若身上护甲少于 5 层，获得 1 层 2% 护甲（10 秒），并刷新身上所有护甲倒计时。
4. [被动 - 近战增益] (pua_icon: 0xe412): 每获得 1 层新的护甲增益，50% 概率获得 1 层 20% 近战增益，持续 8 秒。
5. [被动 - 净化] (pua_icon: 0xe602): 进入格挡状态 1.5 秒，消耗 1 层护甲净化 1 个减益（有减益时生效）。
6. [被动 - 眩晕 & 伤害放大] (pua_icon: 0xe605):
   - 所有特殊攻击最后一击命中时：每层护甲 +10% 几率眩晕 3 秒；造成眩晕则消耗最多 5 层护甲。
   - 重击击中眩晕的对手，额外造成 200% 伤害（无图标直接结算）。
7. [觉醒技 - 三乙基身体] (pua_icon: 0xe911):
   - 生命值跌至 75%、50%、25% 时获得 7.5 秒近战反射增益；未格挡受近战击中时 90% 几率反伤 75% 攻击力。
8. [SP1 - 近战增益] (pua_icon: 0xe412): 结束后获得 1 层 35% 近战增益，持续 10 秒。
9. [SP2 - 不可阻挡 & 护甲增益] (pua_icon: 0xe915 / 0xe517): 结束后获得 7 秒不可阻挡；结束后获得 3 层 4% 护甲，持续 10 秒。
10. [SP3 - 刷新增益 & 减益减弱] (pua_icon: 0xe903): 开始与结束刷新护甲，结束后施加 1 层减益减弱（-10%，上限 4 层）。
-----------------------------------------------------------------------------
"""

from ..core import (
    AbilityColor,
    make_statmod_appearance,
    make_attack_boost_statmod,
    make_armor_up_statmod,
    make_stun_statmod,
    make_unstoppable_statmod,
    validate_statmod,
)
from ..registry import register_bot

BOT_ID = "ironhide_gs_kabam"


@register_bot(BOT_ID, name_zh="G1铁皮", desc="爆破系装甲老兵，开局护甲、受击/M2护甲联动近战、格挡净化、SP护甲眩晕重击暴打与三乙基近战反射")
def build_ironhide_gs_abilities(base_hp: float = 32000.0, base_atk: float = 2400.0):
    mods = {}
    appears = {}

    # 1. 被动开场护甲：开局获得 5 层各 4% 护甲 (由 C 层开局施加 5 层，或单层 4% max_stacks=5)
    m_p_arm, a_p_arm = make_armor_up_statmod(
        mod_id="ironhide_gs_passive_armor_up",
        duration=10.0,
        armor_bonus=0.04,
        chance=1.0,
        trigger="",
        appr_id="appr_ironhide_gs_passive_armor_up",
        callout_text="护甲",
        show_callout=True,
        pua_icon="\uE517",
        stackable=True,
        max_stacks=5,
    )
    mods.update(m_p_arm)
    appears.update(a_p_arm)

    # 2. 受击 30% 护甲 (12%, 10s) & M2 护甲 (2%, 10s)
    m_struck_arm, a_struck_arm = make_armor_up_statmod(
        mod_id="ironhide_gs_struck_armor_up",
        duration=10.0,
        armor_bonus=0.12,
        chance=1.0,
        trigger="",
        appr_id="appr_ironhide_gs_struck_armor_up",
        callout_text="护甲",
        show_callout=True,
        pua_icon="\uE517",
        stackable=True,
        max_stacks=10,
    )
    mods.update(m_struck_arm)
    appears.update(a_struck_arm)

    m_m2_arm, a_m2_arm = make_armor_up_statmod(
        mod_id="ironhide_gs_m2_armor_up",
        duration=10.0,
        armor_bonus=0.02,
        chance=1.0,
        trigger="",
        appr_id="appr_ironhide_gs_m2_armor_up",
        callout_text="护甲",
        show_callout=False,
        pua_icon="\uE517",
        stackable=True,
        max_stacks=5,
    )
    mods.update(m_m2_arm)
    appears.update(a_m2_arm)

    # 3. 天然 15% 暴击抗性 (无图标)
    mod_crit_res = {
        "id": "ironhide_gs_crit_resistance",
        "t": "crit_resistance",
        "tm": "",
        "tr": ["always"],
        "uit": [],
        "pri": 0,
        "trm": 0.0,
        "trs": "",
        "trr": "once",
        "c": 1.0,
        "m": 0.15,
        "d": -1.0,
        "s": "none",
        "ta": "self",
        "mt": "passive",
        "v": "",
        "ms": "",
        "st": 1,
        "g": "crit_resistance",
        "gc": 0.0,
        "gcv": "",
        "rcv": "",
        "ti": 0,
        "a": [],
        "au": [],
        "rh": 0.0,
        "ra": 0.0,
    }
    validate_statmod(mod_crit_res)
    mods["ironhide_gs_crit_resistance"] = mod_crit_res

    # 4. 每获护甲 50% 概率近战增益 (+20%, 8s, 可叠加)
    m_arm_melee, a_arm_melee = make_attack_boost_statmod(
        mod_id="ironhide_gs_armor_melee_buff",
        duration=8.0,
        attack_bonus=0.20,
        chance=1.0,
        trigger="",
        appr_id="appr_ironhide_gs_armor_melee",
        callout_text="近战增益",
        pua_icon="\uE412",
        color_hex=AbilityColor.ORANGE_DAMAGE_TC,
        gradient_bottom=AbilityColor.ORANGE_DAMAGE_GB,
        stackable=True,
        max_stacks=10,
    )
    mods.update(m_arm_melee)
    appears.update(a_arm_melee)

    # 5. 格挡净化提示 (1.5s 倒计时 / 净化提示)
    appr_purify = make_statmod_appearance(
        appr_id="appr_ironhide_gs_purify",
        callout_text="净化",
        desc="",
        short_desc="净化",
        pua_icon="\uE602",
        color=AbilityColor.GREEN_HEALTH,
        show_callout=True,
        active_desc="格挡1.5秒净化减益",
    )
    appr_purify["l"] = ""
    appears["appr_ironhide_gs_purify"] = appr_purify
    mod_purify = {
        "id": "ironhide_gs_block_purify",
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
        "g": "ironhide_gs_purify",
        "gc": 0.0,
        "gcv": "",
        "rcv": "",
        "ti": 0,
        "a": ["appr_ironhide_gs_purify"],
        "au": [],
        "rh": 0.0,
        "ra": 0.0,
    }
    validate_statmod(mod_purify)
    mods["ironhide_gs_block_purify"] = mod_purify

    # 6. SP 末击消耗护甲眩晕 (3s)
    m_stun, a_stun = make_stun_statmod(
        mod_id="ironhide_gs_sp_stun",
        duration=3.0,
        chance=1.0,
        trigger="",
        trigger_scope="",
        appr_id="appr_ironhide_gs_sp_stun",
        callout_text="眩晕",
        pua_icon="\uE605",
    )
    mods.update(m_stun)
    appears.update(a_stun)

    # 7. 觉醒技 - 三乙基身体 (75%/50%/25% 血量触发 7.5s 近战反射)
    appr_reflect = make_statmod_appearance(
        appr_id="appr_ironhide_gs_reflect",
        callout_text="三乙基身体",
        desc="",
        short_desc="近战反射",
        pua_icon="\uE911",
        color=AbilityColor.BLUE_DEFENSE,
        show_callout=True,
        active_desc="受到未格挡近战击中时反射75%攻击力",
    )
    appr_reflect["l"] = ""
    appears["appr_ironhide_gs_reflect"] = appr_reflect
    mod_reflect = {
        "id": "ironhide_gs_sig_melee_reflect",
        "t": "buff",
        "tm": "",
        "tr": [],
        "uit": [],
        "pri": 0,
        "trm": 0.0,
        "trs": "",
        "trr": "repeat",
        "c": 1.0,
        "m": 0.75,
        "d": 7.5,
        "s": "none",
        "ta": "self",
        "mt": "buff",
        "v": "",
        "ms": "",
        "st": 1,
        "g": "ironhide_gs_reflect",
        "gc": 0.0,
        "gcv": "",
        "rcv": "",
        "ti": 0,
        "a": ["appr_ironhide_gs_reflect"],
        "au": [],
        "rh": 0.0,
        "ra": 0.0,
    }
    validate_statmod(mod_reflect)
    mods["ironhide_gs_sig_melee_reflect"] = mod_reflect

    # 8. SP1 近战增益: 结束获得 35% 近战增益 10s
    m_sp1, a_sp1 = make_attack_boost_statmod(
        mod_id="ironhide_sp1_melee_buff",
        duration=10.0,
        attack_bonus=0.35,
        chance=1.0,
        trigger="",
        appr_id="appr_ironhide_sp1_melee_buff",
        callout_text="近战增益",
        show_callout=True,
        pua_icon="\uE412",
    )
    mods.update(m_sp1)
    appears.update(a_sp1)

    # 9. SP2 不可阻挡 (7s) & 护甲增益 (3层各4%, 10s)
    m_sp2_u, a_sp2_u = make_unstoppable_statmod(
        mod_id="ironhide_sp2_unstoppable",
        duration=7.0,
        trigger="",
        appr_id="appr_ironhide_sp2_unstoppable",
        callout_text="不可阻挡",
        show_callout=True,
        pua_icon="\uE915",
    )
    mods.update(m_sp2_u)
    appears.update(a_sp2_u)

    m_sp2_arm, a_sp2_arm = make_armor_up_statmod(
        mod_id="ironhide_sp2_armor_up",
        duration=10.0,
        armor_bonus=0.04,
        chance=1.0,
        trigger="",
        appr_id="appr_ironhide_sp2_armor_up",
        callout_text="护甲",
        show_callout=True,
        pua_icon="\uE517",
        stackable=True,
        max_stacks=3,
    )
    mods.update(m_sp2_arm)
    appears.update(a_sp2_arm)

    # 10. SP3 减益减弱 (-10%, 上限4层, 永久)
    appr_debuff_down = make_statmod_appearance(
        appr_id="appr_ironhide_gs_debuff_down",
        callout_text="减益减弱",
        desc="",
        short_desc="减益减弱",
        pua_icon="\uE903",
        color=AbilityColor.RED_DEBUFF,
        show_callout=True,
        active_desc="施加的减益强度降低10%",
    )
    appr_debuff_down["l"] = ""
    appears["appr_ironhide_gs_debuff_down"] = appr_debuff_down
    mod_debuff_down = {
        "id": "ironhide_gs_sp3_debuff_down",
        "t": "buff",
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
        "s": "stack",
        "ta": "opponent",
        "mt": "debuff",
        "v": "",
        "ms": "",
        "st": 4,
        "g": "ironhide_gs_debuff_down",
        "gc": 0.0,
        "gcv": "",
        "rcv": "",
        "ti": 0,
        "a": ["appr_ironhide_gs_debuff_down"],
        "au": [],
        "rh": 0.0,
        "ra": 0.0,
    }
    validate_statmod(mod_debuff_down)
    mods["ironhide_gs_sp3_debuff_down"] = mod_debuff_down

    for a_dict in (
        a_p_arm, a_struck_arm, a_m2_arm, a_arm_melee, a_stun, a_sp1, a_sp2_u, a_sp2_arm
    ):
        for app in a_dict.values():
            app["l"] = ""

    return mods, appears

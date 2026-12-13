#!/usr/bin/env python3
"""
Bot Ability Implementation: 电影横炮 (Sideswipe ROTF)
======================================================
Bot ID: sideswipe_cin_rotf
阵营: 汽车人 (Autobot) | 职业: 格斗系 (Warrior)

【官方技能真理源对照 (来自 Upstash KV 数据库 sideswipe_cin_rotf, 2026-12-13 13:47:36)】：
-----------------------------------------------------------------------------
1. [觉醒技 - 我真酷 / Damn I'm Good] (category: signature, PUA: 0xE906)
   - 官方描述: "当横炮主动避开敌人的一次特殊攻击时，获得140%暴击伤害增益和100%规避克制，持续8秒 //规避克制E92A红图标同时出现在对手侧，不可叠加，可刷新。闪避特殊技第一次攻击就算。如果在8秒内横炮发动了特殊攻击，则停止倒计时，延续到此次特殊攻击结束后消耗。"
   - 实现方案:
     - sideswipe_cin_sig_cool: tr=[]，duration=8.0s，+140% 暴击伤害，st=1 不可叠加，黄图标 E906；
     - sideswipe_cin_sig_anti_evade: tr=[]，duration=8.0s，挂在对手侧的 100% 规避克制红图标 E92A，st=1；
     - 由 skill_sideswipe_cin.c 在避开敌方特殊技首段时刷新挂载；若 8 秒内发动 SP1/SP2/SP3，
       暂停倒计时延续至 SP 结束瞬间消耗清除。

2. [被动 - 暴击几率增益] (category: passive, PUA: 0xE40D)
   - 官方描述: "L4或M2必定暴击//直接结算，无图标，无callout字"
   - 实现方案:
     由 skill_sideswipe_cin.c on_crit_chance_mod 对 L4 / M2 直接追加 +100% 暴击率（无图标无 callout）。

3. [被动 - 远程规避] (category: passive, PUA: 0xE518)
   - 官方描述: "前冲或重击过程中有35%的概率穿透对方的基础远程和远程重击 // 参考风刃的重击，callout 同\n如果没有触发穿透，则100%的概率触发规避  // callout绿字“规避”"
   - 实现方案:
     由 skill_sideswipe_cin.c on_ranged_pierce_check (35% 穿透) 与 on_evade_check (未穿透 100% 规避) 协同，
     触发规避时附加绿色“规避” Callout (sideswipe_cin_ranged_evade_callout)。

4. [被动 - 流血] (category: passive, PUA: 0xE401)
   - 官方描述: "近战暴击时，有45%的概率施加1层流血，造成攻击力65%的伤害，持续4秒。//包括重击暴击"
   - 实现方案:
     sideswipe_cin_crit_bleed: tr=[]，C 侧近战/重击暴击非格挡时 45% 施加 4.0s 流血 (65% ATK)。

5. [被动 - 暴击伤害] (category: passive, PUA: 0xE906)
   - 官方描述: "对正在流血的对手：所有暴击伤害提升75%  //黄图标，对手有流血时出现，流血完全结束后消失"
   - 实现方案:
     sideswipe_cin_bleed_crit_dmg: tr=[]，C 侧实时同步对手流血状态挂载/移除自身 +75% 暴击伤害黄图标。

6. [被动 - 规避克制] (category: passive, PUA: 0xE92A)
   - 官方描述: "对正在流血的对手：降低75%的规避概率  //红图标在对手侧，对手有流血时出现，流血完全结束后消失，实现方式如漂移，用乘法"
   - 实现方案:
     sideswipe_cin_anti_evade_passive: tr=[]，对手流血期间挂载于对手侧的红色 E92A 常驻图标；
     C 侧 on_anti_evade_check 复用漂移同款 80ms 去重 + 75% 独立压制骰（乘法将对手规避率降至 25%）。

7. [SP1 - 挑斩] (category: sp1)
   - 流血 (PUA: 0xE401): "最后一击100%暴击，并100%几率施加1层流血，在2秒内造成攻击力110%的伤害。"

8. [SP2 - 落日斩] (category: sp2)
   - 流血 (PUA: 0xE401): "所有攻击暴击时100%几率施加流血，在4秒内造成攻击力100%的伤害。"

9. [SP3 - 不羁双刃] (category: sp3)
   - 流血 (PUA: 0xE401): "除最后一击外，每次攻击有60%几率造成流血，施加攻击力30%的伤害，持续2秒\n最后一击必然暴击，命中时施加1层史诗级流血，在10秒内造成攻击力150%的伤害。"
-----------------------------------------------------------------------------
"""

from ..core import (
    AbilityColor,
    make_bleed_statmod,
    make_crit_damage_statmod,
    make_statmod_appearance,
    validate_appear,
    validate_statmod,
)
from ..registry import register_bot

BOT_ID = "sideswipe_cin_rotf"


@register_bot(
    BOT_ID,
    name_zh="电影横炮",
    desc="格斗系双刃近战刺客，闪避敌方特技触发+140%暴伤与100%规避克制(SP期暂停倒计时)、L4/M2必暴、前冲重击穿透规避远程、流血暴伤/75%克规避联动",
)
def build_sideswipe_cin_abilities(base_hp: float = 36098.0, base_atk: float = 3488.0):
    mods = {}
    appears = {}
    buffs = {}

    # 1a. [觉醒技 - 我真酷] 主动避开敌方特殊攻击 -> 自身 +140% 暴击伤害增益 (8s, 不可叠加可刷新, SP期间暂停倒计时并在SP结束后消耗)
    m_cool, a_cool = make_crit_damage_statmod(
        mod_id="sideswipe_cin_sig_cool",
        duration=8.0,
        crit_dmg_bonus=1.40,
        chance=1.0,
        trigger="",
        trigger_scope="",
        appr_id="appr_sideswipe_cin_sig_cool",
        callout_text="暴击伤害增益",
        pua_icon="\uE906",
        color_hex=AbilityColor.YELLOW_STATUS_TC,
        gradient_bottom=AbilityColor.YELLOW_STATUS_GB,
    )
    m_cool["sideswipe_cin_sig_cool"]["st"] = 1
    m_cool["sideswipe_cin_sig_cool"]["g"] = "sideswipe_cin_cool"
    validate_statmod(m_cool["sideswipe_cin_sig_cool"])
    mods.update(m_cool)
    appears.update(a_cool)

    # 1b. [觉醒技 - 我真酷 伴生] 对手侧 100% 规避克制 (红图标 E92A, 8s, 不可叠加可刷新, SP期间暂停倒计时并在SP结束后消耗)
    appr_sig_anti = make_statmod_appearance(
        appr_id="appr_sideswipe_cin_sig_anti_evade",
        callout_text="规避克制",
        desc="规避几率降低100%",
        short_desc="规避克制",
        pua_icon="\uE92A",
        color=AbilityColor.RED_DEBUFF,
        show_callout=True,
    )
    mod_sig_anti = {
        "id": "sideswipe_cin_sig_anti_evade",
        "t": "buff",
        "tm": "",
        "tr": [],
        "uit": [],
        "pri": 0,
        "trm": 0.0,
        "trs": "",
        "trr": "repeat",
        "c": 1.0,
        "m": 1.0,
        "d": 8.0,
        "s": "none",
        "ta": "opponent",
        "mt": "debuff",
        "v": "",
        "ms": "",
        "st": 1,
        "g": "sideswipe_cin_sig_anti",
        "gc": 0.0,
        "gcv": "",
        "rcv": "",
        "ti": 0,
        "a": ["appr_sideswipe_cin_sig_anti_evade"],
        "au": [],
        "rh": 0.0,
        "ra": 0.0,
    }
    validate_statmod(mod_sig_anti)
    validate_appear(appr_sig_anti)
    mods["sideswipe_cin_sig_anti_evade"] = mod_sig_anti
    appears["appr_sideswipe_cin_sig_anti_evade"] = appr_sig_anti

    # 2. [被动 - 远程规避 Callout] 前冲或重击未触发 35% 穿透时，100% 触发绿色“规避” Callout
    appr_ranged_ev = make_statmod_appearance(
        appr_id="appr_sideswipe_cin_ranged_evade",
        callout_text="规避",
        desc="前冲或重击期间规避对手基础远程与远程重击",
        short_desc="远程规避",
        pua_icon="\uE518",
        color=AbilityColor.GREEN_HEALTH,
        show_callout=True,
    )
    mod_ranged_ev = {
        "id": "sideswipe_cin_ranged_evade_callout",
        "t": "evade_ranged",
        "tm": "",
        "tr": [],
        "uit": [],
        "pri": 0,
        "trm": 0.0,
        "trs": "",
        "trr": "repeat",
        "c": 1.0,
        "m": 1.0,
        "d": 0.8,
        "s": "none",
        "ta": "self",
        "mt": "buff",
        "v": "",
        "ms": "",
        "st": 1,
        "g": "sideswipe_cin_ranged_evade",
        "gc": 0.0,
        "gcv": "",
        "rcv": "",
        "ti": 0,
        "a": ["appr_sideswipe_cin_ranged_evade"],
        "au": [],
        "rh": 0.0,
        "ra": 0.0,
    }
    validate_statmod(mod_ranged_ev)
    validate_appear(appr_ranged_ev)
    mods["sideswipe_cin_ranged_evade_callout"] = mod_ranged_ev
    appears["appr_sideswipe_cin_ranged_evade"] = appr_ranged_ev

    # 3. [被动 - 近战暴击流血] 近战暴击(含重击) 45% 施加 65% ATK 4 秒流血
    m_p_bleed, a_p_bleed = make_bleed_statmod(
        mod_id="sideswipe_cin_crit_bleed",
        duration=4.0,
        total_dmg=float(round(base_atk * 0.65, 2)),
        chance=1.0,
        trigger="",
        trigger_scope="",
        appr_id="appr_sideswipe_cin_crit_bleed",
        callout_text="流血",
        stackable=True,
        pua_icon="\uE401",
    )
    mods.update(m_p_bleed)
    appears.update(a_p_bleed)

    # 4. [被动 - 对流血目标暴击伤害 +75%] 黄图标，对手流血期间存在、结束后消失
    m_bleed_cdmg, a_bleed_cdmg = make_crit_damage_statmod(
        mod_id="sideswipe_cin_bleed_crit_dmg",
        duration=-1.0,
        crit_dmg_bonus=0.75,
        chance=1.0,
        trigger="",
        trigger_scope="",
        appr_id="appr_sideswipe_cin_bleed_crit_dmg",
        callout_text="暴击伤害",
        pua_icon="\uE906",
        color_hex=AbilityColor.YELLOW_STATUS_TC,
        gradient_bottom=AbilityColor.YELLOW_STATUS_GB,
    )
    m_bleed_cdmg["sideswipe_cin_bleed_crit_dmg"]["g"] = "sideswipe_cin_bleed_cdmg"
    validate_statmod(m_bleed_cdmg["sideswipe_cin_bleed_crit_dmg"])
    mods.update(m_bleed_cdmg)
    appears.update(a_bleed_cdmg)

    # 5. [被动 - 对流血目标规避克制 -75%] 红图标 E92A 挂在对手侧，对手流血期间存在、结束后消失（乘法实现）
    appr_bleed_anti = make_statmod_appearance(
        appr_id="appr_sideswipe_cin_anti_evade_passive",
        callout_text="规避克制",
        desc="流血期间规避概率降低75%",
        short_desc="规避克制",
        pua_icon="\uE92A",
        color=AbilityColor.RED_DEBUFF,
        show_callout=False,
    )
    mod_bleed_anti = {
        "id": "sideswipe_cin_anti_evade_passive",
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
        "d": -1.0,
        "s": "none",
        "ta": "opponent",
        "mt": "debuff",
        "v": "",
        "ms": "",
        "st": 1,
        "g": "sideswipe_cin_anti_passive",
        "gc": 0.0,
        "gcv": "",
        "rcv": "",
        "ti": 0,
        "a": ["appr_sideswipe_cin_anti_evade_passive"],
        "au": [],
        "rh": 0.0,
        "ra": 0.0,
    }
    validate_statmod(mod_bleed_anti)
    validate_appear(appr_bleed_anti)
    mods["sideswipe_cin_anti_evade_passive"] = mod_bleed_anti
    appears["appr_sideswipe_cin_anti_evade_passive"] = appr_bleed_anti

    # 6. [SP1 - 末击必暴流血] 110% ATK 2 秒流血
    m_sp1_bleed, a_sp1_bleed = make_bleed_statmod(
        mod_id="sideswipe_cin_sp1_bleed",
        duration=2.0,
        total_dmg=float(round(base_atk * 1.10, 2)),
        chance=1.0,
        trigger="",
        trigger_scope="",
        appr_id="appr_sideswipe_cin_sp1_bleed",
        callout_text="流血",
        stackable=True,
        pua_icon="\uE401",
    )
    mods.update(m_sp1_bleed)
    appears.update(a_sp1_bleed)

    # 7. [SP2 - 暴击流血] 所有暴击命中 100% ATK 4 秒流血
    m_sp2_bleed, a_sp2_bleed = make_bleed_statmod(
        mod_id="sideswipe_cin_sp2_bleed",
        duration=4.0,
        total_dmg=float(round(base_atk * 1.00, 2)),
        chance=1.0,
        trigger="",
        trigger_scope="",
        appr_id="appr_sideswipe_cin_sp2_bleed",
        callout_text="流血",
        stackable=True,
        pua_icon="\uE401",
    )
    mods.update(m_sp2_bleed)
    appears.update(a_sp2_bleed)

    # 8a. [SP3 - 过程击流血] 除末击外每击 60% 几率施加 30% ATK 2 秒流血
    m_sp3_multi, a_sp3_multi = make_bleed_statmod(
        mod_id="sideswipe_cin_sp3_bleed_multi",
        duration=2.0,
        total_dmg=float(round(base_atk * 0.30, 2)),
        chance=1.0,
        trigger="",
        trigger_scope="",
        appr_id="appr_sideswipe_cin_sp3_bleed_multi",
        callout_text="流血",
        stackable=True,
        pua_icon="\uE401",
    )
    mods.update(m_sp3_multi)
    appears.update(a_sp3_multi)

    # 8b. [SP3 - 史诗级流血] 末击必暴命中 150% ATK 10 秒流血
    m_sp3_bleed, a_sp3_bleed = make_bleed_statmod(
        mod_id="sideswipe_cin_sp3_bleed",
        duration=10.0,
        total_dmg=float(round(base_atk * 1.50, 2)),
        chance=1.0,
        trigger="",
        trigger_scope="",
        appr_id="appr_sideswipe_cin_sp3_bleed",
        callout_text="流血",
        stackable=True,
        pua_icon="\uE401",
    )
    mods.update(m_sp3_bleed)
    appears.update(a_sp3_bleed)

    return mods, appears, buffs

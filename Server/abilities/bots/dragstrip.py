#!/usr/bin/env python3
"""
Bot Ability Implementation: 抢劫 (Drag Strip)
=============================================
Bot ID: dragstrip_gs_deluxe2016
阵营: 霸天虎 (Decepticon) | 职业: 勇士系 (Warrior, warr)

【新版技能真值对照 (Server/tftf_database.db -> character_abilities)】：
-----------------------------------------------------------------------------
1. [觉醒 - 卑鄙胜者 / Dirty Victory] (\uE906):
   - 过热狂飙: 处于任意过热状态时，暴击伤害提升 20%，且前冲攻击不可防御概率提升至 50%。
   - 得意忘形: 当前生命值百分比高于对手时，获得 1 层 20% 攻击增益 (dragstrip_sig_hp_lead_atk，C 侧显式结算)。
   - 冷却系统爆裂: 在任意过热状态下施放特殊技（主动泄压退出过热）时，本次特殊技伤害额外提升 20%，
     如命中，在技能结束后施加 1 层燃烧，4 秒内造成攻击力 60% 伤害 (dragstrip_sig_burst_burn)。

2. [被动核心 - 远程过热 / Ranged Overheat] (\uE41B):
   - 重击命中后 10 秒内再使用 2 次重击或远程攻击（无论是否命中），进入远程过热（灰标带10s倒计时1~2 -> 红标3）。
   - 期间: 远程与重击伤害 -80%；能量<2格时近战攻击能量功率 +100%；近战暴击 100% 施加 3s 50% ATK 流血。
   - 使用特殊技或被击中时退出。

3. [被动核心 - 近战过热 / Melee Overheat] (\uE412):
   - 累计命中 16 次近战攻击进入近战过热（灰标计数1~15 -> 红标16）。
   - 期间: 近战攻击伤害 -50%；能量<2格时远程与远程重击能量功率 +100%；
     远程与重击伤害 +70%、射速 +30%；重击命中 100% 施加 5s 减速 (\uE952)。
   - 使用特殊技或被击中时退出。

4. [常规被动]:
   - 暴击流血 (\uE401): 近战暴击 35% 概率施加 1 层流血，7 秒造成 40% ATK 伤害。
   - 不可防御 (\uE41F): 前冲攻击 25% 概率不可防御（任意过热且觉醒时 50%；图标在前冲过程中出现，未触发不出现）。

5. [特殊技]:
   - SP1「分身突刺」: 最后一击命中 80% 概率施加流血 (70% ATK, 7s；消耗过热时 100%)；末击 +50% 暴击几率 5s。
   - SP2「引力超载」: 最后一击命中施加 8s 减速 (阻止近/远程规避)；末击 +80% 暴击几率 8s。
   - SP3「极速碾压」: 技能完成施加 2 层流血 (每层 70% ATK, 7s)；100% 能量锁定 5s（过热下发动延至 8s）。
-----------------------------------------------------------------------------
"""

from typing import Dict, Any, Tuple
from ..core import (
    AbilityColor,
    make_attack_boost_statmod,
    make_bleed_statmod,
    make_burn_statmod,
    make_crit_rate_statmod,
    make_power_lock_statmod,
    make_statmod_appearance,
    validate_statmod,
    validate_appear,
    validate_color_code,
)
from ..registry import register_bot

BOT_ID = "dragstrip_gs_deluxe2016"


def _make_overheat_counter(
    mod_id: str,
    appr_id: str,
    label: str,
    desc: str,
    pua_icon: str,
    max_stacks: int,
    duration: float = -1.0,
) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    appr = make_statmod_appearance(
        appr_id=appr_id,
        callout_text=label,
        desc=desc,
        short_desc=label,
        pua_icon=pua_icon,
        color=AbilityColor.GRAY_COOLDOWN,
        show_callout=False,
        active_desc=f"{label}蓄能计数中",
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
        "d": float(duration),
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


def _make_overheat_active(
    mod_id: str,
    appr_id: str,
    label: str,
    desc: str,
    pua_icon: str,
) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    appr = make_statmod_appearance(
        appr_id=appr_id,
        callout_text=label,
        desc=desc,
        short_desc=label,
        pua_icon=pua_icon,
        color=AbilityColor.RED_DEBUFF,
        show_callout=True,
        active_desc=f"{label}生效中",
    )
    mod = {
        "id": mod_id,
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
        "d": -1.0,
        "s": "none",
        "ta": "self",
        "mt": "buff",
        "v": "",
        "ms": "",
        "st": 1,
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


def _make_deceleration(
    mod_id: str,
    appr_id: str,
    duration: float,
    desc: str,
) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    validate_color_code(AbilityColor.RED_DEBUFF_TC, f"{mod_id}_tc")
    validate_color_code(AbilityColor.RED_DEBUFF_GB, f"{mod_id}_gb")
    appr = make_statmod_appearance(
        appr_id=appr_id,
        callout_text="减速",
        desc=desc,
        short_desc="减速",
        pua_icon="\uE952",
        color=AbilityColor.RED_DEBUFF,
        show_callout=True,
        active_desc="无法触发近战与远程规避",
    )
    mod = {
        "id": mod_id,
        "t": "anti_evade",
        "tm": "",
        "tr": [],
        "uit": [],
        "pri": 0,
        "trm": 0.0,
        "trs": "",
        "trr": "repeat",
        "c": 1.0,
        "m": 1.0,
        "d": float(duration),
        "s": "none",
        "ta": "opponent",
        "mt": "debuff",
        "v": "",
        "ms": "",
        "st": 1,
        "g": "deceleration_debuff",
        "gc": 0.0,
        "gcv": "",
        "rcv": "",
        "ti": 0,
        "a": [appr_id],
        "au": [],
        "rh": 0.0,
        "ra": 0.0,
        "suppress_evade": True,
    }
    validate_appear(appr)
    validate_statmod(mod)
    return {mod_id: mod}, {appr_id: appr}


@register_bot(BOT_ID, name_zh="抢劫", desc="霸天虎勇士系飞虎队赛车手，双过热切换、卑鄙胜者爆裂燃烧、不可防御突袭与减速流血锁能")
def build_dragstrip_abilities(base_hp: float = 40154.0, base_atk: float = 3062.0) -> Tuple[Dict[str, Any], Dict[str, Any], Dict[str, Any]]:
    """
    根据基准属性生成抢劫全套专属能力修饰器 (5★50 基准 HP=40154, ATK=3062)。
    """
    mods: Dict[str, Any] = {}
    appears: Dict[str, Any] = {}
    buffs: Dict[str, Any] = {
        "anti_evade": {
            "id": "anti_evade",
            "iconTexture": "",
            "image": "",
            "images3": False,
            "modeAvail": [],
            "scope": "global",
            "valueType": "absolute",
            "displayValue": 1.0,
            "c": 1,
            "value": 1.0,
            "buffType": "debuff",
            "group": "anti_evade",
            "p": {"disable_evade": True},
            "hasDuration": True,
            "e": 0,
            "time": {"amount": 8.0},
            "loc_name": "anti_evade",
            "loc_desc": "anti_evade",
        },
    }

    # 1. [觉醒 - 得意忘形] 当前生命占比高于对手时 +20% 攻击增益 (C 侧显式结算)
    m_sig_atk, a_sig_atk = make_attack_boost_statmod(
        mod_id="dragstrip_sig_hp_lead_atk",
        duration=-1.0,
        attack_bonus=0.20,
        chance=1.0,
        trigger="",
        trigger_scope="",
        appr_id="appr_dragstrip_sig_atk",
        callout_text="攻击",
        show_callout=True,
        pua_icon="\uE406",
        color_hex=AbilityColor.ORANGE_DAMAGE_TC,
        gradient_bottom=AbilityColor.ORANGE_DAMAGE_GB,
        stackable=False,
        max_stacks=1,
    )
    mods.update(m_sig_atk)
    appears.update(a_sig_atk)

    # 2. [觉醒 - 冷却系统爆裂] 过热状态下放 SP 命中，结束施加 1 层燃烧 (4s, 60% ATK)
    m_sig_burn, a_sig_burn = make_burn_statmod(
        mod_id="dragstrip_sig_burst_burn",
        duration=4.0,
        total_dmg=float(round(base_atk * 0.60, 1)),
        chance=1.0,
        trigger="",
        trigger_scope="",
        appr_id="appr_dragstrip_sig_burn",
        callout_text="燃烧",
        pua_icon="\uE41D",
        color_hex=AbilityColor.RED_DEBUFF_TC,
        gradient_bottom=AbilityColor.RED_DEBUFF_GB,
        stackable=True,
    )
    mods.update(m_sig_burn)
    appears.update(a_sig_burn)

    # 3. [核心被动 - 远程过热] 灰标 10s 计数(1~2) + 红标固定生效
    m_r_cnt, a_r_cnt = _make_overheat_counter(
        mod_id="dragstrip_ranged_oh_counter",
        appr_id="appr_dragstrip_ranged_oh_counter",
        label="远程过热",
        desc="10秒内再使用2次重击或远程攻击进入远程过热",
        pua_icon="\uE41B",
        max_stacks=3,
        duration=10.0,
    )
    mods.update(m_r_cnt)
    appears.update(a_r_cnt)

    m_r_act, a_r_act = _make_overheat_active(
        mod_id="dragstrip_ranged_overheat",
        appr_id="appr_dragstrip_ranged_overheat",
        label="远程过热",
        desc="远程/重击伤害-80%，低能量近战回能+100%，近战暴击100%施加3秒流血",
        pua_icon="\uE41B",
    )
    mods.update(m_r_act)
    appears.update(a_r_act)

    m_r_bleed, a_r_bleed = make_bleed_statmod(
        mod_id="dragstrip_ranged_oh_crit_bleed",
        duration=3.0,
        total_dmg=float(round(base_atk * 0.50, 1)),
        chance=1.0,
        trigger="",
        trigger_scope="",
        appr_id="appr_dragstrip_ranged_oh_bleed",
        callout_text="流血",
        pua_icon="\uE401",
        color_hex=AbilityColor.RED_DEBUFF_TC,
        gradient_bottom=AbilityColor.RED_DEBUFF_GB,
        stackable=True,
    )
    mods.update(m_r_bleed)
    appears.update(a_r_bleed)

    # 4. [核心被动 - 近战过热] 灰标计数(1~15) + 红标固定生效 + 重击 5s 减速(E952)
    m_m_cnt, a_m_cnt = _make_overheat_counter(
        mod_id="dragstrip_melee_oh_counter",
        appr_id="appr_dragstrip_melee_oh_counter",
        label="近战过热",
        desc="累计命中16次近战攻击进入近战过热",
        pua_icon="\uE412",
        max_stacks=16,
        duration=-1.0,
    )
    mods.update(m_m_cnt)
    appears.update(a_m_cnt)

    m_m_act, a_m_act = _make_overheat_active(
        mod_id="dragstrip_melee_overheat",
        appr_id="appr_dragstrip_melee_overheat",
        label="近战过热",
        desc="近战伤害-50%，低能量远程/重击回能+100%，远程/重击+70%伤害与+30%射速，重击施加减速",
        pua_icon="\uE412",
    )
    mods.update(m_m_act)
    appears.update(a_m_act)

    m_m_decel, a_m_decel = _make_deceleration(
        mod_id="dragstrip_melee_oh_decel",
        appr_id="appr_dragstrip_melee_oh_decel",
        duration=5.0,
        desc="近战过热重击命中施加减速5秒，阻止对手规避",
    )
    mods.update(m_m_decel)
    appears.update(a_m_decel)

    # 5. [常规被动] 暴击流血 (35%, 40% ATK, 7s) + 前冲不可防御 (25%/50%, 图标在前冲期间显示)
    m_pas_bleed, a_pas_bleed = make_bleed_statmod(
        mod_id="dragstrip_passive_crit_bleed",
        duration=7.0,
        total_dmg=float(round(base_atk * 0.40, 1)),
        chance=1.0,
        trigger="",
        trigger_scope="",
        appr_id="appr_dragstrip_passive_bleed",
        callout_text="流血",
        pua_icon="\uE401",
        color_hex=AbilityColor.RED_DEBUFF_TC,
        gradient_bottom=AbilityColor.RED_DEBUFF_GB,
        stackable=True,
    )
    mods.update(m_pas_bleed)
    appears.update(a_pas_bleed)

    validate_color_code(AbilityColor.YELLOW_STATUS_TC, "dragstrip_unblockable_tc")
    validate_color_code(AbilityColor.YELLOW_STATUS_GB, "dragstrip_unblockable_gb")
    appears["appr_dragstrip_dash_unblockable"] = make_statmod_appearance(
        appr_id="appr_dragstrip_dash_unblockable",
        callout_text="不可防御",
        desc="前冲攻击不可防御",
        short_desc="不可防御",
        pua_icon="\uE41F",
        color=AbilityColor.YELLOW_STATUS,
        show_callout=True,
    )
    mod_dash_unblockable = {
        "id": "dragstrip_dash_unblockable",
        "t": "unblockable",
        "tm": "",
        "tr": [],
        "uit": [],
        "pri": 0,
        "trm": 0.0,
        "trs": "",
        "trr": "repeat",
        "c": 1.0,
        "m": 1.0,
        "d": 0.9,
        "s": "none",
        "ta": "self",
        "mt": "buff",
        "v": "",
        "ms": "",
        "st": 1,
        "g": "unblockable",
        "gc": 0.0,
        "gcv": "",
        "rcv": "",
        "ti": 0,
        "a": ["appr_dragstrip_dash_unblockable"],
        "au": [],
        "rh": 0.0,
        "ra": 0.0,
    }
    validate_statmod(mod_dash_unblockable)
    mods[mod_dash_unblockable["id"]] = mod_dash_unblockable

    # 6. [SP1 分身突刺] 末击 80%/100% 流血(70% ATK, 7s) + 50% 暴击几率 5s
    m_sp1_bleed, a_sp1_bleed = make_bleed_statmod(
        mod_id="dragstrip_sp1_bleed",
        duration=7.0,
        total_dmg=float(round(base_atk * 0.70, 1)),
        chance=1.0,
        trigger="",
        trigger_scope="",
        appr_id="appr_dragstrip_sp1_bleed",
        callout_text="流血",
        pua_icon="\uE401",
        color_hex=AbilityColor.RED_DEBUFF_TC,
        gradient_bottom=AbilityColor.RED_DEBUFF_GB,
        stackable=True,
    )
    mods.update(m_sp1_bleed)
    appears.update(a_sp1_bleed)

    m_sp1_crit, a_sp1_crit = make_crit_rate_statmod(
        mod_id="dragstrip_sp1_crit_rate",
        duration=5.0,
        crit_bonus=0.50,
        chance=1.0,
        trigger="",
        trigger_scope="",
        appr_id="appr_dragstrip_sp1_crit_rate",
        callout_text="暴击几率",
        pua_icon="\uE40D",
        color_hex=AbilityColor.ORANGE_DAMAGE_TC,
        gradient_bottom=AbilityColor.ORANGE_DAMAGE_GB,
    )
    mods.update(m_sp1_crit)
    appears.update(a_sp1_crit)

    # 7. [SP2 引力超载] 末击施加 8s 减速 + 80% 暴击几率 8s
    m_sp2_decel, a_sp2_decel = _make_deceleration(
        mod_id="dragstrip_sp2_deceleration",
        appr_id="appr_dragstrip_sp2_decel",
        duration=8.0,
        desc="阻止对手触发近战与远程规避，持续8秒",
    )
    mods.update(m_sp2_decel)
    appears.update(a_sp2_decel)

    m_sp2_crit, a_sp2_crit = make_crit_rate_statmod(
        mod_id="dragstrip_sp2_crit_rate",
        duration=8.0,
        crit_bonus=0.80,
        chance=1.0,
        trigger="",
        trigger_scope="",
        appr_id="appr_dragstrip_sp2_crit_rate",
        callout_text="暴击几率",
        pua_icon="\uE40D",
        color_hex=AbilityColor.ORANGE_DAMAGE_TC,
        gradient_bottom=AbilityColor.ORANGE_DAMAGE_GB,
    )
    mods.update(m_sp2_crit)
    appears.update(a_sp2_crit)

    # 8. [SP3 极速碾压] 完成施加 2 层流血(每层 70% ATK, 7s) + 100% 能量锁定 5s(过热延至 8s)
    m_sp3_bleed, a_sp3_bleed = make_bleed_statmod(
        mod_id="dragstrip_sp3_bleed",
        duration=7.0,
        total_dmg=float(round(base_atk * 0.70, 1)),
        chance=1.0,
        trigger="",
        trigger_scope="",
        appr_id="appr_dragstrip_sp3_bleed",
        callout_text="流血",
        pua_icon="\uE401",
        color_hex=AbilityColor.RED_DEBUFF_TC,
        gradient_bottom=AbilityColor.RED_DEBUFF_GB,
        stackable=True,
    )
    mods.update(m_sp3_bleed)
    appears.update(a_sp3_bleed)

    m_sp3_lock, a_sp3_lock = make_power_lock_statmod(
        mod_id="dragstrip_sp3_power_lock",
        duration=5.0,
        chance=1.0,
        trigger="",
        trigger_scope="",
        appr_id="appr_dragstrip_power_lock",
        callout_text="能量锁定",
        pua_icon="\uE523",
        color_hex=AbilityColor.RED_DEBUFF_TC,
        gradient_bottom=AbilityColor.RED_DEBUFF_GB,
    )
    mods.update(m_sp3_lock)
    appears.update(a_sp3_lock)

    return mods, appears, buffs

#!/usr/bin/env python3
"""
Bot Ability Implementation: 爵士 (Jazz G1)
=========================================
Bot ID: jazz_gs_twm05
阵营: 汽车人 (Autobot) | 职业: 侦察系 (Scout)

【官方技能真理源对照 (Server/tftf_database.db character_abilities)】：
-----------------------------------------------------------------------------
1. [被动] 混乱 [E91B]: 重击命中100%施加混乱，持续6秒 //最大1层，可刷新;
   混乱状态下的对手攻击力减少16%; 混乱状态下的对手使用特殊技的概率提高，使用特殊技则结束混乱状态
2. [基础] 混乱 [E91B]: 阻止对手躲避攻击，并减少对手行动时的能量流速。
3. [觉醒] 耗竭 [E605]: 对手处于混乱状态时，爵士每次成功闪避对手的任何攻击，
   都会立即扣除对方最大能量的6%，如果对方因此失去一格能量，则会眩晕1秒。
4. [被动] 规避 [E509]: 成功闪避对手特殊攻击的第1击时得到6秒的规避，40%的概率规避所有攻击。
5. [被动] 暴击几率 [0xe40d]: 连击数每增加5，得到1层6%的暴击几率增益，直到被对手击中。
   (//黄图标，无倒计时，在5次，10次，15次…连击时依次获得，被对手击中时全部消失)
6. [SP1] 眩晕 [0xe605]: 击中混乱状态下的对手时，每1击有20%的概率眩晕对手，持续3秒。
   (//如果连续触发眩晕，只刷新倒计时，不叠加)
7. [SP2] 混乱 [E91B]: 100%施加混乱，持续6秒，可以被重击的混乱刷新。
   混乱状态下的对手攻击力减少16%。混乱状态下的对手使用特殊技的概率提高，使用特殊技则结束混乱状态。
   技能命中后锁定对方特殊攻击3，直到混乱状态结束。
8. [SP3] 永久逆火 [0xe901]: 施加1层永久逆火，对方发动特殊技时瞬间承受爵士攻击力100%的震击伤害，
   并且不能移除逆火减益。
-----------------------------------------------------------------------------
"""

from ..core import (
    AbilityColor,
    make_crit_rate_statmod,
    make_evade_grant_statmod,
    make_stun_statmod,
    make_statmod_appearance,
    validate_color_code,
    validate_statmod,
)
from ..registry import register_bot

BOT_ID = "jazz_gs_twm05"


@register_bot(BOT_ID, name_zh="爵士", desc="侦察系控制核心，重击与SP2施加混乱诱使必杀技，闪避触发耗竭与全能规避，SP3永久逆火")
def build_jazz_abilities(base_hp: float = 36504.0, base_atk: float = 3488.0):
    mods = {}
    appears = {}

    # 1. [被动] 暴击几率: 连击数每增加 5 获得 1 层 +6% 暴击几率 (无倒计时，受击清空)
    m_combo_crit, a_combo_crit = make_crit_rate_statmod(
        mod_id="jazz_combo_crit_rate",
        duration=-1.0,
        crit_bonus=0.06,
        chance=1.0,
        trigger="",
        trigger_scope="",
        appr_id="appr_jazz_combo_crit_rate",
        callout_text="暴击几率",
        pua_icon="\uE40D",
        color_hex=AbilityColor.YELLOW_STATUS_TC,
        gradient_bottom=AbilityColor.YELLOW_STATUS_GB,
    )
    m_combo_crit["jazz_combo_crit_rate"]["st"] = 20
    mods.update(m_combo_crit)
    appears.update(a_combo_crit)

    # 2. [被动] 规避: 闪避对手特殊攻击第 1 击获得 6 秒规避 (40% 概率规避所有攻击)
    m_sp_evade, a_sp_evade = make_evade_grant_statmod(
        mod_id="jazz_sp_evade",
        evade_type="melee",
        grant_chance=1.0,
        evade_chance=0.40,
        duration=6.0,
        trigger="",
        trigger_scope="",
        appr_id="appr_jazz_sp_evade",
        callout_text="规避",
        pua_icon="\uE509",
        color_hex=AbilityColor.GREEN_HEALTH_TC,
        gradient_bottom=AbilityColor.GREEN_HEALTH_GB,
        show_callout=True,
    )
    mods.update(m_sp_evade)
    appears.update(a_sp_evade)

    # 3. [被动 / SP2] 混乱: -16% 攻击力，禁规避、降能量流速，诱使使用SP，用SP结束混乱 (6s，可刷新)
    appr_confused = make_statmod_appearance(
        appr_id="appr_jazz_confused",
        callout_text="混乱",
        desc="攻击力降低16%，无法规避攻击，能量获取减慢且更倾向释放特殊技；使用特殊技后结束",
        pua_icon="\uE91B",
        color=AbilityColor.RED_DEBUFF,
        show_callout=True,
    )
    mod_confused = {
        "id": "jazz_confused",
        "t": "attack_debuff",
        "tm": "",
        "tr": [],
        "uit": [],
        "pri": 0,
        "trm": 0.0,
        "trs": "",
        "trr": "repeat",
        "c": 1.0,
        "m": -0.16,
        "d": 6.0,
        "s": "none",
        "ta": "opponent",
        "mt": "debuff",
        "v": "",
        "ms": "",
        "st": 1,
        "g": "confused",
        "gc": 0.0,
        "gcv": "",
        "rcv": "",
        "ti": 0,
        "a": ["appr_jazz_confused"],
        "au": [],
        "rh": 0.0,
        "ra": 0.0,
    }
    validate_statmod(mod_confused)
    mods["jazz_confused"] = mod_confused
    appears["appr_jazz_confused"] = appr_confused

    # 4. [SP2] 混乱附带锁定对方 SP3，直到混乱状态结束
    validate_color_code(AbilityColor.RED_DEBUFF_TC, "jazz_sp2_lock_tc")
    validate_color_code(AbilityColor.RED_DEBUFF_GB, "jazz_sp2_lock_gb")
    appr_lock_sp3 = make_statmod_appearance(
        appr_id="appr_jazz_sp2_disable_sp3",
        callout_text="混乱",
        desc="混乱结束前无法使用特殊技3",
        pua_icon="\uE419",
        color=AbilityColor.RED_DEBUFF,
        show_callout=False,
    )
    mod_lock_sp3 = {
        "id": "jazz_sp2_disable_sp3",
        "t": "disable_sp3",
        "tm": "",
        "tr": [],
        "uit": [],
        "pri": 0,
        "trm": 0.0,
        "trs": "",
        "trr": "repeat",
        "c": 1.0,
        "m": 1.0,
        "d": 6.0,
        "s": "none",
        "ta": "opponent",
        "mt": "debuff",
        "v": "",
        "ms": "",
        "st": 1,
        "g": "disable_sp3",
        "gc": 0.0,
        "gcv": "",
        "rcv": "",
        "ti": 0,
        "a": ["appr_jazz_sp2_disable_sp3"],
        "au": [],
        "rh": 0.0,
        "ra": 0.0,
    }
    validate_statmod(mod_lock_sp3)
    mods["jazz_sp2_disable_sp3"] = mod_lock_sp3
    appears["appr_jazz_sp2_disable_sp3"] = appr_lock_sp3

    # 5. [SP1] 眩晕: 击中混乱状态下的对手每击 20% 概率眩晕 3 秒 (可刷新不叠加)
    m_sp1_stun, a_sp1_stun = make_stun_statmod(
        mod_id="jazz_sp1_stun",
        duration=3.0,
        chance=1.0,
        trigger="",
        trigger_scope="",
        appr_id="appr_jazz_sp1_stun",
        callout_text="眩晕",
        stackable=False,
    )
    mods.update(m_sp1_stun)
    appears.update(a_sp1_stun)

    # 6. [觉醒] 耗竭失格眩晕: 闪避扣除 6% 最大能量且导致跌落一格时眩晕 1 秒
    m_sig_stun, a_sig_stun = make_stun_statmod(
        mod_id="jazz_sig_exhaust_stun",
        duration=1.0,
        chance=1.0,
        trigger="",
        trigger_scope="",
        appr_id="appr_jazz_sig_exhaust_stun",
        callout_text="眩晕",
        stackable=False,
    )
    mods.update(m_sig_stun)
    appears.update(a_sig_stun)

    # 7. [SP3] 永久逆火: 对方每次发动 SP 瞬间承受爵士攻击力 100% 震击，且不可移除
    appr_perm_bf = make_statmod_appearance(
        appr_id="appr_jazz_sp3_permanent_backfire",
        callout_text="永久逆火",
        desc="发动特殊技时瞬间承受爵士攻击力100%的震击伤害，且无法被移除",
        pua_icon="\uE901",
        color=AbilityColor.RED_DEBUFF,
        show_callout=True,
    )
    mod_perm_bf = {
        "id": "jazz_sp3_permanent_backfire",
        "t": "debuff",
        "tm": "",
        "tr": [],
        "uit": [],
        "pri": 0,
        "trm": 0.0,
        "trs": "",
        "trr": "repeat",
        "c": 1.0,
        "m": 1.00,
        "d": -1.0,
        "s": "none",
        "ta": "opponent",
        "mt": "debuff",
        "v": "",
        "ms": "",
        "st": 1,
        "g": "backfire",
        "gc": 0.0,
        "gcv": "",
        "rcv": "",
        "ti": 0,
        "a": ["appr_jazz_sp3_permanent_backfire"],
        "au": [],
        "rh": 0.0,
        "ra": 0.0,
    }
    validate_statmod(mod_perm_bf)
    mods["jazz_sp3_permanent_backfire"] = mod_perm_bf
    appears["appr_jazz_sp3_permanent_backfire"] = appr_perm_bf

    return mods, appears

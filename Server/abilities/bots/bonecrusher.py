#!/usr/bin/env python3
"""
Bot Ability Implementation: 碎骨魔 (Bonecrusher ROTF)
===================================================
Bot ID: bonecrusher_cin_rotf
阵营: 霸天虎 (Decepticon) | 职业: 战士系 (Warrior)

【官方技能真理源对照 (Server/tftf_database.db)】：
-----------------------------------------------------------------------------
1. [被动 - 受暴击反伤流血] (pua_icon: 0xe401)
   - 被近战暴击击中时：90% 概率给对方施加 7 秒 89.6% ATK 流血 (可叠加)
2. [被动 - 重击流血] (pua_icon: 0xe401)
   - 重击命中时：70% 概率施加 5.6 秒 45% ATK 流血
3. [觉醒 - 纯粹的仇恨] (Pure Hate, pua_icon: 0xe406 / 0xe608)
   - 对手身上每多一层流血，碎骨魔获得 16% 攻击增益(橙色 E406) 与 30% 能量功率增益(紫色 E608)；
     对手获得 -16% 攻击减益(红色 E406) 与 -30% 能量功率减益(红色 E608)，倒计时与该层流血相同
4. [被动 - 规避克制] (pua_icon: 0xe92a)
   - 每 1 层流血降低对方 25% 规避概率 (红色 E92A，倒计时与该层流血相同)
5. [被动 - 暴击几率] (pua_icon: 0xe40d)
   - 对方发动特殊技时，碎骨魔立即获 1 层 8 秒暴击几率增益，提升重击与所有特殊技 22% 暴击率
6. [SP1 - 流血] (pua_icon: 0xe401)
   - 每一击 90% 概率施加 2 秒 115% ATK 流血
7. [SP2 - 流血] (pua_icon: 0xe401)
   - 每一击 71% 概率施加 7 秒 72% ATK 流血
8. [SP3 - 流血] (pua_icon: 0xe401)
   - 每一击 45% 概率施加 18 秒 198% ATK 流血
-----------------------------------------------------------------------------
"""

from ..core import (
    AbilityColor,
    make_attack_boost_statmod,
    make_bleed_statmod,
    make_crit_rate_statmod,
    validate_color_code,
    validate_statmod,
    validate_appear,
)
from ..registry import register_bot

BOT_ID = "bonecrusher_cin_rotf"


@register_bot(BOT_ID, name_zh="碎骨魔", desc="战士系狂暴撕裂者，全技能高概率叠加长效流血，纯粹仇恨吸取敌方攻防与能量并重创规避")
def build_bonecrusher_abilities(base_hp: float = 31468.0, base_atk: float = 2398.0):
    mods = {}
    appears = {}
    buffs = {}

    def _add_bleed(mod_id: str, duration: float, atk_mult: float, appr_id: str = "appr_bonecrusher_bleed"):
        m, a = make_bleed_statmod(
            mod_id=mod_id,
            duration=duration,
            total_dmg=float(round(base_atk * atk_mult, 2)),
            chance=1.0,
            trigger="",
            trigger_scope="",
            appr_id=appr_id,
            callout_text="流血",
            stackable=True,
        )
        m[mod_id]["s"] = "stack"
        m[mod_id]["st"] = 20
        validate_statmod(m[mod_id])
        mods.update(m)
        appears.update(a)

    # 1~5. 五系流血（全部由 skill_bonecrusher.c 精确掷骰并同步仇恨与规避克制）
    _add_bleed("bonecrusher_struck_crit_bleed", 7.0, 0.896)
    _add_bleed("bonecrusher_heavy_bleed", 5.6, 0.45)
    _add_bleed("bonecrusher_sp1_bleed", 2.0, 1.15)
    _add_bleed("bonecrusher_sp2_bleed", 7.0, 0.72)
    _add_bleed("bonecrusher_sp3_bleed", 18.0, 1.98)

    # 6. 觉醒：纯粹的仇恨（碎骨魔侧 +16% 攻击增益 橙E406, +30% 能量功率 紫E608）
    m_hatk, a_hatk = make_attack_boost_statmod(
        mod_id="bonecrusher_hate_atk_buff",
        duration=7.0,
        attack_bonus=0.16,
        chance=1.0,
        trigger="",
        trigger_scope="",
        appr_id="appr_bonecrusher_hate_atk_buff",
        callout_text="攻击增益",
        show_callout=False,
        pua_icon="\uE406",
        color_hex=AbilityColor.ORANGE_DAMAGE_TC,
        gradient_bottom=AbilityColor.ORANGE_DAMAGE_GB,
        stackable=True,
        max_stacks=20,
    )
    m_hatk["bonecrusher_hate_atk_buff"]["s"] = "stack"
    mods.update(m_hatk)
    appears.update(a_hatk)

    validate_color_code(AbilityColor.LIGHT_PURPLE_POWER_TC, "bc_pwr_b_tc")
    validate_color_code(AbilityColor.LIGHT_PURPLE_POWER_GB, "bc_pwr_b_gb")
    appr_hpwr = {
        "id": "appr_bonecrusher_hate_pwr_buff",
        "a": "能量功率",
        "s": "",
        "l": "每层流血提升碎骨魔30%能量功率",
        "ss": "能量功率",
        "t": "\uE608",
        "f": "",
        "st": "",
        "ps": "能量功率",
        "pl": "能量功率提升中",
        "tc": AbilityColor.LIGHT_PURPLE_POWER_TC,
        "gt": AbilityColor.LIGHT_PURPLE_POWER_TC,
        "gb": AbilityColor.LIGHT_PURPLE_POWER_GB,
    }
    validate_appear(appr_hpwr)
    appears["appr_bonecrusher_hate_pwr_buff"] = appr_hpwr
    mod_hpwr = {
        "id": "bonecrusher_hate_pwr_buff",
        "t": "power_rate",
        "tm": "",
        "tr": [],
        "uit": [],
        "pri": 0,
        "trm": 0.0,
        "trs": "",
        "trr": "repeat",
        "c": 1.0,
        "m": 0.30,
        "d": 7.0,
        "s": "stack",
        "ta": "self",
        "mt": "buff",
        "v": "",
        "ms": "",
        "st": 20,
        "g": "power_rate_buff",
        "gc": 0.0,
        "gcv": "",
        "rcv": "",
        "ti": 0,
        "a": ["appr_bonecrusher_hate_pwr_buff"],
        "au": [],
        "rh": 0.0,
        "ra": 0.0,
    }
    validate_statmod(mod_hpwr)
    mods["bonecrusher_hate_pwr_buff"] = mod_hpwr

    # 7. 觉醒：纯粹的仇恨（对手侧 -16% 攻击减益 红E406, -30% 能量功率减益 红E608）
    validate_color_code(AbilityColor.RED_DEBUFF_TC, "bc_deb_tc")
    validate_color_code(AbilityColor.RED_DEBUFF_GB, "bc_deb_gb")
    appr_datk = {
        "id": "appr_bonecrusher_hate_atk_debuff",
        "a": "攻击减益",
        "s": "",
        "l": "每层流血降低16%攻击力",
        "ss": "攻击减益",
        "t": "\uE406",
        "f": "",
        "st": "",
        "ps": "攻击减益",
        "pl": "攻击减益生效中",
        "tc": AbilityColor.RED_DEBUFF_TC,
        "gt": AbilityColor.RED_DEBUFF_TC,
        "gb": AbilityColor.RED_DEBUFF_GB,
    }
    validate_appear(appr_datk)
    appears["appr_bonecrusher_hate_atk_debuff"] = appr_datk
    mod_datk = {
        "id": "bonecrusher_hate_atk_debuff",
        "t": "attack_debuff",
        "tm": "",
        "tr": [],
        "uit": [],
        "pri": 0,
        "trm": 0.0,
        "trs": "",
        "trr": "repeat",
        "c": 1.0,
        "m": 0.16,
        "d": 7.0,
        "s": "stack",
        "ta": "opponent",
        "mt": "debuff",
        "v": "",
        "ms": "",
        "st": 20,
        "g": "attack_debuff",
        "gc": 0.0,
        "gcv": "",
        "rcv": "",
        "ti": 0,
        "a": ["appr_bonecrusher_hate_atk_debuff"],
        "au": [],
        "rh": 0.0,
        "ra": 0.0,
    }
    validate_statmod(mod_datk)
    mods["bonecrusher_hate_atk_debuff"] = mod_datk

    appr_dpwr = {
        "id": "appr_bonecrusher_hate_pwr_debuff",
        "a": "能量功率",
        "s": "",
        "l": "每层流血降低30%能量功率",
        "ss": "能量压制",
        "t": "\uE608",
        "f": "",
        "st": "",
        "ps": "能量压制",
        "pl": "能量功率降低中",
        "tc": AbilityColor.RED_DEBUFF_TC,
        "gt": AbilityColor.RED_DEBUFF_TC,
        "gb": AbilityColor.RED_DEBUFF_GB,
    }
    validate_appear(appr_dpwr)
    appears["appr_bonecrusher_hate_pwr_debuff"] = appr_dpwr
    mod_dpwr = {
        "id": "bonecrusher_hate_pwr_debuff",
        "t": "power_rate",
        "tm": "",
        "tr": [],
        "uit": [],
        "pri": 0,
        "trm": 0.0,
        "trs": "",
        "trr": "repeat",
        "c": 1.0,
        "m": -0.30,
        "d": 7.0,
        "s": "stack",
        "ta": "opponent",
        "mt": "debuff",
        "v": "",
        "ms": "",
        "st": 20,
        "g": "power_rate_debuff",
        "gc": 0.0,
        "gcv": "",
        "rcv": "",
        "ti": 0,
        "a": ["appr_bonecrusher_hate_pwr_debuff"],
        "au": [],
        "rh": 0.0,
        "ra": 0.0,
    }
    validate_statmod(mod_dpwr)
    mods["bonecrusher_hate_pwr_debuff"] = mod_dpwr

    # 8. 被动规避克制：每 1 层流血降低对方 25% 规避概率 (红色 E92A，随流血同时长)
    appr_ae = {
        "id": "appr_bonecrusher_anti_evade",
        "a": "规避克制",
        "s": "",
        "l": "每层流血降低25%规避概率",
        "ss": "规避克制",
        "t": "\uE92A",
        "f": "",
        "st": "",
        "ps": "规避克制",
        "pl": "规避克制生效中",
        "tc": AbilityColor.RED_DEBUFF_TC,
        "gt": AbilityColor.RED_DEBUFF_TC,
        "gb": AbilityColor.RED_DEBUFF_GB,
    }
    validate_appear(appr_ae)
    appears["appr_bonecrusher_anti_evade"] = appr_ae
    mod_ae = {
        "id": "bonecrusher_anti_evade",
        "t": "passive",
        "tm": "",
        "tr": [],
        "uit": [],
        "pri": 0,
        "trm": 0.0,
        "trs": "",
        "trr": "repeat",
        "c": 1.0,
        "m": 0.25,
        "d": 7.0,
        "s": "stack",
        "ta": "opponent",
        "mt": "debuff",
        "v": "",
        "ms": "",
        "st": 20,
        "g": "anti_evade",
        "gc": 0.0,
        "gcv": "",
        "rcv": "",
        "ti": 0,
        "a": ["appr_bonecrusher_anti_evade"],
        "au": [],
        "rh": 0.0,
        "ra": 0.0,
    }
    validate_statmod(mod_ae)
    mods["bonecrusher_anti_evade"] = mod_ae

    # 9. 被动暴击几率：对方发动特殊技时获 1 层 8s 重击与特技 +22% 暴击率 (t="passive" 仅对重击/SP加成)
    m_scrit, a_scrit = make_crit_rate_statmod(
        mod_id="bonecrusher_sp_crit_buff",
        duration=8.0,
        crit_bonus=0.22,
        chance=1.0,
        trigger="",
        trigger_scope="",
        appr_id="appr_bonecrusher_sp_crit_buff",
        callout_text="暴击率增益",
        pua_icon="\uE40D",
    )
    m_scrit["bonecrusher_sp_crit_buff"]["t"] = "passive"
    m_scrit["bonecrusher_sp_crit_buff"]["s"] = "stack"
    m_scrit["bonecrusher_sp_crit_buff"]["st"] = 10
    validate_statmod(m_scrit["bonecrusher_sp_crit_buff"])
    mods.update(m_scrit)
    appears.update(a_scrit)

    return mods, appears, buffs

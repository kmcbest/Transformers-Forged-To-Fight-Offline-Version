#!/usr/bin/env python3
"""
铁腕 (Strongarm) 独立战斗能力配置模块
====================================
角色 ID: strongarm_gs (战术系 / 汽车人)
真值来源: Upstash `tftf:char:strongarm_gs` -> Server/tftf_database.db

核心机制（二层收口架构：Python 定义修饰器/Buff/外观，C 模块驱动全状态机）：
1. 被动 - 违章罚单 (strongarm_citation, \uE704):
   - 对手每次发起重击、获得不可阻挡或近战增益、触发规避、或对铁腕施加任意持续伤害减益
     （流血/燃烧/震击/酸液）时，记录 1 张违章罚单，最多叠加 4 张（同类不重复，所有DOT算一类）。
   - 铁腕特殊技命中时核销全部罚单，每核销 1 张罚单使本次特殊技伤害 +20%。
2. 被动 - 护甲增益 (strongarm_passive_armor_up, \uE517):
   - 格挡对手近战攻击或被重击命中时，50% 概率获得 1 层 25% 护甲增益（6 秒，最多 3 层）。
3. 被动 - 违章没收 (strongarm_heavy_armor_break, \uE516):
   - 重击命中时 100% 驱散对手 1 个攻击/近战/护甲增益，并 100% 施加 1 层 25% 破甲减益（7 秒）。
4. 被动 - 正义重拳 (strongarm_righteous_melee_buff, \uE412):
   - 每当对手的增益被铁腕驱散，或铁腕成功施加破甲时，获得 1 层 20% 近战增益（8 秒，最多 4 层）。
5. 觉醒 - 警例至上 (strongarm_sig_protocol, \uE409):
   - 对手存在破甲或震击减益时，铁腕攻击获得 100% 护甲穿透，且格挡精通 +20%。
   - 面对霸天虎或斗士系对手时，铁腕施加的破甲与震击持续时间延长 35%。
6. SP1 - 震击 (\uE914) + 眩晕 (\uE605):
   - 每一击 50% 概率施加 1 层震击（4 秒造成 35% 攻击力电磁伤害，可叠加）。
   - 若对手处于破甲状态或本次核销 >=3 张罚单，最后一击 80%（>=3 张为 100%）概率眩晕 2.5 秒。
7. SP2 - 破甲 (\uE516) + 执法破防 (\uE41F):
   - 第 1 击命中 100% 移除对手所有护甲增益；第 2 击命中施加 40% 破甲减益（8 秒）。
   - 若对手处于震击或破甲状态或本次核销 >=3 张罚单，最后一击额外 +50% 特殊伤害且不可防御。
8. SP3 - 能量锁定 (\uE523) + 高压震击 (\uE914) + 吊销执照 (\uE419):
   - 技能结束后 100% 施加 12 秒能量锁定；最后一击 100% 施加 6 秒 120% 攻击力震击，
     若对手为霸天虎额外施加 1 层 30% 攻击减益（10 秒）。
   - 核销 3 张及以上违章罚单时，本局战斗永久禁用对手的特殊技 3。
"""

from typing import Dict, Any, Tuple
from ..core import (
    AbilityColor,
    make_armor_up_statmod,
    make_armor_break_statmod,
    make_attack_boost_statmod,
    make_shock_statmod,
    make_stun_statmod,
    make_power_lock_statmod,
    make_statmod_appearance,
    validate_statmod,
    validate_appear,
    validate_color_code,
)
from ..registry import register_bot

BOT_ID = "strongarm_gs"


@register_bot(BOT_ID, name_zh="铁腕", desc="汽车人战术系警官，违章罚单记录核销、驱散破甲强化近战、警例至上穿透与霸天虎/斗士克制")
def build_strongarm_abilities(base_hp: float = 30000.0, base_atk: float = 3000.0) -> Tuple[Dict[str, Any], Dict[str, Any], Dict[str, Any]]:
    mods: Dict[str, Any] = {}
    appears: Dict[str, Any] = {}
    buffs: Dict[str, Any] = {
        "strongarm_sig_protocol": {
            "id": "strongarm_sig_protocol",
            "iconTexture": "",
            "image": "",
            "images3": False,
            "modeAvail": [],
            "scope": "global",
            "valueType": "multiplier",
            "displayValue": 1.0,
            "c": 1,
            "value": 1.0,
            "buffType": "attribute",
            "group": "strongarm_sig_protocol",
            "p": {"block_proficiency": 0.20},
            "hasDuration": False,
            "e": 0,
            "time": {"amount": 0.0},
            "loc_name": "strongarm_sig_protocol",
            "loc_desc": "strongarm_sig_protocol",
        },
    }

    # 1. 被动 - 违章罚单 (E704, 最多叠加4层, 常驻直到特殊技命中核销)
    validate_color_code(AbilityColor.ORANGE_DAMAGE_TC, "strongarm_citation_tc")
    validate_color_code(AbilityColor.ORANGE_DAMAGE_GB, "strongarm_citation_gb")
    appears["appr_strongarm_citation"] = make_statmod_appearance(
        appr_id="appr_strongarm_citation",
        callout_text="违章罚单",
        desc="记录对手违规行为（最多4张），特殊技命中时核销，每张使本次特殊技伤害提升20%",
        short_desc="违章罚单",
        pua_icon="\uE704",
        color=AbilityColor.ORANGE_DAMAGE,
        show_callout=True,
        active_desc="违章罚单计数中",
    )
    mod_citation = {
        "id": "strongarm_citation",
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
        "st": 4,
        "g": "strongarm_citation",
        "gc": 0.0,
        "gcv": "",
        "rcv": "",
        "ti": 0,
        "a": ["appr_strongarm_citation"],
        "au": [],
        "rh": 0.0,
        "ra": 0.0,
    }
    validate_statmod(mod_citation)
    mods[mod_citation["id"]] = mod_citation

    # 2. 被动 - 护甲增益 (格挡近战或被重击命中 50% 获 25% 护甲 6s, 最多3层)
    m_arm, a_arm = make_armor_up_statmod(
        mod_id="strongarm_passive_armor_up",
        duration=6.0,
        armor_bonus=0.25,
        chance=1.0,
        trigger="",
        trigger_scope="",
        appr_id="appr_strongarm_passive_armor",
        callout_text="护甲增益",
        pua_icon="\uE517",
        color_hex=AbilityColor.BLUE_DEFENSE_TC,
        gradient_bottom=AbilityColor.BLUE_DEFENSE_GB,
        stackable=True,
        max_stacks=3,
    )
    mods.update(m_arm)
    appears.update(a_arm)

    # 3. 被动 - 违章没收 (重击命中驱散1个攻击/近战/护甲增益 + 25%破甲 7s)
    m_hvy_brk, a_hvy_brk = make_armor_break_statmod(
        mod_id="strongarm_heavy_armor_break",
        duration=7.0,
        break_amount=0.25,
        chance=1.0,
        trigger="",
        trigger_scope="",
        appr_id="appr_strongarm_heavy_armor_break",
        callout_text="破甲",
        pua_icon="\uE516",
        color_hex=AbilityColor.RED_DEBUFF_TC,
        gradient_bottom=AbilityColor.RED_DEBUFF_GB,
        stackable=True,
        max_stacks=10,
    )
    mods.update(m_hvy_brk)
    appears.update(a_hvy_brk)

    # 4. 被动 - 正义重拳 (驱散对手增益或施加破甲时获 20% 近战增益 8s, 最多4层; 由 C 对 !is_ranged 结算)
    m_melee, a_melee = make_attack_boost_statmod(
        mod_id="strongarm_righteous_melee_buff",
        duration=8.0,
        attack_bonus=0.20,
        chance=1.0,
        trigger="",
        trigger_scope="",
        appr_id="appr_strongarm_righteous_melee",
        callout_text="近战增益",
        pua_icon="\uE412",
        color_hex=AbilityColor.ORANGE_DAMAGE_TC,
        gradient_bottom=AbilityColor.ORANGE_DAMAGE_GB,
        stackable=True,
        max_stacks=4,
    )
    mods.update(m_melee)
    appears.update(a_melee)

    # 5. 觉醒 - 警例至上 (+20% 格挡精通原生 Buff + C 侧 100% 护甲穿透指示)
    validate_color_code(AbilityColor.BLUE_DEFENSE_TC, "strongarm_sig_tc")
    validate_color_code(AbilityColor.BLUE_DEFENSE_GB, "strongarm_sig_gb")
    appears["appr_strongarm_sig_protocol"] = make_statmod_appearance(
        appr_id="appr_strongarm_sig_protocol",
        callout_text="警例至上",
        desc="对手存在破甲或震击时，攻击获得100%护甲穿透，且格挡精通提升20%",
        short_desc="警例至上",
        pua_icon="\uE409",
        color=AbilityColor.BLUE_DEFENSE,
        show_callout=False,
        active_desc="警例至上生效中",
    )
    mod_sig = {
        "id": "strongarm_sig_protocol",
        "t": "strongarm_sig_protocol",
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
        "g": "strongarm_sig_protocol",
        "gc": 0.0,
        "gcv": "",
        "rcv": "",
        "ti": 0,
        "a": ["appr_strongarm_sig_protocol"],
        "au": [],
        "rh": 0.0,
        "ra": 0.0,
    }
    validate_statmod(mod_sig)
    mods[mod_sig["id"]] = mod_sig

    # 6. SP1 - 震击 (每击 50%, 4s 造成 35% ATK 电磁伤害, 可叠加) & 眩晕 (2.5s)
    m_sp1_shk, a_sp1_shk = make_shock_statmod(
        mod_id="strongarm_sp1_shock",
        duration=4.0,
        total_dmg=round(base_atk * 0.35, 1),
        chance=1.0,
        trigger="",
        trigger_scope="",
        appr_id="appr_strongarm_sp1_shock",
        callout_text="震击",
        stackable=True,
        pua_icon="\uE914",
    )
    mods.update(m_sp1_shk)
    appears.update(a_sp1_shk)

    m_sp1_stun, a_sp1_stun = make_stun_statmod(
        mod_id="strongarm_sp1_stun",
        duration=2.5,
        chance=1.0,
        trigger="",
        trigger_scope="",
        appr_id="appr_strongarm_sp1_stun",
        callout_text="眩晕",
        pua_icon="\uE605",
    )
    mods.update(m_sp1_stun)
    appears.update(a_sp1_stun)

    # 7. SP2 - 破甲 (第2击 40% 破甲, 8s)
    m_sp2_brk, a_sp2_brk = make_armor_break_statmod(
        mod_id="strongarm_sp2_armor_break",
        duration=8.0,
        break_amount=0.40,
        chance=1.0,
        trigger="",
        trigger_scope="",
        appr_id="appr_strongarm_sp2_armor_break",
        callout_text="破甲",
        pua_icon="\uE516",
        color_hex=AbilityColor.RED_DEBUFF_TC,
        gradient_bottom=AbilityColor.RED_DEBUFF_GB,
        stackable=True,
        max_stacks=10,
    )
    mods.update(m_sp2_brk)
    appears.update(a_sp2_brk)

    # 8. SP3 - 能量锁定 (12s) + 高压震击 (6s 120% ATK) + 霸天虎攻击减益 (30%, 10s) + 吊销执照 (永久禁SP3)
    m_sp3_lock, a_sp3_lock = make_power_lock_statmod(
        mod_id="strongarm_sp3_power_lock",
        duration=12.0,
        chance=1.0,
        trigger="",
        trigger_scope="",
        appr_id="appr_strongarm_sp3_power_lock",
        callout_text="能量锁定",
        pua_icon="\uE523",
    )
    mods.update(m_sp3_lock)
    appears.update(a_sp3_lock)

    m_sp3_shk, a_sp3_shk = make_shock_statmod(
        mod_id="strongarm_sp3_shock",
        duration=6.0,
        total_dmg=round(base_atk * 1.20, 1),
        chance=1.0,
        trigger="",
        trigger_scope="",
        appr_id="appr_strongarm_sp3_shock",
        callout_text="震击",
        stackable=True,
        pua_icon="\uE914",
    )
    mods.update(m_sp3_shk)
    appears.update(a_sp3_shk)

    validate_color_code(AbilityColor.RED_DEBUFF_TC, "strongarm_sp3_atk_tc")
    validate_color_code(AbilityColor.RED_DEBUFF_GB, "strongarm_sp3_atk_gb")
    appears["appr_strongarm_sp3_attack_debuff"] = make_statmod_appearance(
        appr_id="appr_strongarm_sp3_attack_debuff",
        callout_text="攻击减益",
        desc="攻击力降低30%",
        short_desc="攻击减益",
        pua_icon="\uE916",
        color=AbilityColor.RED_DEBUFF,
        show_callout=True,
        active_desc="攻击力降低30%",
    )
    mod_sp3_atk = {
        "id": "strongarm_sp3_attack_debuff",
        "t": "attack_debuff",
        "tm": "",
        "tr": [],
        "uit": [],
        "pri": 0,
        "trm": 0.0,
        "trs": "",
        "trr": "repeat",
        "c": 1.0,
        "m": 0.30,
        "d": 10.0,
        "s": "Attack",
        "ta": "opponent",
        "mt": "debuff",
        "v": "",
        "ms": "",
        "st": 5,
        "g": "attack_debuff",
        "gc": 0.0,
        "gcv": "",
        "rcv": "",
        "ti": 0,
        "a": ["appr_strongarm_sp3_attack_debuff"],
        "au": [],
        "rh": 0.0,
        "ra": 0.0,
    }
    validate_statmod(mod_sp3_atk)
    mods[mod_sp3_atk["id"]] = mod_sp3_atk

    appears["appr_strongarm_sp3_disable_sp3"] = make_statmod_appearance(
        appr_id="appr_strongarm_sp3_disable_sp3",
        callout_text="吊销执照",
        desc="本局战斗永久禁用特殊技3",
        short_desc="禁用SP3",
        pua_icon="\uE419",
        color=AbilityColor.RED_DEBUFF,
        show_callout=True,
        active_desc="特殊技3已永久禁用",
    )
    mod_disable_sp3 = {
        "id": "strongarm_sp3_disable_sp3",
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
        "d": -1.0,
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
        "a": ["appr_strongarm_sp3_disable_sp3"],
        "au": [],
        "rh": 0.0,
        "ra": 0.0,
    }
    validate_statmod(mod_disable_sp3)
    mods[mod_disable_sp3["id"]] = mod_disable_sp3

    return mods, appears, buffs

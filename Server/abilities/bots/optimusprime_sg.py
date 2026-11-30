#!/usr/bin/env python3
"""
Bot Ability Implementation: 倾天柱 (SG Optimus Prime)
=======================================================
Bot ID: optimusprime_sg_voyager2015
阵营: 汽车人 (Autobot) | 职业: 格斗系 (Brawler)

【官方技能真理源对照 (来自 character_abilities 数据库)】：
-----------------------------------------------------------------------------
1. [觉醒技 - 暴虐火种 / Spark of Tyranny] (pua_icon: 0xe909 / 0xe41f, category: signature)
   - 官方描述: "所有特殊技发动时，获得一个概率充能，提升下一次特殊技无法防御的概率30%，直到特殊技触发无法防御时消耗掉。
     //未达100%时是紫色图标，达到100%时变为绿色图标。
     如果使用不可防御的SP1或SP2击中对手，则额外获得一层不可防御，下一次L1或M1必然不可防御，然后消耗掉。 //图标E41F"
   - 实现方案:
     a) optimusprime_sg_spark_charge: 紫色充能图标 (1~3层, +30%/层, PUA: \uE909)。
     b) optimusprime_sg_spark_charge_max: 绿色满充能图标 (达到100%时替换显示, PUA: \uE909)。
     c) optimusprime_sg_unblockable_melee: 仅不可防御 SP1/SP2 命中后由 C 层施加，下一次 L1/M1 必破防后消耗 (PUA: \uE41F)。

2. [被动 - 逆境暴发 / Struggle] (pua_icon: 0xe406, category: passive)
   - 官方描述: "处于伤害减益状态时，攻击力提升50% //不会随伤害减益数量的增加而增加"
   - 实现方案:
     optimusprime_sg_struggle_attack_buff: 存在伤害减益时维持 +50% 攻击力，减益全部消失时立即清除 (PUA: \uE406)。

3. [被动 - 减益控制 / Debuff Control] (pua_icon: 0xe407, category: passive)
   - 官方描述: "被施加伤害减益时重击命中对手，可将所有伤害减益强度降低99%，但时间延长300%。"
   - 实现方案:
     optimusprime_sg_debuff_control: 自身有伤害减益且重击命中时，C 层调用 skill_modify_active_dots(ap, 0.01f, 4.0f) 并挂出提示图标 (PUA: \uE407)。

4. [被动 - 减益循环 / Debuff Cycle] (pua_icon: 0xe936, category: passive)
   - 官方描述: "流血->燃烧->震击->酸液->流血，所有攻击 10% 概率施加 70% ATK 伤害，持续 3 秒，最大 1 层，可刷新"
   - 实现方案:
     optimusprime_sg_cycle_burn / shock / acid / bleed (70% ATK, 3.0s, tr=[], C 层判定与刷新)。

5. [SP1 - 减益循环] (pua_icon: 0xe936, category: sp1)
   - 官方描述: "除第1击外，每1击有30%的概率在流血、震击、燃烧和酸液4种减益中随机施加2种，造成攻击力50%的伤害，持续3秒"
   - 实现方案:
     optimusprime_sg_sp1_burn / shock / acid / bleed (50% ATK, 3.0s, tr=[], C 层在 hit_index >= 1 时检定)。

6. [SP2 - 攻击增益 & 减益循环] (pua_icon: 0xe406 / 0xe936, category: sp2)
   - 官方描述:
     a) "技能发动时获得30%的攻击增益，持续7秒 //无论命中与否"
     b) "每1击有30%的概率在流血、震击、燃烧和酸液4种减益中随机施加2种，造成攻击力70%的伤害，持续3秒"
   - 实现方案:
     optimusprime_sg_sp2_attack_buff (+30% ATK, 7.0s, C 层于 SP2 进入时触发) + 复用 70% ATK 减益循环组。

7. [SP3 - 攻击减益] (pua_icon: 0xe916, category: sp3)
   - 官方描述: "最后1击施加30%的攻击减益，直到被对手的特殊攻击击中。"
   - 实现方案:
     optimusprime_sg_sp3_attack_debuff (-30% ATK, 对手永久减益，直到倾天柱被对手特殊攻击命中时由 C 层清除)。
-----------------------------------------------------------------------------
"""

from ..core import (
    AbilityColor,
    make_statmod_appearance,
    make_attack_boost_statmod,
    make_bleed_statmod,
    make_burn_statmod,
    make_shock_statmod,
    validate_statmod,
    validate_appear,
)
from ..registry import register_bot

BOT_ID = "optimusprime_sg_voyager2015"


@register_bot(BOT_ID, name_zh="倾天柱", desc="碎玻璃宇宙狂暴领袖，暴虐火种特殊技破防，逆境暴发减益增伤，减益控制与异常四重循环")
def build_optimusprime_sg_abilities(base_hp: float = 34850.0, base_atk: float = 3485.0):
    mods = {}
    appears = {}
    cycle_dmg = float(round(base_atk * 0.70))
    sp1_dmg = float(round(base_atk * 0.50))

    buffs = {
        "dmg_bleed": {
            "id": "dmg_bleed",
            "iconTexture": "",
            "image": "",
            "images3": False,
            "modeAvail": [],
            "scope": "global",
            "valueType": "absolute",
            "displayValue": cycle_dmg,
            "c": 1,
            "value": cycle_dmg,
            "buffType": "damage",
            "group": "dmg_bleed",
            "p": {"damage_type": "bleed"},
            "hasDuration": True,
            "e": 0,
            "time": {"amount": 3.0},
            "loc_name": "bleed",
            "loc_desc": "bleed",
        },
        "dmg_burn": {
            "id": "dmg_burn",
            "iconTexture": "",
            "image": "",
            "images3": False,
            "modeAvail": [],
            "scope": "global",
            "valueType": "absolute",
            "displayValue": cycle_dmg,
            "c": 1,
            "value": cycle_dmg,
            "buffType": "damage",
            "group": "dmg_burn",
            "p": {"damage_type": "burn"},
            "hasDuration": True,
            "e": 0,
            "time": {"amount": 3.0},
            "loc_name": "burn",
            "loc_desc": "burn",
        },
        "dmg_shock": {
            "id": "dmg_shock",
            "iconTexture": "",
            "image": "",
            "images3": False,
            "modeAvail": [],
            "scope": "global",
            "valueType": "absolute",
            "displayValue": cycle_dmg,
            "c": 1,
            "value": cycle_dmg,
            "buffType": "damage",
            "group": "dmg_shock",
            "p": {"damage_type": "shock"},
            "hasDuration": True,
            "e": 0,
            "time": {"amount": 3.0},
            "loc_name": "shock",
            "loc_desc": "shock",
        },
    }

    # =========================================================================
    # 1. 觉醒技 (Signature) - 暴虐火种
    #    未达100%紫色图标 (1~3层)，达到100%绿色图标；不可防御SP1/SP2命中获得近战破防
    # =========================================================================
    appr_spark = make_statmod_appearance(
        appr_id="appr_optimusprime_sg_spark",
        callout_text="暴虐火种",
        desc="",
        short_desc="暴虐火种",
        pua_icon="\uE909",
        color=AbilityColor.LIGHT_PURPLE_POWER,
        show_callout=True,
        active_desc="暴虐火种充能中",
    )
    appr_spark["l"] = ""
    appears["appr_optimusprime_sg_spark"] = appr_spark
    mod_spark = {
        "id": "optimusprime_sg_spark_charge",
        "t": "buff",
        "tm": "",
        "tr": [],
        "uit": [],
        "pri": 0,
        "trm": 0.0,
        "trs": "",
        "trr": "repeat",
        "c": 1.0,
        "m": 0.30,
        "d": -1.0,
        "s": "stack",
        "ta": "self",
        "mt": "buff",
        "v": "",
        "ms": "",
        "st": 3,
        "g": "spark_tyranny",
        "gc": 0.0,
        "gcv": "",
        "rcv": "",
        "ti": 0,
        "a": ["appr_optimusprime_sg_spark"],
        "au": [],
        "rh": 0.0,
        "ra": 0.0,
    }
    validate_statmod(mod_spark)
    mods["optimusprime_sg_spark_charge"] = mod_spark

    appr_spark_max = make_statmod_appearance(
        appr_id="appr_optimusprime_sg_spark_max",
        callout_text="暴虐火种",
        desc="",
        short_desc="暴虐火种(满)",
        pua_icon="\uE909",
        color=AbilityColor.GREEN_HEALTH,
        show_callout=True,
        active_desc="下次特殊技必然无法防御",
    )
    appr_spark_max["l"] = ""
    appears["appr_optimusprime_sg_spark_max"] = appr_spark_max
    mod_spark_max = {
        "id": "optimusprime_sg_spark_charge_max",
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
        "g": "spark_tyranny_max",
        "gc": 0.0,
        "gcv": "",
        "rcv": "",
        "ti": 0,
        "a": ["appr_optimusprime_sg_spark_max"],
        "au": [],
        "rh": 0.0,
        "ra": 0.0,
    }
    validate_statmod(mod_spark_max)
    mods["optimusprime_sg_spark_charge_max"] = mod_spark_max

    appr_unbl_melee = make_statmod_appearance(
        appr_id="appr_optimusprime_sg_unblockable_melee",
        callout_text="无法防御",
        desc="",
        short_desc="无法防御",
        pua_icon="\uE41F",
        color=AbilityColor.ORANGE_DAMAGE,
        show_callout=True,
        active_desc="下次L1/M1无法防御",
    )
    appr_unbl_melee["l"] = ""
    appr_unbl_melee["s"] = ""
    appears["appr_optimusprime_sg_unblockable_melee"] = appr_unbl_melee
    mod_unbl_melee = {
        "id": "optimusprime_sg_unblockable_melee",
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
        "d": 10.0,
        "s": "none",
        "ta": "self",
        "mt": "buff",
        "v": "",
        "ms": "",
        "st": 1,
        "g": "unblockable_melee",
        "gc": 0.0,
        "gcv": "",
        "rcv": "",
        "ti": 0,
        "a": ["appr_optimusprime_sg_unblockable_melee"],
        "au": [],
        "rh": 0.0,
        "ra": 0.0,
    }
    validate_statmod(mod_unbl_melee)
    mods["optimusprime_sg_unblockable_melee"] = mod_unbl_melee

    # =========================================================================
    # 2. 战斗被动 - 逆境暴发 (+50% 攻击力，存在伤害减益时持续生效)
    # =========================================================================
    m_struggle, a_struggle = make_attack_boost_statmod(
        mod_id="optimusprime_sg_struggle_attack_buff",
        duration=30.0,
        attack_bonus=0.50,
        chance=1.0,
        trigger="",
        trigger_scope="",
        appr_id="appr_optimusprime_sg_struggle",
        callout_text="逆境暴发",
        pua_icon="\uE406",
        color_hex=AbilityColor.ORANGE_DAMAGE_TC,
        gradient_bottom=AbilityColor.ORANGE_DAMAGE_GB,
        stackable=False,
        max_stacks=1,
    )
    mods.update(m_struggle)
    appears.update(a_struggle)

    # =========================================================================
    # 3. 战斗被动 - 减益控制 (仅视觉/状态提示，实际 DoT 降强 99% 与延寿 300% 由 C 层执行)
    # =========================================================================
    appr_ctrl = make_statmod_appearance(
        appr_id="appr_optimusprime_sg_debuff_ctrl",
        callout_text="减益控制",
        desc="",
        short_desc="减益控制",
        pua_icon="\uE407",
        color=AbilityColor.BLUE_DEFENSE,
        show_callout=True,
        active_desc="伤害减益强度-99%，时间+300%",
    )
    appr_ctrl["l"] = ""
    appears["appr_optimusprime_sg_debuff_ctrl"] = appr_ctrl
    mod_ctrl = {
        "id": "optimusprime_sg_debuff_control",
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
        "d": 3.0,
        "s": "none",
        "ta": "self",
        "mt": "buff",
        "v": "",
        "ms": "",
        "st": 1,
        "g": "debuff_control",
        "gc": 0.0,
        "gcv": "",
        "rcv": "",
        "ti": 0,
        "a": ["appr_optimusprime_sg_debuff_ctrl"],
        "au": [],
        "rh": 0.0,
        "ra": 0.0,
    }
    validate_statmod(mod_ctrl)
    mods["optimusprime_sg_debuff_control"] = mod_ctrl

    # =========================================================================
    # 4. 战斗被动 & SP2 共用 - 减益循环 70% ATK 组 (3秒, 可刷新)
    # =========================================================================
    m_burn, a_burn = make_burn_statmod(
        mod_id="optimusprime_sg_cycle_burn",
        duration=3.0,
        total_dmg=cycle_dmg,
        chance=1.0,
        trigger="",
        trigger_scope="",
        appr_id="appr_optimusprime_sg_burn",
        callout_text="燃烧",
        pua_icon="\uE41D",
        stackable=False,
        max_stacks=1,
    )
    mods.update(m_burn)
    appears.update(a_burn)

    m_shock, a_shock = make_shock_statmod(
        mod_id="optimusprime_sg_cycle_shock",
        duration=3.0,
        total_dmg=cycle_dmg,
        chance=1.0,
        trigger="",
        trigger_scope="",
        appr_id="appr_optimusprime_sg_shock",
        callout_text="震击",
        pua_icon="\uE914",
        stackable=False,
        max_stacks=1,
    )
    mods.update(m_shock)
    appears.update(a_shock)

    m_acid, a_acid = make_burn_statmod(
        mod_id="optimusprime_sg_cycle_acid",
        duration=3.0,
        total_dmg=cycle_dmg,
        chance=1.0,
        trigger="",
        trigger_scope="",
        appr_id="appr_optimusprime_sg_acid",
        callout_text="酸液",
        pua_icon="\uE936",
        color_hex="10B981",
        gradient_bottom="059669",
        stackable=False,
        max_stacks=1,
    )
    mods.update(m_acid)
    appears.update(a_acid)

    m_bleed, a_bleed = make_bleed_statmod(
        mod_id="optimusprime_sg_cycle_bleed",
        duration=3.0,
        total_dmg=cycle_dmg,
        chance=1.0,
        trigger="",
        trigger_scope="",
        appr_id="appr_optimusprime_sg_bleed",
        callout_text="流血",
        pua_icon="\uE401",
        stackable=False,
    )
    mods.update(m_bleed)
    appears.update(a_bleed)

    # =========================================================================
    # 5. SP1 专用 - 减益循环 50% ATK 组 (3秒)
    # =========================================================================
    m_sp1_burn, a_sp1_burn = make_burn_statmod(
        mod_id="optimusprime_sg_sp1_burn",
        duration=3.0,
        total_dmg=sp1_dmg,
        chance=1.0,
        trigger="",
        trigger_scope="",
        appr_id="appr_optimusprime_sg_sp1_burn",
        callout_text="燃烧",
        pua_icon="\uE41D",
        stackable=False,
        max_stacks=1,
    )
    mods.update(m_sp1_burn)
    appears.update(a_sp1_burn)

    m_sp1_shock, a_sp1_shock = make_shock_statmod(
        mod_id="optimusprime_sg_sp1_shock",
        duration=3.0,
        total_dmg=sp1_dmg,
        chance=1.0,
        trigger="",
        trigger_scope="",
        appr_id="appr_optimusprime_sg_sp1_shock",
        callout_text="震击",
        pua_icon="\uE914",
        stackable=False,
        max_stacks=1,
    )
    mods.update(m_sp1_shock)
    appears.update(a_sp1_shock)

    m_sp1_acid, a_sp1_acid = make_burn_statmod(
        mod_id="optimusprime_sg_sp1_acid",
        duration=3.0,
        total_dmg=sp1_dmg,
        chance=1.0,
        trigger="",
        trigger_scope="",
        appr_id="appr_optimusprime_sg_sp1_acid",
        callout_text="酸液",
        pua_icon="\uE936",
        color_hex="10B981",
        gradient_bottom="059669",
        stackable=False,
        max_stacks=1,
    )
    mods.update(m_sp1_acid)
    appears.update(a_sp1_acid)

    m_sp1_bleed, a_sp1_bleed = make_bleed_statmod(
        mod_id="optimusprime_sg_sp1_bleed",
        duration=3.0,
        total_dmg=sp1_dmg,
        chance=1.0,
        trigger="",
        trigger_scope="",
        appr_id="appr_optimusprime_sg_sp1_bleed",
        callout_text="流血",
        pua_icon="\uE401",
        stackable=False,
    )
    mods.update(m_sp1_bleed)
    appears.update(a_sp1_bleed)

    # =========================================================================
    # 6. SP2 - 攻击增益 (+30% ATK, 持续 7 秒, 发动即获)
    # =========================================================================
    m_sp2_atk, a_sp2_atk = make_attack_boost_statmod(
        mod_id="optimusprime_sg_sp2_attack_buff",
        duration=7.0,
        attack_bonus=0.30,
        chance=1.0,
        trigger="",
        trigger_scope="",
        appr_id="appr_optimusprime_sg_sp2_atk",
        callout_text="攻击增益",
        pua_icon="\uE406",
        color_hex=AbilityColor.ORANGE_DAMAGE_TC,
        gradient_bottom=AbilityColor.ORANGE_DAMAGE_GB,
        stackable=False,
        max_stacks=1,
    )
    mods.update(m_sp2_atk)
    appears.update(a_sp2_atk)

    # =========================================================================
    # 7. SP3 - 攻击减益 (-30% ATK, 直到被对手特殊攻击击中)
    # =========================================================================
    appr_sp3_atk = make_statmod_appearance(
        appr_id="appr_optimusprime_sg_sp3_atk_debuff",
        callout_text="攻击减益",
        desc="",
        short_desc="攻击减益",
        pua_icon="\uE916",
        color=AbilityColor.RED_DEBUFF,
        show_callout=True,
        active_desc="攻击力降低30%",
    )
    appr_sp3_atk["l"] = ""
    appears["appr_optimusprime_sg_sp3_atk_debuff"] = appr_sp3_atk
    mod_sp3_atk = {
        "id": "optimusprime_sg_sp3_attack_debuff",
        "t": "attack",
        "tm": "",
        "tr": [],
        "uit": [],
        "pri": 0,
        "trm": 0.0,
        "trs": "",
        "trr": "repeat",
        "c": 1.0,
        "m": -0.30,
        "d": -1.0,
        "s": "none",
        "ta": "opponent",
        "mt": "debuff",
        "v": "",
        "ms": "",
        "st": 1,
        "g": "sg_sp3_atk_debuff",
        "gc": 0.0,
        "gcv": "",
        "rcv": "",
        "ti": 0,
        "a": ["appr_optimusprime_sg_sp3_atk_debuff"],
        "au": [],
        "rh": 0.0,
        "ra": 0.0,
    }
    validate_statmod(mod_sp3_atk)
    mods["optimusprime_sg_sp3_attack_debuff"] = mod_sp3_atk

    # 清空内部修饰器 LongStringID，防止底部重复分组
    for a_dict in (
        a_struggle, a_burn, a_shock, a_acid, a_bleed,
        a_sp1_burn, a_sp1_shock, a_sp1_acid, a_sp1_bleed, a_sp2_atk,
    ):
        for app in a_dict.values():
            app["l"] = ""

    return mods, appears, buffs

#!/usr/bin/env python3
"""
Bot Ability Implementation: 通天晓 (Ultra Magnus)
=================================================
Bot ID: ultramagnus_gs_leader
阵营: 汽车人 (Autobot) | 职业: 战术系 (Tactician)

【官方技能真理源对照 (Server/tftf_database.db)】：
-----------------------------------------------------------------------------
1. [被动 - 驱散] (0xE950):
   普通远程攻击有100%概率驱散一个攻击增益或近战增益
2. [被动 - 抗性切换] (0xE507 / 0xE506):
   受到物理攻击或者用L4击中对手时，得到一层3.5%的物理抗性（最高叠加10层），失去一层能量抗性。
   受到能量攻击或者用M2击中对手时，得到一层2.5%的能量抗性（最高叠加10层），失去一层物理抗性。
3. [被动 - 重击燃烧] (0xE41D):
   重击命中时有65%几率造成燃烧，施加攻击力80%的伤害，持续12秒。
4. [SP1 - 护甲穿透 & 破甲] (0xE409 / 0xE516):
   50%的护甲穿透；移除对方身上所有护甲增益，并按护甲层数施加16.2%的破甲（无护甲也施加1层），持续10秒。
5. [SP2 - 护甲穿透 & 破甲 & 燃烧] (0xE409 / 0xE516 / 0xE41D):
   75%的护甲穿透；第一击移除全部护甲增益并按层数施加16.2%破甲(10s)；最后一击65%几率施加80%ATK燃烧(12s)。
6. [SP3 - 破甲 & 燃烧] (0xE516 / 0xE41D):
   第一击移除全部护甲增益并按层数施加16.2%破甲(10s)；最后一击65%几率施加80%ATK燃烧(12s)。
7. [觉醒 - 人人为我]:
   按存活/阵亡队友数量提供物理抗性或攻击力加成（1v1 单人靶场默认提供基础物理抗性）。
-----------------------------------------------------------------------------
"""

from ..core import (
    AbilityColor,
    make_armor_break_statmod,
    make_burn_statmod,
    make_nullify_statmod,
    make_statmod_appearance,
    validate_appear,
    validate_statmod,
)
from ..registry import register_bot

BOT_ID = "ultramagnus_gs_leader"


def _make_resist_mod(mod_id: str, appr_id: str, callout_text: str, pua_icon: str, amt: float):
    appr = make_statmod_appearance(
        appr_id=appr_id,
        callout_text=callout_text,
        desc=f"降低受到对应属性伤害 {amt * 100:.1f}%/层（最多10层）",
        pua_icon=pua_icon,
        color=AbilityColor.BLUE_DEFENSE,
        show_callout=True,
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
        "m": float(amt),
        "d": -1.0,
        "s": "stack",
        "ta": "self",
        "mt": "buff",
        "v": "",
        "ms": "",
        "st": 10,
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


def _make_pierce_mod(mod_id: str, appr_id: str, pct: float):
    appr = make_statmod_appearance(
        appr_id=appr_id,
        callout_text="护甲穿透",
        desc=f"获得 {int(round(pct * 100))}% 护甲穿透",
        pua_icon="\uE409",
        color=AbilityColor.ORANGE_DAMAGE,
        show_callout=True,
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
        "m": float(pct),
        "d": 2.5,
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


@register_bot(BOT_ID, name_zh="通天晓", desc="战术系最高指挥官，远程100%驱攻近战、双抗切换、全SP碎甲叠破甲穿甲与强力燃烧")
def build_ultramagnus_abilities(base_hp: float = 30000.0, base_atk: float = 3000.0):
    mods = {}
    appears = {}

    # 1. 被动 驱散: 普通远程攻击 100% 驱散 1 个攻击增益或近战增益 (C 驱动)
    m_rng_null, a_rng_null = make_nullify_statmod(
        mod_id="ultramagnus_ranged_nullify",
        target_categories=["attack_buff", "melee", "melee_buff"],
        max_stacks_per_cat=1,
        chance=1.0,
        trigger="",
        trigger_scope="",
        appr_id="appr_ultramagnus_ranged_nullify",
        callout_text="驱散",
        pua_icon="\uE950",
    )
    mods.update(m_rng_null)
    appears.update(a_rng_null)

    # 2. 被动 抗性切换: 物理抗性 3.5%/层 (蓝色 E507) 与 能量抗性 2.5%/层 (蓝色 E506)
    m_pres, a_pres = _make_resist_mod("ultramagnus_phys_resist", "appr_ultramagnus_phys_resist", "物理抗性", "\uE507", 0.035)
    m_eres, a_eres = _make_resist_mod("ultramagnus_energy_resist", "appr_ultramagnus_energy_resist", "能量抗性", "\uE506", 0.025)
    mods.update(m_pres)
    appears.update(a_pres)
    mods.update(m_eres)
    appears.update(a_eres)

    # 3. SP1 / SP2 护甲穿透 (50% / 75%)
    m_sp1_ap, a_sp1_ap = _make_pierce_mod("ultramagnus_sp1_armor_pierce", "appr_ultramagnus_sp1_armor_pierce", 0.50)
    m_sp2_ap, a_sp2_ap = _make_pierce_mod("ultramagnus_sp2_armor_pierce", "appr_ultramagnus_sp2_armor_pierce", 0.75)
    mods.update(m_sp1_ap)
    appears.update(a_sp1_ap)
    mods.update(m_sp2_ap)
    appears.update(a_sp2_ap)

    # 4. SP1 / SP2 / SP3 碎甲按护甲层数施加 16.2% 破甲 (10s, C 驱动)
    for sp_tag in ("sp1", "sp2", "sp3"):
        mid = f"ultramagnus_{sp_tag}_armor_break"
        m_brk, a_brk = make_armor_break_statmod(
            mod_id=mid,
            duration=10.0,
            break_amount=0.162,
            chance=1.0,
            trigger="",
            trigger_scope="",
            appr_id=f"appr_{mid}",
            callout_text="破甲",
            show_callout=True,
            pua_icon="\uE516",
            color_hex="EF4444",
            gradient_bottom="B91C1C",
            stackable=True,
            max_stacks=20,
        )
        m_brk[mid]["s"] = "stack"
        validate_statmod(m_brk[mid])
        mods.update(m_brk)
        appears.update(a_brk)

    # 5. 重击 / SP2末击 / SP3末击 65% 概率燃烧 (80% ATK, 12s, C 驱动)
    burn_dmg = float(round(0.80 * base_atk, 2))
    for b_tag in ("heavy", "sp2", "sp3"):
        mid = f"ultramagnus_{b_tag}_burn"
        m_brn, a_brn = make_burn_statmod(
            mod_id=mid,
            duration=12.0,
            total_dmg=burn_dmg,
            chance=1.0,
            trigger="",
            trigger_scope="",
            appr_id=f"appr_{mid}",
            callout_text="燃烧",
            stackable=True,
            pua_icon="\uE41D",
        )
        mods.update(m_brn)
        appears.update(a_brn)

    return mods, appears

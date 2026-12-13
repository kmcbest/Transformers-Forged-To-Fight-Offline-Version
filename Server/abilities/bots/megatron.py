#!/usr/bin/env python3
"""
Bot Ability Implementation: 威震天 (Megatron Leader)
======================================================
Bot ID: megatron_gs_leader2015
阵营: 霸天虎 (Decepticon) | 职业: 战术系 (Tactician)

【官方技能真理源对照 (来自 Upstash KV 聚合 Priorities 清单)】：
-----------------------------------------------------------------------------
1. [被动 - 融合炮] (ID: 3121, pua_icon: 0xe910)
   - 融合炮：每6秒充满一层融合炮，最多三层。拥有融合炮时重击飞行速度+50%。
   - 先灰色图标+6秒倒计时，充满一层后显示紫色同样图标，带数字表示层数。
2. [SP2 - 攻击减益] (ID: 3129, pua_icon: 0xe916)
   - 100%的概率施加44%的攻击减益，持续10秒。
3. [SP3 - 震击与过载] (ID: 3130, pua_icon: 0xe914)
   - 100%的概率施加造成攻击力300%伤害的震击，持续20秒。融合炮过载，本局可无限使用，不消耗。
4. [SP1 - 破甲] (ID: 3137, pua_icon: 0xe516)
   - 100%的概率施加38%的破甲，持续10秒。
5. [被动 - 减益融合] (ID: 3138, pua_icon: 0xe60f)
   - 重击击中对方时，如果对方身上有带倒计时的减益，将该减益变为无倒计时永久状态。
6. [被动 - 不可阻挡 / Unstoppable] (ID: 3126, pua_icon: 0xe514, category: passive)
   - 官方描述: "被击倒后，威震天有概率获得3秒的不可阻挡，概率等于损失生命值的百分比乘以0.7"
   - 实现方案:
     megatron_knockdown_unstoppable: 触发 onKnockdown, 获得 3.0 秒不可阻挡 (PUA: 0xe514), 呼出文字: "不可阻挡"。

7. [觉醒技 - 毫不留情 / No Mercy] (ID: 3127, pua_icon: 0xe412, category: signature)
   - 官方描述: "只要对手身上有融合的减益，威震天的近战攻击就有60%的概率从对方身上随机偷走一个增益，持续5秒。"
   - 实现方案:
     megatron_no_mercy_steal: 触发 onHit, level=Light,Medium,Heavy, 60% 几率窃取增益 5.0 秒。
-----------------------------------------------------------------------------
"""

from ..core import (
    make_unstoppable_statmod,
    AbilityColor,
    make_statmod_appearance,
    make_armor_break_statmod,
    make_shock_statmod,
    validate_color_code,
    validate_statmod,
)
from ..registry import register_bot

BOT_ID = "megatron_gs_leader2015"


@register_bot(BOT_ID, name_zh="威震天", desc="霸天虎统帅，融合炮自动蓄能，重击永久固化减益，SP1高额破甲与SP3雷霆震击")
def build_megatron_abilities(base_hp: float = 31000.0, base_atk: float = 2450.0):
    mods = {}
    appears = {}

    # 1a. 融合炮充能倒计时 (6秒灰色倒计时图标 \uE910，开局立即触发)
    appr_fusion_cd = make_statmod_appearance(
        appr_id="appr_megatron_fusion_cd",
        desc="每6秒充能一层融合炮",
        short_desc="融合炮充能中",
        pua_icon="\uE910",
        color=AbilityColor.GRAY_COOLDOWN,
        show_callout=False,
        active_desc="融合炮充能中",
    )
    mod_fusion_cd = {
        "id": "megatron_fusion_cd",
        "t": "attack_buff",
        "tm": "",
        "tr": ["onStart"],
        "uit": ["onStart"],
        "pri": 0,
        "trm": 0.0,
        "trs": "",
        "trr": "repeat",
        "c": 1.0,
        "m": 0.0,
        "d": 6.0,
        "s": "none",
        "ta": "self",
        "mt": "buff",
        "v": "",
        "ms": "",
        "st": 1,
        "g": "fusion_cannon_cd",
        "gc": 0.0,
        "gcv": "",
        "rcv": "",
        "ti": 0,
        "a": ["appr_megatron_fusion_cd"],
        "au": [],
        "rh": 0.0,
        "ra": 0.0,
    }
    validate_statmod(mod_fusion_cd)
    mods["megatron_fusion_cd"] = mod_fusion_cd
    appears["appr_megatron_fusion_cd"] = appr_fusion_cd

    # 1b. 融合炮充能层数 (ID: 3121): 充满后显示深紫色图标，带数字表示层数 (上限 3 层，常驻 d=-1.0)
    appr_fusion = make_statmod_appearance(
        appr_id="appr_megatron_fusion_cannon",
        callout_text="融合炮",
        desc="每6秒充能一层融合炮(上限3层)，重击飞行速度+50%",
        short_desc="融合炮充能",
        pua_icon="\uE910",
        color=AbilityColor.DARK_PURPLE_SPECIAL,
        show_callout=True,
        active_desc="融合炮已就绪",
    )
    mod_fusion = {
        "id": "megatron_fusion_cannon",
        "t": "attack_buff",
        "tm": "",
        "tr": ["onStart"],
        "uit": ["onStart"],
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
        "st": 3,
        "g": "fusion_cannon",
        "gc": 0.0,
        "gcv": "",
        "rcv": "",
        "ti": 0,
        "a": ["appr_megatron_fusion_cannon"],
        "au": [],
        "rh": 0.0,
        "ra": 0.0,
    }
    validate_statmod(mod_fusion)
    mods["megatron_fusion_cannon"] = mod_fusion
    appears["appr_megatron_fusion_cannon"] = appr_fusion

    # 2. SP2 攻击减益 (ID: 3129): 最后一击 100% 施加 44% 攻击减益 10 秒 (由 skill_megatron.c 末击精准施加)
    appr_sp2_atk = make_statmod_appearance(
        appr_id="appr_megatron_sp2_atk_debuff",
        callout_text="攻击减益",
        desc="降低对手44%的攻击力",
        short_desc="攻击减益",
        pua_icon="\uE916",
        color=AbilityColor.RED_DEBUFF,
        show_callout=True,
        active_desc="攻击减益生效中",
    )
    mod_sp2_atk = {
        "id": "megatron_sp2_atk_debuff",
        "t": "attack_debuff",
        "tm": "",
        "tr": [],
        "uit": [],
        "pri": 0,
        "trm": 0.0,
        "trs": "",
        "trr": "repeat",
        "c": 1.0,
        "m": 0.44,
        "d": 10.0,
        "s": "none",
        "ta": "opponent",
        "mt": "debuff",
        "v": "",
        "ms": "",
        "st": 10,                    # 允许与 1 层融合永久减攻并存，后续限时层按各自倒计时过期（M2 可刷新）
        "g": "attack_debuff",
        "gc": 0.0,
        "gcv": "",
        "rcv": "",
        "ti": 0,
        "a": ["appr_megatron_sp2_atk_debuff"],
        "au": [],
        "rh": 0.0,
        "ra": 0.0,
    }
    validate_statmod(mod_sp2_atk)
    mods["megatron_sp2_atk_debuff"] = mod_sp2_atk
    appears["appr_megatron_sp2_atk_debuff"] = appr_sp2_atk

    # 3. SP3 震击与过载 (ID: 3130): 最后一击 100% 施加 300% 震击 20s (由 skill_megatron.c 末击精准施加)
    m_sp3_s, a_sp3_s = make_shock_statmod(
        mod_id="megatron_sp3_shock",
        duration=20.0,
        total_dmg=float(round(base_atk * 3.00)),
        chance=1.0,
        trigger="",
        trigger_scope="",
        appr_id="appr_megatron_sp3_shock",
        callout_text="震击",
        show_callout=True,
        pua_icon="\uE914",
        stackable=True,
        max_stacks=10,
    )
    mods.update(m_sp3_s)
    appears.update(a_sp3_s)

    # 4. SP1 破甲 (ID: 3137): 移除对手护甲并 100% 施加 38% 破甲 10 秒 (由 skill_megatron.c 末击精准施加)
    m_sp1_ab, a_sp1_ab = make_armor_break_statmod(
        mod_id="megatron_sp1_armor_break",
        duration=10.0,
        break_amount=0.38,
        chance=1.0,
        trigger="",
        trigger_scope="",
        appr_id="appr_megatron_sp1_armor_break",
        callout_text="破甲",
        show_callout=True,
        pua_icon="\uE516",
        stackable=True,
        max_stacks=10,
    )
    mods.update(m_sp1_ab)
    appears.update(a_sp1_ab)

    # 5. 被动减益融合 (ID: 3138): 拥有融合炮重击命中时，将对方身上的限时减益永久化锁定，此时才呼出显示“减益融合”
    appr_fusion_deb = make_statmod_appearance(
        appr_id="appr_megatron_debuff_fusion",
        callout_text="减益融合",
        desc="重击命中将目标身上的限时减益永久化锁定",
        short_desc="减益永久锁定",
        pua_icon="\uE60F",
        color=AbilityColor.LIGHT_PURPLE_POWER,
        show_callout=True,
        active_desc="减益融合生效中",
    )
    mod_fusion_deb = {
        "id": "megatron_debuff_fusion",
        "t": "buff",
        "tm": "",
        "tr": ["onStart"],           # 开局由 hook_192 捕获指针并抑制激活，仅在重击成功融合减益时触发弹字
        "uit": ["onStart"],
        "pri": 0,
        "trm": 0.0,
        "trs": "",
        "trr": "repeat",
        "c": 1.0,
        "m": 1.0,
        "d": 1.5,                    # 短暂弹字与呼出大字提示
        "s": "none",
        "ta": "self",
        "mt": "buff",
        "v": "",
        "ms": "",
        "st": 1,
        "g": "debuff_fusion_callout",
        "gc": 0.0,
        "gcv": "",
        "rcv": "",
        "ti": 0,
        "a": ["appr_megatron_debuff_fusion"],
        "au": [],
        "rh": 0.0,
        "ra": 0.0,
    }
    validate_statmod(mod_fusion_deb)
    mods["megatron_debuff_fusion"] = mod_fusion_deb
    appears["appr_megatron_debuff_fusion"] = appr_fusion_deb

    # 6. SP3 融合炮过载 (ID: 3130b): 图标变为绿色 \uE910，不带数字，本局无限使用不消耗
    appr_overload = make_statmod_appearance(
        appr_id="appr_megatron_fusion_overload",
        callout_text="融合炮过载",
        desc="融合炮过载，无限全功率重击且不消耗融合炮层数",
        short_desc="融合炮过载",
        pua_icon="\uE910",
        color=AbilityColor.GREEN_HEALTH,
        show_callout=True,
        active_desc="融合炮过载生效中",
    )
    mod_overload = {
        "id": "megatron_fusion_overload",
        "t": "attack_buff",
        "tm": "",
        "tr": ["onStart"],           # 开局由 hook_192 捕获指针并抑制激活，SP3 施放时显现
        "uit": ["onStart"],
        "pri": 0,
        "trm": 0.0,
        "trs": "",
        "trr": "repeat",
        "c": 1.0,
        "m": 0.0,                    # 重击 +30% 伤害由 skill_megatron.c 统一结算，防止普攻/SP 连坐或重击双倍 1.69x
        "d": -1.0,                   # 本局永久常驻
        "s": "none",
        "ta": "self",
        "mt": "buff",
        "v": "",
        "ms": "",
        "st": 1,                     # 不带数字
        "g": "fusion_cannon",
        "gc": 0.0,
        "gcv": "",
        "rcv": "",
        "ti": 0,
        "a": ["appr_megatron_fusion_overload"],
        "au": [],
        "rh": 0.0,
        "ra": 0.0,
    }
    validate_statmod(mod_overload)
    mods["megatron_fusion_overload"] = mod_overload
    appears["appr_megatron_fusion_overload"] = appr_overload

    # 7. ID 3126: 被击倒后触发 3 秒不可阻挡 (官方图标 E915，由 skill_megatron.c 按损失生命百分比*0.7触发)
    m_unstoppable, a_unstoppable = make_unstoppable_statmod(
        mod_id="megatron_knockdown_unstoppable",
        duration=3.0,
        trigger="",
        trigger_scope="",
        appr_id="appr_megatron_unstoppable",
        callout_text="不可阻挡",
        pua_icon="\uE915",
    )
    mods.update(m_unstoppable)
    appears.update(a_unstoppable)

    # 8. ID 3127: 觉醒技【毫不留情】对手有融合减益时近战(命中或被防) 60% 窃取对方一个增益持续 5 秒 (由 C 层窃取并触发呼出)
    appr_no_mercy = make_statmod_appearance(
        appr_id="appr_megatron_no_mercy_steal",
        callout_text="毫不留情",
        desc="对手有融合减益时，近战攻击(命中或被防)60%概率窃取对方一个增益，持续5秒",
        short_desc="毫不留情",
        pua_icon="\uE412",
        color=AbilityColor.RED_DEBUFF,
        show_callout=True,
    )
    mod_no_mercy = {
        "id": "megatron_no_mercy_steal",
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
        "d": 1.5,
        "s": "none",
        "ta": "self",
        "mt": "buff",
        "v": "",
        "ms": "",
        "st": 1,
        "g": "no_mercy_callout",
        "gc": 0.0,
        "gcv": "",
        "rcv": "",
        "ti": 0,
        "a": ["appr_megatron_no_mercy_steal"],
        "au": [],
        "rh": 0.0,
        "ra": 0.0,
    }
    validate_statmod(mod_no_mercy)
    mods["megatron_no_mercy_steal"] = mod_no_mercy
    appears["appr_megatron_no_mercy_steal"] = appr_no_mercy

    # 9. 被动【近战刷新】：M2 命中刷新对方所有倒计时减益 (由 C 层在刷新成功后短时呼出)
    appr_melee_refresh = make_statmod_appearance(
        appr_id="appr_megatron_melee_refresh",
        callout_text="近战刷新",
        desc="用M2击中对手刷新其身上所有减益的倒计时",
        short_desc="减益刷新",
        pua_icon="\uE60F",
        color=AbilityColor.LIGHT_PURPLE_POWER,
        show_callout=True,
    )
    mod_melee_refresh = {
        "id": "megatron_melee_refresh",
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
        "d": 1.2,
        "s": "none",
        "ta": "self",
        "mt": "buff",
        "v": "",
        "ms": "",
        "st": 1,
        "g": "melee_refresh_callout",
        "gc": 0.0,
        "gcv": "",
        "rcv": "",
        "ti": 0,
        "a": ["appr_megatron_melee_refresh"],
        "au": [],
        "rh": 0.0,
        "ra": 0.0,
    }
    validate_statmod(mod_melee_refresh)
    mods["megatron_melee_refresh"] = mod_melee_refresh
    appears["appr_megatron_melee_refresh"] = appr_melee_refresh

    return mods, appears

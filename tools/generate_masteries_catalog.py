#!/usr/bin/env python3
"""Generate Server/data/masteries_catalog.json from the 3.1.0 layout + verified Fandom & mastery_sheet.xlsx parameters.

Design rules (kmcgo):
- 39 masteries total: 19 Offense (st_offense) + 20 Defense (st_defense), plus empty st_utility.
- Progression unlocks at Commander Level 5 (+1 SP/level, max 56 SP); node reqLvl shifted by -13 (floor 5).
- Silica Plating = Burn/Heat Resistance (5/10/15/20/33%).
- Double Edge Rank 1 Attack = 6.0% (6.0/8.4/10.8/14.4/18.0%).
"""
import json
import os
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

SRC_LAYOUT = r"d:\Agent\tftf\Server\responses\GET__skilltrees_skilltrees-list.json"
OUT_PATH = r"d:\Agent\tftf-darabat\Server\data\masteries_catalog.json"


def shift_lvl(orig_lvl: int) -> int:
    return max(5, orig_lvl - 13)


def tier0_costs(rank: int):
    # Base mastery: no core unlock, Gold only
    return [], [{"type": "res", "data": "sp", "quantity": 1}, {"type": "res", "data": "sc", "quantity": rank * 50}]


def tier1_costs(rank: int, gold_override=None, core_override=None):
    # Tier 1 core mastery: T1 cores + Gold
    default_cores = [0, 1, 1, 2, 2, 3]
    cores = core_override if core_override is not None else default_cores[rank]
    gold = gold_override if gold_override is not None else rank * 200
    unlock = [{"type": "itm", "data": "mastery_core_tier1", "quantity": cores}]
    cost = [{"type": "res", "data": "sp", "quantity": 1}, {"type": "res", "data": "sc", "quantity": gold}]
    return unlock, cost


def tier2_costs(rank: int, energon_override=None, core_override=None):
    # Tier 2 core mastery: T2 cores + Energon (hc)
    default_cores = [0, 1, 1, 2, 2, 3]
    cores = core_override if core_override is not None else default_cores[rank]
    hc = energon_override if energon_override is not None else rank * 2
    unlock = [{"type": "itm", "data": "mastery_core_tier2", "quantity": cores}]
    cost = [{"type": "res", "data": "sp", "quantity": 1}, {"type": "res", "data": "hc", "quantity": hc}]
    return unlock, cost


# Authoritative 39-node specification:
# id -> {
#   name, en_name, frame, tier (0/1/2), max_rank,
#   req_lvls: [orig_cmdr_lvl per rank],
#   req_nodes: [(node_id, node_lvl), ...],
#   req_class: (class_id, spend) or None,
#   custom_costs: optional list of (unlock, cost) per rank,
#   descs: [zh description per rank],
#   params: [dict of combat/stat numbers per rank]
# }
MASTERIES_SPEC = {
    # ==================== OFFENSE (19) ====================
    "node_off_root": {
        "name": "伤害",
        "frame": "MasteryFrame0",
        "tier": 0,
        "req_lvls": [18, 19, 20, 21],
        "req_nodes": [],
        "req_class": None,
        "descs": [
            "所有机器人基础攻击力 +5，并额外 +1% 基础攻击评分。",
            "所有机器人基础攻击力 +10，并额外 +1% 基础攻击评分。",
            "所有机器人基础攻击力 +15，并额外 +1% 基础攻击评分。",
            "所有机器人基础攻击力 +20，并额外 +1% 基础攻击评分。",
        ],
        "params": [
            {"atk_flat": 5, "atk_pct": 0.01},
            {"atk_flat": 10, "atk_pct": 0.01},
            {"atk_flat": 15, "atk_pct": 0.01},
            {"atk_flat": 20, "atk_pct": 0.01},
        ],
    },
    "node_seq": {
        "name": "定序器",
        "frame": "MasteryFrame0",
        "tier": 0,
        "req_lvls": [19, 20, 21, 22],
        "req_nodes": [("node_off_root", 1)],
        "req_class": None,
        "descs": [
            "完成 5 连击后立即释放特殊攻击时，特殊攻击伤害 +3%。",
            "完成 5 连击后立即释放特殊攻击时，特殊攻击伤害 +4%。",
            "完成 5 连击后立即释放特殊攻击时，特殊攻击伤害 +6%。",
            "完成 5 连击后立即释放特殊攻击时，特殊攻击伤害 +9%。",
        ],
        "params": [{"sp_dmg_pct": 0.03}, {"sp_dmg_pct": 0.04}, {"sp_dmg_pct": 0.06}, {"sp_dmg_pct": 0.09}],
    },
    "node_courage": {
        "name": "勇气",
        "frame": "MasteryFrame1",
        "tier": 1,
        "req_lvls": [20, 22, 24, 26, 28],
        "req_nodes": [("node_seq", 1)],
        "req_class": None,
        "descs": [
            "生命值低于 50% 时获得 +5.5% 攻击增益，低于 10% 时效果翻倍。",
            "生命值低于 50% 时获得 +8.0% 攻击增益，低于 10% 时效果翻倍。",
            "生命值低于 50% 时获得 +10.5% 攻击增益，低于 10% 时效果翻倍。",
            "生命值低于 50% 时获得 +13.0% 攻击增益，低于 10% 时效果翻倍。",
            "生命值低于 50% 时获得 +17.5% 攻击增益，低于 10% 时效果翻倍。",
        ],
        "params": [
            {"atk_pct": 0.055}, {"atk_pct": 0.08}, {"atk_pct": 0.105}, {"atk_pct": 0.13}, {"atk_pct": 0.175}
        ],
    },
    "node_off_up_smash": {
        "name": "反击",
        "frame": "MasteryFrame0",
        "tier": 0,
        "req_lvls": [21, 22, 23, 24, 25],
        "req_nodes": [("node_courage", 1)],
        "req_class": None,
        "descs": [
            "侧闪躲避冲刺或近战特殊攻击后，1.2 秒内下次攻击 +8% 攻击力。",
            "侧闪躲避冲刺或近战特殊攻击后，1.4 秒内下次攻击 +10% 攻击力。",
            "侧闪躲避冲刺或近战特殊攻击后，1.7 秒内下次攻击 +12% 攻击力。",
            "侧闪躲避冲刺或近战特殊攻击后，2.0 秒内下次攻击 +15% 攻击力。",
            "侧闪躲避冲刺或近战特殊攻击后，2.5 秒内下次攻击 +18% 攻击力。",
        ],
        "params": [
            {"atk_pct": 0.08, "sec": 1.2}, {"atk_pct": 0.10, "sec": 1.4},
            {"atk_pct": 0.12, "sec": 1.7}, {"atk_pct": 0.15, "sec": 2.0}, {"atk_pct": 0.18, "sec": 2.5},
        ],
    },
    "node_armor_p": {
        "name": "穿透护甲",
        "frame": "MasteryFrame1",
        "tier": 1,
        "req_lvls": [21, 23, 25, 27, 29],
        "req_nodes": [("node_seq", 1)],
        "req_class": None,
        "descs": [
            "暴击时无视敌人 2% 护甲。",
            "暴击时无视敌人 5% 护甲。",
            "暴击时无视敌人 8% 护甲。",
            "暴击时无视敌人 11% 护甲。",
            "暴击时无视敌人 14% 护甲。",
        ],
        "params": [{"pierce_pct": 0.02}, {"pierce_pct": 0.05}, {"pierce_pct": 0.08}, {"pierce_pct": 0.11}, {"pierce_pct": 0.14}],
    },
    "node_offense_7_4": {
        "name": "暴击几率",
        "frame": "MasteryFrame0",
        "tier": 0,
        "req_lvls": [23, 24, 25, 26, 27],
        "req_nodes": [("node_armor_p", 1)],
        "req_class": None,
        "descs": [
            "所有机器人暴击几率 +0.9%。",
            "所有机器人暴击几率 +1.8%。",
            "所有机器人暴击几率 +2.7%。",
            "所有机器人暴击几率 +3.6%。",
            "所有机器人暴击几率 +4.5%。",
        ],
        "params": [{"crit_rate": 0.009}, {"crit_rate": 0.018}, {"crit_rate": 0.027}, {"crit_rate": 0.036}, {"crit_rate": 0.045}],
    },
    "node_offense_7_2": {
        "name": "暴击伤害",
        "frame": "MasteryFrame0",
        "tier": 0,
        "req_lvls": [23, 24, 25, 26, 27],
        "req_nodes": [("node_armor_p", 1)],
        "req_class": None,
        "descs": [
            "所有机器人暴击伤害 +6%。",
            "所有机器人暴击伤害 +8%。",
            "所有机器人暴击伤害 +10%。",
            "所有机器人暴击伤害 +12%。",
            "所有机器人暴击伤害 +15%。",
        ],
        "params": [{"crit_dmg": 0.06}, {"crit_dmg": 0.08}, {"crit_dmg": 0.10}, {"crit_dmg": 0.12}, {"crit_dmg": 0.15}],
    },
    "node_off_low_rush": {
        "name": "狙击手",
        "frame": "MasteryFrame1",
        "tier": 1,
        "req_lvls": [20, 22, 24, 26, 28],
        "req_nodes": [("node_seq", 1)],
        "req_class": None,
        "descs": [
            "距离敌人越远，基础远程攻击伤害与格挡穿透越高，最远最高 +8%。",
            "距离敌人越远，基础远程攻击伤害与格挡穿透越高，最远最高 +10%。",
            "距离敌人越远，基础远程攻击伤害与格挡穿透越高，最远最高 +12%。",
            "距离敌人越远，基础远程攻击伤害与格挡穿透越高，最远最高 +14%。",
            "距离敌人越远，基础远程攻击伤害与格挡穿透越高，最远最高 +16%。",
        ],
        "params": [{"ranged_pct": 0.08}, {"ranged_pct": 0.10}, {"ranged_pct": 0.12}, {"ranged_pct": 0.14}, {"ranged_pct": 0.16}],
    },
    "node_off_low_flank": {
        "name": "枪手",
        "frame": "MasteryFrame0",
        "tier": 0,
        "req_lvls": [21, 22, 23, 24, 25],
        "req_nodes": [("node_off_low_rush", 1)],
        "req_class": None,
        "descs": [
            "侧闪躲避远程弹道后，1.2 秒内下次攻击 +6% 攻击力。",
            "侧闪躲避远程弹道后，1.5 秒内下次攻击 +8% 攻击力。",
            "侧闪躲避远程弹道后，1.9 秒内下次攻击 +10% 攻击力。",
            "侧闪躲避远程弹道后，2.4 秒内下次攻击 +13% 攻击力。",
            "侧闪躲避远程弹道后，3.0 秒内下次攻击 +16% 攻击力。",
        ],
        "params": [
            {"atk_pct": 0.06, "sec": 1.2}, {"atk_pct": 0.08, "sec": 1.5},
            {"atk_pct": 0.10, "sec": 1.9}, {"atk_pct": 0.13, "sec": 2.4}, {"atk_pct": 0.16, "sec": 3.0},
        ],
    },
    "node_starseeker": {
        "name": "追星者",
        "frame": "MasteryFrame2",
        "tier": 2,
        "req_lvls": [23, 26, 29, 32, 35],
        "req_nodes": [],
        "req_class": ("offense", 10),
        "descs": [
            "随连击数呈指数提升攻击力，100 连击时最高 +24%。",
            "随连击数呈指数提升攻击力，100 连击时最高 +35%。",
            "随连击数呈指数提升攻击力，100 连击时最高 +46%。",
            "随连击数呈指数提升攻击力，100 连击时最高 +60%。",
            "随连击数呈指数提升攻击力，100 连击时最高 +80%。",
        ],
        "params": [{"max_atk_pct": 0.24}, {"max_atk_pct": 0.35}, {"max_atk_pct": 0.46}, {"max_atk_pct": 0.60}, {"max_atk_pct": 0.80}],
    },
    "node_off_fury": {
        "name": "镇静",
        "frame": "MasteryFrame2",
        "tier": 2,
        "req_lvls": [24, 27, 30, 33, 36],
        "req_nodes": [("node_starseeker", 1)],
        "req_class": ("offense", 10),
        "descs": [
            "敌人规避时有 16% 概率获得 1 秒不可阻挡（不断连击）且下击 +17.5% 攻击力。",
            "敌人规避时有 20% 概率获得 1 秒不可阻挡（不断连击）且下击 +25.0% 攻击力。",
            "敌人规避时有 25% 概率获得 1 秒不可阻挡（不断连击）且下击 +35.0% 攻击力。",
            "敌人规避时有 33% 概率获得 1 秒不可阻挡（不断连击）且下击 +55.0% 攻击力。",
            "敌人规避时有 50% 概率获得 1 秒不可阻挡（不断连击）且下击 +85.0% 攻击力。",
        ],
        "params": [
            {"chance": 0.16, "atk_pct": 0.175}, {"chance": 0.20, "atk_pct": 0.25},
            {"chance": 0.25, "atk_pct": 0.35}, {"chance": 0.33, "atk_pct": 0.55}, {"chance": 0.50, "atk_pct": 0.85},
        ],
    },
    "node_glasscan": {
        "name": "玻璃大炮",
        "frame": "MasteryFrame1",
        "tier": 1,
        "req_lvls": [24, 26, 28],
        "req_nodes": [("node_starseeker", 1)],
        "req_class": ("offense", 10),
        "custom_costs": [tier1_costs(1, 300, 1), tier1_costs(2, 600, 2), tier1_costs(3, 1000, 3)],
        "descs": [
            "所有机器人攻击力 +2.4%，但最大生命值 -2.4%。",
            "所有机器人攻击力 +4.8%，但最大生命值 -4.8%。",
            "所有机器人攻击力 +7.2%，但最大生命值 -7.2%。",
        ],
        "params": [
            {"atk_pct": 0.024, "hp_pct": -0.024},
            {"atk_pct": 0.048, "hp_pct": -0.048},
            {"atk_pct": 0.072, "hp_pct": -0.072},
        ],
    },
    "node_off_exec": {
        "name": "双刃剑",
        "frame": "MasteryFrame2",
        "tier": 2,
        "req_lvls": [25, 28, 31, 34, 37],
        "req_nodes": [("node_glasscan", 1)],
        "req_class": ("offense", 10),
        "descs": [
            "所有机器人攻击力 +6.0%，但开局承受 5 秒共 9.0% 最大生命的流血。",
            "所有机器人攻击力 +8.4%，但开局承受 7 秒共 12.6% 最大生命的流血。",
            "所有机器人攻击力 +10.8%，但开局承受 9 秒共 16.2% 最大生命的流血。",
            "所有机器人攻击力 +14.4%，但开局承受 12 秒共 21.6% 最大生命的流血。",
            "所有机器人攻击力 +18.0%，但开局承受 15 秒共 27.0% 最大生命的流血。",
        ],
        "params": [
            {"atk_pct": 0.06, "bleed_hp_pct": 0.09, "sec": 5},
            {"atk_pct": 0.084, "bleed_hp_pct": 0.126, "sec": 7},
            {"atk_pct": 0.108, "bleed_hp_pct": 0.162, "sec": 9},
            {"atk_pct": 0.144, "bleed_hp_pct": 0.216, "sec": 12},
            {"atk_pct": 0.18, "bleed_hp_pct": 0.27, "sec": 15},
        ],
    },
    "node_despair": {
        "name": "绝望",
        "frame": "MasteryFrame2",
        "tier": 2,
        "req_lvls": [24, 27, 30],
        "req_nodes": [],
        "req_class": ("offense", 10),
        "custom_costs": [tier2_costs(1, 2, 1), tier2_costs(2, 6, 1), tier2_costs(3, 10, 2)],
        "descs": [
            "敌人身上每有 1 层减益，其治疗与修复效果降低 5%。",
            "敌人身上每有 1 层减益，其治疗与修复效果降低 10%。",
            "敌人身上每有 1 层减益，其治疗与修复效果降低 20%。",
        ],
        "params": [{"heal_red_per_debuff": 0.05}, {"heal_red_per_debuff": 0.10}, {"heal_red_per_debuff": 0.20}],
    },
    "node_suppression": {
        "name": "镇压",
        "frame": "MasteryFrame2",
        "tier": 2,
        "req_lvls": [25, 28, 31, 34, 37],
        "req_nodes": [("node_despair", 1)],
        "req_class": ("offense", 10),
        "descs": [
            "敌人处于眩晕状态时，能力触发率降低 10%，修复效果降低 20%。",
            "敌人处于眩晕状态时，能力触发率降低 16%，修复效果降低 33%。",
            "敌人处于眩晕状态时，能力触发率降低 25%，修复效果降低 50%。",
            "敌人处于眩晕状态时，能力触发率降低 33%，修复效果降低 66%。",
            "敌人处于眩晕状态时，能力触发率降低 45%，修复效果降低 90%。",
        ],
        "params": [
            {"aa_red": 0.10, "heal_red": 0.20}, {"aa_red": 0.16, "heal_red": 0.33},
            {"aa_red": 0.25, "heal_red": 0.50}, {"aa_red": 0.33, "heal_red": 0.66}, {"aa_red": 0.45, "heal_red": 0.90},
        ],
    },
    "node_stupefy": {
        "name": "昏迷",
        "frame": "MasteryFrame1",
        "tier": 1,
        "req_lvls": [27, 29, 31, 33, 35],
        "req_nodes": [("node_suppression", 1)],
        "req_class": ("offense", 10),
        "descs": [
            "施加眩晕的持续时间延长 0.1 秒（AI 防守时翻倍）。",
            "施加眩晕的持续时间延长 0.2 秒（AI 防守时翻倍）。",
            "施加眩晕的持续时间延长 0.4 秒（AI 防守时翻倍）。",
            "施加眩晕的持续时间延长 0.6 秒（AI 防守时翻倍）。",
            "施加眩晕的持续时间延长 0.8 秒（AI 防守时翻倍）。",
        ],
        "params": [{"stun_add_sec": 0.1}, {"stun_add_sec": 0.2}, {"stun_add_sec": 0.4}, {"stun_add_sec": 0.6}, {"stun_add_sec": 0.8}],
    },
    "node_deepwounds": {
        "name": "深度创伤",
        "frame": "MasteryFrame2",
        "tier": 2,
        "req_lvls": [25, 28, 31, 34, 37],
        "req_nodes": [("node_despair", 1)],
        "req_class": ("offense", 10),
        "descs": [
            "施加的流血持续时间 +10%；若我方生命高于目标，立刻额外扣除目标 0.6% 最大生命。",
            "施加的流血持续时间 +15%；若我方生命高于目标，立刻额外扣除目标 0.8% 最大生命。",
            "施加的流血持续时间 +20%；若我方生命高于目标，立刻额外扣除目标 1.0% 最大生命。",
            "施加的流血持续时间 +25%；若我方生命高于目标，立刻额外扣除目标 1.2% 最大生命。",
            "施加的流血持续时间 +30%；若我方生命高于目标，立刻额外扣除目标 1.4% 最大生命。",
        ],
        "params": [
            {"dur_pct": 0.10, "burst_hp_pct": 0.006}, {"dur_pct": 0.15, "burst_hp_pct": 0.008},
            {"dur_pct": 0.20, "burst_hp_pct": 0.010}, {"dur_pct": 0.25, "burst_hp_pct": 0.012},
            {"dur_pct": 0.30, "burst_hp_pct": 0.014},
        ],
    },
    "node_standtoge": {
        "name": "同心协力",
        "frame": "MasteryFrame1",
        "tier": 1,
        "req_lvls": [23, 25, 27, 29, 31],
        "req_nodes": [],
        "req_class": ("offense", 10),
        "descs": [
            "单人与同盟任务中对抗最终 Boss 时，每名存活队友提供 +3.5% 攻击力。",
            "单人与同盟任务中对抗最终 Boss 时，每名存活队友提供 +4.0% 攻击力。",
            "单人与同盟任务中对抗最终 Boss 时，每名存活队友提供 +4.5% 攻击力。",
            "单人与同盟任务中对抗最终 Boss 时，每名存活队友提供 +5.0% 攻击力。",
            "单人与同盟任务中对抗最终 Boss 时，每名存活队友提供 +6.0% 攻击力。",
        ],
        "params": [{"atk_per_alive": 0.035}, {"atk_per_alive": 0.04}, {"atk_per_alive": 0.045}, {"atk_per_alive": 0.05}, {"atk_per_alive": 0.06}],
    },
    "node_assassin": {
        "name": "暗杀",
        "frame": "MasteryFrame1",
        "tier": 1,
        "req_lvls": [23, 25, 27, 29, 31],
        "req_nodes": [],
        "req_class": ("offense", 10),
        "descs": [
            "对抗 18% 血以下敌人时 +16% 攻、降敌防触发 5%；开局即残血额外 +10% 攻触发。",
            "对抗 18% 血以下敌人时 +20% 攻、降敌防触发 10%；开局即残血额外 +15% 攻触发。",
            "对抗 18% 血以下敌人时 +25% 攻、降敌防触发 15%；开局即残血额外 +20% 攻触发。",
            "对抗 18% 血以下敌人时 +32% 攻、降敌防触发 20%；开局即残血额外 +25% 攻触发。",
            "对抗 18% 血以下敌人时 +40% 攻、降敌防触发 25%；开局即残血额外 +30% 攻触发。",
        ],
        "params": [
            {"atk_pct": 0.16, "def_aa_red": 0.05, "off_aa_add": 0.10},
            {"atk_pct": 0.20, "def_aa_red": 0.10, "off_aa_add": 0.15},
            {"atk_pct": 0.25, "def_aa_red": 0.15, "off_aa_add": 0.20},
            {"atk_pct": 0.32, "def_aa_red": 0.20, "off_aa_add": 0.25},
            {"atk_pct": 0.40, "def_aa_red": 0.25, "off_aa_add": 0.30},
        ],
    },

    # ==================== DEFENSE (20) ====================
    "node_health": {
        "name": "生命值",
        "frame": "MasteryFrame0",
        "tier": 0,
        "req_lvls": [18, 19, 20, 21],
        "req_nodes": [],
        "req_class": None,
        "descs": [
            "所有机器人最大生命值 +70，并额外 +2% 基础生命值。",
            "所有机器人最大生命值 +140，并额外 +2% 基础生命值。",
            "所有机器人最大生命值 +210，并额外 +2% 基础生命值。",
            "所有机器人最大生命值 +280，并额外 +2% 基础生命值。",
        ],
        "params": [
            {"hp_flat": 70, "hp_pct": 0.02}, {"hp_flat": 140, "hp_pct": 0.02},
            {"hp_flat": 210, "hp_pct": 0.02}, {"hp_flat": 280, "hp_pct": 0.02},
        ],
    },
    "node_armor": {
        "name": "护甲",
        "frame": "MasteryFrame0",
        "tier": 0,
        "req_lvls": [19, 20, 21, 22],
        "req_nodes": [("node_health", 1)],
        "req_class": None,
        "descs": [
            "提升护甲评分，降低所受伤害以多承受 1% 伤害。",
            "提升护甲评分，降低所受伤害以多承受 2% 伤害。",
            "提升护甲评分，降低所受伤害以多承受 3% 伤害。",
            "提升护甲评分，降低所受伤害以多承受 4% 伤害。",
        ],
        "params": [{"armor_pct": 0.01}, {"armor_pct": 0.02}, {"armor_pct": 0.03}, {"armor_pct": 0.04}],
    },
    "node_fullmettle": {
        "name": "气壮山河",
        "frame": "MasteryFrame1",
        "tier": 1,
        "req_lvls": [20, 22, 24],
        "req_nodes": [("node_armor", 1)],
        "req_class": None,
        "custom_costs": [tier1_costs(1, 200, 1), tier1_costs(2, 400, 2), tier1_costs(3, 600, 3)],
        "descs": [
            "生命值高于 95% 时，获得降低 6% 攻击伤害的护甲增益。",
            "生命值高于 90% 时，获得降低 8% 攻击伤害的护甲增益。",
            "生命值高于 85% 时，获得降低 10% 攻击伤害的护甲增益。",
        ],
        "params": [
            {"hp_min": 0.95, "dmg_red": 0.06}, {"hp_min": 0.90, "dmg_red": 0.08}, {"hp_min": 0.85, "dmg_red": 0.10}
        ],
    },
    "node_resist_melee": {
        "name": "近战抵抗",
        "frame": "MasteryFrame1",
        "tier": 1,
        "req_lvls": [21, 23, 25, 27, 29],
        "req_nodes": [("node_armor", 1)],
        "req_class": None,
        "descs": [
            "受到近战攻击的伤害降低 1%。",
            "受到近战攻击的伤害降低 2%。",
            "受到近战攻击的伤害降低 3%。",
            "受到近战攻击的伤害降低 4%。",
            "受到近战攻击的伤害降低 5%。",
        ],
        "params": [{"melee_red": 0.01}, {"melee_red": 0.02}, {"melee_red": 0.03}, {"melee_red": 0.04}, {"melee_red": 0.05}],
    },
    "node_crit_resist": {
        "name": "暴击抗性",
        "frame": "MasteryFrame0",
        "tier": 0,
        "req_lvls": [23, 24, 25, 26, 27],
        "req_nodes": [("node_resist_melee", 1)],
        "req_class": None,
        "descs": [
            "敌人对我方的暴击几率降低 0.9%。",
            "敌人对我方的暴击几率降低 1.8%。",
            "敌人对我方的暴击几率降低 2.7%。",
            "敌人对我方的暴击几率降低 3.6%。",
            "敌人对我方的暴击几率降低 4.5%。",
        ],
        "params": [{"crit_resist": 0.009}, {"crit_resist": 0.018}, {"crit_resist": 0.027}, {"crit_resist": 0.036}, {"crit_resist": 0.045}],
    },
    "node_critdmg_resist": {
        "name": "暴击伤害抗性",
        "frame": "MasteryFrame0",
        "tier": 0,
        "req_lvls": [23, 24, 25, 26, 27],
        "req_nodes": [("node_resist_melee", 1)],
        "req_class": None,
        "descs": [
            "敌人对我方的暴击伤害降低 6%。",
            "敌人对我方的暴击伤害降低 8%。",
            "敌人对我方的暴击伤害降低 10%。",
            "敌人对我方的暴击伤害降低 12%。",
            "敌人对我方的暴击伤害降低 15%。",
        ],
        "params": [{"crit_dmg_resist": 0.06}, {"crit_dmg_resist": 0.08}, {"crit_dmg_resist": 0.10}, {"crit_dmg_resist": 0.12}, {"crit_dmg_resist": 0.15}],
    },
    "node_resist_ranged": {
        "name": "远程抵抗",
        "frame": "MasteryFrame1",
        "tier": 1,
        "req_lvls": [20, 22, 24, 26, 28],
        "req_nodes": [("node_armor", 1)],
        "req_class": None,
        "descs": [
            "受到远程攻击的伤害降低 1.5%。",
            "受到远程攻击的伤害降低 3.0%。",
            "受到远程攻击的伤害降低 4.5%。",
            "受到远程攻击的伤害降低 6.0%。",
            "受到远程攻击的伤害降低 8.0%。",
        ],
        "params": [{"ranged_red": 0.015}, {"ranged_red": 0.03}, {"ranged_red": 0.045}, {"ranged_red": 0.06}, {"ranged_red": 0.08}],
    },
    "node_egy_resist": {
        "name": "能量抵抗",
        "frame": "MasteryFrame0",
        "tier": 0,
        "req_lvls": [22, 23, 24, 25, 26],
        "req_nodes": [("node_resist_ranged", 1)],
        "req_class": None,
        "descs": [
            "能量抗性 +2%，降低激光与光束类能量伤害。",
            "能量抗性 +3%，降低激光与光束类能量伤害。",
            "能量抗性 +4%，降低激光与光束类能量伤害。",
            "能量抗性 +5%，降低激光与光束类能量伤害。",
            "能量抗性 +6%，降低激光与光束类能量伤害。",
        ],
        "params": [{"energy_red": 0.02}, {"energy_red": 0.03}, {"energy_red": 0.04}, {"energy_red": 0.05}, {"energy_red": 0.06}],
    },
    "node_enh_bl": {
        "name": "强化格挡",
        "frame": "MasteryFrame1",
        "tier": 1,
        "req_lvls": [27, 29, 31, 33, 35],
        "req_nodes": [],
        "req_class": ("defense", 10),
        "descs": [
            "格挡熟练度提升，格挡减伤额外 +5%。",
            "格挡熟练度提升，格挡减伤额外 +7%。",
            "格挡熟练度提升，格挡减伤额外 +9%。",
            "格挡熟练度提升，格挡减伤额外 +11%。",
            "格挡熟练度提升，格挡减伤额外 +14%。",
        ],
        "params": [{"block_red": 0.05}, {"block_red": 0.07}, {"block_red": 0.09}, {"block_red": 0.11}, {"block_red": 0.14}],
    },
    "node_recali": {
        "name": "校准",
        "frame": "MasteryFrame1",
        "tier": 1,
        "req_lvls": [27, 29, 31, 33, 35],
        "req_nodes": [],
        "req_class": ("defense", 10),
        "descs": [
            "每次被眩晕后，下次受眩晕时间缩短 5%（最高 45%）。",
            "每次被眩晕后，下次受眩晕时间缩短 10%（最高 50%）。",
            "每次被眩晕后，下次受眩晕时间缩短 12.5%（最高 50%）。",
            "每次被眩晕后，下次受眩晕时间缩短 25%（最高 50%）。",
            "每次被眩晕后，下次受眩晕时间缩短 55%（最高 55%）。",
        ],
        "params": [
            {"step": 0.05, "max": 0.45}, {"step": 0.10, "max": 0.50},
            {"step": 0.125, "max": 0.50}, {"step": 0.25, "max": 0.50}, {"step": 0.55, "max": 0.55},
        ],
    },
    "node_last_stand": {
        "name": "背水一战",
        "frame": "MasteryFrame2",
        "tier": 2,
        "req_lvls": [32, 35, 38, 41],
        "req_nodes": [("node_enh_bl", 1), ("node_recali", 1)],
        "req_class": ("defense", 10),
        "descs": [
            "生命值低于 5% 时，格挡不再被敌人重击打破。",
            "生命值低于 7% 时，格挡不再被敌人重击打破。",
            "生命值低于 9% 时，格挡不再被敌人重击打破。",
            "生命值低于 11% 时，格挡不再被敌人重击打破。",
        ],
        "params": [{"hp_thresh": 0.05}, {"hp_thresh": 0.07}, {"hp_thresh": 0.09}, {"hp_thresh": 0.11}],
    },
    "node_perfect_bl": {
        "name": "完美格挡",
        "frame": "MasteryFrame1",
        "tier": 1,
        "req_lvls": [31, 33, 35, 37],
        "req_nodes": [("node_last_stand", 1)],
        "req_class": ("defense", 10),
        "custom_costs": [
            tier1_costs(1, 250, 1), tier1_costs(2, 500, 1),
            tier1_costs(3, 750, 2), tier1_costs(4, 1000, 3),
        ],
        "descs": [
            "格挡时有 2% 概率将所受伤害降为 0（对抗特殊攻击时概率减半）。",
            "格挡时有 4% 概率将所受伤害降为 0（对抗特殊攻击时概率减半）。",
            "格挡时有 6% 概率将所受伤害降为 0（对抗特殊攻击时概率减半）。",
            "格挡时有 8% 概率将所受伤害降为 0（对抗特殊攻击时概率减半）。",
        ],
        "params": [{"pb_chance": 0.02}, {"pb_chance": 0.04}, {"pb_chance": 0.06}, {"pb_chance": 0.08}],
    },
    "node_nanorepair": {
        "name": "纳米修复",
        "frame": "MasteryFrame1",
        "tier": 1,
        "req_lvls": [27, 29, 31],
        "req_nodes": [],
        "req_class": ("defense", 10),
        "custom_costs": [tier1_costs(1, 300, 1), tier1_costs(2, 600, 2), tier1_costs(3, 1000, 3)],
        "descs": [
            "每场战斗开局后 40 秒内持续修复共 80 点生命值。",
            "每场战斗开局后 50 秒内持续修复共 200 点生命值。",
            "每场战斗开局后 60 秒内持续修复共 400 点生命值。",
        ],
        "params": [{"heal_hp": 80, "sec": 40}, {"heal_hp": 200, "sec": 50}, {"heal_hp": 400, "sec": 60}],
    },
    "node_feed": {
        "name": "疯狂喂食",
        "frame": "MasteryFrame1",
        "tier": 1,
        "req_lvls": [28, 30, 32, 34, 36],
        "req_nodes": [("node_nanorepair", 1)],
        "req_class": ("defense", 10),
        "descs": [
            "对抗鲨鱼精敌人时，按造成伤害的 4.0%（同盟任务 1.5%）恢复生命值。",
            "对抗鲨鱼精敌人时，按造成伤害的 5.0%（同盟任务 1.9%）恢复生命值。",
            "对抗鲨鱼精敌人时，按造成伤害的 6.5%（同盟任务 2.6%）恢复生命值。",
            "对抗鲨鱼精敌人时，按造成伤害的 8.0%（同盟任务 3.4%）恢复生命值。",
            "对抗鲨鱼精敌人时，按造成伤害的 10.0%（同盟任务 4.5%）恢复生命值。",
        ],
        "params": [
            {"solo_lifesteal": 0.04, "ave_lifesteal": 0.015},
            {"solo_lifesteal": 0.05, "ave_lifesteal": 0.019},
            {"solo_lifesteal": 0.065, "ave_lifesteal": 0.026},
            {"solo_lifesteal": 0.08, "ave_lifesteal": 0.034},
            {"solo_lifesteal": 0.10, "ave_lifesteal": 0.045},
        ],
    },
    "node_willpwr": {
        "name": "顽强意志",
        "frame": "MasteryFrame2",
        "tier": 2,
        "req_lvls": [29, 32, 35, 38, 41],
        "req_nodes": [("node_nanorepair", 1)],
        "req_class": ("defense", 10),
        "descs": [
            "承受流血/燃烧/震击/酸蚀时攻击敌人，按造成伤害的 3.0% 恢复生命值。",
            "承受流血/燃烧/震击/酸蚀时攻击敌人，按造成伤害的 3.9% 恢复生命值。",
            "承受流血/燃烧/震击/酸蚀时攻击敌人，按造成伤害的 5.1% 恢复生命值。",
            "承受流血/燃烧/震击/酸蚀时攻击敌人，按造成伤害的 6.8% 恢复生命值。",
            "承受流血/燃烧/震击/酸蚀时攻击敌人，按造成伤害的 9.0% 恢复生命值。",
        ],
        "params": [{"lifesteal": 0.03}, {"lifesteal": 0.039}, {"lifesteal": 0.051}, {"lifesteal": 0.068}, {"lifesteal": 0.09}],
    },
    "node_bleed_resist": {
        "name": "流血抗性",
        "frame": "MasteryFrame1",
        "tier": 1,
        "req_lvls": [30, 32, 34, 36, 38],
        "req_nodes": [("node_willpwr", 1)],
        "req_class": ("defense", 10),
        "descs": [
            "流血抗性 +14%，降低流血减益造成的伤害。",
            "流血抗性 +16%，降低流血减益造成的伤害。",
            "流血抗性 +20%，降低流血减益造成的伤害。",
            "流血抗性 +25%，降低流血减益造成的伤害。",
            "流血抗性 +33%，降低流血减益造成的伤害。",
        ],
        "params": [{"bleed_red": 0.14}, {"bleed_red": 0.16}, {"bleed_red": 0.20}, {"bleed_red": 0.25}, {"bleed_red": 0.33}],
    },
    "node_sil_pl": {
        "name": "燃烧抗性",
        "frame": "MasteryFrame1",
        "tier": 1,
        "req_lvls": [30, 32, 34, 36, 38],
        "req_nodes": [("node_willpwr", 1)],
        "req_class": ("defense", 10),
        "descs": [
            "热能/燃烧抗性 +5%，降低火焰、爆炸与燃烧减益伤害。",
            "热能/燃烧抗性 +10%，降低火焰、爆炸与燃烧减益伤害。",
            "热能/燃烧抗性 +15%，降低火焰、爆炸与燃烧减益伤害。",
            "热能/燃烧抗性 +20%，降低火焰、爆炸与燃烧减益伤害。",
            "热能/燃烧抗性 +33%，降低火焰、爆炸与燃烧减益伤害。",
        ],
        "params": [{"burn_red": 0.05}, {"burn_red": 0.10}, {"burn_red": 0.15}, {"burn_red": 0.20}, {"burn_red": 0.33}],
    },
    "node_shock_resist": {
        "name": "震击抗性",
        "frame": "MasteryFrame2",
        "tier": 2,
        "req_lvls": [31, 34, 37, 40, 43],
        "req_nodes": [("node_willpwr", 1)],
        "req_class": ("defense", 10),
        "descs": [
            "震击抗性 +5%，降低电击攻击与震击减益伤害。",
            "震击抗性 +10%，降低电击攻击与震击减益伤害。",
            "震击抗性 +15%，降低电击攻击与震击减益伤害。",
            "震击抗性 +20%，降低电击攻击与震击减益伤害。",
            "震击抗性 +33%，降低电击攻击与震击减益伤害。",
        ],
        "params": [{"shock_red": 0.05}, {"shock_red": 0.10}, {"shock_red": 0.15}, {"shock_red": 0.20}, {"shock_red": 0.33}],
    },
    "node_cpctr": {
        "name": "电容器",
        "frame": "MasteryFrame2",
        "tier": 2,
        "req_lvls": [32, 35, 38, 41, 44],
        "req_nodes": [("node_shock_resist", 1)],
        "req_class": ("defense", 10),
        "descs": [
            "受到震击减益伤害时获得 0.3% 能量（瞬时震击获得 1.5% 能量）。",
            "受到震击减益伤害时获得 0.5% 能量（瞬时震击获得 3.0% 能量）。",
            "受到震击减益伤害时获得 0.8% 能量（瞬时震击获得 4.5% 能量）。",
            "受到震击减益伤害时获得 1.0% 能量（瞬时震击获得 6.0% 能量）。",
            "受到震击减益伤害时获得 1.3% 能量（瞬时震击获得 7.5% 能量）。",
        ],
        "params": [
            {"dot_pwr": 0.003, "inst_pwr": 0.015}, {"dot_pwr": 0.005, "inst_pwr": 0.030},
            {"dot_pwr": 0.008, "inst_pwr": 0.045}, {"dot_pwr": 0.010, "inst_pwr": 0.060},
            {"dot_pwr": 0.013, "inst_pwr": 0.075},
        ],
    },
    "node_inhibitor": {
        "name": "抑制器",
        "frame": "MasteryFrame2",
        "tier": 2,
        "req_lvls": [33, 36, 39, 42, 45],
        "req_nodes": [("node_shock_resist", 1)],
        "req_class": ("defense", 10),
        "descs": [
            "敌人眩晕时能量获取降低 20%，被震击时能量获取降低 2%。",
            "敌人眩晕时能量获取降低 25%，被震击时能量获取降低 4%。",
            "敌人眩晕时能量获取降低 33%，被震击时能量获取降低 6%。",
            "敌人眩晕时能量获取降低 50%，被震击时能量获取降低 8%。",
            "敌人眩晕时能量获取降低 66%，被震击时能量获取降低 10%。",
        ],
        "params": [
            {"stun_pwr_red": 0.20, "shock_pwr_red": 0.02},
            {"stun_pwr_red": 0.25, "shock_pwr_red": 0.04},
            {"stun_pwr_red": 0.33, "shock_pwr_red": 0.06},
            {"stun_pwr_red": 0.50, "shock_pwr_red": 0.08},
            {"stun_pwr_red": 0.66, "shock_pwr_red": 0.10},
        ],
    },
}


def main():
    with open(SRC_LAYOUT, "r", encoding="utf-8") as f:
        src = json.load(f)["result"]

    src_nodes = {n["id"]: n for n in src["nodes"]}
    assert len(MASTERIES_SPEC) == 39, f"Expected 39 masteries, got {len(MASTERIES_SPEC)}"
    assert set(MASTERIES_SPEC.keys()) == set(src_nodes.keys()), (
        f"Node ID mismatch: extra={set(MASTERIES_SPEC)-set(src_nodes)}, missing={set(src_nodes)-set(MASTERIES_SPEC)}"
    )

    out_nodes = []
    buff_defs = {}

    for src_n in src["nodes"]:
        nid = src_n["id"]
        spec = MASTERIES_SPEC[nid]
        max_rank = len(spec["req_lvls"])
        assert len(spec["descs"]) == max_rank and len(spec["params"]) == max_rank, f"Rank length mismatch for {nid}"

        levels = []
        for idx in range(max_rank):
            rank = idx + 1
            if "custom_costs" in spec:
                unlock_cost, cost = spec["custom_costs"][idx]
            elif spec["tier"] == 0:
                unlock_cost, cost = tier0_costs(rank)
            elif spec["tier"] == 1:
                unlock_cost, cost = tier1_costs(rank)
            else:
                unlock_cost, cost = tier2_costs(rank)

            req_nodes = [{"nodeId": r_nid, "nodeLevel": r_lvl} for (r_nid, r_lvl) in spec["req_nodes"]]
            if rank > 1:
                req_nodes.append({"nodeId": nid, "nodeLevel": rank - 1})

            req_class = []
            if spec["req_class"] is not None:
                req_class.append({"classId": spec["req_class"][0], "value": spec["req_class"][1]})

            buff_id = f"mastery_{nid}_r{rank}"
            buff_defs[buff_id] = {
                "id": buff_id,
                "loc_name": f"{spec['name']} {rank}阶",
                "loc_desc": spec["descs"][idx],
                "scope": "user",
                "buffType": "mastery",
                "group": "mastery",
                "valueType": "str",
                "valueStr": [buff_id],
                "hasDuration": False,
                "p": {"nodeId": nid, "rank": str(rank)},
            }

            grants = [{"type": "buff", "data": buff_id, "quantity": 1}]
            ungrants = []
            if rank > 1:
                ungrants.append({"type": "buff", "data": f"mastery_{nid}_r{rank-1}", "quantity": 1})

            levels.append({
                "nodeId": nid,
                "level": rank,
                "reqLvl": shift_lvl(spec["req_lvls"][idx]),
                "description": spec["descs"][idx],
                "cost": cost,
                "unlockCost": unlock_cost,
                "reqNodes": req_nodes,
                "reqClassSpend": req_class,
                "grants": grants,
                "ungrants": ungrants,
                "params": spec["params"][idx],
            })

        out_nodes.append({
            "id": nid,
            "type": src_n["type"],
            "status": "Enabled",
            "name": spec["name"],
            "description": spec["descs"][0],
            "frame": spec["frame"],
            "icon": src_n["icon"],
            "tier": spec["tier"],
            "levels": levels,
        })

    out_trees = []
    for t in src["trees"]:
        tc = dict(t)
        # Clear raw loc-key name so MasteriesScreenPresentation uses Localizer.Format("ID_UI_MASTERIES_*_FORMAT", pts)
        if str(tc.get("name", "")).startswith("ID_UI_MASTERIES_"):
            tc["name"] = ""
        out_trees.append(tc)

    catalog = {
        "version": 1,
        "unlockLevel": 5,
        "maxPoints": 56,
        "treeClasses": src["treeClasses"],
        "trees": out_trees,
        "nodes": out_nodes,
        "buffDefs": buff_defs,
    }

    os.makedirs(os.path.dirname(OUT_PATH), exist_ok=True)
    with open(OUT_PATH, "w", encoding="utf-8") as f:
        json.dump(catalog, f, ensure_ascii=False, indent=2)
    print(f"Generated {OUT_PATH}: {len(out_nodes)} nodes, {len(buff_defs)} level buffs")


if __name__ == "__main__":
    main()

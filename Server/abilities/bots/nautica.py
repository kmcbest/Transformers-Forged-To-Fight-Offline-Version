#!/usr/bin/env python3
"""
Bot Ability Implementation: 小淘气 (Nautica)
============================================
Bot ID: nautica_gs
阵营: 汽车人 (Autobot) | 职业: 科技系 (Tech)

【双模式重击切换机制】：
-----------------------------------------------------------------------------
1. [开局被动 - 炮击模式 / Cannon Mode]
   - 开局默认进入炮击模式，HUD 显示白色炮击图标 (\\uE902)。
   - 处于炮击模式时，重击变形为潜艇背部火炮远程炮击 (move_heavy_nautica_shoot)。
2. [长按防御切换 - 冲撞模式 / Ram Mode]
   - 在战斗中按住防御 1.0 秒，切换至冲撞模式。
   - 图标切换为白色冲撞图标 (\\uE184)。
   - 处于冲撞模式时，重击变形为潜艇近战冲撞 (move_heavy_chromia_donut)。
   - 再次按住防御 1.0 秒可无缝切换回炮击模式。
-----------------------------------------------------------------------------
"""

import sys
if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8')
if hasattr(sys.stderr, 'reconfigure'):
    sys.stderr.reconfigure(encoding='utf-8')

from ..core import (
    AbilityColor,
    make_statmod_appearance,
    validate_statmod,
)
from ..registry import register_bot

BOT_ID = "nautica_gs"


@register_bot(BOT_ID, name_zh="小淘气", desc="汽车人量子潜艇战士，长按防御1秒切换炮击模式(远程重击放炮)与冲撞模式(近战重击冲撞)")
def build_nautica_abilities(base_hp: float = 36500.0, base_atk: float = 2720.0):
    mods = {}
    appears = {}
    buffs = {}

    # 1. 炮击模式 (Cannon Mode): 白色 E902 图标，开局常驻
    appr_cannon = make_statmod_appearance(
        appr_id="appr_nautica_cannon_mode",
        callout_text="炮击模式",
        desc="小淘气处于炮击模式，重击变形为潜艇远程炮击",
        short_desc="炮击模式",
        pua_icon="\uE902",
        color=AbilityColor.WHITE_SPECIAL,
        show_callout=True,
        active_desc="炮击模式",
    )
    mod_cannon = {
        "id": "nautica_cannon_mode",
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
        "st": 1,
        "g": "nautica_stance",
        "gc": 0.0,
        "gcv": "",
        "rcv": "",
        "ti": 0,
        "a": ["appr_nautica_cannon_mode"],
        "au": [],
        "rh": 0.0,
        "ra": 0.0,
    }
    validate_statmod(mod_cannon)
    mods["nautica_cannon_mode"] = mod_cannon
    appears["appr_nautica_cannon_mode"] = appr_cannon

    # 2. 冲撞模式 (Ram Mode): 白色 E184 图标，持防1秒切换
    appr_ram = make_statmod_appearance(
        appr_id="appr_nautica_ram_mode",
        callout_text="冲撞模式",
        desc="小淘气处于冲撞模式，重击变形为潜艇近战冲撞",
        short_desc="冲撞模式",
        pua_icon="\uE184",
        color=AbilityColor.WHITE_SPECIAL,
        show_callout=True,
        active_desc="冲撞模式",
    )
    mod_ram = {
        "id": "nautica_ram_mode",
        "t": "attack_buff",
        "tm": "",
        "tr": [],
        "uit": [],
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
        "st": 1,
        "g": "nautica_stance",
        "gc": 0.0,
        "gcv": "",
        "rcv": "",
        "ti": 0,
        "a": ["appr_nautica_ram_mode"],
        "au": [],
        "rh": 0.0,
        "ra": 0.0,
    }
    validate_statmod(mod_ram)
    mods["nautica_ram_mode"] = mod_ram
    appears["appr_nautica_ram_mode"] = appr_ram

    return mods, appears, buffs

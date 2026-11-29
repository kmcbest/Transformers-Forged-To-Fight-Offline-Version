---
name: tftf_ability_authoring
description: "Standard authoring pipeline and quality gate guide for implementing character abilities in Transformers: Forged to Fight (TFTF). Use when creating or updating bot-specific abilities under Server/abilities/bots/, querying official Chinese skill descriptions from the database, adhering to the two-layer contract (re_notes/ability_engine_contract.md & Server/abilities/contract_schema.json), and validating via tools/validate_bot_ability.py and tools/snapshot_abilities.py."
---

# TFTF Character Ability Authoring Guide & Standard Protocol
# (变形金刚：百炼为战 角色技能工业化流水线编写指南)

本指南为所有参与 TFTF 离线版角色专属战斗能力（Passive / Buff / Debuff / Special Effects）制作的 Agent 与开发者提供统一规范、代码模板、底层契约与自动化验收门禁。

---

## 1. 架构与目录权责分工 (Architecture & Directory Layout)

技能系统采用三层解耦架构，严禁将所有英雄逻辑堆砌在单个单体文件中：

```
Server/
  ├── gamedata.py                     # [顶层总装配] 全局单一真理源，组装所有角色 stat_mods 与 buffs
  └── abilities/                      # [中层核心库与中枢包]
        ├── __init__.py               # 对外统一 Facade 接口 (bot_abilities, build_stat_modifiers, build_buffs_*)
        ├── core.py                   # 通用机制模板工厂 (make_bleed_statmod, etc.) 与 IL2CPP 契约校验器
        ├── registry.py               # 机器人能力动态自动扫描与注册引擎 (@register_bot)
        ├── sp_callouts.py            # 全员 78 位英雄 SP1/SP2/SP3 呼出大字与外观映射
        └── bots/                     # [底层角色能力库] 每个英雄独立一个 .py 文件
              ├── __init__.py
              ├── arcee.py            # 官方标杆范例 (侦察兵阿尔茜：爆头直伤、流血、冲锋反制)
              ├── windblade.py        # 风刃 (待编写)
              ├── drift.py            # 漂移 (待编写)
              └── <bot_id>.py         # 其他任意英雄独立模块
```

---

## 1.5 运行环境与脚本编码铁律 (Execution & Python Encoding Protocol)

**强制标准输出 UTF-8 重定向 (防 Windows GBK 崩溃)**：
由于开发机为 Windows PowerShell 环境，默认终端编码为 GBK。所有与技能相关的调试脚本、校验脚本（如 `tools/validate_bot_ability.py`、单测脚本）在向终端打印中文字符或 Emoji 符号（如 `✅`, `❌`, `⚡`）时，**必须在文件头部强制加入 UTF-8 重定向，杜绝 `UnicodeEncodeError`**：
```python
import sys
if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8')
if hasattr(sys.stderr, 'reconfigure'):
    sys.stderr.reconfigure(encoding='utf-8')
```

---

## 1.6 必杀技呼出大字（SP Callout）独立命名铁律 (SP Callout Decoupling Protocol)

**借动作绝不借名字（Decouple Animation from Skill Identification）**：
- 角色借用外部角色的动作或子弹时，严禁在 `sp_callouts.py` 中直接借用被借者的语言键值！
- 所有机体统一使用自身 BotID 全大写格式绑定专属三连 Key：
  ```python
  "bot_id": (
      "ID_SPECIAL_ATTACK_" + bot_id.upper() + "_0",
      "ID_SPECIAL_ATTACK_" + bot_id.upper() + "_1",
      "ID_SPECIAL_ATTACK_" + bot_id.upper() + "_2",
  )
  ```
- 技能真理源登记在 `Server/tftf_database.db` 与 `assets/xlate/custom_special_attacks.json`，运行 `python tools/generate_special_attacks.py` 自动生成 C 层升序查找字典 `tools/nativehook/special_attacks_zh.h`。即使暂时无具体名称也生成专属占位符，绝不污染或错乱其他角色。

---

## 2. 编写步骤与流程规范 (Step-by-Step Workflow)

制作任何新英雄能力时，严格遵循以下 4 步工业化流程：

### 步骤 1：查询官方技能真理源 (Ground Truth)

严禁凭空编造技能参数与触发条件。必须从官方技能真理源获取角色的官方中英文描述、机制说明与 6/60 基准数值。

> [!IMPORTANT]
> **真理源查询优先级规范（Priority Order）**：
> 1. **【最优先·首选】在线静态真理源 CDN API**：免鉴权、零延迟、全球 CDN 缓存，任何环境下的 Agent 均可直接 HTTP 请求，无需依赖本地环境与数据库同步。
> 2. **【次选】在线网页端交互与 Prompt 生成器 (`https://kmcbest.github.io/tftfr/api.html`)**：支持可视化浏览与一键生成 LLM 专用的 Markdown / Hook Prompt。
> 3. **【实时在线】动态云数据库 (Upstash KV REST)**：支持实时动态修改的云端 KV 数据库。
> 4. **【本地离线】本地校验门禁与 SQLite 数据库**：当无网络连接或离线开发时，使用本地 `Server/tftf_database.db` 或校验脚本。

#### 1.1 【最优先】在线静态真理源 CDN API (Online Endpoints)
| 资源 | URL 端点 | 说明 |
| :--- | :--- | :--- |
| **单机体详细档案【核心】** | `https://kmcbest.github.io/tftfr/data/characters/{bot_id}.json` | **最常用**：指定机体的所有基础能力、被动、特殊技 (SP1/SP2/SP3)、觉醒技 (Signature) 与协同羁绊及 6/60 基准属性 |
| **全角色技能总库** | `https://kmcbest.github.io/tftfr/data/all_abilities.json` | 包含全部 78 位角色、1324 项技能及机制描述的完整字典 |
| **全角色概览与 6/60 属性** | `https://kmcbest.github.io/tftfr/data/overview.json` | 阵营、职业默认倍率、生命值 (HP)、攻击力 (ATK)、评分 (Rating) |
| **PUA 专用字体码表** | `https://kmcbest.github.io/tftfr/data/pua_icons.json` | 游戏中所有派系、职业与战技图标的 Unicode 十六进制码 |

**智能体 2 行代码直接获取技能真理源 (Python 接入范例)**：
```python
import json, urllib.request

url = f"https://kmcbest.github.io/tftfr/data/characters/{bot_id}.json"
bot = json.loads(urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "TFTF-Agent/1.0"})).read().decode("utf-8"))

print(f"角色: {bot['name_zh']} ({bot['name_en']}), 6/60 HP: {bot['hp']}, ATK: {bot['attack']}")
for ab in bot.get("abilities", []):
    print(f"[{ab['category'].upper()}] {ab['title_zh']} ({ab.get('title_en', '')}): {ab['desc_zh']}")
```

#### 1.2 在线网页端交互与 Prompt 生成器
- **在线网址**: `https://kmcbest.github.io/tftfr/api.html`
- **Agent 便捷参数**:
  - `?bot=grimlock` 或 `?bid=grimlock_gs_mp08`：指定角色名或 ID（亦支持中文如 `?bot=钢锁`）。
  - `?format=markdown`：生成可直接喂给大模型 (LLM) 进行代码编写的标准 Prompt。
  - `?format=json`：输出标准结构化 JSON。
  - `?format=hooks`：输出 C / Python Hook 代码脚手架。

#### 1.3 动态云数据库 (Upstash KV REST)
- **REST URL**: `https://deciding-bulldog-136761.upstash.io`
- **只读 Token**: `ggAAAAAAAhY5AAIgcDG7a511dMnvUap5JjML7kdCMH0hQAG95-3BtwD6YEaFeQ`
- **查询方式**:
  ```bash
  curl -H "Authorization: Bearer ggAAAAAAAhY5AAIgcDG7a511dMnvUap5JjML7kdCMH0hQAG95-3BtwD6YEaFeQ" \
       https://deciding-bulldog-136761.upstash.io/get/tftf:char:{bot_id}
  ```

#### 1.4 【本地备选】本地工具与 SQLite 检索
当离线运行或需要快速本地排查时使用：
- **方式 A（本地校验器）**：
  ```bash
  python tools/validate_bot_ability.py <bot_id>
  ```
  校验器会在开头直接打印收录的所有被动、必杀加成、协同加成及其中英文描述（本地无 DB 时会自动 fallback 在线 API）。
- **方式 B（本地 SQL 检索）**：
  ```sql
  SELECT category, title_zh, title_en, desc_zh, desc_en, pua_icon, sort_order
  FROM character_abilities
  WHERE bot_id = '<bot_id>'
  ORDER BY sort_order;
  ```
- **方式 C（本地 Web API）**：
  - 请求 `http://127.0.0.1:8888/api/character/<bot_id>`（本地 `tools/db_server.py` 服务运行中）。

---

### 步骤 2：在 `Server/abilities/bots/` 创建或增量追加独立 py 文件

以 `arcee.py` 为标准模板，创建或更新 `Server/abilities/bots/<hero_alias>.py`。

> [!IMPORTANT]
> **已有机器人文件增量追加与冲突保护铁律 (Append Only, Never Overwrite)**：
> 1. **增量追加，严禁覆盖 (Append Only)**：当目标机器人在 `Server/abilities/bots/` 已经存在相应的 `.py` 实现文件时，**严禁直接全量覆盖原有文件**！必须在现有 `build_<hero>_abilities()` 函数中增量追加新技能或新机制，完好保留此前已实现并通过门禁验收的既有能力。
> 2. **存在冲突，立即暂停询问用户 (Pause on Conflict)**：如果在追加新技能时发现与现有逻辑存在冲突（包括但不限于：`mod_id` 命名冲突、触发器 `tr`/`trs` 互斥或竞争、机制数值矛盾、或者官方真理源描述与当前已有代码存在设计歧义），**严禁擅自做主进行强行覆盖或篡改，必须立即暂停执行并向用户说明冲突详情与备选方案，待用户明确指示后再继续**。

#### 核心代码规范要求：
1. **模块文档字符串 (Docstring)**：必须逐字列出真理源的官方中文描述，并清晰注明对应的代码实现方案。
2. **注册装饰器**：使用 `@register_bot(BOT_ID, name_zh="...", desc="...")`。
3. **函数签名**：`def build_<hero>_abilities(base_hp: float = 34850.0, base_atk: float = 3485.0):`
   - 基准属性默认传入 5星50级 数值，所有伤害、护盾与回复均基于 `base_atk` 或 `base_hp` 动态计算百分比。
4. **返回值**：统一返回 `(mods, appears, buffs)` 三元组：
   - `mods`: `{ mod_id: stat_mod_dict }`
   - `appears`: `{ appr_id: appear_dict }`
   - `buffs`: `{ buff_id: buff_dict }`（可为空字典 `{}`）

---

### 步骤 3：底层 IL2CPP 契约四大铁律 (Critical Contract Rules)

> [!CAUTION]
> 客户端 IL2CPP 反编译 C# 代码对数据结构有强类型要求，违反以下铁律会导致游戏黑屏、数值为 0 或跳字错位！

1. **颜色代码纯 6 位 Hex 铁律**：
   - `tc`, `gt`, `gb`, `bc` 必须为纯 6 位十六进制字符串（如 `"FF0000"` 表示纯红，`"FFE066"` 表示金黄）。
   - **严禁带 `#` 前缀！** 客户端解析器如果遇到 `#`，会将字符按每位解析，导致纯红 `#FF0000` 被错位解析成黄色！
2. **单次 Tick 伤害截断铁律**：
   - TFTF 持续伤害机制在客户端每 0.5 秒结算一次（即持续 $d$ 秒总共有 $d \times 2.0$ 次 Tick）。
   - 修饰器的 `m` 字段是持续时间内的**总伤害绝对值**，单跳伤害公式为：
     $$\text{dmg\_per\_tick} = \frac{m}{d \times 2.0}$$
   - **如果 $\text{dmg\_per\_tick} < 1.0$，IL2CPP 客户端在强制转为整型时会截断为 0，导致完全静默无伤害！**
3. **List 包装铁律**：
   - `tr`（触发器列表）、`uit`（UI 触发器列表）、`a`（外观 ID 列表）、`au`（更新外观 ID 列表）必须是 Python `list`（如 `["onCrit"]`），绝不能传单个 `str`。
4. **目标与演员 (Target Actor)**：
   - 负面效果 / 流血 / 扣血：`ta: "opponent"`，`mt: "debuff"`，`s: "none"`。
   - 自身增益 / 护盾 / 呼出：`ta: "self"`，`mt: "buff"` 或 `"passive"`。
5. **呼出大字 `callout_text` 禁止自编术语铁律 (Use Official DB Basic/Skill Terms Only)**：
   - `callout_text`（最终映射到外观字典的 `st` / `a` / `ps`）**严禁由 AI 顺手杜撰文艺或修饰性词组**（例如将“燃烧”写成“导弹灼烧”“地毯焚烧”，将“流血”写成“撕裂流血”等）。
   - **一律优先直接取自该角色真理源的 `basic_abilities`（基础能力词条）或对应技能的官方 `title_zh`**（如“燃烧”、“流血”、“眩晕”、“破甲”、“震击”、“追猎”）；仅当数据库中确实找不到对应词条时，方可采用最朴素准确的通用游戏术语补全。

---

## 3. 标准代码范例 (Canonical Reference: `arcee.py`)

```python
#!/usr/bin/env python3
"""
Bot Ability Implementation: 阿尔茜 (Arcee)
=========================================
Bot ID: arcee_gs_deluxe2014
阵营: 汽车人 (Autobot) | 职业: 侦察兵 (Scout)

【官方技能真理源对照 (来自 character_abilities 数据库)】：
-----------------------------------------------------------------------------
1. [被动 - 爆头 / Head Shot]
   - 官方描述: "远距离攻击有 50% 几率造成爆头，立刻造成 60% 攻击力，并在 3 秒内造成相当于 60% 攻击力的流血伤害。"
   - 实现方案:
     a) arcee_headshot_direct: 触发 onCrit，限制 level=Ranged,Special1，造成 60% ATK 额外直伤。
     b) arcee_headshot_dot: 触发 onCrit，限制 level=Ranged,Special1 且目标非冲刺 (opponent:state!=Dash,Run)，
        造成 60% ATK 流血伤害持续 3.0 秒。呼出文字: "BLEED"。

2. [被动 - 冲锋反制 / Headshot Rush]
   - 官方描述: "对处于前冲或奔跑状态的敌人造成爆头时，100% 造成极速流血。"
   - 实现方案:
     c) arcee_headshot_rush: 触发 onCrit，限制 level=Ranged,Special1 且目标正在冲刺 (opponent:state=Dash,Run)，
        100% 概率施加 3 秒流血。呼出文字: "HEADSHOT"。

3. [特殊技 2 - 致命核心 / Special Attack 2 Bleed]
   - 官方描述: "提高远程伤害与射速，并造成持续 4 秒相当于 108% 攻击力的流血伤害。"
   - 实现方案:
     d) arcee_s2_bleed: 触发 onCrit，限制 level=Special2，造成 108% ATK 流血伤害持续 4.0 秒。呼出文字: "BLEED"。
-----------------------------------------------------------------------------
"""

from ..core import make_bleed_statmod, make_direct_dmg_statmod
from ..registry import register_bot

BOT_ID = "arcee_gs_deluxe2014"


@register_bot(BOT_ID, name_zh="阿尔茜", desc="侦察兵，爆头直伤与流血、冲锋反制")
def build_arcee_abilities(base_hp: float = 34850.0, base_atk: float = 3485.0):
    mods = {}
    appears = {}
    buffs = {}

    # 1. 爆头直接扣血 (60% ATK: 3485 * 0.6 = 2091)
    m1, a1 = make_direct_dmg_statmod(
        mod_id="arcee_headshot_direct",
        dmg=base_atk * 0.60,
        chance=0.5,
        trigger="onCrit",
        trigger_scope="level=Ranged,Special1",
        buff_id="dmg_direct",
    )
    mods.update(m1)
    appears.update(a1)

    # 2. 爆头流血 3 秒 DOT (60% ATK: 3485 * 0.6 = 2091, 50% 几率, 敌非前冲状态)
    m2, a2 = make_bleed_statmod(
        mod_id="arcee_headshot_dot",
        duration=3.0,
        total_dmg=base_atk * 0.60,
        chance=0.5,
        trigger="onCrit",
        trigger_scope="level=Ranged,Special1;opponent:state!=Dash,Run",
        appr_id="appr_arcee_bleed",
        callout_text="BLEED",
        buff_id="dmg_bleed",
    )
    mods.update(m2)
    appears.update(a2)

    # 3. 爆头冲锋反制 3 秒流血 (60% ATK, 100% 必发, 敌处于 Dash/Run 状态)
    m3, a3 = make_bleed_statmod(
        mod_id="arcee_headshot_rush",
        duration=3.0,
        total_dmg=base_atk * 0.60,
        chance=1.0,
        trigger="onCrit",
        trigger_scope="level=Ranged,Special1;opponent:state=Dash,Run",
        appr_id="appr_arcee_headshot",
        callout_text="HEADSHOT",
        buff_id="dmg_bleed",
    )
    mods.update(m3)
    appears.update(a3)

    # 4. S2 暴击流血 4 秒 DOT (108% ATK: 3485 * 1.08 = 3764, 100% 几率)
    m4, a4 = make_bleed_statmod(
        mod_id="arcee_s2_bleed",
        duration=4.0,
        total_dmg=float(round(base_atk * 1.08)),
        chance=1.0,
        trigger="onCrit",
        trigger_scope="level=Special2",
        appr_id="appr_arcee_bleed",
        callout_text="BLEED",
        buff_id="dmg_bleed",
    )
    mods.update(m4)
    appears.update(a4)

    return mods, appears, buffs
```

---

## 4. 自动化质量门禁与验收 (Quality Gate & Validation)

完成代码编写后，必须在终端执行以下门禁检验。**有任何错误（Error）均不得合并！**

> [!IMPORTANT]
> **二层收口铁律（必读）**：
> - 所有允许的 `tr` 和 `trs` 均固化在 `Server/abilities/contract_schema.json` 与 `re_notes/ability_engine_contract.md` 中。
> - **禁止**在 Python `trs` 中使用 `isLastHit`、`dmgFlags=`、`index=`、`count=`、`opp.status`、`self.status`、`target_has_bleed`；多段与状态条件联动**一律设 `tr: []` 并写入 `tools/nativehook/skills/bots/skill_<bot>.c`**，由 C 主动调用 `skill_apply_buff`。
> - **严禁**修改 `tools/nativehook/hook.c` 添加任何角色特判（总线已冻结）。

```powershell
# 1. 验证目标角色的 Schema 与底层契约（默认严格阻断模式）
$env:PYTHONIOENCODING="utf-8"; python tools/validate_bot_ability.py <bot_id> --strict

# 2. 验证全库快照，确保没有误伤其他老角色
$env:PYTHONIOENCODING="utf-8"; python tools/snapshot_abilities.py --check --allow <bot_id>

# 3. 全量严格门禁与 NativeHook 双目标编译
$env:PYTHONIOENCODING="utf-8"; python tools/validate_bot_ability.py --all --strict
$env:PYTHONIOENCODING="utf-8"; python tools/build_hook.py
$env:PYTHONIOENCODING="utf-8"; python tools/build_hook.py --autotest
```

通过上述校验后，新角色技能将自动被 `Server/gamedata.py` 动态加载并烘焙至离线数据包中，C 模块会随 `build_hook.py` 自动扫描 `tools/nativehook/skills/` 编入 `libdothook.so`。

---

## 5. 靶场实机验收流程与 MuMu 15 热部署 (Autotest Workflow)

在提交真机重打包之前，应按 [AUTOTEST_SKILL_WORKFLOW.md](file:///e:/Agent/TFTF/re_notes/AUTOTEST_SKILL_WORKFLOW.md) 执行靶场验证：
- **通用战斗表现验收基本要求（所有后续角色强制必检）**：
  - **跑过的默认不重跑（增量复测）**：已经实机验证通过的剧本默认不再重跑；仅对失败修改项或直接受影响剧本用 `--only <indices>` 或单独指定 `.json` 增量复测，无关已过剧本仅靠全库离线门禁守护。
  - **规避/闪避绿字 Callout**：凡拥有被动“近战规避”、“远程规避”或“全攻击规避”的角色，在 `on_evade_check` 成功规避时，**必须通过 `on_evade_triggered`（如 `skill_apply_buff_dur(evader_p, "gp_evade_callout", 1.0f)` 或专属无图标规避 Callout）在游戏界面弹出绿色“规避”飘字**，且靶场剧本 `must_apply_buffs` 必须显式校验 `gp_evade_callout` / 对应 Callout 的触发计数。
  - **目眩等减益图标红字红标**：目眩属于减益（`mt="debuff"`），统一使用红色减益图标与配色方案，禁止误用非减益色。
  - **SP3“技能完成后/结束时”控制计时起点**：必须在 `on_special_state(entered=0)`（SP3 结束退出时）才挂眩晕/计时，禁止在末击命中时提前挂晕消耗演出时长。
  - **活 AI (`freeze_ai: 0`) 场景隔离**：常规交互验证保持 `freeze_ai: 1`；仅测试 AI 行为决策倾向（如混乱诱发 S 技）时才另设独立活 AI 专项剧本。
- **默认工作流（先审后验）**：先从技能描述拆解出编号测试剧本表给用户审阅，确认后再转为 `tools/autotest_scenarios/<bot>_test_*.json` 逐条执行。
- **特指工作流（先验后审）**：仅当用户明确要求时先自主生成 JSON 自测，严格遵守 **3 轮失败熔断**（连续 3 次修改后仍失败立即停止汇报）。
- **秒级热部署执行**（无需重编 1.39GB APK）：
  ```powershell
  $env:PYTHONIOENCODING="utf-8"; python tools/run_autotest.py --deploy --serial 127.0.0.1:7555 --scenarios <scenario1.json> [<scenario2.json> ...] [--only 1,3]
  ```

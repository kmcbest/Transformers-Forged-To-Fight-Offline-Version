---
name: tftf_upstream_ability_authoring
description: Authoring standard and quality gates for bot combat abilities in TFTF forward-engineered project (Go server + C# BotSkillBase + stat_modifiers/stat_mod_appears + official HUD color palette).
---

# TFTF 正向工程角色技能与 HUD 图标开发规范

本技能适用于 `TFTF-upstream` 中的 C# 战斗技能系统（`mono310/launcher/shell/Tftf/Skills/Bots/*Skill.cs`）与服务端数据（`Server/data/stat_modifiers.json`、`Server/data/stat_mod_appears.json`、`Server/data/ui_profiles.json`）。

## 1. 架构分工
- **C# 战斗逻辑**：`mono310/launcher/shell/Tftf/Skills/Bots/<BotName>Skill.cs` 继承 `BotSkillBase`，在 `TftfSkillDispatcher.cs` 中注册，并在 `mono310/launcher/shell/Tftf/Skills/Tests/` 中编写对应的无头单元测试。
- **数据与视觉外观**：
  - `Server/data/stat_modifiers.json`：定义 Buff/Debuff ID、类型 `t`、持续时间 `d`、外观引用 `a`。
  - `Server/data/stat_mod_appears.json`：定义 HUD 图标字形 `t`、呼出大字 `a`/`st`/`ps`、颜色 `tc`/`gt`/`gb`。
  - `Server/data/ui_profiles.json` & `Server/data/museum_custom_strings*.txt`：定义角色详情页技能描述。

## 2. 官方 HUD 图标颜色规范铁律（严禁全绿！）
在 `Server/data/stat_mod_appears.json` 中，所有 `tc` / `gt` / `gb` **必须使用不带 `#` 的 6 位纯十六进制**，且严格遵守官方战斗 HUD 调色板（**严禁将攻击/暴击/护甲/能量/不可阻挡等正面增益偷懒写成 `4ADE80` 绿色**）：

| 语义分类 | 适用能力示例 | `tc` / `gt` | `gb` |
| :--- | :--- | :--- | :--- |
| **红色（减益）** | 流血、震击、燃烧、破甲、能量锁定/流失、攻击/暴击降低 | `EF4444` | `B91C1C` |
| **橙色（伤害增益）** | 近战/远程/攻击/特殊技伤害增益、狂怒、暴击几率、暴击伤害 | `FF8800` | `DD6600` |
| **黄色（状态/控制）** | 不可阻挡、眩晕、失控 | `FFE000` | `FFAA00` |
| **蓝色（防御增益）** | 护甲增益、减伤护盾、伤害抗性 | `29EBF4` | `00C5E8` |
| **绿色（生命/规避/净化）** | 修复、治疗、生命窃取、近战/远程规避、净化 | `10B981` | `059669` |
| **浅紫（能量增益）** | 能量获取、能量功率提升、能量涌动 | `C4BBF8` | `7E22CE` |
| **深紫（特殊邪恶）** | 暗天陨黑暗充能、威震天融合炮、紫盾 | `FF00FF` | `9333EA` |
| **白色（特殊机制）** | 形态切换标识、通用不朽/抑制夹钳 | `FFFFFF` | `D1D5DB` |
| **灰色（冷却/过渡）** | 冷却倒计时、预热等待 | `CBD5E1` | `94A3B8` |

## 3. 战斗逻辑关键契约
- **规避双支截断**：实现概率规避（`OnEvadeCheck`）时，未掷中分支必须显式截断返回（不能落回默认 100% 规避），且命中时触发 `gp_evade_callout`。
- **攻击增减益显式缩放**：`attack_buff` / `attack_debuff` 客户端仅渲染图标，必须在 C# `OnHitConnected` 中按层数显式缩放伤害。
- **同步到 `ShellProject`**：新增或修改 `mono310/launcher/shell/Tftf/Skills/` 后，必须同步到 `C:\tftf_nvme_cache\ShellProject\Assets\Plugins\Assembly-CSharp-firstpass\Tftf\Skills\` 再编译 Unity。

## 4. 必跑门禁
```powershell
$env:PYTHONIOENCODING="utf-8"; python tools/check_csharp_skills.py
$env:PYTHONIOENCODING="utf-8"; python tools/build_go_server.py --test
```

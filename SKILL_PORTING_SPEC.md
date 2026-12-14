# 外部 AI 技能迁移标准作业规范（`Tftf.Skills` 正向 C# 流水线）

> **适用对象**：任何外部 AI Agent（Claude / Gemini / Codex 等）或协作者，用于将逆向工程库已验证的角色技能批量迁移至正向 `kmcfe` 分支的纯 C# 技能体系（`Tftf.Skills`）。  
> **核心原则**：严禁修改共享引擎底座；严格按样板翻译；必须通过 `python tools/check_csharp_skills.py` 全绿门禁才算完成交付。

---

## 一、物理边界：只读禁区 vs 允许修改区

### 1. 只读禁区（严禁修改！）
以下共享底座文件对单角色迁移任务**严格只读**：
- `mono310/launcher/shell/Tftf/Skills/SkillTypes.cs`
- `mono310/launcher/shell/TftfMain/UnitySkillBridge.cs`
- `mono310/scripts/compat310.py`
- `Server/*.lbl`（`gamedata.lbl` / `fakeserver.lbl` / `upgrades.lbl` 等）

> **遇阻即停规则**：若目标角色的逆向 `skill_<bot>.c` 调用了 `SkillTypes.cs` 中不存在的桥接方法或回调，**立刻停止编码并向用户汇报缺失的方法名**，严禁私自修改上述共享文件或绕过接口硬写黑魔法。

### 2. 允许交付区（每个角色仅改这 4 处）
1. **新增技能类**：`mono310/launcher/shell/Tftf/Skills/Bots/<BotName>Skill.cs`
2. **注册分发器**：在 `mono310/launcher/shell/Tftf/Skills/TftfSkillDispatcher.cs` 构造函数中 `Register(new <BotName>Skill());`
3. **补齐静态配表**：将该角色的修饰器与外观写入 `Server/data/stat_modifiers.json` 和 `Server/data/stat_mod_appears.json`（推荐通过 Python 导出脚本直接从逆向库 `Server/abilities/bots/<bot>.py` 转换，避免手抄出错）
4. **补齐纯 C# 单测**：在 `tools/test_skills_csharp.cs` 中为该角色的**每条核心技能**新增至少 1 个 `Assert(...)` 断言用例

---

## 二、极简输入包（每次发包只喂这 5 个文件，省 90% Token）

每次派单建议 **1～3 个角色**，只提供以下上下文，不要全库乱扫：
1. 本规范文档：`SKILL_PORTING_SPEC.md`
2. 接口字典：`mono310/launcher/shell/Tftf/Skills/SkillTypes.cs`
3. 黄金样板：`mono310/launcher/shell/Tftf/Skills/Bots/ArceeSkill.cs`（另可参考 `MotormasterSkill.cs`、`MovieIronhideSkill.cs`）
4. 逆向输入 A：逆向库 `Server/abilities/bots/<bot>.py`（Buff ID、数值、图标、外观定义）
5. 逆向输入 B：逆向库 `tools/nativehook/skills/bots/skill_<bot>.c`（精确触发逻辑、概率、冷却、状态机）

---

## 三、C# 编码 6 条硬红线（违反即门禁红灯）

1. **零 Unity 依赖 + 严格 C# 5 语法**：
   - `Skills/Bots/*.cs` **严禁** `using UnityEngine;`。
   - 为兼容 Windows 内置 `.NET 4.x csc.exe` 秒级无头单测，**必须使用 C# 5 语法**：禁止 `=>` 表达式体、`$""` 字符串插值、`?.` 空条件运算符、`nameof(...)`、`out var x` 内联声明；请使用 `get { return ...; }`、`"..." + x`、`string.Format`、`out x`（提前声明）。
2. **双玩家隔离与必须清零**：
   - 任何战斗态缓存字段必须按 `[2]` 数组区分 P0/P1（例如 `private readonly long[] _cdMs = new long[2];`）。
   - 只要声明了状态数组/字段，**必须重写 `OnFightReset(int playerIndex, ISkillBridge env)`** 将对应下标状态完全重置。
3. **规避双分支截断 + 绿字 Callout**：
   - 凡重写 `OnEvadeCheck(SkillEvadeContext ctx, out bool evade, ISkillBridge env)` 控制概率规避时，**命中与未命中双分支都必须 `return true;`**（未命中时显式设 `evade = false; return true;`），禁止未命中 `return false` 回落到引擎默认保底。
   - 凡具备主动/被动规避的角色，**必须重写 `OnEvadeTriggered`** 并调用 `env.ApplyBuff(evaderIndex, "gp_evade_callout", 1.0f);`。
4. **攻击增减益显式乘算 + SP 近战判定口径**：
   - 客户端 `AttributeDefs` 对 `attack_buff` / `attack_debuff` 仅渲染图标不自动缩放伤害，必须在 `OnHitConnected` 中通过 `env.CountBuffs(...)` 显式乘算 `ctx.ModifiedDamage`。
   - 凡适用于特殊技近战段的近战增伤，判定条件必须写 `!ctx.IsRanged`（不要只写 `ctx.IsMelee`）。
5. **Buff 路由与动态时长**：
   - 施加给对手的 Debuff 传 `ctx.TargetIndex`；施加给自身的 Buff 传 `ctx.AttackerIndex`（或对应 `playerIndex`）。
   - `env.ApplyBuff(p, modId, duration)`：`duration > 0f` 覆写秒数、`duration == -1.0f` 为永久、`duration == 0f` 使用表内默认时长。
   - 代码中 `ApplyBuff` 传入的每一个 `modId` 字面量，**必须与 `Server/data/stat_modifiers.json` 中的键名 100% 一致**。
6. **配表硬约束**：
   - `stat_mod_appears.json` 中新增的 `appr_*` 颜色字段（`tc` / `gt` / `gb`）必须为 **6 位纯 Hex（严禁带 `#`）**。
   - `dmg_*` 持续伤害（`d > 0`）必须满足每 0.5 秒单跳伤害 `m / (d * 2.0) >= 1.0`，防止整数截断为 0。
   - 呼出大字 `st`/`a`/`ps` 沿用逆向库官方中文术语，严禁自编修辞词。

---

## 四、交卷唯一验收标准

完成单个或一批角色后，**必须**在仓库根目录执行：

```powershell
python tools/check_csharp_skills.py
```

输出 **`[GATE PASS]`** 且 `0 failed` 方可交卷。**严禁自行执行 `git commit` 或 `git push`**。

---

## 五、可直接复制的外包派单 Prompt 模板

```text
请严格阅读并遵守 d:\Agent\tftf-darabat\SKILL_PORTING_SPEC.md 中的所有规范，将以下角色从逆向库迁移至正向分支 d:\Agent\tftf-darabat 的 C# 技能体系：

目标角色：<bot_id>（例如 optimusprime_cin_tf / bumblebee_gs_kabam）
逆向参考文件：
- d:\Agent\tftf\Server\abilities\bots\<bot>.py
- d:\Agent\tftf\tools\nativehook\skills\bots\skill_<bot>.c

正向参考文件（只读）：
- d:\Agent\tftf-darabat\mono310\launcher\shell\Tftf\Skills\SkillTypes.cs
- d:\Agent\tftf-darabat\mono310\launcher\shell\Tftf\Skills\Bots\ArceeSkill.cs

交付要求：
1. 仅修改/新增 SKILL_PORTING_SPEC.md 允许的 4 处文件，严禁修改 SkillTypes.cs / UnitySkillBridge.cs / compat310.py / Server/*.lbl。
2. 如发现缺失的 ISkillBridge 方法或回调，立即停止并列出缺失签名，不要私自修改底座。
3. 完成后运行 `python tools/check_csharp_skills.py`，确保输出 `[GATE PASS]` 全绿。
4. 不要执行 git commit 或 git push。
```

---

## 六、暂缓外包的 P2 特化角色清单（9 人，留待最后单独收尾）

以下角色依赖 1～2 人专属的特殊底层接口（如强制播放动作、偷取/融合 Buff、时间流速操控、克隆对手 Buff 等），**不要纳入常规外包批次**，由主架构最后单独收口：
- 震天尊（`megatronus`）、惊破天（`galvatron`）
- 威震天（`megatron`）、暗黑擎天柱（`nemesis`）
- 艾丽塔（`elita`）、黄蜂勇士（`waspinator`）
- 闪电（`blitzwing`）、警车（`prowl`）、千斤顶（`wheeljack`）

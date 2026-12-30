# TFTF 角色技能反馈分诊与修复方案（2026-12-30）

数据来源：`tftfr/bugs.html`（Upstash `tftf:bug_reports`，共 **22 条**反馈）。

---

## 一、本次已直接修复（代码走查实锤，6 个文件）

| 编号 | 角色 / 反馈 | 根因 | 已修改文件与内容 |
| :--- | :--- | :--- | :--- |
| #13 | 野牛（Tantrum）：霸体没有 5 秒 CD | 防御霸体结束后无冷却拦截，可立刻再次蓄力 | `mono310/launcher/shell/Tftf/Skills/Bots/TantrumSkill.cs`：新增 `_unstopEndMs` / `_unstopCdEndMs`，防御霸体结束后进入 **5.0s 冷却**。 |
| #18 | 黄豹（Cheetor）：前冲躲不过子弹 | `OnEvadeCheck` 漏了前冲期间规避远程 | `mono310/launcher/shell/Tftf/Skills/Bots/CheetorSkill.cs`：补上 `ctx.IsRanged && env.IsDashing(p)` 100% 规避远程。 |
| #20 | 猩猩队长（Optimus Primal）：开局没有黄甲 | `OnFightReset` 未在开局施加 `optimusprimal_passive_armor_up` | `mono310/launcher/shell/Tftf/Skills/Bots/OptimusPrimalSkill.cs`：开局施加 1 层黄甲（同步生效 100% 降暴）。 |
| #16 | 巨蝎勇士（Scorponok）：没毒液也在回血 | 再生毒素只判断了 `GetSigLevel > 0`，漏判毒液充能 | `mono310/launcher/shell/Tftf/Skills/Bots/ScorponokSkill.cs`：补上 `env.CountBuffs(tp, "scorponok_venom_charge") > 0`。 |
| #8 | 通天晓（Ultra Magnus）（部分）：重击也会驱散 | 驱散判断仅写了 `ctx.IsRanged && ctx.SpecialIndex == 0` | `mono310/launcher/shell/Tftf/Skills/Bots/UltraMagnusSkill.cs`：加上 `&& !ctx.IsHeavy` 排除重击远程段。 |
| #11 | 电影大黄蜂（DOTM）（部分）：一次破甲破多层护甲 + 击倒加攻上限 20 层 | SP1 与 `OnBuffApplied` 两处调用 `DispelAllArmorBuffs`；上限写死 `15` | `mono310/launcher/shell/Tftf/Skills/Bots/MovieBumblebeeSkill.cs`：改为单层 `ConsumeBuff(tp, "armor_up", 1)`，上限 `15 → 20`。 |

---

## 二、非 Bug / 已有前置修复待复测（5 条）

- **#1 钢锁（2票）— 非 Bug**：原版机制下，钢锁变龙形态（重击 + 3 个 S 技）期间完全免伤（含 DOT 与反伤）。`GrimlockSkill.cs` 已保留原样。
- **#3 黄蜂勇士（4票）S1 激光斜向** & **#4 野牛（3票）S1 火焰朝向错误**：均早于提交 `2045d50a`（新增 `MoveEventCondition_IsMirrored.cs`）汇报，待实机复测；若仍偏斜，再单独调整对应 move 的特效挂点旋转。
- **#15 黄蜂勇士（前半）未觉醒也能复活** & **#17 黄豹 未觉醒也触发野生突击**：提交 `4b53c160` 已补齐 `GetSigLevel > 0` 门禁，待实机复测。

---

## 三、单元测试 & 门禁可验证的修改方案（6 项）

可通过 `tools/test_skills_csharp.cs` 无头单测或静态扫描闭环验证。

### 1. #6 暗天陨 — 能复制不可阻挡增益
- **根因**：`OnOpponentBuffApplied` 虽过滤了 `IsOppMeleeOrArmorBuff(modId)`，但调用的 `env.CloneBuffFromOpponent(nem, opponentIndex, 6.0f, out cloned)` 是从对手随机克隆任意增益，未排除 `unstoppable`。
- **修改方案**：
  - 在 `UnitySkillBridge.CloneBuffFromOpponent` 增加不可复制黑名单（`unstoppable`、`gp_`、`invuln`、`sig_` 等），或改为按当前触发的 `modId` 定向克隆。
  - 单测：对手同时拥有 `armor_up` 与 `unstoppable` 时，断言克隆结果绝不包含 `unstoppable`。

### 2. #7 G1 擎天柱 — 重击/S3 按队友数叠攻、暴击流血范围、加攻联动流血伤害
- **现状**：`G1OptimusSkill.cs` 重击仅施加 1 层固定 `optimus_heavy_atk_buff`，S3 无加攻，暴击流血未排除远程与 S3。
- **修改方案**：
  - 对照数据库官方中文技能描述调整 `G1OptimusSkill.cs`：
    1. 重击与 S3 按队伍人数 `min(4, max(0, TeamSize - 1))` 叠加加攻层数。
    2. 暴击施加流血条件严格限制为 `!ctx.IsRanged && ctx.SpecialIndex != 3`。
    3. 流血应用/结算时乘算当前攻击增益倍率。
  - 单测：分别覆盖 1/2/3/5 人队伍叠层、远程暴击不流血、S3 暴击不流血、加攻后流血伤害提升。

### 3. #8 通天晓（剩余项）— 招牌数值、S2 按抗性增伤、SP3 隐式破甲、单次远程仅驱散 1 层
- **修改方案**：
  1. 对 `OnHitConnected` 普通远程驱散加 100ms 节流/去重，保证单发命中最多驱散 1 层攻击/近战增益。
  2. 为 SP3 补上隐式 `ArmorPenetration`（不发可见状态栏 Buff）；同时检查 SP1/SP2 护甲穿透改为隐式（不挂可见状态图标）。
  3. S2 第 1 击按当前物理抗性层数 `+5%/层`、第 2 击按当前能量抗性层数 `+5%/层`。
  4. 核对招牌物理/能量抗性上限 40% 与攻击力 96% 的数值表定义。
  - 单测：验证单次远程驱散 1 层、S2 两击分别受物理/能量抗性加成、SP1~SP3 均隐式穿透。

### 4. #11 电影大黄蜂（剩余项）— 校准提前切换 & 加攻不提升震击伤害
- **修改方案**：
  1. 核对 `bumblebee_cin_dotm_calib_*_cd` 持续时间与 `_switchEndMs`（1260ms / 1500ms）严格一致，并避免 `OnBuffApplied` 被外部重复事件提前覆盖 `_switchEndMs`。
  2. 在震击施加/tick 时显式乘算当前 `kdStacks + burstStacks + sigStacks` 的攻击增益。
  - 单测：验证校准计时未满前 `OnEvadeCheck` 不生效、满后立即生效；有加攻时震击伤害等比例提高。

### 5. #14 闹翻天 — 传送充能图标不正常
- **修改方案**：
  - 检查 `stat_modifiers.json` 中闹翻天传送充能 Buff 的 `i` 图标键名与图集 Sprite 名是否一致，必要时补充静态检查脚本扫描全部 `stat_modifiers.json` 图标存在性。

### 6. #21 猩猩队长 — 其他 DOT 过期误触发回血与退出受击后摇
- **修改方案**：
  - 严格限定回血仅响应 `bleed`（`env.CountBuffs(p, "bleed")` 精确匹配，避免 `OnBuffApplied` 中子串匹配重置 `_prevBleedCnt`）；
  - 排查 `Heal` 调用路径是否意外打断受击状态机。
  - 单测：模拟 `burn` / `shock` 过期不回血，模拟 `bleed` 过期回血 5% MaxHP。

---

## 四、必须靶场复现 & 验证的清单（按类型归类）

### A. 特效 / 朝向 / 音效 / 资产类（需实机肉眼与听觉验收）
- **#2 封锁（Dead End）**：S2 技能音效丢失、防御及攻击防御音效音量偏低 → 检查 `moves.assetbundle` 音频事件绑定与音量曲线。
- **#5 录音机（Blaster）**：射击和重击没特效没判定 → 检查 `blaster_gs_leader2016` 对应 move 的 hitbox 与 FX 挂点事件。
- **#9 电影横炮（ROTF）**（`fixed_unverified`）：随机获得护甲、胜利结算动作/相机偏移、S1 带出路障武器、待机/S1/S2/S3 音效替换 → 上机逐项复测。
- **#15 黄蜂勇士（后半）**：复活现在直接回血、缺少“死亡倒地再起来”演出 → 靶场验证 `TriggerKnockdownHitReact` + `SetTimeScale(0.35f, 1800)` 的实机观感。

### B. 战斗伤害管线与输入时序类（需靶场抓日志复现）
- **#10 电影大黄蜂（DOTM）**：加攻叠满后 R1-3/L1-4/M1-2 伤害锁定 `1816`、重击锁 `7000+`、暴击与非暴击一致 → 在靶场日志逐段打印 `BaseDamage → ModifiedDamage → FinalDamage`，定位是否被某处钳制或覆盖。
- **#11 电影大黄蜂（#1）**：招牌闪避攻击获取加攻/规避有时不生效 → 靶场核对 `OnDodgeEnter` / `OnAttackStart` 时间窗（650ms / 850ms）与实机帧率。
- **#12 犀牛（Rhinox）**：吃反冲 T 齿轮阻塞后重击仍可发出（打不中再晕）→ 靶场抓重击起手与阻塞触发帧序，对齐通用打断/眩晕逻辑。
- **#19 天火（Jetfire）**：近战招架护盾成功时对方未晕 → 代码已调用 `env.StunPlayer(ap, 1.0f)`，需靶场确认是 `ParryWindowMs = 380ms` 窗口未命中还是被对手动作覆盖。
- **#22 猩猩队长（Optimus Primal）**：S1 第一击也触发流血、未被施加流血也触发 → 代码已限制 `ctx.SpecialIndex == 1 && ctx.IsLastHit && _bleedsTaken[ap] > 0`，需靶场抓取 S1 各段 `IsLastHit` 标记与 `_bleedsTaken` 数值确认原因。
- **#8 通天晓（Ultra Magnus）物理/能量抗性（已接入 Upstash 91 角色真理源）**：`CombatDamageRules.cs` 已从 `tftf:truth:damage` 更新为 91 角色/81 条规则，且 `UltraMagnusSkill.cs`、`BlasterSkill.cs`、`ShockwaveSkill.cs` 已统一改用 `CombatDamageRules.IsEnergyHit(ctx)` → 需靶场分别用物理远程/能量近战/混合 SP 攻击验证抗性切换、录音机护盾减伤回血与震荡波零伤格挡是否完全匹配真理源。

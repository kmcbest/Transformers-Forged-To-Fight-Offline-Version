# 精通系统（Masteries）实施计划与待核对清单

本文档记录 `TFTF-upstream`（`kmcgo` 分支）精通系统的分阶段落地进度、C# 战斗层架构设计、39 个精通的难度分级，以及需与老玩家核对的“显式图标（可驱散/窃取）vs 隐性被动”清单。

---

## 一、阶段 1 已完成内容（数据 + Go 服务端 + 经验加成 + UI 闭环）

- **参数与数值真理源**：
  - 生成脚本：`tools/generate_masteries_catalog.py`
  - 目录数据：`Server/data/masteries_catalog.json`（39 个精通节点：19 进攻 + 20 防御，181 阶 Buff 定义，18×7 网格布局）
  - 数值口径确认：
    - 成长版 **5 级起每级 +1 精通点，60 级满 56 点**；节点指挥官等级门槛前移 13 级（最低 5 级）
    - 纪念版默认 **56 点**，全节点全阶预解锁且 0 金币/能量块消耗
    - `Silica Plating`（燃烧抗性）= 热能/燃烧抗性（5/10/15/20/33%）
    - `Double Edge`（双刃剑）1 阶攻击加成 = `6.0%`（6.0/8.4/10.8/14.4/18.0%）
- **Go 服务端接口与持久化**：
  - 持久化：`server_go/internal/store/masteries_store.go`（`.fakeserver-masteries.json`、`.fakeserver-boosts.json`、`.fakeserver-hc`）与通用化库存 `store.go`
  - 核心逻辑与路由：`server_go/internal/gamedata/masteries.go`、`server_go/internal/handlers/masteries.go`、`server_go/internal/router/router.go`
    - `GET /skilltrees/skilltrees-list`
    - `POST /skilltrees/unlock-node-level/{treeId}/{nodeId}/{level}`
    - `POST /skilltrees/activate-node-level/{treeId}/{nodeId}/{level}`
    - `POST /skilltrees/activate-multiple-nodes`
    - `POST /skilltrees/reset-tree-progress/{treeId}`（仅重置当前树激活状态，**永久保留已解锁记录**并返还 `sp`）
  - 账号与商店联动：`/account/data` 注入 `st_status: "Enabled"`、`res.sp`、`res.hc`、`buffs_config`/`buffs_set`/`buffs`；商店上架 `mastery_core_tier1`（75 能量块）与 `mastery_core_tier2`（350 能量块）
- **经验加成道具（3 档）与三幕投放**：
  - 图标已落地 `mono310/launcher/shell/resources/redeemers/`：`icon_xpb1.png`、`icon_xpb2.png`、`icon_xpb3.png`、`mastery_core_tier1.png`、`mastery_core_tier2.png`（`EXPECTED_REV` 已递增至 `920shaders-v46-masteries-p1`）
  - 道具规格：`xp_boost_t1`（+40% / 60 分钟）、`xp_boost_t2`（+50% / 60 分钟）、`xp_boost_t3`（+100% / 60 分钟），通过 `/gamestore/use` 接入 3.1.0 原生 `SummonerBoostsPopup` 激活，战斗结算自动乘算 `xpAward`
  - 投放策略（前两幕多、第三幕少）：
    - Act 1（`1.x`）：首通 `xp_boost_t1` ×1，全通 `xp_boost_t2` ×1
    - Act 2（`2.x`）：首通 `xp_boost_t2` ×1，全通 `xp_boost_t3` ×1
    - Act 3（`3.x`）：仅章末关（`3.1.6`、`3.2.6`、`3.3.6`）全通 `xp_boost_t3` ×1
- **客户端补丁与单测**：
  - `mono310/scripts/compat310.py`：`P_MASTERY_POINTS_SPENT_FIX` 修复 3.1.0 `MasteryUtil.GetTreePointsSpent()` 写死 `return 0;` 的原版 Bug
  - `server_go/internal/handlers/masteries_test.go`：覆盖 5~60 级 56 点曲线、成长版购买核→解锁→激活→重置保留解锁、纪念版 56 点零消耗、三幕经验加成掉落与 2.0× 倍率

---

## 二、阶段 2 C# 战斗层架构方案

### 1. 独立 `TftfMasteryDispatcher`（与 `TftfSkillDispatcher` 平起平坐）
- 目录：`mono310/launcher/shell/Tftf/Masteries/`
  - `MasteryLoadout.cs`：从 `Hub.Instance.SkillTreesManager.db` 缓存玩家当前 39 个节点等级（`int[39]`，零 GC、O(1) 查询）
  - `TftfMasteryDispatcher.cs`：与 `TftfSkillDispatcher` 共享 `ISkillBridge`（纯 C#、零 `UnityEngine` 依赖，支持 PC 无头单测）
- 事件调用顺序：在 `UnitySkillBridge` 各战斗事件点**先执行角色技能 `TftfSkillDispatcher`，再执行精通层 `TftfMasteryDispatcher`**，避免精通与角色技能在“首个命中即截断”钩子上互相覆盖。
- 显式图标机制：需要显示图标且允许被驱散/窃取/净化的精通，配置独立 `StatModifier` 定义并走 `env.ApplyBuff(...)`，天然兼容红蜘蛛/通天晓/震荡波的驱散窃取、猩猩队长/觉醒钢锁的 DOT 净化、以及千斤顶的修复护盾联动。

---

## 三、待与老玩家核对：显式图标（可驱散/窃取）vs 隐性被动清单

> 开工阶段 2 前，请重点核对下表标注 **“待确认”** 的精通在原版战斗中是否会弹出头顶 Buff/Debuff 图标、以及能否被驱散/窃取/净化：

| 精通名称 | 初步判断 | 需核对的具体问题 |
| :--- | :--- | :--- |
| **勇气（Courage）** | 显式攻击图标 | Fandom 明确注明 `(This buff can be nullified.)`。确认：血量跌破 50% 触发一次后若被驱散，是否不再重新触发？跌破 10% 是叠第二层还是翻倍原图标？ |
| **气壮山河（Full Mettle）** | 显式护甲图标 | 确认：高血量时挂绿色护甲图标，可被破甲/驱散/窃取？回血重新高于阈值后是否会重新挂上？ |
| **双刃剑（Double Edge）** | 显式流血图标 + 隐性加攻 | 确认：开局流血为红色流血图标（可被净化、不可致死），加攻部分是常驻隐性还是有攻击图标？ |
| **纳米修复（Nano-Repair）** | 显式修复图标 | 确认：开局挂 40/50/60s 绿色修复图标（可触发千斤顶护盾，可被禁疗/绝望影响）？ |
| **反击（Counterpunch）** | 显式攻击图标（待确认） | 侧闪近战/突进后 1.2~2.5s 内的下次攻击加攻：是否挂短暂攻击 Buff 图标？ |
| **枪手（Gunslinger）** | 显式攻击图标（待确认） | 侧闪远程弹道后 1.2~3.0s 内的下次攻击加攻：是否挂短暂攻击 Buff 图标？ |
| **镇静（Unfazed）** | 显式不可阻挡 + 攻击图标（待确认） | 敌方规避后触发 1s 不可阻挡 + 下击加攻：是否同时显示不可阻挡图标与攻击图标？ |
| **顽强意志（Willpower）** | 隐性回血（待确认） | 身带 DOT 攻击吸血时，是否只跳绿字回血、不额外挂图标？ |
| **暗杀（Assassin）** | 隐性被动（待确认） | 敌人 <18% 血时是纯隐性生效，还是我方会挂图标？ |
| **同心协力（Stand Together）** | 隐性被动（待确认） | Boss 战按存活队友加攻时是否显示图标？ |
| **背水一战（Last Stand）** | 隐性被动（待确认） | 残血防重击破防时是否显示图标或仅呼出提示文字？ |
| **其余 28 个精通** | 隐性被动 | 伤害、生命值、玻璃大炮、护甲、穿透护甲、暴击率/伤、暴击/暴伤抗性、近/远/能抗、流/燃/震抗、强化格挡、完美格挡、定序器、狙击手、追星者、绝望、镇压、昏迷、深度创伤、疯狂喂食、校准、电容器、抑制器。 |

---

## 四、39 个精通按实现难度分级与分批实施计划

### 第 1 批：核心骨架 + 第一、二梯队（26 个，覆盖 90% 实战配置）

1. **第一梯队：零新 Hook，直接可用（13 个）**
   - 面板与战力（3）：`伤害`、`生命值`、`玻璃大炮`（同步进英雄面板与 PI）
   - 暴击与穿甲（5）：`暴击几率`、`暴击伤害`、`穿透护甲`、`暴击抗性`、`暴击伤害抗性`
   - 常驻减伤（5）：`护甲`、`近战抵抗`、`远程抵抗`、`能量抵抗`（复用 `CombatDamageRules.IsEnergyHit`）、`强化格挡`
2. **第二梯队：复用现有 `ISkillBridge` 原语（13 个）**
   - 显式 Buff 类（7）：`勇气`、`气壮山河`、`反击`、`枪手`、`镇静`、`双刃剑`、`纳米修复`
   - 隐性触发类（6）：`定序器`、`狙击手`、`追星者`、`疯狂喂食`、`顽强意志`、`抑制器`
3. **验证**：补齐 C# 无头单测覆盖 26 个精通的数值公式、显式图标驱散/净化与千斤顶联动。

### 第 2 批：补 3 个底层引擎拦截点 + 第三梯队（9 个）
- **DOT 伤害/时长拦截口（5）**：`流血抗性`、`燃烧抗性`、`震击抗性`、`深度创伤`、`电容器`
- **眩晕时长拦截口（2）**：`昏迷`、`校准`
- **格挡特判拦截口（2）**：`完美格挡`、`背水一战`

### 第 3 批：跨系统总线联动 + 第四梯队（4 个）
- **治疗缩放总线（2）**：`绝望`、`镇压`
- **能力触发率总线（1）**：`暗杀`（接入 `OnTestRoll` 概率缩放）
- **任务小队上下文透传（1）**：`同心协力`

---

## 五、打包机验证清单（阶段 1）

在具备 `go.exe` 和 `Unity 2020.3.31f1` 的打包机上执行：
1. Go 服务端测试与交叉编译：
   ```powershell
   cd server_go; go test ./...
   python tools/build_go_server.py --test
   ```
2. Unity ARM64 编译与 APK 打包：
   - 确认 `mono310/launcher/shell/resources/redeemers/` 下 5 张新图标已同步至 `ShellProject/Assets/Resources/redeemers/`
   - 编译 Unity + 执行 `python tools/build_standalone_1_0.py`
3. 实机检查：
   - 打开精通界面：确认 39 节点布局完整、描述清晰、已投入点数显示正常（`GetTreePointsSpent` 修复）
   - 纪念版：56 点、免费解锁/激活/洗点
   - 成长版：5 级起每级 +1 点（上限 56），商店可买 T1/T2 精通核，洗点保留已解锁状态，打 Act 1/2 掉经验加成道具并可在 Boost 弹窗激活生效

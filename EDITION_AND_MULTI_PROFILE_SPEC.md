# 纪念版（赛博博物馆）与成长版（多小号）单包统合实施规范

> **适用范围**：`d:\Agent\tftf-darabat`（`kmcfe` 分支）后续在完整编译环境（`Unity 2020.3.31f1` + `legible.exe` + Android SDK/JDK）下的代码实现与验收。  
> **核心目标**：用**单一套 APK 与同一套战斗/技能/画质代码库**，同时承载「纪念版（全人物满配、纯离线、无养成、新人物实验田）」与「成长版（新号养成、15~30h 毕业内容、PVP、多小号并行、谨慎投放新人物）」。

---

## 1. 架构总览与铁律

1. **禁止维护双分支或双代码库**：战斗引擎、`Tftf/Skills/Bots/*.cs`、9.2.0 Shader 与战役资产在两个模式下 100% 共享。
2. **复用现成环境变量隔离能力**：`Server/fakeserver.lbl`、`Server/gamedata.lbl`、`Server/upgrades.lbl` 与 `Server/gacha.lbl` 的全部分支状态均已通过 `env_get("TFTF_LOG_DIR")` 读写磁盘文件（`.fakeserver-state`、`.fakeserver-heroes`、`.fakeserver-unlocked`、`.fakeserver-evos`、`.fakeserver-inventory`、`.fakeserver-xp`、`.fakeserver-raid.json`、`.fakeserver-alliance.json` 等），天然具备零成本多槽位物理隔离条件。
3. **禁止运行期原地热切存档**：3.1.0 Unity 客户端在 `/bcg/getLoginData`、`/bcg/getUserData` 与 `/quests/quest-list` 时会将角色、星阶与进度缓存进内存。**切换版本或小号必须在进入 Unity 登录前完成（或写盘标记后杀掉旧服务端进程并重启 Activity）**，绝不在战斗或主界面运行中中途改服务端目录。

---

## 2. 目录布局与环境变量契约

### 2.1 独立于 `Server/` 之外的档案根目录
- 现状：`TftfServer.cs` 在检测到 `tftf_server.zip` 需要重解压时，会备份并重建 `Server/` 目录，存在升级误伤风险。
- 规范：将所有模式与小号存档统一移至 `<appRoot>/profiles/` 下（与 `Server/`、`odr/` 同级）：
  - `<appRoot>/profiles/active_profile.json`：记录当前选中槽位配置（`profile_id`、`edition`、`display_name`、`auto_launch`）。
  - `<appRoot>/profiles/museum/`：**纪念版独立目录**（`edition = "museum"`）。
  - `<appRoot>/profiles/prog_<slot_id>/`：**成长版各小号独立目录**（如 `prog_main`、`prog_alt_01`、`prog_alt_02`，`edition = "progression"`）。
- **旧档自动无缝迁移**：首次升级新版客户端启动时，若 `<appRoot>/Server/logs/` 下已存在老存档且 `profiles/prog_main/` 不存在，由启动层/服务初始化将其一次性搬迁到 `profiles/prog_main/`，保证现有玩家进度无损。

### 2.2 进程环境变量协议
`TftfServer` 拉起 `legible` 服务端时（Android `TftfProcess.start`、PC `ProcessStartInfo`、iOS `tftf_legible_run` env 串）统一注入：
- `TFTF_LOG_DIR`：当前选中槽位的绝对路径（例如 `<appRoot>/profiles/prog_main`）。
- `TFTF_EDITION`：`museum` 或 `progression`（未设置时默认为 `progression`，确保兼容所有既有 `.lbl` 单元测试与本地脚本）。

---

## 3. 双模式业务边界定义（收敛于 `Server/*.lbl`）

| 维度 | 纪念版（`TFTF_EDITION=museum`） | 成长版（`TFTF_EDITION=progression`） |
| :--- | :--- | :--- |
| **角色图鉴与星阶** | 开箱即解锁全角色，且默认按**满星/满阶/满级/满觉醒**视图下发（不依赖 `.fakeserver-heroes` 养成记录） | 严格从初始新手卡开局，按抽卡（`.fakeserver-unlocked`）与升阶/升级（`.fakeserver-heroes`）真实积累 |
| **新角色实验田控制** | 在角色配置中标记为 `experimental`（待平衡/半成品技能）的角色，仅在 `museum` 下默认开放体验与靶场试玩 | `progression` 过滤掉带 `experimental` 标记的未定型角色，不进卡池与对手随机池，只放行验收定型的正式角色 |
| **资源与体力约束** | 体力/消耗品/升级耗材不设卡，避免无意义刷资源打断体验；战役全章节直接解锁可供挑关重温 | 严格走 `Server/data/progression_curves.json` 与 26 关战役逐步解锁（Act 1→2→3→4） |
| **PVP 与外部联机** | **纯离线关闭外部联机**：屏蔽或置灰真人 PVP 匹配与外部联盟写同步，防止“全满配实验号”进入成长向匹配池 | 完整开放 PVP / LAN 对战、Raid 等全部联网与成长闭环 |

> **薄壳原则提醒**：遵守 `SERVER_ARCHITECTURE_AND_LEGIBLE_RULES.md`——`Server/*.lbl` 内只读取进程级 `TFTF_EDITION` 并执行轻量分支路由；所有 `intent:` 描述禁止出现 ASCII 单引号 `'`；不引入热路径大 JSON 重复解析。

---

## 4. 四端代码改造清单

1. **Android 原生启动选单（[UnityPlayerActivity.java](file:///d:/Agent/tftf-darabat/tools/standalone/java/com/unity3d/player/UnityPlayerActivity.java)）**
   - 时机：放在 `isDataReady()` / `unpackPayload()` 完成之后、`startUnity()` 之前。
   - 形态：使用纯原生 `android.widget` 竖/横屏自适应布局（避免改动 3.1.0 Unity UI Prefab 导致字体或锚点崩坏）：
     - 上半区/主按钮 A：**进入【纪念版 · 赛博博物馆】**；
     - 上半区/主按钮 B：**进入【成长版】** + 当前槽位列表（默认主号 + 已建小号 +「+ 新建小号」+ 删档二次确认/重命名）；
     - 底部可选勾选 **「下次启动自动进入当前档位」**：勾选后下次启动跳过面板直接进 Unity；同时可在等待解包/启动条或游戏内设置入口里触发重置 `auto_launch=false` 并重启 `UnityPlayerActivity`。
2. **Android 进程桥（[TftfProcess.java](file:///d:/Agent/tftf-darabat/mono310/launcher/shell/android/com/explodingbarrel/TftfProcess.java)）**
   - 扩展 `start(...)` 方法签名，接收 `logDir` 与 `edition` 参数，并在 `builder.environment()` 中写入 `TFTF_LOG_DIR` 与 `TFTF_EDITION`。
3. **Unity 服务端引导（[TftfServer.cs](file:///d:/Agent/tftf-darabat/mono310/launcher/shell/Tftf/TftfServer.cs)）**
   - 启动时读取 `<appRoot>/profiles/active_profile.json`（缺失则回落为 `prog_main` + `progression`）；
   - 完成一次性的旧 `Server/logs/` -> `profiles/prog_main/` 迁移后，确保后续 `.extracted` 覆盖 `Server/` 时不再触碰 `profiles/`；
   - 将 `logDir` 与 `edition` 同时传入 Android `TftfProcess.start`、PC `ProcessStartInfo` 与 iOS `tftf_legible_run`。
   - *(可选)* 在 Unity 原生设置菜单或悬浮辅助按钮接入「切换版本/切换小号（需重启）」回调：写入 `auto_launch=false`、调用 `Stop()` 停止旧 `TftfProcess` 并重启当前 Android Activity。
4. **Legible 服务端路由与角色池门控（`Server/gamedata.lbl`、`Server/fakeserver.lbl` 等）**
   - 读取 `unwrap_or(env_get("TFTF_EDITION"), "progression")`；
   - 在 `museum` 模式下返回全满配 `heroes` 视图、全关卡解锁与离线提示，并在卡池/英雄列表中依据配置决定是否暴露 `experimental` 角色；
   - 若本次改造涉及任何 `Server/*.lbl` 或 `Server/data/*.json` 修改，按仓库要求递增 `UnityPlayerActivity.java` 中的 `EXPECTED_SERVER_REV` 并运行 `tools/repack_server_zip.py`。

---

## 5. 成长版星等 / 升阶 / 升级 / 锻造通用数值曲线规范

当前 [gamedata.lbl](file:///d:/Agent/tftf-darabat/Server/gamedata.lbl#L522-L537) 中的 `base_stats(bid, rank, level)` 一旦命中 `exact_bot_stats(bid)` 就会直接返回 `5★ 6阶 60级 100锻` 的满配常数（否则回落到临时的 `1 + 0.35 * (rank - 1)` 估算）。在双版本统合后：
- **`museum`（纪念版）**：玩家侧角色继续直接按 `5★ R6 L60 F100` 满配数值（即 `exact_bot_stats` 原值）下发。
- **`progression`（成长版）与敌方按星/阶/级配置出战时**：统一按下方四维通用公式动态计算任意 `(star, rank, level, flvl)` 下的生命值（HP）与攻击力（ATK）。

### 5.1 基准反推：`exact_bot_stats` ↔ `5★ 1阶1级 0锻`
- `exact_bot_stats`（91 角色总表）对应 **`5★ R6 L60 F100`** 满配值，其中总放大倍率为 **`6.76`（即 `5.20 × 1.30 = 2.6²`）**。
- 任意角色的 `5★ 1阶1级 0锻` 起步基数（如 G1 擎天柱 `6,240 / 444`）可直接由满配值反推：
  - `BaseHP_5 = ROUND(exact.hp / 6.76, 0)`
  - `BaseATK_5 = ROUND(exact.atk / 6.76, 0)`

### 5.2 四维通用计算公式

$$\text{Stat}(s, r, l, f) = \text{ROUND}\Big(\text{Base}_{5\star,R1,L1,F0} \times \text{StarMult}(s) \times \text{LevelMult}(r, l) \times (1 + 0.003 \times f),\; 0\Big)$$

1. **星等倍率 `StarMult(s)`**（生命与攻击倍率不同步，来自 1★~5★ 实测面板）：

   | 星级 `s` | 封顶上限 | 生命倍率（相对 5★） | 攻击倍率（相对 5★） | G1 擎天柱 `1阶1级 0锻` 示例 |
   | :--- | :--- | :--- | :--- | :--- |
   | `5★` | `6阶 60级` | `1` (`1.0000`) | `1` (`1.0000`) | `6,240 / 444` |
   | `4★` | `5阶 50级` | `1/2` (`0.5000`) | `2/3` (`÷ 1.5`) | `3,120 / 296` |
   | `3★` | `4阶 40级` | `1/4` (`0.2500`) | `1/3` (`÷ 3`) | `1,560 / 148` |
   | `2★` | `3阶 30级` | `1/8` (`0.1250`) | `1/6` (`÷ 6`) | `780 / 74` |
   | `1★` | `2阶 20级` | `1/16` (`0.0625`) | `1/12` (`÷ 12`) | `390 / 37` |

2. **升阶与等级分段线性插值 `LevelMult(r, l)`**：
   - 每次升阶后等级重置回 `1` 级，且**升阶瞬间 HP/ATK 保持不变**（仅解锁等级上限与影响战力 PI），各阶等级上限为 `Lmax(r) = 10 × r`：
     - `R1 (L1..10)`：`1.00 → 1.63`（增幅 `+0.63 = 9 × 7%`）
     - `R2 (L1..20)`：`1.63 → 2.33`（增幅 `+0.70 = 10 × 7%`）
     - `R3 (L1..30)`：`2.33 → 3.03`（增幅 `+0.70 = 10 × 7%`）
     - `R4 (L1..40)`：`3.03 → 3.73`（增幅 `+0.70 = 10 × 7%`）
     - `R5 (L1..50)`：`3.73 → 4.43`（增幅 `+0.70 = 10 × 7%`）
     - `R6 (L1..60)`：`4.43 → 5.20`（`6阶1级 = 4.43` 即 `27,643 / 1,967`；`6阶60级 0锻 = 5.20` 即 `32,448 / 2,309`）
   - 任意阶内等级 `l`（`1 ≤ l ≤ Lmax(r)`）插值公式：
     $$\text{LevelMult}(r, l) = M_{\text{start}}(r) + \frac{l - 1}{L_{\max}(r) - 1} \times \big(M_{\text{end}}(r) - M_{\text{start}}(r)\big)$$
3. **锻造倍率 `ForgeMult(f)`**：
   - `flvl ∈ [0, 100]`，每锻造 1 级固定提升 `+0.30%`（乘法区），即 `1 + 0.003 × flvl`，100 锻满配为 `1.30x`（与 `5.20` 相乘正好等于 `6.76x`，对应 `42,182 / 3,001`）。
4. **验算真值参考**：
   - 全部 550 个星/阶/级/锻造节点的动态公式验算表见 [TFTF_Stat_Curve_Verifier.xlsx](file:///d:/Agent/tftf-darabat/TFTF_Stat_Curve_Verifier.xlsx)。
   - *待补充项*：升阶瞬间的**战力评分（PI / Rating）**加成规则以及**随阶数/觉醒等级变化的黄字技能数值表**，后续按单独数据字段补全，不混入本 HP/ATK 面板公式。

---

## 6. 成长版矿石、黄金、经验与锻造落地规范（含饿鲨与原版 Bug 复刻）

> **现状定位**：原版实测数据（`TFTF Level up data.xlsx` 与 [forge_calc_cn.js](file:///d:/#E/Personal/kmcbest.github.io/forge_calc_cn.js)）已部分录入 [progression_curves.json](file:///d:/Agent/tftf-darabat/Server/data/progression_curves.json)，但运行时服务端 [gamedata.lbl](file:///d:/Agent/tftf-darabat/Server/gamedata.lbl) 与 [upgrades.lbl](file:///d:/Agent/tftf-darabat/Server/upgrades.lbl) 仍在使用 Darabat 占位规则，且 `/bcg/sell-hero` 锻造接口尚未实现。后续在编译机按本节契约统一切换。

### 6.1 矿石 13（Ore-13）、升级经验与黄金经济
1. **替换占位经验与矿石表**：
   - 将 [gamedata.lbl#L3467-L3500](file:///d:/Agent/tftf-darabat/Server/gamedata.lbl#L3467-L3500) 中的占位 `hero_xp_to_next`（`100 * level`）、`ore_iso_value`（`[50, 150, 500, 1500, 5000]`）与 `same_class_bonus`（`1.2`）切换为 [progression_curves.json](file:///d:/Agent/tftf-darabat/Server/data/progression_curves.json) 的实测值：
     - **基础矿（Generic T1~T5）**：经验 `[75, 225, 925, 4525, 19225]`，喂养消耗黄金 `[78, 236, 974, 4764, 20243]`（金/经验比约 `1.04 ~ 1.053`）；卖矿换黄金 `[35, 105, 434, 2126, 9035]`。
     - **职业彩矿（Class T1~T5）**：基础经验 `[200, 800, 3000, 12000, 50000]`，同系加成 **`1.25×`**（即 `[250, 1000, 3750, 15000, 62500]`），喂养消耗黄金 `[221, 904, 3380, 13777, 58245]`（金/加成经验比约 `0.884 ~ 0.932`）；卖矿换黄金 `[105, 423, 1586, 6345, 26437]`。
   - 同步接通 **升级消耗黄金**（`conversion_cost` / `sc`）与 **升阶消耗黄金**（`rankupGold`：如 5★ 各阶 `[0, 109375, 196875, 354375, 637875, 1148175]`、4★ `[0, 31250, 56250, 101250, 182250]`、3★ `[0, 12500, 22500, 40500]`、2★ `[0, 5000, 9000]`）。
   - *薄壳约束*：不要在 `.lbl` 热路径反复解析整个 `progression_curves.json`，由编译脚本生成轻量查找表或启动期单次缓存。

### 6.2 `/bcg/sell-hero` 锻造经验、饿鲨双倍收益与碎片返还
1. **狗粮产出经验 `Level_exp(isShark, star, rank, level, sig, fBonus)`**：
   - 数据源已存在 `progression_curves.json["forging"]`（源自 `forge_calc_cn.js`）：
     - **同系/同人物加成 `fBonus`**：同职业 `1.10×`（+10%），同人物 `1.20×`（+20%）；`fBonus` **只放大狗粮自身星/阶/等级经验**，不放大招牌经验与狗粮既有的锻造经验。
     - **饿鲨（Sharkticon）额外收益**：2★~4★ 饿鲨的星/阶/等级基础与每级斜率以及招牌经验均为普通机器人的 **2 倍**（普通机器人 `2★/3★/4★` 每级招牌经验为 `31 / 220 / 1100`，饿鲨为 **`62 / 440 / 2200`**）。
2. **目标角色锻造升级经验表（需从 `forge_calc_cn.js` 补入服务端配置）**：
   - 补录 `arrPts_2..5` 与 `arrCumul_2..5`（`forge_calc_cn.js:152-189`）：
     - `2★` 锻造上限 `49` 级（第 0 级 `pts[0]=5`，满级累计 `1,812`）；
     - `3★` 锻造上限 `100` 级（`pts[0]=42`，满级累计 `42,326`）；
     - `4★` 锻造上限 `100` 级（`pts[0]=254`，满级累计 `254,289`）；
     - `5★` 锻造上限 `100` 级（`pts[0]=1,928`，满级累计 `1,927,648`）。
   - **75→100 锻造上限解锁**：初始 `mfl = 75`；仅当吞噬过至少 1 张低 1 星等**同名同人物**狗粮时，解锁目标角色 `mfl = 100`。
3. **高星碎片返还公式 `Forge_shards`**：
   - 普通机器人：`shards = (2*star² - 10*star + 13) * (7.5*rank² - 12.5*rank + 25 + level + 11*sig)`，返还 `(star + 1)★` 随机机器人碎片；
   - 饿鲨：`rank < 4` 为 `300 + 100*rank + level + 80*sig`，`rank == 4` 为 `600 + 100*rank + level + 80*sig`，`rank == 5` 为 `500 + 100*rank + level + 80*sig`，返还 `(star + 1)★` 饿鲨碎片。

### 6.3 刻意复刻卡邦原版两个锻造 Bug（怀旧机制还原）
按需求**刻意保留并复刻**原版 Kabam 服务端的以下两个历史 Bug 行为：
1. **升阶后当前锻造等级经验重置回第 1 级（`pts[0]`）Bug**：
   - 当目标角色在已有锻造等级 `flvl > 0` 且未满级的状态下执行 `evolve_hero`（升阶）后，为该角色标记一次 `forge_rankup_discount = true`（或等价状态字段）；
   - 下一次向该角色喂狗粮升级锻造时，**突破当前这一级 `flvl → flvl + 1` 所需的经验需求临时按该星级第 1 级经验 `pts[0]` 结算**（例如 5★ 无论原本需要 3 万多点经验，升阶后这一级只需 `1,928` 点即可过级，同时直接把 `remainingExp` 与该级进度算作跨越至 `flvl + 1`）；过此 1 级后立即清除标记，从下一级起恢复正常的 `arrPts[flvl]` 需求（单张 5★ 全程最多可利用 4 次升阶省下最多 4 级高端材料）。
2. **已锻造狗粮传承扣除第 0 级经验与 75 锻以上亏损 Bug**：
   - 复刻 `forge_calc_cn.js` 中的 `Forge_Remain_exp(star, flvl, remain, isFodder=true)`：当被吃掉的狗粮自身 `flvl > 0` 时，其传承给目标角色的锻造经验为 `cumul[flvl - 1] + remain - pts[0]`（固定亏损第 0 级经验：2★ 亏 `5` 点、3★ 亏 `42` 点、4★ 亏 `254` 点）；
   - 当狗粮自身锻造等级 `flvl > 75` 时，75 级以上溢出的传承经验部分按原版折损系数截断/衰减（不按 100% 传递），引导玩家沿用“纯狗粮不过 75 锻、分开喂优于嵌套喂”的原版策略。

---

## 7. 编译机落地验收门禁

代码修改完成后，在具备完整工具链的编译机上按顺序通过以下检查：

1. **Legible 静态与单测门禁**：
   - `legible.exe check`
   - `legible.exe run Server/test_ave.lbl`
   - `legible.exe run Server/test_fakeserver.lbl`
   - 新增针对 `TFTF_EDITION=museum` 与 `TFTF_EDITION=progression` 的回归用例（核对实验角色隔离、满配视图、默认无环境变量回落到 `progression`）；
   - 新增四维成长曲线单测：校验 G1 擎天柱 `5★ R1 L1 F0 = 6240/444`、`5★ R6 L1 F0 = 27643/1967`、`5★ R6 L60 F0 = 32448/2309`、`5★ R6 L60 F100 = 42182/3001` 与 `4★/3★/2★/1★` 起止节点全绿；
   - 新增经济与锻造单测：校验彩矿 `1.25×` 与黄金消耗/卖矿比例、饿鲨双倍招牌锻造经验与 `Forge_shards` 返还、`mfl` 75→100 解锁、以及“升阶后当级锻造经验重置回 `pts[0]`（5★ `1928`）”和“狗粮传承扣 `pts[0]`”两个原版 Bug 行为均按规范触发。
2. **C# 技能与补丁门禁**：
   - `python tools/check_csharp_skills.py`（全绿无退化）。
3. **真机装包回归清单**：
   - 覆盖升级安装老档手机：原有成长存档无损迁移到 `prog_main`；
   - 切换进入纪念版：全角色满配可玩、实验角色可见、无联网 PVP 入口；
   - 新建成长小号 B 并抽卡/打完 1.1.1：切回小号 A 验证进度、金币、矿石与英雄池 **100% 互不串档**。

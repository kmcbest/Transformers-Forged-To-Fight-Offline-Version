# 《百炼为战离线进度版》养成资源盘点与全局战役数值总表

> **定位**：全游戏剧情关卡创作的**唯一数值与叙事真理源（Single Source of Truth）**。  
> **目标时长**：15～30 小时单机 RPG 养成闭环（渐进式体量：Act 1 新手村 1~2 关/章 → Act 2 3 关/章 → Act 3 6 关/章，共 26 关）。  
> **外包规则**：所有外部 AI 编写 `Server/data/stories/Ch*.json` 时，**严禁擅自篡改本表中的 `qid`、`enemyLevel`、`aiProfile`、`boss` 与 `rewardPlan`**。

---

## 一、全游戏养成资源盘点（核对自 `Server/gamedata.lbl` / `upgrades.lbl` / `gacha.lbl`）

### 1.1 当前 `kmcfe` 已实装生效的真实经济公式
1. **等级与升阶上限**（`gamedata.lbl:3428-3441`）：
   - 最大阶级：`Rank 1` → `Rank 5`（`hero_max_rank() = 5`），每阶等级上限为 `10 × rank`（R1: Lv10 / R2: Lv20 / R3: Lv30 / R4: Lv40 / R5: Lv50）。
   - 单级升级所需经验：`hero_xp_to_next(level) = 100 × level`。
   - **精确经验账单**：
     | 阶段 | 单人所需 Ore-13 经验 | 单人累计经验 | 3 人主力队累计经验 |
     | :--- | :---: | :---: | :---: |
     | R1 (Lv1 → 10) | 4,500 | 4,500 | 13,500 |
     | R2 (Lv1 → 20) | 19,000 | 23,500 | 70,500 |
     | R3 (Lv1 → 30) | 43,500 | 67,000 | 201,000 |
     | **R4 (Lv1 → 40)** | **78,000** | **145,000** | **435,000** |
     | **R5 (Lv1 → 50)** | **122,500** | **267,500** | **802,500** |
2. **Ore-13（13 号能量矿）**（`gamedata.lbl:3463-3471`、`upgrades.lbl:81-96`）：
   - 种类：通用矿（`ore_generic_t1..t5`）+ 6 大职业矿（`ore_<class>_t1..t5`，同职业使用享 **`1.2×`** 经验加成）。
   - 单颗经验：`T1 = 50`、`T2 = 150`、`T3 = 500`、`T4 = 1,500`、`T5 = 5,000`。
   - 新档初始库存：通用 `[30, 15, 8, 3, 1]`（17,250 XP）+ 每职业 `[10, 5, 0, 0, 0]`（6 职业合计约 9,000 XP）≈ **26,250 XP**（刚好把 1～2 人拉到 R2 中段）。
   - 单场胜场掉落公式（`upgrades.lbl:302-315`）：`oreCount - 1` 颗 `max(1, oreTierMax - 1)` 级矿（1/3 职业矿 + 2/3 通用矿）+ `1` 颗 `oreTierMax` 通用矿；若为关底 Boss 且 `bossBonusSpark = true`，额外 `+1` 颗 `oreTierMax` 通用矿。
     - `oreTierMax=3, oreCount=6` ≈ **1,250 XP/战**
     - `oreTierMax=4, oreCount=8` ≈ **5,000 XP/战**（5 战/关 ≈ 26,500 XP/关）
     - `oreTierMax=5, oreCount=8` ≈ **15,500 XP/战**（5 战/关 ≈ 82,500 XP/关）
     - `oreTierMax=5, oreCount=10` ≈ **18,500 XP/战**（6 战/关 ≈ 116,000 XP/关）
3. **职业火种（Sparks T1～T5）**（`gamedata.lbl:3523-3527`、`upgrades.lbl:85`）：
   - 升阶消耗：从 `Rank r` 升至 `Rank r+1` 固定消耗 **2 颗同职业 Tier `r` 火种**（R1→R2 要 2×T1，R2→R3 要 2×T2，R3→R4 要 2×T3，R4→R5 要 2×T4）。
   - 新档初始库存：每职业 `T1=6, T2=4, T3=2, T4=2, T5=0`（足够每职业 1 人升至 R4/R5；练二队/三队或未来压缩初始库存后，火种将由关底 `bossBonusSpark` 与职业试炼供给）。
4. **基地水晶（`Server/gacha.lbl`）**：
   - `free_4hour`（Ore-13 水晶，4h）、`free_holiday_crystal`（Spark 水晶，12h）、`free_24hour`（Bot 水晶，24h，重复返 1 颗同职业火种）。

### 1.2 原版实测数据资产与待补齐的完整养成资源（已核实 3.1.0 客户端原生支持）
> **原版数值真理源（保留原汁原味曲线，靠调高单机资源投放达成 15~30h 养成目标）**：
> - **原版 2★～5★ 升级与矿石/黄金花费实测表**：`d:\DLS\TFTF Level up data.xlsx`
>   - 原版彩矿（职业矿）5 档面值：**`200 / 800 / 3,000 / 12,000 / 50,000`**（同职业 **`1.25×`** 加成后 `250 / 1,000 / 3,750 / 15,000 / 62,500`，耗金比约 `0.88~0.93 金/经验`）；
>   - 原版基础矿（通用矿）5 档面值：**`75 / 225 / 925 / 4,525 / 19,225`**（耗金比约 `1.04~1.05 金/经验`）；
>   - 后续 Phase 1 应逐步用原版曲线替换当前 Darabat 手搓的占位公式（`100 × level`、`[50,150,500,1500,5000]`、`1.2×`），再通过**调高关卡与里程碑资源投放量**保持单机爽感。
> - **原版锻造经验与饿鲨狗粮公式**：`d:\#E\Personal\kmcbest.github.io\forge_book\` & `forge_calc_cn.js`
>   - 含 1★～4★ 普通角色与双倍收益饿鲨（Sharkticon）在不同星级/阶级/等级/招牌 `nSig` 下的精确 `Level_exp` 公式，Phase 2 接通 `/bcg/sell-hero` 锻造时直接复用。

| 资源/机制 | 当前 `kmcfe` 现状 | 3.1.0 客户端原生支持核实与后续落地建议 |
| :--- | :--- | :--- |
| **觉醒程序（Awakening Program）** | 暂未加入 `kmcfe` 库存与掉落 | **3.1.0 原生完整支持**（`GameStoreUtil.cs:89-93` 识别 `sig_state = "d"`，支持 `icon_awaken_*` 职业/通用觉醒程序，与逆向 `gamedata.py:3982-4048` 协议一致）；后续作为大章首通/终局核心奖励发放。 |
| **招牌升级程序（Signature Program）** | 暂未加入 `kmcfe` 库存与掉落 | **3.1.0 原生完整支持**（`GameStoreUtil.cs:102,130` 与 `BCGHelper.cs:291` 识别 `sig_state = "a"` + `Type = "skl"`）；作为支线/Boss 战/爬塔高频奖励，替代网游时代漫长抽重复卡。 |
| **黄金（Gold）** | `build_evo_costs()` 中 `sc = 0`（暂免费） | Phase 1 补 `.fakeserver-gold`，按原版黄金/经验比（~0.9~1.05）启用轻度金币阀，同步在关卡与竞技场足量产金。 |
| **多星级锁定池（1★～5★）与锻造** | 当前 `crystal_bots() = []`，64 人全解锁 | Phase 1 改为阶梯卡池 + 章节送卡/水晶；Phase 2 按 `forge_calc_cn.js` 原版公式接通 `/bcg/sell-hero` 锻造（可适当多送饿鲨狗粮）。 |
| **技能“黄字变量”随 Rank / `sig_lvl` 动态缩放** | 逆向与当前 C# 外包均先按满阶满觉最大值迁移（不阻塞当前批量外包） | 后期精修阶段在 `ISkillBridge` 增加 `GetRank(p)`（1..5）与 `GetSigLevel(p)`（0..100），对照原版截图中的**黄字变量**（如低阶铁皮导弹暴击率、招牌缩放系数）接入插值，**白字常量保持不变**。 |
| **Act 1 新手村矿石缺口修正** | **已在 `tools/import_story.py` 完成上调**（`oreTierMax 4→5, oreCount 6→10`） | 经 `tools/sim_progression_economy.py` 验算：原版曲线下单遍通关 Act 1 累计 `106.3 万 XP`，配合少量支线探索/免费水晶即可出村拉起 **3 人 4★ R4** 主力队。 |

### 1.3 黄金系统与基地守将产金规划（待编译机 Phase 1 落地）
- **现状核实**：`Server/data/base_active_template.json` 已放置 `gold`（`"entityType":"generator","resourceType":"gold"`）建筑与 3D 守将槽位，但 `.fakeserver-gold` 持久化、基地收金与守将产金公式尚未在 `Server/*.lbl` 接通，目前升级/升阶 `sc = 0`（暂免费）。
- **防瓶颈配平原则（消除原版 4★/5★ 突然缺金卡死）**：
  - 原版吃矿耗金比约 `0.91~1.05 金/经验`，算上升阶费后总耗金约为总经验的 **`1.35~1.5 倍`**（4★ 满 R5 需 `114.2 万金`、5★ R5 需 `319.5 万金`）。
  - **1. 主线/爬塔保底产金（按矿石 XP × 1.25~1.4 同步掉落）**：Act 1 单战 `5k~20k` → Act 2 `30k~80k` → Act 3 `80k~150k`，外加章节首通黄金箱，确保玩家正常推图永远够钱吃掉掉落矿石并完成主力 3 人升阶。
  - **2. 接通基地 `gold` 生成器 + 守将战力加成**：服务端按离线挂机时间累积基地黄金（设 24h 蓄水池上限，上线一键收取），每小时产金速率挂钩**基地上阵守将总战力（PI / 星级 / 阶级）**，让高阶卡与二三队在基地具备持续正反馈。
  - **3. 竞技场 & 卖矿周转（服务深度养狗粮锻造）**：多队狂练或大规模养满级饿鲨锻造时，通过竞技场高额金币奖与客户端原生 `/bcg/convert-to-coin`（多余低阶矿按 ~`0.47~0.53 金/经验` 换金）轻松补齐。

---

## 二、渐进式全局战役与数值总表（共 26 关：已有 7 关 + 待外包 19 关）

> **渐进体量与编号规则（方案 B，`qid 第一位 = act + 1`，各幕章号均从 1 起算）**：
> - `1.x.x` = 新手教程（FTE 占用）
> - **Act 1（新手村，`2.1.1`～`2.4.1`，1～2 关/章）**：保留内置 4 章 5 关，高资源投放，出村即成型 **3 人 4★ R4 满级主力**（约 1.5～2.5 小时）。
> - **Act 2（新昆特莎暗流，`3.1.1`～`3.3.3`，3 关/章）**：3 章（`chapter: 1..3`）× 3 关 = **9 关**（保留已有 `3.1.1`、`3.2.1`，新增 7 关），填满 UI 第一排 3 卡；主力推进至 **4★ R5 / 首支 5★ R4**（约 6～8 小时）。
> - **Act 3（跨宇宙终局，`4.1.1`～`4.2.6`，6 关/章）**：2 章（`chapter: 1..2`）× 6 关 = **12 关**（全部新增），填满 UI 两排 6 卡原版大章体验；考验多职业 2～3 队轮换，毕业 **5★ R5 满级队**（约 10～15 小时）。

### 2.1 Act 1：新手村（内置 4 章 5 关，保持地图不变，建议上调 `DEFAULT_BUILTIN_REWARDS`）
| qid | 章节（章/关） | 关卡名 | 最终 Boss（`bot_id`） | 敌方等级 | AI 档位 | 推荐 PI | `xpPerFight` | 掉落配置（`oreMax/cnt · spkTier/cnt`） | 阶段产出定位 |
| :--- | :---: | :--- | :--- | :---: | :---: | :---: | :---: | :---: | :--- |
| `2.1.1` | Ch1 · M1 | 雷震伏击 | `bludgeon_gs_rd20` | 8～14 | Default | 4,500 | 180 | `ore 4/6 · spk 1/2` | 新手首战，快速升至 R2 |
| `2.2.1` | Ch2 · M1 | 资源扫描 | `barricade_cin_dotm` | 14～20 | Default | 6,500 | 220 | `ore 4/8 · spk 2/2` | 熟悉支线与克制，升至 R2 满 |
| `2.3.1` | Ch3 · M1 | 雷震清算 | `bludgeon_gs_rd20` | 20～26 | Hardish | 9,000 | 260 | `ore 4/10 · spk 2/2` | 升至 R3 中段 |
| `2.3.2` | Ch3 · M2 | 红蜘蛛的装置 | `fte_stars_gs_t3` | 24～30 | Hardish | 11,500 | 300 | `ore 5/6 · spk 3/2` | 首次高额 T5 矿，拉起 R3 满 |
| `2.4.1` | Ch4 · M1 | 汽车大师清算 | `motormaster_gs_voyager2015` | 28～36 | Hardish | 14,500 | 360 | `ore 5/8 · spk 3/2` | 出新手村：3 人队达 **R4 Lv40** |

---

### 2.2 Act 2：新昆特莎暗流（`act: 2`，`qid: 3.x.y`，3 章 × 3 Missions/Ch = 9 关，UI 每章 1 排 3 卡）

#### 第 1 章（`act: 2, chapter: 1`，`chapterName: "第一章：心智畸变"`）
| qid | 状态 | dim / 舞台（`theme · arenaPool`） | 关卡名 | 最终 Boss（`bot_id`） | 敌方等级 | AI 档位 | 推荐 PI | `xpPerFight` | 掉落配置（`oreMax/cnt · spkTier/cnt`） | 剧情承上启下梗概 |
| :--- | :---: | :--- | :--- | :--- | :---: | :---: | :---: | :---: | :---: | :--- |
| `3.1.1` | **已有** | 5 · `primordial` (`mine,karnak`) | 深渊矿坑的共振 | `shockwave_gs` | 38～64 | Hardish→Hard | 19,500 | 220 | `ore 4/8 · spk 3/2` | 警车与千斤顶追查红蜘蛛装置源头，击退失控钢锁与震荡波，发现奇点矿脉侵蚀火种的真相。 |
| `3.1.2` | 待外包 | 5 · `primordial` (`mine,rust`) | 迷雾信号塔 | `soundblaster_gs_mp13b` | 42～58 | Hardish→Hard | 21,000 | 260 | `ore 4/9 · spk 3/2` | 震荡波撤退前激活了外围中继塔；大黄蜂与爵士穿过矿坑浓雾，粉碎声波克隆体音板的干扰矩阵。 |
| `3.1.3` | 待外包 | 6 · `primordial` (`karnak,mine`) | 畸变增幅炉 | `mixmaster_cin_rotf` | 46～66 | Hard | 23,000 | 300 | `ore 5/6 · spk 3/2` | 攻入矿坑主熔炉，迎战被紫光强化到癫狂的搅拌大师与鲨鱼精重装卫队，彻底炸毁矿脉共振源。 |

#### 第 2 章（`act: 2, chapter: 2`，`chapterName: "第二章：金盘与霸王"`）
| qid | 状态 | dim / 舞台（`theme · arenaPool`） | 关卡名 | 最终 Boss（`bot_id`） | 敌方等级 | AI 档位 | 推荐 PI | `xpPerFight` | 掉落配置（`oreMax/cnt · spkTier/cnt`） | 剧情承上启下梗概 |
| :--- | :---: | :--- | :--- | :--- | :---: | :---: | :---: | :---: | :---: | :--- |
| `3.2.1` | **已有** | 6 · `ruinedcity` (`rust,chicago`) | 时空裂隙的哨声 | `megatron_gs_leader2015` | 40～68 | Hardish→Hard | 24,500 | 250 | `ore 4/8 · spk 3/2` | 擎天柱闯入废墟都市截获巨无霸求救信号，突破恐龙勇士试炼与声波封锁，与图谋金盘的 G1 威震天交锋。 |
| `3.2.2` | 待外包 | 6 · `primordial` (`karnak,rust`) | 原始密林伏击 | `scorponok_bw_kabam` | 48～68 | Hard | 26,500 | 320 | `ore 5/7 · spk 3/2` | 救出巨无霸先遣队后深入原始林地，遭遇黄蜂勇士与巨蝎勇士设下的毒液陷阱，查明金盘碎片落向。 |
| `3.2.3` | 待外包 | 6 · `primordial` (`karnak,mine`) | 巨无霸的觉醒 | `optimusprimal_bw_mp32` | 52～72 | Hard | 28,500 | 360 | `ore 5/8 · spk 3/3` | 猩猩队长因金盘辐射短暂失控，汽车人与犀牛勇士联手将其唤醒，两代领袖正式结盟对抗五面怪。 |

#### 第 3 章（`act: 2, chapter: 3`，`chapterName: "第三章：霸天虎铁幕"`）
| qid | 状态 | dim / 舞台（`theme · arenaPool`） | 关卡名 | 最终 Boss（`bot_id`） | 敌方等级 | AI 档位 | 推荐 PI | `xpPerFight` | 掉落配置（`oreMax/cnt · spkTier/cnt`） | 剧情承上启下梗概 |
| :--- | :---: | :--- | :--- | :--- | :---: | :---: | :---: | :---: | :---: | :--- |
| `3.3.1` | 待外包 | 5 · `quintessa` (`rust,mine`) | 锈海燃料港 | `cyclonus_gs_uw06` | 55～74 | Hard | 30,500 | 380 | `ore 5/8 · spk 3/3` | 威震天退守锈海燃料枢纽，汽车人奇袭补给线，遭遇冷酷的狂飙与特技派封锁（`deadend_gs_deluxe2015`）。 |
| `3.3.2` | 待外包 | 6 · `ruinedcity` (`hongkong,chicago`) | 苍穹截击战 | `thundercracker_gs_leader2015` | 58～78 | Hard | 33,000 | 420 | `ore 5/9 · spk 4/2` | 寻觅者中队（惊天雷、挽歌、冲锋、滑流）在都市高空封锁航道，天火与风刃带队杀出重围。 |
| `3.3.3` | 待外包 | 6 · `ruinedcity` (`hongkong,karnak`) | 钢铁暴君的怒火 | `megatron_cin_rotf` | 62～82 | Hard→Harder | 36,000 | 460 | `ore 5/9 · spk 4/2` | 电影宇宙威震天率碎骨魔与眩晕（`grindor_cin_rotf`）强袭据点，落败前竟被一道暗紫空间门强行拖走——引出 Act 3。 |

---

### 2.3 Act 3：跨宇宙终局（`act: 3`，`qid: 4.x.y`，2 章 × 6 Missions/Ch = 12 关，UI 每章两排 6 卡满排）

#### 第 1 章（`act: 3, chapter: 1`，`chapterName: "第一章：赛博坦裂隙"`，6 关满排）
| qid | 状态 | dim / 舞台（`theme · arenaPool`） | 关卡名 | 最终 Boss（`bot_id`） | 敌方等级 | AI 档位 | 推荐 PI | `xpPerFight` | 掉落配置（`oreMax/cnt · spkTier/cnt`） | 剧情承上启下梗概 |
| :--- | :---: | :--- | :--- | :--- | :---: | :---: | :---: | :---: | :---: | :--- |
| `4.1.1` | 待外包 | 5 · `ruinedcity` (`chicago,rust`) | 裂隙边缘的先锋 | `bonecrusher_cin_rotf` | 66～84 | Harder | 39,000 | 500 | `ore 5/9 · spk 4/2` | 踏入暗紫空间门后的破碎赛博坦城区，正面击溃狂暴的碎骨魔与路障先锋群。 |
| `4.1.2` | 待外包 | 6 · `ruinedcity` (`hongkong,chicago`) | 钢铁防线失守 | `ironhide_cin_rotf` | 70～88 | Harder | 42,000 | 540 | `ore 5/9 · spk 4/2` | 发现被时空镜像复制的电影铁皮与漂移把守通讯塔，阿尔茜与克劳莉娅协同突破火力网。 |
| `4.1.3` | 待外包 | 6 · `primordial` (`karnak,mine`) | 狂野猎场 | `tantrum_gs_kabam` | 74～92 | Harder | 45,000 | 580 | `ore 5/10 · spk 4/2` | 裂隙深处的原始竞技场，巨狰狞猛虎与失控机器恐龙在此混战，突出重围夺取导航信标。 |
| `4.1.4` | 待外包 | 6 · `ruinedcity` (`hongkong,mine`) | 音爆迷宫 | `soundwave_gs` | 78～96 | Harder | 48,000 | 620 | `ore 5/10 · spk 4/3` | 声波与音板联手布下高频声波陷阱，录音机与幻影用反相声波破解迷宫并击败声波。 |
| `4.1.5` | 待外包 | 6 · `unicron` (`rust,karnak`) | 暗影镜像 | `nemesisprime_gs_voyager2015` | 82～100 | Harder | 52,000 | 660 | `ore 5/10 · spk 4/3` | 暗黑擎天柱率领腐化汽车人镜像阻击，擎天柱直面“黑暗的自己”并击碎其火种枷锁。 |
| `4.1.6` | 待外包 | 6 · `primordial` (`karnak,hongkong`) | 裂隙守门人 | `galvatron_gs_voyager2016` | 86～105 | Harder→Hardest | 56,000 | 720 | `ore 5/10 · spk 4/3` | 疯狂的惊破天率狂飙与冲击波守护终局传送阵，击败他后元祖圣殿的大门轰然开启。 |

#### 第 2 章（`act: 3, chapter: 2`，`chapterName: "第二章：元祖觉醒·震天尊"`，6 关满排）
| qid | 状态 | dim / 舞台（`theme · arenaPool`） | 关卡名 | 最终 Boss（`bot_id`） | 敌方等级 | AI 档位 | 推荐 PI | `xpPerFight` | 掉落配置（`oreMax/cnt · spkTier/cnt`） | 剧情承上启下梗概 |
| :--- | :---: | :--- | :--- | :--- | :---: | :---: | :---: | :---: | :---: | :--- |
| `4.2.1` | 待外包 | 6 · `unicron` (`rust,mine`) | 堕落圣物卫队 | `deadend_gs_deluxe2015` | 90～108 | Harder | 60,000 | 760 | `ore 5/10 · spk 4/3` | 踏入元祖外殿，击溃被圣物能量强化的封锁、反冲（`kickback_gs_kabam`）与汽车大师残部。 |
| `4.2.2` | 待外包 | 6 · `ruinedcity` (`hongkong,chicago`) | 寻觅者风暴 | `slipstream_gs` | 94～112 | Hardest | 64,000 | 800 | `ore 5/10 · spk 4/3` | 滑流统领精锐寻觅者（闹翻天、惊天雷、冲锋、挽歌）发动无死角空袭，突破圣殿高空防线。 |
| `4.2.3` | 待外包 | 6 · `primordial` (`karnak,chicago`) | 领袖的试炼 | `rodimusprime_gs_mp09` | 98～116 | Hardest | 68,000 | 850 | `ore 5/10 · spk 4/4` | 圣殿幻象具现出补天士、通天晓与探长作为“领导模块试炼”，唯有全员顶配小队方可通过。 |
| `4.2.4` | 待外包 | 6 · `primordial` (`mine,karnak`) | 亡灵的低语 | `necrotronus_gs_kabam` | 102～120 | Hardest | 73,000 | 900 | `ore 5/10 · spk 4/4` | 堕落圣殿内殿，五面怪释放终极造物亡灵尊，以恐怖的吸血与减益压制来犯联军。 |
| `4.2.5` | 待外包 | 6 · `unicron` (`karnak,rust`) | 混沌双翼 | `grindor_cin_rotf` | 106～122 | Hardest | 78,000 | 950 | `ore 5/10 · spk 4/4` | 震天尊王座前的最后屏障：眩晕与震荡波、惊破天联手死守，为元祖降临争取最后倒计时。 |
| `4.2.6` | 待外包 | 6 · `primordial` (`karnak,hongkong`) | 终局：堕落金刚 | `megatronus_gs_kabam` | 110～125 | Hardest | 85,000 | 1,000 | `ore 5/10 · spk 4/4` | 汽车人与巨无霸联军直面元祖震天尊，粉碎五面怪的跨宇宙收割计划，开启无尽爬塔与自由探索纪元！ |

---

## 三、合法 `bot_id` 速查白名单（核对自 `Server/gamedata.lbl` 64 战斗角色）

> 外包 Agent 在 `tiles[].boss`、`portraitImage` 与 `dialogueTable[].character` 中**只能使用以下 ID**（`fte_marissa_t1` 仅限对话与头像，禁止当战斗 Boss）：

- **汽车人 / 巨无霸（29 名战斗 + 1 名指挥官）**：  
  `arcee_gs_deluxe2014`, `blaster_gs_leader2016`, `bumblebee_cin_dotm`, `bumblebee_gs_kabam`, `cheetor_bw_transmetal`, `chromia_gs_kabam`, `cliffjumper_gs_kabam`, `dinobot_bw_kabam`, `drift_cin_aoe`, `grimlock_gs_mp08`, `hotrod_cin_tlk`, `hound_cin_tlk`, `ironhide_cin_rotf`, `ironhide_gs_kabam`, `jazz_gs_twm05`, `jetfire_gs_leader2014`, `mirage_gs_deluxe2016`, `optimusprimal_bw_mp32`, `optimusprime_cin_tf`, `prowl_gs_deluxe2016`, `ratchet_gs_kabam`, `rhinox_gs_voyager2014`, `rodimusprime_gs_mp09`, `sideswipe_gs`, `sunstreaker_gs_deluxe2008`, `ultramagnus_gs_leader`, `wheeljack_gs_mp20`, `windblade_gs`, `fte_optimus_gs_t3`（仅对话头像：`fte_marissa_t1`）
- **霸天虎 / 原始兽 / 鲨鱼精（35 名）**：  
  `barricade_cin_dotm`, `bludgeon_gs_rd20`, `bonecrusher_cin_rotf`, `cyclonus_gs_uw06`, `deadend_gs_deluxe2015`, `dirge_gs_deluxe2008`, `galvatron_gs_voyager2016`, `grindor_cin_rotf`, `kickback_gs_kabam`, `megatron_cin_rotf`, `megatron_gs_leader2015`, `megatronus_gs_kabam`, `mixmaster_cin_rotf`, `motormaster_gs_voyager2015`, `necrotronus_gs_kabam`, `nemesisprime_gs_voyager2015`, `ramjet_gs_deluxe2008`, `scorponok_bw_kabam`, `shockwave_gs`, `skywarp_gs_leader2015`, `slipstream_gs`, `soundblaster_gs_mp13b`, `soundwave_gs`, `tantrum_gs_kabam`, `thundercracker_gs_leader2015`, `waspinator_gs_deluxe`, `fte_stars_gs_t3`, `sharkticon_gs_kabam`, `sharkticon_gs_brawler`, `sharkticon_gs_demolition`, `sharkticon_gs_scout`, `sharkticon_gs_tactician`, `sharkticon_gs_tech`, `sharkticon_gs_warrior`
- **合法主题与竞技场**：
  - `board.theme`：`primordial` / `quintessa` / `ruinedcity` / `unicron`（核对自 `Server/data/quest_terrain.json` 的 `_shipped_board_themes`）
  - `arena` / `arenaPool`：`chicago` / `hongkong` / `karnak` / `mine` / `rust`
  - `aiProfile`：`Default` / `Hardish` / `Hard` / `Harder` / `Hardest`

# Gacha 水晶贴图资源映射表（Fandom 对照版）

> **说明**：
> - 所有路径均对应手机 ODR `toc.wad` / `manifest.json` 中实际存在的资源（`gacha/crystals/<文件名>`，下发给客户端时不带 `.png` 后缀）。
> - **严禁重命名 `gacha/` 下的原始贴图文件**；Kabam 原厂部分内部文件名与星级存在历史错位（例如 5 星机器人水晶实际对应 `crystal_uber_bot_4star`，4 星白水晶对应 `crystal_spec_loevent_bot`），后续在 `server_go/internal/gamedata/gacha_store.go` 或商店配置中一律以本表映射为准。
> - 比对来源：Fandom Wiki 离线页面 `Crystal`、`Crystal/Bot Crystals` 参考图 + `gacha_odr/gacha/crystals/` 全量 72 张贴图逐像素相似度及目视复核。

---

## 一、已精确确认的映射（Fandom 像素对照 / 官方命名明确）

### 1. 核心机器人水晶（Bot Crystals）

| 中文名 | 英文原名 | 外观特征 | 资源路径（无后缀） | 确认方式 |
| :--- | :--- | :--- | :--- | :--- |
| 1星机器人水晶 / 增援水晶 | 1-Star Bot Crystal | 亮蓝常规造型 | `gacha/crystals/crystal_reg_bot01` | Fandom 像素比对 (`cos=0.978`) |
| 2星机器人水晶 | 2-Star Bot Crystal | 橙金常规造型 | `gacha/crystals/crystal_reg_bot02` | Fandom 像素比对 (`cos=0.999`) |
| 3星机器人水晶 | 3-Star Bot Crystal | 冰蓝翼形造型 | `gacha/crystals/crystal_spec_bot_standard` | Fandom 像素比对 (`cos=0.999`) |
| 4星机器人水晶 | 4-Star Bot Crystal | 冰白/纯白翼形造型 | `gacha/crystals/crystal_spec_loevent_bot` | Fandom 像素比对 (`cos=0.982`) |
| 5星机器人水晶 | 5-Star Bot Crystal | 淡紫白高阶造型 | `gacha/crystals/crystal_uber_bot_4star` | Fandom 像素比对 (`cos=0.973`) |
| 高等机器人水晶 | Premium Bot Crystal | 亮金翼形造型 | `gacha/crystals/crystal_spec_bot_premium` | Fandom 像素比对 (`cos=0.970`) |
| 超级机器人水晶（3~4星） | Superior Bot Crystal | 深蓝翼形造型 | `gacha/crystals/crystal_spec_bot_3star` | Fandom 像素比对 (`cos=0.975`) |

### 2. 六大职业专属水晶（Class Crystals，适合机器人货币商店）

| 职业（官方标准译名） | 英文名 | 外观特征 | 资源路径（无后缀） |
| :--- | :--- | :--- | :--- |
| **斗士**（Brawler） | Brawler Crystal | 紫色翼形 | `gacha/crystals/crystal_spec_class_brawler` |
| **爆破**（Demolitions） | Demolitions Crystal | 橙金色翼形 | `gacha/crystals/crystal_spec_class_demolition` |
| **侦查**（Scout） | Scout Crystal | 翠绿色翼形 | `gacha/crystals/crystal_spec_class_scout` |
| **战术**（Tactician） | Tactician Crystal | 深蓝色翼形 | `gacha/crystals/crystal_spec_class_tactician` |
| **科技**（Tech） | Tech Crystal | 亮青色翼形 | `gacha/crystals/crystal_spec_class_tech` |
| **战士**（Warrior） | Warrior Crystal | 正红色翼形 | `gacha/crystals/crystal_spec_class_warrior` |

### 3. 时代 / 阵营主题水晶（Series Crystals）

| 中文名 | 英文原名 | 外观特征 | 资源路径（无后缀） | 确认方式 |
| :--- | :--- | :--- | :--- | :--- |
| 猛兽侠水晶 | Beast Wars / Maximal Potential Crystal | 猛兽徽章造型 | `gacha/crystals/crystal_beast_wars` | Fandom 像素比对 (`cos=0.998`) |
| G1 世代水晶 | Ultimate Generations Crystal | 粉金 G1 徽章造型 | `gacha/crystals/crystal_generation` | Fandom 像素比对 (`cos=0.998`) |
| 电影水晶（高等） | Premium Cinematic Crystal | 蓝青翼形 | `gacha/crystals/crystal_spec_cinematic_bot` | Fandom 像素比对 (`cos=0.977`) |
| 电影水晶（徽章版） | Cinematic Crystal (Emblem) | 银蓝徽章造型 | `gacha/crystals/crystal_cinematic` | 贴图实景核对 |
| 变5 电影主题水晶 | Cinematic TF5 Crystal | 紫蓝翼形 | `gacha/crystals/crystal_spec_cinematic_tf5` | 贴图实景核对 |

### 4. 火种 / 精华水晶（Spark & Essence Crystals）

| 中文名 | 英文原名 | 外观特征 | 资源路径（无后缀） | 确认方式 |
| :--- | :--- | :--- | :--- | :--- |
| 基础火种水晶（v2） | Tier 1 Class Spark Crystal (v2) / Basic Spark | 深青常规造型 | `gacha/crystals/crystal_reg_spark` | Fandom 像素比对 (`cos=0.973`) |
| T1 职业火种水晶 | Tier 1 Class Spark Crystal | 蓝青翼形 | `gacha/crystals/crystal_spec_spark01` | Fandom 像素比对 (`cos=0.999`) |
| T2 职业火种/精华水晶 | Tier 2 Class Spark / Essence Crystal | 亮青翼形 | `gacha/crystals/crystal_spec_spark02` | Fandom 像素比对 (`cos=0.999`) |
| T3 职业精华水晶 | Tier 3 Class Essence Crystal | 冰蓝全晶体 | `gacha/crystals/crystal_spec_spark_03_essence` | 命名 + 外观核对 |
| T4 高阶火种水晶 | Tier 4 / Uber Spark Crystal | 深蓝高阶造型 | `gacha/crystals/crystal_uber_spark04` | 命名 + 外观核对 |
| T1 模块火种水晶 | Tier 1 Mod Spark Crystal | 浅绿翼形 | `gacha/crystals/crystal_spec_mod_spark01` | 命名 + 外观核对 |
| T2 模块火种水晶 | Tier 2 Mod Spark Crystal | 淡紫翼形 | `gacha/crystals/crystal_spec_mod_spark02` | 命名 + 外观核对 |
| 高阶模块火种水晶 | Tier 3+ / Uber Mod Spark Crystal | 蓝紫高阶造型 | `gacha/crystals/crystal_uber_mod_spark` | 命名 + 外观核对 |

### 5. 模块水晶（Mod Crystals）

| 中文名 | 英文原名 | 外观特征 | 资源路径（无后缀） |
| :--- | :--- | :--- | :--- |
| 1星模块水晶 | 1-Star Mod Crystal | 暗青常规造型 | `gacha/crystals/crystal_reg_mod_1star` |
| 2星模块水晶 | 2-Star Mod Crystal | 浅绿常规造型 | `gacha/crystals/crystal_reg_mod_2star` |
| 标准模块水晶 | Standard Mod Crystal | 暗青翼形 | `gacha/crystals/crystal_spec_mod_standard` |
| 高等模块水晶 | Premium Mod Crystal | 翠绿翼形 | `gacha/crystals/crystal_spec_mod_premium` |
| 3星模块水晶 | 3-Star Mod Crystal | 深绿翼形 | `gacha/crystals/crystal_spec_mod_3star` |
| 4星/高阶模块水晶 | 4-Star / Uber Mod Crystal | 翠绿高阶造型 | `gacha/crystals/crystal_uber_mod` |

### 6. 免费 / 黄金 / 玩法模式奖励水晶

| 用途 | 英文原名 | 外观特征 | 资源路径（无后缀） | 确认方式 |
| :--- | :--- | :--- | :--- | :--- |
| 4小时免费水晶（矿石/消耗品） | 4-Hour / Ore-13 Crystal | 翠绿常规造型 | `gacha/crystals/crystal_reg_4hr` | 官方命名 + 外观核对 |
| 每日免费水晶 | Daily Crystal | 亮黄常规造型 | `gacha/crystals/crystal_reg_daily` | 官方命名 + 外观核对 |
| 黄金水晶（高阶） | Gold Crystal | 暗金翼形 | `gacha/crystals/crystal_spec_gold` | Fandom 像素比对 (`cos=0.980`) |
| 黄金水晶（常规） | Regular Gold Crystal | 暗金常规造型 | `gacha/crystals/crystals_reg_gold` | 命名 + 外观核对 |
| 竞技场水晶 | Arena Crystal | 橙金常规造型 | `gacha/crystals/crystal_reg_arena` | 命名 + 外观核对 |
| 联盟水晶 | Alliance Crystal | 暗红常规造型 | `gacha/crystals/crystal_reg_alliance` | 命名 + 外观核对 |
| 突袭水晶（常规） | Raid Crystal | 黄绿常规造型 | `gacha/crystals/crystal_reg_raid` | 命名 + 外观核对 |
| 突袭水晶（高阶） | Special Raid Crystal | 黄绿翼形 | `gacha/crystals/crystal_spec_raid` | 命名 + 外观核对 |
| 任务水晶 1 / 2 | Quest Crystal 1 / 2 | 蓝 / 紫常规造型 | `gacha/crystals/crystal_reg_quest`、`crystal_reg_quest02` | 命名 + 外观核对 |

### 7. 角色限定水晶（Featured Character Crystals，共 16 个）

适合后续做限时轮换或机器人货币商店自选角色池：

| 角色 | 资源路径（无后缀） | 外观色调 |
| :--- | :--- | :--- |
| 录音机（Blaster） | `gacha/crystals/crystal_special_blaster` | 红黄翼形 |
| 大黄蜂（Bumblebee） | `gacha/crystals/crystal_spec_bumblebee` | 黄青翼形 |
| 黄豹勇士（Cheetor） | `gacha/crystals/crystal_special_cheetor` | 金蓝翼形 |
| 狂飙（Cyclonus） | `gacha/crystals/crystal_spec_cyclonus` | 紫青翼形 |
| 恐龙勇士（Dinobot） | `gacha/crystals/crystal_spec_dinobot` | 金蓝翼形 |
| 惊破天（Galvatron） | `gacha/crystals/crystal_spec_galvatron` | 紫红翼形 |
| 探长（Hound） | `gacha/crystals/crystal_spec_hound` | 军绿黄翼形 |
| 爵士（Jazz） | `gacha/crystals/crystal_spec_jazz` | 银蓝翼形 |
| 天火（Jetfire） | `gacha/crystals/crystal_spec_jetfire_gs` | 红白翼形 |
| 反冲（Kickback） | `gacha/crystals/crystal_special_kickback` | 黑黄紫翼形 |
| 威震天（Megatron） | `gacha/crystals/crystal_spec_megatron` | 红灰翼形 |
| 黑猩猩队长（Optimus Primal） | `gacha/crystals/crystal_spec_optimus_primal` | 红蓝黑翼形 |
| 补天士（Rodimus Prime） | `gacha/crystals/crystal_special_rodimusprime` | 焰橙黄翼形 |
| 萨克巨人（Scorponok） | `gacha/crystals/crystal_spec_scorponok` | 蓝紫金翼形 |
| 野牛（Tantrum） | `gacha/crystals/crystal_tantrum` | 橙红翼形 |
| 千斤顶（Wheeljack） | `gacha/crystals/crystal_wheeljack` | 白红绿翼形 |

### 8. 卡片背景横幅（`gacha/banners/`，共 2 张）

| 资源路径（无后缀） | 说明 |
| :--- | :--- |
| `gacha/banners/motdl_24hrcrystal` | 24小时/每日水晶卡片底图 |
| `gacha/banners/crystalgen_placeholder` | 通用水晶卡片底图 |

---

## 二、待确认 / 暂未定用途的剩余资源（共 14 张）

以下贴图未在 Fandom 两页离线图中直接匹配到唯一条目，保留外观记录，供后续设计商店/活动奖励时选用或舍弃：

| 文件名（`gacha/crystals/` 下） | 外观特征 | 推测原用途 / 备选建议 |
| :--- | :--- | :--- |
| `crystal_uber_bot` | 赤红金色高阶大造型 | 疑似高阶/限定 4~5星主题机器人水晶（如 Featured 5-Star / 精英池），视觉非常华丽，很适合做机器人货币商店顶级大奖 |
| `crystal_spec_ave` | 粉红翼形 | 联盟任务（AVE）奖励水晶（低阶/Map 1） |
| `crystal_spec_ave_02` | 深紫翼形 | 联盟任务（AVE）奖励水晶（中阶/Map 2） |
| `crystal_spec_ave_03` | 橙红暗金翼形 | 联盟任务（AVE）奖励水晶（高阶/Map 3） |
| `crystal_spec_loevent_mod` | 紫蓝翼形 | 限时活动（LiveOps Event）模块水晶 |
| `crystal_reg_generic01` | 浅紫常规造型 | 通用占位色板 1（可用于活动/补偿水晶） |
| `crystal_reg_generic02` | 深红常规造型 | 通用占位色板 2 |
| `crystal_reg_generic03` | 亮蓝常规造型 | 通用占位色板 3 |
| `crystal_reg_generic04` | 暗青常规造型 | 通用占位色板 4 |
| `crystal_reg_bot02_carrot` | 蓝黄带彩蛋装饰常规造型 | 疑似愚人节/活动彩蛋版 2星水晶 |
| `placeindicatorcrystal_01` ~ `04` | 4 个空心线框轮廓图 | 仅用于开水晶转盘/槽位的 UI 占位指示框，**不是可购买水晶图标** |

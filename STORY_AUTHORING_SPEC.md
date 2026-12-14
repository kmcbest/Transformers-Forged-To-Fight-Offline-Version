# 外部 AI 剧情与关卡创作标准作业规范（`Story JSON` 流水线）

> **适用对象**：任何外部 AI Agent（Claude / Gemini / Codex 等）或剧情协作者，用于按全局总表批量创作 `Server/data/stories/Ch*.json` 单关地图与对白。  
> **核心原则**：零代码、零 Legible 风险；严格遵守全局数值总表与 64 角色白名单；必须通过 `python tools/import_story.py <file> --dry-run` 全绿校验才算交卷。

---

## 一、物理边界：只读禁区 vs 唯一交付区

### 1. 只读禁区（严禁修改！）
以下文件对关卡创作任务**严格只读**：
- `Server/*.lbl`（`gamedata.lbl` / `fakeserver.lbl` / `upgrades.lbl` 等）
- `tools/*.py`、`mono310/**`
- `Server/data/stories_compiled/**`、`Server/data/custom_stories_index.json`、`Server/data/quest_terrain.json`、`Server/data/story_scenery.json`、`Server/responses/**`（全部为自动编译产物，**严禁手改**）
- 已存在的其他关卡 JSON（如 `Ch3.1.1.json`、`Ch3.2.1.json`）

### 2. 唯一交付区
仅允许在 `Server/data/stories/` 目录下**新建指派给你的关卡 JSON 文件**，命名格式统一为：
- `Server/data/stories/Ch<qid>.json`（例如 `Ch3.1.2.json`、`Ch3.3.1.json`、`Ch4.1.1.json`）

> **编号约定（`qid 第一位 = act + 1`，每幕章号均从 1 开始）**：原版协议中 `1.x.x` 为新手教程、`2.1.1~2.4.1` 为内置 Act 1，因此 **Act 2 统一使用 `3.<chapter>.<mission>`**（`act: 2, chapter: 1..3`），**Act 3 统一使用 `4.<chapter>.<mission>`**（`act: 3, chapter: 1..2`）。

---

## 二、极简输入包（每次派单只喂 3 个文件，极省 Token）

建议按章派单（例如 Act 2 一次派同章剩余 2～3 关，Act 3 一次派 3 关），只喂以下最小上下文：
1. 本规范文档：`STORY_AUTHORING_SPEC.md`
2. 全局战役与数值总表：`CAMPAIGN_MASTER_TABLE.md`（含全部 26 关数值、Boss、剧情钩子与 64 角色白名单）
3. 黄金样板：`Server/data/stories/Ch3.1.1.json`（若续写同章后续关卡，顺带读取上一关的 `dialogueTable` 保持台词自然衔接）

---

## 三、JSON 创作 6 条硬红线（违反即导入门禁红灯）

1. **数值与归属 100% 严守总表**：
   - `qid`、`act`、`chapter`、`mission`、`chapterName`、关底 `boss`、`enemyLevel` 区间、`aiProfile`、`board.dim` / `theme` / `arenaPool` 与 `rewardPlan` 必须严格照抄 `CAMPAIGN_MASTER_TABLE.md`，**严禁擅自调高或调低数值**。
   - **同章多关对齐规则**：同一章内的所有 Mission（如 `3.1.1`、`3.1.2`、`3.1.3`）必须保持 **`act`、`chapter`、`chapterName` 完全一致**，仅递增 `mission`（1, 2, 3...）。
   - `rewardPlan` 必须完整填写以下键（供 `import_story.py` 精确编译进 `custom_stories_index.json`）：
     ```json
     "rewardPlan": {
       "recommendedPI": 21000,
       "xpPerFight": 260,
       "oreTierMax": 4,
       "oreCount": 9,
       "sparkTier": 3,
       "sparkCount": 2,
       "bossBonusSpark": true,
       "clearBonus": "T3/T4 矿石 + T3 职业火种"
     }
     ```
2. **严格白名单枚举（零拼写自由发挥）**：
   - `tiles[].boss`、`portraitImage`、`dialogueTable[].character` **只能取自 `CAMPAIGN_MASTER_TABLE.md` 第三节的 64 个合法战斗 `bot_id`**（`fte_marissa_t1` 仅限对话角色与头像，严禁设为战斗 `boss`）。
   - `board.theme` 仅限：`primordial` / `quintessa` / `ruinedcity` / `unicron`（核对自 `Server/data/quest_terrain.json`）。
   - `arena` / `arenaPool` 仅限：`chicago` / `hongkong` / `karnak` / `mine` / `rust`。
   - `aiProfile` 仅限：`Default` / `Hardish` / `Hard` / `Harder` / `Hardest`。
3. **棋盘拓扑与策略感**：
   - 坐标范围必须满足 `0 <= x < dim` 且 `0 <= y < dim`，且有且仅有 **1 个 `type: "start"`** 与 **1 个 `isFinalBoss: true`**。
   - 战斗场次：Act 2 推荐 **5～6 场**遭遇战，Act 3 推荐 **6～7 场**遭遇战。
   - 必须设计 **1～2 条左右分岔支路**（类似 `Ch3.1.1.json` 的菱形分岔，两条支路配置不同职业敌军，给玩家挑克制路线打的策略感），严禁做成纯一条直线或出现孤立/死胡同节点；所有 `links` 保持双向对称且全图连通。
4. **同关难度梯度与阵容多样性**：
   - 同一关内从入口哨兵 → 分岔守卫 → 精英护卫 → 关底 Boss，按总表 `enemyLevel` 区间平滑递增（关底 Boss 达到区间上限）。
   - 小兵与精英尽量贴合本章派系主题（如野兽战争章多用原始兽/巨无霸、寻觅者章多用飞机小队、矿坑/圣殿穿插对应职业鲨鱼精），避免同一张图里连续出现两个相同 `bot_id`。
5. **TF Lore 对白与手机 UI 排版红线**：
   - 每关配置 **4～5 段对话**：开场节点 `dlg_<qid>_intro`、中段/分岔 1～2 段、关底战前 `dlg_<qid>_boss_pre`、关底战后 `dlg_<qid>_boss_post`（挂载在 Boss 节点的 `dialoguePE`）。
   - 每段对话 **2～4 句**，每句控制在 **25～45 个汉字以内**（防止手机对话框折行溢出）。
   - 正确使用 `side`（我方 `left`、敌方 `right`）、`inShadow`（黑影伏笔/撤退）、`style`（`regular` / `shout`），保持经典角色人设与口癖（如钢锁“俺钢锁”、震荡波“合乎逻辑”、红蜘蛛傲慢狡猾、擎天柱沉稳、警车严谨）。
   - **严禁出现 Markdown 符号**（如 `**加粗**`）和 **ASCII 半角单引号 `'`**（统一用中文全角标点）。
6. **UTF-8 无 BOM 合法 JSON**：
   - 所有中文直接以 UTF-8 明文保存，无尾部多余逗号，无注释。

---

## 四、交卷唯一验收标准

写完指定关卡 JSON 后，**必须**在仓库根目录执行校验命令（仅校验不改编译产物）：

```powershell
python tools/import_story.py Server/data/stories/Ch<qid>.json --dry-run
```

（若一次写了多个关卡，可依次传多个路径或直接 `python tools/import_story.py --dry-run`。）

必须确认输出零错误、BFS 全连通、蓝图与对话引用全部通过方可交卷。**严禁自行执行 `git commit` 或 `git push`**。  
（汇总落盘时，由项目负责人统一执行 `python tools/import_story.py --no-repack` 或完整导入打包。）

---

## 五、可直接复制的外包派单 Prompt 模板

```text
请严格阅读并遵守 d:\Agent\tftf-darabat\STORY_AUTHORING_SPEC.md 中的所有规范，对照总表 d:\Agent\tftf-darabat\CAMPAIGN_MASTER_TABLE.md 与样板 d:\Agent\tftf-darabat\Server\data\stories\Ch3.1.1.json，创作以下剧情关卡 JSON：

目标关卡：<qid 列表，例如 3.1.2, 3.1.3（或 3.3.1, 3.3.2, 3.3.3）>
交付路径：d:\Agent\tftf-darabat\Server\data\stories\Ch<qid>.json

交付要求：
1. 严禁修改任何 .lbl / .py / stories_compiled / responses 文件，仅新建指定的 Ch<qid>.json。
2. 所有 qid、chapter、chapterName、boss、enemyLevel、aiProfile、rewardPlan 100% 严格照抄 CAMPAIGN_MASTER_TABLE.md。
3. 所有角色 ID 必须来自 CAMPAIGN_MASTER_TABLE.md 第三节的 64 合法战斗角色白名单（fte_marissa_t1 仅限对话/头像）。
4. 棋盘包含 1~2 条左右分岔支路，每关 4~5 段贴合 TF Lore 的紧凑中文对白（每句 25~45 字，无半角单引号和 Markdown 符号）。
5. 完成后运行 `python tools/import_story.py Server/data/stories/Ch<qid>.json --dry-run`，确保零报错通过。
6. 不要执行 git commit 或 git push。
```

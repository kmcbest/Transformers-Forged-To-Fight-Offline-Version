# 技能靶场自动化验收工作流与剧本设计经验库

本文档固化了 TFTF Offline 技能实现与回归验证的标准靶场工作流，配合以下工程工具链使用：
- C 侧靶场引擎：`tools/nativehook/autotest.h`、`tools/nativehook/autotest.c`
- MuMu 15 秒级热部署：`tools/deploy_autotest_mumu.py`
- 场景执行与断言：`tools/run_autotest.py`

---

## 一、双轨验收工作流规范

### 1. 默认工作流：**先审后验**（Default Workflow）

适用于新写技能、重做角色或精密回归排查——**先让人审剧本，再进靶场跑实机**。

1. **技能拆解与前置阅读**：
   - 读取官方中文技能描述（数据库 / 注释）以及 `Server/abilities/bots/<bot>.py`、`tools/nativehook/skills/bots/skill_<bot>.c`。
   - 拆出每一条独立机制（如：距离闪避、前冲反制、暴击充能、SP1/SP2/SP3 独立特效、觉醒技或低血线被动）。
2. **输出编号人类可读剧本（不直接跑测试）**：
   向用户提交一张**带编号**的验收剧本表，至少包含以下字段：
   - **序号**：`#1, #2, #3...`（用户可指定全测或只测特定序号，如 `--only 1,3`）
   - **验证目标**：要验证的具体技能条文与判定窗口
   - **双方与开局状态**：`P0 vs P1`、`qid`、初始能量 (`mana`)、初始血量 (`hp_ratio`)、开局注入 Buff (`initial_buffs`)、`freeze_enemy_ai` / `dummy_invincible`
   - **编排动作与战中注入**：`P0` 与 `P1` 的动作序列（何时后闪、何时前冲、何时 `APPLY_BUFF` / `SET_MANA` / `SET_HP` / `SP1~SP3`）
   - **验收通过标准**：`[AB_TRACE]` 日志断言与战斗画面肉眼观测重点（HUD 横幅、浮字 Callout、血条/能量变化）
3. **审阅对齐与转译 JSON**：
   - 用户确认（或提出修改意见）后，再将批准条目写入 `tools/autotest_scenarios/<bot>_test_<case>.json`。
4. **热部署与逐条实机运行**：
   - 若只改了技能 C/Python，禁止重打 1.39GB APK！直接执行：
     ```powershell
     python tools/run_autotest.py --deploy --serial 127.0.0.1:7555 --scenarios <json1> <json2> ... [--only 1,3]
     ```
   - 运行时在屏幕上通过 `skill_overlay` 展示 `[AUTOTEST] <banner>`，方便用户旁观比对。
5. **输出逐条验收报告**：
   - 汇总每条编号用例的断言结果、关键 `[AB_TRACE]` / `[AUTOTEST]` 证据以及人眼观察反馈（如发现异常记录缺陷并进入修复）。
6. **代表角色归档与物理锁定**：
   - 经用户确认“验收完成”的代表角色，登记至 [ACCEPTED_BOTS_REGISTRY.md](file:///e:/Agent/TFTF/re_notes/ACCEPTED_BOTS_REGISTRY.md) 与 `Server/abilities/accepted_bots_lock.json`，并运行 `python tools/check_accepted_lock.py --lock <bot_id>` 锁定其 `.py`、`skill_*.c` 与全部剧本 `.json` 的 SHA-256（门禁默认自动校验防篡改）。

---

### 2. 特指工作流：**先验后审**（仅当用户明确要求时触发）

仅当用户明确说明“先验后审 / 你先自测完汇报”时使用，用于无人值守预验证。

1. **自主拆解与转 JSON**：Agent 直接理解技能描述并编写 `tools/autotest_scenarios/*.json`。
2. **热部署自测与原地修复**：调用 `tools/deploy_autotest_mumu.py` 热更 + `tools/run_autotest.py` 执行并排查问题。
3. **3 轮失败熔断铁律（节约算力）**：
   - 对同一角色或同一场景，若“改代码 -> 热部署 -> 跑靶场”**连续 3 轮未通过**，**必须立即停止自动循环**。
   - 保留现场日志（`build/autotest_last_ring.log` 或 `--out-log`），向用户汇报已确认事实、卡点位置与可选方案。
4. **输出验收报告与真机交付边界**：
   - 自测全绿后输出验收报告供用户审阅；待用户确认后，再由用户（或明确指令后）打包正式 APK 安装到真机复验。

---

## 二、靶场 JSON 协议速查

### 1. 顶层与双方状态字段
- `name`: 场景标识名
- `banner`: 可选，进战斗首帧通过 `skill_overlay` 显示 `[AUTOTEST] <banner>`，建议带编号如 `"#1 Arcee Passive & Dash"`
- `qid`: 关卡 ID（默认 `"1.1.1"`）
- `auto_fight`: `0` 或 `1`（若 `p0_script` 非空，脚本跑完后再根据此值决定是否接管 AutoFight）
- `freeze_enemy_ai`: `0` 或 `1`（推荐 `1`，避免 AI 乱动破坏编排好的交互窗口）
- `dummy_invincible`: `0` 或 `1`（测试多段 SP 或 DOT 累加时建议开启，防止敌方提前死亡）
- `player_invincible`: `0` 或 `1`
- `max_duration_ms`: 超时结束毫秒数（单条用例建议 `15000` ~ `25000`）
- `p0` / `p1`:
  - `bid`: 角色 `bot_id`
  - `mana`: 初始能量（`0.0` ~ `3.0`）
  - `hp_ratio`: 初始血量比例（`0.01` ~ `1.0`，自动钳位防 0 暴毙）
  - `initial_buffs`: 开局挂载 Buff 数组，格式 `[{"id": "<mod_id>", "dur": 5.0, "stacks": 1}]`

### 2. `p0_script` / `p1_script` 动作指令
- **移动与交互动作**：
  `WAIT` (`duration_ms`), `DASH`, `LIGHT`, `MEDIUM`, `HEAVY`, `RANGED` (或 `SHOOT`), `BLOCK` (`hold_ms` / `duration_ms`), `DODGE`, `SIDESTEP_LEFT`, `SIDESTEP_RIGHT`, `SP1`, `SP2`, `SP3`
- **战中即时状态注入动作**（即时生效并推进到下一步）：
  - `APPLY_BUFF` / `BUFF`: `{"action": "APPLY_BUFF", "target": "P1", "id": "<mod_id>", "dur": 4.0, "stacks": 1}`
  - `SET_MANA`: `{"action": "SET_MANA", "target": "P0", "mana": 2.0}`
  - `SET_HP` / `SET_HP_RATIO`: `{"action": "SET_HP", "target": "P0", "hp_ratio": 0.25}`
  > 注：`target` 可填 `"P0"` / `"P1"` 或 `0` / `1`；省略时默认作用于当前脚本所属方（`p0_script` -> `P0`，`p1_script` -> `P1`）。

---

## 三、剧本设计避坑经验库（Arcee 实战沉淀）

1. **远程开枪与远程闪避必须双边拉开距离**：
   - 开局双方默认处于近战贴脸距离，若直接让 `P0` 执行 `RANGED`，或等对方站桩不动，很容易受限于自身一次后闪距离或被对手卡位。
   - **最佳实践**：开局让 `p0_script` 与 `p1_script` 同步执行 `DODGE`（如需要更远可 `repeat: 2`），拉出安全远距离后再发射 `RANGED` / `SP1`。
2. **前冲惩罚（Dash Punishment）交互时序**：
   - 验证“敌方前冲时开枪/反制”时，需显式编排：`P0` 先 `DODGE` 拉距 + 短暂 `WAIT`，`P1` 先同步 `DODGE` 后通过计算好的 `WAIT` 发起 `DASH`，`P0` 在同一时间窗口发出 `RANGED` 或 `SP1`。
3. **SP1 / SP2 / SP3 必须精确预置初始能量**：
   - 验证 SP1 设 `mana: 1.5~2.0`；验证 SP2 设 `mana: 2.2~2.8`；**验证 SP3 务必在开局或施放前注入 `mana: 3.0`**（实机曾出现未满气导致双方傻站发呆的假阴性）。
4. **高伤片段记得保护靶子不暴毙**：
   - 多段 SP 或需要观察后续 DOT / 状态联动时，把 `dummy_invincible` 设为 `1`，防止前三段打死对手后后续击打与 DOT 采样丢失。
5. **条件分支用战中状态注入解耦，别靠运气赌前序触发**：
   - 验证“敌方流血时增伤”“自身低血线触发强化”等逻辑，直接用开局 `hp_ratio` 或战中 `APPLY_BUFF` / `SET_HP` 构造前置条件，单条剧本只测一个明确因果链。
6. **热部署优先，APK 重编殿后**：
   - 在 MuMu 15 上只需首次用 `--no-incremental` 装好 `-DTFTF_AUTOTEST=1` APK。之后修改 `Server/abilities/bots/*.py` 或 `tools/nativehook/skills/bots/skill_*.c` 一律使用：
     ```powershell
     python tools/deploy_autotest_mumu.py --serial 127.0.0.1:7555
     ```
     2~3 秒即完成 `.so`（全新 inode）+ `tftf_offline_payload.bin` 替换；**严禁动辄全量重打 APK**。

---

## 四、靶场实机验收强制规范（2026-11-29 增补固化）

1. **跑过的默认不重跑（增量跳过铁律）**：
   - 在一轮多剧本/多角色靶场验证中，**已经实机验证通过的剧本严禁无故重复跑**；默认给 `tools/run_autotest.py` 传入 `--skip-passed`（基于 `build/autotest_passed_cache.json` 自动校验剧本 JSON + 参战双方 `.py`/`skill_*.c` + `hook.c`/`autotest.c` 指纹，未改动即跳过）。
   - 仅当修改影响了特定剧本对应代码、或仅针对之前失败/新增的剧本，通过 `--skip-passed` 或 `--only <indices>` / 单独列出受影响 `.json` 进行增量复测。
   - 涉及 `hook.c` 公共总线修改时，跑全部 `tools/autotest_scenarios/canary_*.json`（现覆盖 阿尔茜、黑障、电影擎天柱、警车、犀牛、汽车大师、钢锁、幻影、热破、暗天陨 共 10 项高危金丝雀）与离线全库门禁（`python tools/run_ability_gate.py`），不盲目复跑无关已通过剧本。
2. **被动规避必带绿色“规避”飘字（Callout）**：
   - 凡拥有被动“近战规避”、“远程规避”或“全攻击规避”的角色，触发规避时**必须在游戏界面弹出绿色“规避”飘字**（通过 `on_evade_triggered` 挂载 `gp_evade_callout` 或专属无图标规避 Callout），且剧本 `must_apply_buffs` 必查其触发计数。
3. **减益类状态图标配色规范（如“目眩”）**：
   - 凡属于减益（Debuff）类的失准/弱化状态（如“目眩 Daze”），必须统一定义为 `mt="debuff"` 并使用**红色减益图标与配色**（`RED_DEBUFF_TC` / `RED_DEBUFF_GB`），禁止误用紫色控制/其他非减益配色。
4. **SP3“技能完成后/结束时”控制计时起点**：
   - 技能描述为“技能完成后 / 技能结束时施加眩晕”时，必须在 `on_special_state(entered=0)`（SP3 动画完全结束时）才施加控制效果并开始倒计时，严禁在最后一击命中瞬间提前挂晕导致演出期间空耗时长。
5. **实机活 AI 场景编写隔离规范**：
   - 常规机理与多段交互验证默认设 `freeze_ai: 1`，通过精确 `WAIT`/`BLOCK`/`DODGE` 保证确定性时序；严禁在需要“我方重击先命中后再吃对方 S 技反制”等机制的场景中使用未冻结活 AI（防止 AI 后闪拉开或 S 技无敌直接打断重击）。
   - 仅当机制本身依赖 AI 决策（如爵士“混乱”提升 AI 释放 S 技概率）时，才另建独立的 `freeze_ai: 0` 专项剧本。
6. **阶段通过台账登记与正式版发版边界**：
   - 角色经多条靶场剧本全绿验证并获用户确认“OK / 标为阶段通过”后，登记至 [ACCEPTED_BOTS_REGISTRY.md](file:///e:/Agent/TFTF/re_notes/ACCEPTED_BOTS_REGISTRY.md) 标为 `🧪 阶段性自动化通过，待人工验收 *(未锁定)*`；正式 APK 编译使用 `python build_apk.py` 交付真机体验验收，不擅自静默安装到手机或提前锁定 SHA-256。

---

## 五、多批次实机排查沉淀（技能 C 契约与靶场编排铁律，2026-12-01）

以下条目沉淀自 Scout / Tech / Demolition / 电影横炮 共 20 位角色的实机靶场修复实践：

### A. 技能编写与 C 契约陷阱
1. **`s_pX_last_dash_ms` 敌方污染陷阱（自判前冲禁用 `skill_is_dashing` / `skill_get_last_dash_ms`）**：
   - `hook.c` 的 `RegisterHitResult` 在攻击方使用 `atk_level == 2/32` 击中或落空时，会把目标方时间戳 `s_pX_last_dash_ms` 覆写为当前时间（供被攻击者判定“敌方刚冲锋”）。因此 `skill_is_dashing(p)` 与 `skill_get_last_dash_ms(p)` **严禁用于判断“自身是否正在前冲”**。
   - **正解**：判断自身前冲态必须使用 **`skill_is_dash_attacking(p)`**（直接读取 `PlayerController.get_IsDashAttacking`、`StateMachine._state == "Dash"` 与 `g_pX_true_dash_enter_ms`）；若在 `skills/bots/` 新增调用 `skill_is_dash_attacking`，必须同步在 `tools/sim/sim_bridge.c` 补齐同名桥接函数，否则 `tools/sim/build_sim.py`（`sim_skills.dll`）会链接失败。
2. **“被动闪避/规避 Callout”与“主动闪避（后闪/侧闪）”严格隔离**：
   - 当重击/前冲触发被动远程规避并挂载带 `evade_ranged=1.0` 的 `callout` Buff（如 `sideswipe_cin_ranged_evade_callout` `d=0.8s`）时，技能收招后仍有短暂残余 `EvadeRanged` 与约 `200ms` 弹道结算延迟（合计 ~`900ms`）。
   - 若觉醒技仅靠 `now_ms - last_dodge_ms <= 850` 判定主动闪避，且 `autotest` / 玩家在收招期提前尝试后闪触发 `TryDoAction(8)` 时间戳，极易把滞后结算的 `al=8` 远程弹道误计为主动闪避。必须在 `on_attack_ended` 中同时门控：`!(skill_is_dash_attacking(tp) || skill_is_heavy_attacking(tp))`、未挂被动规避 Callout Buff、且距上次被动远程规避满足冷却窗口（`al=8` 建议 `1200ms`）。
3. **Python `tr` 残留触发器抢跑问题（以犀牛 SP1 驱散为例）**：
   - 若某种触发逻辑已迁移到 C 层精控时机（例如 `ctx->is_last_hit` 末击驱散），必须同步把 `Server/abilities/bots/<bot>.py` 对应 `StatMod` 的 `tr` 清空为 `[]` 并刷新 `golden_abilities_snapshot.json`；若保留旧 `tr: ["onSpecial1Hit"]`，客户端会在 SP1 第一击直接按通用触发器抢跑消费 Buff。
4. **“产生最大剩余能量的 X%”递减涌动公式**：
   - 与固定 `X% * max_mana/s` 不同，“产生**最大剩余能量**（Remaining Max Power）的 X%”必须按 `(1.0 - current_mana_ratio)` 或 `(max_mana - current_mana)` 动态计算功率率，接近满气时趋近于 `0`，不可站在敌人身边无脑挂机攒满整管能量（如 G1 大黄蜂觉醒“蜂之勇气”）。

### B. 靶场剧本编排与断言规范
1. **`freeze_enemy_ai: 1` 下闲置 `P1` 仍会慢步前压，慎用无前置拉距的 `DASH`**：
   - 即便设置 `freeze_enemy_ai: 1`，只要 `p1_script` 处于 `WAIT` 或空脚本，游戏原生状态机仍会让 P1 缓慢向 P0 靠近。一旦进入 `in_melee`，`autotest.c` 的 `AT_ACT_DASH` 与 `AT_ACT_RANGED` 会先自动发 `Action 8` (`DODGE`) 拉距；若 P0 已被逼到左墙或 P1 紧追，P0 会在墙角无限循环 `DODGE` 导致后续连招卡死。
   - **解法**：
     - 已贴脸或刚用 `DODGE` 躲完敌方突进后，直接编排 `MEDIUM` / `LIGHT`（`AT_ACT_MEDIUM` 在远距会自动前冲、近距直接出中击，不会卡 `DODGE` 循环）；
     - 需要长时间远距蓄力/格挡测试（如惊破天 `galvatron_test_01`）时，开局让 P0/P1 拉开距离，并让 `p1_script` 在关键时间窗主动 `BLOCK` 钉在右侧原地。
2. **动作关键字严格使用 `"BLOCK"` 而非 `"BLOCK_HOLD"`**：
   - `autotest.c` 的 `parse_action_name` 仅识别 `"BLOCK"`（配合 `"duration_ms"`）或 `"BLOCK_START"` / `"BLOCK_END"`，写入 `"BLOCK_HOLD"` 会导致步骤静默失败。
3. **单剧本连续验证多段必杀（SP1 -> SP2 -> SP3）必配 `SET_MANA`**：
   - 即使开局 `p0.mana = 3.0`，前置 SP1 与 SP2 会把能量耗尽；同场继续测 SP3 前必须显式插入 `{ "action": "SET_MANA", "target": "P0", "mana": 3.0 }`（必要时同步精确校准 `p1.mana`，如 `skywarp_test_02` 设 `0.6` 对齐能量窃取/触发条件）。
4. **改完 `.py` 技能定义与锁仓检查闭环**：
   - 只要修改了 `Server/abilities/bots/*.py` 的 `tr`、`callout_text` 或数值，必须重新运行 `python tools/snapshot_abilities.py --export` 更新 `golden_abilities_snapshot.json`，再跑通 `validate_bot_ability.py --all --strict` 与 `check_accepted_lock.py --check`。

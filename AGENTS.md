# Repository instructions

- Never add files from `media/` to Git. Screenshots and recordings are local-only captures;
  they may include copyrighted game audiovisual content. Keep them ignored and out of commits.

## Git and pull requests

- The canonical repository for all pushes and pull requests is
  `Gummygamer/Transformers-Forged-To-Fight-Offline-Version`.
- Never create, target, or suggest a pull request for the `geamztheangrybirds727` fork.
- Before creating a pull request, verify that the repository remote resolves to the
  `Gummygamer` repository.

## Shell and Python execution guidelines

- The development environment runs on Windows with PowerShell. Never use multi-line inline Python commands (`python -c "..."`). PowerShell misparses multi-line strings, nested quotes, `$`, and regex escapes, triggering `ParameterBindingException`.
- Always write logic into a script file (e.g. in `tools/` or temporary `.py` file) and run `python <script_path>.py` instead.
- **Python Console Encoding Standard (UTF-8 Output Mandatory - 强制控制台 UTF-8 输出)**:
  Windows PowerShell 默认终端编码通常为 GBK/cp936。当 Python 脚本向控制台打印中文字符、Emoji 或 Unicode 符号（如 `✅`, `❌`, `🤖`, `⚡`, `📢` 等）时，极易崩溃触发 `UnicodeEncodeError: 'gbk' codec can't encode character...`。
  因此，**凡是新建、临时编写或运行的 Python 脚本，头部必须一律无条件加入以下标准 UTF-8 重定向样板代码**：
  ```python
  import sys
  if hasattr(sys.stdout, 'reconfigure'):
      sys.stdout.reconfigure(encoding='utf-8')
  if hasattr(sys.stderr, 'reconfigure'):
      sys.stderr.reconfigure(encoding='utf-8')
  ```
  或者执行前附带环境变量：`$env:PYTHONIOENCODING="utf-8"; python <script_path>.py`。
- Prefer explicit PowerShell commands (e.g. `Select-String` or dedicated scripts) over GNU Unix tools like `grep` unless verified available.

## AssetBundle and UnityPy packaging guidelines

- When modifying or re-saving UnityFS AssetBundles using `UnityPy`, never call `env.file.save()` without compression arguments. UnityPy defaults to uncompressed raw output (`packer=None`), which inflates APK package size from 0.9 GB to 1.35+ GB.
- Always explicitly pass `packer="lz4"` or `packer="original"` to `env.file.save()`.

## APK installation tools

- Use `INSTALL-ADB.py` located in the root directory for graphical and automated APK installation via ADB with standard flags (`-r --no-incremental`).

## Moveset and Netflix AssetBundle guidelines

- Never extract or overwrite `moves.assetbundle` from the base Kabam 9.2.0 APK. Chromia (克劳莉娅, 12 moves) and Dead End (封锁, 8 moves) are Netflix exclusives; their moves only exist in `assets_netflix/moves.assetbundle`.
- Any tool generating `assets_redeco/moves.assetbundle` must base on `assets_netflix/moves.assetbundle`, preserve Lifeline's stitched moves (`move_lifeline_special_01` & `02`), and verify that total moves count is >= 945.

## Deprecated SP3 timings configuration (`sp3_timings.json`)

- `Server/sp3_timings.json` 在后续版本中已弃用，新角色合并或日常功能开发无需再为其补充或维护条目（保留既有兼容性即可）。

## Combat and combo quality gates

- Any modification affecting combat input handling, attack chains, or state machines in `tools/nativehook/hook.c` must strictly adhere to the 6 quality gate test cases defined in `re_notes/combat-test-cases.md`.
- **Combat Truth Source Protection (战斗手感与连招真理源保护原则)**:
  `re_notes/combat_truth_source.md` 与 `tools/nativehook/combat_truth_backup.c` 是战斗手感逻辑的**黄金基线/真理源**。严禁在未经用户明确同意与门禁全绿测试前修改或弱化其中的任何规则；若后续开发不慎改坏手感，必须以真理源为标准立即对照还原。
- Never endlessly chase machine code / disassembly in `libil2cpp.so` for combat combo logic; inspect and reason through high-level state, hooks, and variables in `hook.c` directly.
- Verify via logcat that no `[COMBAT_RULE_VIOLATION]` assertions are triggered during combat testing.

## Troubleshooting and investigation guidelines (排查与分析方法规范)

- **Avoid Disassembly and Machine Code Rabbit Holes (严禁陷入反汇编与机器码死循环)**:
  TFTF is heavily data-driven (`JSON` wire payloads + local offline cache). Never endlessly disassemble ARM64 instructions, trace registers, or inspect deep il2cpp internals to debug UI numbers, missing attributes, or level stats. UI display anomalies (e.g. PI, HP, ATK showing 0, missing names) are virtually always caused by data payload mismatches (`(bid, rank, level)` query mismatching the local cache, or missing wire keys).
- **Capstone and Assembly Tracing User-Permission Gate (汇编跟踪与 Capstone 使用事前许可制)**:
  严禁擅自使用 Capstone 或编写逆向脚本大范围深挖机器码反汇编。日常排查与逻辑定位应优先使用 `dump.cs`、高层 logcat 日志、数据流对比和现有 Hook 状态机。如果确实遇到极其特殊、非要使用 Capstone 跟踪汇编不可的情况，**必须停下来向用户说明明确理由并申请许可，只有在获得用户明确同意后方可继续**。
- **Black-Box Data Diff First (对比排查优先)**:
  Always compare the HTTP request/response payloads (especially `/bcg/getBaseHeroData`, `/quests/quest-movedir`, and `/quests/quest-begin`) between working scenarios (e.g. 1.1.1) and failing scenarios (e.g. 1.1.2, 1.1.3). Verify that `(bid, rank, level)` in `/bcg/getBaseHeroData` strictly matches `battleEnemy` in `/quests/quest-movedir`. A mismatch causes the client's cache lookup to fail, resulting in 0 stats.
- **Do Not Analyze Build Scripts for Game Logic Issues (禁止无关工具发散分析)**:

## Anti-cognitive-drift and regression defense protocol (防思维漂移与回归排查铁律)

- **Top-Down Git Diff Rule (因果律优先与第一反应法则)**:
  上一版可用、改动后即崩的 Bug，99.9% 必然且只可能由刚刚修改的代码引入！一旦出现即时回归（如闪退、新逻辑失效），**严禁首先下潜分析 IL2CPP 深层源码与反汇编**！第一行动必须无条件且唯一是执行 `git diff HEAD~1`，显微镜级审查刚刚写进代码库的每一行改动，绝不无端发散到未修改的底层系统。
- **Zero-Phantom-RVA Iron Law (严禁凭空臆测 RVA 与跨指令跳转)**:
  严禁凭记忆或猜测硬编码任何 `g_base + 0xXXXXXX`。写进 NativeHook 的每个地址必须在 `dump.cs` 中严格核对为函数起始地址（函数头）。ARM64 架构下，严禁跳转到函数中间指令（否则将跳过 `stp x29, x30, [sp, -16]!` 导致 CPU 栈指针 `sp` 错位 16 字节，引发非现场内存解引用崩溃）；高阶距离判断（如 `dist >= 3.5f`）优先于底层私有函数调用。
- **Pure-Query Gate for Property Getters (只读属性钩子纯净性门禁)**:
  高频属性查询类 Hook（如 `hook_194: get_Unstoppable`、`get_Health` 等）必须保持纯净只读（Pure Query），严禁在内部调用 `EnterMove`、`ExitMove` 或 `SwitchState` 去修改状态机或动画容器；所有状态变更必须收敛在动作发起、受击与判定事件中。
- **Macro Enclosure Rule (信号保护宏块封闭性)**:
  `PROTECT({ ... })` 宏块内部严禁直接使用 `return` 跳出，否则会跳过宏尾部 `g_prot = 0`，导致全局异常保护标志被永久锁死在 1 并引发后续雪崩。必须统一使用局部变量配合 `break` 在宏块外统一返回。

## Execution and decision-action guidelines (方案确认与即时执行规范)

- **Immediate Execution upon Alignment (方案确认即坚决执行，严禁过度重复探查)**:
  一旦向用户完成了原因排查与走查汇报，并明确提出了具体的修改方案，且获得了用户的同意与执行指令（如用户回复“好的直接改”、“改了编译”、“做吧”等），**必须立即执行对应的代码修改并完成编译验证**。
- **Strictly Ban Redundant Circular Research (严禁在方案已确定后二次发散)**:
  严禁在用户确认方案后，重新发起一轮无意义的代码大面积搜索、重复反汇编或发散性探查。方案既然已经阐明清楚，行动阶段就要做到“指哪打哪、雷厉风行、精准修改”。

## Workflow and deployment discipline (工作规范与交付纪律)

- **Do Not Auto-Install to Device without User Instruction (禁止擅自静默向手机安装)**:
  改好的代码只负责编译并通过本地验证/单测，**严禁自行或私自调用 ADB 往用户手机上安装**。必须等待用户明确要求或由用户自行安装验证。
- **No Premature Commit and Push (未经验收严禁擅自 Commit 和 Push)**:
  未经实机或用户测试验收通过的内容，**严禁自行执行 commit 和 push 到远端仓库**，除非用户有明确的说明和指令。
- **No Frequent Timer Polling on Background Build Tasks (严禁在构建长任务中频繁使用 Timer 轮询)**:
  在执行 `build_apk.py`、大型打包或长耗时后台命令时，严禁使用 `schedule` / `timer` 频繁打断并轮询检查进度。系统会在后台长任务执行完毕后自动触发唤醒与通知，直接静默等待任务返回，并依据该后台 task 的最终执行结果进行下一步即可。


## Ability system two-layer contract & hook.c freeze (能力系统二层收口与总线冻结铁律)

- **Two-Layer Consolidation (极简二层收口边界)**:
  - `Server/abilities/bots/*.py` **仅允许**定义 Buff 外观/数值与单一无条件或极简静态原生触发（白名单见 `Server/abilities/contract_schema.json` 与 `re_notes/ability_engine_contract.md`）。
  - 凡涉及**多段命中限定**（第几击/末击）、**动态状态条件联动**（流血增伤/驱散触发/血线判定）、**计时/充能**，严禁在 Python `trs` 中使用 `isLastHit`、`dmgFlags=`、`index=`、`count=`、`opp.status`、`self.status` 等条件；必须留空 `tr: []` 并收口到 `tools/nativehook/skills/bots/skill_<bot>.c` 主动调用 `skill_apply_buff` 触发。
- **Frozen `hook.c` Event Bus (`hook.c` 事件总线冻结线)**:
  - `tools/nativehook/hook.c` 仅作为纯净底层事件派发总线，**严禁在 `hook.c` 中新增任何特定角色名硬编码特判**。所有角色专属逻辑必须落在 `tools/nativehook/skills/bots/skill_*.c`。
- **Mandatory Quality Gates (能力改动必跑门禁)**:
  - 任何能力代码改动必须通过：`python tools/validate_bot_ability.py --all --strict`、`python tools/snapshot_abilities.py --check`、`python tools/check_accepted_lock.py --check`、以及 `python tools/build_hook.py` 与 `python tools/build_hook.py --autotest`（建议统一使用 `python tools/run_ability_gate.py`）。
- **Incremental Autotest Execution Iron Law (已通过剧本绝对增量跳过铁律)**:
  - 多轮调试与复测中，**已经实机通过的靶场剧本严禁无故重复跑**：执行 `python tools/run_autotest.py --scenarios ... --skip-passed`（仅跑新增、上轮失败或对应角色 `.py` / `skill_*.c` / 剧本 `.json` 有改动的场景）。
  - 即使改动了共享底座 `hook.c` 或全局工厂 `core.py`，实机只跑全套 `canary_*.json`（配合各角色自测），禁止全量暴力复跑 70+ 无关已通过剧本。
- **Evade Dual-Branch Truncation & Callout Iron Law (规避双支截断与绿字“规避”必弹铁律)**:
  - 凡角色在 Python 中声明了 `evade_melee` / `evade_ranged` StatMod，其 C 侧 `on_evade_check` 拦截概率判定时，**必须同时接管命中与未命中双分支**（未掷中分支显式设置 `*out_evade = 0; return 1;`），**严禁未掷中时 `return 0`** 放行落回 `hook_190`/`hook_191` 的默认 `1.0f` 保底或二次掷骰。
  - 凡具备主动/被动概率规避能力的角色，**必须在 `.on_evade_triggered` 中挂载 `gp_evade_callout` (`1.0f`)**（或经审查确认的专属绿字“规避” Callout）。
- **`attack_buff` / `attack_debuff` Explicit C Scaling & Special Melee Iron Law (攻击增减益显式 C 结算与 S 技近战判定铁律)**:
  - 客户端 C# `AttributeDefs` 对 `"t": "attack_buff"` 与 `"t": "attack_debuff"` **仅渲染图标、不会自动缩放攻击伤害**；任何此类修饰器**必须在对应 `skill_<bot>.c` 的 `on_hit_connected` 中读取 `skill_count_buffs` 并显式乘算 `ctx->modified_damage`**。
  - 凡适用于特殊技中的近战攻击的近战增伤，**严禁只判断 `ctx->is_melee`**（`hook.c` 中 SP1~SP3 近战攻击段常为 `is_melee=0, is_ranged=0`），必须统一判断 `!ctx->is_ranged`。
- **Mode-Switch Companion Cleanup Iron Law (多模式切换与伴生增益同清铁律)**:
  - 存在多战术模式切换的角色（如幻影 SP1/SP2/SP3 <-> 能量模式），切出或切回模式必须通过同一清理辅助函数**同时清除紫色模式标记与上一模式的瞬时伴生 K.E.R.S / 射速加成**，仅保留明确的永久叠层增益（如 `mirage_agility_atk_stack`）。
- **Accepted & Locked Bots Protection (已验收代表角色物理锁定铁律)**:
  - `Server/abilities/accepted_bots_lock.json`（台账见 `re_notes/ACCEPTED_BOTS_REGISTRY.md`）记录了所有已通过实机靶场验收的标杆角色及其 `.py`、`skill_*.c`、靶场剧本 `.json` 的 SHA-256 哈希。
  - **严禁未经用户明确同意擅自修改任何 `locked: true` 角色的源码或剧本**。若确经用户授权修改并完成复验，必须执行 `python tools/check_accepted_lock.py --lock <bot_id>` 更新锁定哈希。
- **Callout Text Ground-Truth Discipline (战斗呼出大字 `callout_text` 官方术语铁律)**:
  - 编写或修改 `Server/abilities/bots/*.py` 中的 `callout_text`（对应客户端 `st`/`a`/`ps`）时，**严禁 AI 顺手自编修辞词**（如把燃烧编成“导弹灼烧”“地毯焚烧”“日冕风暴”，把流血编成“撕裂流血”“辐射撕裂”）。
  - 必须优先严格沿用该角色数据库 `basic` 基础能力（`basic_abilities`）或对应技能条目的官方中文 `title_zh` 原词（如“燃烧”、“流血”、“破甲”、“震击”、“眩晕”、“追猎”、“无尽怒火”）；**仅当角色基础能力与技能真理源确无对应词条时**，才允许按最简洁标准词补充。
- **Autotest Scenario Review Table & Approve-Before-Run Discipline (靶场剧本审核表格与先审后跑铁律)**:
  - 在完成角色能力实现并输出实机靶场剧本（`tools/autotest_scenarios/*.json`）时，**严禁未经用户审核擅自直接上机开跑**。必须先把靶场剧本以清晰的 Markdown 审查表呈现给用户，获得明确批准或修改意见后再执行实机测试。
  - **强制 3 列表头格式**（固定以下三列，不得省略或替换）：
    `| 原来的中文技能描述 | 人类易读的测试方式 | 人类易读的预期结果 |`
  - **填写规范**：
    1. **原来的中文技能描述**：逐字引用本地数据库 `Server/tftf_database.db` 中的中文原话（含 `//` 补充说明）；若同一测试场景合并覆盖多条技能，将该场景测到的全部技能原文分点完整写在同一格内。
    2. **人类易读的测试方式**：用通俗流程写出场景文件名、对局初始条件（双方角色/血量/能量/初始Buff）与按时间线排列的测试动作（可包含必要变量名或动作参数，但须让策划/用户一眼看懂如何操作）。
    3. **人类易读的预期结果**：用清晰人话描述画面效果（呼出大字、Buff/Debuff 图标、能量条小锁 UI 渲染）、精确数值/概率表现与核心日志/断言验收标准，禁止堆砌未经翻译的底层内部变量名让用户猜测。


## Cross-repository boundary isolation protocol (跨仓库边界物理隔离铁律)

- **Zero-Cross-Directory Contamination (严禁跨仓库跨目录文件写入与同步)**:
  `TFTF` 与 `TFTF-blender` 是两个职责与生命周期完全独立的工程仓库。
  所有工具脚本严禁跨目录直接写入或自动同步到外部兄弟仓库中。每个工作区的修改必须 100% 收敛在各自的根目录内。跨仓库资源合并必须由用户明确指示后方可受控进行。

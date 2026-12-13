# Server 架构解析、Legible 性能瓶颈与替代演进方案

> 本文档面向 `kmcfe` 分支正向重构开发，记录上游离线后端 `legible-lang` 的设计来由、实机卡死底层根因、短期兼容性开发铁律，以及中长期彻底去 Legible 化的架构路径。

---

## 1. 为什么上游要自造 Legible，而不用 Python / Lua？

从 `build/legible-lang/README.md` 与 `build/legible-lang/CLAUDE.md` 可确认以下事实：

1. **作者的 LLM 导向语言实验**：`legible-lang`（`github.com/darabat/legible`）是原作者 Darabat 用 Rust 编写的实验性语言，设计目标是“让大模型更容易读写和审查”：
   - 强制每条函数声明 `intent:` 英文意图说明，并做关键词匹配告警；
   - `complexity.rs` 对单函数强制征收“理解预算（Comprehension Budget）”上限（Halstead 体积 `<= 1000 bits`、McCabe 圈复杂度、分支数与活跃变量数），直接限制单函数内的 `if-else` 数量；
   - 不允许未受控的全局可变状态与隐式副作用。
2. **跨端单库静态打包诉求（尤其 iOS）**：
   - 项目最早在 PC 侧曾有 Python 脚本原型，但将完整 Python 解释器打进 Android APK 和 iOS IPA 体积庞大且受平台沙盒限制（**iOS 禁止动态派生子进程**，参见 `mono310/launcher/shell/Tftf/TftfServer.cs`，必须以静态库 `liblegible_ios.a` 链接进 App 内部线程运行）。
   - Darabat 顺手把自己的单个 Rust Crate（内含 `tiny_http`）交叉编译成了 Win64 `legible.exe`、Android `liblegible.so` 和 iOS `liblegible_ios.a`，借此统一三端。

---

## 2. 为什么区区几十 KB JSON 就会卡死登录与基地 GUI？

实机在 MuMu 模拟器上的故障（登录耗时数十秒、进入基地彻底卡死）暴露出 **`legible` 作为游戏内嵌后端的四重结构性短板**：

1. **无 JIT、无字节码的纯 AST 树遍历解释器**：`evaluator.rs` 沿用 `Rc<RefCell<>>` 作用域链逐节点解释执行 AST，密集计算与循环吞吐比原生 C# 或 LuaJIT 慢 1~2 个数量级。
2. **脚本手写逐字符 JSON 解析器与线性查找**：虽然 Rust 宿主带了 `serde_json`，但为了保证字段顺序，`Server/jsonout.lbl` 用 Legible 脚本本身实现了一套逐字符递归下降解析器（`parse_json` -> `parse_value`），且对象取值 `obj_has` / `obj_get` 均通过数组线性遍历实现（$O(N)$）。
3. **无模块级内存缓存，叠加 Android FUSE 慢 I/O**：Legible 模块之间不具备常驻内存缓存表；若热路径函数（如旧版 `is_imported_story`）每次被调用都重读磁盘并解析一份 `38 KB` 的 `custom_stories.json`，单次请求反复执行 ~30 次后在 PC 上耗 `1.45s`，在 Android `/sdcard/Android/data/...` FUSE 文件系统与模拟器指令转译下直接恶化到 **`41.86~42.0 秒`**（实测 `server.log`）。
4. **单线程同步阻塞监听引发雪崩**：`fakeserver.lbl` 底层依赖同步阻塞的 `tiny_http`。客户端默认 HTTP 读超时为 `25 秒`，`GET /quests/quest-active` 卡到 25 秒超时后立刻触发 `retry=1/2/3/4...`，把单线程服务队列永久占满，连带饿死基地接口 `/tftf/raid/fields`、`/tftf/alliance/sync`、`/tftf/ave/sync`，最终表现为 **整个主界面僵死**。

---

## 3. 是不是绕不过 Legible？两阶段演进路线

**答案：完全可以绕过，甚至可以彻底替换。**

游戏代码库中其实已经存在现成的多线程原生 HTTP 服务范例——`mono310/launcher/shell/Tftf/TftfStaticServer.cs` 直接使用 C# `TcpListener` + `ThreadPool` 在进程内监听 `127.0.0.1:8090` 并发放 ODR 资源（Android / Windows / iOS 全端原生可用）。因此我们完全拥有自主替换能力，只需按**上游合并成本**把握切换时机：

### 阶段一（当前推荐）：短期“薄壳兼容法”
> **适用前提**：仍需关注或选择性借鉴上游 `Gummygamer` 仓库对 `Server/*.lbl` 的修复（如 Raid / Alliance / P2P 同步逻辑），避免过早大改 `.lbl` 带来人工合并冲突。

- **定位**：把 `Server/*.lbl` 严格降级为**极薄的 HTTP 路由与小切片组装壳**。
- **核心做法**：
  1. **重计算与校验全外移到离线 Python（`tools/*.py`）**：如 `tools/import_story.py` 在构建期完成连通性校验、对话表整理、分幕槽位分配与地形/布景预生成，直接吐出运行时最简 JSON；
  2. **游戏战斗与技能全外移到客户端 C#（`Tftf.Skills`）**：不依赖 `.lbl` 复杂规则下发，也不受制于 `legible` 圈复杂度限制；
  3. **索引与数据按需拆片 + 内置快路径**：热路径严禁读大表（详见证第 4 节规矩）。
- **收益**：实测优化后，PC 端 `is_imported_story("1.1.1")` 从 `61ms -> 0ms`、`build_quest_begin("2.5.1")` 从 `2244ms -> 69ms`、`quest-progression` 从 `1163ms -> 10ms`、`ave.progression+active` 从 `1249ms -> 128ms`。

### 阶段二（中长期彻底方案）：C# 进程内 `TcpListener` 取代 `legible`
> **触发时机**：当核心玩法、剧情、技能与联机架构已在 `kmcfe` 独立定型，不再需要频繁合入上游 `Server/*.lbl` 时。

- **方案**：参照 `TftfStaticServer.cs` 在 `mono310/launcher/shell/Tftf/` 新建 C# 进程内 HTTP 服务接管 `127.0.0.1:8080`，并在 `TftfServer.cs` 中移除对 `legible.exe` / `liblegible.so` / `liblegible_ios.a` 的拉起。
- **优势**：
  - 启动时将所有配置加载进 C# 字典（$O(1)$ 内存常驻），单次请求响应 **< 1 ms**；
  - `ThreadPool` 多线程并发处理请求，不再因为单个长请求锁死全服；
  - 彻底摆脱 Rust 树解释器、手写 JSON 解析器、复杂度门禁报错以及子进程僵尸残留问题；
  - 如未来需免重编热更新活动/剧情脚本，只需加载外部数据 JSON（或极轻量嵌入式 Lua，如 MoonSharp）即可。

---

## 4. 短期兼容性开发规矩（`Server/*.lbl` 编写与修改红线）

在阶段一期间，凡涉及 `Server/*.lbl` 与 `Server/data/*.json` 的任何开发，必须严格遵守以下五条规则（同步写入仓库根目录 `AGENTS.md`）：

1. **薄壳边界铁律（No Heavy Logic in `.lbl`）**
   - 严禁在 `.lbl` 中编写数据验证、大表遍历、图搜索、批处理生成或复杂状态机（特别是多分支技能与数值计算）。
   - 离线预处理统一写到 `tools/*.py`（如 `tools/import_story.py`）；客户端实时逻辑统一写到 `mono310/launcher/shell/Tftf/` C# 模块。
2. **严禁热路径解析大单体 JSON（Split Index + Per-Entity Files）**
   - 任何被 `quest-active`、`getUserData`、`quest-progression`、`quest-movedir`、`quest-begin` 等高频接口调用的路径，**禁止**整份读取超过 ~5 KB 的汇总 JSON（如旧版 38KB `custom_stories.json`）。
   - 必须拆分为**超轻量总索引**（如 `custom_stories_index.json` < 1 KB）+ **按实体独立切片**（如 `stories_compiled/<qid>.{meta,board,dialogue}.json`）。
3. **内置数据零 I/O 快路径（In-Memory Fast Path First）**
   - 在任何扩展表查询入口（如 `is_imported_story(qid)`），必须**最优先用纯内存字符串判断内置 ID**（`is_builtin_quest(qid)`，覆盖 `1.1.1`、`1.1.2`、`2.1.1`~`2.4.1` 等），命中即返回 `false`，做到 **0 次系统调用、0 次文件读取、0 次 JSON 解析**。
   - 仅当未命中内置列表时，先用 `file_exists()` 判断切片是否存在，再按需读取最小粒度的切片文件。
4. **单请求单加载原则（Load Once Per Request）**
   - 同一次请求响应内严禁多次调用 `load_state()`、`load_custom_stories_index()` 或 `build_quest_summary()`。必须在上层函数加载一次后通过参数向下传递（例如 `quest_progression_response` 复用 `state`、`build_active_quest_at` 复用 `summary`），避免乘法级耗时放大。
5. **合规门禁与耗时基线（Mandatory Verification Before Packaging）**
   - 修改 `.lbl` 后必须通过 `legible.exe check <file>.lbl`（注意：`intent:` 描述禁止包含英文半角撇号 `'`，单函数需保持短小避免触犯 Halstead/圈复杂度上限）、`legible.exe run test_ave.lbl`（23/23 全绿）以及 `legible.exe run test_fakeserver.lbl` 对应核心用例；
   - 任何改动打包进 `tftf_server.zip` 前，PC 端单次核心请求耗时不得退化（`quest-progression` 应 `< 50ms`，`ave.progression+active` 应 `< 250ms`），并同步递增 `UnityPlayerActivity.java` 的 `EXPECTED_SERVER_REV`。

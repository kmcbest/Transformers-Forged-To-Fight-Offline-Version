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

## 5. 编译机落地验收门禁

代码修改完成后，在具备完整工具链的编译机上按顺序通过以下检查：

1. **Legible 静态与单测门禁**：
   - `legible.exe check`
   - `legible.exe run Server/test_ave.lbl`
   - `legible.exe run Server/test_fakeserver.lbl`
   - 新增针对 `TFTF_EDITION=museum` 与 `TFTF_EDITION=progression` 的回归用例（核对实验角色隔离、满配视图、默认无环境变量回落到 `progression`）。
2. **C# 技能与补丁门禁**：
   - `python tools/check_csharp_skills.py`（全绿无退化）。
3. **真机装包回归清单**：
   - 覆盖升级安装老档手机：原有成长存档无损迁移到 `prog_main`；
   - 切换进入纪念版：全角色满配可玩、实验角色可见、无联网 PVP 入口；
   - 新建成长小号 B 并抽卡/打完 1.1.1：切回小号 A 验证进度、金币、矿石与英雄池 **100% 互不串档**。

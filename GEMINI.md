# TFTF-upstream 正向工程底座规范 (GEMINI.md)

本文件为 `E:\Agent\TFTF-upstream`（基于 3.1.0 源码重编 + 9.2.0 资产/Shader 的正向工程仓库）的常驻开发规范。所有新会话启动后直接遵循本规范，避免重复踩坑。

---

## 1. 引擎、工具链与核心环境

- **Unity 版本**：`2020.3.31f1`（本机路径：`E:\Agent\TFTF-blender\toolchain\Unity_2020.3.31f1\Editor\Unity.exe`）
  - Android ARM64：IL2CPP（`TFTF_SHELL=1`、`TFTF_ANDROID_ABI=arm64-v8a`）
  - Windows x64：Mono（仅用于快编验证玩法/UI，画质以 Android ARM64 为准）
- **反编译工具基线**：必须使用 `ilspycmd 9.1.0.7988`（严禁升级 11.x，否则 `compat310.py` 的 43 处 `G3` 协程闭包修复全部失配）。
- **NVMe 工程缓存**：`build/mono310/ShellProject` 已目录联接至 `C:\tftf_nvme_cache\ShellProject`。修改 `ShellProject` 源码时直接编辑 `C:\tftf_nvme_cache\ShellProject\Assets\...`。
- **最终产物与包名**：
  - 固定输出：`build/tftf-revival-1.0-standalone-arm64.apk`
  - Android 包名：`com.tftf.revival`（与原版 `com.kabam.bigrobot` 及逆向版完全并存）
- **端口隔离规范（严禁改回 8080/8090）**：
  - 游戏本地服务端端口：**`18080`**（`TftfServer.Port = 18080`）
  - ODR 静态资源端口：**`18090`**（`TftfStaticServer.Port = 18090`）
  - 目的：与逆向工程版（`8080` / `8090`）彻底隔离，支持双版本同时启动。`EB/Version.cs` 与服务端会自动把旧资产中烘焙的 `:8080` / `:8090` 重定向到 `18080` / `18090`。

---

## 2. 目录结构与代码分层规范

| 目录 / 文件 | 职责与编辑铁律 |
| :--- | :--- |
| `mono310/launcher/shell/Tftf/` | **自研 C# 核心模块**。按 Unity 编译顺序分两层：<br>• 进 `Assets/Plugins/Assembly-CSharp-firstpass/Tftf/`：服务端启动（`TftfServer.cs`）、静态服（`TftfStaticServer.cs`）、覆盖层（`TftfMuseumOverlay.cs`）、技能底座（`Skills/`）。**不可引用 `Assembly-CSharp` 中的类**。<br>• 进 `Assets/Scripts/Assembly-CSharp/`：依赖 `HeroData`/`HeroPortrait`/`BCGManager` 等游戏类的辅助模块（如 `TftfRosterHelper.cs`）。 |
| `mono310/scripts/compat310.py` | **3.1.0 反编译源码补丁真理源**。凡修改反编译出的 C# 文件（`HeroesScreen.cs`、`HeroPortrait.cs`、`EB/Version.cs` 等），必须同时写入 `ShellProject` 和 `compat310.py`，保证重建工程可 100% 复现。 |
| `server_go/` | **离线游戏服务端（纯 Go 独立二进制，已完全替代 Legible）**。监听 `18080`，启动时自动从 `Server/data/` 与 `Server/responses/` 加载数据，并实时将 `stat_modifiers.json` / `stat_mod_appears.json` 覆盖进 `getLoginData`；存档落在设备 `tftf/profiles/<profile_id>/` 下的 `.fakeserver-*` 文件。 |
| `Server/` | **服务端静态数据与预烘焙剧情**（`Server/data/`、`Server/responses/`、`Server/data/stories_compiled/`）。Legible 已退出运行时，仅保留作离线参考或 `bake_legacy_stories.py` 烘焙数据源。 |
| `tools/standalone/java/` | **Android 原生双模式启动器**（`CyberLauncherView.java` + `UnityPlayerActivity.java` + `TftfProcess.java`）。<br>• `TftfProcess.java` 自动识别宿主架构：MuMu 等 x86_64 模拟器拉起原生 `libtftf_server_x64.so`，ARM64 真机拉起 `libtftf_server.so`，均带 `GODEBUG=asyncpreemptoff=1`。<br>• `syncServerRev()` 已改为按 APK `lastUpdateTime + versionCode` 自动刷新 `Server/`（不再需要手动递增 `EXPECTED_SERVER_REV`）；仅当改动 `tftf_payload/` 内嵌大资源（如 `resources.bundle`、`museum_overlay/`）时需递增 `EXPECTED_REV`。 |
| `tools/build_standalone_1_0.py` | **最终 APK 打包签名脚本**。自动嵌入 `build/go_server/` 下的 Go 双架构二进制、从最新 `Server/` 生成 `assets/tftf_server.zip`、只读嵌入 `museum_overlay/`（含 `chicago_merged` 与 `hongkong_merged`）。**纯改 Go 服务端、静态数据或 Java 启动器无需重编 Unity（~25 秒出包）**。 |

---

## 3. 黄金编译与打包命令（避坑要点）

### 3.1 Unity ARM64 IL2CPP 静默编译（约 2 分钟）
**踩坑警告**：
- Windows PowerShell 下严禁直接 `& Unity.exe`（GUI 子系统会立刻脱壳返回），必须用 `Start-Process -Wait -PassThru`。
- 必须带 **`-batchmode -nographics -quit -disable-assembly-updater`**（不带 `-batchmode` 会弹出 `API Update Required` 并在 `NewScene` 触发 `LightmapSettings is NULL` 崩溃）。

```powershell
$env:TFTF_SHELL = "1"
$env:TFTF_ANDROID_ABI = "arm64-v8a"
$env:TFTF_310_OUTPUT = "C:\tftf_nvme_cache\ShellProject\tftf-launcher-arm64-unity.apk"
$log = "C:\tftf_nvme_cache\ShellProject\unity-android-build.log"
$u = Start-Process -FilePath "E:\Agent\TFTF-blender\toolchain\Unity_2020.3.31f1\Editor\Unity.exe" -WorkingDirectory "C:\" -Wait -PassThru -ArgumentList @(
    "-batchmode", "-nographics", "-quit", "-disable-assembly-updater",
    "-projectPath", "`"C:\tftf_nvme_cache\ShellProject`"",
    "-buildTarget", "Android",
    "-executeMethod", "Recompile310Build.BuildAndroid",
    "-logFile", "`"$log`"")
```

### 3.2 打包签名最终 Standalone APK（约 20 秒）
```powershell
$env:PYTHONIOENCODING = "utf-8"
python tools/build_standalone_1_0.py
```

### 3.3 Go 服务端三端交叉编译与独立验收（纯改服务端必跑）
```powershell
$env:PYTHONIOENCODING = "utf-8"
python tools/build_go_server.py --test
python tools/test_stage4_standalone.py
```
产出：`build/go_server/win-amd64/tftf_server.exe`、`android-arm64/libtftf_server.so`、`android-x64/libtftf_server_x64.so`（均 `CGO_ENABLED=0` 静态二进制）。

---

## 4. 关键架构踩坑速查

1. **`ShellProject` 双向同步铁律**：`C:\tftf_nvme_cache\ShellProject\Assets\...` 是独立拷贝（非符号链接）。修改 `mono310/launcher/shell/` 或 `mono310/unity/shaders/` 后，**必须同步拷贝到 `ShellProject` 对应目录**再编 Unity；`Hidden/EB/Blur` 等内置着色器在 `ShellProject` 中的资源路径遵循 `Assets/Resources/Shader310/<非字母数字转下划线>.shader`（如 `Hidden_EB_Blur.shader`）。
2. **客户端蓝图 `EntityType` 为 `"bot"` 而非 `"hero"`**：判断角色蓝图一律调用 `bp.IsHero()`，不要硬编码 `"hero"`。
3. **纪念版 vs 成长版英雄 ID 边界**：纪念版 `GET__bcg_getLoginData_museum.json` 仅定义无星级后缀的裸英雄 ID（如 `sharkticon_gs_warrior`），而烘焙棋盘带 `_1s`~`_5s` 后缀。Go 服务端在 `quests.go` 启动时通过 `normalizeMuseumBoard` 统一剥离后缀，避免纪念版棋盘敌人变 `?`（8888 占位）或战前对手空白。
4. **战斗场景资产与临时屏蔽机制**：原 `OdrWadBuilder.cs` 漏打了 `chicago` / `hongkong` / `rust`，导致客户端找不到 `*_merged` 时自动回退默认图 `karnak`。现已将 `chicago_merged` 与 `hongkong_merged` 纳入 `museum_overlay/`，并在 `server_go/internal/gamedata/raid.go` 通过 `SanitizeArenaMap` 统一把尚未调好 Shader 的 `karnak` / `mine` 重映射到 `chicago` / `hongkong` / `rust`。
5. **UI 背景磨砂模糊与下雪特效**：
   - `Hidden/EB/Blur` 不可被 `gen_shaders.py` 占位成透传，且 `EBUIScreenCapture.cs` 需无条件执行 4-pass `GaussianTap9`（不可因 `VerticalPixels <= 0f` 跳过，否则库存等页面背景无模糊）。
   - `TftfBaseSnowFx.cs` 位于 `TftfMain`，通过 `GameboardManager.Instance.IsActiveBoardEnabled()` 与 `GetActiveBoardCamera()` 同时覆盖基地与任务地图，进战斗自动关闭。
6. **`UITextureRef` 走 `TexturePoolManager` 而非 `Resources.Load`**：新增内嵌 UI 图标放到 `ShellProject/Assets/Resources/redeemers/` 后，由 `TexturePoolManager.ProcessNextTexture` 里的内置 `Resources.Load<Texture2D>` 优先分支加载（自动归一化 `_HD`/`_SD`/`_LRG`/`_SML` 和双 `redeemers/`）。
7. **道具栏与货币显示**：
   - `ResourceRedeemerMapping._resourceDisplayWhitelist` 控制奖励弹窗白名单（已加入 `"generic_bot_chip"`）。
   - `InventoryDataProviderDefault` 仅展示 `GameStoreManager` 的 `consumable` 分类且 `InventoryManager.GetCount(name) > 0` 的条目，图标键为 `"i"`。
8. **双版本模式隔离**：
   - 纪念版（`museum`）与成长版（`progression`）通过环境变量 `TFTF_EDITION` 与独立存档目录 `tftf/profiles/<id>/` 隔离；所有测试外挂/Hack 仅限纪念版，严禁污染成长版。
9. **跨仓库与交付纪律**：
   - 严禁跨目录修改 `E:\Agent\TFTF` 或 `E:\Agent\TFTF-blender`（仅允许只读读取已约定素材）。
   - 严禁未经用户指令擅自 ADB 安装到手机，严禁未经用户验收擅自 `git commit` / `git push`。
   - 后台编译长任务严禁频繁定时轮询，静默等待任务结束通知即可。
10. **靶场剧本编写与战斗表现避坑规范**：
   - 详见 `docs/SOLUS_AND_AUTOTEST_LESSONS.md`（涵盖：场景防混搭、极限闪避 `OnDodgeEnter`+`OnOpponentAttackStart` 双序对齐、60fps GUI vs 200fps 无头连招甜区、`FilterDamage` 归零屏蔽假红/白字、抗性减伤防 JSON+C# 双重叠乘、以及 `UnityPy` `_m_target_platform` 校验）。
11. **六大职业官方标准中文译名（严禁写错）**：
   - **`Scout` (`scou`) → 侦查**（严禁写成“侦察”）
   - **`Warrior` (`warr`) → 战士**（严禁写成“勇士”）
   - **`Brawler` (`braw`) → 斗士**（严禁写成“格斗”）
   - **`Tactician` (`tact`) → 战术**
   - **`Demolitions` (`demo`) → 爆破**
   - **`Tech` (`tech`) → 科技**
12. **特殊攻击一句话风味描述独立字段规范**：
   - 特殊攻击（`sp1`/`sp2`/`sp3`）弹窗招式名下方的一句话风味描述**独立存放在数据库 `characters` 表的 `sp1_desc_zh` / `sp1_desc_en`、`sp2_desc_zh` / `sp2_desc_en`、`sp3_desc_zh` / `sp3_desc_en` 字段**（以及 `character_data/*.json` 的 `special_attacks.sp{1,2,3}.flavor_{zh,en}`），与 `character_abilities` 下的具体效果条目完全解耦。
   - 严禁再把风味描述用 `[[...]]` 塞进第 1 条效果里，也严禁把概率/持续时间等参数行写进 `sp{1,2,3}_desc_{zh,en}`。

---

## 5. 功能开发端到端闭环验证规范（交付前自验铁律）

任何新功能或改动在交给用户实机验收前，**必须完成对应维度的闭环自验**，严禁把低级协议缺字段、倒计时过期、语言键名错配、空态卡死等问题留给用户实机肉测（尤其涉及长倒计时/跨界面流程的功能）：

| 功能类型 | 必做闭环验证手段 | 常见漏网坑（必须显式断言） |
| :--- | :--- | :--- |
| **Go 服务端 + 客户端协议类**<br>（外派任务、商店、水晶、剧情、突袭、精通） | 1. **字段级契约单测（Go `*_test.go`）**：对照客户端反编译 C# 解析代码（`Dot.UInteger`/`Dot.Loc`/`IsValid`）逐字段断言，不能只测 `error == nil`。<br>2. **时间快进 / 终态直测（Time-Skip / Exit-State）**：凡含倒计时/冷却（如 5 分钟~2 小时外派、基地产金、免费水晶、Buff 到期），严禁让用户实机干等；必须在单测中回拨时间戳（如 `ts = now - 10`）或注入测试时钟，跑完 `未开始 -> 进行中 -> 到期可领 -> 领奖结算 -> 过期边界 -> 取消回滚` 全状态闭环。<br>3. **登录包 + 热刷新一致性**：同时校验 `/account/data` 初始包与 `/autorefresh/*`、`grouprefresh` 刷新包结构一致。<br>4. 必跑 `python tools/build_go_server.py --test` 与 `python tools/test_stage4_standalone.py`。 | • `expiry: 0` 导致倒计时一结束即判“已过期”<br>• `missionsconfig` 漏了 `configsHash`/`configs` 外壳或未同步覆盖 `/account/data`<br>• `setIdMap` 缺键导致 `DID NOT FIND SET ID`<br>• `upcoming` 为空导致客户端 `IsValid == false` |
| **多语言 / 静态数据 / 图标资源类**<br>（汉化、译名、剧情、遗迹、商店图标） | 1. **先查客户端真实读取路径再改数据**：例如 `Dot.Loc` 优先查 `*_loc["zh-CN"]`（而非 `zh-Hans` 或裸 `name`），`UITextureRef` 走 `TexturePoolManager`。<br>2. **全量扫描断言**：改完后用脚本或搜索验证客户端真正读取的目标字段 100% 命中，无残留英文/错别字。 | • 只改了 `name` 没改 `name_loc["zh-CN"]`<br>• `Scout` 写成“侦察”或 `Optimus Primal` 写成“擎天圣” |
| **客户端 UI / 状态机类**<br>（页签切换、弹窗、遮罩锁） | 1. **边界态走查**：必测空列表、最后一个条目消耗归零后重进界面、空页签与非空页签来回切换。<br>2. **输入锁成对审计**：核对 `BusyBlockerManager.AddBlocker` 必须在所有可能同步回调 `RemoveBlocker` 的路径之前调用，防止永久卡死。 | • `HideTab` 在 `Init` 内触发 `OnTabClicked`<br>• `AddBlocker` 写在同步 `action.SafeInvoke()` 之后导致锁泄漏 |
| **战斗技能 / 3D 动作 / 特效类** | 1. **无头单测**：必跑 C# 无头技能单测（`tools/test_skills_csharp.cs`）。<br>2. **靶场自动验证**：按 `docs/SOLUS_AND_AUTOTEST_LESSONS.md` 编写剧本跑自动测试。<br>3. **零报错日志门禁**：实机/模拟器拉取 logcat 确认无 `Exception`、`NullReferenceException`、`DID NOT FIND`。 | • 60fps 与 200fps 时序差异、特效朝向错位、抗性双重叠乘 |


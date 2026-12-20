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
| `Server/` | **离线游戏服务端（当前为 Legible，正迁移至 Go）**。数据文件在 `Server/data/` 与 `Server/responses/`；存档落在设备 `tftf/profiles/<profile_id>/` 下的 `.fakeserver-*` 文件。 |
| `tools/standalone/java/` | **Android 原生双模式启动器**（`CyberLauncherView.java` + `UnityPlayerActivity.java`）。改动服务端脚本/数据时必须递增 `EXPECTED_SERVER_REV`，触发设备覆盖安装时自动刷新 `Server/` 且保留存档。 |
| `tools/build_standalone_1_0.py` | **最终 APK 打包签名脚本**。已集成 `build_fresh_server_zip()`，每次运行自动从最新 `Server/`（含根目录 `.lbl`/`.json`、`data/`、`responses/`、`fixtures/`，排除 `test_*` 与 `logs/`）生成 `assets/tftf_server.zip`，**纯改服务端或 Java 启动器无需重编 Unity（~20 秒出包）**。 |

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

### 3.3 服务端语法检查（Legible 彻底退役前必跑）
```powershell
& "E:\Agent\TFTF-upstream\build\mono310\ShellProject\win\legible.exe" check Server/run_local.lbl
```

---

## 4. 关键架构踩坑速查

1. **客户端蓝图 `EntityType` 为 `"bot"` 而非 `"hero"`**：判断角色蓝图一律调用 `bp.IsHero()`，不要硬编码 `"hero"`。
2. **`UITextureRef` 走 `TexturePoolManager` 而非 `Resources.Load`**：新增内嵌 UI 图标放到 `ShellProject/Assets/Resources/redeemers/` 后，由 `TexturePoolManager.ProcessNextTexture` 里的内置 `Resources.Load<Texture2D>` 优先分支加载（自动归一化 `_HD`/`_SD`/`_LRG`/`_SML` 和双 `redeemers/`）。
3. **道具栏与货币显示**：
   - `ResourceRedeemerMapping._resourceDisplayWhitelist` 控制奖励弹窗白名单（已加入 `"generic_bot_chip"`）。
   - `InventoryDataProviderDefault` 仅展示 `GameStoreManager` 的 `consumable` 分类且 `InventoryManager.GetCount(name) > 0` 的条目，图标键为 `"i"`。
4. **双版本模式隔离**：
   - 纪念版（`museum`）与成长版（`progression`）通过环境变量 `TFTF_EDITION` 与独立存档目录 `tftf/profiles/<id>/` 隔离；所有测试外挂/Hack 仅限纪念版，严禁污染成长版。
5. **跨仓库与交付纪律**：
   - 严禁跨目录修改 `E:\Agent\TFTF` 或 `E:\Agent\TFTF-blender`（仅允许只读读取已约定素材）。
   - 严禁未经用户指令擅自 ADB 安装到手机，严禁未经用户验收擅自 `git commit` / `git push`。
   - 后台编译长任务严禁频繁定时轮询，静默等待任务结束通知即可。

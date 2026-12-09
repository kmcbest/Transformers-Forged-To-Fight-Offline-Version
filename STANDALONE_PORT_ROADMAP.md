# TFTF 正向工程单体打包与跨平台移植路线图

本文档记录基于 Darabat 正向工程（Launcher 1.0 / Unity 2020.3.31f1 / Legible 本地服务端）打造**开箱即用单体完整包**的已验证方案、后续完整源码编译工具链清单、逆向版 70 角色技能迁移思路，以及未来 **iOS 原生 IPA（Sideload）** 的编译路线。

---

## 一、已完成成果：Android 单体完整 APK 封装管线（实机已跑通）

原生 Launcher 1.0 出于版权免责，要求玩家在手机上自行准备 3.1.0 APK（~99 MB）+ 9.2.0 APK（~800 MB）+ Netflix 3.0.1 XAPK（~640 MB），总计 ~1.54 GB 常驻且引导繁琐。

现已打通 **PC 端离线三包转换 + APK 内置封装 + 首次启动自动释放** 完整管线，实机安装启动、水晶抽卡（解锁 Chromia）、角色升级战力增长均已验证通过。

### 1.1 核心文件
- 离线三包转换器（C#，复刻 `TftfInstaller` 全部步骤并修正跨平台 SHA1 路径分隔符）：
  `tools/standalone/OfflineConvert.cs`
- 首次启动自动释放入口（Java，带深色进度条、防 ANR 后台线程、原子写入 `ready.txt`）：
  `tools/standalone/java/com/unity3d/player/UnityPlayerActivity.java`
- 一键编译 DEX、无损改包名、封装、对齐、签名与校验脚本：
  `tools/build_standalone_1_0.py`

### 1.2 关键技术要点
1. **离线三包精简（1.54 GB → 679.49 MB，耗时 ~19 秒）**：
   - 使用本机 `.NET Framework csc.exe` 编译 `mono310/launcher/shell/Tftf/Convert/*.cs`、`Odr/*.cs` 与 `OfflineConvert.cs`。
   - 产出 `tftf/`（144.82 MB，含 `resources.bundle`、`base/`、`moves92.bundle`、`moves301.bundle`、`lang92/`、`odr/`）与 `asset_cache/odr/EAC011835656A43F907C26C42789C06A0C8B7EB8.wad`（534.68 MB，含 9.2.0 全量与降级后的 Netflix 3.0.1 角色）。
   - 注意跨平台路径分隔符坑：Android 端 `Path.Combine("/odr/wad/toc.zip", "toc.wad")` 使用正斜杠 `/`，必须按 `"/odr/wad/toc.zip/toc.wad"` 计算 SHA-1 命名 `.wad` 文件。
2. **零 Unity 重编自动释放层**：
   - 将增强版 `com.unity3d.player.UnityPlayerActivity` 用 `javac --release 8` + `d8 --min-api 21` 编为新的 `classes.dex`（~13 KB），原 `classes.dex` 顺延为 `classes2.dex`。
   - 首次启动检测到 `Android/data/<pkg>/files/tftf/ready.txt != "7"` 或 `.wad` 缺失时，在构筑 `UnityPlayer` 之前显示原生进度条，直接通过 `ZipFile(sourceDir)` 高速释放 `assets/tftf_payload/`（`.wad`/`.bundle` 以 `ZIP_STORED` 零压缩存储），释放完写入 `ready.txt` 后无缝拉起 `UnityPlayer`。
3. **独立包名并存（`com.tftf.revival`）**：
   - 同步无损修改 `AndroidManifest.xml`（二进制 AXML 字符串池重算偏移与 chunk 大小）及 `resources.arsc`（定长 256 字节 UTF-16LE `ResTable_package.name` 原地替换），避免 `UnityPlayer.GetGlViewContentDescription` 查找资源 ID 返回 `0x0` 闪退。
   - 最终成品 `build/tftf-revival-1.0-standalone-arm64.apk` 仅 **702.34 MB**，与原版 `com.kabam.bigrobot` 及官方 Launcher `unicronslair.bigrobot` 完全并存。

### 1.3 复现步骤
```powershell
# 1. 提取底包中的 trees.bin 并编译运行离线三包转换器（约 19 秒）
& "C:\Windows\Microsoft.NET\Framework64\v4.0.30319\csc.exe" /nologo /optimize+ `
  /out:build\standalone_work\OfflineConvert.exe `
  /r:System.IO.Compression.dll /r:System.IO.Compression.FileSystem.dll `
  mono310\launcher\shell\Tftf\Convert\*.cs mono310\launcher\shell\Tftf\Odr\*.cs `
  tools\standalone\OfflineConvert.cs

.\build\standalone_work\OfflineConvert.exe build\standalone_work\output `
  "<3.1.0.apk>" "<9.2.0.apk>" "<netflix-3.0.1.xapk>" build\standalone_work\trees.bin

# 2. 编译 DEX、改包名、封装、zipalign 对齐并签名校验（约 20 秒）
python tools\build_standalone_1_0.py
```

---

## 二、后续完整源码编译工具链清单（路线 A：自编 Unity C# / IL2CPP）

若后续需要直接修改正向工程 C# 源码（如植入 70 角色技能系统、原生读取内置资产、生成 Windows PC 调试版与 Android ARM64 APK），需补齐以下完整工具链（全部放 D 盘，不占 C 盘）。

### 2.1 本机已就绪组件
- **Unity 2020.3.31f1**：`d:\Agent\tftf\toolchain\Unity_2020.3.31f1\Editor\Unity.exe`（已含 `AndroidPlayer` 与 `windowsstandalonesupport` 模块，许可证 `C:\ProgramData\Unity\Unity_lic.ulf` 已激活）
- **Android SDK Build-Tools 34.0.0**（`aapt2`、`d8`、`zipalign`、`apksigner`）与 `android-35` 平台库
- **JDK 17 / JDK 21**、`Python`、`.NET Runtime`

### 2.2 待补齐组件与空间预算（总计 ~7 GB，常驻 ~6 GB）

| 类别 | 组件 | 预计占用 | 用途与生命周期 |
| :--- | :--- | :---: | :--- |
| **常驻编译工具** | Android NDK r19c | ~2.7 GB | Unity 2020.3.31f1 IL2CPP 编译 Android ARM64 必须（解压后删压缩包） |
| | OpenJDK 8 | ~180 MB | Unity 2020.3 内置 Gradle 5.6.4 构建必须（与现有 JDK 17/21 隔离） |
| **常驻工程缓存** | `ShellProject` + `Library/` | ~3.0 GB | Unity 工程与 IL2CPP 增量编译缓存，保留后改 C# 重编只需几十秒 |
| **一次性工具** | AssetRipper.GUI.Free | ~150 MB | 仅跑一次：导出 3.1.0 工程 `.meta` GUID 与 `ProjectSettings`（用完可删） |
| | ilspycmd (9.1.x) | ~30 MB | 仅跑一次：反编译 3.1.0 `Assembly-CSharp*.dll`（用完可删） |
| **一次性中间产物** | `ripped` + `ilspy-out` | ~0.9 GB | 组装完 `ShellProject` 后即可清理释放 |

---

## 三、逆向版技能与新角色向正向工程迁移思路

1. **服务端：离线 Python 管数据 + 运行时 `.lbl` 轻加载**
   - 保留 `liblegible.so`（Rust 编译、体积小、Android/Windows/VR/iOS 易跨平台、启动极快），不在手机端内嵌臃肿的 CPython。
   - 逆向版现有的 70 个 `Server/abilities/bots/*.py`（Buff 外观、数值、静态触发器）及新角色蓝图继续在 PC 端用 Python 维护与校验，打包时导出为标准静态 JSON（如 `Server/data/bot_abilities.json`），由 `.lbl` 服务端直接读取下发。
   - 养成/掉落/水晶等规则改动（如战斗掉落水晶、调整升级曲线）可直接改 `Server/upgrades.lbl`、`Server/gacha.lbl`，仅需更新 `tftf_server.zip`，无需重编 Unity。
2. **客户端技能逻辑：`skill_*.c` → Unity C# `TftfSkillDispatcher`**
   - 在正向工程 C# 的 `PlayerController` / `Simulation` 中建立与逆向版同接口的 `TftfSkillDispatcher`（对应 `on_hit_connected`、`on_evade_check`、`on_tick` 等事件）。
   - 将已拆解验证好的 70 个 `skill_*.c` 业务逻辑 1:1 翻译为 C#，彻底脱离指针偏移、RVA、`PROTECT` 宏和真机 logcat 盲调；支持 Windows PC 版直跑与纯 C# 单元测试。
3. **新角色（Redeco / Blender / 自制角色）合入**
   - 将新角色的 UnityFS AssetBundle、招式与头像直接打包进离线生成的 `odr/` 与 `moves`（若为 Unity 2021.3+ 格式过一遍 `BundleRetarget.Downgrade`），服务端补充蓝图与本地化文案即可双端通吃。

---

## 四、iOS 原生 IPA（Sideload）编译思路

借助正向工程的纯 C# Unity 2020.3 底座，在 Mac + Xcode 环境下可直出 ARM64 iOS `.ipa`（通过 Xcode / AltStore / Sideloadly / TrollStore 安装）。相比 Android 需针对性解决两项核心适配：

### 4.1 核心改造 1：本地服务端进程内运行（绕开 iOS 子进程限制）
- **问题**：当前 `TftfServer.cs` 在 Android/Windows 上通过 `ProcessBuilder` / `Process.Start` 独立拉起 `liblegible` 子进程；**iOS 沙盒严格禁止 `fork()` / `exec()` 启动外部可执行文件**。
- **方案**：
  - 将 Rust 编写的 `legible` 解释器交叉编译为 iOS 静态库 `liblegible.a`（`aarch64-apple-ios`），通过 C FFI 导出入口函数（如 `int legible_start_server(const char* root, int port)`）。
  - 在 Unity iOS 中通过 `[DllImport("__Internal")]` 于独立后台线程内直接启动本地 HTTP 服务（依然监听 `127.0.0.1:8080`），上层游戏网络代码零修改。

### 4.2 核心改造 2：资产平台与 Metal Shader（优先采用官方 iOS 9.2.0 IPA）
- **最佳捷径（采用官方 iOS 9.2.0 `.ipa` 作为资产源）**：
  - 官方 iOS 9.2.0 `.ipa` 中的角色、场景、特效 AssetBundle 原生就是 **`TargetPlatform = 9`（iOS）**，自带 **Kabam 原厂编译的 Metal Shader 字节码** 以及 **iOS 原生压缩贴图（ASTC / PVRTC / ETC2）**。
  - 可完全跳过 GLES3 → Metal 的 Shader 反编译重写与贴图转码，直接获得满血原生渲染画质与加载性能。
- **剩余 10% 基础资产处理**：
  - 3.1.0 核心基础包（`resources.bundle`，~64 MB）主要是 UI 与启动场景：只需将平台头重标为 `TargetPlatform = 9`，其 UI/后处理 Shader 均已有源码（`mono310/unity/shaders/`），Unity 导出 Xcode 工程时会自动编译为原生 Metal Shader。
  - Netflix 3.0.1 双角色（Chromia / Dead End）：若有 iOS 版 Netflix `.ipa` 同样原生免转；否则仅需单独降级/重标该 2 个角色的 Bundle。

### 4.3 打包与 Sideload 说明
- **免 Launcher 选包器**：在 Mac 上将转换好的 iOS 资产直接放入 Unity 工程的 `StreamingAssets/`（即 IPA 内的 `Data/Raw/`），启动直进游戏，完全省去 iOS 文件选择器适配。
- **签名安装**：最终单体 IPA 约 700+ MB，可通过 Xcode / Sideloadly / AltStore 签装（免费个人 Apple ID 需每 7 天续签；付费开发者账号有效期 1 年；TrollStore 环境永久免签）。

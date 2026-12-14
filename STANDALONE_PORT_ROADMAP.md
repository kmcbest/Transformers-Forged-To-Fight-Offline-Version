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

---

## 五、Windows 原生源码编译实测踩坑记录（Unity 2020.3.31f1 + IL2CPP）

以下为本机首次脱离 Docker/Linux、纯 Windows 环境从源码直出 `tftf-launcher-arm64-unity.apk` 及 `tftf-revival-1.0-standalone-arm64.apk` 过程中遇到的全部真实踩坑及已验证解法：

### 5.1 `assemble_project.py` 在 Windows 下直接调用 `build.sh` 报错 (`WinError 193`)
- **现象**：`mono310/scripts/assemble_project.py` 默认调用 `mono310/launcher/shell/android/native/build.sh` 编译 3 个原生桩库（`libandroid-signal.so`、`libapkprotect.so`、`libenetlib.so`），在 Windows 原生 Python 下会因 `.sh` 非 Win32 可执行文件而直接失败。
- **解法**：在 `assemble_project.py` 中增加 `os.name == "nt"` 分支，直接调用 `ANDROID_NDK_HOME\toolchains\llvm\prebuilt\windows-x86_64\bin\aarch64-linux-android21-clang.cmd`（ARMv7 对应 `armv7a-linux-androideabi21-clang.cmd`）编译 `stubs.c`。

### 5.2 必须严格使用 `ilspycmd 9.1.x`（严禁使用 11.x）
- **现象**：使用新版 `ilspycmd 11.2.0` 反编译 3.1.0 时，不仅会出现 3 处零星语法报错（`EB/Assets.cs`、`LevelLockManager.cs`、`AvxQuestExpirationManager.cs`），更致命的是 **11.x 会导致 `compat310.py` 的 `G3` 协程闭包修复全部失配（0 命中 vs 9.1.x 命中 43 处）**，使 `ODRManager`、`DownloadExtractor`、`AssetManager`、`InventoryAPI` 等十几个核心协程里的闭包变量变成 `= default`（运行时空指针弹窗 `Could not download updates`）。
- **解法**：独立安装官方基线版本 `dotnet tool install ilspycmd --version 9.1.0.7988 --tool-path <toolchain>\ilspy91 --source https://api.nuget.org/v3/index.json`，全量重新反编译后 `compat310.py` 全部补丁（含 43 处 `G3`）100% 命中、0 手动修改直接编译通过。

### 5.3 AssetRipper `DummyShaderTextExporter` 空壳劫持 `Shader.Find` 导致全 UI 发黑
- **现象**：如果复用的 `ripped/ExportedProject/Assets/Resources/` 中带有 AssetRipper 导出的 `//DummyShaderTextExporter` 占位 `.shader`（它们带有真实名字如 `"EBG/UI/Opaque"`、`"EBG/UI/BlendColored"`，但内容是受光照的 `#pragma surface surf Lambert`），`assemble_project.py` 原先会把它们全量拷进 `ShellProject/Assets/Resources/`，在 `Shader.Find()` 中劫持掉 `Resources/Shader310/` 里的真着色器，导致无光照的 UI 摄像机把登录图、Logo、顶部栏图标、菜单按钮全部画成纯黑（Windows 和 Android 均复现）。
- **解法**：
  1. 在 `mono310/scripts/assemble_project.py` 中跳过所有包含 `DummyShaderTextExporter` 的 `.shader` 及其 `.meta`；
  2. 在 `mono310/scripts/gen_shaders.py` 中补齐 `EBG/UI/BlendColoredAlpha8`、`AdditiveMultColoredAlpha8`、`BlendFlat`、`OpaqueFlat`、`AdditiveColored`、`BlendDesaturate*`、`BlendColoredMask` 等全套 UI 着色器（共 84 个）。清掉空壳后 Windows 与 Android UI 瞬间恢复全彩高光。

### 5.4 Windows 原生调试版（`TFTF.exe` + `legible.exe` + `jnistub.cs`）编译要点
- **无 VS/MSVC 编译 `legible.exe`**：安装轻量版 Rust `stable-x86_64-pc-windows-gnu`（`RUSTUP_HOME`/`CARGO_HOME` 放 E 盘）+ 绿色版 `llvm-mingw`（`msvcrt-x86_64`），设置 `CC_x86_64_pc_windows_gnu` 指向 `llvm-mingw` 编译 `ring`/`sqlite3`/`capstone` 等 C 依赖，同时必须设置 **`RUSTFLAGS="-C link-self-contained=yes"`**（防止 `llvm-mingw` 的 `crt2.o` 与 Rust 自带链接库冲突报 `_crt_atexit` 未定义）。
- **运行 `jnistub.cs` 绕开镜像缺失**：若本机 NuGet 默认源指向国内镜像缺少 `.NET 10` 运行时包，执行：
  ```powershell
  dotnet run --file mono310\launcher\tools\jnistub.cs -p:PublishAot=false -p:RestoreSources="https://api.nuget.org/v3/index.json" -- <Managed目录>
  ```
- **首启零点击选包**：在 `%USERPROFILE%\AppData\LocalLow\Unicron's Lair\Transformers Forged to Fight Revival\tftf\autopick.txt` 写入三行（3.1.0 APK、9.2.0 APK、Netflix 3.0.1 XAPK 路径），首次启动自动完成 PC 专属转换（`TargetPlatform=19`、`EtcToBc1=true`、`ShaderGlCore=true`）。

### 5.5 Unity 2020.3.31f1 硬编码校验 Android NDK 精确版本号
- **现象**：官方下载的 `android-ndk-r19c` 内 `source.properties` 为 `Pkg.Revision = 19.2.5345600`，而 Unity 2020.3.31f1 的 `AndroidNDKRoot` 硬编码比对 `new Version(19, 0, 5232133)`，直接抛出 `Provided path "...\NDK" is not valid Android NDK path`。
- **解法**：将 `android-ndk-r19c\source.properties` 中的 `Pkg.Revision` 修改为 `19.0.5232133`（r19c 与 r19 工具链完全兼容，修改后即刻通过校验并完成 IL2CPP 编译）。

### 5.6 OpenJDK 8 与新版 Android `sdkmanager.bat` 的 JVM 版本冲突
- **现象**：Unity 2020.3 内置 Gradle 5.6.4 必须使用 OpenJDK 8（class file version 52.0），但 `BuildPlayer` 会将该 `JAVA_HOME` 透传给新版 `cmdline-tools\latest\bin\sdkmanager.bat --list`（JDK 17 编译，class file version 61.0），触发 `java.lang.UnsupportedClassVersionError`。
- **解法**：在 `sdkmanager.bat` 的 `setlocal` 局部作用域内（`@rem Find java.exe` 之前）加入：
  ```bat
  if exist "C:\Program Files\Java\jdk-17\bin\java.exe" set "JAVA_HOME=C:\Program Files\Java\jdk-17"
  ```
  既让 `sdkmanager.bat` 正常运行，又不影响 Gradle 继续使用 OpenJDK 8。

### 5.7 现代 Android SDK 与 Unity 2020.3（Gradle 5.6.4 / AGP 3.6）的三大不兼容
直接把日常开发用的新版 Android SDK 挂给 Unity 2020.3 会连续触发三道拦路虎：
1. **`platforms/android-37.0` → `java.lang.NumberFormatException: Not a number: 37.0`**：预览版平台目录名带小数点 `.0`，老版 Gradle/AGP 强转整数失败。
2. **`build-tools/36.0.0`（及 31+）→ `Installed Build Tools revision 36.0.0 is corrupted`**：Build-Tools 31+ 移除了旧版 `dx.bat` / `lib/dx.jar`，AGP 3.6 误判构建工具损坏。
3. **`platforms/android-36` → `unity-classes.jar: D8: com.android.tools.r8.errors.a`**：高版本 `android.jar` 字节码版本过高，AGP 3.6 内置老版 D8/R8 无法解析。
- **一劳永逸解法**：
  - 为 Unity 2020.3 单独建立一个隔离的 SDK 目录视图（如 `unity-android-sdk`），仅通过 `sdkmanager` 安装官方配套的 `build-tools;30.0.3` 和 `platforms;android-30`（`cmdline-tools`、`platform-tools`、`licenses` 用 `mklink /J` 复用原 SDK，不删原 SDK 任何内容）。
  - 在 `Unity_2020.3.31f1\Editor\Data\PlaybackEngines\AndroidPlayer\` 下用 `mklink /J` 创建三个目录联接：`OpenJDK` → `openjdk-8`、`NDK` → `android-ndk-r19c`、`SDK` → `unity-android-sdk`。`Recompile310Build.cs` 会直接读取这三个内置路径，零手动配置开箱即编译。

### 5.8 Windows 工具链自动下载与代理注意事项
- Windows 自带 `curl.exe` 不会自动继承系统代理；脚本下载 GitHub Releases / Google DL 大包时应通过 `urllib.request.getproxies()` 自动读取系统代理并传 `-x`。
- 759 MB 的 `android-ndk-r19c` 走代理偶发 `curl (56) schannel: server closed abruptly`，`curl --retry` 默认不重试 exit code 56，需在 Python 外层包裹 `curl -C -` 断点续传循环。

---

## 六、9.2.0 原厂二进制 Shader 注入、120 FPS 解锁与后续编译环境待办（2026-12-10）

### 6.1 借鉴 `TFTF: UNBOUND` 的 9.2.0 原厂二进制 Shader 方案（实机已验证）
拆解同样基于 Unity `2020.3.31f1` + 3.1.0 源码的社区复活版 `TFTFUbound.apk` 后，发现其核心思路与 Darabat 手写 `gen_shaders.py` 完全不同：**由于 Unity `2020.3.31f1` 与 Kabam 官方 9.2.0 APK 版本号完全一致，9.2.0 内的编译后二进制 Shader（`ClassID = 48`，Format 22，GLES3 `plats=[9]`）与 2020.3.31f1 运行时 100% 字节级兼容**。

基于该发现，在免重编 `libil2cpp.so` 的前提下，已落地并实机验证了 `tools/standalone/inject_920_shaders.py`：
- **独立 Format-22 节点注入**：从 9.2.0 APK 全量提取 **165 个零依赖原厂二进制 Shader**（1.90 MB，覆盖 `EB/PBR`、`EB/PBRSky`、`EB/PBRTerrain`、`EB/Transformers/Crystal`、`EB/Misc/ContactShadow`、全套 `EBG/UI/*` 全息/蓝图/血条/能量条、15 个 `EBRB` GPU 火花粒子及全套 `PostFX`），构造标准 Format-22 节点 `cab-shaders92` 注入 `resources.bundle`（LZ4 重压后包体从 64 MB 降至 18.94 MB，整包降至 657.29 MB）。
- **无损重定向与防损坏铁律**：
  - 将 `CAB-tftf-main` 的 `m_Container`（165 项）、`m_PreloadTable`（878 项）及 68 个纯 `Material` 节点的 `m_Shader` 重定向至 `cab-shaders92`，移除 `TFTF_SHADER=` 覆盖标记并从 `shadermap.txt` 移除（仅保留 14 条字体/文本类走 Alpha8 安全的 `TFTF/Text`）。
  - **关键踩坑修复**：不可让 `UnityPy` 全量重序列化 `resources.bundle` 里的 1,581 个 `5.3.5p8` 节点，否则会破坏 `EditTeamPresentation` 上 `CharacterFilterSortPanelSplit._tooltipButton` 的序列化引用，导致点击“编辑小队”抛 `NullReferenceException` 界面卡死。已改为对所有含 `MonoBehaviour` 的节点（1,036 个）及未改动节点（1,513 个）通过 `fobj.reader.bytes` 实行 **100% 逐字节原样透传**，实机确认编辑小队与菜单画面均正常且观感明显提升。
- **增量资产刷新不丢存档**：`UnityPlayerActivity.java` 新增独立版本标记 `tftf/standalone_rev.txt`（当前 `"920shaders-v2"`），覆盖安装时自动刷新内置资产，同时完整保留 `tftf/Server/logs/` 下的抽卡解锁与升级存档。

### 6.2 120 FPS 解锁实测与 30Hz 战斗模拟根因
- **已完成双层 120 FPS 解锁**：
  1. `UnityPlayerActivity.java` 新增 `applyPreferredRefreshRate()`，按同分辨率自动选择最高 `<= 120Hz` 的 `Display.Mode`（120Hz/144Hz 机型优先 120Hz，90Hz 选 90Hz，不支持则自动回退 60Hz）。
  2. `tools/build_standalone_1_0.py` 对官方 1.0 底包 `libil2cpp.so` 偏移 `0x19C936C`（`UnityEngine.Application.set_targetFrameRate(int)` 尾调用传参指令 `mov w0, w19`）做 4 字节原地补丁改为 `mov w0, #120`（`52800f00`）。
- **实机现象与源码根因**：
  - 实机开启系统帧率显示全程稳定 **120 Hz**，菜单与 UI 明显更丝滑，但**战斗中角色动作肉眼体感仍为 30 FPS**。
  - 查阅 `Simulation.cs`（L7 & L175-240）确认根因：3.1.0 原版战斗模拟器将物理步长硬锁 `kFixedUpdateRate = 1f / 30f`（30Hz），且 `_moveManager.UpdateMode = Manual`、`_playerController[m].Simulate(DeltaTime)`、`_moveManager.Simulate(DeltaTime)`、`activeProjectiles[n].Simulate(DeltaTime)` 全部绑死在 `FixedUpdate()` 中执行，导致 120Hz 下每连续 4 帧画面角色位移和骨骼姿态完全相同。

### 6.3 后续在 Unity 编译环境（`kmcfe` 源码构建机）需要落地的内容
1. **合体 `kmcfe` 自编底包 + 9.2.0 原厂 Shader 注入管线**：
   - 将 `tools/build_standalone_1_0.py` 的 `TFTF_BASE_APK` 指向 `kmcfe` 自编的 `tftf-launcher-arm64-unity.apk`（而非官方 1.0 底包），一次性带回 `kmcfe` 的 **SP3 后 HUD 恢复修复**、**3 档 `TftfSparkFx` 火花系统**与登录加速，同时叠加 165 个 9.2.0 原厂二进制 Shader。
   - 在源码层直接修改 `compat310.py` 中的 `PerformanceManager` / `TFormMatineeContainer` 为 `Application.targetFrameRate = 120`（取代对官方底包的二进制指令补丁）。
2. **实现真 60/120 FPS 丝滑战斗（解耦 `Simulation.cs` 30Hz 视觉步进）**：
   - **优先方案（推荐，保判定与 P2P 兼容）**：保持战斗逻辑判定在 30Hz `FixedUpdate` 不变，在 `Simulation.cs` / `PlayerController` / 相机中为角色 3D 表现层、骨骼 `Animator` 与相机追踪增加 **`Update(Time.deltaTime)` 渲染帧插值**，使 120Hz 屏幕上每帧都有平滑过渡。
   - **备选方案（仅限单机）**：测试调整 `ProjectSettings/TimeManager.asset` 的 `Fixed Timestep` 为 `1/60` 或 `1/120`，并验证招式速度与连招/重击窗口是否漂移（注意会破坏与 30Hz 节点的 P2P PVP 锁步）。
3. **补齐 9.2.0 原厂 IBL 环境光贴图与 Shader 预热**：
   - 借鉴 `TFTFUbound.apk`，从 9.2.0 提取原厂 `ui/characterrig/cubemaps/pbr-iem-0` 与 `pbr-pmrem-0` 替换 3.1.0 旧环境光贴图，提升角色金属 PBR 质感。
   - 引入 `ShaderVariantCollection` 分批预热（如 `ShaderWarmup.Install`），消除首次进战或首次出招时编译 `Hidden/PBR_*` 引起的瞬时掉帧。
4. **修复 9.2.0 新增角色投射物/重击特效隐形问题**：
   - 实机发现猩猩队长（`optimusprimal_bw_mp32`）等 9.2.0 新增角色的远程小枪与重击没有可见子弹（仅有伤害判定），需在源码编译环境下排查 `character_fx` / `PrefabLib` 的特效路径映射与 `SpawnProjectile` 查找逻辑。
5. **（下一阶段）全角色 C# 技能系统扩充与自定义角色合入**：
   - 详见第三节、**第 6.6 节（已落地的 `Tftf.Skills` 底座与三金丝雀）** 及 **第七节（全角色批量迁移补充）**。

### 6.4 画质与性能档位解锁：战损贴图、高阶 PBR LOD 与残血冒烟
手机实机日志（`device_unity.log`）与 3.1.0 源码排查确认，当前安卓画面质感仍有大幅提升空间——关键机制全部已在包内，仅因离线环境缺少设备性能档位下发而被默认关闭或压低：

1. **开启实时战损贴图叠加（`CharacterDamage`）**：
   - **现状根因**：手机日志出现 `CharacterDamage: AcquireTexture: nothing to release`。排查 `PerformanceInfo.cs`（L345）与 `PerformanceManager.cs`（L288-296）发现，未收到服务端性能档案时 `EnvironmentInfo.SetDefaults()` 默认将 `damageQuality = eDAMAGE_QUALITY.Off`，导致 `CharacterDamageManager.Init()` 从未初始化，尽管包内已有 `characterdamageconfig`、`damageatlas` 及注入的 9.2.0 原厂 `Hidden/EB/CharacterDamage` Shader，战损仍未生效。
   - **编译机改动**：在 `compat310.py` 修改 `PerformanceInfo.SetDefaults()`（或 `PerformanceManager.ApplyOnce()`），直接强制 `damageQuality = eDAMAGE_QUALITY.On`（`TextureSize = 1024`、`MaxTextures = 5`）。
2. **拉满全局着色器 `LOD 2100` 与特效画质档位**：
   - **现状根因**：`PerformanceInfo.SetDefaults()` 默认 `lod = 1500`（见 `PerformanceInfo.cs:327`、`PerformanceManager.cs:325`），而 9.2.0 原厂 `Hidden/PBR_*` 的最高质量 SubShader（含 `EB_SECOND_DIRECTIONAL_LIGHT_ON` 双主光与 `MODE_CLEARCOAT` 车漆清漆高光）位于 **`LOD 2100`**；默认 `1500` 会错过最精致的高阶渲染通道。
   - **编译机改动**：将 `EnvironmentInfo.SetDefaults()` 的默认 `lod` 提升至 `2100`（并确保开启合理的 `hdrLighting`、`postFXQuality`、`ContactShadowQuality`、各向异性过滤与 MSAA，同时注意在真 9.2.0 Shader 下校准曝光防止过曝）。
3. **还原残血冒烟特效（`dmg_fx_low` / `dmg_fx_mid` / `dmg_fx_high`）**：
   - **现状根因**：`Server/data/stat_modifiers.json`（L20-25）中已定义好三档残血特效修饰器（`dmg_fx_low` / `dmg_fx_mid` / `dmg_fx_high`，类型 `"t": "play_move"`），但当前离线版未挂血线触发逻辑。
   - **编译机改动**：在战斗控制逻辑（如 `CharacterDamage` 或 `PlayerController` 血量更新回调 / 技能调度器）中，按当前归一化血量阈值（如 `<60%` / `<35%` / `<15%`）自动应用或切换对应 `dmg_fx_*` 特效。
4. **角色贴图分辨率实测与跨端高清借用空间**：
   - **实测安卓 9.2.0 & Netflix 3.0.1 贴图尺寸**：主色贴图 `main_a` / `wpns_a` 最高为 `1024×1024`，而法线/粗糙度/AO 贴图 `main_NM` / `main_tform_misc_RAOE` 往往被压到 `512×512` 甚至 `256×256`（例如猩猩队长 `main_NM` 与 `RAOE` 仅 `256×256`）。
   - **后续优化方向**：苹果 IPA 的 Metal Shader 不可直接给安卓用，但 **`Texture2D` 像素可跨平台解包转码**。若后续取得官方 iOS 9.2.0 `.ipa` 验证其包含 `2048×2048` 或更高清的 `NM`/`RAOE` 贴图，可编写离线转码脚本注入安卓 `.wad` 进一步提升材质锐度。

### 6.5 场地破坏（EBRB）、原厂 GPU 火花、Bloom 消雾与 Windows 快编踩坑记录（2026-12-12）
本轮在 `kmcfe` 上打通了 **场地可破坏元素（`EBRBSimulation`）**、**原厂 GPU 火花（`EBRBParticleSimulation`）**、**Android 原厂 Shader 消雾去红**，并跑通了 **25 秒 Windows 快编调试管线**。关键踩坑与铁律如下：

1. **原厂 9.2.0 `Hidden/EB/RB*` Shader 被 `Shader310` 假占位 Shader 劫持**：
   - `EBRBSimulation` 与 `EBRBParticleSimulation` 通过 `ShaderFallback.Find("Hidden/EB/RB...")` 动态查找物理积分 Shader；此前 `ShaderFallback.Find` 先调 `Shader.Find`，直接命中了 `Resources/Shader310/` 里的空壳假 Shader。
   - **根治**：在 `TftfResources` 挂载 `resources.bundle` 后惰性索引 `cab-shaders92` 中的原厂 9.2.0 Shader（`FindBundleShader`），让 `ShaderFallback.Find` 优先返回真实 Shader；同时在 `EBRBSimulation.Init()` 中重新刷新 3 个 RB Shader（避免 `Awake()` 早于 `resources.bundle` 挂载），并将 `EBRBSimulation`、`EBRBParticleSimulation`、`EBRBBoundary` 共 4 处运行时动态创建的 `Camera` 全部显式设为 `RenderingPath.Forward`，`PerformanceInfo.cs` JSON 兜底 `dstr`/`gpup` 改为 `2`（`ForceOn`）。
2. **Android 端画面蒙雾/黄昏泛红 & 双重 Tone Mapping 变黑踩坑**：
   - **根因 1（全屏蒙雾泛红）**：`TFTF_Bloom.shader` 原本在 `pre(uv)` 中无条件写 `c.rgb * (c.a + ...)`，假设非发光像素 `c.a == 0`（仅 Windows 占位 Shader 如此）。但在 Android 原厂 9.2.0 Shader 下所有不透明像素 `c.a == 1.0`，导致整屏（含亮橙色黄昏天空）被以 ~49% 强度模糊糊回画面，角色全身发红发灰。通过 `_BloomParams.w`（`AuthoredMasks ? 1f : 0f`）关闭 Android 的 `c.a` 遮罩项后，金属质感与暗部锐度立刻恢复。
   - **根因 2（禁止二次 Tone Mapping）**：9.2.0 `Hidden/PBR*` 在 Forward 模式下自身已输出 Tone-Mapped 颜色，切勿在 `TFTF_Bloom.shader` 的 `fragComp` 里再叠一遍 ACES Tone Mapping，否则会造成双重压暗导致人物发黑。
   - **同时在 Android 上关闭 `TftfDiag` 的合成白色方向光 `TftfSun`**（仅保留 `QualitySettings` 4x AA / 全分辨率贴图 / 各向异性过滤），避免与原厂 `EBLight` 叠加。
3. **Windows 25 秒快编两大坑点（实测根治）**：
   - **坑点 1（PowerShell 不等待 `Unity.exe`）**：Windows PowerShell 中直接 `& Unity.exe ...` 对 GUI 子系统程序会异步立即返回，导致看似 10 秒“编完”实则 `TFTF_Data\Managed\Assembly-CSharp*.dll` 仍是旧文件。**必须使用 `Start-Process -Wait -PassThru`** 等待编译真正结束并校验 DLL 时间戳。
   - **坑点 2（必须跑 `jnistub.cs`，不要手加 Android 守卫）**：上游 `mono310/winbuild.ps1` 在 `Recompile310Build.BuildWindows` 之后会执行：
     `dotnet run --file mono310\launcher\tools\jnistub.cs -- <output>\TFTF_Data\Managed`
     2 秒内自动打桩 579 个 Android JNI / `android-signal` / 存储空间检测方法。跳过此步会依次撞上 `SDK_INT`、`currentActivity`、`android-signal`、`BenchmarkManager` 和“检测到低存储空间”弹窗；跑完 `jnistub.cs` 后零弹窗秒进游戏。
   - **Windows 与 Android 定位边界**：同一套 `ShellProject` C# 代码可双端无缝切换编译，但 `cab-shaders92` 仅含 Android GLES3 字节码，故 Windows 端仅适合 25 秒快编调试玩法/子弹/UI 逻辑，最终画质仍以 Android Standalone APK（固定输出路径 `build/tftf-revival-1.0-standalone-arm64.apk`）为准。
4. **分支与交付纪律**：
   - `kmcfe` 保持独立；`git pull origin kmcfe` 仅同步个人仓库工作分支；未经明确确认不主动将 `upstream/development` 合入 `kmcfe`。
   - 日常编译固定覆盖输出到 `build/tftf-revival-1.0-standalone-arm64.apk`，不反复生成新文件名浪费磁盘空间。

### 6.6 技能系统底座、三金丝雀迁移与 PC 双轨靶场踩坑记录（2026-12-12）
本轮在 `kmcfe` 完成了**正向 C# 技能底座（`Tftf.Skills`）**、**全 64 角色五星满级觉醒与逆向数值/通用战斗参数对齐**、**三名金丝雀角色（阿尔茜 / 汽车大师 / 电影铁皮）迁移**，以及**直接兼容逆向 `autotest_scenarios/*.json` 的 Windows PC 双轨靶场（无头自动断言 + 桌面 GUI 演示）**。以下是全流程遇到的关键坑点与根治方案：

1. **纯 C# 技能分层 + 极简引擎桥接架构**：
   - `mono310/launcher/shell/Tftf/Skills/`（`SkillTypes.cs`、`TftfSkillDispatcher.cs`、`Bots/ArceeSkill.cs`、`Bots/MotormasterSkill.cs`、`Bots/MovieIronhideSkill.cs`）零 Unity 依赖，可用 `csc.exe` 在 <1s 内编译运行 `tools/test_skills_csharp.cs`（23 项逻辑单测全绿）。
   - `mono310/launcher/shell/TftfMain/UnitySkillBridge.cs` 负责连接 Unity 3.1.0 源码钩子（均已同步进 `compat310.py`：`PlayerController` 的 `CheckEvade` / `GetCritChanceBonus` / `OnHitConnected` / `IsUnstoppable` / `OnTick` / `ClampInvincibleHealth`、`StatModifierController.OnBuffApplied`、`BattleArbiterIntroState.OnFightStart`、`PlayerDashState` 与 `PlayerSpecialAttackState`/`PlayerCinematicSpecialAttackState`）。
2. **`fakeserver.lbl` 罐装响应覆盖与 `legible` 性能/复杂度坑**：
   - **坑点 1（罐装文件覆盖实时计算）**：`Server/responses/GET__bcg_getLoginData.json` 等 4 份罐装 JSON 会被 `fakeserver.lbl` 直接吐出；且 `TftfServer` 启动时会从 `tftf_server.zip` 覆盖 `AppData\...\tftf\Server\`。每次修改 `gamedata.lbl` 或 `Server/data/*.json` 后，必须跑 `legible.exe run Server\gamedata.lbl` 重新生成罐装响应，并同步回打包进 `tftf_server.zip` 与本地 `tftf\Server\`。
   - **坑点 2（`/bcg/getUserData` 超时导致名册空白 `NullReferenceException`）**：在 `.lbl` 中逐角色重复读取解析 `bot_stats.json` 会严重拖慢接口触发客户端超时。已改为 4 分桶纯内存查找函数 `exact_bot_stats(bid)`（同时避开 `legible` 圈复杂度上限），`/bcg/getUserData` 毫秒级返回，并对齐真实 Kabam 战力公式（`heroRatingMaxHPWeight = 0.075` + `1.16118` 觉醒系数，电影擎天柱 `45,427 HP / 3,427 ATK / PI 7,938` 与逆向版 99.98% 吻合）。
3. **跨引擎技能语义差异（3.1.0 正向 vs 9.2.0 逆向踩坑）**：
   - **对手 Debuff 挂载目标**：`StatModifierController.ApplyStatModifier(modId)` 按表内 `"ta": "opponent"` 路由；在 `UnitySkillBridge.ApplyBuff(int p, string modId)` 中增加了目标回退校验（若 `p` 身上未增加该 Buff，则改由 `1 - p` 发起应用），确保汽车大师重击/SP3 减益、阿尔茜爆头流血、铁皮燃烧/眩晕全部精准挂到对手身上。
   - **汽车大师前冲霸体（切勿挂 `PlayerRunState`，切勿在 `PlayerDashState.OnExit` 立即清 Buff）**：
     - 3.1.0 里 `PlayerRunState` 会被自动慢跑和侧闪后回位触发，必须只挂 `PlayerDashState.OnEnter`（`actionType = 2`）；
     - `PlayerDashState.OnExit` 是在刚冲到身前、即将切入前冲中击的瞬间触发的，若在 `OnExit` 里立刻 `ConsumeBuff`，霸体与光圈会在出拳前就被抹掉；正确做法是保持 `0.85s` 覆盖前冲+前冲中击，由 `OnSimulationTick` 超时或后续轻击/防御/大招清理。
   - **阿尔茜“对手前冲”误判**：严禁用帧位移差（`Distance > 0.25f`）猜测对手是否在冲刺——子弹击退站桩对手也会产生位移从而误触发 `ARCEE_HEADSHOT_RUSH`。正向工程应直接在 `UnitySkillBridge.OnAttackStart(..., actionType == 2)` 记录真实进入 `PlayerDashState` 的时间戳。
   - **多段特殊技 `HitIndex` 与末击 `DeathBlow`**：3.1.0 的 `HitData` 原生自带 `HitIndex` 与 `DeathBlow`（末击/终结标记），不能把 `HitIndex` 写死为 `0` 或把 SP3 每一段都标为 `IsLastHit`，否则阿尔茜 SP1 枪击段爆头、SP3 中段手枪与末段狙击、铁皮 SP1 末击眩晕都会失灵。
   - **原生 `tr:` 触发后回调（`OnBuffApplied`）**：像 `arcee_sp1_trick_shot`（`"tr": ["onSpecial1Hit"]`）由引擎原生触发，必须在 `StatModifierController.ApplyStatModifier` 成功分支调用 `UnitySkillBridge.OnBuffApplied`，才能激活 C# 侧伴生的 `SetRangedBoost`。
4. **Windows Agent 双轨靶场闭环（无头断言 + 桌面 GUI 演示）**：
   - **Agent 后台会话无法弹窗问题**：Agent 终端运行在非交互会话，直接启动 `TFTF.exe` 看不到桌面窗口。通过一次性注册带 `/it` 参数的交互式计划任务 `LaunchTFTF_GUI`（`schtasks /run /tn "LaunchTFTF_GUI"`）即可稳定把 GUI 窗口弹到真实桌面。
   - **无缝复用逆向 JSON 剧本 + 锁血不死**：`tools/run_pc_autotest.py` 直接读取 `E:\Agent\TFTF\tools\autotest_scenarios\*.json`，翻译为 `autotest.txt`（支持双人并行 `p0_script`/`p1_script`、`invincible_dummy`/`player_invincible` 锁血防打死且保留真实伤害跳字与 DoT 跳数），在无头模式（`-batchmode -nographics`）下 ~30s/剧本自动验收 `[AUTOTEST_HIT]`/`[AUTOTEST_BUFF]`/`[AUTOTEST_DOT]` 断言；GUI 模式（`--gui`）读完配置自删且演完保持窗口不自动退出。
   - **实测验收进度**：三金丝雀 9 个逆向核心 JSON 剧本无头跑通 **7/9 直接 PASS**（含 `canary_arcee`、`arcee_test_sp3_snipe`、`ironhide_cin_test_01/03/04`、`motormaster_test_02/03`），剩余 2 个仅为 3.1.0/9.2.0 动作动画时长微差（`WAIT:900`）与 SP2 暴击率小概率掷骰差异；同时 `Unity.exe` 批量编译一律加 `WaitForExit(60000)` 硬超时防编译报错卡死。

### 6.7 通用剧情导入器、逐关进度解锁与 Legible 42 秒卡死避坑记录（2026-12-13）
本轮在 `kmcfe` 上打通了**零 LLM 消耗的通用剧情导入管线（`tools/import_story.py`）**、**按章逐关顺序解锁与掉落缩放引擎**、以及 **`--unlock-all` / `--progression` 模式切换**，并排查根治了一次严重的 **`legible` 解释器 42 秒阻塞导致登录缓慢与基地界面卡死**事故：

1. **通用 Story JSON 导入管线与分幕槽位映射**：
   - `tools/import_story.py` 校验 `Server/data/stories/*.json`（棋盘链接自动对称化、BFS 可达性校验、64 战斗角色 + `fte_marissa_t1` 蓝图白名单、`art_base` 头像映射），自动调用 `gen_story_scenery.layout()` 生成不遮挡路点的 3D 棋盘布景，并输出 `quest_terrain.json`、`story_scenery.json`、`GET__quests_quest-list.json`、`GET__quests_quest-progression.json`。
   - **Act 2 分幕槽位坑点（`chapterSlot` 密集编号）**：客户端 UI 按 `Act -> Chapter(1..N)` 顺序排版；若 Act 2 直接把 `chapter` 填成 `5`，会导致 Act 2 前面出现 1～4 空章节槽位。导入器按每个 Act 内章节出现顺序生成密集 `chapterSlot`（`2.5.1 -> slot 1`、`2.6.1 -> slot 2`），完美对齐 UI。
   - **顺序解锁与养成掉落**：`fakeserver.lbl` 在 `.fakeserver-state` 中新增 `C|<completed_quests>` 持久化，仅在击败 `final_boss` 后写入完成记录并解锁下一关；`upgrades.lbl` 与 `xp_award_for` 按各关 `questRewards` 动态发放 XP、Ore-13 与 Sparks；同时支持 `--unlock-all`（全解锁测试模式）与 `--progression`（严格顺序养成模式）一键切换。
2. **核心大坑：`legible` 解释器无缓存重复解析单体 JSON 导致 42 秒阻塞（登录慢+基地卡死）**：
   - **实机故障现象**：打包上 MuMu 模拟器后，登录过程极其漫长，进入基地界面后完全卡死。抓取 `logcat` 发现客户端向 `http://127.0.0.1:8080/quests/quest-active` 发出请求后 25 秒 `Read Timed out`，随后无限 `retry=1/2/3/4...`，连带 `[ALLIANCEMESH]` 与 `[AVEMESH]` 超时；查看设备侧 `/sdcard/Android/data/com.tftf.revival/files/tftf/server.log` 发现，其他接口均为 `20~300 ms`，唯独 `GET /quests/quest-active`（存档中有进行中的 `ave-master` 行动 `.fakeserver-ave.json`）每次耗时 **41.86~42.0 秒**。
   - **根本原因**：`legible` 是无 JIT 的树遍历解释器且没有模块级内存缓存，而本地 HTTP 服务为单线程处理；此前将所有导入剧情的棋盘网格、遭遇节点和对话表全部塞进一个 **`37,903` 字节的 `custom_stories.json`**，且 `is_imported_story(qid)`、`quest_dim_for`、`quest_has_encounter_at`、`revealed_tiles_for` 等底层高频查询每次都整份读盘并重跑 `jsonout.parse_json`。一次 `quest-active` 触发了近 30 次全量读盘+解析，在 Android `/sdcard` FUSE 慢 I/O 与指令转译下直接放大到 42 秒，彻底堵死单线程服务队列。
   - **避坑铁律与根治方案**：
     1. **严禁在 `.lbl` 热路径里加载/解析大单体 JSON**（如 `38KB+` 集合文件），且**绝不能让内置关卡查询触碰外置 JSON**。
     2. **索引与正文按职责拆表**：`import_story.py` 改为只生成超轻量索引 `Server/data/custom_stories_index.json`（<1KB，仅含 `unlockAll`、`progressionOrder`、`importedQids`、`questRewards`）与按章节隔离的 `Server/data/stories_compiled/<qid>.{meta,board,dialogue}.json`，同时清理旧 `custom_stories.json`（并在 `tools/repack_server_zip.py` 中主动剔除旧 ZIP 残留）。
     3. **零读盘快路径（`is_builtin_quest`）**：在 `gamedata.lbl` 的 `is_imported_story(qid)` 最前方优先做纯内存字符串判定内置 ID（`1.1.1`、`1.1.2`、`2.1.1`~`2.4.1` 直接返回 `false`），其余 ID 仅先执行一次 `file_exists(...meta.json)`（`stat` 系统调用，零 JSON 解析）；同时合并 `custom_story_summary` 与 `build_active_quest_at` 的重复读取，`quest_progression_response()` 改为单次 `load_state()` 复用。
   - **实测优化效果**：PC 端 `legible.exe` 单次耗时 `is_imported_story("1.1.1")` `61ms -> 0ms`、`build_quest_begin("2.1.1")` `1182ms -> 72ms`、`build_quest_begin("2.5.1")` `2244ms -> 69ms`、`ave.progression+active` `1249ms -> 128ms`、`quest-progression` `1163ms -> 10ms`；`test_ave.lbl` 23/23 全绿仅 6.6s，`test_fakeserver.lbl` 47 项功能测试全绿，新版 `EXPECTED_SERVER_REV = "v7-story-split-perf-fix"` 已随固定输出路径 `build/tftf-revival-1.0-standalone-arm64.apk` 打包完毕。
   - **完整架构分析、去 Legible 演进路线与短期薄壳开发铁律**：详见独立技术文档 [SERVER_ARCHITECTURE_AND_LEGIBLE_RULES.md](SERVER_ARCHITECTURE_AND_LEGIBLE_RULES.md) 及仓库根目录 [AGENTS.md](AGENTS.md)。

---

## 七、源码工程技能重做与全角色批量迁移补充（衔接 6.6 金丝雀验证）

### 7.1 资产与数据边界：什么随停服丢失、什么完整保留
1. **随 Kabam 停服丢失的部分（服务端配方）**：
   - 从 `BCGManagerBase.cs` 可确认，`statMods`、`statModAppears`、`heroes`（各角色挂载的 `stat_mods` 列表与成长参数）、`attributeGrowthDefs` 与 `buffsSet` 均在开机时由 `/bcg/getLoginData` 等接口从服务端动态下发，客户端 APK 并不内置各角色专属配方。
   - 因此无论本分支还是 PrimeDEV 的《UNBOUND》，原版技能还原的数据起点一致——均需**依据留存的官方技能原文描述、数值、截图与实机录屏进行重构**。
2. **完整保留在客户端内的部分（复用原厂底座）**：
   - **动作与打击分段**：角色模型、骨骼、普攻/重击/SP1~SP3 分段、近战/投射物判定、特效粒子与受击硬直全部完整保存在 `moves.assetbundle` 与角色 AssetBundle 中。
   - **数据驱动技能引擎**：3.1.0 C# 源码已原生内置 `BuffEffectFactory`（29 类通用效果）、`TFormBuffEffectFactory`（31 类变形金刚专属效果）、`TFormBuffTriggerConstants`（34 种触发器）、`Gameplay/AttributeDefs` 属性定义（`AttributeManager`）、`Tecnica_Bold_116` PUA 字体图标字形，以及原生 `StatModifierDebugDrawer` 调试面板体系。
3. **逆向库已沉淀的现成真理源**：
   - 逆向工程库已完成校对的 70+ 角色官方中文技能数据库（`Server/character_data/*.json` / `Server/tftf_database.db`）与 `Server/abilities/bots/*.py`（精确数值、持续时间、PUA 码点、色彩、触发意图）直接作为配方导出源（`tools/export_canary_abilities.py` 已验证该导出链路）。

### 7.2 面向 60+ 角色批量迁移的共享底座收敛原则
6.6 节已通过 3 名金丝雀角色验证了 **“纯 C# `BotSkillBase`（<1s `csc.exe` 单测）+ `UnitySkillBridge` + `export_canary_abilities.py`”** 路线的可行性；在向全角色扩充时，**凡跨多角色复用的共性机制应继续下沉至共享底座（`UnitySkillBridge` / `compat310.py` / 原厂工厂）**，避免在每个 `Bots/*Skill.cs` 里重复造轮子：

1. **修复未知 `trs` 静默失效与共性数值缩放**：
   - 原版 `BuffConditionFactory` 对不认识的 `trs` 键会静默落入 `BuffFloatCondition` 按 `0.0` 比较，应在调试构建中输出显式警告日志；同时对 `attack_buff` / `attack_debuff` 倍率乘算、SP `!isRanged` 近战口径、`evade_*` 概率双支截断与绿字 `规避` Callout 等高频规则保持在 `UnitySkillBridge` / `BotSkillBase` 统一复用。
2. **修复 `sig_lvl > 0` 详情页闪退并打通觉醒技能缩放**：
   - `ABILITY_AUTHORING.md` 记录了早期 `sig_lvl > 0` 导致角色详情界面崩溃的问题。批量迁移前需确认并修复 `compat310.py` 中对应详情面板对 `sig_lvl > 0` 的空指针/解析异常，使全角色觉醒招牌技可随招牌等级正常缩放数值与展示。
3. **全量导出须遵守 Legible 薄壳与分片性能红线（衔接 6.7 节教训）**：
   - 扩展 `export_canary_abilities.py` 导出全量 64+ 角色 `stat_modifiers.json` / `stat_mod_appears.json` 时，**严禁让 `.lbl` 在登录或选人热路径中反复整份重解析超大型 JSON**；需遵循 [SERVER_ARCHITECTURE_AND_LEGIBLE_RULES.md](SERVER_ARCHITECTURE_AND_LEGIBLE_RULES.md) 中“单次读取 + 按需查询 + 罐装响应预生成（`legible run Server/gamedata.lbl` + `repack_server_zip.py`）”原则。
4. **分批迁移与双轨验证节奏**：
   - 依托 `tools/test_skills_csharp.cs`（秒级纯 C# 单测）与 `tools/run_pc_autotest.py`（直接复用逆向库 `autotest_scenarios/*.json` 无头/GUI 双轨靶场），按 **“基础 DOT/属性型 → 条件判定型 → 多段/规避型 → 专属机制型（模式切换/特殊充能）”** 分四批推进迁移与回归验收。





# Go 服务端、PC 靶场与客户端日常开发工作流

本文沉淀 `TFTF-upstream`（`kmcgo` 分支）在完成 **Go 独立二进制替换 Legible** 后的常规开发、调试、验证与打包工作流。

---

## 1. Go 服务端开发与验证流

### 1.1 目录职责
- `server_go/cmd/tftf-server/main.go`：入口，加载配置、初始化 `store` 与 `gamedata.Engine`，启动 HTTP 服务（默认 `:18080`）。
- `server_go/internal/gamedata/`：启动预加载全部静态表、编译后剧情（`Server/data/stories_compiled/`）、战力/成长公式、基地与突袭逻辑。
  - `quests.go`：`normalizeMuseumBoard`（纪念版去星级后缀）、`sanitizeBoardArenas`（屏蔽未调优场景）。
  - `raid.go`：`SanitizeArenaMap`（当前允许池：`chicago` / `hongkong` / `rust`，屏蔽 `karnak` / `mine`）。
- `server_go/internal/handlers/`：各业务路由（登录、名册、抽卡、基地领金、剧情移动/结算、突袭、PVP/同盟/聊天）；`getLoginData` 启动时自动叠加实时 `Server/data/stat_modifiers.json` 与 `stat_mod_appears.json`。
- `server_go/internal/store/`：100% 兼容原有 `.fakeserver-*` 存档格式，支持按 `TFTF_LOG_DIR` 隔离多档案。

### 1.2 编译与验收命令
```powershell
$env:PYTHONIOENCODING = "utf-8"
python tools/build_go_server.py --test
python tools/test_stage4_standalone.py
```
- `build_go_server.py --test` 会依次运行 `go test -v ./...` 并交叉编译 3 个 `CGO_ENABLED=0` 静态二进制：
  - `build/go_server/win-amd64/tftf_server.exe`（PC 无头靶场与 Win64 客户端）
  - `build/go_server/android-arm64/libtftf_server.so`（Android ARM64 真机）
  - `build/go_server/android-x64/libtftf_server_x64.so`（MuMu 等 x86_64 模拟器原生运行，规避 Houdini 转译开销）
- `test_stage4_standalone.py` 拉起独立 Go 二进制跑完 19 项端到端接口回归（零 Legible 依赖）。

### 1.3 常见 Go 侧排坑技巧
- **Android 信号抢占问题**：Go 1.14+ 异步信号抢占在 Android 某些转译/低权限环境下易异常，`TftfProcess.java` 已统一注入 `GODEBUG=asyncpreemptoff=1`。
- **静态响应热覆盖**：修改 `Server/data/stat_modifiers.json` 或 `stat_mod_appears.json` 后，无需重跑 Legible 烘焙罐装 JSON，Go 服务端会在启动时自动把最新定义热叠加进 `GET__bcg_getLoginData*.json`。
- **剧情烘焙（特殊任务 / 新增章节）**：
  ```powershell
  $env:PYTHONIOENCODING = "utf-8"
  python tools/bake_legacy_stories.py
  ```
  脚本分 `progression` 与 `museum` 两批调用旧 Legible 烘焙进 `Server/data/stories_compiled/<qid>.{meta,board,dialogue}.json`（因为 `1.1.3`~`1.1.7` 等纪念版专属关卡仅在 `TFTF_EDITION=museum` 下可见）。

---

## 2. C# 角色技能修改与 PC 双轨靶场流

### 2.1 修改与单测门禁（< 3 秒）
1. 修改 `mono310/launcher/shell/Tftf/Skills/Bots/*Skill.cs` 或 `mono310/launcher/shell/TftfMain/UnitySkillBridge.cs`。
2. 同步拷贝到 `C:\tftf_nvme_cache\ShellProject\Assets\Plugins\Assembly-CSharp-firstpass\Tftf\Skills\Bots\` 或 `Assets\Scripts\Assembly-CSharp\TftfMain\`。
3. 运行静态质量门禁 + 纯 C# 逻辑单测：
   ```powershell
   $env:PYTHONIOENCODING = "utf-8"
   python tools/check_csharp_skills.py
   ```
   （当前基线：49 角色，431 passed / 0 failed）。

### 2.2 Win64 快编与无头靶场复验
1. 若改了 C# 技能代码，先重编 Win64 客户端（~25s）并执行 `jnistub.cs` 打桩。
2. 直接运行 PC 无头靶场（已切换为纯 Go `tftf_server.exe`，单剧本 ~20-30s）：
   ```powershell
   $env:PYTHONIOENCODING = "utf-8"
   python tools/run_pc_autotest.py --status
   python tools/run_pc_autotest.py --scenarios <scenario_name>
   ```
3. 如需肉眼观察动作/特效，使用 `--gui` 模式（通过交互式计划任务 `LaunchTFTF_GUI` 弹窗）。

---

## 3. Shader、视觉特效与场景包管理

### 3.1 `Shader310` 资源命名与同步规则
- 3.1.0 运行时通过 `ShaderFallback.Find(shaderName)` 按以下顺序查找：
  1. `TftfResources.FindBundleShader(name)`（9.2.0 原厂二进制 `cab-shaders92`）
  2. `Shader.Find(name)`
  3. `Resources.Load<Shader>("Shader310/" + Regex.Replace(name, "[^A-Za-z0-9]+", "_"))`
- 因此修改 `mono310/unity/shaders/EBBlur.shader`（对应 `Hidden/EB/Blur`）时，必须同步到：
  `C:\tftf_nvme_cache\ShellProject\Assets\Resources\Shader310\Hidden_EB_Blur.shader`
- `EBUIScreenCapture.shader` 同理同步到 `Hidden_EB_UIScreenCapture.shader`。

### 3.2 新增或切换战斗场景包
- 客户端 `TftfMuseumOverlay.cs` 会自动扫描设备 `<tftf>/museum_overlay/*.assetbundle` 按文件名 stem 挂载（如 `chicago_merged.assetbundle` -> `chicago_merged`）。
- 若新增大资源进 `tftf_payload/`（如 `museum_overlay/` 增删包或更新 `resources.bundle`），务必在 `tools/standalone/java/com/unity3d/player/UnityPlayerActivity.java` 递增 `EXPECTED_REV`，触发覆盖安装时自动重解（保留 `profiles/` 存档）。
- 仅修改 `Server/` 数据或 Go 服务端二进制时，无需动 `EXPECTED_REV`，`syncServerRev()` 会依据 APK 更新时间戳自动同步。

---

## 4. MuMu 模拟器只读日志排查命令集

MuMu ADB 地址固定为 `127.0.0.1:7555`（注意：未经用户指令严禁执行 `adb install`）：

```powershell
$adb = "E:\Agent\TFTF\toolchain\android-sdk\platform-tools\adb.exe"

# 1. 查看最近战斗加载的场景与结果
& $adb -s 127.0.0.1:7555 logcat -d | rg.exe -i "Level Started|Level Ended|Scene not found|museum overlay loaded|game_stats.*map" | Select-Object -Last 40

# 2. 查看 Go 服务端实时请求日志
& $adb -s 127.0.0.1:7555 shell "cat /sdcard/Android/data/com.tftf.revival/files/tftf/server.log" | Select-Object -Last 50

# 3. 查看崩溃堆栈（区分渲染/主线程与后台 P2P 线程）
& $adb -s 127.0.0.1:7555 logcat -b crash -d | Select-Object -Last 80
```

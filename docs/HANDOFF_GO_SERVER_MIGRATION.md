# 交接进度文档：Go 服务端替换 Legible 迁移蓝图

> 更新时间：2026-12-20  
> 目标仓库：`E:\Agent\TFTF-upstream`  
> 当前 APK 基线：`build/tftf-revival-1.0-standalone-arm64.apk`（`EXPECTED_SERVER_REV = v46-include-server-json`，已通过实机/模拟器验收，尚未 commit/push）

---

## 一、本阶段已完成并验收的成果（工作区待提交）

1. **成长版经济、多支线地图与难度曲线**（设计文档见 `docs/GROWTH_ECONOMY_DESIGN.md`）
   - 黄金配比对齐、真实多支线探索/全探索（`explored` / `mastered_quests`）与 40% 复刷基准。
   - ACT 3 & ACT 4 全部 21 张地图扩展为多支线并烘焙 3★/4★ 难度曲线（ACT 4 终关 4★ R5 满级，sig=50，Boss 威震天尊 sig=80）。
   - 剧情水晶里程碑掉落、5★ 碎片兑换价修正为 `10000`（20 次觉醒 = 1 颗水晶）、Bot Chips 分离至 `generic_bot_chip`。
   - 战斗扣血/KO 持久化（`.fakeserver-hp`）、修复/复活道具生效并实时推送 `BCGManager.update`。
   - **待发布前恢复**：`Server/data/custom_stories_index.json` 当前为测试方便设了 `"unlockAll": true`，正式发布前需改回 `false`。
2. **启动器与 UI 体验升级**
   - 启动器新增“切换小号”功能（`CyberLauncherView.java` + `UnityPlayerActivity.java`）。
   - **未拥有机器人黑白头像**：`TftfRosterHelper.cs` + `HeroPortrait.SetUnownedGrayscale` + `HeroesScreen.cs`（使用内置 `EBG/UI/BlendDesaturate` 着色器，排在已拥有角色之后，点击直接预览 3D 详情，实机已验通过）。
   - **道具栏原厂图标 & 机器人货币**：植入 `generic_bot_chip.png`，补全 `repair_kit`/`team_repair_kit`/`revive_kit`/`generic_bot_chip` 的图标与库存实时同步（实机已验通过）。
   - **端口彻底隔离**：游戏服 `18080`、ODR 静态服 `18090`（`TftfServer.cs`、`TftfStaticServer.cs`、`EB/Version.cs`、`Server/fakeserver.lbl`），可与逆向版 `8080/8090` 同时启动（实机已验通过）。
   - **极速打包管线**：`tools/build_standalone_1_0.py` 自动从最新 `Server/` 动态生成 `assets/tftf_server.zip`（含根目录 `.lbl`/`.json`、`data/`、`responses/`、`fixtures/`）。

---

## 二、为什么必须甩开 Legible

- **单线程解释器阻塞**：Android 上 `quest-active`（60 KB）和 `getUserData`（108 KB）单次序列化耗时高达 **6~8 秒**，直接饿死 `base/active` 导致进基地黑屏（被迫临时阉割了“进行中任务直进地图”功能）。
- **语法与复杂度枷锁**：`E_FUNCTION_TOO_LONG` 强制切碎普通查表函数、无默认参数、`return nothing` 隐蔽崩溃、手写 `jsonout.json_obj` 极其冗长。
- **总代码量不大**：`Server/` 生产 `.lbl` 仅 14 个文件约 12,280 行（去掉 `jsonout.lbl` 和冗余封装，Go 等价代码约 **4,000~5,000 行**）。

---

## 三、下一步核心方案：Go 独立二进制 + 绞杀者模式 4 阶段替换

### 3.1 架构边界（零侵入平替）
- **进程启动接口不变**：`TftfServer.cs` / `TftfProcess.java` 启动的独立原生可执行文件，Android 端编译为 `libtftf_server.so`（`GOOS=android GOARCH=arm64 CGO_ENABLED=0 go build`），Windows 端编译为 `tftf_server.exe`（`GOOS=windows GOARCH=amd64`），**2 秒交叉编译、无需 NDK、无需重编 Unity**。
- **完全兼容 6 个环境变量**：`HTTP_PORT`（默认 `18080`）、`LEGIBLE_BIND`（`127.0.0.1`）、`TFTF_TUTORIAL_BLOCKLIST`、`TFTF_ODR_DIR`、`TFTF_LOG_DIR`、`TFTF_EDITION`。
- **100% 兼容现有玩家存档格式**：直接读写 `TFTF_LOG_DIR` 下的 `.fakeserver-*` 文件，覆盖升级零丢档。

### 3.2 4 阶段平滑迁移路线（每阶段均可运行、可回归）

- **阶段 0（空壳 + 反向代理兜底）**
  - 新建 `server_go/`（标准库 `net/http` + `encoding/json` + `httputil.ReverseProxy`），零外部重依赖。
  - Go 监听 `127.0.0.1:18080`，未接管路由自动反向代理到临时跑在 `127.0.0.1:18081` 的 Legible。
  - 验证 Android ARM64 / Win64 编译脚本与 `build_standalone_1_0.py` 自动打包 `lib/arm64-v8a/libtftf_server.so`。
- **阶段 1（最高收益热路径：消灭 6~8 秒卡顿）**
  - Go 接管：存档读取、`/odr/get-manifest`（自动重写 `:8090 -> :18090`）、`/bcg/getLoginData`、`/bcg/getUserData`、`/quests/*`（含多支线探索、血量/KO 持久化）。
  - **顺手落地**：毫秒级恢复**“进行中任务绿标 + 点击故事直进地图”**（彻底消除 `base/active` 竞态黑屏）。
- **阶段 2（核心养成闭环）**
  - Go 接管：`gacha/*`（开水晶/觉醒/碎片/Bot Chips）、`upgrades/*`（升级/升阶）、`forging/*`（锻造）、`gamestore/*`（修复/复活道具与碎片换水晶）。
- **阶段 3（基地与突袭）**
  - Go 接管：`base/*`（同步落地 `docs/GROWTH_ECONOMY_DESIGN.md` 中的**基地 10 倍速产金与领金**）和 `raid/*`。
- **阶段 4（收尾卸载 Legible）**
  - Go 接管剩余小模块：`social`、`chat`、`ave`、`sharding`。
  - 全部切完后，删除代理逻辑、`liblegible.so`、`legible.exe` 与 `Server/*.lbl`，彻底告别 Legible。

---

## 四、给新会话的启动提示词（直接复制使用）

```text
请先阅读 @GEMINI.md 和 @docs/HANDOFF_GO_SERVER_MIGRATION.md 了解项目底座与当前进度。
我们现在正式启动「Go 独立二进制替换 Legible」工程，采用绞杀者模式分阶段推进：
请先检查本机 Go 工具链版本，然后设计并落地【阶段 0 + 阶段 1】：
1. 在 server_go/ 搭建 Go HTTP 服务（监听 18080，未迁移路由反向代理到 18081 的 Legible），验证 Android ARM64 (CGO_ENABLED=0) 与 Windows x64 交叉编译；
2. 优先把最慢的热路径（/odr/get-manifest、/bcg/getLoginData、/bcg/getUserData、/quests/*）迁到 Go，确保 100% 兼容现有 .fakeserver-* 存档；
3. 先给出阶段 0 的目录结构、接口对接改动点（TftfServer.cs / TftfProcess.java）和验证方案，等我确认后再动手写代码。
```

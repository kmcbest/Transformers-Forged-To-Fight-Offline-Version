# Custom Arena (`custom_arena`) 背景与编译机接线指南

## 1. 需求背景与方案取舍
- **用户需求**：玩家希望能够自己指定对手进行快速对战（省去 PVE 地图走格动画）。
- **为什么做「自定义竞技场」而不是「自定义地图」**：
  - 最初考虑过做一张“自定义 PVE 地图”，但进出战斗都要跑图，体验不如直接开打。
  - 原版竞技场入口（“激活竞技场比赛”）本身支持同时展示多张竞技场卡片，因此在 `LAN ARENA`（`arena_versus`）旁边新增第二张卡片 `custom_arena`（“自定义竞技场”）即可零新增弹窗 UI 落地。
- **为什么复用原生选人界面**：
  - 原版竞技场流程：进入竞技场 → 选己方 3 人 → 查找/选择 3 组敌方阵容 → 拖拽排阵看克制 → 连打 3 场。
  - 改造思路：**选完己方 3 人后，复用同一个原生选人界面再选 3 个敌方角色**，然后提交给本地 Go 服务端；返回 3 组敌方阵容时，**第 0 组固定为玩家刚选的 3 个角色**（第 1、2 组保持随机）。这样 100% 沿用原生头像、阵营/职业筛选、克制箭头与 3v3 连战结算，改动量最小。
- **范围边界**：仅在**纪念版**（`TFTF_EDITION=museum`）生效，不影响成长版与 `TftfAutotest` 靶场。

## 2. 本机已完成的底座（未经过 Go/Unity 编译）
1. **第二张竞技场卡片（纪念版）**
   - `Server/responses/GET__events_refresh_museum.json`：在 `events` 中新增 `_id: "custom_arena"`（`priority: 99`，名称“自定义竞技场”，3v3，`modes: ["pvp"]`）。
   - `Server/responses/GET__pvp_get-login-data.json`：在 `pvpUserData` 中补齐 `pid: "custom_arena"`。
   - `server_go/internal/gamedata/gamedata.go` & `server_go/internal/handlers/stage4_account.go`：`activeTeams` 中补齐 `custom_arena`。
2. **Go 服务端存储、API 与单测**
   - `server_go/internal/store/store.go`：`LoadCustomArenaOpponents` / `SaveCustomArenaOpponents`，持久化文件为 `.fakeserver-custom-arena`。
   - `server_go/internal/handlers/stage4_pvp_social.go`：
     - `POST /pvp/set-custom-opponents`（`{"opponents":["bid1","bid2","bid3"]}`，自动过滤不在 `RosterMap` 中的非法 BID，最多保留 3 名）。
     - `GET /pvp/get-custom-opponents`。
     - `POST /pvp/find-custom-match`（返回 3 组阵容，第 0 组固定为自定义敌方 3 人，第 1、2 组随机抽取）。
     - `/matches/activate-match/pvp_fight` 支持在 `pid="custom_arena"` 时按 `matchIndex` / `slot` 取对应自定义对手。
   - `server_go/internal/handlers/custom_arena_test.go`：Go 单测覆盖非法 BID 过滤、存取及第 0 组对手替换。
3. **C# 屏蔽局域网联机开关**
   - `mono310/launcher/shell/TftfMain/TftfArenaOnline.cs`：新增 `public static bool IsCustomArenaMode`（为 `true` 时跳过 P2P 搜索，右下角显示 `CUSTOM ARENA  -  LOCAL AI`）。
   - `mono310/launcher/shell/TftfMain/TftfNetGlue.cs`：`InterceptFightData` 在 `IsCustomArenaMode` 时直接返回 `false`，确保永远打本地 AI。

## 3. 编译机智能体接手清单（需 `ShellProject` + Unity + Go）
> 本机无 `ShellProject`、`Unity.exe` 和 `go.exe`，因此未修改反编译源码（严禁盲改）。请在编译机上按顺序完成：

1. **同步 C# 到 `ShellProject` 并跑基线验证**：
   - 将本轮改动的 C# 文件同步到 `C:\tftf_nvme_cache\ShellProject\Assets\...`（除了上面的 `TftfArenaOnline.cs` / `TftfNetGlue.cs`，同一工作区还包含了 `1.1.6`/`1.1.7` 趣味地图规则所需的 `TftfServer.cs`、`UnitySkillBridge.cs`、`TftfMuseumHacks.cs`）。
   - 在 `server_go` 运行单测并交叉编译：
     ```powershell
     $env:PYTHONIOENCODING = "utf-8"
     python tools/build_go_server.py --test
     ```
2. **识别 `custom_arena` 模式**（`PVPScreen.cs` / `PVPManager.cs`）：
   - 进入 `custom_arena` 卡片时置 `TftfArenaOnline.IsCustomArenaMode = true`；退出或进入 `arena_versus` 时置 `false`。
   - **坑点**：不屏蔽的话 `TftfArenaOnline` 会自动连 P2P 找人，`TftfNetGlue.InterceptFightData` 会拦截开战。
3. **复用原生选人界面实现“两步选人”**（`EditTeamModel.cs` / `PVPFlow.cs`）：
   - Step 1（选己方 3 人）点确认：暂存己方 3 人，不触发查找对手，改为重开同一选人界面并切标题为“选择敌方阵容”。
   - **坑点（允许镜像对战）**：Step 2 选敌方 3 人时，必须关闭 Step 1 的“已上阵排除”或“冷却中不可选”检查，否则玩家没法选镜像（如 G1 擎天柱 vs G1 擎天柱）。
   - Step 2（选敌方 3 人）点确认：调用 `POST http://127.0.0.1:18080/pvp/set-custom-opponents` 保存 3 个 `bid`，再放行原生查找对手流程。
4. **对齐原生 3v3 查找对手路由与 JSON schema**：
   - 抓包确认 `3.1.0` 客户端点击竞技场查找对手时的真实 HTTP 路径和响应字段名。
   - 将 `handleFindCustomMatch` 挂到真实路由上，按原版字段名封装 3 组敌方阵容，保证第 0 组（第一个阵容）就是玩家刚选的 3 个角色。
5. **（可选）同步补齐 `1.1.5` 前端选人过滤**：
   - 服务端已给 `1.1.5` 模块之战硬锁 `rodimusprime_gs_mp09` 并下发 `restrictions`；如实机选人 UI 仍允许拖入其他角色，可在 `EditTeamModel.cs` 中顺手按 `restrictions` 做前端过滤。
6. **回归检查**：
   - 补写/更新 `mono310/scripts/compat310.py` 补丁，保证重建 `ShellProject` 可复现。
   - 重编 Unity APK 与 Go 服务端后，分别实机验证 `LAN ARENA`（不受影响）、`custom_arena`（两步选人 + 镜像 + 3 场连打）以及 `1.1.1` / `1.1.3`–`1.1.7`。

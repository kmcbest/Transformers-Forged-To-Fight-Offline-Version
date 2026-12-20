# 新会话交接文档（2026-12-21 · Go 重构完成 & 画质/技能/场景收口）

- **仓库与分支**：`E:\Agent\TFTF-upstream`，当前分支 `kmcgo`（已推送至 `origin/kmcgo`）
- **最新 APK 产物**：`build/tftf-revival-1.0-standalone-arm64.apk`（1145.98 MB，v1/v2/v3 签名通过）
- **关联规范**：新会话请先阅读根目录 [GEMINI.md](../GEMINI.md) 与 [GO_SERVER_AND_CLIENT_WORKFLOW.md](GO_SERVER_AND_CLIENT_WORKFLOW.md)

---

## 1. 本轮已完成并验证的全部成果

### 1.1 纯 Go 独立服务端全面替代 Legible（Stages 0–4）
- `server_go/` 完整接管登录、名册、抽卡、基地领金（含 10x 金币与节点点击领取）、任务棋盘、突袭、PVP/同盟/聊天及 ODR 清单，**运行时零 Legible 依赖**。
- 交叉编译三端静态二进制（Win64 / Android ARM64 / Android x86_64），MuMu 上原生跑 x86_64 版本，响应速度从秒级降至 `0~2ms`。
- `UnityPlayerActivity.java` 改为按 APK `lastUpdateTime + versionCode` 自动刷新 `Server/`，彻底消除“忘改 `EXPECTED_SERVER_REV` 踩坑”。
- `getLoginData` 启动时自动热叠加 `Server/data/stat_modifiers.json` 与 `stat_mod_appears.json`，PC 无头靶场已全面切到纯 Go。
- `tools/test_stage4_standalone.py` **19/19 全绿**。

### 1.2 49 角色 C# 技能审计与批量修复
- 修复 14+ 个角色 C# 技能脚本（`Skywarp`、`Mirage`、`G1Optimus`、`Hound`、`Kickback`、`Thundercracker`、`UltraMagnus`、`G1Ironhide`、`Shockwave`、`G1Sideswipe`、`Motormaster`、`HotRod`、`Bludgeon`、`OptimusPrimal`、`Dinobot`、`Bonecrusher`、`G1Bumblebee`、`Soundwave`）及 `UnitySkillBridge.BotIsPhysicalRanged`（补齐 `bludgeon` / `kickback`）。
- 修复 `Server/data/stat_modifiers.json` 3 处异常定义（`chromia_bomb_direct_dmg`、`mirage_special_shield`、`megatron_rotf_passive_armor`）。
- `tools/check_csharp_skills.py`：**49 角色，431 passed / 0 failed**。
- Win64 无头靶场：`94/156` → **`116/156` PASS**（0 超时，25 个角色全绿）；剩余跳过/歧义/引擎受限项已全量记录在 [ZH_TO_CODE_AUDIT_REPORT.md](../ZH_TO_CODE_AUDIT_REPORT.md) 第 6 节。

### 1.3 纪念版任务修复与特殊任务烘焙（1.1.2–1.1.7）
- `tools/bake_legacy_stories.py` 分 `progression` + `museum` 两批烘焙了 `1.1.2`（六道轮回，dim=33，74 遭遇）及 `1.1.3`–`1.1.7`（纪念版特殊任务）到 `Server/data/stories_compiled/`。
- `server_go/internal/gamedata/quests.go` 新增 `normalizeMuseumBoard` 剥离纪念版敌人的 `_1s.._5s` 后缀，根治敌人变 `?`（8888 占位）与战前对手空白问题。
- `stage4_quests.go` / `stage4_account.go` 对齐 `special_karmasix` 与 `activeTeams`，解决特殊任务进不去图的问题。

### 1.4 视觉增强：冬季下雪 & UI 背景磨砂高斯模糊（实机验收通过）
- **冬季下雪**（`mono310/launcher/shell/TftfMain/TftfBaseSnowFx.cs`）：12/1/2 月自动开启，追踪 `GameboardManager.IsActiveBoardEnabled()` 与当前棋盘相机，同时覆盖**基地**与**任务地图**，进战斗自动关闭。
- **UI 背景重度磨砂模糊**：
  - 还原 6-pass 可分离高斯/盒式模糊着色器 `mono310/unity/shaders/EBBlur.shader`（已同步到 `ShellProject/Assets/Resources/Shader310/Hidden_EB_Blur.shader`）并调整 `EBUIScreenCapture.shader`。
  - 在 `C:\tftf_nvme_cache\ShellProject\Assets\Scripts\Assembly-CSharp\EB\Rendering\EBUIScreenCapture.cs` 中改为无条件执行 4-pass `GaussianTap9`（移除 `VerticalPixels > 0f` 跳过条件）。实机已确认背景磨砂效果达标。

### 1.5 战斗场景补齐与临时屏蔽（`karnak` / `mine`）
- 排查发现 `chicago_merged.assetbundle` 与 `hongkong_merged.assetbundle` 此前漏打进 ODR，导致客户端加载这两张图时自动回退成默认图 `karnak`。
- 已在 `tools/build_standalone_1_0.py` 将 `chicago_merged`、`hongkong_merged` 只读打包进 `museum_overlay/`，递增 `EXPECTED_REV = "920shaders-v35-arenas-chicago-hongkong"`，并同步补全 `OdrWadBuilder.cs`。
- 在 `server_go/internal/gamedata/raid.go`（`SanitizeArenaMap`）与 `quests.go`（`sanitizeBoardArenas`）中将尚未调优 Shader 的 `karnak` / `mine` 确定性重映射到 `chicago` / `hongkong` / `rust`。

---

## 2. 新会话待办优先级建议

1. **实机验收三张战斗场景（`chicago` / `hongkong` / `rust`）**：
   - 安装最新 `build/tftf-revival-1.0-standalone-arm64.apk` 后，实测三张战斗图画质与帧率；若 `rust` 有异常，只需把 `server_go/internal/gamedata/raid.go` 的 `allowedArenaLevels` 缩减为 `{"chicago", "hongkong"}` 即可。
2. **持久化 `EBUIScreenCapture.cs` 改动进 `compat310.py`**：
   - 当前无条件 4-pass 模糊改动直接写在 `C:\tftf_nvme_cache\ShellProject\Assets\Scripts\Assembly-CSharp\EB\Rendering\EBUIScreenCapture.cs` 中；若将来从头重跑 `compat310.py` 重建工程，需把该补丁补录进 `mono310/scripts/compat310.py`。
3. **继续收口剩余角色技能与 PC 靶场**：
   - 对照 [ZH_TO_CODE_AUDIT_REPORT.md](../ZH_TO_CODE_AUDIT_REPORT.md) 第 6 节逐一确认有歧义或待引擎桥接扩展的技能条目，推动 PC 无头靶场从 `116/156` 继续提升。
4. **体验优化（低优先）**：
   - 重登自动直接恢复到“已在打的地图”而无需重走选关/选人界面（当前进度节点与中途退出拦截已正常，仅缺启动直达体验）。
   - 后续有空再回头专项修复 `karnak` / `mine` 的 Shader，修好后放开 `allowedArenaLevels` 即可恢复全 5 图。

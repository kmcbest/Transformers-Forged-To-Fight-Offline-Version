# 会话交接文档（2026-12-27）：影武姬重做与原创 SP3 原版舞台接力引擎

## 1. 仓库基线与本会话状态

- **工作仓库**：`E:\Agent\TFTF-upstream`
- **当前分支**：`kmcgo`
- **已推送的本会话前置提交**：
  - `5248428a`：`feat(shadowstriker,social): Shadowstriker red blades, melee/stitched SP1-SP2 kitbash & alliance crash fix`
    - 影武姬双红刀恢复与方向校准、重击空手修复、变车接地与位置校准；
    - 影武姬阿尔茜待机 + 6 招近战连击 + 2 段缝合 SP1 + 4 段缝合 SP2（均已实机验收满意）；
    - 合并另一线程的盟战未启动 Mesh 防闪退修复（`TftfSocialGlue.cs`）。
- **本会话未提交改动（仅以下 3 个文件，切勿与其他线程工作区改动混提）**：
  1. `mono310/launcher/shell/TftfMain/TftfSp3RuntimeCompiler.cs`（已同步至 `C:\tftf_nvme_cache\ShellProject\Assets\Scripts\Assembly-CSharp\TftfMain\` 并完成 Unity ARM64 IL2CPP 编译 0 错误）
  2. `Server/data/sp3_scripts/shadowstriker_gs.json`（影武姬 4 段原创 SP3 接力剧本，已热推至 MuMu `127.0.0.1:7555`）
  3. `tools/push_sp3_script.py`（0.01 秒热推 SP3 剧本 JSON 到已安装 `com.tftf.revival.beta` 的 ADB 设备/模拟器）
- **最新内测包**：
  - `build/tftf-revival-1.0-standalone-arm64-beta.apk`（`com.tftf.revival.beta` / `TFTFBETA`，已内置最新 `TftfSp3StageRelay` 引擎，后续调影武姬 SP3 参数**无需再编 Unity 或重装 APK**）。

---

## 2. 本会话已完成的核心成果

### 2.1 影武姬（`shadowstriker_gs`）全套武器、拳脚与 S1/S2（已验收并 push）
- **资产包修复**（[tools/patch_shadowstriker_red_blades.py](../tools/patch_shadowstriker_red_blades.py) → `assets_custom/bundles/shadowstriker_gs.assetbundle`）：
  - 恢复影武姬自带两把红刀网格（`cha_shadowstriker_wpns_sword_left/right`）与自发光材质，挂载至 `leftdagger`/`rightdagger`（保持 `rightsword`/`leftsword` 为空槽，避免漂移重击 `move_heavy_drift_donut` 结束时自动亮刀）；
  - 校准双红刀 `m_BindPose[0]` 沿 `+Z_bone` 朝前伸出，并对左手红刀绕 `+Z_bone` 做 `180°` 刚体翻转使其与右手刃口对称；
  - 修正变车浮空与偏前：将 `Hips/transformed/Reference` 设为 `(0, -1.79, -2.77)`、`cha_shadowstriker_gs_01` 归零。
- **运行时配方**（[Server/data/runtime_kitbash.json](../Server/data/runtime_kitbash.json)）：
  - 远程投射物：`projectile_shadowstriker_blade` 独立克隆对象池替换 `projectile_drift_shuriken`；
  - 待机：`arcee_gs_deluxe2014` `char_idle`；
  - 近战连击：`M1←猩猩M1`、`L1←黄豹L1`、`L2←路障L2`、`L3←路障L1`、`L4←黄豹L4`、`M2←爵士L4`；
  - S1（2 段）：汽车大师 S2 第 3 段撞晕（`f=38..58`, `non_knockdown`）→ 电影擎天柱 S1 双红刀斩（`f=2..44`, `prop_renames -> leftdagger/rightdagger`）；
  - S2（4 段）：反冲 S2 前两段踢腿（`f=0..28`）→ 惊破天 S1 飞撞命中定身（`f=2..23`, `non_knockdown`, `kb=2`）→ 猩猩 S1 空中掏双红刀终结斩（`f=33..73`）。

### 2.2 原创 SP3「原版舞台接力引擎」（`TftfSp3StageRelay`）落地
在 [TftfSp3RuntimeCompiler.cs](../mono310/launcher/shell/TftfMain/TftfSp3RuntimeCompiler.cs) 中实现了 **方案 1（`relay_stages` 原版供体舞台接力）**，彻底解决手写坐标与 `PlayableGraph` 丢 `RootMotion` 导致双人“各动各的”的问题：
1. **100% 保留官方双人交互与电影机位**：依次实例化供体原版 `SpecialStagePrefab`，等待 `MatineeStage.PlayStageCoroutine` 异步就绪（`_donorReady` 状态，修复最初“一闪而过”），再按 30fps 步进快进至 `start_t` 完整累加原版 `RootMotion` 与双人接触位置，并同步 `StageCamera` + `CameraPosition/CameraRotation`（展厅与实战 100% 一致）。
2. **载具形态隐身供体跟随（解决变形不显示与姿态同步）**：
   - 打破 `PropsController.Reset(PropInitFlags.Gameplay)` 对 `transformed`（`InitFlags=8`）的禁用，变车期间强制 `SetActive(true)` 并脱离 `Hips` 挂载到舞台根节点（防镜像负缩放导致背面剔除）；
   - 自动克隆隐身供体 `transformed` 挂到 `_actor0` 的 `Hips` 下，用 `PlayableGraph` 同步采样供体原版载具 `Special_03` 剪辑，逐帧把供体 `COG` 世界位姿赋给影武姬跑车（自动扣除 `Reference` 偏移 `(-1.79, -2.77)`，并叠加 JSON 中的 `veh_pos_offset` / `veh_rot_offset`）。
3. **武器反手叠加（`props` / `prop_rot_offset`）**：在猩猩双砸段自动开启 `leftdagger`/`rightdagger` 并临时叠加 `[180, 0, 0]` 旋转，播完自动收刀还原。
4. **0.01 秒热推闭环**：修改 `Server/data/sp3_scripts/shadowstriker_gs.json` 后执行：
   ```powershell
   adb connect 127.0.0.1:7555
   Set-Location E:\Agent\TFTF-upstream; $env:PYTHONIOENCODING="utf-8"; python tools/push_sp3_script.py shadowstriker_gs com.tftf.revival.beta
   ```
   无需重启游戏、无需重打 APK，展厅再点一次 `SP3` 即可秒看新效果。

---

## 3. 当前影武姬 SP3 剧本状态与待收尾微调项

当前 [Server/data/sp3_scripts/shadowstriker_gs.json](../Server/data/sp3_scripts/shadowstriker_gs.json) 的 4 段编排：
1. **汽车大师 `3.55s ~ 5.60s`（`repeat: 1`）**：抓头撞 1 下 → `4.45s` 变跑车空中翻转砸落（`veh_rot_offset: [180, 0, 0]`，**实机已验证与汽车大师原版卡车下砸姿态 100% 一致**）。
2. **G1 威震天 `3.55s ~ 5.10s`（`repeat: 1`）**：落地无缝保持跑车压身磨轮胎（刚热推了 `veh_rot_offset: [-90, 0, 90]`、`veh_pos_offset: [0, 0.45, 0]` 以将车尾掉头 180° 成车头朝镜头并抬高车身，**待用户展厅实测确认**）。
3. **猩猩队长 `4.45s ~ 6.30s`（`repeat: 1`）**：站起抽出双红刀反手朝下（`prop_rot_offset: [180, 0, 0]`）狠捅两下。
4. **阿尔茜 `6.65s ~ 7.60s`（`repeat: 1`）**：跳过原版远景中枪镜头，直接进入最后的收尾 Pose（**待用户确认起止秒数是否顺滑**）。

---

## 4. 新会话接手后的下一步建议

1. **验收第 2 段（威震天磨轮胎）车头方向/高度 & 第 4 段（阿尔茜收尾）切入秒数**：
   - 如仍需微调，直接改 `Server/data/sp3_scripts/shadowstriker_gs.json` 并跑 `push_sp3_script.py` 0.01 秒热推即可；
2. **实战伤害配平验证**：
   - 当前 `TftfSp3StageRelay` 直接播 4 段原版舞台的 `MatineeHitEvent`，实战中需确认 4 段叠加总伤害比例（原版各段 `dp` 之和可能不为 `1.00`，如实战伤害偏高或偏低，可在 `TftfSp3StageRelay` 中按总段数缩放供体舞台的 `MatineeHitEvent.dp`）；
3. **（可选）修复影武姬重击头尾 0.5 秒翻车穿帮**：
   - 已通过慢放对比视频实锤：漂移重击 `move_heavy_drift_donut` 进出变车的头尾各 0.5 秒原版 `Hips` 会空中翻滚（漂移 36 块零件拆散变身看不出，影武姬一体车壳会跟着翻半圈）；后续可将影武姬重击里 `transformed` 显隐窗口头尾各收窄 3~4 帧消除；
4. **全部验收满意后**：
   - 重打最终 `--beta` 包（将最新 `shadowstriker_gs.json` 打包进 `assets/tftf_server.zip`）；
   - 按用户指令仅提交本会话相关文件（`TftfSp3RuntimeCompiler.cs`、`shadowstriker_gs.json`、`push_sp3_script.py` 及交接文档），严禁混入工作区其他线程的未提交文件。

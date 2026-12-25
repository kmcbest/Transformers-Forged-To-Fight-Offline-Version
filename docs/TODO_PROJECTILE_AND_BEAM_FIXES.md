# 战斗投射物与激光束表现修复待办

- **记录时间**：2026-12-25
- **适用分支**：`kmcgo`
- **背景**：基于真机 `com.tftf.revival` 拉回的运行态文件（`proj_movemap.txt`、`museum_overlay/moves.assetbundle`、`starsaber_gs_leader2014.assetbundle`、`blackout_cin_tf.assetbundle`）完成排查。

---

## 1. 已代码修复：史达（Star Saber）重击导弹未发射

### 根因
- 真机 `museum_overlay/starsaber_gs_leader2014.assetbundle` 中，`MoveSet` 已将 `Base.HeavyAttack` 的 `_name` 改为 `move_heavy_jetfire_shoot`，但 `_asset` 的 `m_PathID` 仍为 `4908036883554989015`。
- 该 PathID 在 3.1.0 原版 `base/assets/characters/moves.assetbundle` 中存在，对应 **`move_heavy_plane_donut`**。
- Unity 加载后 `moveInfo._asset != null`，导致直接反序列化了近战撞击招式 `move_heavy_plane_donut`（无 `ProjectileMoveEvent`），既未触发 `P_PROJ1`/`P38` 的 donor move 回退，也绕过了 `StarSaberSkill.OnOverrideMoveName` 对 `move_heavy_plane_donut` 的判断。

### 本次修复
- 已修改 `mono310/scripts/compat310.py` 的 `P_PROJ1`（`EB/MoveEditor/MoveSet.cs` 的 `LoadMove`）：
  - 当 `moveInfo._asset != null`、且 `moveInfo._name` 以 `move_` 开头并与 `moveInfo._asset.name` 不一致时，若 `TftfResources.ResolveDonorMove(base.gameObject.name, moveInfo._name)` 能查到**精确同名**的 donor `TextAsset`，则优先覆盖 `moveInfo._asset`。
  - 既保留所有短别名（`fire` / `explode` / `block`）与历史别名映射，又在正式战斗和技能展示（`TftfBotShowcase`）双场景生效。
- **编译机待办**：在编译机同步 `compat310.py` 重编 Unity 并出包验证史达重击导弹发射与命中效果。

---

## 2. 待办：眩晕（Blackout）S1 无飞行道具

### 真机核验结论
- 手机端 `proj_movemap.txt` 正常（已包含 `projectile_jetfire_sp1_bullet -> fire -> move_jetfire_sp1_bullet_fire`）。
- 手机端 `museum_overlay/blackout_cin_tf.assetbundle` 的 `MoveSet`（`move_blackout_special_01`）与 `PrefabLib`（`projectile_jetfire_sp1_bullet`）均完整。
- **直接原因**：`tools/build_standalone_1_0.py` 步骤 5a 优先嵌入了 `TFTF-blender/assets_redeco/moves.assetbundle`（979 条），覆盖了 `TFTF/assets_redeco/moves.assetbundle`（960 条）；而前者**缺失 Blackout 的全部 3 条招式**：
  1. `move_blackout_special_01`
  2. `move_blackout_heavy_bullet_fire`
  3. `move_blackout_heavy_bullet_explode`

### 修正思路（回家在编译机执行）
1. 从 `d:\Agent\tftf` 的 `ability-rework` 分支（及最新 `assets_redeco/moves.assetbundle`）合并上述 3 条 Blackout 招式到 `TFTF-blender/assets_redeco/moves.assetbundle`（或统一维护一份超集 `moves.assetbundle`，确保同时包含 Solus/Nautica 与 Blackout 全套招式）。
2. （可选加固）在 `tools/standalone/gen_proj_movemap.py` 中补充扫描 `museum_overlay/*.assetbundle`，让自定义投射物（如 `projectile_blackout_energy_bullet`）的 `fire`/`explode` 别名也自动进入 `proj_movemap.txt`。
3. 重新执行 `python tools/build_standalone_1_0.py` 出包（纯改资产无需重编 Unity），实机验收 Blackout S1 飞行道具。

---

## 3. 待办：激光束方向不对（黄蜂勇士 S1、天火 SP2）

### 已确认的共性特征与已排除项
- 两者实现完全同源：
  - **黄蜂勇士 S1**（`move_waspinator_special_01`）：`ParticleMoveEvent` 生成 `fx_p_laser_beam_waspinator`，`att=0`（`Self`），挂点 `ref/atr = character_model/Reference/Hips/Spine/Spine1/Neck/Head`（`t=1` Custom），`ro = (0, 350, 90)`、`s=1`（`Space.Local`）。
  - **天火 SP2**（`move_jetfire_special_02`）：`ParticleMoveEvent` 生成 `fx_p_jetfire_ironman_beam`，`att=0`（`Self`），挂点 `ref/atr = .../RightForeArmRoll` 与 `LeftForeArmRoll`（`t=1` Custom），`ro = (0, 270, 0)`、`s=1`（`Space.Local`）。
  - 两者子节点光束粒子均使用 **`ParticleSystemRenderer.renderMode = 1`（`StretchedBillboard`）**、`simSpace = 0`（Local）、`ShapeModule.enabled = False`、`startSpeed = 0.1~0.5`、`velocityScale = 0`、`lengthScale = 40~140`、`localRot` 绕 Y 轴 180°。
- **已排除项**：
  - `move_waspinator_special_01` 在 3.1.0 与 9.2.0 的 `moves` JSON **完全一致**，不是 `moves` 序列化格式差异。
  - 两个角色资产包均为原生 Unity `2020.3.31f1`，且 `Head` / `RightForeArmRoll` / `LeftForeArmRoll` 骨骼路径与 `ref`/`atr` 完全匹配。

### 修正思路（回家在编译机 + 实机执行）
1. **先抓实机现场数据（1 分钟定性）**：
   - 在正式战斗（分别测 P0 左侧 `Flipped=false` 与 P1 右侧 `Flipped=true`）及技能展示界面（`TftfBotShowcase`）各触发一次黄蜂勇士 S1 与天火 SP2，截屏记录光束实际偏转方向（反向 180° / 偏 90° / 朝天或朝镜头）。
   - 同时开启 `tftf/bot.on`（触发 `compat310.py` 的 `P63` `TftfBot.DiagSpawn`），核对 `fx_p_laser_beam_waspinator` / `fx_p_jetfire_ironman_beam` 实例化后的 `shader`、`rotation`、`lossyScale` 与 `ParticleSystem` 状态。
2. **重点排查 3 个切入点**：
   - **切入点 A（`PrefabMoveEvent.Spawn` + `AttachTransform`）**：核查 `PrefabMoveEvent.cs` 中先 `SetActive(true)` 再设 `transform.rotation`、再调用 `AttachTransform.Attach()` 与 `ParticleMoveEvent.cs` 的 `_particle.Simulate(0f, true, restart: true)` 顺序，以及 `AttachTransform.UpdateAttachment()` 在 `_flipped=true` 时 `GameplayUtils.ReflectRotation(..., ReflectionPlane.YZ)` 是否对 `Space.Local` 挂骨光束产生了多余翻转。
   - **切入点 B（Unity 2020 `StretchedBillboard` + `ShapeModule.enabled=false` + `startSpeed`）**：检查 3.1.0 运行时对象池复用（`ObjectPool`）或 `EB/Particle` 材质 Shader（`fx_m_laser_beam_purple_wasp`、`fx_m_jetfire_beam_red_a`）在 `resources.bundle` 中的实际绑定情况，确认是否为拉伸轴向或顶点着色器矩阵差异。
   - **切入点 C（同类光束全量回归）**：修复后一并抽检同机制光束招式（如 `move_kickback_special_01`、`move_shockwave_special_02`、`move_dinobot_special_02`、`move_blaster_special_02`），确保共性问题一次收口。

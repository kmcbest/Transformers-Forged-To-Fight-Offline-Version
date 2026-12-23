# 机器人展示界面“技能动作展示态”完整实现方案

> 适用仓库与分支：`TFTF-upstream` / `kmcgo`  
> 状态：设计已确认，待开发实施

---

## 一、背景与目标

在机器人详情展示界面（`CharacterDetailScreen`）中，原版仅支持站姿自动旋转与点击模型触发载具变形。此前在逆向工程版（`showcase2` 分支，commit `00a02f6b`）曾尝试通过修改角色 `.assetbundle` 强塞 `override_<Bot>_fight` 来播放攻击动作，但存在两个结构性硬伤：

1. **武器模型不显示**：展示界面默认加载的是 `blueprint.ModelID + "_lw"`（`eASSET_TYPE.CharacterLW` 轻量前端模型），缺少战斗武器 Prop 与完整战斗 `MoveSet`。
2. **改包维护成本高且易崩溃**：需要逐个 patch 角色 `.assetbundle`，且对自定义/重涂角色兼容性差。

在当前 Mono 3.10 正向源码工程下，我们可以**零修改任何 `.assetbundle`**，直接利用引擎原生 `TFormAssetManager` 加载完整战斗模型（`eASSET_TYPE.Character`）并复用 `MoveSequencer` + `PropsController` + `MoveSet`，实现带**完整武器拔插、粒子刀光、枪口火光、变形重击/大招、攻击音效与流畅五连**的高品质动作展示模式。

---

## 二、UI 入口与界面布局设计

### 1. 入口按钮位置

- **位置**：位于 `CharacterDetailScreen` **最右下角**（右侧“特殊攻击”列表正下方）。
- **选址原因**：
  - 左下角“锻造”正上方是“升级”按钮（`_upgradeHeroButtonContainer`）的动态槽位，未满级角色会产生遮挡冲突；
  - 右侧“特殊攻击”列表高度固定（最多 3 项），下方为永久安全空白区，且与“查看特殊攻击 → 预览动作”的视觉动线完全契合，横屏右手拇指点击最顺手。
- **显示条件**：仅对机器人显示，防御模组（`_heroData.IsTower()`）自动隐藏该按钮。
- **按钮样式**：采用原生 NGUI 组件（参考 `TftfArenaOnline.cs` 复用游戏 `Tecnica` 字体与半透明科幻底框/原版按钮样式），文案为“技能展示”（英文 `MOVESET` / `SHOWCASE`）。

### 2. 进入“技能展示态”后的界面布局

进入技能展示态后，隐藏原界面左右两侧全部属性/技能面板（记录原激活状态以便退出时精准恢复），在左右边缘展示紧凑的 NGUI 操作栏，中间留出 ≥75% 的宽阔 3D 展示舞台：

| 区域 | 按钮清单 | 说明 |
| :--- | :--- | :--- |
| **左上角（原版）** | `返回` 按钮（含安卓物理返回键） | 拦截返回事件：退出技能展示态并还原普通展示界面（再按一次才退回列表） |
| **顶部（原版）** | `<<` / `>>` 左右切人箭头 | 保留可用，允许在技能展示态下直接切换上一个/下一个机器人试招 |
| **左侧竖排（近战）** | `五连`、`L1`、`L2`、`L3`、`L4`、`M1`、`M2`、`重击` | `五连` 为标准 `M1 → L1 → L2 → L3 → M2` 连续演武 |
| **右侧竖排（远程/大招/视角）** | `R×3`、`SP1`、`SP2`、`慢放`、`复位` | `R×3` 为远程三连射；`慢放` 支持 `1× / 0.5× / 暂停` 循环切换；`复位` 一键还原标准朝向与镜头 |

---

## 三、核心技术架构（源码级零改包）

遵循当前仓库“独立模块置于 `mono310/launcher/shell/TftfMain/` + `mono310/scripts/compat310.py` 注入最小钩子”的规范：

### 1. 新增独立模块
- **`mono310/launcher/shell/TftfMain/TftfBotShowcase.cs`**（编译进 `Assembly-CSharp`）：
  - 挂载于 `CharacterDetailScreen` 所在 `GameObject` 上；
  - 负责入口按钮与展示态控制面板的 NGUI 动态构建与显隐切换；
  - 负责战斗模型加载/缓存/回收、动作状态机与连招队列调度、相机插值、角色朝向控制与位移归位。

### 2. 最小源码注入点（`mono310/scripts/compat310.py`）

1. **`CharacterDetailScreen.cs`**
   - `WindowEnter`：挂载/初始化 `TftfBotShowcase` 组件，按 `_heroData.IsTower()` 刷新入口按钮可见性。
   - `LoadCharacter`：若当前已处于技能展示态（例如通过 `<<`/`>>` 切人），`_lw` 加载完成后自动无缝切换为新角色的战斗模型。
   - `OnBackClicked`：头部拦截，若 `TftfBotShowcase.IsActive` 为真则仅退出展示态并 `return`，不关闭详情页。
   - `WindowExit` / `UnuseCharacter`：兜底调用 `TftfBotShowcase.Cleanup()`，确保战斗模型正确 `Unuse` 释放。
   - `AutoRotateCharacter`：循环内增加 `if (TftfBotShowcase.IsRotatingLocked(this)) { yield return null; continue; }` 或进入展示态时显式 `StopCoroutine("AutoRotateCharacter")`，确保仅玩家拖拽才旋转。
   - `OnDragCharacterRotator`：展示态下旋转目标指向当前激活的战斗模型（而不是被隐藏的 `_lw` 模型），并在玩家手动拖拽时标记打断任何正在进行的自动回正插值。

2. **`EB.MoveEditor/MoveSequencer.cs`**
   - 增加 `public bool ShowcaseMode;` 标记；
   - 在事件入队/执行处（`EnterMove` / `UpdateQueuedEvents`）对非白名单的纯战斗逻辑 `MoveEvent` 进行跳过，防止无 `PlayerController`/`BattleArbiter`/`Opponent` 时触发空引用或镜头异常。

3. **`TransformMoveEvent.cs`**
   - 在 `SetEnabled(bool enable, SequencerMode mode)` 中增加无 `PlayerController` 时的 fallback：
     ```csharp
     else if (_propsController != null)
     {
         _propsController.SetActive("transformed", enable, this);
         _propsController.SetActive("character_model", !enable, this);
     }
     ```
     确保依赖变形的重击和 SP1/SP2（如车形态冲撞、战机俯冲、野兽扑咬等）能够完整切换载具形态。

4. **`ProjectileMoveEvent.cs` / `Projectile.cs`（弹道实发射增强）**
   - 对 `Player == null` 分支增加判空保护，展示态发射的远程激光/炮弹/导弹按角色正前方直线飞出并在到达设定距离或超时（约 `1.2s~1.5s`）后自动回收销毁，避免报错或残留。

---

## 四、战斗模型加载与生命周期管理

### 1. 模型切换流程
- **普通展示态**：保持原版 `CharacterWorldLoader` 加载的 `blueprint.ModelID + "_lw"`（`eASSET_TYPE.CharacterLW`），原有自动旋转与点击模型变形 100% 不受影响。
- **进入技能展示态**：
  1. 隐藏原 `_character`（`_lw` 实例）；
  2. 显示 `_loadingSpinner`，调用：
     ```csharp
     TFormAssetManager.Instance.LoadAndUse(
         _heroData.blueprint.ModelID,
         TFormAssetManager.eASSET_TYPE.Character,
         spawnPos, spawnRot, worldTransform, onFightModelLoaded);
     ```
  3. 加载完成后关闭 `_loadingSpinner`，对齐缩放（复用原版 `HeightToHeightScale` / `BaseBounds` 口径）并初始化战斗模型：
     - 禁用战斗状态机与受击逻辑：`PlayerController.enabled = false`（及 `CharacterDamage` / 战斗 `Collider` 禁用，避免无 `BattleArbiter` 报错）；
     - 道具初始化：`PropsController.Reset(PropInitFlags.Gameplay)`；
     - 招式事件驱动：`MoveSequencer.ShowcaseMode = true; MoveSequencer.Init(animator, SequencerMode.Runtime, PreAllocationOptions.Normal);`；
     - 动画器设置：`animator.applyRootMotion = false;` 并切至 `Idle`；
     - 音效就绪：`CharacterAudio` 保持激活以支持 `CharacterAudioMoveEvent`。

### 2. 退出与切人清理
- 退出技能展示态或切换角色/离开界面时：
  1. 停止当前连招协程，`MoveSequencer.StopAll()`，`PropsController.HideAll(this)`；
  2. 通过 `TFormAssetManager.Instance.Unuse(modelId, fightGo, TFormAssetManager.eASSET_TYPE.Character)` 规范回收战斗模型；
  3. 恢复原 `_lw` 模型激活状态、还原左右 UI 面板、平滑恢复默认相机位置并重启 `AutoRotateCharacter`。

---

## 五、相机、朝向与重击/大招位移策略

针对近战重击（`HeavyAttack`）与部分大招（`SP1`/`SP2`）骨骼动画自带明显向前扑出曲线的特点，采用分级相机与强制正右朝向保护，彻底避免模型冲出屏幕或穿模糊脸：

### 1. 常规技能展示态（默认状态）
- **默认朝向**：**标准正右方**（平行于屏幕 X 轴向右），而不是斜 45° 面向镜头；
- **常规展示镜头**：平滑拉远至原展示距离的约 **`1.25×`**，同时将取景框中心略微右移（让角色位于屏幕中偏左约 38%~42% 处），给右侧出拳、挥剑与激光飞行预留充足的横向舞台空间；
- **自由旋转**：玩家可随时拖动模型 360° 旋转，从任意角度观察 `L1~L4`、`M1~M2`、`五连` 等动作细节。

### 2. 重击（`HeavyAttack`）与大招（`SP1` / `SP2`）专项保护
当玩家点击 **重击**、**SP1** 或 **SP2** 时：
1. **强制平滑回正到标准面向右方**：约 `0.12s` 快速插值转回正右方（避免玩家刚把角色转到斜角时发动重击直接冲向镜头近裁面）；
2. **镜头自动再拉远一档**：通过 `TweenCamera` 平滑推远至广角展示档（约原展示距离的 **`1.50×`**，并配合略微右移焦点，具体参数实机微调），确保大幅度前扑、冲锋、飞弹与光束完整收进画框；
3. **位移控制**：
   - 通过 `MoveEvent` 白名单屏蔽战斗代码驱动的无阻挡滑步（`SlideMoveEvent`、`PlayerVelocityMoveEvent`）；
   - **保留骨骼自身的前扑爆发力**，待动作播完回到 `Idle` 后，模型位置平滑归位原点，镜头平滑回落至常规展示档（`1.25×`）。
   - 若播放期间玩家主动拖动旋转，不强行抢夺玩家拖拽控制权。

### 3. 「复位视角」按钮
- 随时一键将角色平滑转回“标准正右方 + 原点位置”，并将镜头复位至常规展示焦距（`1.25×`）。

---

## 六、动作状态表、连招队列与事件白名单

### 1. 动画状态名（源自 `PlayerController.AnimStates`）

| 按钮 | 对应 Animator State Hash | 播放模式 |
| :--- | :--- | :--- |
| 待机 | `Idle` | 默认循环 |
| `L1` ~ `L4` | `LightAttack01` ~ `LightAttack04` | 单段播放，播完自动回 `Idle` |
| `M1` / `M2` | `MediumAttack01` / `MediumAttack02` | 单段播放，播完自动回 `Idle` |
| `重击` | `HeavyAttack` | 回正右方 + 广角拉远，播完归位回 `Idle` |
| `R×3` | `RangedAttack01` → `RangedAttack02` → `RangedAttack03` | 按 `normalizedTime >= 0.80f` 自动顺滑串播 |
| `五连` | `MediumAttack01` → `LightAttack01` → `LightAttack02` → `LightAttack03` → `MediumAttack02` | 按 `normalizedTime >= 0.78f` 自动 `CrossFade` 串播 |
| `SP1` / `SP2` | `SpecialAttack01` / `SpecialAttack02` | 回正右方 + 广角拉远，播完归位回 `Idle` |

> **连招触发机制**：不再采用旧逆向版硬编码毫秒延迟的方式，而是每帧读取 `animator.GetCurrentAnimatorStateInfo(0).normalizedTime`（并兼容 `slow-mo` 慢放倍率），确保不同帧率、不同慢放倍率下都能丝滑衔接且不截断尾帧。任意时刻点击新动作立即打断旧队列、`MoveSequencer.StopAll()` 并重置道具后切换新招。

### 2. `MoveSequencer` 展示态事件过滤清单

- **放行（视觉/道具/音效核心）**：
  - 道具武器：`PropMoveEvent`、`PropInstanceMoveEvent`、`PropScaleMoveEvent`、`PlayPropAnimatorStateMoveEvent`、`ResetPropsMoveEvent`、`PlayerVisibilityMoveEvent`
  - 粒子与光效：`ParticleMoveEvent`、`RBParticleMoveEvent`、`TrailMoveEvent`、`LightMoveEvent`、`PrefabMoveEvent`
  - 音效：`CharacterAudioMoveEvent`、`PlayAudioMoveEvent`
  - 变形：`TransformMoveEvent`（走展示态 `PropsController` fallback）
  - 远程弹道：`ProjectileMoveEvent`（配合判空保护与自动销毁）
- **屏蔽（纯战斗逻辑/防报错防黑屏）**：
  - `HitMoveEvent`、`ActionFlagsMoveEvent`、`AttackWindowMoveEvent`、`AttackImmunityMoveEvent`、`InvulnerabilityMoveEvent`
  - `SlideMoveEvent`、`PlayerVelocityMoveEvent`
  - `CameraShakeMoveEvent`、`TimeScaleMoveEvent`、`SpecialVignetteMoveEvent`、`SpecialColorTintMoveEvent`、`PostFx*`

---

## 七、分阶段实施与实机验收清单

### Phase 1（核心可用闭环）
- [ ] 新建 `mono310/launcher/shell/TftfMain/TftfBotShowcase.cs`
- [ ] 在 `mono310/scripts/compat310.py` 接入 `CharacterDetailScreen`、`MoveSequencer`、`TransformMoveEvent` 钩子
- [ ] 实现最右下角入口按钮、展示态左右 NGUI 动作栏、战斗模型无缝切换与回收
- [ ] 实现 `L1~L4`、`M1~M2`、`重击`、`R×3`、`SP1`、`SP2`、`五连` 播放与队列衔接
- [ ] 实现“常规 `1.25×` 正右方 / 重击与大招平滑回正右方 + `1.50×` 广角拉远 / 返回键拦截还原”

### Phase 2（体验打磨增强）
- [ ] 实现 `1× / 0.5× / 暂停` 慢放定格（同步 `animator.speed`、`MoveSequencer.SetSpeed` 与粒子速度）
- [ ] 完善 `ProjectileMoveEvent` 展示态判空，实现远程光束/导弹真实射出与自动回收
- [ ] 实机微调各体型角色（小型/常规/大体型/合体金刚）的展示焦距倍率与偏移量

### 实机验收 Checklist
1. **入口与兼容**：满级/未满级/未拥有角色右下角按钮位置稳定无遮挡；防御模组不显示入口按钮。
2. **武器与特效**：拔枪、亮剑、近战刀光、枪口火光、攻击音效均正常触发；变形重击/SP 技（如擎天柱、钢锁、大黄蜂等）载具切换正常。
3. **视角与边界**：拖拽旋转后触发“重击”或“SP1/SP2”，能平滑回正至标准正右方并拉远镜头，角色不冲出屏幕、不糊脸；动作结束后平滑归位。
4. **全角色覆盖**：抽测官方常规角色、飞行/野兽变形角色、大体型角色、博物馆自制/重涂角色（如艾丽塔、克劳莉娅、救生索、莽撞、打击等）均无崩溃或空引用日志。
5. **切换与内存**：展示态下连续点击 `<<` / `>>` 切换 10+ 角色并反复进出展示态，确认无残留模型、无内存异常上涨、返回按钮行为符合预期。

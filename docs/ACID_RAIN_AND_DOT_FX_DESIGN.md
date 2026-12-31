# 纯代码酸雨天气与酸液 DoT 特效设计方案

> 状态：仅设计文档（暂未实现）
> 参考基线：[`mono310/launcher/shell/TftfMain/TftfBaseSnowFx.cs`](../mono310/launcher/shell/TftfMain/TftfBaseSnowFx.cs)

## 1. 背景与目标

- 需求：角色释放 SP3 结束后，战斗场景内触发全屏酸雨特效，包含斜落雨丝、地面溅水涟漪、以及雨点打在场内角色身上的溅射效果。
- 约束：沿用 `TftfBaseSnowFx.cs` 的纯 C# 代码方案，**不新增 Unity Prefab，不新增外部贴图资源**，运行时通过 `new Texture2D(...)` 生成贴图并使用 `ShaderFallback.Find("Particles/Alpha Blended")`（兜底 `Additive`）。

## 2. 酸雨特效架构（方案 2：伪碰撞零物理开销）

在 `mono310/launcher/shell/TftfMain/` 新增 `TftfCombatWeatherFx.cs`（`MonoBehaviour` 单例，`DontDestroyOnLoad`），挂载 4 组纯代码 `ParticleSystem`：

| 图层 | 数量上限 | 渲染模式 | 运行时贴图 | 作用与跟随策略 |
| :--- | :--- | :--- | :--- | :--- |
| `AcidRain_Far` | ~160 | `StretchedBillboard` | 竖长渐变亮线（`8x64`） | 中远景细雨，随战斗主相机前上方移动 |
| `AcidRain_Near` | ~60 | `StretchedBillboard` | 竖长渐变亮线（`8x64`） | 近景较粗高亮斜雨，营造景深与速度感 |
| `AcidRain_GroundSplash` | ~60 | `HorizontalBillboard` | 环形涟漪（`32x32`） | 贴地 `y ≈ 0.05`，覆盖两机与相机视锥下方，由小变大渐隐 |
| `AcidRain_BotSplash_P0/P1` | 每人 ~18 | `Billboard` | 柔和圆点（`16x16`） | 跟随场内两名角色 `transform.position` 头肩偏移（`y ≈ 2.2~2.8`），向上/外微弹模拟雨滴打在机甲表面炸开 |

### 2.1 视觉参数建议
- 颜色基调：荧光黄绿酸蚀感，如主色 `Color(0.62f, 1.0f, 0.25f)`，涟漪偏暗绿 `Color(0.45f, 0.90f, 0.18f)`。
- 风向倾角：`velocityOverLifetime`（World 空间）给负 `y` 高速下落（如 `-18 ~ -26`）+ 轻微斜向 `x` 分量（如 `-2.5 ~ -4.5`），让 `StretchedBillboard` 自动拉出斜向雨丝。
- 渲染层同步：复用 `TftfBaseSnowFx.PickVisibleLayer(cam)`，防止因战斗相机 `cullingMask` 不匹配导致不渲染。

### 2.2 触发与生命周期收口
- **触发入口**：[`UnitySkillBridge.cs`](../mono310/launcher/shell/TftfMain/UnitySkillBridge.cs) 的 `OnSpecialState(PlayerController pc, int spLevel, bool entered)`：
  - 当 `spLevel == 3 && !entered` 且对应技能请求开启天气时，调用 `TftfCombatWeatherFx.StartAcidRain(durationSec)`。
- **自动关闭与清理**：
  - `durationSec` 到期后淡出（`StopEmitting`），残留粒子自然播完。
  - `BattleArbiter.Instance == null` 或角色退场/换场景时立即 `StopEmittingAndClear()`。
  - 若持续期间再次进入任一方 SP3 过场，按需暂停或隐藏，避免穿帮。

### 2.3 为什么不用真物理碰撞
- 角色模型为 `SkinnedMeshRenderer` 骨骼动画，且自带战斗受击盒/空气墙；开启 `ParticleSystem.Collision (World)` 既吃移动端性能，又容易在空气墙上悬空炸开。
- 方案 2 直接追踪 `PlayerController.transform.position` 头肩区域喷射小水花，冲刺/击飞/跳起都能紧贴跟随，开销接近 0。
- *后续备选*：若实机仍需要“雨滴碰到身体瞬间消失”，可在双角色挂简单 `CapsuleCollider(isTrigger = true)`（专属空 Layer）并接入 `ParticleSystem.trigger`（`inside = Kill`）。

## 3. 酸液（Acid）DoT 角色身上特效现状核查

经查仓库当前配置与代码：

1. **当前所有 `acid` 修饰器底层均复用 `dmg_burn`**（`Server/data/stat_modifiers.json`）：
   - `mixmaster_ranged_acid` → `"t": "dmg_burn"`（`appr_mixmaster_ranged_acid`，UI 图标 `\ue41d`，黄绿色 `#84CC16`）
   - `mixmaster_sp1_acid` → `"t": "dmg_burn"`（`appr_mixmaster_sp1_acid`，UI 图标 `\ue41d`，黄绿色 `#84CC16`）
   - `mixmaster_sp3_acid` → `"t": "dmg_burn"`（`appr_mixmaster_sp3_acid`，UI 图标 `\ue41d`，黄绿色 `#84CC16`）
   - `optimusprime_sg_cycle_acid` → `"t": "dmg_burn"`（`appr_optimusprime_sg_acid`，UI 图标 `\ue524`，红色 `#EF4444`）
   - `optimusprime_sg_sp1_acid` → `"t": "dmg_burn"`（`appr_optimusprime_sg_sp1_acid`，UI 图标 `\ue524`，红色 `#EF4444`）

2. **角色身上的 DoT 特效由 `UnitySkillBridge.cs` 按 `BuffType` 驱动**：
   - `ToggleStatusMove` 仅监听 4 个状态：`dmg_bleed` → `status_bleed`、`dmg_burn` → `status_burn`、`dmg_shock` → `status_shock`、`unstoppable` → `status_unstoppable`。
   - **代码库中不存在 `status_acid`**，也没有独立的 `dmg_acid` 底层 Buff 类型。
   - **实际表现**：目前搅拌者/SG 擎天柱挂上酸液后，UI Buff 图标会显示“酸液/强酸”（搅拌者为绿火 `#84CC16`，SG 擎天柱目前甚至还是红火 `#EF4444`），但**角色 3D 身上播的是燃烧（`status_burn`）火焰特效**。

### 3.1 酸液身上特效后续优化建议（同样纯代码、不改 `moves.assetbundle`）
- **不要硬改 `t` 为 `dmg_acid`**：客户端原版结算仅原生识别 `dmg_bleed` / `dmg_burn` / `dmg_shock`。
- **推荐在 `UnitySkillBridge.cs` 中按 `ModifierId`（包含 `"acid"`）识别**：
  - 当目标身上存在含 `"acid"` 的 `dmg_burn` 时，屏蔽其 `status_burn` 红火特效（除非同时存在真正的燃烧 Debuff）；
  - 改为激活一个纯代码 **Acid 腐蚀特效粒子**（黄绿色上升酸雾 + 少量向下滴落的腐蚀液珠，跟随角色中心/躯干高度）。
- **顺手修正**：`appr_optimusprime_sg_acid` 与 `appr_optimusprime_sg_sp1_acid` 的图标/颜色目前为红色 `\ue524` / `#EF4444`，后续可统一对齐搅拌者的酸液绿 `\ue41d` / `#84CC16`（或专用颜色）。

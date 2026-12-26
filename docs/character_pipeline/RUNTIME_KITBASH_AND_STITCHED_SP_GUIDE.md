# 正向工程运行时借招、克隆染色与多段特殊技缝合实战指南

> 沉淀自火翼星（`novastar_gs`）零改包全套自定义（亮黄风刃子弹 + 枪口精准对齐 + 6 供体拳脚重编 + 喷气机/铁皮/爵士双段 SP1 缝合 + 爵士/红蜘蛛五段 SP2 缝合）实机验收经验。

---

## 一、架构总览（零改 AssetBundle、实战与展厅 100% 统一）

正向工程将“3D 身体模型（`.assetbundle`）”与“招式/投射物/特效逻辑”彻底解耦。凡标准人形骨架角色之间的：
- 换子弹、换枪口/命中特效，且**独立染色不污染原供体**；
- 动态校准枪口挂载骨骼与局部偏移；
- 跨槽位替换普攻拳脚（如 `M1 ← 大黄蜂 L4`、`L3 ← 斗擎 M2`）；
- **多段跨角色特殊技无缝缝合**（如 `喷气机 S2 飞踩 + 铁皮 S2 开枪轰飞（爵士 S2 亮黄冲击波）`、`爵士 S1 倒立旋风腿 3 击 + 红蜘蛛 S2 肩撞空落踩 2 击`）；

均**无需拆改任何 `.assetbundle`**、无需 Blender 烘焙动画，全部由以下 3 个文件驱动：
1. [TftfRuntimeKitbash.cs](../../mono310/launcher/shell/TftfMain/TftfRuntimeKitbash.cs)：加载供体 Prefab 原型并注册 `PrefabLib`、克隆染色投射物池、克隆 `AnimatorOverrideController` 跨槽位换动作、运行时切片合并多段 `MoveData` JSON 并重建事件池；
2. [TftfStitchedMovePlayer.cs](../../mono310/launcher/shell/TftfMain/TftfStitchedMovePlayer.cs)：基于 Unity `PlayableGraph` + `AnimationMixerPlayable` 的运行时多段动画缝合播放器，自动跟随 `animator.speed`（兼容展示界面 `0.5×`/`0.2×` 慢放与暂停）；
3. [runtime_kitbash.json](../../Server/data/runtime_kitbash.json)：纯数据驱动配置，修改参数后仅需 30 秒重打 APK（无需重编 Unity）。

---

## 二、`runtime_kitbash.json` 核心配置段说明

| 配置段 | 作用 | 关键字段 |
| :--- | :--- | :--- |
| `donors` | 预加载的供体**真实模型资源名**列表 | 注意填资源名（如 `starscream_gs`），不要填图鉴 BID（如 `fte_stars_gs_t3`） |
| `prefab_clones` | 克隆供体特效/投射物到独立对象池并染色，不污染供体 | `name`, `source`, `tint` (`#RRGGBB`), `emissive_boost`, `amount`, `sub_prefab_swaps` |
| `prefab_swaps` | 批量替换角色原有 `MoveEvent` 的 `PrefabName` | `{"原预制体名": "新预制体名"}` |
| `event_overrides` | 覆写匹配招式事件的挂载骨骼、局部坐标、朝向空间 | `move_match`, `prefab_match`, `ref_type`, `ref_path`, `pos_space`, `pos_offset`, `rot_space`, `rot_offset` |
| `move_swaps` | 跨角色/跨槽位借招与换动作 | `donor`, `target_anim_match`, `donor_anim_match`；省略 `donor_move` 时为纯换动作 |
| `stitched_moves` | 运行时多段特殊技动画 + `MoveData` JSON 缝合 | `anim_state`, `target_anim_match`, `base_donor`, `base_donor_anim_match`, `move_name`, `attack_level`, `blend_frames`, `segments[]` |

`stitched_moves[].segments[]` 支持的段级精细参数：
- `start_frame` / `end_frame`：按 30 FPS 截取该供体动画与事件的起止帧；
- `non_knockdown` / `hit_stun` / `knockback`：将前段终结技强改为原地大硬直真连（`db=false, hr=HitReactionMediumLeftHigh`）；
- `non_finisher_kb`：仅缩小该段非终结击（`db=false`）的击退（如红蜘蛛肩撞 `kb: 8 -> 2`），防止把对手撞太远导致末击空落踩打空；
- `slide_to_target` / `slide_extend_before`：将 `SlideMoveEvent` 强制改为自动追踪对手（`tt=true`）并提前延伸追踪帧数；
- `hit_radius` / `hit_angle`：放宽 `HitMoveEvent.di` 的命中半径与判定角度；
- `prop_renames`：跨角色重定向武器道具名（如 `{"gun": "rightPistol"}`）；
- `prefab_swaps` / `exclude_prefabs`：段内替换子弹/火光或剔除供体专属多余特效（如喷气机/红蜘蛛腿部喷火）。

---

## 三、九大血泪踩坑铁律（必读，严禁重蹈覆辙！）

### 铁律 1：子特效藏在投射物自身的 `PrefabLib` 里，查找必须递归
- **现象**：克隆风刃子弹时，`fx_p_noise_wave_projectile`（飞行波纹）和 `fx_p_blue_projectile_impact`（命中爆炸）报 `source not found`，导致枪口有火光但子弹隐形。
- **根因**：飞行/爆炸子特效挂在 **`projectile_windblade_bullet` 自己的 `PrefabLib`** 内，而非角色根节点 `windblade_gs` 的 `PrefabLib`。
- **正解**：`FindPrefabInGo` 必须递归遍历 `PrefabList` 中每个 `item.Prefab` 内部的嵌套 `PrefabLib`（带 `visited` 防环），且克隆投射物后通过 `new TextAsset(patchedJson)` 替换其内部 `MoveSet._moves[i]._asset` 中的子特效名再注册对象池。

### 铁律 2：自带色底贴图染色必须做 RGB 通道补偿（防黄变绿）
- **现象**：给风刃波纹（`fx_p_noise_wave_projectile`）染 `#FFEE22` 后呈现出荧光绿，而枪口火焰和爵士冲击波却是正亮黄。
- **根因**：风刃波纹贴图本身烘烤了青蓝色底（`R≈0.25, G≈0.85, B≈1.0`），与亮黄 `(1.0, 0.93, 0.13)` 相乘后变成 `R低 G高 B低` 的荧光绿；枪口火焰与爵士 `fx_m_jazz_blast_*` 则是灰度/暖金底。
- **正解**：给青/蓝底贴图调亮黄色时，必须用**暖橙补偿色**压低绿通道、拉高红通道（如 `#FF4400` + `emissive_boost: 2.6`），再实机对照枪口火焰微调。

### 铁律 3：供体未覆写基底槽位时必须回退取 `Key` 剪辑 (`dv ?? dk`)
- **现象**：借用电影擎天柱（`optimusprime_cin_tf`）`M2` 等直接使用基底 `brawler` 控制器的招式时，供体 `AnimatorOverrideController` 中该槽位 `Value == null`。
- **正解**：查找供体剪辑时统一取 `AnimationClip eff = dv != null ? dv : dk;`，绝不可过滤掉 `dv == null`。

### 铁律 4：普攻拳脚跨槽位借动作一律“只换剪辑、不换 `MoveInfo`”
- **现象**：若把大黄蜂 `L4`（终结击）或斗擎 `M2`（重击）的 `MoveData` 直接替换到 `M1` 或 `L3`，会导致 `AttackLevel` 轻重击错乱或中途触发终结击倒打断五连。
- **正解**：普攻 `L1~L4`/`M1~M2` 命中帧基本全在 `f=4..5`，在 `move_swaps` 中**省略 `donor_move`** 仅替换 `AnimationClip`，既 100% 呈现供体动作，又完好保留原生轻/重击伤害等级与连段取消窗口。

### 铁律 5：枪口火焰绑手骨，特殊技子弹必须避开 `CollisionPointOffset` 穿模判空坑
- **现象**：普通枪口火焰绑 `LeftHand/RightHand` 局部枪口中心（按武器网格前端顶点实测，如火翼星 `(-2.72, ±0.14, 0.84)`）严丝合缝；但把爵士 S2 子弹（`projectile_jazz_sp2_bullet`）也绑到 `RightHand` 或 `Root (0, 6.2, +1.0)` 后，近身/墙角 90% 射不出子弹，只有中场拉开 8 米才能射出。
- **根因**：`projectile_jazz_sp2_bullet` 自带 **`CollisionPointOffset = (0, 0, +4.0)`**！生成点放在 `+1.0` 时，第 0 帧碰撞点直接出现在角色前方 **5 米**处，近身时已超过对手中心，被 `Projectile.DetectPlayerCollision` 当场判定 `Miss` 瞬间回收！官方原版爵士 S2 专门把生成点写在 **`Root (0, 4.61, -2.05)`** 就是为了抵消 `+4.0`。
- **正解**：
  - 枪口火焰 `ParticleMoveEvent` 绑手骨局部枪口坐标；
  - 特殊技投射物 `ProjectileMoveEvent` 锚定在 **`Root` 中轴平面（`X=0`）**，并先查目标投射物预制体的 `CollisionPointOffset.z`，将 `pos_offset.z` 设为 `1.5 - CollisionPointOffset.z`（如爵士 S2 弹设 `-2.5`），保证贴脸、墙角、中远距离 100% 必出必中。

### 铁律 6：供体名必须是真实 3D 资源模型名，而非图鉴 BID
- **现象**：填 `fte_stars_gs_t3` 导致 SP2 红蜘蛛段加载静默失败、爵士旋风腿播完卡死。
- **正解**：对照 `server_go/internal/gamedata/hero_details.go` 的映射表（如 `fte_stars_gs_t3 -> starscream_gs`），`donors` 与 `stitched_moves` 中一律填真实 AssetBundle/Prefab 资源名。

### 铁律 7：多段 `MoveData` 合并必须重排全局唯一事件 `id` 与伤害权重
- **现象**：合并喷气机 S2 + 铁皮 S2 后 SP1 子弹消失；合并爵士 S1 + 红蜘蛛 S2 后，明明把第 3 击改成 `db=false`，实战第 3 击依然把对手击倒。
- **根因**：`MoveInfo.SetupPools()` 直接执行 `_eventPools[moveEvent.ID] = pool`。两段供体各自都有 `id = 0..N`，合并后后段事件 `id` 直接**覆写**了前段或彼此撞车，导致 SP1 子弹事件池被顶掉、SP2 第 3 击被第 5 击的击倒池覆写！
- **正解**：合并完 `mergedEvents` 后，必须统一重排 **`ev["id"] = 1..N`**，顺序重编 **`hd["idx"] = 0..K-1`**，并将所有命中段的 `hd["dam"]` / `hd["m"]` 归一化为总和 `1.0`；跨段生效的 `PropMoveEvent`（如铁皮 `f=4 d=74` 的持枪事件，截取 `48..90` 时）必须截断保留为从 `segOffset` 开始的剩余时长。

### 铁律 8：`AttackWindow` 半程衰减 + `PlayableGraph` 提前 `ExitMove` 终极陷阱（最重要！）
- **现象**：SP1（`totalFrames=64, f=34=1.133s` 开枪）每次都在 `_time=1.050s` 提前触发 `ExitMove` 砍掉子弹（唯有开录屏掉帧抖动才偶发越过 `1.133s` 射出一发）；SP2（`totalFrames=87, f=56=1.867s` 空落踩）每次都在 `_time=1.450s` 提前触发 `ExitMove` 砍掉追踪滑步与第 5 击！且即使把基底动画从 `2.5s` 换成 `8.67s` 依然如此。
- **根因**：战斗中持续型信封事件（`AttackWindowMoveEvent`）的实际计时步进为 `MoveSequencer._time` 的 `2×`（`d=58` 在 `58/30/2 = 0.967s` 到期、`d=81` 在 `81/30/2 = 1.350s` 到期），提前解锁 `AttackWindow` 触发状态退出；同时外部 `PlayableGraph.Evaluate(0f)` 会让绑定 `Animator` 的状态机 `normalizedTime` 也双倍步进。
- **三件套铁律正解**：
  1. 缝合招式的 `base_donor` 统一使用超长基底（如 `jazz_gs_twm05:Special_03`，`8.67~9.0s`），彻底杜绝 `ExitTime` 提前退出；
  2. 合并后的信封持续事件 `AttackWindowMoveEvent`、`InvulnerabilityMoveEvent`、`SpecialColorTintMoveEvent`、`SpecialVignetteMoveEvent` 的 `d` 统一乘以 **`2`**；
  3. 在 `TftfStitchedMovePlayer.LateUpdate()` 中，当 `_elapsed >= _activeDef.TotalSec` 时主动结束招式。

### 铁律 9：缝合播完必须加 `_finishedCurrentState` 防重播锁 + 真连距离参数黄金值
- **现象**：SP1 / SP2 播完收尾时调用 `CrossFade("Base.Idle", 0.08f)`，结果在 `0.08s` 过渡期间角色又重复起跳了一遍第 1 段动作。
- **根因**：过渡期间 `_animator.GetCurrentAnimatorStateInfo(0)` 仍处于 `SpecialAttack01/02`，而 `StopGraph()` 已将 `_graphValid` 置 `false`，导致下一帧 `LateUpdate()` 误判为新进入状态再次 `StartGraph()`。
- **正解**：
  - 维护 `_finishedCurrentState` 标志位：`_elapsed >= TotalSec` 时置 `true`、`StopGraph()`，实战中直接调用 `_player.SwitchState("Idle")`（展示界面用 `CrossFade("Base.Idle", 0.08f, 0)`）；仅在 `matched == null` 彻底离开特殊技状态后才清零 `_finishedCurrentState`。
  - 多段近战真连距离参数黄金值：前段击退 `knockback` 不可设为 `0`（会导致滑步穿身让第 3 击打空），也不宜 `>=6`（推太远后段摸不到），取 **`3`** 并开启 `slide_to_target: true`；后段首击 `non_finisher_kb: 2`、末击前滑步 `slide_to_target: true` + `slide_extend_before: 5`，全帧率下 5 段稳稳全中。

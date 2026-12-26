# TFTF 全新原创 SP3 动画制作研究交接文档

> **文档路径**：`re_notes/SP3_ORIGINAL_AUTHORING_HANDOFF.md`  
> **交接日期**：2026-12-26  
> **当前阶段**：**Phase 1（官方 SP3 机制白盒化与全量家底盘点）已完成**  
> **终极目标**：构建一套 **“AI 智能体主导 + 少量人类辅助”** 的工业化管线，摆脱针对单一底包硬编码 PathID 的“缝合模式”，实现高质量、全新原创 SP3 大招动画的标准化制作与打包。

---

## 一、 核心架构结论：SP3 的本质是什么？

通过逆向 [dump.cs](file:///e:/Agent/TFTF/il2cpp_dump/dump.cs)、现有白盒方案 [SP3_WHITEBOX_NATIVE_MATINEE_ARCHITECTURE.md](file:///e:/Agent/TFTF/re_notes/SP3_WHITEBOX_NATIVE_MATINEE_ARCHITECTURE.md) 与全量官方包扫描，已彻底确认：

**TFTF 的 SP3 并非黑盒代码指令，而是一套 100% 数据驱动的 Unity 自研过场导演系统（`EB.Animation.Matinee`）。**

触发 SP3 时，游戏暂停常规战斗控制（`PlayerController.enabled = false`），实例化专属舞台 Prefab，由 `MatineeContainer` 按 **30 FPS** 逐帧驱动。打包在 `<bot>.assetbundle` 中的完整 SP3 仅由 **4 块静态数据**组成：

```mermaid
flowchart LR
    A["1. 舞台 Prefab<br/>(TFormStage_*_Special03)"] --> E["MatineeContainer<br/>(30fps 原生导演引擎)"]
    B["2. 总剧本 MatineeData<br/>(jSONData 事件 + trackList 曲线)"] --> E
    C["3. 动作剪辑 AnimationClip<br/>(攻/守 Humanoid + 载具 Generic)"] --> E
    D["4. 音频流<br/>(Fabric Lvl3 / CharacterAudio)"] --> E
    E --> F["实机 SP3 过场动画"]
```

1. **舞台 Prefab（`TFormStage_<bot>_Special03`）**：
   - 包含 `Actor0_locator`（攻方站位）、`Actor1_locator`（守方站位）、`StageCamera`（导演相机）、`StageCameraInterest`（镜头注视点）以及本场大招专属的 `FX` 节点树（粒子、拖尾、裂纹、动态灯光）。
2. **总剧本 `MatineeData`（SP3 的大脑，分两半）**：
   - **`jSONData`（纯文本 JSON）**：定义总时长/帧数（30 FPS）、轨道与场景物体的路径绑定（`eid` / `en` / `enp`），以及精确到秒的离散事件（动作播放、伤害结算、特效挂点、粒子/拖尾/灯光/相机/音频开关）。
   - **`trackList`（Unity 原生 `AnimationCurve` 数组）**：驱动所有连续属性变化——相机坐标与焦点坐标、FOV 变焦、慢动作变速、荷兰角滚转、震屏、后期滤镜，以及各形态/武器 `SkinnedMeshRenderer.m_Enabled` 显隐阶跃曲线（**官方变形显隐的唯一真理源**）。
3. **动作剪辑（`AnimationClip` × 3~4 条）**：
   - `attackSpecial_03`（攻方人形）与 `attackSpecial_03_hitReaction`（守方受击）：Unity **Humanoid 肌肉空间（`MuscleClip`）**，带 Root Motion，通过 `avs` 缩放适配任意体型对手。
   - `attackSpecial_03_transformed`（载具/野兽形态；三变金刚如闪电还会额外占用一条武器槽位如 `attackSpecial_03_jet`）：Unity **Generic 骨骼 Transform 曲线**，驱动 `Reference/COG`，通过 `MatineeAnimatorOverrideController` 绑定。
4. **音频流**：
   - 官方标准做法是在 `t=0` 由 `MatineePlayFabricLvl3Event` 触发一条 7~8 秒预混音轨（存于 `.resource` 流）；引擎同时也支持 `MatineePlayCharacterAudioEvent` / `PlayAudioFX` 做离散音效打点。

---

## 二、 Phase 1 已完成交付物与全量扫描核心发现

### 1. 本阶段产出文件清单
| 文件路径 | 用途 |
| :--- | :--- |
| [SP3_DIRECTOR_ENCYCLOPEDIA.md](file:///e:/Agent/TFTF/re_notes/SP3_DIRECTOR_ENCYCLOPEDIA.md) | **《TFTF SP3 官方导演百科 & 特效积木目录》**（人类 & AI 速查手册，含 14 种事件模板、32 种属性曲线、10 大类高频特效 Top 榜、57 舞台全量索引） |
| [sp3_encyclopedia_data.json](file:///e:/Agent/TFTF/tools/sp3_encyclopedia_data.json) | 全量扫描生成的**机器可读 JSON 数据库**（供后续 DSL 编译器、FX 积木克隆器直接读取） |
| [scan_sp3_encyclopedia.py](file:///e:/Agent/TFTF/tools/scan_sp3_encyclopedia.py) | 全量只读扫描脚本（遍历 `extracted_apk/assets/assetpack` 与 `assets_netflix` 共 104 个包） |
| [generate_sp3_encyclopedia_md.py](file:///e:/Agent/TFTF/tools/generate_sp3_encyclopedia_md.py) | 从 JSON 自动重新渲染 Markdown 百科的脚本 |

### 2. 核心扫描结论（极具工程利好）
- **官方独立 SP3 舞台总数**：共 **57 个**（全游戏 78 机体中同模/换色共用舞台）；单场时长 **6.33s ~ 9.17s**（30 FPS，190~275 帧）。
- **指令集极度收敛（仅 14 种 Event）**：全游戏 57 个 SP3 从未超出 `PlayParticleSystemEvent`、`StopParticleSystemEvent`、`AttachToTransformEvent`、`MatineeHitEvent`、`EBLightMatineeEvent`、`PlayHumanoidAnimationEvent`、`PlayMecanimAnimationEvent`、`RBParticleMatineeEvent`、`PlayTrailRenderer`、`SetCameraEvent`、`FocusCameraEvent`、`MatineePlayFabricLvl3Event`、`MatineeResetPropsEvent`、`PlayAnimationEvent` 这 14 种指令。**AI 编译器只需完整支持这 14 种指令即达 100% 官方上限。**
- **挖出官方“电影大片感”的 4 大隐藏连续曲线配方**（全部可由 AI 程序化自动生成）：
  1. **子弹时间慢放（`speed` 曲线，39/57 舞台使用）**：范围 `0.005x ~ 1.5x`，常在起跳蓄力或终结重击瞬间降速到 `0.1x ~ 0.4x`。
  2. **荷兰角镜头倾斜（`camera_lookat_roll`，30/57 舞台使用）**：范围 `-22° ~ +30°`，大幅提升空中俯冲/挥砍/重击动感。
  3. **程序化震屏（`position_Amplitude` / `position_Frequency`，11/57 舞台使用）**：振幅 `0 ~ 1.5`、频率 `0 ~ 12`。
  4. **全员标配电影后期滤镜（57/57 全覆盖）**：`Vignette_Mix`（暗角）+ `Bloom_Mix`/`Bloom_Ramp`（泛光）+ `ColorTint_Mix`（戏剧色调）。
- **盘点出 680 种官方可复用 FX 特效积木（10 大类）**：
  - 高频万能积木示例：`fx_l_hit_01`（54 角复用闪光）、`fx_p_hit_large_matinee_01`（48 角复用重击爆炸）、`fx_RBD_sparks`（30 角复用物理火花）、`fx_p_burnout_smoke_rear`（21 角轮胎烟尘）、`fx_p_land_dust_01`（20 角落地烟尘）、`Impact_crack`（17 角地面裂纹），以及 **`fx_msh_manga_bg`**（4 角复用日漫速度线背景网格）。

---

## 三、 现有工程基础盘点（Blitzwing & Brawl）与当前瓶颈

在兄弟仓库 `e:\Agent\TFTF-blender`（**注意：遵循跨仓库物理隔离铁律，仅作参考学习，严禁脚本跨目录写入**）中，前序工作已验证了 SP3 编译与注入的核心底层链路：

| 参考文件（`TFTF-blender`） | 已验证的关键技术能力 |
| :--- | :--- |
| [sp3_timeline.py](file:///e:/Agent/TFTF-blender/tools/blitzwing/sp3_timeline.py) | 合成 30fps 世界坐标轨迹（人形骨骼、载具轨迹、相机与焦点曲线） |
| [export_sp3_humanoid_fbx.py](file:///e:/Agent/TFTF-blender/tools/blitzwing/export_sp3_humanoid_fbx.py) | 在 Blender 中按 TFTF 标准 55 骨 Humanoid 骨架烘焙输出攻/守双人 FBX |
| [export_sp3_vehicle_targets.py](file:///e:/Agent/TFTF-blender/tools/blitzwing/export_sp3_vehicle_targets.py) | 导出逐帧 Unity 空间载具目标位姿 JSON |
| [CompileSp3Clips.cs](file:///e:/Agent/TFTF-blender/toolchain/unity_build_project/Assets/Editor/CompileSp3Clips.cs) | Unity Batchmode 自动编译 Humanoid `MuscleClip`，并用 `PlayableGraph` 精确反算 `Hips` 空间下载具 `COG` 相对矩阵（杜绝变身瞬移穿帮） |
| [patch_sp3_matinee.py](file:///e:/Agent/TFTF-blender/tools/blitzwing/patch_sp3_matinee.py) | 用 `UnityPy` 注入编译后的 `AnimationClip`，并覆写 `MatineeData` 曲线、显隐、伤害、粒子挂点 |
| [BuildBrawlVsRodimusSP3Scene.cs](file:///e:/Agent/TFTF-blender/toolchain/unity_build_project/Assets/Editor/BuildBrawlVsRodimusSP3Scene.cs) | Unity 离线双人 SP3 场景搭建与预览渲染雏形 |

### 当前从“缝合”迈向“全新原创”的 4 大瓶颈
1. **动画源依赖缝合**：目前是抽取现有角色帧再做 Hermite 桥接，缺乏外部原创双人交互动作的标准化导入链路。
2. **脚本强绑定单角色 PathID**：`patch_sp3_matinee.py` 写死了威震天底包的十几个 PathID，无法复用于任意新角色。
3. **FX 特效靠手工魔改**：缺乏从 680 种官方积木中按名称自动跨包克隆并注入目标 Stage 的工具。
4. **缺少 1:1 视觉预览闭环**：目前难以在不装 APK 上真机的情况下，直观预览完整相机运镜 + 慢放 + 特效 + 双人打击对齐效果。

---

## 四、 目标蓝图：AI + 人类辅助 5 层原创 SP3 管线

```mermaid
flowchart TD
    L1["第 1 层：分镜剧本 DSL (JSON/YAML)<br/>AI 起草分镜/节奏/特效/伤害 → 人类拍板定调"]
    L2["第 2 层：双人动作 + 载具轨迹生产<br/>①官方动作碎片混编 / ②Video-to-Mocap+Cascadeur精修关键Pose / ③AI数学曲线生成载具段"]
    L3["第 3 层：AI 智能运镜 + FX 积木自动组装<br/>自动算相机/FOV/荷兰角/慢放/震屏/电影滤镜 + 克隆680积木 + 自动校验 sum(dp)==1.00"]
    L4["第 4 层：Unity 1:1 导演预览台 (视觉闭环)<br/>10秒出 30fps 预览视频 + 关键打击帧九宫格 → 人类/多模态AI快速审片微调"]
    L5["第 5 层：通用 SP3 编译器 → AssetBundle<br/>不写死 PathID，一键编译 AnimationClip + MatineeData + FX 写入目标包"]
    L1 --> L2 --> L3 --> L4 --> L5
    L4 -. "发现穿模/遮挡/节奏问题，改 DSL 参数重渲" .-> L3
```

### 明确的人机分工原则
- **AI 智能体负责（占工作量 ~85%）**：
  - 剧本 JSON 编写与节奏拆解；
  - 载具/飞行/炮塔/翻滚等刚体机械段的数学轨迹生成；
  - 相机运镜曲线、FOV 变焦、荷兰角、慢动作、震屏、全屏电影滤镜的自动生成；
  - 官方 FX 积木跨包检索与克隆、骨骼挂点偏移计算、`MatineeHitEvent` 伤害自动配平；
  - 静态路径/骨骼/显隐互斥/时长一致性自动化校验与 Unity Batchmode 打包。
- **人类辅助负责（占工作量 ~15%，决定上限）**：
  - 创意定调与分镜审定；
  - 在 Blender / Cascadeur 中精修 **5~10 个核心打击关键 Pose**（若走纯原创动作路线）；
  - 观看 Unity 预览台输出的九宫格截图与预览视频，给出“哪里穿模/哪里镜头被挡/哪里不够燃”的高层反馈。

---

## 五、 下一阶段可执行路线图（接手即做）

建议下一位接手者按以下 3 个独立里程碑依次推进：

### Phase 2：通用 SP3 剧本 DSL 与编译器原型（推荐优先）
- [ ] 定义第一版 **SP3 导演剧本 Schema**（`sp3_script.json`），支持声明：
  - 基础信息（时长、30fps、攻守定位锚点）
  - 形态显隐区间（Robot / Alt1 / Alt2 / Weapon）
  - 伤害段列表（自动校验 `sum(dp) == 1.00`）
  - 导演演出预设（慢放区间 `speed`、荷兰角 `camera_lookat_roll`、震屏点、默认 `Vignette/Bloom/ColorTint` 电影滤镜）
  - FX 积木清单（按名称从 `sp3_encyclopedia_data.json` 索引来源包、挂点骨骼、起止时间）
- [ ] 开发 **跨包 FX 积木克隆原型**：验证用 `UnityPy` 或 Unity Editor 将其他官方 `.assetbundle` 中的粒子/拖尾/裂纹 Prefab 及其材质/贴图/Shader 引用完整迁移进目标 Stage。
- [ ] 将 Blitzwing 的 `patch_sp3_matinee.py` 泛化为 **零硬编码 PathID 的通用 `MatineeData` 编译器**（按名称/类型自动发现目标包中的 `MatineeData`、Locator、AOC 槽位）+ **打包前静态防呆校验器**（检查所有轨道 `eid`/`en`/`enp` 和 `AttachToTransformEvent` 100% 命中目标 Prefab 层级）。

### Phase 3：Unity 1:1 SP3 导演预览台（打通视觉闭环）
- [ ] 在 Unity 工程中构建通用离线播放器（扩展 `BuildBrawlVsRodimusSP3Scene.cs` 思路），能直接加载 `sp3_script.json` + 攻守角色 + 动作 FBX + 相机曲线 + 慢放曲线。
- [ ] 支持命令行一键输出：**关键打击帧九宫格拼接图** + **30fps MP4/GIF 预览视频**，实现“改剧本 → 10 秒看片 → 再微调”的极速迭代。

### Phase 4：全新原创双人动作导入闭环
- [ ] 验证一条外部原创动作管线（例如：Cascadeur 制作或 Video-to-Mocap 提取的双人交互 FBX → Blender 重定向至 TFTF 标准 55 骨 Humanoid 骨架 → Unity 编译为 `MuscleClip` → 实机验证攻守双方不同体型下 `avs` 缩放与打击点对齐）。
- [ ] 选定一个测试角色跑通端到端全新原创 SP3 实机验收。

---

## 六、 关键技术约束与避坑红线（接手必读）

1. **UnityPy 压缩参数铁律**：任何修改并保存 `.assetbundle` 的脚本必须显式传入 `packer="lz4"` 或 `packer="original"`，严禁裸调 `env.file.save()`（否则包体从 0.9 GB 暴涨至 1.35+ GB）。
2. **跨仓库物理隔离铁律**：`e:\Agent\TFTF` 与 `e:\Agent\TFTF-blender` 职责严格分离，任何脚本严禁跨目录自动写入或同步文件。
3. **`MatineeActorTrack` 绑定三要素**：修改或新增轨道时，`en`（节点名）、`enp`（直接父节点名）、`eid`（从叶子到 `Actor0_locator` 的竖线分隔全路径）三者必须与主 Prefab / Stage 的实际 Transform 层级 100% 一致（大小写对齐已由原生 `hook_139` `MATINEE_ALIAS` 兜底，但节点名本身不能拼错）。
4. **伤害占比硬约束**：全场 `MatineeHitEvent` 的 `dp` 之和必须严格等于 **`1.00`**，且通常仅最后一次重击设置 `db=true`（终结击倒）。
5. **形态显隐严格互斥**：人形 `_00`、载具 `_01`（及三变 `_02`）的 `m_Enabled` 阶跃曲线在每一帧必须严格互斥，避免双模型重叠穿帮；切换瞬间通过 `PlayableGraph` 反算 `Hips` 相对载具 `COG` 矩阵以消除位置跳变。
6. **禁止复活已废弃的打拍机制**：`Server/sp3_timings.json` 已永久废弃，严禁在 `hook.c` 中重新引入 `sp3_beat_pump` 或 `GameObject.SetActive(false)` 干涉原生 Matinee 曲线采样。
7. **Windows PowerShell 与编码规范**：所有新建 Python 脚本头部必须包含 `sys.stdout.reconfigure(encoding='utf-8')` 样板代码；严禁使用多行 `python -c`。

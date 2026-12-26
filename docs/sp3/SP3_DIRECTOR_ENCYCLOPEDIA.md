# TFTF SP3 官方导演百科 & 特效积木目录

> **数据来源**：对仓库内全部 104 个官方 `.assetbundle`（含基础包 + Netflix 独占包）执行只读全量扫描生成。
> **机器可读原始数据**：[`tools/sp3_encyclopedia_data.json`](file:///e:/Agent/TFTF/tools/sp3_encyclopedia_data.json)（由 [`tools/scan_sp3_encyclopedia.py`](file:///e:/Agent/TFTF/tools/scan_sp3_encyclopedia.py) 生成）。
> **核心用途**：作为后续 **AI 智能体 + 人类辅助制作全新原创 SP3** 的官方导演指令规范、运镜参数基准与可复用特效积木检索手册。

## 一、全游戏 SP3 宏观家底总览

| 统计项 | 数值 | 说明 |
| :--- | :--- | :--- |
| **官方独立 SP3 舞台总数** | **57 个** | 全游戏 78 机体中同模/换色机体共用舞台（另跳过 7 个非 SP3 过场） |
| **单场 SP3 时长范围** | **5.00s ~ 11.67s** | 平均 **7.54s**（固定 30 FPS，约 190~275 帧） |
| **单场命中段数 (`MatineeHitEvent`)** | **1 ~ 30 段** | 平均 **6.5 段**，全场 `dp` 之和严格等于 `1.00` |
| **单场 FX 特效轨道数** | **13 ~ 50 条** | 平均 **27.3 条** |
| **原生 Matinee 事件指令总数** | **仅 14 种** | 极度收敛！AI 编译器只需支持这 14 种指令即达 100% 原厂上限 |
| **原生连续属性曲线总数** | **32 种** | 涵盖相机、变形显隐、慢动作、荷兰角、震屏、后期滤镜、材质/粒子参数 |
| **可复用 FX 特效积木总数** | **680 种** | 按 10 大语义类别归档，可直接跨包克隆复用 |

## 二、官方 14 种 Matinee 事件指令全集（100% 覆盖）

在 `MatineeData.jSONData` 中，全游戏 57 个官方 SP3 从未超出以下 14 种事件类型：

| 排名 | 事件类型 (`tt`) | 全库调用次数 | 覆盖舞台数 | 导演语义说明 | 核心字段 (`keys`) |
| :---: | :--- | :---: | :---: | :--- | :--- |
| 1 | `PlayParticleSystemEvent` | 1237 | 57/57 | 启动粒子系统播放（`sim=true` 模拟，`restart` 重播） | `ed`, `et`, `ord`, `pm`, `restart`, `sim`, `tt` |
| 2 | `StopParticleSystemEvent` | 906 | 57/57 | 停止粒子发射（`eo=true` 仅停发射让余粒消散，`cl=true` 立刻清空） | `cl`, `ed`, `eo`, `et`, `ord`, `pm`, `tt` |
| 3 | `AttachToTransformEvent` | 614 | 57/57 | 将特效/物体动态挂接到指定角色的指定骨骼（`pn` 父容器 + `tn` 骨骼名 + 局部偏移/旋转） | `at`, `ed`, `et`, `ignoreRotation`, `inheritParentRotation`, `localAttachOffset`, `localAttachRotation`, `mirrorPlane`, `mtn`, `ord` 等共 15 项 |
| 4 | `MatineeHitEvent` | 370 | 57/57 | 触发一次大招伤害跳字与受击反馈（`dp` 伤害占比，全场之和必须 = 1.00；`db=true` 终结击倒） | `db`, `dp`, `ed`, `et`, `ord`, `tt` |
| 5 | `EBLightMatineeEvent` | 343 | 57/57 | 开关/脉冲式点亮舞台动态灯光，制造爆炸闪光或戏剧布光 | `dura`, `ed`, `enab`, `endl`, `et`, `ord`, `tt` |
| 6 | `PlayHumanoidAnimationEvent` | 116 | 57/57 | 驱动攻方或守方播放 Humanoid 肌肉空间动作（`avs` 控制不同体型对手的根运动缩放） | `ad`, `as`, `avs`, `dsm`, `ed`, `et`, `mad`, `ord`, `reb`, `srm` 等共 13 项 |
| 7 | `PlayMecanimAnimationEvent` | 115 | 56/57 | 驱动载具（`transformed`）或独立武器子骨架播放 Generic 动作剪辑 | `ad`, `as`, `dsm`, `ed`, `et`, `mad`, `ord`, `reb`, `tt` |
| 8 | `RBParticleMatineeEvent` | 94 | 37/57 | 带刚体/物理特性的特效或碎片粒子触发事件 | `a`, `ed`, `ep`, `es`, `esp1`, `esp2`, `esp3`, `et`, `ne`, `ord` 等共 15 项 |
| 9 | `PlayTrailRenderer` | 93 | 36/57 | 开关刀光、挥砍弧光、飞行尾迹等拖尾渲染器（`ed` 为持续时长） | `ebld`, `ed`, `et`, `ord`, `tt` |
| 10 | `SetCameraEvent` | 57 | 57/57 | 激活舞台导演摄像机 `StageCamera`，接管战斗主镜头 | `cn`, `ed`, `et`, `ord`, `tt` |
| 11 | `FocusCameraEvent` | 57 | 57/57 | 将导演摄像机的 LookAt 目标锁定到 `StageCameraInterest` 焦点节点 | `ed`, `et`, `ord`, `pn`, `tn`, `tt` |
| 12 | `MatineePlayFabricLvl3Event` | 57 | 57/57 | 在 t=0 一键触发该角色专属的 7~8 秒 SP3 全程预混音轨 | `ed`, `et`, `ord`, `tt` |
| 13 | `MatineeResetPropsEvent` | 5 | 2/57 | 重置角色道具/武器状态（极少数特殊角色使用） | `ed`, `et`, `ord`, `pr`, `tt` |
| 14 | `PlayAnimationEvent` | 2 | 1/57 | 播放 Legacy Animation 组件剪辑（极少数老式/特殊舞台物件使用） | `an`, `as`, `ed`, `et`, `ord`, `tt` |

### 关键指令真实 JSON 模板（AI 剧本编译器参考）

- **`EB.Animation.Matinee.PlayHumanoidAnimationEvent`**（示例来源：`arcee_gs_deluxe2014::Matinee_Arcee_gs_special03` / 轨道 `Actor0_locator`）：
```json
{
  "mad": {
    "sn": "",
    "ceoacn": "",
    "odur": false,
    "dur": 0,
    "sh": 0,
    "l": 0,
    "teoacn": "",
    "oae": null
  },
  "ed": 7.633334,
  "reb": false,
  "ord": false,
  "tt": "EB.Animation.Matinee.PlayHumanoidAnimationEvent",
  "srm": false,
  "as": 1,
  "utmy": true,
  "avs": 6.808372,
  "dsm": false,
  "et": 0,
  "utmxz": true,
  "ad": {
    "sn": "Base.SpecialAttack03",
    "ceoacn": "char_attackSpecial_03",
    "odur": false,
    "dur": 7.633334,
    "sh": -1919714467,
    "l": 0,
    "teoacn": "Arcee_Normal_attackSpecial_03",
    "oae": ""
  }
}
```
- **`EB.Animation.Matinee.PlayMecanimAnimationEvent`**（示例来源：`arcee_gs_deluxe2014::Matinee_Arcee_gs_special03` / 轨道 `transformed`）：
```json
{
  "mad": {
    "sn": "",
    "ceoacn": "",
    "odur": false,
    "dur": 0,
    "sh": 0,
    "l": 0,
    "teoacn": "",
    "oae": null
  },
  "ed": 7.633334,
  "reb": false,
  "ord": false,
  "tt": "EB.Animation.Matinee.PlayMecanimAnimationEvent",
  "as": 1,
  "dsm": false,
  "et": 0,
  "ad": {
    "sn": "Base.SpecialAttack03",
    "ceoacn": "prop_attackSpecial_03",
    "odur": false,
    "dur": 7.633334,
    "sh": -1919714467,
    "l": 0,
    "teoacn": "Arcee_Normal_attackSpecial_03_transformed",
    "oae": ""
  }
}
```
- **`MatineeHitEvent`**（示例来源：`arcee_gs_deluxe2014::Matinee_Arcee_gs_special03` / 轨道 ``）：
```json
{
  "dp": 0.1,
  "et": 0.3236061,
  "tt": "MatineeHitEvent",
  "ord": false,
  "db": false,
  "ed": 0
}
```
- **`EB.Animation.Matinee.AttachToTransformEvent`**（示例来源：`arcee_gs_deluxe2014::Matinee_Arcee_gs_special03` / 轨道 `foot_sparks_01`）：
```json
{
  "ord": false,
  "localAttachRotation": {
    "y": 347.403,
    "z": 2.317923e-06,
    "x": 317.4486
  },
  "ed": -1,
  "localAttachOffset": {
    "y": 0.0009443988,
    "z": -0.1567594,
    "x": 0.003217922
  },
  "mtn": "",
  "os": false,
  "mirrorPlane": 2,
  "at": true,
  "et": 0.1333334,
  "reflectionNormal": {
    "y": 0,
    "z": 1,
    "x": 0
  },
  "tt": "EB.Animation.Matinee.AttachToTransformEvent",
  "tn": "LeftToe",
  "inheritParentRotation": true,
  "pn": "Actor1_locator",
  "ignoreRotation": false
}
```
- **`EB.Animation.Matinee.PlayParticleSystemEvent`**（示例来源：`arcee_gs_deluxe2014::Matinee_Arcee_gs_special03` / 轨道 `fx_p_hit_large_matinee_01`）：
```json
{
  "et": 0.2274107,
  "ord": false,
  "tt": "EB.Animation.Matinee.PlayParticleSystemEvent",
  "pm": "",
  "sim": true,
  "restart": false,
  "ed": -1
}
```
- **`PlayTrailRenderer`**（示例来源：`arcee_gs_deluxe2014::Matinee_Arcee_gs_special03` / 轨道 `leg_trail`）：
```json
{
  "et": 0.14,
  "tt": "PlayTrailRenderer",
  "ord": true,
  "ebld": true,
  "ed": 0.3
}
```
- **`EBLightMatineeEvent`**（示例来源：`arcee_gs_deluxe2014::Matinee_Arcee_gs_special03` / 轨道 `fx_l_hit_01`）：
```json
{
  "ed": 0.2,
  "endl": false,
  "tt": "EBLightMatineeEvent",
  "ord": true,
  "et": 0.2216401,
  "enab": true,
  "dura": 1
}
```

## 三、电影级运镜与演出秘籍（32 种属性曲线拆解）

此前我们只关注了相机位置、FOV 和变形 `m_Enabled`，全量扫描后发现官方 SP3 之所以“有大片质感”，核心靠的是以下 **5 大连续属性曲线**：

| 属性名 (`infoName`) | 出现次数 | 覆盖舞台 | 数值范围 | 导演用途与演出效果 |
| :--- | :---: | :---: | :---: | :--- |
| `localPosition` | 597 | 57/57 | `-84.7` ~ `147.0` | 节点局部坐标 XYZ（驱动相机运镜轨迹、焦点轨迹、自由飞行特效轨迹） |
| `m_Enabled` | 303 | 57/57 | `0.0` ~ `2.6144` | 组件显隐开关阶跃曲线（0=隐藏，1=显示；官方变形切形态与武器显隐的核心！） |
| `localRotation` | 208 | 48/57 | `-24120.0` ~ `71840.7734` | 节点局部欧拉角旋转（驱动特效旋转、炮塔/轮子/碎石自转等） |
| `ColorTint_Mix` | 114 | 57/57 | `0.0` ~ `1.0` | 全屏色调滤镜混合度（0~1，压氛围/戏剧化调色） |
| `Vignette_Mix` | 57 | 57/57 | `0.0` ~ `1.0` | 全屏电影暗角混合度（0~1，全员 57/57 SP3 标配！） |
| `Bloom_Mix` | 57 | 57/57 | `0.0` ~ `1.0` | 全屏泛光辉光混合度（0~1，强化爆炸与激光亮度） |
| `Bloom_Ramp` | 57 | 57/57 | `0.0` ~ `2.0` | 全屏泛光坡度/阈值系数（0~2） |
| `field of view` | 54 | 54/57 | `0.0` ~ `60.0` | 导演相机广角/长焦 FOV 变焦曲线（常见 25°~60°，制造推拉冲击感） |
| `localScale` | 42 | 20/57 | `0.0` ~ `6000.0` | 节点缩放曲线（驱动冲击波扩散、裂纹放大、能量球膨胀） |
| `speed` | 39 | 39/57 | `0.005` ~ `1.5` | 时间流速 / 子弹时间变速曲线（0.005x ~ 1.5x，39/57 个 SP3 用于慢动作特写！） |
| `camera_lookat_roll` | 30 | 30/57 | `-22.0` ~ `30.0` | 相机荷兰角滚转倾斜（-22° ~ +30°，30/57 个 SP3 用于增强动感与压迫感！） |
| `bloom_mix` | 16 | 16/57 | `0.0` ~ `1.0` | — |
| `bloom_ramp` | 16 | 16/57 | `1.0` ~ `2.0` | — |
| `vignette_intensity` | 15 | 15/57 | `0.0` ~ `0.7` | 暗角强度曲线（0 ~ 0.7） |
| `vignette_mix` | 15 | 15/57 | `0.0` ~ `1.0` | — |
| `bloom_color` | 14 | 14/57 | `0.0` ~ `0.6` | 泛光着色曲线（如红/蓝/紫能量色偏） |
| `colorTint_mix` | 14 | 14/57 | `0.0` ~ `1.0` | — |
| `colorTint_tint` | 14 | 14/57 | `0.0` ~ `1.0` | — |
| `m_LengthScale` | 13 | 4/57 | `-22.0` ~ `-17.0` | 拉伸广告牌粒子的长度缩放（用于速度线、弹道拉长） |
| `position_Amplitude` | 11 | 11/57 | `0.0` ~ `1.5` | 相机震屏振幅（0 ~ 1.5，重击/爆炸瞬间触发） |
| `position_Frequency` | 10 | 10/57 | `0.0` ~ `12.0` | 相机震屏频率（0 ~ 12，配合振幅控制高频抖动或沉重地震感） |
| `_Color` | 3 | 3/57 | `0.1098` ~ `1.0` | 材质主颜色/透明度淡入淡出 |

### 1. 慢动作 / 子弹时间（`speed` 曲线，39/57 个 SP3 使用）

官方极度偏爱在**起跳蓄力**或**终结重击瞬间**压低时间流速（`0.1x ~ 0.4x`），再迅速拉回 `1.0x` 或微加速至 `1.2x~1.5x` 制造爆发张力。典型标杆参考：
- **`bumblebee_cin_dotm`**：流速范围 `0.005x ~ 1.1x`（总时长 7.1667s，8 段伤害）
- **`arcee_gs_deluxe2014`**：流速范围 `0.01x ~ 1.0x`（总时长 7.6333s，7 段伤害）
- **`blaster_gs_leader2016`**：流速范围 `0.02x ~ 1.0x`（总时长 7.8333s，6 段伤害）
- **`motormaster_gs_voyager2015`**：流速范围 `0.025x ~ 1.5x`（总时长 7.6667s，3 段伤害）
- **`cliffjumper_gs_kabam`**：流速范围 `0.04x ~ 1.0x`（总时长 7.5s，1 段伤害）
- **`ironhide_gs_kabam`**：流速范围 `0.04x ~ 1.0x`（总时长 7.5s，1 段伤害）
- **`ratchet_gs_kabam`**：流速范围 `0.04x ~ 1.0x`（总时长 7.5s，1 段伤害）
- **`bumblebee_gs_kabam`**：流速范围 `0.05x ~ 1.0x`（总时长 7.6667s，10 段伤害）
- **`cheetor_bw_transmetal`**：流速范围 `0.05x ~ 1.0x`（总时长 7.0s，12 段伤害）
- **`jazz_gs_twm05`**：流速范围 `0.05x ~ 1.0x`（总时长 8.6667s，2 段伤害）

### 2. 镜头运镜语法（FOV + 荷兰角 `camera_lookat_roll` + 震屏）

- **FOV 变焦区间**：常规镜头在 `35° ~ 50°` 之间；特写压迫镜头可收窄至 **`25.0°`**，高速俯冲/大爆炸拉广至 **`60.0°`**。
- **荷兰角倾斜（`camera_lookat_roll`）**：超过一半（30/57）的 SP3 使用了 `-22° ~ +30°` 的镜头滚转，特别适合空中翻滚、侧向漂移、重拳挥击瞬间。
- **程序化震屏（`position_Amplitude` & `position_Frequency`）**：11 个 SP3 直接用曲线驱动震屏，典型参数为振幅 `0.3 ~ 1.5`、频率 `6 ~ 12`，持续 `0.15s ~ 0.35s`。
- **全员标配电影滤镜（57/57）**：`Vignette_Mix`（暗角）+ `Bloom_Mix`/`Bloom_Ramp`（泛光）+ `ColorTint_Mix`（色调），只需在 AI 编译器里内置一套默认电影预设即可立刻获得原厂级画面质感。

## 四、全量可复用 FX 特效积木目录（680 种，按 10 大类别）

以下特效均来自官方原生角色包，可按名称直接定位来源 `.assetbundle` 并跨包克隆进新角色的 Stage `FX` 节点树中。

### 分类总览

| 特效大类 | 独立特效数 | 最高频代表积木（被多个官方角色复用） |
| :--- | :---: | :--- |
| **灯光与闪光 (Light/Flash)** | 138 | `fx_l_hit_01` (54角), `fx_l_hit_02` (43角), `fx_l_hit_03` (32角), `fx_l_hit_04` (12角) |
| **刀光与拖尾 (Trail/Slash)** | 94 | `fx_p_contrails` (6角), `starsream_trail` (5角), `axe_trail` (3角), `fx_r_punch_trail` (3角) |
| **枪口弹道与激光炮火 (Projectile/Beam/Muzzle)** | 85 | `fx_p_gun_hits_01` (6角), `fx_p_gun_hits_02` (6角), `fx_p_megatron_projectile` (5角), `fx_p_blast_mark` (3角) |
| **电弧与火花 (Electric/Spark)** | 79 | `fx_RBD_sparks` (30角), `foot_sparks_01` (21角), `fx_p_scrape_sparks_01` (15角), `foot_sparks_02` (13角) |
| **其他特效 (Other FX)** | 78 | `fx_msh_manga_bg` (4角), `fx_p_coolant_grind` (4角), `fx_p_wind_spin` (4角), `fx_p_character_teleport` (3角) |
| **爆炸与重击冲击波 (Explosion/Impact)** | 62 | `fx_p_hit_large_matinee_01` (48角), `fx_p_hit_large_matinee_02` (31角), `fx_p_hit_large_matinee_03` (19角), `fx_RBD_sparks_hit_01` (5角) |
| **地面裂纹与碎石烟尘 (Ground/Debris)** | 58 | `fx_p_land_dust_01` (20角), `fx_p_large_stone_impact_smoke` (18角), `Impact_crack` (17角), `fx_p_land_dust` (16角) |
| **火焰与推进器喷射 (Fire/Thruster)** | 49 | `fx_p_burnout_smoke_rear` (21角), `fx_p_burnout_smoke_rings_front` (14角), `fx_p_burnout_smoke_rings` (12角), `fx_p_burnout_smoke_rings_front_right` (8角) |
| **能量蓄力与光环 (Energy/Aura)** | 26 | `fx_p_ironhide_charge` (4角), `fx_p_decal_glow` (2角), `fx_p_fan_glow` (2角), `fx_p_fan_glow_left` (2角) |
| **烟雾与气浪 (Smoke/Steam)** | 11 | `smoke_stack_long_left` (3角), `smoke_stack_long_right` (3角), `fx_p_grind_smoke` (1角), `fx_p_nose_steam` (1角) |

### 高频通用特效积木精选（跨角色复用 TOP 榜）

优先推荐使用以下已被官方反复复用的“万能积木”，兼容性最好、视觉表现最稳：

#### 灯光与闪光 (Light/Flash)（共 138 种，列举 Top 10）

| 特效节点名 | 复用角色数 | 驱动事件 | 常见挂点骨骼 | 典型时长 | 来源示例包 |
| :--- | :---: | :--- | :--- | :---: | :--- |
| `fx_l_hit_01` | 54 | AttachToTransformEvent, EBLightMatineeEvent | `FX`, `Hips`, `Reference` | — | `chromia_gs_kabam.assetbundle` |
| `fx_l_hit_02` | 43 | AttachToTransformEvent, EBLightMatineeEvent | `Spine`, `FX`, `Hips` | — | `chromia_gs_kabam.assetbundle` |
| `fx_l_hit_03` | 32 | AttachToTransformEvent, EBLightMatineeEvent | `FX`, `Hips`, `Neck` | — | `chromia_gs_kabam.assetbundle` |
| `fx_l_hit_04` | 12 | AttachToTransformEvent, EBLightMatineeEvent | `Hips`, `COG`, `FX` | — | `bludgeon_gs_rd20.assetbundle` |
| `fx_l_bomb_01` | 4 | EBLightMatineeEvent | 场景固定/跟随 | — | `characters.assetbundle` |
| `fx_l_bomb_02` | 4 | EBLightMatineeEvent | 场景固定/跟随 | — | `characters.assetbundle` |
| `fx_l_hit_05` | 4 | EBLightMatineeEvent | 场景固定/跟随 | — | `optimusprimal_bw_mp32.assetbundle` |
| `fx_p_muzzle_flash` | 4 | PlayParticleSystemEvent, StopParticleSystemEvent | 场景固定/跟随 | 0.433s | `characters.assetbundle` |
| `fx_l_blue_electric` | 3 | AttachToTransformEvent, EBLightMatineeEvent | `Spine` | — | `characters.assetbundle` |
| `fx_l_bomb_03` | 3 | EBLightMatineeEvent | 场景固定/跟随 | — | `characters.assetbundle` |

#### 刀光与拖尾 (Trail/Slash)（共 94 种，列举 Top 10）

| 特效节点名 | 复用角色数 | 驱动事件 | 常见挂点骨骼 | 典型时长 | 来源示例包 |
| :--- | :---: | :--- | :--- | :---: | :--- |
| `fx_p_contrails` | 6 | AttachToTransformEvent, PlayParticleSystemEvent, StopParticleSystemEvent | `COG`, `transformed` | 2.788s | `characters.assetbundle` |
| `starsream_trail` | 5 | AttachToTransformEvent, PlayTrailRenderer | `character_model`, `Spine`, `Hips` | — | `characters.assetbundle` |
| `axe_trail` | 3 | AttachToTransformEvent, PlayTrailRenderer | `chop1_backpack_top_center` | — | `characters.assetbundle` |
| `fx_r_punch_trail` | 3 | AttachToTransformEvent, PlayTrailRenderer | `Sword`, `RightHand` | — | `prowl_gs_deluxe2016.assetbundle` |
| `axe_trail_2` | 2 | PlayTrailRenderer | 场景固定/跟随 | — | `characters.assetbundle` |
| `fx_p_Chromia_SP3_trail_PoleSwing` | 2 | PlayParticleSystemEvent | 场景固定/跟随 | — | `chromia_gs_kabam.assetbundle` |
| `fx_p_Chromia_SP3_trail_car_swipe` | 2 | PlayParticleSystemEvent | 场景固定/跟随 | — | `chromia_gs_kabam.assetbundle` |
| `fx_p_Chromia_SP3_trail_first` | 2 | PlayParticleSystemEvent | 场景固定/跟随 | — | `chromia_gs_kabam.assetbundle` |
| `fx_p_Chromia_SP3_trail_first_mirror` | 2 | PlayParticleSystemEvent | 场景固定/跟随 | — | `chromia_gs_kabam.assetbundle` |
| `fx_r_trail_drift_small` | 2 | AttachToTransformEvent, PlayTrailRenderer | `leftsword` | — | `drift_cin_aoe.assetbundle` |

#### 枪口弹道与激光炮火 (Projectile/Beam/Muzzle)（共 85 种，列举 Top 10）

| 特效节点名 | 复用角色数 | 驱动事件 | 常见挂点骨骼 | 典型时长 | 来源示例包 |
| :--- | :---: | :--- | :--- | :---: | :--- |
| `fx_p_gun_hits_01` | 6 | AttachToTransformEvent, PlayParticleSystemEvent, StopParticleSystemEvent | `transformed`, `COG` | 0.72s | `characters.assetbundle` |
| `fx_p_gun_hits_02` | 6 | AttachToTransformEvent, PlayParticleSystemEvent, StopParticleSystemEvent | `transformed`, `COG` | 0.687s | `characters.assetbundle` |
| `fx_p_megatron_projectile` | 5 | PlayParticleSystemEvent, StopParticleSystemEvent | 场景固定/跟随 | 0.967s | `cliffjumper_gs_kabam.assetbundle` |
| `fx_p_blast_mark` | 3 | PlayParticleSystemEvent, StopParticleSystemEvent | 场景固定/跟随 | 5.771s | `drift_cin_aoe.assetbundle` |
| `fx_p_blur_streak` | 3 | AttachToTransformEvent, PlayParticleSystemEvent, StopParticleSystemEvent | `chop2_torso_center`, `chop2_hip_center` | 0.14s | `blaster_gs_leader2016.assetbundle` |
| `fx_p_gun_hits_03` | 3 | AttachToTransformEvent, PlayParticleSystemEvent, StopParticleSystemEvent | `transformed` | 0.233s | `characters.assetbundle` |
| `fx_p_gun_hits_04` | 3 | AttachToTransformEvent, PlayParticleSystemEvent, StopParticleSystemEvent | `transformed` | 0.2s | `characters.assetbundle` |
| `fx_p_laser_glow` | 3 | AttachToTransformEvent, PlayParticleSystemEvent, StopParticleSystemEvent | `FX`, `scope` | 1.409s | `arcee_gs_deluxe2014.assetbundle` |
| `fx_p_ratchet_muzzle_blast` | 3 | AttachToTransformEvent, PlayParticleSystemEvent, StopParticleSystemEvent | `FX` | 0.458s | `cliffjumper_gs_kabam.assetbundle` |
| `fx_p_special_projectile` | 3 | PlayParticleSystemEvent, StopParticleSystemEvent | 场景固定/跟随 | 0.11s | `blaster_gs_leader2016.assetbundle` |

#### 电弧与火花 (Electric/Spark)（共 79 种，列举 Top 10）

| 特效节点名 | 复用角色数 | 驱动事件 | 常见挂点骨骼 | 典型时长 | 来源示例包 |
| :--- | :---: | :--- | :--- | :---: | :--- |
| `fx_RBD_sparks` | 30 | RBParticleMatineeEvent | 场景固定/跟随 | — | `arcee_gs_deluxe2014.assetbundle` |
| `foot_sparks_01` | 21 | AttachToTransformEvent, PlayParticleSystemEvent, StopParticleSystemEvent | `LeftToe`, `RightToe`, `LeftToe_ebrb` | 0.175s | `arcee_gs_deluxe2014.assetbundle` |
| `fx_p_scrape_sparks_01` | 15 | AttachToTransformEvent, PlayParticleSystemEvent, StopParticleSystemEvent | `chop2_neck_center` | 0.292s | `arcee_gs_deluxe2014.assetbundle` |
| `foot_sparks_02` | 13 | PlayParticleSystemEvent, StopParticleSystemEvent | 场景固定/跟随 | 0.173s | `arcee_gs_deluxe2014.assetbundle` |
| `body_in_air_sparks` | 11 | AttachToTransformEvent, PlayParticleSystemEvent, StopParticleSystemEvent | `Spine`, `Hips`, `transformed` | 1.228s | `barricade_cin_dotm.assetbundle` |
| `fx_p_scrape_sparks` | 11 | AttachToTransformEvent, PlayParticleSystemEvent, StopParticleSystemEvent | `Sword`, `sword`, `COG` | 0.265s | `bludgeon_gs_rd20.assetbundle` |
| `foot_sparks_03` | 10 | AttachToTransformEvent, PlayParticleSystemEvent, StopParticleSystemEvent | `chop2_toe_front_right` | 0.121s | `arcee_gs_deluxe2014.assetbundle` |
| `fx_RBD_sparks_02` | 8 | RBParticleMatineeEvent | 场景固定/跟随 | — | `bludgeon_gs_rd20.assetbundle` |
| `fx_RBD_sparks_03` | 8 | RBParticleMatineeEvent | 场景固定/跟随 | — | `bludgeon_gs_rd20.assetbundle` |
| `fx_p_scrape_sparks_stomach` | 7 | AttachToTransformEvent, PlayParticleSystemEvent, StopParticleSystemEvent | `Reference` | 0.368s | `barricade_cin_dotm.assetbundle` |

#### 其他特效 (Other FX)（共 78 种，列举 Top 10）

| 特效节点名 | 复用角色数 | 驱动事件 | 常见挂点骨骼 | 典型时长 | 来源示例包 |
| :--- | :---: | :--- | :--- | :---: | :--- |
| `fx_msh_manga_bg` | 4 | 曲线/开关 | 场景固定/跟随 | — | `cyclonus_gs_uw06.assetbundle` |
| `fx_p_coolant_grind` | 4 | PlayParticleSystemEvent, StopParticleSystemEvent | 场景固定/跟随 | 0.538s | `grimlock_gs_mp08.assetbundle` |
| `fx_p_wind_spin` | 4 | AttachToTransformEvent, PlayParticleSystemEvent, StopParticleSystemEvent | `transformed`, `Hips` | 0.458s | `cyclonus_gs_uw06.assetbundle` |
| `fx_p_character_teleport` | 3 | PlayParticleSystemEvent, StopParticleSystemEvent | 场景固定/跟随 | 1.734s | `jetfire_gs_leader2014.assetbundle` |
| `fx_p_disable_bot` | 3 | PlayParticleSystemEvent | 场景固定/跟随 | — | `cliffjumper_gs_kabam.assetbundle` |
| `fx_p_hurricane_geo` | 3 | PlayParticleSystemEvent, StopParticleSystemEvent | 场景固定/跟随 | 1.387s | `drift_cin_aoe.assetbundle` |
| `fx_p_sound_barrier_break` | 3 | AttachToTransformEvent, PlayParticleSystemEvent | `FX` | — | `cyclonus_gs_uw06.assetbundle` |
| `fx_p_speed_lines` | 3 | AttachToTransformEvent, PlayParticleSystemEvent, StopParticleSystemEvent | `Reference` | 0.705s | `cyclonus_gs_uw06.assetbundle` |
| `fx_c_collision` | 2 | 曲线/开关 | 场景固定/跟随 | — | `bumblebee_gs_kabam.assetbundle` |
| `fx_msh_bb_manga` | 2 | 曲线/开关 | 场景固定/跟随 | — | `bumblebee_gs_kabam.assetbundle` |

#### 爆炸与重击冲击波 (Explosion/Impact)（共 62 种，列举 Top 10）

| 特效节点名 | 复用角色数 | 驱动事件 | 常见挂点骨骼 | 典型时长 | 来源示例包 |
| :--- | :---: | :--- | :--- | :---: | :--- |
| `fx_p_hit_large_matinee_01` | 48 | PlayParticleSystemEvent, StopParticleSystemEvent | 场景固定/跟随 | 0.344s | `chromia_gs_kabam.assetbundle` |
| `fx_p_hit_large_matinee_02` | 31 | PlayParticleSystemEvent, StopParticleSystemEvent | 场景固定/跟随 | 0.337s | `chromia_gs_kabam.assetbundle` |
| `fx_p_hit_large_matinee_03` | 19 | PlayParticleSystemEvent, StopParticleSystemEvent | 场景固定/跟随 | 0.234s | `chromia_gs_kabam.assetbundle` |
| `fx_RBD_sparks_hit_01` | 5 | RBParticleMatineeEvent | 场景固定/跟随 | — | `chromia_gs_kabam.assetbundle` |
| `fx_RBD_sparks_hit_02` | 5 | RBParticleMatineeEvent | 场景固定/跟随 | — | `chromia_gs_kabam.assetbundle` |
| `fx_RBD_sparks_hit_03` | 4 | RBParticleMatineeEvent | 场景固定/跟随 | — | `chromia_gs_kabam.assetbundle` |
| `fx_p_fireball_explosion_01` | 4 | PlayParticleSystemEvent, StopParticleSystemEvent | 场景固定/跟随 | 1.033s | `characters.assetbundle` |
| `fx_p_fireball_explosion_02` | 3 | PlayParticleSystemEvent, StopParticleSystemEvent | 场景固定/跟随 | 0.9s | `characters.assetbundle` |
| `fx_p_fireball_explosion_03` | 3 | PlayParticleSystemEvent, StopParticleSystemEvent | 场景固定/跟随 | 0.633s | `characters.assetbundle` |
| `fx_p_fireball_explosion_air` | 3 | PlayParticleSystemEvent, StopParticleSystemEvent | 场景固定/跟随 | 0.445s | `deadend_gs_deluxe2015.assetbundle` |

#### 地面裂纹与碎石烟尘 (Ground/Debris)（共 58 种，列举 Top 10）

| 特效节点名 | 复用角色数 | 驱动事件 | 常见挂点骨骼 | 典型时长 | 来源示例包 |
| :--- | :---: | :--- | :--- | :---: | :--- |
| `fx_p_land_dust_01` | 20 | PlayParticleSystemEvent, StopParticleSystemEvent | 场景固定/跟随 | 0.496s | `arcee_gs_deluxe2014.assetbundle` |
| `fx_p_large_stone_impact_smoke` | 18 | PlayParticleSystemEvent, StopParticleSystemEvent | 场景固定/跟随 | 0.323s | `barricade_cin_dotm.assetbundle` |
| `Impact_crack` | 17 | 曲线/开关 | 场景固定/跟随 | — | `arcee_gs_deluxe2014.assetbundle` |
| `fx_p_land_dust` | 16 | AttachToTransformEvent, PlayParticleSystemEvent, StopParticleSystemEvent | `COG` | 0.776s | `bludgeon_gs_rd20.assetbundle` |
| `Impact_crack_02` | 7 | 曲线/开关 | 场景固定/跟随 | — | `bonecrusher_cin_rotf.assetbundle` |
| `fx_p_land_dust_small` | 7 | PlayParticleSystemEvent, StopParticleSystemEvent | 场景固定/跟随 | 0.131s | `bludgeon_gs_rd20.assetbundle` |
| `fx_p_ground_hit_dust` | 6 | PlayParticleSystemEvent | 场景固定/跟随 | — | `bludgeon_gs_rd20.assetbundle` |
| `fx_p_land_dust_03` | 6 | PlayParticleSystemEvent | 场景固定/跟随 | — | `characters.assetbundle` |
| `fx_msh_Impact_crack_ring` | 5 | 曲线/开关 | 场景固定/跟随 | — | `drift_cin_aoe.assetbundle` |
| `fx_p_jump_dust` | 5 | PlayParticleSystemEvent, StopParticleSystemEvent | 场景固定/跟随 | 0.596s | `characters.assetbundle` |

#### 火焰与推进器喷射 (Fire/Thruster)（共 49 种，列举 Top 10）

| 特效节点名 | 复用角色数 | 驱动事件 | 常见挂点骨骼 | 典型时长 | 来源示例包 |
| :--- | :---: | :--- | :--- | :---: | :--- |
| `fx_p_burnout_smoke_rear` | 21 | AttachToTransformEvent, PlayParticleSystemEvent, StopParticleSystemEvent | `transformed`, `COG`, `RightBackWheels_T` | 1.064s | `barricade_cin_dotm.assetbundle` |
| `fx_p_burnout_smoke_rings_front` | 14 | AttachToTransformEvent, PlayParticleSystemEvent, StopParticleSystemEvent | `transformed`, `COG`, `chop1_wheel_rear_right_turn` | 1.106s | `bonecrusher_cin_rotf.assetbundle` |
| `fx_p_burnout_smoke_rings` | 12 | AttachToTransformEvent, PlayParticleSystemEvent, StopParticleSystemEvent | `transformed`, `COG`, `WheelRearRight_T` | 1.095s | `barricade_cin_dotm.assetbundle` |
| `fx_p_burnout_smoke_rings_front_right` | 8 | AttachToTransformEvent, PlayParticleSystemEvent, StopParticleSystemEvent | `transformed`, `COG`, `chop1_wheel_rear_left_turn` | 0.734s | `bumblebee_cin_dotm.assetbundle` |
| `fx_p_jet_fire_01` | 8 | AttachToTransformEvent, PlayParticleSystemEvent, StopParticleSystemEvent | `COG`, `LeftShoulder`, `Right_FootFx` | 2.335s | `characters.assetbundle` |
| `fx_p_jet_fire_02` | 8 | AttachToTransformEvent, PlayParticleSystemEvent, StopParticleSystemEvent | `COG`, `RightShoulder`, `Left_FootFx` | 2.333s | `characters.assetbundle` |
| `fx_p_jet_fire_03` | 6 | AttachToTransformEvent, PlayParticleSystemEvent, StopParticleSystemEvent | `LeftLeg`, `LeftToeBase`, `chop1_jetback_down_left` | 1.234s | `characters.assetbundle` |
| `fx_p_jet_fire_04` | 6 | AttachToTransformEvent, PlayParticleSystemEvent, StopParticleSystemEvent | `RightLeg`, `RightToeBase`, `chop1_jetback_down_right` | 1.237s | `characters.assetbundle` |
| `fx_p_flame_exhaust_left` | 3 | AttachToTransformEvent, PlayParticleSystemEvent, StopParticleSystemEvent | `COG`, `transformed` | 1.763s | `bumblebee_gs_kabam.assetbundle` |
| `fx_p_floor_fire_01` | 3 | PlayParticleSystemEvent, StopParticleSystemEvent | 场景固定/跟随 | 3.367s | `characters.assetbundle` |

#### 能量蓄力与光环 (Energy/Aura)（共 26 种，列举 Top 10）

| 特效节点名 | 复用角色数 | 驱动事件 | 常见挂点骨骼 | 典型时长 | 来源示例包 |
| :--- | :---: | :--- | :--- | :---: | :--- |
| `fx_p_ironhide_charge` | 4 | AttachToTransformEvent, PlayParticleSystemEvent, StopParticleSystemEvent | `FX`, `RightForeArmRoll` | 0.108s | `cliffjumper_gs_kabam.assetbundle` |
| `fx_p_decal_glow` | 2 | AttachToTransformEvent, PlayParticleSystemEvent, StopParticleSystemEvent | `Reference` | 0.355s | `slipstream_gs.assetbundle` |
| `fx_p_fan_glow` | 2 | AttachToTransformEvent, PlayParticleSystemEvent, StopParticleSystemEvent | `Spine1` | 1.463s | `slipstream_gs.assetbundle` |
| `fx_p_fan_glow_left` | 2 | AttachToTransformEvent, PlayParticleSystemEvent, StopParticleSystemEvent | `Spine1` | 1.613s | `slipstream_gs.assetbundle` |
| `fx_p_galvatron_charge_up` | 2 | AttachToTransformEvent, PlayParticleSystemEvent, StopParticleSystemEvent | `FX` | 0.84s | `galvatron_gs_voyager2016.assetbundle` |
| `fx_barricade_charge_up` | 1 | AttachToTransformEvent, PlayParticleSystemEvent, StopParticleSystemEvent | `transformed` | 0.489s | `barricade_cin_dotm.assetbundle` |
| `fx_barricade_charge_up_2` | 1 | AttachToTransformEvent, PlayParticleSystemEvent, StopParticleSystemEvent | `transformed` | 0.395s | `barricade_cin_dotm.assetbundle` |
| `fx_p_axe_grow_glow` | 1 | AttachToTransformEvent, PlayParticleSystemEvent, StopParticleSystemEvent | `axe` | 0.287s | `characters.assetbundle` |
| `fx_p_axe_grow_glow_2` | 1 | AttachToTransformEvent, PlayParticleSystemEvent, StopParticleSystemEvent | `axe` | 0.242s | `characters.assetbundle` |
| `fx_p_axe_grow_glow_purple` | 1 | AttachToTransformEvent, PlayParticleSystemEvent, StopParticleSystemEvent | `axe` | 0.287s | `nemesisprime_gs_voyager2015.assetbundle` |

#### 烟雾与气浪 (Smoke/Steam)（共 11 种，列举 Top 10）

| 特效节点名 | 复用角色数 | 驱动事件 | 常见挂点骨骼 | 典型时长 | 来源示例包 |
| :--- | :---: | :--- | :--- | :---: | :--- |
| `smoke_stack_long_left` | 3 | AttachToTransformEvent, PlayParticleSystemEvent, StopParticleSystemEvent | `chop1_torso`, `COG` | 0.873s | `characters.assetbundle` |
| `smoke_stack_long_right` | 3 | AttachToTransformEvent, PlayParticleSystemEvent, StopParticleSystemEvent | `chop1_torso`, `COG` | 0.865s | `characters.assetbundle` |
| `fx_p_grind_smoke` | 1 | PlayParticleSystemEvent, StopParticleSystemEvent | 场景固定/跟随 | 1.221s | `megatron_gs_leader2015.assetbundle` |
| `fx_p_nose_steam` | 1 | PlayParticleSystemEvent | 场景固定/跟随 | — | `tantrum_gs_kabam.assetbundle` |
| `fx_p_nose_steam_left` | 1 | PlayParticleSystemEvent | 场景固定/跟随 | — | `tantrum_gs_kabam.assetbundle` |
| `fx_p_smoke_plume` | 1 | PlayParticleSystemEvent, StopParticleSystemEvent | 场景固定/跟随 | 0.666s | `shockwave_gs.assetbundle` |
| `fx_p_smoke_plume_front` | 1 | PlayParticleSystemEvent, StopParticleSystemEvent | 场景固定/跟随 | 1.571s | `waspinator_gs_deluxe.assetbundle` |
| `fx_p_sniper_smoke` | 1 | AttachToTransformEvent, PlayParticleSystemEvent | `FX` | — | `arcee_gs_deluxe2014.assetbundle` |
| `fx_p_steam_smoke` | 1 | PlayParticleSystemEvent | 场景固定/跟随 | — | `tantrum_gs_kabam.assetbundle` |
| `smoke_stack_left` | 1 | AttachToTransformEvent, PlayParticleSystemEvent, StopParticleSystemEvent | `transformed` | 1.881s | `ironhide_cin_rotf.assetbundle` |

## 五、全部 57 个官方 SP3 舞台参数速查表

可用于挑选**动作底包、分镜参考、节奏模板**（例如想做多段扫射参考风刃/漂移，想做重击慢动作参考擎天柱/汽车大师）：

| 角色包 (`bundle_stem`) | 时长 (s) | 帧数 | 轨道数 | 伤害段数 | `sum(dp)` | FOV 范围 | FX 数 | 特色导演技巧 |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :--- |
| `arcee_gs_deluxe2014` | 7.63 | 229 | 43 | 7 | 1.00 | 40°~40° | 27 | RBParticle, SlowMotion/SpeedCurve, TrailRenderer, 慢放(0.01x) |
| `barricade_cin_dotm` | 6.97 | 209 | 41 | 7 | 1.00 | 45°~50° | 28 | RBParticle, TrailRenderer |
| `blaster_gs_leader2016` | 7.83 | 235 | 46 | 6 | 1.00 | 40°~40° | 32 | DutchAngleRoll, RBParticle, SlowMotion/SpeedCurve, TrailRenderer |
| `bludgeon_gs_rd20` | 6.63 | 199 | 38 | 5 | 1.00 | 40°~40° | 24 | CameraShake, RBParticle, TrailRenderer |
| `bonecrusher_cin_rotf` | 7.00 | 210 | 42 | 5 | 1.00 | 40°~40° | 30 | DutchAngleRoll, SlowMotion/SpeedCurve, TrailRenderer, 慢放(0.19x) |
| `bumblebee_cin_dotm` | 7.17 | 215 | 35 | 8 | 1.00 | 40°~40° | 21 | DutchAngleRoll, RBParticle, SlowMotion/SpeedCurve, TrailRenderer |
| `bumblebee_gs_kabam` | 7.67 | 230 | 47 | 10 | 1.00 | 30°~45° | 34 | RBParticle, SlowMotion/SpeedCurve, TrailRenderer, 慢放(0.05x) |
| `character_matinee_procedural` | 8.50 | 255 | 28 | 3 | 1.00 | 40°~40° | 20 | DutchAngleRoll, RBParticle, SlowMotion/SpeedCurve, 慢放(0.15x) |
| `characters` | 6.33 | 190 | 49 | 3 | 1.00 | 34°~45° | 35 | DutchAngleRoll, RBParticle, SlowMotion/SpeedCurve, TrailRenderer |
| `characters` | 6.67 | 200 | 43 | 7 | 1.00 | 35°~40° | 31 | CameraShake, DutchAngleRoll, RBParticle, SlowMotion/SpeedCurve |
| `cheetor_bw_transmetal` | 7.00 | 210 | 37 | 12 | 1.00 | 0°~40° | 23 | SlowMotion/SpeedCurve, TrailRenderer, 慢放(0.05x) |
| `chromia_gs_kabam` | 11.67 | 350 | 35 | 4 | 1.00 | 38°~38° | 23 | CameraShake, RBParticle, SlowMotion/SpeedCurve, 慢放(0.20x) |
| `cliffjumper_gs_kabam` | 7.50 | 225 | 32 | 1 | 1.00 | 50°~55° | 20 | DutchAngleRoll, SlowMotion/SpeedCurve, 慢放(0.04x) |
| `cyclonus_gs_uw06` | 7.83 | 235 | 43 | 8 | 1.00 | 40°~50° | 30 | SlowMotion/SpeedCurve, TrailRenderer, 慢放(0.07x) |
| `deadend_gs_deluxe2015` | 7.17 | 215 | 35 | 2 | 1.00 | 40°~40° | 20 | RBParticle, SlowMotion/SpeedCurve, 慢放(0.10x) |
| `dinobot_bw_kabam` | 8.17 | 245 | 34 | 8 | 1.00 | 50°~50° | 21 | DutchAngleRoll, RBParticle, TrailRenderer |
| `dirge_gs_deluxe2008` | 7.67 | 230 | 55 | 5 | 1.00 | 30°~45° | 34 | RBParticle, TrailRenderer |
| `drift_cin_aoe` | 7.33 | 220 | 47 | 6 | 1.00 | 35°~35° | 31 | RBParticle, TrailRenderer |
| `galvatron_gs_voyager2016` | 9.17 | 275 | 53 | 3 | 1.00 | 38°~50° | 37 | DutchAngleRoll, SlowMotion/SpeedCurve, TrailRenderer, 慢放(0.15x) |
| `grimlock_gs_mp08` | 7.63 | 229 | 29 | 9 | 1.00 | 35°~35° | 17 | DutchAngleRoll, SlowMotion/SpeedCurve, TrailRenderer, 慢放(0.07x) |
| `grindor_cin_rotf` | 7.00 | 210 | 34 | 3 | 1.00 | 25°~37° | 19 | CameraShake |
| `hotrod_cin_tlk` | 7.17 | 215 | 50 | 3 | 1.00 | 30°~40° | 34 | DutchAngleRoll, RBParticle, SlowMotion/SpeedCurve, TrailRenderer |
| `hound_cin_tlk` | 8.47 | 254 | 46 | 10 | 1.00 | — | 31 | DutchAngleRoll, RBParticle |
| `ironhide_cin_rotf` | 6.17 | 185 | 33 | 2 | 1.00 | 35°~35° | 22 | DutchAngleRoll, SlowMotion/SpeedCurve, 慢放(0.34x) |
| `ironhide_gs_kabam` | 7.50 | 225 | 32 | 1 | 1.00 | 50°~55° | 20 | DutchAngleRoll, SlowMotion/SpeedCurve, 慢放(0.04x) |
| `jazz_gs_twm05` | 8.67 | 260 | 35 | 2 | 1.00 | 42°~60° | 23 | DutchAngleRoll, RBParticle, SlowMotion/SpeedCurve, TrailRenderer |
| `jetfire_gs_leader2014` | 11.67 | 350 | 52 | 3 | 1.00 | 43°~43° | 42 | DutchAngleRoll, RBParticle, SlowMotion/SpeedCurve, TrailRenderer |
| `kickback_gs_kabam` | 9.33 | 280 | 31 | 10 | 1.00 | 40°~50° | 19 | DutchAngleRoll, RBParticle, TrailRenderer |
| `megatron_cin_rotf` | 5.67 | 170 | 37 | 4 | 1.00 | 40°~40° | 27 | DutchAngleRoll, SlowMotion/SpeedCurve, 慢放(0.05x) |
| `megatron_gs_leader2015` | 8.67 | 260 | 44 | 12 | 1.00 | 45°~45° | 31 | RBParticle, TrailRenderer |
| `megatronus_gs_kabam` | 9.00 | 270 | 34 | 4 | 1.00 | 41°~41° | 24 | DutchAngleRoll, RBParticle, SlowMotion/SpeedCurve, 慢放(0.10x) |
| `mirage_gs_deluxe2016` | 6.50 | 195 | 40 | 3 | 1.00 | 30°~45° | 27 | CameraShake, DutchAngleRoll, TrailRenderer |
| `mixmaster_cin_rotf` | 6.97 | 209 | 41 | 5 | 1.00 | 25°~25° | 25 | RBParticle, TrailRenderer |
| `motormaster_gs_voyager2015` | 7.67 | 230 | 32 | 3 | 1.00 | 50°~50° | 18 | RBParticle, SlowMotion/SpeedCurve, TrailRenderer, 慢放(0.03x) |
| `necrotronus_gs_kabam` | 9.00 | 270 | 34 | 4 | 1.00 | 41°~41° | 24 | DutchAngleRoll, RBParticle, SlowMotion/SpeedCurve, 慢放(0.10x) |
| `nemesisprime_gs_voyager2015` | 6.33 | 190 | 49 | 3 | 1.00 | 34°~45° | 35 | DutchAngleRoll, RBParticle, SlowMotion/SpeedCurve, TrailRenderer |
| `optimusprimal_bw_mp32` | 8.83 | 265 | 63 | 5 | 1.00 | 40°~40° | 50 | DutchAngleRoll, RBParticle, SlowMotion/SpeedCurve, TrailRenderer |
| `optimusprime_cin_tf` | 5.00 | 150 | 32 | 5 | 1.00 | — | 18 | CameraShake, SlowMotion/SpeedCurve, TrailRenderer, 慢放(0.25x) |
| `prowl_gs_deluxe2016` | 6.67 | 200 | 32 | 9 | 1.00 | 30°~40° | 19 | SlowMotion/SpeedCurve, TrailRenderer, 慢放(0.35x) |
| `ramjet_gs_deluxe2008` | 7.67 | 230 | 55 | 5 | 1.00 | 30°~45° | 34 | RBParticle, TrailRenderer |
| `ratchet_gs_kabam` | 7.50 | 225 | 32 | 1 | 1.00 | 50°~55° | 20 | DutchAngleRoll, SlowMotion/SpeedCurve, 慢放(0.04x) |
| `rhinox_gs_voyager2014` | 7.00 | 210 | 39 | 21 | 1.00 | 40°~40° | 24 | RBParticle, TrailRenderer |
| `rodimusprime_gs_mp09` | 5.00 | 150 | 34 | 5 | 1.00 | — | 18 | CameraShake, SlowMotion/SpeedCurve, TrailRenderer, 慢放(0.25x) |
| `scorponok_bw_kabam` | 6.93 | 208 | 47 | 6 | 1.00 | 40°~40° | 29 | DutchAngleRoll, RBParticle, TrailRenderer |
| `shockwave_gs` | 7.00 | 210 | 38 | 16 | 1.00 | 40°~40° | 25 | DutchAngleRoll, TrailRenderer |
| `sideswipe_gs` | 6.63 | 199 | 47 | 6 | 1.00 | 35°~45° | 30 | DutchAngleRoll, RBParticle, SlowMotion/SpeedCurve, 慢放(0.05x) |
| `skywarp_gs_leader2015` | 6.67 | 200 | 43 | 7 | 1.00 | 35°~40° | 31 | CameraShake, DutchAngleRoll, RBParticle, SlowMotion/SpeedCurve |
| `slipstream_gs` | 7.00 | 210 | 52 | 30 | 1.00 | 40°~40° | 42 | CameraShake, SlowMotion/SpeedCurve, TrailRenderer, 慢放(0.50x) |
| `soundblaster_gs_mp13b` | 7.13 | 214 | 39 | 5 | 1.00 | 35°~40° | 24 | 标准 |
| `soundwave_gs` | 7.13 | 214 | 39 | 5 | 1.00 | 35°~40° | 24 | 标准 |
| `sunstreaker_gs_deluxe2008` | 7.33 | 220 | 46 | 6 | 1.00 | 35°~35° | 31 | RBParticle, TrailRenderer |
| `tantrum_gs_kabam` | 8.00 | 240 | 41 | 2 | 1.00 | 40°~40° | 31 | RBParticle, SlowMotion/SpeedCurve, 慢放(0.50x) |
| `thundercracker_gs_leader2015` | 6.67 | 200 | 44 | 7 | 1.00 | 35°~40° | 32 | CameraShake, DutchAngleRoll, RBParticle, SlowMotion/SpeedCurve |
| `ultramagnus_gs_leader` | 8.00 | 240 | 39 | 4 | 1.00 | 45°~45° | 25 | RBParticle, SlowMotion/SpeedCurve, TrailRenderer, 慢放(0.10x) |
| `waspinator_gs_deluxe` | 8.00 | 240 | 27 | 2 | 1.00 | 35°~35° | 13 | RBParticle, SlowMotion/SpeedCurve, 慢放(0.30x) |
| `wheeljack_gs_mp20` | 9.17 | 275 | 50 | 2 | 1.00 | 37°~39° | 36 | DutchAngleRoll, RBParticle, SlowMotion/SpeedCurve, 慢放(0.05x) |
| `windblade_gs` | 7.00 | 210 | 52 | 30 | 1.00 | 40°~40° | 42 | CameraShake, SlowMotion/SpeedCurve, TrailRenderer, 慢放(0.50x) |

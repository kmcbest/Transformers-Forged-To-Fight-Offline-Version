# 《Transformers: Alliance》第三方模具移植必读指南（TFTF Porting Playbook）

> **文档定位**：所有来自 ***Transformers: Alliance*** 游戏的第三方模具（含常规战士、持械剑枪角色、飞机载具及鸟兽/机器恐龙变体）向《变形金刚：百炼为战》（TFTF）移植的**第一顺位必读入口总纲**。  
> **阅读顺序**：凡移植 *Alliance* 模具，**必须先完整通读本指南**并严格按黄金脚本模板推进；仅在需要深究某个底层算法、非 Alliance 通用规范或完整门禁命令行时，再按索引跳转阅读三份深度参考文档。

---

## 0. 角色类型路由与参考文档地图

### 0.1 黄金脚本模板选型（严禁从零重写）

| 目标模具特征 | 黄金参考角色 | 必须复制适配的脚本目录 / 文件 |
| :--- | :--- | :--- |
| **汽车跑车系 + 双枪/灵动开合手（Track A）** | **抢劫（Dragstrip）** | [`tools/dragstrip/`](file:///e:/Agent/TFTF-blender/tools/dragstrip/)（贴图 [`build_dragstrip_textures.py`](file:///e:/Agent/TFTF-blender/tools/dragstrip/build_dragstrip_textures.py)、人形 [`build_aligned_dragstrip_robot.py`](file:///e:/Agent/TFTF-blender/tools/dragstrip/build_aligned_dragstrip_robot.py)、载具 [`build_aligned_dragstrip_veh.py`](file:///e:/Agent/TFTF-blender/tools/dragstrip/build_aligned_dragstrip_veh.py)、打包 [`generate_dragstrip_assets.py`](file:///e:/Agent/TFTF-blender/tools/generate_dragstrip_assets.py)） |
| **汽车跑车系 + 单/副手挂枪 + 灵动开合手（Track A）** | **野骑（WildRider） / 打击（Breakdown）** | [`tools/wildrider/`](file:///e:/Agent/TFTF-blender/tools/wildrider/) + [`tools/generate_wildrider_assets.py`](file:///e:/Agent/TFTF-blender/tools/generate_wildrider_assets.py) / [`tools/breakdown/`](file:///e:/Agent/TFTF-blender/tools/breakdown/) + [`tools/generate_breakdown_assets.py`](file:///e:/Agent/TFTF-blender/tools/generate_breakdown_assets.py) |
| **近战持械 + 副手枪械 + 战机** | **史达（Star Saber）** | [`tools/starsaber/`](file:///e:/Agent/TFTF-blender/tools/starsaber/)（贴图 [`build_starsaber_textures.py`](file:///e:/Agent/TFTF-blender/tools/starsaber/build_starsaber_textures.py)、人形 [`build_aligned_starsaber_robot.py`](file:///e:/Agent/TFTF-blender/tools/starsaber/build_aligned_starsaber_robot.py)、载具 [`build_aligned_starsaber_veh.py`](file:///e:/Agent/TFTF-blender/tools/starsaber/build_aligned_starsaber_veh.py)、HITL [`build_hitl_starsaber_assets.py`](file:///e:/Agent/TFTF-blender/tools/starsaber/build_hitl_starsaber_assets.py) & [`BuildStarSaberHITLScene.cs`](file:///e:/Agent/TFTF-blender/tools/starsaber/unity_scripts/BuildStarSaberHITLScene.cs)、打包 [`generate_starsaber_bundle.py`](file:///e:/Agent/TFTF-blender/tools/starsaber/generate_starsaber_bundle.py)） |
| **鸟兽 / 机器恐龙 + 原生变形动作** | **飞标（Swoop）** | [`tools/swoop/`](file:///e:/Agent/TFTF-blender/tools/swoop/)（贴图 [`build_swoop_atlased_textures.py`](file:///e:/Agent/TFTF-blender/tools/swoop/build_swoop_atlased_textures.py)、人形与拆翅 [`build_aligned_swoop_robot.py`](file:///e:/Agent/TFTF-blender/tools/swoop/build_aligned_swoop_robot.py)、载具与拍翅提取 [`build_aligned_swoop_vh.py`](file:///e:/Agent/TFTF-blender/tools/swoop/build_aligned_swoop_vh.py)、注包 [`generate_swoop_bundle.py`](file:///e:/Agent/TFTF-blender/tools/swoop/generate_swoop_bundle.py)、重击/SP2 补丁 [`patch_swoop_heavy_move.py`](file:///e:/Agent/TFTF-blender/tools/swoop/patch_swoop_heavy_move.py) & [`patch_swoop_sp2_move.py`](file:///e:/Agent/TFTF-blender/tools/swoop/patch_swoop_sp2_move.py)、自检 [`validate_swoop_bundle.py`](file:///e:/Agent/TFTF-blender/tools/swoop/validate_swoop_bundle.py)、Unity [`BuildSwoopInspectionScene.cs`](file:///e:/Agent/TFTF-blender/toolchain/unity_build_project/Assets/Editor/BuildSwoopInspectionScene.cs) & [`SwoopSp2Pipeline.cs`](file:///e:/Agent/TFTF-blender/toolchain/unity_build_project/Assets/Editor/SwoopSp2Pipeline.cs)） |
| **双色发光拆分与金属漆校色** | **横炮 / 飞标** | [`tools/sideswipe/generate_sideswipe_bundle.py`](file:///e:/Agent/TFTF-blender/tools/sideswipe/generate_sideswipe_bundle.py) + [`tools/swoop/build_swoop_atlased_textures.py`](file:///e:/Agent/TFTF-blender/tools/swoop/build_swoop_atlased_textures.py) |

### 0.2 四份核心前置/深度参考文档

* **强制门禁执行层**：[`BOT_PORTING_SELF_CHECK_PROTOCOL.md`](file:///e:/Agent/TFTF-blender/re_notes/BOT_PORTING_SELF_CHECK_PROTOCOL.md)（[`validate_port_gates.py`](file:///e:/Agent/TFTF-blender/tools/validate_port_gates.py) 四阶段 Fail-Fast 拦截与 `[SELF-FIX]` 修复矩阵）。
* **全管线技术百科**：[`THIRD_PARTY_3D_MODEL_PIPELINE.md`](file:///e:/Agent/TFTF-blender/re_notes/THIRD_PARTY_3D_MODEL_PIPELINE.md)（特别是 **`§11.16` 史达 HITL 握剑、`§11.17` Alliance 六大核心范式、`§11.18` 飞标专题、`§11.19.6` 双 SubMesh 双色自发光拆分与腔体防遮挡**）。
* **鸟兽非单位缩放专项**：[`BIRD_BEAST_TRANSFORMATION_PIPELINE.md`](file:///e:/Agent/TFTF-blender/re_notes/BIRD_BEAST_TRANSFORMATION_PIPELINE.md)（重点参阅 **`§3` FBX `Lcl Scaling` 剥离与纯 Python 递归 FK+LBS 烘焙公式**；注意其早期章节对重击与发射点的描述已在后期被 `tools/swoop/patch_swoop_heavy_move.py` 的实际方案取代，**代码以 `tools/swoop/` 为准**）。
* **新角色入包防崩铁律**：[`ORIGINAL_CHARACTER_CREATION_GUIDE.md`](file:///e:/Agent/TFTF-blender/re_notes/ORIGINAL_CHARACTER_CREATION_GUIDE.md)（防卡 LOGO、防进战 `SIGTRAP` 闪退：`script_types` 严格升序、`m_PreloadTable` 闭环覆盖、`moves.assetbundle >= 945`）。

---

## 1. Alliance 源 FBX 导入前的四大固有陷阱

相比 FOC（旋风/袭击/吵闹）模具，*Alliance* 游戏的 FBX 普遍存在以下四类工程特性，**导入阶段不处理就会全盘错位或爆炸**：

1. **默认激活载具轨道（假 Rest Pose 陷阱）**
   * Alliance 模型导出时往往默认激活 `Bip001|vehicle_idle01` 动作轨道，一导入 Blender 就会显示为半折叠载具或扭曲站姿。
   * **铁律**：提取人形 Rest Pose 前，必须先对骨架执行 `animation_data_clear()` 并遍历所有 `PoseBone` 复位 `rotation_quaternion / location / scale` 为单位矩阵。
2. **`0.01x` `*_pbr` 外壳容器与正反面校验**
   * Alliance 源网格常带有 `0.01` 全局缩放的 `*_pbr` 父容器，而骨架坐标位于 Armature 空间。读取骨骼关节世界坐标转入网格局部空间时，必须显式使用 `mesh.matrix_local.inverted() @ b.head_local`。
   * **正反面铁律**：导入并转轴落地后，必须第一时间确认**胸甲/面罩朝向 `+Z`（正面）、翅膀/背包位于 `-Z`（背面）**，严禁把人形正反面装反！
3. **3ds Max 非单位与负镜像骨骼 `Lcl Scaling` 剥离大爆炸（鸟兽/细长件/右腿高危）**
   * **正/非等比缩放爆炸**：Alliance 鸟兽、长颈、鸟喙或尾翼骨骼常被 3ds Max 使用非等比缩放调整长度（如 `bird_neck = 0.3366`、`bird_Head = 0.6236`、`beak = 0.4659`）。Blender `EditBone` 强行把 Rest Scale 归 `1.0`，导致头部、鸟喙飞出数米发生断头爆炸。
   * **🚨 负镜像缩放 `Lcl Scaling = (-1, -1, -1)` 右肢漂移陷阱（Swoop 右腿血案）**：右侧肢体骨骼（如 `Bone_R_Thigh`、`Bone_R_UpperArm`、`Bone_R_Hand`、`Bone_Pistol`）常带 `Lcl Scaling = (-1.0, -1.0, -1.0)` 与 `Lcl Rotation Z = 180°`（行列式 `det = -1`）。Blender `EditBone` 强制正交化保持 `det = +1`，**即使手动补回 `scale_mat((-1,-1,-1))`，仍因 `b.matrix_local` 与 `pb.matrix_basis` 坐标轴已被 Blender 篡改，导致 `Bone_R_Thigh` 在第 1 帧与动画中被错误抬升漂浮至膝盖上方**！
   * **唯一正解**：**彻底脱离 Blender `EditBone` / `PoseBone` 算子**！直接用 `io_scene_fbx.parse_fbx` 读取 FBX 原始 `Properties70`（`Lcl Translation` / `PreRotation` / `Lcl Rotation` / `PostRotation` / `Lcl Scaling`）以及 `AnimationCurveNode` 关键帧，在纯 Python 中按 Catmull-Rom 样条与递推矩阵完成 FK + LBS 烘焙及 58 帧提取（`Rx(+90°)` 转换至 Blender `Z-up`），并硬性断言左右对称部位中心误差 `< 0.02m`（源码见 [`build_aligned_swoop_vh.py`](file:///e:/Agent/TFTF-blender/tools/swoop/build_aligned_swoop_vh.py)）。
4. **杂件清理、`Symbol_DC` 肩臂跟随与 `det = -1` Y/Z 轴交换绕序守卫**
   * 清理源包自带废对象（如 `Shadow`、`*_Weapon` 占位壳等）。若模型带 `Symbol_DC`/`Symbol_AB` 阵营浮片且贴于左肩甲/胸甲：若左肩手臂在人形校准中执行了外展旋转（如 `2°`），`Symbol_DC` 必须**同步参与旋转**并绑定至实际父骨（如 `Point L Clavicle -> LeftArm`），切忌错绑到躯干引发肩部悬浮；若载具默认车头朝 `-Z`（如 **Dragstrip F1 重击倒车坑**），必须在载具脚本施加 `Matrix.Rotation(math.pi, 4, 'Z')`（`det = +1`）转正为车头朝 `+Z` 并并排对照供体车头。
   * Blender `(x, y, z)` 映射 Unity `(x, z, y)` 时矩阵行列式 $\det = -1$，在 Unity 导入后必须同步翻转三角形索引并取反切线 `.w`，校验 $\sum \text{Cross}(p_1 - p_0, p_2 - p_0) \cdot n_0 > 0$，确保实测 `fn · vn > +0.85`（[`THIRD_PARTY_3D_MODEL_PIPELINE.md §11.12`](file:///e:/Agent/TFTF-blender/re_notes/THIRD_PARTY_3D_MODEL_PIPELINE.md#L1098-L1106)）。
5. **⚠️ 汽车模具手肘/小臂/膝盖“换名陷阱”与胸口直挺斜切防呆（WildRider / Dragstrip 实测血坑）**
   * **骨骼名左右互换陷阱**：部分 Alliance 汽车人 FBX 膝盖修饰件名字左右颠倒（例如 **`Dummy_Knee_R002` 实际坐标位于 `+X` 左腿，`Dummy_Knee_L002` 位于 `-X` 右腿**）！编写 `VGROUP_MAP` 前必须打印每个顶点组真实重心 X 坐标，严禁盲信名字！
   * **肩臂/锁骨映射区分**：`Point L/R Clavicle`（位于 `X ≈ ±1.91` 大臂顶端）应绑定 `LeftArm / RightArm`；真正位于内侧的 `Dummy_Shoulder_01_L/R001`（`X ≈ ±1.22`）才绑定 `LeftShoulder / RightShoulder`，否则摆臂/待机时整个胸肩会被拉斜（WildRider 胸腰斜切坑）。
   * **躯干腰线渐变融合**：核心躯干 `Point Pelvis / Spine / Spine1` 跨 `Z ∈ [5.40, 6.70]` 必须做 `Hips ↔ Spine ↔ Spine1` 线性渐变权重，否则前倾站姿下胸腰接缝直接错位断裂。

---

## 2. 三指拓扑手部标准化处理（9 骨 `Hand_L/R_1..9` + `Dummy_hand`）

Alliance 角色手部绝非 TFTF 标准的 5 指 30 骨，而是 **`Dummy_hand` + 每侧 9 根骨骼组成的三分支拓扑**（`Hand_*_1..9`：独立拇指、独立食指、中/无名/小指连体铸造的三指套）。**严禁强行按 Y 坐标切分连体指套并套用 30 指骨**，否则进战斗一握拳就会撕裂成飞刺。按角色是否持械分为两条标准轨道：

### 2.1 轨道 B：徒手握拳系（如 Swoop 飞标 —— 收敛合入 `LeftHand` / `RightHand`）

* **权重策略**：先用原模型自有手部指骨烘焙出自然的握拳静止姿态，再将所有 `Hand_L/R_1..9` 顶点权重 **100% 并入母体 `LeftHand` / `RightHand`**，母体 30 根灵动指骨权重全部清零；同时按腕部轴向微调手掌收纳深度防止陷进小臂或悬空。
* **🚨 右拳大拇指对称镜像铁律（Swoop 实战血训）**：
  * **严禁凭直觉手猜右拳拇指四元数旋转轴！**（手猜旋转轴曾导致 Swoop 左手完美握拳，右手大拇指却向外撇直刺向大腿）。
  * **标准公式**：先调好并肉眼确认左拳拇指四元数 `LEFT_FIST_QUATS`，再通过 **Mesh 空间 `X=0` 平面严格轴镜像**推导右拳 `Bone_R_Finger0/01/02` 姿态——保持旋转轴 `Y/Z` 分量不变、反转 `axis.x` 并取反旋转角 `-angle`（实现见 [`build_aligned_swoop_robot.py`](file:///e:/Agent/TFTF-blender/tools/swoop/build_aligned_swoop_robot.py)）。
  * **必查画面**：Unity 检查图中必须产出左、右拳同框微距图，确认双侧拇指均向掌心扣合。

### 2.2 轨道 A / Unity HITL：持近战武器系（如 Star Saber 史达 —— 握柄入掌心 + `+90°` 刃向校正 + 网格焊接）

* **HITL 可视化对位**：提取 `Hand_R_1->4->5`（拇指）、`Hand_R_2->6->7`（食指）、`Hand_R_3->8->9`（连体三指）在 Unity 中搭建可交互微调台（[`BuildStarSaberHITLScene.cs`](file:///e:/Agent/TFTF-blender/tools/starsaber/unity_scripts/BuildStarSaberHITLScene.cs)），驱动拇指/指节包络剑柄时**统一使用 `Quaternion.FromToRotation` 计算目标朝向差，严禁手算 `Vector3.Cross`**。
* **放准手心与刃向校正（Star Saber 踩坑总结）**：
  1. 先把剑柄中心锚定嵌入 `RightHand` 掌心袋区（防止剑悬浮在指尖外或穿破手背）；
  2. 通过 `swordMesh.bounds.size` 自动识别剑身最长轴，在 `swordLocalRotationEuler.z` 施加 **`+90°`** 等轴向修正，确保剑刃平面与护手朝向完全贴合母体持剑动作（严禁“竖刃变横刃”或刀背砍人）；
  3. 对位定稿后在 Unity 中调用 `BakeMesh()` 冻结手指与剑体位置，焊接融合至母体 54 骨的 `RightHand`。
* **🚨 Unity `.asset` 网格写盘生死线**：
  * **严禁对运行时 `new Mesh()` 调用 `EditorUtility.CopySerialized(built, existing)`**（Unity 2020 Editor 下会静默丢失 C++ `m_VertexData` 与索引更新，导致旧顶点+新索引撕裂甚至游戏隐形）。
  * 必须使用 **`existing.Clear(false)` 后逐属性写回**，或直接 **`AssetDatabase.DeleteAsset` + `AssetDatabase.CreateAsset` 全量重建**。

### 2.3 轨道 A 进阶：跑车系灵动开合手（Dragstrip / Breakdown / WildRider —— 张手+握拳双兼顾，拒绝指节断层与拇指隐身）

若角色复用母体完整 30 指骨动作（如展示待机、SP1 张手、艾丽塔/阿尔茜同款张手胜利动作、重击握拳），需采用 **Track A 灵动开合手**：
1. **静态张开手势对齐供体 `m_BindPose`**：先清空 `Bip001` 载具动作，将默认半蜷 4 指按关节微调展开贴合竖直 `-Z`，并将下垂拇指按 Mesh 空间抬前至 `-Y`（同时严格按 `X=0` 镜像至右侧，源码见 [`build_aligned_dragstrip_robot.py`](file:///e:/Agent/TFTF-blender/tools/dragstrip/build_aligned_dragstrip_robot.py)、[`build_aligned_wildrider_robot.py`](file:///e:/Agent/TFTF-blender/tools/wildrider/build_aligned_wildrider_robot.py)）。
2. **禁止强拆连体三指，统一绑定防撕裂**：
   * 食指 `3/6/7`（或 `Finger1/11/12`）映射 `Index1/2/3`；连体三指套 `2/8/9`（或 `Finger2/21/22`）**统一锁定映射 `Middle1/2/3`**，绝不按 Y 轴切分。
3. **🚨 拇指短节“全绑 `Thumb1` 后倒折隐身”血案与 `map_thumb_y` 分节对位（WildRider 莽撞实测坑）**：
   * **误区复盘**：若把手掌整体偏薄/偏后（如 WildRider `Bone_*_Hand` 比 Prowl 靠后 `12~15cm`）的 Alliance 拇指短节直接全部映射到 `Thumb1`，会导致 `80%+` 的拇指体积停留在母体 `Thumb1` 旋转枢轴（如 Prowl `Y_b = -0.311`）**后方**！一旦播放 `TeamSelect_Agile_idle`、`char_idle` 或 `jab_L` 握拳动画，拇指顺应枢轴**反方向旋转折入手掌内部，实机画面中左右手大拇指会双双“消失”**！
   * **标准解法（`map_thumb_y` + 枢轴软切分）**：
     1. 先核查供体 `Thumb1/2/3` 是否沿 `-Y_b` 共线同向（Prowl / Mirage / Sideswipe 均成立）；
     2. 实施 $C^0$ 分段线性 **`map_thumb_y`**：保持根部插座（`y >= -0.150`）与 `Bone_*_Hand` 焊接，将指身沿 `-Y_b` 平滑延展至 **`~ -0.74..-0.76m`**（略超 `Thumb2 = -0.656m`，切忌拉过长至 `-0.92m` 否则持枪搭胸动作 `TwoHnad_R_attackRanged_01` 中左手拇指会像天线一样过长翘起），同步略向手掌外侧（`±0.06m`）及上方（`+0.05m`）避让掌壁；
     3. 在 `4b` 中按母体真实枢轴高度做 `±0.045m` 软过渡切分：**`Hand`（`y > -0.311`）↔ `Thumb1`（`-0.311 .. -0.656`）↔ `Thumb2`（`< -0.656`）**。凡落在 `Thumb1` 后方的根部顶点 100% 锁定给 `Hand`，彻底根治反折藏入掌心问题。
4. **🚨 `map_finger_z` 必须锚定“近端关节枢轴（Bone Head）”而非几何中点（Dragstrip 指节断层血坑）**：
   * 仅对齐各指节中点会导致 `Bone Finge_*_3/2` 底端与 `L_6/8` 铰链枢轴落在母体 `Index2/Middle2` 上方 `5~10cm`，一旦手指弯曲 `90°`，下段指骨向后甩出并撕开巨大黑缝！
   * 必须实测 `Bip001` 原生手指各骨近端 `head.z`，用 $C^0$ 连续分段线性插值把腕缝以上冻结、三道近端关节枢轴严格映射对齐至母体 `m_BindPose` 的 `Index1/2/3` & `Middle1/2/3` 枢轴高度。
5. **🚨 独立硬壳指节的 `±0.045m` 双权重融合**：
   * Alliance 手指每节是互不共顶点的独立硬壳块，即使关节对准后，在 `90°~100°` 深握拳时硬直角端面仍可能露缝或上袖穿背；必须在 `Index1/2/3` 与 `Middle1/2/3` 三个关节高度 `±0.045m` 区间内施以线性双权重混合（上袖 `> +0.045m` 锁定归属上一节，枢纽处 `50%/50%` 过渡），实测实现从 `0°` 彻底张开到 `100°` 紧握全程零断裂。

---

## 3. 副手借用/外挂远程武器规范（`PropsController` + 对象池 + 图集 + 音效）

若需为 Alliance 角色副手配置远程枪炮等外挂 Props（例如给 Star Saber 左手补配 `StarSaberGun`，总结自 [`THIRD_PARTY_3D_MODEL_PIPELINE.md §11.17`](file:///e:/Agent/TFTF-blender/re_notes/THIRD_PARTY_3D_MODEL_PIPELINE.md#L1215-L1283)）：

1. **Main 与 `_lw` 双预制体同步挂载**：武器网格与骨骼节点必须**同时**绑定挂载到主 Prefab 与轻量化 `_lw` Prefab 的对应手腕节点（如 `LeftHand`）下。
2. **同步修正 `PropsController` 初始化配置**：光改 Prefab Transform 无效！必须在角色蓝图/组件所属 `PropsController` 数据（如 `_props["gun"]`）中，精确写入 `InitProps()` 依赖的 **`RootPath`、`PositionOffset`、`RotationOffset`**，并把源枪械模型尺幅缩放到匹配母体尺度（如 `4.0x`）。
3. **发射事件、投射物重命名、`UnityPy` 浅拷贝防回写覆盖与双 `PrefabList` 对象池**：
   * 远程动作帧中需配置匹配出手节奏的 `PropMoveEvent`；
   * 借用或定制的子弹 Prefab 需与招式配置名严格一致，并在双 `PrefabList` 对象池列表完成注册，否则开火瞬发空包弹或空指针闪退。
   * **🚨 `UnityPy copy.copy(tmpl)` 克隆投射物/节点静默被覆盖致命坑（Dragstrip SP2 哑火血案）**：
     * 借用他包投射物（如 `projectile_hotrod_bullet` / `projectile_megatron_gs_bullet`）时，用 `copy.copy(tmpl_go)` 克隆并修改 `path_id` + `save_typetree(tree)` 后，浅拷贝对象的底层 `.reader` **在重新保存重载前依然指向模板 `tmpl_go` 字节流**！
     * 后续同一轮遍历若对 `GameObject` / `MonoBehaviour` 执行 `obj.read_typetree()` 替换 `CAB` 并写回，会直接把刚克隆好的新投射物静默还原覆盖成旧模板名（`projectile_optimus_bullet`），导致游戏内 SP2 最后一击直接哑火无子弹！
     * **铁律**：注入克隆体后必须维护 `injected_set`，在后续全局 `CAB` 替换遍历中 **`if obj.path_id in injected_set: continue` 显式跳过**，并在保存后断言确认目标投射物 `m_Name` 完好保留。
   * **🚨 双持枪口朝向翻转排查**：若远程开火时枪口朝向自身背后（例如 Alliance 枪管节点带有负缩放或 `+X/-X` 反向），优先检查骨骼/节点的 `LocalScale`（如 `sx = 1f` 与否）以及枪网在 Blender/Unity 中的枪口朝向是否与供体匹配（详见 [`build_dragstrip_weapons_fbx.py`](file:///e:/Agent/TFTF-blender/tools/dragstrip/build_dragstrip_weapons_fbx.py)）。
4. **共享图集象限与 FSB5 音频追加**：
   * 武器贴图统一合入角色主图集的独立 UV 象限（如 `U ∈ [0.5, 1.0]`），共享同一个 PBR 材质避免额外材质槽溢出；
   * 补充远程开火音效时，将音频按 FSB5 流格式追加至对应 `.resource` 尾部并保持 `AudioClip` 元数据对齐。
5. **母体废旧武器干净屏蔽（`_wpns_` 清零）**：
   * 若借用的母体自带多余默认武器容器（如 `_wpns_`），注入产物时必须三保险彻底关停：`m_IsActive = False`、`SMR.m_Enabled = False`、`m_LocalScale = (0, 0, 0)`。

---

## 4. 贴图、双眼、3D 阵营标与 Grimlock 官方金属质感校准

Alliance 原生贴图与 TFTF Kabam `EB/Character/PBR` 管线存在结构性差异，直接直出必定发黑、灰白过曝或错亮额头：

### 4.1 `Tx_*_D.png` Alpha 缩放黑化死坑 & `Tx_*_S.png` 通道语义

* **致命黑化陷阱**：Alliance 的 `Tx_*_D.png` **机身大半区域 `Alpha = 0`**！若直接调用 `Image.resize(..., Image.LANCZOS)`，PIL 的 RGBA 预乘滤波会把零 Alpha 周边的像素全部乘成 `(0, 0, 0)` 黑碳！
  * **铁律**：缩放贴图前**必须先执行 `.split()` 剥离 `RGB` 与 `A` 通道**，单独缩放 `RGB` 后再分别处理各控制通道。
* **Alliance `Tx_*_S.png` 通道映射**：
  * **`S.R`** = 高光/金属反射提示；**`S.G`** = 光泽/粗糙度参考（映射到 `RAOE.R`）；**`S.B`** = 原模型自带烘焙 AO（应混合至 `RAOE.G` 保住装甲沟壑层次）。
* **`Tx_*_D.png` Alpha 真实身份 = 原生眼睛/光学器件发光遮罩**：原画师已把眼部/护目镜透光掩码埋在漫反射 Alpha 通道里！

### 4.2 双眼精准点亮与严防“误亮额头”

* **血案复盘**：Swoop 早期曾凭经验手写 UV 盒 `[888..965, 648..674]` 点亮发光遮罩，结果游戏内双眼乌黑，**前额头盔眉骨却亮起一大块蓝灯**——实测真正的人形眼缝位于 `[948..992, 638..652]`，翼龙眼位于 `[600..666, 5..34]`！横炮（Sideswipe）真瞳孔更是仅有 `4×5` 像素（`[1748..1753, 744..748]` 与 `[1748..1753, 828..832]`）。
* **标准核验流程**：
  1. 用脚本提取 `Tx_*_D.png` 的 Alpha 非零独立像素连通域（ROI）；
  2. 在 Blender 中直接选取头部眼眶对应三角面，回查真实 UV 坐标区间并交叉核对；
  3. 只对真眼核心像素赋值 `RAOE.B = 200~255`，**面部其余区域 `RAOE.B` 严格清零**。

### 4.3 拒绝灰模过曝：对齐官方钢锁（`grimlock_gs_mp08`）金属质感基线

| 参数项 | ❌ 典型过曝错调 | ✅ 官方 Grimlock 实测标尺 / Swoop 校准值 | 实际观感差异 |
| :--- | :--- | :--- | :--- |
| **`_Color` / `_base_col`** | `0.95` / `1.0` | `_Color ≈ 0.255~0.65`，`_base_col ≈ 0.50~0.56` | 过曝写法把车身洗成发白塑料/灰模；收敛标尺保留重金属反差 |
| **`_roughness_range` / 清漆** | 偏低或无清漆 | `_roughness_range = 1.0`，`_clearcoat_reflectance_range = 0.10` | 恢复装甲清漆光泽与高光边缘锐度 |
| **`NM.B`（金属度）/ `RAOE.R`** | 金属低、粗糙高 | `NM.B ≈ 143~214`（Swoop 取 `~150`），`RAOE.R ≈ 59~69` | 抑制粉质哑光感，体现战损金属冷冽质感 |
| **`RAOE.G`（AO）/ 色彩增强** | 全局无脑线性提亮 | `RAOE.G ≈ 197`（深缝压暗），HSV 饱和度增 `~1.45x` | **严禁拉高暗部缝隙亮度**，确保机械黑缝深沉、彩漆鲜艳饱和 |

### 4.4 单材质单色物理限制、双 SubMesh 拆分与 `Symbol_AB` 胸标四铁律

* **着色器物理限制**：Kabam `EB/Character/PBR` 的自发光公式为：
  $$\text{Emissive} = (\text{RAOE.B})^2 \times (\text{\_emissive\_intensity\_col.rgb})^2 \times \text{Overbright}$$
  `_emissive_intensity_col` 是材质级全局统一变量（Uniform Vector4），**单个 Material 实例在数学上绝对无法同时发出蓝光（眼）和红光（胸口阵营标/车灯）**！
* **双 SubMesh / 双材质槽物理分离架构**（源自 Sideswipe `§11.19.6` & Swoop 实战）：
  1. **网格分槽**：全机身与蓝眼保留在 `SubMesh 0`（绑定主材质 `MAT_ROBOT_PID`，`_emissive_intensity_col = (0.04, 0.52, 1.0, 0.0)`，`Overbright ≈ 18.0`）；单独将胸口 `Symbol_AB` 红标面（或透光车灯/腔体底面）拆为 **`SubMesh 1`**。
  2. **借用闲置同 Shader 材质槽**：从供体包中挑一个同 Shader 的闲置材质（如 `MAT_EMBLEM_PID` 或 `MAT_WEAPON_PID`），写入 `m_Materials[1]`（Main 与 `_lw` 双 Prefab 同步写入），设定**纯深红 `_emissive_intensity_col = (1.0, 0.0, 0.0, 0.0)`** 并**压低 `Overbright ≈ 9.0`**。
     * **🚨 防粉红铁律**：红标若把 `Overbright` 设成 `22~24` 且漫反射泛白，经移动端 ACES HDR 色调映射后会严重发粉变成“粉红标志”！压低至 `9.0` 配合纯红通道即可发透正红！
  3. **🚨 `Symbol_AB` `UVMap` vs `UV0` 合并黑底巨坑**：Blender 给 `Symbol_AB` 新建默认 `"UVMap"` 后若 `join()` 进主网，而主网 UV 层叫 **`"UV0"`**，两组 UV 不会合并，`Symbol_AB` 会落进 UV1（着色器不读），进游戏直接采样 `(0,0)` 黑点！**合并前必须把 `Symbol_AB` 的 UV 层重命名为与主网 100% 同名（如 `"UV0"`）**！
  4. **防 Z-Fighting 抬出**：`Symbol_AB` 红标贴片必须沿胸甲外法线（如 `-Y`）微抬出 **`0.025~0.037m`**，且黑底垫片保留在枪灰主材质槽（`SubMesh 0`），彻底根治凹槽黑色多边形遮挡或闪烁（车灯类腔体同步见 `§11.19.6`）。

---

## 5. 自带变形动画提取、载具尺寸对齐与跨供体引用铁律

### 5.1 提取原生拍翅/载具循环动作与战机骨架映射

* **提取原则**：对于 Swoop 这类自带 `vehicle_idle01` 循环动画（58 帧、双振翅周期）的模具，先用 `§1.3` 的 FBX 原始 `Lcl Scaling` 逆解算法恢复无畸变局部旋转，再按解剖对应关系重映射到借壳战机 `COG` 子骨链（例如内翼/外翼/翼尖导弹分别绑定对称翅膀骨，且内-外翼过渡带使用 **50/50 线性渐变权重**消除向下扑动时的折角黑线）。
* **注入状态机与 🚨 `CAR_AOC` 过渡拆件全槽位包装铁律（防变形瞬间散架）**：
  * 仅覆盖 `Jet/Car AOC` 的循环待机/重击槽位（`[5, 12, 16]`）**绝对不够**！供体战机在展厅点击变形进入/退出（`slot[15]` `prop_levelup_transformEnter` / `slot[14]` `prop_levelup_transformExit`）、战斗入场（`slot[17]`）、抽卡（`slot[13]`）、SP3（`slot[04]`）及受击倒地（`slot[10, 11]`）时会播放供体原版 `_transformed` 动画，把 `chop1_*` 子骨按战机零件拆成十块飞散！
  * **标准解法**：在 Unity 工具脚本（[`BuildSwoopInspectionScene.cs`](file:///e:/Agent/TFTF-blender/tools/swoop/unity_scripts/BuildSwoopInspectionScene.cs) `BuildWrappedTransformClip`）中用 `PlayableGraph` 采样上述 7 个供体动画，**仅保留 `Reference` 与 `Reference/COG` 的整机翻转/飞行轨迹（不覆盖 `Reference` 缩放以免破坏 `1.53x`）**，而将全部有效 `Reference/COG/chop1_*` 子骨锁定采样为飞标完整拍翅姿态；导出并注入后将 `CAR_AOC` 全部 `[4, 10, 11, 13, 14, 15, 17]` + `[5, 12, 16]` 槽位完整接管并纳入 `m_PreloadTable` 闭环！

### 5.2 载具真实比例对齐（不破 `BindPose` 的安全缩放法）

* **先对参照物再定倍率**：导入后切勿想当然沿用 `1.0x` 载具比例！必须在 Blender/Unity 中对比**同个零部件在人形与载具上的绝对长度**（例如 Swoop 双肩与翼龙双翼挂载的是同一对导弹仓，经实测对比需要 `4.866 / 3.169 ≈ 1.53x` 才匹配，否则翼龙形态整体显小一圈）。
* **安全等比放大技法**：先核查目标 `AOC` 中是否有动画曲线写入 `Reference` 节点的缩放属性；确认无曲线覆盖后，直接在注入阶段修改 Main 与 `_lw` 双 Prefab 下 **`transformed/Reference` Transform 的 `m_LocalScale`**（如 `(1.53, 1.53, 1.53)`）。这样既能让整只载具按理想倍率完美等比放大，又完全不触碰任何骨架 `BindPose` 与 `TransformedStateScaleEvent`！

### 5.3 动作高度借用、实测发射点与 `m_FileID` 跨供体铁律

1. **禁止“只改发射不看动作高度”与 🚨 汽车载具 180° 倒车重击坑**：
   * 借用钢锁火球（`grimlock_fireball`）绝不等于借用钢锁贴地喷火动作！Swoop 等飞行类重击应借用红蜘蛛空中悬停动作（`StarScream_Normal_attackHeavy`），在战机悬空高度变形为翼龙后吐火球。
   * **汽车载具默认朝 `-Z` 倒车坑**：部分 Alliance 汽车 FBX 清除动画 Rest 后车尾朝向 `+Z`、车头朝向 `-Z`（如 **Dragstrip 重击变形冲刺变成车尾倒行撞人**）。导出载具 FBX 前必须在载具对齐脚本中显式检验前鼻翼/挡风玻璃/车徽坐标在 `+Z`，若反向则施加 `Matrix.Rotation(math.pi, 4, 'Z')`（`det = +1`）转正，并在 Gate 3 与供体车头同框校验。
2. **禁止凭脑补硬写投射物 `po` 偏移**：如果在游戏内发现火球从身体下方很远窜出而非从嘴巴吐出，根本原因是 `po` 偏移未按实机缩放与动作帧姿态算准。
   * **唯一正解**：在 Unity 无头场景中加载目标 Heavy 动画 Clip，于实际发射帧（如 `f=11/12`）调用 `BakeMesh()` **直接读取变形嘴尖/炮口顶点（`BeakMouth`）的世界/根节点坐标**（例如 Swoop 在 `patch_swoop_heavy_move.py` 中据此把火球 `po` 修正为 **`(0.0, 11.4, 2.8)`**），一针见血锁死发射点！
3. **🚨 `m_FileID` 跨供体逐包核查铁律（重击载具隐形头号元凶）**：
   * **绝对禁止把 A 供体的外部文件 `m_FileID` 硬编码复制到 B 供体脚本中！**
   * **血案实录**：外部共享动画包 `character_anim_procedural.assetbundle` 在 Skywarp / Starscream 的依赖表里是 **`m_FileID = 3`**；但在 **Ramjet** 中，**`m_FileID = 3` 指向的是 `character_fx`**，真正的 `character_anim_procedural` 位于 **`m_FileID = 5`**！把 `FileID=3` 填进 Ramjet 供体包会使重击动作片段静默加载失败，表现为“飞标重击能出火球，但翼龙身体完全消失”！
   * **铁律**：编写 `generate_<bot>_bundle.py` 前，必用脚本打印供体 `env.file.files` 中 `externals` 列表，逐条确认每个 `.assetbundle` 对应的真实 `m_FileID`。
4. **SP3 Matinee 节点命名契约**：若移植角色后续适配自定义/借用 SP3，必须保留供体 Prefab 原生 `cha_<donor>_00` / `cha_<donor>_01` 层级与命名约定以防过场动画脱靶（详见 [`THIRD_PARTY_3D_MODEL_PIPELINE.md §11.17`](file:///e:/Agent/TFTF-blender/re_notes/THIRD_PARTY_3D_MODEL_PIPELINE.md#L1254-L1283) 与 [`SP3_WHITEBOX_NATIVE_MATINEE_ARCHITECTURE.md`](file:///e:/Agent/TFTF-blender/re_notes/SP3_WHITEBOX_NATIVE_MATINEE_ARCHITECTURE.md)）。

### 5.4 跨角 SP 动作无缝缝合与“平时收起 / 招式动态展开”Generic Prop 双轨架构（飞标 SP2 实战）

当角色需要把“A 角色近战连段（如反冲 SP2 第 3 击起的旋风翼切割）”与“B 角色悬停/射击动作（如喷气机 SP1 双发导弹）”缝合成独有 SP2，且**背部折叠翅/装甲仅在必杀高光瞬间展开、平时保持收纳**时，严禁直接永久展开 `_00` 主网格，应采用以下双轨方案（详见 [`BIRD_BEAST_TRANSFORMATION_PIPELINE.md §7`](file:///e:/Agent/TFTF-blender/re_notes/BIRD_BEAST_TRANSFORMATION_PIPELINE.md)）：

1. **人形本体 Humanoid `typeID = 95` 肌肉缝合（绝不输出 `typeID = 4`）**：
   * 沿用 [`TRIPLE_CHANGER_ARCHITECTURE_GUIDE.md §六`](file:///e:/Agent/TFTF-blender/re_notes/TRIPLE_CHANGER_ARCHITECTURE_GUIDE.md) 验证过的方案：在 Unity 无头环境用 `PlayableGraph` 采样多个官方动作碎片，中间插入平滑过渡桥（如飞标从旋风直立姿过渡到**前倾腾空悬停发弹姿（方案 B）**），通过 `HumanPoseHandler.GetHumanPose / SetHumanPose` 连同 `RootT/RootQ` 一并转回 FBX 后导入为 **`AnimationType.Human`（锁定供体 `Avatar`）**，保证产出纯 `typeID = 95` `m_MuscleClip`。
   * **多段连招“留人继续挨打”**：第一段终结 `HitMoveEvent`（如飞标旋风第 8 击）必须把 **`hd["db"] = False`**（不击倒）并控制合适 `kb`，把敌人留在攻击窗口内接续第二段导弹；全场全部打击与投射物 `hd["dam"]` 与 `hd["m"]` 之和严格归一化为 `1.00`。
   * **Root Motion / 悬空实测**：凡涉浮空发弹，必须在编译后的 Clip 上实测各发射帧根节点相对坐标（`PROJ_R_POS_f41` / `PROJ_L_POS_f56`）与枪口特效 `Spine1` 偏移，切忌照搬地面招式的 `po`。
2. **「平时收起、招式动态展开」Generic Prop 双轨解耦（以 Ramjet `chest` 通道为例）**：
   * **零跨骨混合拆网**：在 Blender 中把主网 `_00` 里的纯翅膀面剥离为独立 `cha_<bot>_wpns_wings.fbx`（主体归零无翅），**严禁把受 3ds Max 负缩放污染的父矩阵直接乘进骨骼矩阵**——必须沿用 `§1.3` `parse_fbx` 的 `m_mesh_fbx.inverted() @ get_fbx_mat(node)` 计算 `Swoop_Wings_SP2` 的世界/COG 局部展开帧，避免翅膀折断或穿透肩炮。
   * **借用休眠 Prop 并隔离旧挂件**：将翅膀重蒙皮至供体自带 `chest`（`RootPath = "character_model/Reference/Hips/Spine/Spine1"`, `InitFlags = -9`，子骨 `hinge_l / rocket_l / hinge_r / rocket_r`），用 `cogTr.InverseTransformPoint` 计算 `bindposes` 与 `f=0` 折叠态 Rest 变换并同步写入 Main 与 `_lw` 双 Prefab；**必须同步清理 `_props["chest"]["_renderers"]`** 剔除供体无关挂件（如 `wpns_rockets`），防止引擎在切状态时重激活旧零件。
   * **🚨 `CHEST_AOC` 冗余槽全面兜底**：不仅要绑定 `weaponAnim11`（`slot[86]`）到 `Swoop_Wings_SP2`，还必须将 **`weaponIdle`（`slot[80]`）、`weaponAnim1`（`slot[75]`，否则播 SP1 时原版动画会掀翅！）、及 `prop_*`（`slot[68..71]`）全部覆写为 `Swoop_Wings_Idle`**，并把两条 Generic Clip 纳入 `m_PreloadTable`；最后在 `moves.assetbundle` 的 `f=0` 插入 `PlayPropAnimatorStateMoveEvent(pn="chest", sn="weaponAnim11")`，并将旋风 `TrailMoveEvent` `po` 更新为**展开态翼尖坐标**。
3. **⚠️ Unity Batchmode 同脚本“编译 + 渲染验帧”避坑**：
   * `BuildPipeline.BuildAssetBundles()` 执行期间会使同一脚本内先前 `AssetBundle.LoadFromFile` 加载并实例化的供体句柄失效（导致人形 Animator `Avatar` 丢失而站桩不动，且触发 `MissingReferenceException`）。必须在调用 `BuildAssetBundles` **之前** `DestroyImmediate(inst); ramBundle.Unload(true);`，待打包完成后用**全新加载的 Bundle 实例 + 人体/Prop 双 `AnimationPlayableOutput`** 完成关键帧渲染；销毁判断严禁使用 C# 空条件运算符 `?.`，必须显式判断 `if (bundle != null)`。
   * **🚨 Unity Batchmode 多帧连拍 `SkinnedMeshRenderer` GPU 矩阵缓存坑（小淘气 SP1 实战沉淀）**：在无头 `for` 循环中连续执行 `PlayableGraph.Evaluate(dt)` + `cam.Render()` 时，Unity 2020.3 的 GPU 蒙皮矩阵缓存可能延迟刷新，导致身体网格停留在旧帧姿势而挂载在 `RightHand` 下的武器却飞到新帧坐标（造成“武器悬空数米”的假象）。必须在预览循环前对所有参与渲染的 `SkinnedMeshRenderer` 显式设置 **`smr.forceMatrixRecalculationPerRender = true; smr.updateWhenOffscreen = true;`**。
4. **单手持械 SP 招式缝合与闲置挂点复用（小淘气 SP1：Mixmaster 双脚蹬 + 落地接救护车单口扳手抡砸）**：
   * **静默手部武器优先复用独立 Prop 槽 + 克隆专属材质**：当供体（如克劳莉娅）右手已有双武器槽（`axe` 供 SP2、`secondaxe` 供 SP1 且默认 `InitFlags=0, m_Enabled=False`），且目标动作段内（如救护车 SP1 `f10..f65`）武器相对于 `RightHand` 保持绝对静止时，**无需制作额外 Prop 动画剪辑**。只需为自制武器（如 `cha_nautica_wrench`）克隆独立 `Mesh` / `Material`（切忌覆写供体与双枪共用的 `wpns_a` 贴图！）/ `3×Texture2D`，绑定到 `secondaxe` 的 Main + `_lw` 双 SMR，将 `PropsController` 中 `secondaxe` 的 `PositionOffset/RotationOffset` 归零并将精确掌心握点写入 `secondaxe/Reference`（同步覆盖同名冗余 `secondaxe` 节点以确保 `TrailMoveEvent` 的 `Transform.Find` 与 `PropsController` 指向完全一致），即可在招式落地帧（`f=31`）用 `PropMoveEvent(p="secondaxe", en=True)` 精准呼出武器并沿卡钳尖端拉出刀光拖尾。
   * **打包前终包直测铁律**：生成 `assets_redeco/<bot>.assetbundle` 后，应直接加载磁盘终包（不做任何运行时代码覆写）播放包内 `Nautica_GS_attackSpecial_01` 并截取武器握持特写（`VerifyFinalBundle`），确认拇指与四指紧扣握柄无浮空穿模后，再执行 `compress_character_bundle.py` 压缩与 `build_apk.py` 打包。

---

## 6. 标准作业流程与 Alliance 专属验收红线（Fail-Fast Checklist）

### 6.1 四阶段命令式机械门禁

复制并改造 `tools/starsaber/` 或 `tools/swoop/` 后，每完成一步必须立即运行 [`tools/validate_port_gates.py`](file:///e:/Agent/TFTF-blender/tools/validate_port_gates.py)：

```powershell
$env:PYTHONIOENCODING="utf-8"
python tools\validate_port_gates.py tex    --tex-dir 3rd-party-models\<Bot>\02_textures
python tools\validate_port_gates.py fbx    --fbx-dir 3rd-party-models\<Bot>\03_fbx
python tools\validate_port_gates.py mesh   --bundle toolchain\unity_build_project\AssetBundles\<bot>_mesh.assetbundle
python tools\validate_port_gates.py bundle --bundle assets_redeco\<bot>.assetbundle --bot <bot_id>
```

> 若使用独立强化校验（如 [`validate_swoop_bundle.py`](file:///e:/Agent/TFTF-blender/tools/swoop/validate_swoop_bundle.py)），同步核查 **所有引用 Clip `m_FileID` 有效性**、`m_PreloadTable` 闭合、`script_types` 严格升序、`moves.assetbundle >= 945` 与服务端蓝图/头像资产对齐。

### 6.2 Alliance 专属 6 项视觉红线（Agent 必须用读图工具逐项核验后才能交付）

- [ ] **红线 1（正反朝向）**：人形胸甲、面部确定面向 `+Z` 正前方，翅膀/背包在 `-Z` 背后。
- [ ] **红线 2（三指与武器微距）**：左/右拳同框特写、展示待机（`TeamSelect_*_idle` / `char_idle`）、轻拳握拳（`jab`）与张手（`SP1`）下均须核验**双侧大拇指清晰外露无倒折隐身**、四指紧握与张开均无指节裂口；若持剑/枪，确认剑柄深入掌心且刃向旋转 `+90°` 正确、枪械 `PropsController` 与 `LeftHand` 无浮空穿模且长比例手部动作（`ranged`）拇指无畸形长刺。
- [ ] **红线 3（双眼 ROI 与防误亮额头）**：近景头部确认发光像素精准落在双目眼眶，**额头/眉骨零蓝块误亮**。
- [ ] **红线 4（`Symbol_AB` 双色分层与防粉红）**：胸口 `Symbol_AB` `UV0` 与主网合并正常、无黑底或 Z-Fighting 闪烁；`SubMesh 1` 使用压低后的 `Overbright ≈ 9` 发出纯正红光，未过曝成粉红色。
- [ ] **红线 5（Grimlock 级金属质感）**：与官方 `grimlock_gs_mp08` 并排对比，呈厚重饱和的金属漆光泽，绝无发白灰模过曝感，黑色机械沟壑对比鲜明。
- [ ] **红线 6（载具尺度、对称完整性与变形连贯）**：载具共件（如双侧导弹）比例与人形协调（如 `1.53x` 对齐）；后视微距确认左右后腿等带负缩放镜像件 100% 对称无飘移；`LevelupEnter/Exit` 中途帧完整无拆件散架；重击演示帧确认载具实体正常显现（`m_FileID` 正确）、空中悬停高度正确、火球/弹道从实测嘴尖/炮口顶点正中喷出。

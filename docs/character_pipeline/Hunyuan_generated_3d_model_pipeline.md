# 混元 AI 生成 3D 模型（Hunyuan3D）专属适配与避坑指南

> **文档定位**：本文档是 **Tencent Hunyuan3D（混元 3D）AI 生成模型** 接入《变形金刚：百炼为战》（TFTF）离线版的**专属适配与排错手册**，基于小淘气（Nautica / `nautica_gs`）与赛天骄（Solus Prime / `solus_gs`）两个从零手搓角色的完整实战经验沉淀。
>
> **前置流水线依赖（阅读本文前必看）**：
> 本文不重复通用角色移植与打包流程，所有标准骨骼嫁接、Unity AssetBundle 构建、CAB 重映射、Portrait 生成与 APK 打包均以以下通用规范为前置依赖：
> 1. [ORIGINAL_CHARACTER_CREATION_GUIDE.md](ORIGINAL_CHARACTER_CREATION_GUIDE.md) — 原创角色全流程（注册表、ID、Prefab 容器、本地化与战力配置）
> 2. [BOT_PORTING_SELF_CHECK_PROTOCOL.md](BOT_PORTING_SELF_CHECK_PROTOCOL.md) — 通用借模自检门禁（Gate 1~4：骨骼数量、UV 范围、权重完整性、Unity 侧对照渲染）
> 3. [ALLIANCE_MODEL_PORTING_GUIDE.md](ALLIANCE_MODEL_PORTING_GUIDE.md) — 通用 3D 模型对齐、FBX 导出与 Kabam PBR 材质注入
> 4. 仓库根目录 `AGENTS.md` — Windows UTF-8 规范、UnityPy `packer="lz4"` 强制压缩、`moves.assetbundle` 保护、跨仓库隔离铁律

---

## 一、混元 AI 模型与工业级游戏模型的本质差异

混元 3D 打破了“没有现成 3D 资产就做不了角色”的瓶颈，但 AI 生成网格与游戏厂商工业级资产存在根本差异，几乎所有适配坑点都源于此：

| 维度 | 工业级游戏模型（如风刃 / 阿尔茜） | 混元 AI 生成模型（Hunyuan3D） |
| :--- | :--- | :--- |
| **拓扑结构** | 按机械分件建模（头、甲、臂、腿独立刚体块） | 单一水密连续外壳，四肢与躯干常局部粘连，动作时易产生“橡皮泥”拉伸 |
| **UV 展开** | 人工按部件规整排布，接缝藏在背面 | 自动 Smart-UV 碎岛切分，脸颊/胸甲正中常出现大量重合坐标的 UV 硬缝 |
| **表面法线与曲面** | 人工控边、平滑组清晰 | 自动减面易在胸甲形成“米其林”分段折痕，在眼下颧骨形成朝天翻折硬棱 |
| **PBR 贴图** | 完整 Albedo / Metallic / Roughness / Normal / AO | 去光（Delight）后明暗发平、Roughness 偏高（>0.7）、Metallic 偏低，进游戏呈“哑光发脏塑料感” |
| **手部与比例** | 严格匹配骨架手掌与指骨长度 | 手掌比例常显著小于/高于原版供体骨架，指骨无法直接驱动 |
| **载具结构** | 严丝合缝、按变形分件绑定多骨 | 常伴随侧翼/座舱开放漏缝及 2D 视角幻觉伪构件（如多余下垂尾翼） |

---

## 二、核心坑点清单与标准解法

### 1. 肢体/下巴粘连与“橡皮泥”软体扭曲
- **典型表现**：
  - 手臂/手掌内侧与腰胯、大腿在网格上粘连，摆动作时拉出长条形“橡皮泥”。
  - **下巴低头“时空切割”**（小淘气 `nautica_gs` 实测案例）：`Head` 骨骼高度阈值卡在嘴部以上，低头动画（`-35°` 点头）时下巴留在 `Neck`/`Spine1` 上被凭空切掉一截。
  - 整体缺乏刚体感，装甲随呼吸或挥砍轻微变形。
- **标准解法**：
  1. **解剖分区隔离（KD-Tree 标签）**：基于高模拆件或空间解剖盒先给所有顶点打上 `anat_id`（头、躯干、左/右臂、左/右腿、背翼），分配权重与执行拉普拉斯权重平滑时，**严格禁止跨 `anat_id` 渗漏**，先保证不粘连拉丝。
  2. **下巴完整归属 `Head`**：放宽 `Head` 底部包容条件（例如小淘气 `p.z > 7.94 or p.y > 0.33 or ax > 0.34`），把下巴与下颚底面全部收进 `Head` 权重，并在 Blender 门禁中必跑 **`-35°` 低头极限姿态渲染验证**。

### 2. 模型裂缝与胸甲“米其林”折痕（含隐蔽管线顺序坑）
- **典型表现**：
  - 混元低模自动减面在饱满曲面（尤其是女性角色胸甲圆顶）上形成横向多道凹槽与黑缝，看起来像“米其林轮胎”。
- **标准解法**：
  1. **局部细分 + 高模法线/漫反射回烘**：在对齐脚本中识别胸甲圆顶区域，局部细分平滑后用高模烘焙切线法线并修补脏黑 Diffuse 像素（如 `upgrade_chest_from_highpoly`，细分 1408 面并修复 11231 个脏像素）。
  2. **【致命顺序铁律】先跑纹理脚本，后跑对齐/高模修补脚本**：
     - 正确顺序：`build_<bot>_textures.py` → `build_aligned_<bot>_robot.py` → `run_<bot>_gate3_unity.py` → `generate_<bot>_bundle.py`。
     - **踩坑教训**：高模胸甲修补会直接覆写磁盘上的 `Diffuse / Normal / KabamNM` 贴图；如果先跑了对齐脚本再重跑纹理脚本，刚封好磨平的胸部会被重新覆盖回“裂开/米其林”状态！

### 3. 混元模型“哑光发脏”与 Kabam PBR 金属质感调优
- **典型表现**：
  - 混元开启去光处理后，若只替换 Diffuse 或沿用默认 Roughness，角色在游戏暗色展厅里像“积了灰的哑光塑料”，缺乏赛博坦金属光泽。
- **标准解法（适配 TFTF 原版 Kabam Character Shader）**：
  - **无需关闭混元去光重跑**，保留干净底图，在纹理管线中按材质掩码（紫甲/银甲/金饰/暗骨架/面部皮肤）重构三张贴图与材质参数：
    1. **`KabamNM.B`（金属度通道）**：紫色/银色/金色装甲拉高至 **`0.85 ~ 0.94`**；**面部皮肤、眼眶与眼线区域严格保持 `0.00`**。材质球上设置 `metallic_range = 0.0, metallic_toggle = 0.0`，让贴图 `B` 通道原生驱动金属度。
    2. **`RAOE.R`（粗糙度通道）**：金属装甲压低至 **`0.22 ~ 0.31`**（对应高光滑度，立刻打出锐利环境高光）；面部皮肤拉高至 **`0.82 ~ 0.86`**（防油光与高光断层）。
    3. **固有色清洁与微弱 AO**：对大块银白/紫甲做保边平滑去脏斑、提高饱和度约 **`1.14x`**，叠加轻微局部对比度 Crevice AO（Multiply 权重 **`0.26`**，但**必须跳过面部皮肤与胸甲圆顶**，防止压出黑纹）。
    4. **眼神去拟人化**：混元常生成带“眼白/眼黑”的拟人眼球，需用眼部掩码统一重绘为纯色发光（如幽蓝/冰青），彻底消除恐怖谷感。

### 4. 半透明护目镜（Visor）技术突破
- **典型表现**：
  - 小淘气等带透明面罩/护目镜的角色，沿用不透明 Character Shader 会渲染成死黑一片或实心蓝色塑料块，看不到内部脸部与发光眼睛。
- **标准解法**：
  - 采用 `blender2` 分支已验证的独立半透明子网格/透明材质方案：将护目镜分离为独立子网格与透明材质槽，控制透明度与高光反射，同时内部眼部使用统一幽蓝自发光，透出清晰灵动的机械眼眸。

### 5. “眼睛溢光 / 法令纹”假象与 Blender 自定义法线两大暗坑
- **典型表现**：
  - 赛天骄在展厅与特写中，双眼下方往脸颊斜向延伸出两条雪白亮带，视觉上极像“眼睛发光溢出流到脸上变成法令纹”。
- **根因定位（五通道独立隔离法）**：
  - 切忌凭直觉盲改 `RAOE.B` 自发光！应第一时间渲染 **5 通道隔离图**（`Diffuse` | `VNorm 顶点法线` | `LitDiff` | `Lit+Spec+Em` | `Emissive`）。
  - 实测 `Emissive` 在脸颊为 100% 纯黑，真正元凶是混元低模在眼下颧骨处（`|x| = 0.173 ~ 0.252`）存在一条**朝天翻折的 3D 顶点法线硬棱**（`vn.y = +0.91 ~ +1.00`，在 `VNorm` 图中呈现刺眼亮绿色），吃到顶光与清漆（Clearcoat）反射后打出两条雪白高光带。
- **排错中踩过的 3 个经典暗坑**：
  1. **Blender 3.6 `use_auto_smooth = False` 静默丢弃自定义法线**：只要 `rob.data.use_auto_smooth` 为 `False`，无论脚本里如何调用 `me.normals_split_custom_set()`，FBX 导出时都会把自定义法线**全部静默丢弃**！导出前必须显式设置：
     ```python
     me.use_auto_smooth = True
     me.auto_smooth_angle = math.pi
     me.normals_split_custom_set(new_loop_normals)
     ```
  2. **Smart-UV 碎岛阻止普通拓扑平滑**：混元脸颊布满重合坐标的 UV 切缝，普通 `bmesh` 邻接边跨不过切缝。必须按空间坐标分组（`round(co, 4)`）做**跨 UV 缝焊接法线平滑**，并且**只动自定义法线、不要拉扯顶点位置**（否则会向眼窝/颅腔内陷出黑洞）。
  3. **过滤范围别靠猜 + 保护头盔硬边**：用 `cha_<bot>_face_skin_mask.png` 精准圈定面部皮肤多边形（不伤头盔硬边），把范围覆盖到 `VNorm` 实测的全部异常区，并对脸颊皮肤的朝天法线分量做上限钳制（Blender `n.z <= 0.22`）。同时将材质 `overbright_range` 从 `5.5` 回调至 `2.8` 左右，防止眼部过曝泛白。
  4. **共享 RAOE 图集纵向压缩防渗色**：若机器人与载具共用 `2048x2048` RAOE 图集（上下各 `2048x1024`），缩放必须用 `Image.Resampling.BILINEAR`（禁用 `LANCZOS` 振铃），并确保眼芯自发光掩码与面部皮肤 UV 保持至少 1px 隔离。

### 6. 模型漏缝、2D 幻觉伪构件与变形“扑向屏幕”骨骼缩放爆炸坑
- **典型表现**：
  1. **载具漏缝与伪构件**：混元生成的载具在侧座舱/进气道接缝处易出现透光裂口，且常在机腹生成 2D 视角的幻觉下垂尾翼。
  2. **变形时“扑向屏幕”**：赛天骄载具从 `10.8m` 缩到 `8.0m` 后，实机变形瞬间依然巨大无比、直扑镜头。
- **标准解法**：
  1. **定向清理与封口**：在载具精修脚本（如 `build_solus_vehicle_hy_refined.py`）中删除幻觉伪构件并封合开放边界裂口（`side_canopy_gaps_sealed`），导出前检查多角度特写。
  2. **【重大发现】载具刚性绑定骨骼必须全动画审计 `localScale`**：
     - 借用风刃骨架时，若将整架战机刚性绑在 `Torso` 上，风刃变形入场动画（`frontend_Windblade_levelup_enter_transformed`）在 `nt = 0.15 ~ 0.45` 会把 `Torso` **放大至 `3.33x`**（原版风刃只有胸腔一小块在 `Torso` 上），导致 8 米战机瞬间膨大为 **26.66 米** 贴脸扑向屏幕！
     - **审计要领**：不要只评估根 `Animator`（它只驱动人形 `Humanoid` 骨骼），必须同时驱动 **`Hips/transformed` 子节点上的独立 `Animator`**，遍历 `levelup_enter` / `levelup_exit` / `levelup_vehicle_idle` / `BattleIntro_Jets` / `attackHeavy` / `attackSpecial_03` 全部 6 类变形动画，筛选出**全程 `localScale == (1.00, 1.00, 1.00)` 且姿态与原版一致的中心骨骼**（风刃系为 `Backpack`）。
     - 切到 `Backpack` 绑定后，再根据混元载具偏敦实的体量适度缩尺（如 `10.80m -> 7.00m`），变形全程丝滑且比例协调。

### 7. 武器握持偏移、借模指骨悬空与四指自然包扣
- **典型表现**：
  - 锤柄浮在指尖下方或偏离掌心；四指直挺挺张开没握住；在 Unity 里选中 `RightHandRing1` 等指骨，旋转球远在手掌下方悬空且根本掰不动手指。
- **根因与标准解法**：
  1. **武器局部坐标翻转与轴偏**：部分供体武器挂点（如风刃 `Sword/Reference/COG`）的 `tf_world_4x4` 局部 `+Y` 实际指向**世界下方（`-Y`）**，且第三方武器 OBJ 原始轴心偏移经旋转后会把握柄拖偏几十厘米。
     - 解法：直接对比供体原版武器局部包围盒（如 `WB_SWORD` 握柄中心）或在 Unity 场景中微调 `Sword` 节点后，读取 `Solus_Inspection.unity` 里的 `Sword` Local Position/Rotation，通过 `RightHand` 局部四元数矩阵**烘焙回武器网格顶点**（保证游戏运行时 `Sword` 节点归零即精准就位）。
  2. **借模指骨位置不匹配**：风刃手指骨在 `Y = 3.13 ~ 3.72`，而混元女性角色整只手在 `Y = 4.20 ~ 4.53`，导致所有手指顶点 100% 绑在 `RightHand` 上、15 根指骨权重为 0。
     - 解法：不依赖动画去弯指骨，而是在 Blender 预处理阶段直接对持械手（右手）的**全部四指**（保留大拇指独立）做 **C1 连续圆弧柱面卷曲**（如 `R_wrap = 0.088`, `max_ang = 178°`）。相比两段硬铰链旋转，连续圆弧包扣不会在中间两指产生生硬死折角且保留手指厚度；且因为握拳手与武器同属 `RightHand` 刚体驱动，任意待机/挥砍/胜利动作下都不会松手或穿帮。

### 8. 其他易踩的工程环境坑
- **热更新 Payload 残留**：测试新角色前若设备或缓存残留旧的热更新 `payload`，会导致游戏内找不到新角色或加载旧资产，需先清理旧热更新 payload。
- **Unity 编辑器占用锁**：当用户正打开 Unity 编辑器微调场景时，后台 `run_*_gate3_unity.py`（batchmode）会因工程锁退出；此时先由 Blender 导出新 FBX，再由用户在打开的 Unity 顶部菜单手动点 `TFTF -> Build ... Inspection Scene` 刷新资产与 `*_mesh.assetbundle`，即可无缝衔接到 `generate_*_bundle.py` 与 `build_apk.py`。

---

## 三、多模型协作分工建议（Hydrogen vs Neon）

结合本轮实战，混元 3D 角色适配可按任务复杂度合理分工，显著降低返工成本：

| 阶段 / 任务类型 | 推荐模型 | 典型场景 |
| :--- | :--- | :--- |
| **常规流水线执行与批量脚本编写** | **Hydrogen** | 贴图 PBR 参数微调、常规权重切分、Blender 批量清理封口、Unity 门禁渲染、Bundle 打包与 APK 构建 |
| **反直觉疑难定位与跨层数学诊断** | **Neon** | 渲染通道隔离排错（如 5 通道拆分定位“假溢光/真法线硬棱”）、双 `Animator` 变形骨骼 `localScale` 逐帧审计、Unity/Blender 跨手性四元数矩阵反算烘焙、C1 连续柱面卷曲建模 |

> **排错防死循环守则**：若同一视觉 Bug 连续两轮修改后在特写图中纹丝不动，**立刻停止盲调参数**，先做**渲染通道隔离（Diffuse / VNorm / Spec / Emissive）**或**导出文件真值核验**（检查 FBX 导出开关如 `use_auto_smooth`、检查实际进包的顶点法线/权重分布），一击锁定根因后再动手改代码。

---

## 七、赛博坦刚体权重铁律与压力姿势门禁（火翼星 / 史达 / 塔恩实机沉淀）

1. **“刚甲柔腰”赛博坦权重铁律（区分多部件盒模型 vs 混元水密单网格）**
   - **独立多部件模型（如史达 / 塔恩）**：胸箱、腰柱、胯箱是各自封口、互相嵌套的独立刚体，可直接全躯干 **100% 二值刚体 `1.0`（0% 柔化）**。
   - **混元水密单网格（如火翼星 / 小淘气 / 死火，含官方克劳莉娅 `90.2% 刚体 + 9.8% 柔性`）**：因胸、腹、胯顶点首尾相连，若在连续表面切硬跳变线会在左右侧弯时撕出“断牌错层”。必须执行 **“刚甲柔腰”**：
     - **整块胸甲 + 前突银胸扣 + 整块背包（含底端排气口与背翼）** → **100% 刚性 `Spine1`**（绝不劈穿，0% 柔化）；
     - **整块胯甲 + 双腰盘** → **100% 刚性 `Hips`**；
     - **仅限中间内凹的腹腰核心区**（如火翼星纯灰三节腹腰 `Z∈[5.62, 6.10]`）→ 允许窄区间平滑渐变（`Hips ↔ Spine ↔ Spine1`），兼顾装甲绝对笔直与女性/流畅腰部动态。
2. **连通分量隔离严禁误伤主身体网格 (`C00`)**
   - 混元模型常将双侧上臂/肘圆柱融在最大连通分量 `C00`（数千顶点），而肩甲/小臂/手掌/腰盘是独立小组件（几十至几百顶点）。
   - 做整块归属一致性时，**只允许对小/中独立组件（`len(comp) < 2000`）按占比整块吸附或剔除**；对最大主身体 `C00` **严禁按全局占比（如 `frac <= 0.15`）整体丢弃**，否则会把整个上臂与肘关节冻死在躯干上导致屈肘彻底脱节。
3. **颜色感知边界必须防溢色与防误伤（下巴 vs 红领口 / 橙上臂 vs 红胸甲）**
   - 当下巴下沿（如 `Z=7.60`）低于胸口红领口上沿（`Z=7.81`）时，纯高度切面必顾此失彼；必须采用 **正脸保护盒（含红唇与下巴 100% `Head`） + 正红护甲过滤（严格限定 `cg < 0.25` 避免误伤亮橙色上臂）**，并限定主身体红甲保护区在真实胸甲坐标内，避免肘部暗色接缝被误踢回 `Spine`。
4. **打包前必跑 Blender 三姿态压力渲染门禁**
   - 任何混元角色在进入 Unity / APK 打包前，必须先对导出的 FBX 在 Blender 中摆出以下三组极端姿态并目视验收零拉丝、零脱节、零橡胶弯曲：
     1. **转头 `+35°` + 低头 `-30°`**：检查下巴/红唇零拉扯、胸口领口纹丝不动；
     2. **双臂大幅抬起 + 屈肘 `85°~95°`（正面 + 背面）**：检查肩球→上臂→肘圆柱→小臂→手掌严丝合缝、零针刺、腰盘不飞出；
     3. **脊柱大角度前倾 + 侧弯 + 扭转（背面 3/4）**：检查整块胸甲、背包与底部散热口保持 100% 笔直刚体。
5. **高模载具减面与防破面铁律**
   - 高模减面前先清除错误法线并焊接裂点；硬表面载具导出前施加 **`Weighted Normal` + `26° Edge Split`** 消除轮眉斜向明暗条纹；单侧 UV 溢色/破面优先沿 `X=0` 剖分镜像完美半车身，并目视近景抽检后再打包。
6. **既有精修头像防覆盖保护与压缩交付纪律**
   - 凡 `generate_<bot>_bundle.py` 中的头像自动生成步骤，必须加 **`if not out_p.exists():`** 守卫，严禁在重跑模型/权重修改时覆盖已验收的高清精修头像（`assets_redeco/<bot>.png` / `portrait_<bot>_{large,small}.*`）。
   - 混元角色自带高分辨率贴图（`2048×2048`）及专属武器贴图（`1024×1024`）时，重打包后必须执行 `python tools/compress_character_bundle.py assets_redeco/<bot>.assetbundle`（ETC1 Albedo + 无损 RGB24 NM/RAOE + `.resS` 瘦身，同时豁免 `4×4` 半透明面罩白贴图），将单角色包从 ~48 MB 压回 ~8–10 MB。
7. **防细腰“1 米杠杆拧麻花”与双臂/背翼空隙精确分界铁律（小淘气实机沉淀）**
   - **严禁将 `Spine1` 刚体下沿硬切到远低于 `Spine1` 关节的位置**：以克劳莉娅骨架为例（`Hips=5.50`, `Spine=6.36`, `Spine1=7.18`），若把 `Hips→Spine→Spine1` 全部压在 `Z=5.65..6.20` 的 55cm 窄腰带内并在 `Z=6.20` 硬切 `100% Spine1`，则 `Z=6.20` 距 `Spine1` 轴心下方达 1 米，哪怕待机动作仅倾转 12° 也会产生 ~20cm 横向杠杆错位，把细腰拧成 S 形麻花。
   - **正解（对齐官方克劳莉娅轴心分布 + 保留刚体背包）**：前/侧躯干按真实关节分段——`Z <= 5.50` 纯 `Hips` → `5.50..6.25`（75cm）纯 `Hips → Spine`（**细腰区 0% `Spine1`，彻底消除杠杆剪切**）→ `6.25..6.95`（70cm）平滑 `Spine → Spine1` → `Z >= 6.95` 纯 `Spine1`；同时单独锁死**整个背部脊柱 + 双涡轮翼 100% 刚性 `Spine1`**，既保证背包永不变形，又让极端扭腰丝滑自然。
   - **背翼/手臂分界必查连通分量 `Y` 间隙**：小淘气小臂/肘后缘达 `Y=-0.39`，而双涡轮翼前缘在 `Y=-0.46`；切面误设在 `Y=-0.32` 会把肘后顶点误切进 `Spine1`，在胜利抱臂/抽卡大扭转时拉出长刺。必须通过连通分量测出真实空气间隙并取正中（`Y=-0.44`），再用边缘拉伸脚本审计所有极端姿态确保 **0 条超标拉丝边**。

---

## 八、高模载具重塑、单部位 SubMesh 拆分与跨形态调色沉淀（赛天骄 V2 载具实机沉淀）

1. **混元原厂“低模拓扑 + UV 展开” + Blender 2K 高烘低（严禁对 200 万面高模直接 `Decimate`）**
   - 混元 200 万面 4K 高模往往包含上万块未焊接 UV 岛（赛天骄 V2 高模实测 `12,888` 块 UV 岛、`511,746` 条边界边），直接在 Blender 用 `Decimate` 降模会沿 UV 缝大面积碎裂。
   - **标准管线**：高模保留 4K 贴图作为烘焙源，低模优先走混元原厂「低模拓扑 + UV 展开」（~2 万面、均匀无畸变 UV），回 Blender 用 `Selected-to-Active` 烘焙 2048×2048 Diffuse / ORM / Tangent Normal。
   - **质心漂移暗坑**：混元原厂降模后的低模与原高模之间常存在厘米级偏移（本例 `ΔY = +0.0195`），**烘焙前必须先把低模 BBox 质心严格对齐到高模质心**，否则法线与贴图全盘错位。
2. **AI 四视图切分必须用“连通域掩码”，严禁直线硬切**
   - AI 生成的四视图（前/侧/后/顶）在翼尖、机头处常存在 80–120 px 的横向重叠，拉直线裁切必切断机翼。必须采用背景阈值分割 + **连通域提取（Connected Components）** 分别抠出 4 个完整剪影后再喂给 3D 生成。
3. **免耗额度的程序化“单部位 SubMesh 拆分”与供体闲置材质槽复用**
   - 当只需分离单一材质部位（如半透明/高亮紫晶机舱盖）而不想消耗额外混元组件拆分额度时，可在 Blender 直接用 **3D 归一化边界框 + 烘焙 UV 色相掩码 + `bmesh` 连通块 BFS** 精准剥离出独立 `SubMesh 1`（本例 602 面机舱盖，严丝合缝贴合金色边框、零溢出至侧肩/背鳍）。
   - **两个必避实操坑**：
     1. 对称模型中线常有未焊合缝，BFS 若只取“最大单连通块”会漏选另一半；
     2. **严禁在临时检测 `bmesh` 上调用 `remove_doubles` 后再用 `f.index` 映射回原网格**（会打乱面索引）。正解是保留原始面索引，按**连通块质心（`avg_xn` / `avg_yn`）** 同时收录左右对称两半。
   - **实机零黑模材质方案**：直接将 `SubMesh 1` 挂载到供体包内闲置的第二个 `CharacterPBR` 材质槽（如风刃的 `Mat 8285096755006283998`），配置超高清漆反射（`_clearcoat_reflectance_range = 0.92`）+ 低粗糙度（`_roughness_range = 0.18`）+ 独立自发光，既呈现晶透高亮舱盖质感，又 100% 兼容原生 Shader。
4. **混元低模必跑“开放边界全封口”与“薄翼零法线黑块修补”**
   - **隐蔽未封口洞**：混元原厂低模在双面预览下不易察觉破洞，实测合并 UV 缝后赛天骄 V2 载具仍藏有 **9 处开放边界洞（127 条边界边）**，进游戏单面背面剔除后在侧颊、背鳍尖端、尾底直接露黑洞。
     - **标准封口流水线**：导出前强制执行 `remove_doubles(1e-4)`（保留每循环 UV）→ `holes_fill(sides=64)` → 封口面继承邻面顶点 UV → `triangulate` → `recalc_face_normals`，并打印 `boundary_before -> boundary_after` 门禁日志。
   - **薄翼穿射线黑块**：极薄背鳍/尾翼在高烘低时射线易穿透，导致法线贴图写入 `(0, 0, 0)` 零法线并在实机渲染出纯黑三角块。烘焙后自动检测 `nm.z < 0.25` 像素重置为中性切线法线 `(0.5, 0.5, 1.0)` 即可一键治愈。
5. **人车分批生成的“跨形态 HSV 色彩基线对齐”与无损防叠加调色**
   - 人形与载具分批生图极易出现色彩脱节（本例载具紫 `V=0.580` 几乎是人形 `0.314` 的 2 倍、色相偏粉，金属度仅 `0.18` vs 人形重枪灰 `0.89`）。
   - **标准调色法**：脚本直接采样人形 `*_rob_Diffuse.png` 的实测 HSV 中位数作为目标基线，对载具贴图分色域（紫 / 重枪灰 / 暖古金）重调色并同步拉高 `KabamNM.B` 金属度（枪灰 `0.78` / 古金 `0.85`），同时调冷 `CharacterPBR` 自发光色相防泛粉。
   - **防叠加变黑机制**：首次调色前自动将原始烘焙图备份为 `*_ungraded.png`，后续每次微调均从 `*_ungraded.png` 重算，杜绝多轮迭代叠加变黑。
6. **非破坏性 V2 迭代隔离与“先验收、后瘦身”交付顺序**
   - 为已有角色重做新模具时，旧包体先备份至 `assets_redeco/backups/`，新贴图/FBX/Unity Android 网格包全程独立命名隔离（如 `Textures_VehV2/`、`solus_vehicle_v2_rigged.fbx`、`solus_mesh_v2.assetbundle`），确保随时零风险回滚。
   - 调色与封口阶段保持 2K 无损迭代，待实机验收通过后再于最后一步统一运行 `python tools/compress_character_bundle.py assets_redeco/<bot>.assetbundle`（**重枪灰角色严禁附加 `--brighten-silver`**，避免把压暗的枪灰重新提亮），可将 40 MB 包体一键压至 ~7 MB（-82.6%）。

---

## 九、混元手部 30 指骨防冻死重构与 Humanoid 枢轴对齐铁律（小淘气实机沉淀）

1. **常见坑点：“外观有五指、进游戏防御完全不动”**
   - 混元构建脚本早期为图稳妥，常把整个手掌+五指（如小淘气左右手共 `2139` 个顶点）**100% 刚性绑定到 `LeftHand` / `RightHand`**，导致 `30` 根指骨（`Thumb / Index / Middle / Ring / Pinky × 1..3`）权重全为 `0`。进战斗播放 `Agile_Normal_Block`、待机或武器抓握动画时，指骨空转、手部网格永远僵直张开。
2. **血坑警告：严禁只改 `Transform.m_LocalPosition` + `Mesh.m_BindPose` 试图迁就短手**
   - Unity Humanoid `Animator` 在运行时会依据供体 `m_Avatar`（`m_AvatarSkeletonPose` / `m_DefaultPose`）将手指骨骼的 `localPosition` **强制覆盖回供体原厂坐标**（例如克劳莉娅 `RightHandIndex1` 固定在 `(-0.533, -0.001, 0.240)`）。
   - 若混元手掌较短（如总长 `0.52m` vs 供体 `1.06m`），仅把指骨 `Transform` 与 `BindPose` 移到混元短手位置，进游戏会因运行时骨骼位置被 `Avatar` 强行弹回供体坐标而瞬间崩成悬空分离圆柱；若不移动网格直接硬绑 `1.06m` 枢轴，手指则会绕指尖下方的空气点反向甩飞。
3. **标准正解：100% 锁定供体 `Avatar / Transform / m_BindPose` 原样不动，在网格空间平滑展开五指并严格对齐 30 指骨枢轴**
   - **拓扑分隔校验**：以 `0.5mm` 焊接顶点后按连通分量验证指蹼以下四指（食指/中指/无名指/小指）完全独立无跨指桥接三角面，再按 `Z` 分带与拇指空间盒区分 `5` 指与掌心（参考 `tools/nautica/upgrade_nautica_all.py` 的 `rebind_nautica_fingers()`）。
   - **局部正交标架样条映射**：对每根手指提取混元静止曲度样条 `(j1 → j2 → j3 → tip)` 的分段弧长与局部正交标架 `(T, N, B)`，逐顶点投影后无缝映射至供体 `m_BindPose` 权威三段指骨直链并同步旋转顶点法线；对偏短指节（如小指）限制末段延长倍率防止过瘦变形；掌面从腕缝零位移锚点平滑拉伸对接至供体真实指根高度（`4.086`），消除腕口与指根折痕。
   - **双权重防撕裂绑定**：在四指 `±0.055m`、拇指 `±0.035m–0.040m` 关节区间内做 `smoothstep` 双权重混合，并写入 Stream 2（保证 `main` 与 `_lw` 共享网格同步生效、同位分裂顶点权重完全一致）。
4. **必过 Unity `PlayableGraph` 实拍手部与子预制体全审计门禁**
   - **动作特写门禁**：重绑后必须在 Unity 批处理内实例化真机 `.assetbundle`，用 `PlayableGraph` 驱动 `Agile_Normal_Block` 与官方供体同框渲染握拳特写（肉眼核验五指完整扣合且无浮块/破洞）。
   - **投射物内部预制体全扫**：克隆官方双武器投射物（如漂移飞剑改造为旋转扳手 `projectile_nautica_wrench`）时，常在层级 `[Instance]` 之外另有根脚本字段（如 `Mesh`）引用的隐藏运行期子预制体。必须遍历替换克隆闭包子树内**全部** `SkinnedMeshRenderer` 并清理原供体遗留网格/贴图，同时在 Unity `VerifyHandsAndWrench` 阶段通过 `Resources.FindObjectsOfTypeAll<GameObject>()` 实例化核验包围盒尺寸与材质名，避免战斗内刷出原供体武器。

---

## 十、混元/原创角色特效材质防洋红、枪口对齐、SP3 节点绑定与投射物换模铁律

1. **克隆粒子材质变洋红（Shader 类型哈希擦除 + 本地裁剪变体缺失）**
   - **坑点 1（`Material` 双序列化 Schema 冲突清空关键字）**：部分基础包（如 Netflix 版角色包）同时存在使用 `m_ValidKeywords`/`m_InvalidKeywords` 与使用 `m_ShaderKeywords` 字符串的两套 `Material` `SerializedType`。若 `clone_closure_into_sf` 仅按 `(class_id, is_stripped_type)` 去重，会把克隆进来的 Kabam 粒子材质强行塞进旧结构槽位，**瞬间抹除全部 Shader 关键字（如 `_EMISSIVE_TEX`、`_MODE_EMISSIVE`、`EB_PARTICLE_*`）导致实机渲染洋红**。
     - **铁律**：非 `MonoBehaviour` 类型去重键必须包含 **`(class_id, is_stripped_type, bytes(old_type_hash))`**。
   - **坑点 2（Netflix 本地粒子 Shader 变体被裁剪）**：基础包本地附带的 `EB/Particle/PBR/Base`（如 `58 KB` 裁剪版）缺少外借特效（如热破 Ranged / SP2 / SP3）所需变体，而完整版粒子 Shader 已常驻共享包 `assets_redeco/character_fx.assetbundle`（`m_FileID = 1`，完整 `EB/Particle/PBR/Base` `358 KB`、`EB/Particle/Warp/PBR/Base`、`EB/Particle/PBR/Trail`、`EB/Particle/Uber/Front`）。
     - **铁律**：所有外借/克隆粒子 `Material` 必须将上述粒子 Shader 的 `m_Shader` 统一重定向至 **`{"m_FileID": 1, "m_PathID": shader_pid}`**，清理克隆带来的本地冗余 `Warp`/`Trail` Shader 副本并在最后重算 `m_PreloadTable`；需要改色（如热破子弹偏蓝）时同步修改 `m_SavedProperties.m_Colors`（`_EmissiveColor` / `_TintColor` / `_Color` / `_emissive_intensity_col`）与对应 `ParticleSystem` 颜色曲线。校验脚本需同时兼容 `m_ShaderKeywords` 与 `m_ValidKeywords` 并豁免原厂未改写的原版材质。
2. **远程外挂枪口火焰与发射点必须实测前臂真实枪管质心**
   - 混元/二改角色若把枪管做在前臂（`LeftForeArm` / `RightForeArm`）而非手心，直接套用供体（如红蜘蛛）绑定在 `LeftHand`/`RightForeArmRoll` 的 `ParticleMoveEvent` 与 `ProjectileMoveEvent.po` 会导致枪口闪光悬空在手腕或手指前方。
   - **标准流程**：在 Unity `PlayableGraph` 内以 T-Pose 采样前臂枪口顶点质心得到左右 `ForeArm` 局部偏移（`(-1.392, ±0.765, -0.055)`），再在发射帧（`f=4`）采样世界坐标 `LBarrelTip`/`RBarrelTip` 回写 `MoveData` 的 `ParticleMoveEvent`（`t=1` 绑定前臂）与 `ProjectileMoveEvent.po`（`t=2`），确保火光与弹道严丝合缝。
3. **跨角色借用 SP3 舞台（`TFormStage`）节点逐字绑定与 `MatineeAOC` 双重同步**
   - **轨道名逐字对齐**：替换 `MatineeData.jSONData` 时严禁凭记忆猜节点名，必须对照角色 Prefab 实机树精确对齐（如克劳莉娅体模为带空格/后缀的 `cha_chromia_gs_kabam_01 1`、`cha_chromia_gs_kabam_00_mesh`、`cha_chromia_gs_kabam_wpns_pistol_right 1|rightPistol`，而非旧角色的 `gunRight`）；并递归清理 `AttachToTransformEvent` 中供体专属挂点（如 `WheelFrontLeft_T` / `WheelFrontRight_T` / `WheelRearLeft_T` / `WheelRearRight_T` / `Actor0_locator|FX` → `COG`，`RightShoulder|FX` → `RightHand|FX`），消灭实机 `FIXUP_UNBOUND` 导致的不变形。
   - **四态全对齐**：除 Fight AOC、`Car AOC` 与 `MoveSet` 外，必须**同步更新 `MatineeAOC`（`_overrideControllerList` 中对应 `StateHash`）的 `OverrideClipName`**（含 `SpecialAttack03`、`SpecialAttack03HitReaction`、`SpecialAttack02` 及近战/远程状态），否则进入过场或连续技时会回退旧角色动作。
4. **双武器投射物换模必须双 SMR 全覆写并清理供体残留**
   - 如上节所述，克隆 `projectile_drift_sword` 等脚本实例化投射物时，必须同时改写层级 `[Instance]` 与根 `MonoBehaviour.Mesh` 引用的运行期预制体（`_SP2`）内的全部 `SkinnedMeshRenderer`，各自绑定所属子树的 `COG`（归零 `Reference`/`COG` 局部偏移确保绕几何中心旋转），并删除供体剑体网格、材质及贴图（经 `compress_character_bundle.py` `.resS` 压实确认不再被引用）。

---

## 十一、多源动作缝合 SP、原生手部武器焊死、真连受击硬直与雷电/弧光调色铁律（赛天骄 S2 实机沉淀）

1. **原生焊死在手部的武器严禁额外烘焙自定义 `Sword` Transform 曲线**
   - 若角色武器平时并非隐藏召唤物，而是原生刚性焊死在 `RightHand/Sword/Reference/COG`（如赛天骄的先觉天锻锤），在 Unity Editor 离线预览中可能出现武器错位的渲染假象，但真机战斗内武器会 100% 随 `RightHand` 稳定跟随。
   - **血坑**：给缝合 `AnimationClip` 强行手写 `RightHand/Sword` 的 `m_LocalPosition`/`m_LocalRotation` 曲线反而会把武器推离手掌 `1.0m+` 造成真机悬空！
   - **铁律**：保持纯 Humanoid `AnimationClip`（零自定义武器曲线），仅在 Blender 缝合阶段将右手 15 根指骨全程锁定为该角色待机第 0 帧（如 `sword_normal_CombatIdle[0]`）的握拳姿态即可。
2. **普攻无缝缝入 SP 技与 60FPS 录屏起手砍帧换算**
   - `character_anim_procedural.assetbundle` 中的普攻（如 `tform@sword_normal_attacklight_01_Trunk_Cut`）与 SP 技同为标准 30 FPS Humanoid 动画，可直接用 `PlayableGraph` 采样并无缝缝入 SP 连段，且可一并带入其 `TrailMoveEvent` 武器拖尾。
   - 若供体起手前摇过长（如封锁 S1 前 `0..10` 帧原地缓慢蓄力），按 **60 FPS 录屏帧数 ÷ 2 = 30 FPS 动画帧数** 精准裁剪（如录屏砍 10 帧 = 动画砍 5 帧），从裁切起始帧重新归零根位移（`reanchor_pose`），并将后续 `HitMoveEvent` / `TrailMoveEvent` / `ParticleMoveEvent` 及 `AttackWindowMoveEvent.d` 同步前移相同帧数。
3. **打击光圈错位排查与受击锚点铁律**
   - 复用他角色 `ParticleMoveEvent`（如封锁 S1 `f=15` 的 `fx_p_hit_large_no_local`）时，常暗藏供体专属局部偏移（如 `po: (-8, 0, 0)`, `ref: RightHand`），导致实机光圈炸在对手身旁数米外的空地上。
   - **铁律**：通用近战命中光圈必须显式归零 `po=(0,0,0)` 并锚定在受击方胸部（`tar=1, ref={"r": "Chest", "t": 0}`），确保锤/剑打击点与光圈严丝合缝。
4. **多段 SP 真连（True Combo）严禁在中间段误套终结击倒模板**
   - 中间段若误用终结技模板（`hr="HitReactionHeavyBack"`, `db=true`），对手会立即进入倒地与 `move_standard_standup_from_back` 前 15 帧无敌期，导致后续终结技打空；且不应通过给末击加 `u=true`（不可防御）来硬补。
   - **标准正解**：参照 G1 威震天 S2 第一击，在终结段前一击使用中受击原地大硬直（`hr="HitReactionMediumLeftHigh"`, `hs=45`, `kb=10`, `db=false`, `u=false`）将对手打晕在原地；末击落在硬直窗口内（如 `+25` 帧），保持标准可防御（`u=false`）并以 `HitReactionHeavyBack`（`db=true`）收尾，即可实现 100% 必中真连。
5. **从天而降雷电特效的完整度与收尾平衡（严禁压死粒子 `startLifetime`）**
   - 克隆野牛天雷（`fx_p_tantrum_elec_projectile`）等垂直下落光柱时，**严禁**强行压低粒子系统自身的 `lengthInSec` / `startLifetime`（如压至 `0.22s`），否则雷柱尚未劈落至地面即被截断消失。
   - **标准正解**：保留粒子系统原有完整寿命与光柱形态，仅用 `ParticleMoveEvent` 控节奏——将天雷提前 4 帧触发（如 `f=54` 砸地则 `f=50` 起劈），搭配 `d=11`（`f=50..61`）与 `cos=True`（结束立即清除），即可在砸中瞬间呈现完整天雷轰顶，并在对手摔地（`+8` 帧）前干净消散无残留。
6. **角色专属武器弧光独立调色与物理隔离铁律**
   - `fx_r_trail_windblade_small` 等武器拖尾属于共享包 `character_fx.assetbundle`，严禁直接修改共享包导致风刃等原版角色串色。
   - **标准正解**：克隆自带本地材质的拖尾预制体（如 `fx_r_trail_jazz`）至目标角色包并重命名（如 `fx_r_trail_solus_ice`），同步调色 `Material`（`_emissive_intensity_col` 等）与 `MonoBehaviour.trailConfig.Color`、将 Shader 重定向至 `m_FileID=1` 并注册进角色 `PrefabList`；在 `moves.assetbundle` 中为该角色新增专属普攻/SP MoveData 副本指向新拖尾并同步 `MoveSet`，实现全招式弧光与子弹/天雷同色且与其他角色 100% 隔离。

---

## 十二、三变混元角色挽救实战沉淀与“步步为营、严禁一步到位”铁律（弹簧实机沉淀）

> **最高纪律警告（致所有后续智能体）**：弹簧第一版曾由同款高阶模型在单个超长上下文里一口气从修模冲到出 APK，结果把本文档前十一章写死的铁律跳过大半，且用假门禁一路报绿，最终实机一次性爆出 **6 处重大缺陷**（下巴尖刺、眼睛糊白、面条手、胯部撕裂、车机粘连+飞机竖立、螺旋桨跑到前轮底下）。**严禁贪心试图在单会话内“一步到位冲 APK”！** 任何混元/三变角色制作必须严格执行**“分关隔离 + 眼见为实真门禁”**：
> - **第一关（只攻人形）**：必须由 Unity `PlayableGraph` 实拍 **头部/眼睛/下巴特写 + 胯部待机/高踢腿特写 + 双手握拳/张手特写** 并交用户过目确认后，才允许进入第二关；
> - **第二关（只攻载具与三变挂载）**：严禁在空场景用静态 `MeshFilter` 假装验收！必须直接加载打包后的**真实 `.assetbundle` 实例化真 Prefab**，启用真实 `SkinnedMeshRenderer` 蒙皮，分别拍摄载具 A、载具 B 三视角及活动部件（如旋翼旋转 45°）验收图，确认过关后再进第三关；
> - **第三关（动作/SP3 缝合与出 APK）**：前两关全绿后再跑动作缝合、贴图压缩与 APK 编译。

以下是弹簧实机挽救过程中验证的 **8 条硬核技术铁律**：

1. **脸部高烘低严禁大笼穿透（`cage_extrusion <= 0.003`）**
   - 对 1 米级人形模型，烘焙笼设 `0.015`（1.5cm）会直接穿透仅 5mm 深的凹陷眼眶，把绿眉檐内壁杂色与错乱法线烘到眼睛上。人形高烘低必须使用紧凑烘焙笼（`cage_extrusion = 0.003`、`max_ray_distance = 0.015`）。
2. **中裆与下巴尖必须实测坐标、严禁拍脑袋截断**
   - 混元机甲的绿色中裆（Codpiece）往往远低于 `Hips` 关节（弹簧中裆一直延伸到 `Z = 5.20`，远低于 `UpLeg = 6.18`）；若在 `Z = 6.12` 截断 `Hips`，中裆下半截会被沿 `X = 0` 中线劈给左右大腿，一站姿即撕裂变形。必须将中裆核心区（`|x| < 0.48, Z >= 5.15`）100% 锁死为 `Hips` 刚体。
   - 同理，下巴尖前探处（弹簧在 `Z = 9.55`）若卡在 `9.56` 切分，底端数颗顶点掉入 `Neck`/`Spine1`，一转头立刻拉出“下巴一根刺”。必须先脚本逐层打印 `Z` 切片实测下巴/脖子/胸甲真实空隙，再写死分界。
3. **手臂与手部比例的“不可能三角”破局法则（绝不强拉大臂/小臂、绝不硬绑远端空气指骨）**
   - **血坑 1（小臂骨折/双手后拉）**：严禁为迎合供体 `Hand` 的 Y 轴坐标而在小臂中段（`Z < 6.65`）或上臂二头肌对整条手臂做大幅 `dy` 平移——前者把笔直机械小臂从中间折断，后者把整条手臂拉到肩甲后方。
   - **血坑 2（刘备长臂 vs 面条手）**：若供体手掌/指骨总长远大于混元原手（如补天士手长 `1.65` vs 弹簧原手 `0.82`），强行放大 `1.6x` 会变“过膝长臂”，不放大又硬绑补天士远端 `Finger2/3`（在指尖下方 45cm 空气中）则会因偏心杠杆把手指扯成面条。
   - **标准正解**：保持高模 100% 笔直手臂与自然紧凑手部尺寸（绝不拉长、绝不后拉），对已雕好自然微握机械手的混元模型，直接将手掌与五指 **100% 刚性绑定至 `LeftHand`/`RightHand`**（`0%` 错位远端指骨权重），即可零缺陷兼顾完美臂线与厚实机械手。
4. **Kabam Shader 蓝光防过曝与“眼芯金属空洞”根治铁律**
   - **真实字段名**：原版 `EB/Character/PBR` 真正控 HDR 过曝的浮点字段是 **`_emissive_overbright_range`**（不是 `overbright_range`）与 `_emissive_range`，控色字段是 **`_emissive_intensity_col`**；且 Shader 会对 `RAOE.B` 做平方再乘以 `_emissive_overbright_range`。
   - **大面积防白化**：必须显式压低 `_emissive_overbright_range`（如 `3.5`）并设纯蓝 `_emissive_intensity_col = (0.08, 0.72, 1.0, 0.0)`；小面积眼部/腿条 `RAOE.B ≈ 0.45`，大面积车窗/机窗必须压低至 **`RAOE.B ≈ 0.28`**，彻底消除 HDR 惨白过曝。
   - **眼芯金属空洞**：混元双眼中心高亮泛白（低饱和度 `s < 0.35`）极易漏出 `is_cyan_glow` 掉进 `is_silver`（高金属度 `0.88` + 零自发光），导致实机“外圈蓝、中间银色反光”。必须对 `is_cyan_glow` 执行**形态学膨胀填洞**（`MaxFilter(11)` 联合高亮条件），把眼芯完整吞并进统一冰蓝发光区。
   - **压缩分辨率防眼部糊块**：`compress_character_bundle.py` 默认把 `RAOE` 用 `NEAREST` 压到 `512×512`，会把全身图集里的小眼睛压成 4×2 锯齿糊块。对全身合图混元人形，主漫反射 `_00_A` 应保留 `2048×2048`（ETC1），主 `_00_RAOE` 应保留 **`1024×1024`（RGB24 + `BILINEAR`）**。
5. **三变金刚第二载具（`transformed_2`）真 `Transform` 重挂与 `InitFlags=0` 铁律**
   - `PropsController` 中的 `RootPath` 与 `RotationOffset` 在运行时会被引擎忽略！复用供体道具槽（如补天士 `chest`）作为 `transformed_2` 时，必须在**战斗与展厅两个 Prefab** 中直接修改底层 `Transform` 树：将节点从原父节点（如 `Spine1`）重挂到 `Hips`，赋与 `transformed` 完全一致的 `m_LocalRotation = (-0.5, -0.5, 0.5, 0.5)`，并归零子级 `Reference` 与 `COG` 的残留旋转（同时目标网格 `COG` 的 `bindpose[0]` 必须为纯单位阵 `I`）。
   - `transformed_2` 的 `InitFlags` 必须设为 **`0`**（`transformed` 保持 `8`），否则展厅点变形时引擎会把两套载具粘在一起同时显示。
6. **通用三变展厅交替展示突破（`PropsController.Reset` @ `0xEA1124`）**
   - 展厅变形按钮在 `UIPlayerController.ToggleTransformProps(1)` 中调用 `PropsController.Reset(PropInitFlags.FrontendTransformed)`（`init_flags == 8`），与战斗的 `Gameplay`（`init_flags == 1`）完全隔离。
   - 在 `hook.c` 钩住 `PropsController.Reset`（`0xEA1124`）：仅当 `init_flags == 8` 且通过 `GetProp(0xEA16C0)` 检测到 `"transformed_2"` 存在时，自动翻转 `s_showcase_alt_toggle ^= 1`，实现**全三变金刚通用（零硬编码角色名，弹簧与闪电同时生效）的“人形 → 载具 A → 人形 → 载具 B”展厅居中交替展示**。
7. **飞行载具凌空悬停高度调节法**
   - 对挂载在 `Hips` 下且已对齐水平坐标系的飞行载具（直升机/战机），只需修改其子级 `Reference` 节点的 `m_LocalPosition.y`（纯局部 `+Y` 即世界正上方，如展厅 `+4.2`、战斗 `+3.0`），即可让飞机干净凌空悬停，同时完全不影响同包陆地载具贴地。
8. **直升机旋翼“零偏心”几何轴心与 Unity 原生循环自转剪辑法**
   - **防偏心晃动**：严禁对包含混元不均匀布线桨毂的全部旋翼顶点取算术平均（`rotSum / rotCnt`）作为旋转中心（实测偏心达 `12.45 cm`！）。必须取 **180° 严格中心对称双桨叶 `SubMesh 1` 的包围盒中点 `0.5 * (min + max)`** 作为 `RotorMain` 轴心，令 `bindpose[1] = Translate(-rotorHub)` 且预制体 `bone[1]`（`chest_panel_left`）的 `m_LocalPosition = rotorHub`，实现 `0.000mm` 零偏心自转。
   - **最稳妥的持续自转**：不要手写二进制 Mecanim 字节流；直接在 Unity 批处理脚本中用 `sin(θ/2), cos(θ/2)` 连续四元数关键帧生成原生循环 `AnimationClip`（`loopTime = true`，周期 `0.32s`），打进 `*_mesh.assetbundle` 后注入 `transformed_2` 的 `AnimatorOverrideController` 全槽位，即可在展厅与战斗中同时丝滑自转。

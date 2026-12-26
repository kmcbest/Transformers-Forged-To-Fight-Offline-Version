# 弹簧（Springer / `springer_gs`）三变金刚开发交接文档

> **工作仓库**：`E:\Agent\TFTF-blender`（分支：`blender2`，尚未 `git commit` / `push`，已通过实机外观/三变验收）  
> **当前状态**：已完成三关精修挽救与实机复测验收——人形（3mm 紧凑重烘眼脸 + 眼芯填洞纯冰蓝 + 下巴零尖刺 + 刚体中裆 + 笔直手臂与刚体自然高模手）、双载具（展厅 1A 通用三变轮流交替展示 + 直升机凌空悬停 + 零偏心 `SubMesh 1` 旋翼循环自转 + 冰蓝防过曝车/机窗）、双形态动作/SP3 缝合及 APK 编译，**基础外观与三变展示已验收满意，待后续按需精调战斗武器/SP3 细节与制作专属头像**。

---

## 1. 当前产出与一键复现路径

- **最终测试 APK**：`C:\TFTF_blender_build_out\Transformers-9.2-offline-blender2.apk`（`1210.49 MB`）
  - 已验证 APK 内包含 `assets/assetpack/springer_gs_odr/springer_gs.assetbundle`、`assets/springer_gs_odr/toc.txt` 及最新版 `libdothook.so`（`1,707,672 bytes`）。
- **成品角色包**：`assets_redeco/springer_gs.assetbundle`（已压缩为 `16.42 MB`，LZ4，人形 `_00_A` 保留 `2048×2048` ETC1、`_00_RAOE` 保留 `1024×1024` RGB24 防眼部糊块，已注入原生循环旋翼自转剪辑 `springer_heli_rotor_spin`）。
- **Move 资产包**：`assets_redeco/moves.assetbundle`（共 `979` 个 Move，`>= 945` 门禁通过，增量追加了 7 个弹簧专属 Move）。
- **NativeHook 动态库**：`tools/nativehook/libdothook.so`（`1,707,672 bytes`，含 `skill_springer.c`、`hook.c` 战斗三变分流与 `PropsController.Reset` @ `0xEA1124` 通用展厅三变交替展示）。

---

## 2. 原始需求与完整架构设计

| 模块 | 配置方案 | 备注 / 关键细节 |
|---|---|---|
| **底包骨架 (Donor)** | 补天士 `rodimusprime_gs_mp09.assetbundle` | 身高 `10.968`，80 骨（含完整 30 根手指骨） |
| **开枪（Ranged 01..03）** | 借 **G1 铁皮 (`ironhide_gs_kabam`)** `shotGun_right_01..03` | `gun` 挂 `RightHand` 对齐铁皮偏移 `Pos=(-0.2649, 0.4300, 0.0500), Rot=(0, 270.96, 270.0)`；枪口/弹道为冰蓝色 |
| **武器：旋翼大剑 (`sword`)** | 复用补天士 `leftPistol` 槽改挂 `RightHand` | `InitFlags=0` 平时隐藏，仅在直升机 S1 与 SP3 拔出/投掷 |
| **形态切换机制** | 参考闪电 (`blitzwing_gs`)：开局默认赛车，**按住防御 1.0 秒切换** | 赛车模式 `mode=0`（白色 `E902` 图标）；直升机模式 `mode=1`（白色 `E184` 图标） |
| **赛车形态 (`transformed`, `mode=0`)** | **重击**：警车撞击 (`move_heavy_car_donut`)<br>**S1**：克劳莉娅 (`move_springer_car_s1`)<br>**S2**：惊破天 (`move_springer_car_s2`) | 惊破天 S2 后段切出 `gun` 并将蓄能特效替换为蓝色 |
| **直升机形态 (`transformed_2`, `mode=1`)** | **重击**：天火双导弹 (`move_heavy_jetfire_shoot`)<br>**S1**：狂飙 (`move_springer_heli_s1`)<br>**S2**：风刃 (`move_springer_heli_s2`) | 复用补天士自带独立 AOC 的 `chest` 槽改挂 `Hips`（`InitFlags=8, Rot=(0,-90,90)`）；狂飙 S1 拔出 `sword` |
| **SP3 终结技** | 借 **漂移 (`drift_cin_aoe`)** Stage (`TFormStage_Drift_Cin_AOE_Special03`) | 已重映射 `MatineeData` 至 `RodimusPrime_GS_MP09`，并将漂移舞台中 2 个剑 SMR 替换为 `cha_springer_gs_sword` |

---

## 3. 全流水线脚本与文件清单

### 3.1 原始与修模资产（`3rd-party-models/Springer/`）
- `HY-model/`：原始混元高模与 Astra 武器源文件（**保持原样未修改**）。
- `refined/`：全部非破坏性精修产物：
  - `springer_robot_refined.blend` / `.glb`（已修短下巴、封口、2K Cycles 烘焙）
  - `springer_car_refined.blend` / `.glb`（已对齐 BBox 烘焙 + 替换机头高清 E132 红汽车人标志）
  - `springer_heli_refined.blend` / `.glb`（已拆分独立 `Springer_Heli_Rotor`，重做 180° 旋转对称单刃刀感桨叶 + 替换 E132 红汽车人标志）
  - `springer_gun_sized.blend`（`0.43m`）、`springer_sword_sized.blend`（`0.70m`）
  - `rodimus_skeleton_ref.json`（补天士 80 骨权威世界坐标）
  - `springer_robot_rigged.blend`（绑定后的工程文件）

### 3.2 制作与打包脚本（`tools/springer/`）
1. `tools/springer/step1_bake_and_seal.py` — 2K Cycles 高烘低 + 封口。
2. `tools/springer/make_e132_decal.py` — 用 `Tecnica_Bold_116.ttf` `\uE132` 生成高清汽车人标志。
3. `tools/springer/step2_refine_all_assets.py` — 修下巴、重做 180° 旋翼、贴标、缩放武器。
4. `tools/springer/build_springer_textures.py` — 生成 6 套 Kabam PBR 贴图到 `toolchain/unity_build_project/Assets/Springer/Textures/`（**门禁 1：5/5 PASS**）。
5. `tools/springer/build_aligned_springer_assets.py` — 导出 5 个对齐 FBX（人形/赛车/直升机/枪/剑）与 4 张 Blender 压力图（`renders/springer_gate2/`，**门禁 2 PASS**）。
6. `toolchain/unity_build_project/Assets/Editor/BuildSpringerInspectionScene.cs` — Unity 阶段 3 验收场景、12 张对照图（`renders/springer_gate3/`）及 `toolchain/unity_build_project/AssetBundles/springer_mesh.assetbundle`（**门禁 3：赛车与直升机均 PASS，30/30 手指骨误差 `0.007 mm`**）。
7. `tools/springer/generate_springer_bundle.py` — 基于补天士底包生成四重隔离的 `assets_redeco/springer_gs.assetbundle`（5 网格 + 18 张独立贴图 + 双载具/双武器 `PropsController`）。
8. `tools/springer/upgrade_springer_kit.py` — 写入 7 个弹簧专属 Move 到 `assets_redeco/moves.assetbundle`，并克隆全部 donor 剪辑与漂移 SP3 Stage 到 `assets_redeco/springer_gs.assetbundle`。

### 3.3 服务端与 NativeHook 修改
- **新增**：
  - `Server/abilities/bots/springer.py`（赛车 `springer_car_mode` / 直升机 `springer_heli_mode` 双形态被动图标，已过 `validate_bot_ability.py springer_gs`）
  - `tools/nativehook/skills/bots/skill_springer.c`（开局赛车 `mode=0`，长按防御 1.0 秒切换直升机 `mode=1`）
- **修改**：
  - `Server/gamedata.py`（注册 `springer_gs`，博派战术系 5 星，当前头像临时占位 `rodim_gs`）
  - `Server/bot_names_zh.json`（`Springer` / `弹簧`）
  - `Server/abilities/sp_callouts.py`（临时复用补天士 SP 呼出 ID）
  - `Server/responses/GET__bcg_getUserData.json`（已添加满级 5 星弹簧）
  - `tools/nativehook/skills/skill_dispatcher.c`（注册 `g_module_springer`）
  - `tools/nativehook/hook.c`（6 处三变挂钩点：`ART_BASE_MAP`、SP 段数表、`hooked_PC_PlayAnimatorState`、`hooked_HasRangedHeavy`、`hooked_EnterMove`、`hooked_PropsController_SetScale/PlayAnimatorState/SetActive`）

---

## 4. 已踩并已修复的坑（详见 `Hunyuan_generated_3d_model_pipeline.md` 第十二章）

1. **下巴尖刺 & 眼睛糊白/金属空洞**：改用 `cage_extrusion=0.003` 重烘人形 2K 贴图（`tools/springer/m1_rebake_robot.py`）；`Head` 下沿收准至 `Z>=9.52`（前探 `y<-0.25` 100% 归 `Head`）；对 `is_cyan_glow` 做 `MaxFilter(11)` 形态学填洞消灭眼芯银色反光；显式覆写 `_emissive_overbright_range=3.5`、`_emissive_intensity_col=(0.08,0.72,1.0,0)`，车/机窗 `RAOE.B=0.28` 防过曝；主 `_00_A` 保留 2K、`_00_RAOE` 保留 1K `BILINEAR`。
2. **胯部中裆撕裂**：实测绿色中裆下沿达 `Z=5.20`，将中裆核心区（`|x|<0.48, Z>=5.15`）100% 锁死给 `Hips` 刚体。
3. **小臂骨折 / 双手后拉 / 面条手**：取消所有手臂强行平移与指骨拉伸，保留高模 100% 笔直手臂与自然微握双手，双手各 391 顶点 100% 刚性绑定至 `LeftHand`/`RightHand`。
4. **车机粘连 + 直升机竖立 + 悬停偏矮**：`transformed_2` 设 `InitFlags=0`；在战斗/展厅双预制体中真实将 `chest` 从 `Spine1` 重挂至 `Hips`（`localRot=(-0.5,-0.5,0.5,0.5)`）并归零 `Reference`/`COG` 旋转；抬升 `chest/Reference.localPosition.y`（展厅 `+4.2`、战斗 `+3.0`）；并在 `hook.c` 钩住 `PropsController.Reset`（`0xEA1124`）实现全三变金刚通用展厅轮流交替变形。
5. **螺旋桨跑到前轮底 / 偏心晃动 / 不转**：将 `cha_springer_gs_02` 规范为 `bone[0]=COG(I)` + `bone[1]=RotorMain(Translate(-rotorHub))`，用 `SubMesh 1`（180° 对称双桨叶）包围盒中点求得精确零偏心轴心 `(0.000, 4.158, 0.512)`（修正原顶点平均 `12.45cm` 偏心）；并在 Unity 生成原生循环剪辑 `springer_heli_rotor_spin` 写入直升机 `AOC` 全 93 个槽位。

---

## 5. 后续可选精调项（TODO）

外观与三变展示已验收满意，后续可按需推进：

1. **战斗武器握持与特效细节精调**：
   - 开枪（铁皮动作）时检查 `gun` 在右手的位置与枪口火焰对齐度；
   - 狂飙 S1 挥剑时检查 `sword` 握持角度/正反面以及 `PropEvent` 显隐帧；
   - 惊破天 S2 后段检查 `gun` 拔出时机及蓝色蓄能/光束颜色。
2. **漂移 SP3 实机核查**：确认变形触发、结尾投掷大剑大小与朝向、有无洋红材质。
3. **专属头像 & 独立技能**：目前 `gamedata.py` 头像暂用 `rodim_gs`，待动作验收通过后可补做弹簧专属 `portrait_springer_gs_large/small/quest` 头像与正式技能设计。
4. **验收通过后再 Commit & Push**：本会话全部改动均未提交，待你指令后再整理提交至 `blender2`。

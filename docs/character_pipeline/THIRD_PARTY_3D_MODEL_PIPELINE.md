# 《TFTF 第三方 3D 模型导入与骨骼蒙皮全自动化管线指南》
## Complete Engineering Specification: 3rd-Party 3D Model Ingestion, Skeleton Retargeting, and AssetBundle Grafting in Transformers: Forged to Fight

> **文档版本**：v2.0 (Revival Production Edition — Demolishor + Elita One + Onslaught Complete Specification)  
> **适用引擎**：Unity 5.5.x / 5.6.x (游戏底版运行时) & Unity 2020.3.31f1 LTS (工具链验收与网格编译器)  
> **面向对象**：在不同机器或不同模型梯队（如 Gemini 3.8 初筛构建 + 高阶精修收尾）上执行新角色 3D 移植的自主智能体（AI Agent）与逆向工程开发者  
> **三大标杆成功案例**：  
> 1. **破坏者（Demolishor，`demolishor_gs`）** $\rightarrow$ 电影铁皮母体（`ironhide_cin_rotf`，刚体基础通路验证）  
> 2. **艾丽塔（Elita One，`elita_one_gs`）** $\rightarrow$ 阿尔茜母体（`arcee_gs_deluxe2014`，30 指节灵动卷曲、3D 独立发光眼、`NM.Blue` 去金属化）  
> 3. **袭击（Onslaught，`onslaught_gs`）** $\rightarrow$ 电影铁皮母体（`ironhide_cin_rotf`，Combaticons 合集剥离、常驻武器格斗化外挂、飞轮刚体归属修复、UE3 双壳拆三节灵动指骨、眼睛与狂派紫纹一次点亮）

---

## 目录
0. [【AI 智能体必读铁律】严禁跳步与四道强制视觉验收门禁 (Mandatory Anti-Rush & Visual Gate Protocol)](#0-ai-智能体必读铁律严禁跳步与四道强制视觉验收门禁)
1. [管线架构与核心原理 (Architecture & Principles)](#1-管线架构与核心原理)
2. [开发环境与工具链自动化部署 (Toolchain Setup)](#2-开发环境与工具链自动化部署)
3. [Unity 账户激活与无头编译配置 (Unity Licensing & Headless Build)](#3-unity-账户激活与无头编译配置)
4. [全流程模型制作与资产嫁接 (End-to-End Asset Pipeline)](#4-全流程模型制作与资产嫁接)
   * 4.1 母体骨骼真值与层级树逆向提取
   * 4.2 空间坐标系变换与轴向重映射
   * 4.3 手部双轨绑定策略（标准 30 根灵动指节 vs 兜底手掌折叠）与刚体子件权重审计
   * 4.4 PBR 贴图转码、多材质 2048 图集与眼睛/能量纹一次点亮
   * 4.5 角色头像（Portrait）占位与工业化工作流规范
   * 4.6 Unity 验收场景构建、防锁并发编译与人机交接机制
   * 4.7 AssetBundle 容器重写、双 Prefab 物理隔离与 BindPose/Hash 注入（防隐形六大铁律）
   * 4.8 全链路服务端注册、双端中文字典与客户端 NativeHook 接入
5. [常见故障排查与已结案死胡同 (Troubleshooting & Settled Dead Ends)](#5-常见故障排查与已结案死胡同)
   * 5.1 母体对照角色丢失/隐形（Host Reference None Mesh / Invisible）根因机理与双重持久化解法
   * 5.2 点击播放动作不播放/人物定格/仅位移滑步（Animations Frozen or Skating Without Articulation）根因机理与 Mecanim Avatar 闭环规范
6. [十步标准作业流水线模板 (10-Step Foolproof SOP)](#6-十步标准作业流水线模板)
7. [架构复盘与真机渲染失真根因分析及演进路线 (Architecture Retrospective & Runtime Distortion Root Cause)](#7-架构复盘与真机渲染失真根因分析及演进路线-architecture-retrospective--runtime-distortion-root-cause)
8. [高难实战攻坚专题一：艾丽塔全 30 根手指灵活卷曲、3D 独立发光眼、载具 180° 修正与 NM.Blue 去金属化](#8-高难实战攻坚专题全-30-根手指灵活卷曲3d-独立发光眼与载具-180-朝向逆转深度避坑指南)
   * 8.1 第一攻坚难题：30 根手指灵活卷曲与 1:1 关节轴向精准对齐
   * 8.2 第二攻坚难题：眼睛点亮位置与发光遮罩（独立 3D 眼球镜片与 RAOE 通道图集错位）
   * 8.3 第三攻坚难题：载具模式朝向 180° 反转（Vehicle Mode Yaw Flip）
   * 8.4 关键资产与核心脚本速查表
   * 8.5 第四攻坚难题：Kabam 法线蓝通道隐藏金属度（NM.Blue）导致全身镜面发暗与珍珠白提亮
9. [高难实战攻坚专题二：合集包角色剥离、射击游戏武器格斗化、飞轮归属修复与双壳三节灵动手指（FOC 袭击 Onslaught 全案）](#9-高难实战攻坚专题二合集包角色剥离射击游戏武器格斗化飞轮归属修复与双壳三节灵动手指foc-袭击-onslaught-全案)
   * 9.1 多角色合集 FBX 精准剥离与大小写无关贴图重连
   * 9.2 射击游戏常驻武器格斗化适配（母壳对比选型与前臂外挂重炮方案）
   * 9.3 “车轮飞在半空/护甲脱节”根因排查与同壳同骨铁律
   * 9.4 UE3 双骨手指拆分为真三节灵动指骨（连通壳体拓扑切分 + 先接地后对齐 `0.001mm` 铁律）
   * 9.5 Unity 验收台四大工程暗坑（`BakeMesh` 无头渲染、5.6 `Avatar` 肌肉表保留、Hub 默认场景、防锁沙盒打包）
   * 9.6 袭击（Onslaught）完整可复用脚本索引（供后续吵闹/诈骗/旋风/爆炸直接套用）
10. [旋风（Vortex）与直升机/战机类空军角色专属流水线（借壳 Grindor 实战）](#10-旋风vortex与直升机战机类空军角色专属流水线借壳-grindor-实战)
   * 10.1 载具朝向防垂直与纯刚体旋转铁律（Anti-Vertical Yaw-Pitch Standard）
   * 10.2 载具 45 骨骼多部件权重挂载与副 SMR 屏蔽
   * 10.3 直升机主旋翼持续旋转动画机制与双重暗坑排查标准（Rotor Continuous Spin Engineering Protocol）
11. [高难实战攻坚专题三：特型角色与武器模具专属流水线实战](#11-铁腕strongarm与战术轮式警用皮卡专属流水线借壳-prowl-实战)
   * 11.1 ~ 11.13 铁腕（Strongarm）与战术轮式警用皮卡专属流水线（借壳 Prowl 实战）
   * 11.14 ~ 11.15 三变金刚（闪电 Blitzwing）双载具单骨 COG 逆矩阵与连环 SP3
   * 11.16 ~ 11.17 第三方持械角色（史达 Star Saber）Unity HITL 握剑精调台与 Alliance 模具
   * 11.18 飞标（Swoop）与飞行动物/鸟兽模具
   * 11.19 横炮（Sideswipe ROTF）双刀刺客与反关节轮滑模具：3 指非对称手掌安全收敛、正面朝向确认门禁、跨角色直立待机（Necrotronus）反关节自适应、SP3 跨角色 Stage 借用载具变形三重齿轮与混合连招招式缝合
   * 11.20 闪电（Eternal War Blitzwing）三变模具：跨周期负 U 镜像平铺还原、世界轴心拳头烘焙、双 Prefab 重父化防闪退、C# 打包防二次 UV 花屏/陷地、动态枪剑与多投射物防覆盖铁律
   * 11.21 爆炸（Blast Off / FOC Combaticons）基于高大母壳（震天尊）的四重隔离、等比缩放与自发光防白化铁律
12. [生成式 3D 模具（Tripo AI 等）导入与工业化抢救规范（小淘气 Nautica 借壳克劳莉娅全案）](#12-生成式-3d-模具tripo-ai-等导入与工业化抢救规范小淘气-nautica-借壳克劳莉娅全案)
   * 12.1 生成式 3D（Tripo GLB）五大先天通病与预处理铁律
   * 12.2 Kabam 不透明单材质下的面部、护目镜与关节防穿帮规范
   * 12.3 女性母体选型、原生灵动手掌嫁接与载具 `0.01x` 蚂蚁隐形门禁
   * 12.4 打包链路、模拟器残留热更包与同母体个性化待机复用
   * 12.5 小淘气（Nautica）可复用脚本与资产速查表

---

## 0. 【AI 智能体必读铁律】严禁跳步与四道强制视觉验收门禁

> **致所有执行本管线的 AI 模型（特别是初筛构建模型）：**  
> 历史教训证明：**凡是跳过 Blender/Unity 分步渲染比对、急于直接生成 `.assetbundle` 和 `build_apk.py` 的尝试，100% 会导致进游戏人物空白隐形、车轮悬空乱飞、贴图错位或全身散架！**  
> 执行任何新角色移植时，必须严格遵守本地预置工具链固定路径，并**逐关通过以下四道强制视觉渲染门禁**（每一关输出 PNG 后，Agent 必须亲自用读图工具审阅画面，绝不允许“盲打”推进）：

### 0.1 本地预置工具链绝对路径（严禁全盘递归搜索）
* **Blender 3.6.23 无头引擎**：`E:\Agent\TFTF-blender\toolchain\blender\blender.exe`
* **Unity 2020.3.31f1 编译器**：`E:\Agent\TFTF-blender\toolchain\Unity_2020.3.31f1\Editor\Unity.exe`
* **标准 Unity 验收工程**：`E:\Agent\TFTF-blender\toolchain\unity_build_project`
* **官方通用程序化动作包**：`E:\Agent\TFTF\assets_netflix\character_anim_procedural.assetbundle`

### 0.2 四道不可跳过的强制视觉门禁（4 Mandatory Visual Gates）
1. **【门禁一：资产剥离与贴图点亮三视图】**  
   从原模/合集包提取目标角色的**人形 + 武器 + 载具**，自动重连 `textures/` 目录贴图后，必须在 Blender 中输出**三栏预览渲染图**并肉眼核查：无紫红色丢贴图、无背面剔除黑洞、眼部/能量纹发光贴图正确识别。
2. **【门禁二：Blender 姿态对齐、先接地后对指节、零权重子件（车轮/甲片）清零】**  
   对齐母壳站姿时，必须**先摆好双腿并将骨架整体接地（`arm.location.z -= min_z`），然后再把前臂、手腕和 30 根手指关节 1:1 对齐至母壳 `m_BindPose` 坐标**（严禁对齐手指后再平移网格 Z 轴！）。合并网格后必须检查是否所有静态子件（如 `STAT_Wheel` 车轮、背炮、肩甲盖）都拥有 `1.0` 刚体权重且与外层护甲同属一根骨骼（如肩轮与肩甲同归 `Left/RightShoulderPad`，小腿轮归 `Left/RightLeg`），并渲染与官方母体 OBJ 的并排站姿对比图。
3. **【门禁三：Unity 权威并排场景 9 动作同步渲染 + 人工验收门禁（核心卡点！）】**  
   在 `unity_build_project` 生成 `Assets/Scenes/<Bot>_Inspection.unity`（左：官方母体原版，右：新角色，挂载 `<Bot>PreviewController.cs` 与 `<Bot>FingerTester.cs`），使用 `SkinnedMeshRenderer.BakeMesh()` 渲染 **9 张同步动作对比图**（`00 绑定站姿`、`01 战斗待机`、`02 展厅 45° 待机`、`03 背面背炮与车轮`、`04 刺拳出击`、`05 必杀远程开炮`、`06 载具水平并排`、`07 高踢腿极限测试`、`08 胜利特写`）及**手指张开/握拳微距图**。  
   * **自检重点**：特别放大检查 **`07 高踢腿`** 与 **`04 刺拳`** 中车轮/肩甲/武器是否悬空脱节、手指是否自然屈伸、眼睛是否发亮、载具是否四轮水平朝向 `+Z`。  
   * **强制停顿点**：**在人类用户于 Unity 编辑器或渲染图中明确验收通过前，严禁生成游戏端 `assets_redeco/<bot>_gs.assetbundle`，更严禁运行 `build_apk.py`！**
4. **【门禁四：AssetBundle 六项防隐形校验 + APK 四项完整性门禁】**  
   人工验收通过后，导出 Android 原生网格包并合成 `assets_redeco/<bot>_gs.assetbundle`，必须通过脚本断言校验 **`m_Container` 路径已改名、双 Prefab 骨骼物理隔离、`m_BindPose` 与 `m_BoneNameHashes` 数量 100% 匹配母壳、多余挂件 SMR（如 `grenade`）已禁用、材质三通道 `m_Scale=(1,1)/m_Offset=(0,0)` 已归零、LZ4 压缩已开启**，最后打包签名 APK 并验证 ODR 包 0 缺失。

---

## 1. 管线架构与核心原理

### 1.1 问题定义
TFTF 原版游戏包含上百个高质量的角色动画与特技动作树（`moves.assetbundle`），但原生角色数量受限。本管线的核心目标是：**将任意第三方标准 3D 模型（如主机游戏 FOC、SFM、Sketchfab 的 FBX/OBJ）无缝嫁接进 TFTF 官方角色的骨架上，使其完美继承官方的高精战斗动作、连招判定、展厅待机与技能特效，同时在 Android 端以 60 FPS 稳定运行，无崩溃、无渲染畸变。**

```mermaid
flowchart TD
    A["第三方原始模型 (FBX/OBJ)<br/>(FOC Demolishor: Z-up, +X 朝向)"] --> B["Blender 自动化脚本<br/>(坐标转换 + 尺寸标定 10.42m)"]
    C["官方母体资产包<br/>(ironhide_cin_rotf.assetbundle)"] --> D["真值提取脚本 (Python)<br/>(80 骨骼世界矩阵 + 91 变换树)"]
    B --> E["顶点组拓扑映射<br/>(79 部件对齐 80 骨骼，手指合流手掌)"]
    D --> E
    E --> F["规范化 FBX 导出<br/>(demolishor_prepared.fbx)"]
    G["PBR 贴图素材 (Albedo, Normal)"] --> H["RAOE 通道合成<br/>(Roughness, AO, Emission)"]
    F --> I["Unity 2020.3 Headless Compiler<br/>(AssetBundleBuilder.BuildBundles)"]
    H --> I
    I --> J["原生 Mesh AssetBundle<br/>(demolishor_mesh.assetbundle)"]
    J --> K["底盘嫁接脚本 (UnityPy)<br/>- 展厅/战斗双 Prefab 隔离<br/>- Stream 0 绝对坐标重写<br/>- 官方真值 BindPose 强行注入"]
    C --> K
    K --> L["最终角色 AssetBundle<br/>(assets_redeco/demolishor_gs.assetbundle)"]
    L --> M["APK 编译与自动推流安装<br/>(build_apk.py + INSTALL-ADB.py)"]
```

### 1.2 GPU 骨骼蒙皮关键数学约束（Linear Blend Skinning, LBS）
Unity 的 GPU 顶点蒙皮遵循以下刚性变换公式：
$$\mathbf{v}_{\text{world}} = \sum_{i=1}^{k} w_i \cdot \left( \mathbf{M}_{\text{bone}_i}^{\text{anim}} \cdot \mathbf{B}_i \right) \cdot \mathbf{v}_{\text{mesh}}$$
* $\mathbf{v}_{\text{mesh}}$：网格顶点在 Mesh Stream 0 中的局部静止坐标；
* $\mathbf{B}_i$：存储在网格 `m_BindPose` 数组中的**绑定姿态逆矩阵（Inverse Bind Matrix）**；
* $\mathbf{M}_{\text{bone}_i}^{\text{anim}}$：动画系统当前帧为骨骼 $i$ 计算的世界变换矩阵；
* $w_i$：顶点对骨骼 $i$ 的归一化权重（$\sum w_i = 1.0$）。

> **【黄金恒等律】**：  
> 若要保证模型在初始绑定姿态下**没有任何形变、拉扯或漂移**，则当前骨骼在静止姿态的世界矩阵 $\mathbf{M}_i^{\text{rest}}$ 与其逆绑定矩阵 $\mathbf{B}_i$ 的乘积必须恒等于单位矩阵：
> $$\mathbf{M}_i^{\text{rest}} \cdot \mathbf{B}_i \equiv \mathbf{I} = \begin{bmatrix} 1 & 0 & 0 & 0 \\ 0 & 1 & 0 & 0 \\ 0 & 0 & 1 & 0 \\ 0 & 0 & 0 & 1 \end{bmatrix}$$
> 本管线的所有对齐脚本均经过浮点级严密校验（实测最大误差 $\le 0.000167$），这是确保模型绝不炸裂的数学基石。

---

## 2. 开发环境与工具链自动化部署

在新的开发宿主机或沙盒环境中，所有依赖项均优先部署在拥有充裕空间的非系统盘（推荐 `D:\Agent\tftf\toolchain\`）。

### 2.1 依赖矩阵
| 组件 | 推荐版本 | 用途 | 部署模式 |
| :--- | :--- | :--- | :--- |
| **Python** | 3.10+ (x64) | 逆向提取、贴图处理、矩阵计算、APK 注入 | 本地系统环境 |
| **UnityPy** | 1.20+ | 读取、修改与重打包 UnityFS AssetBundle | `pip install UnityPy` |
| **Pillow / numpy** | 最新 | 图像通道合流与矩阵运算 | `pip install Pillow numpy` |
| **Blender** | 3.6 LTS Portable | 空间旋转、尺寸缩放、骨架生成与网格权重绑定 | 便携版解压即用 |
| **Unity Hub** | 3.x | 管理 Unity Editor 安装与个人许可证维护 | 静默安装命令行 |
| **Unity Editor** | 2020.3.31f1 (Android Support) | 编译兼容 Unity 5.x 的 Mesh AssetBundle | 离线安装包或 Hub 命令行 |
| **Android NDK** | r26d (aarch64) | 编译 `hook.c` (libtftfhook.so) | 本地目录配置 |
| **ADB** | 34.0+ | 安装测试 APK 与远程 logcat 抓取 | 平台工具集 |

### 2.2 工具链一键静默下载与安装脚本
编写并执行自动化下载脚本 `tools/download_toolchain.py`：
```python
# tools/download_toolchain.py
import sys, subprocess
from pathlib import Path

TOOLCHAIN_DIR = Path(r"D:\Agent\tftf\toolchain")
DOWNLOADS_DIR = TOOLCHAIN_DIR / "downloads"
DOWNLOADS_DIR.mkdir(parents=True, exist_ok=True)

# 1. 下载 Unity Hub 安装包 (中国区官方加速 CDN)
HUB_URL = "https://public-cdn.cloud.unitychina.cn/hub/prod/UnityHubSetup.exe"
hub_installer = DOWNLOADS_DIR / "UnityHubSetup.exe"
if not hub_installer.exists():
    print("[*] Downloading Unity Hub...")
    subprocess.run(["curl.exe", "-L", "-C", "-", "-o", str(hub_installer), HUB_URL], check=True)

# 2. 静默安装 Unity Hub 到 D 盘（防止 C 盘空间爆满）
HUB_INSTALL_DIR = TOOLCHAIN_DIR / "UnityHub"
if not (HUB_INSTALL_DIR / "Unity Hub.exe").exists():
    print(f"[*] Silently installing Unity Hub to {HUB_INSTALL_DIR}...")
    subprocess.run([str(hub_installer), "/S", f"/D={HUB_INSTALL_DIR}"], check=True)

# 3. 安装 Python 核心三方库
print("[*] Installing Python packages...")
subprocess.run([sys.executable, "-m", "pip", "install", "--upgrade", "UnityPy", "Pillow", "numpy"], check=True)
print("[✓] Toolchain bootstrap completed successfully.")
```

---

## 3. Unity 账户激活与无头编译配置

在自动化 CI/CD 或 Agent 无头执行环境下，Unity Editor 必须有合法激活的许可证才能在 `-batchmode` 下运行；否则会直接报 `No valid license found` 退出。

### 3.1 Unity 许可证工作机理
Unity 2020+ 引入了独立的外部授权守护客户端（`Unity.Licensing.Client.exe`）。当执行无头打包时：
1. `Unity.exe` 通过 IPC 本地通道（如 `LicenseClient-lenovo-2020.3.31`）连接授权客户端；
2. 校验通过后分配个人版序列号（形如 `2476053794704-UnityPersXXXX`）；
3. 退出时释放通道。

### 3.2 首次激活实操步骤（人类用户 / Agent 引导）
1. **启动 Unity Hub**：
   运行 `D:\Agent\tftf\toolchain\UnityHub\Unity Hub.exe`。
2. **登录 Unity 账户**：
   点击右上角头像进行登录（支持微信扫码、Unity ID、邮箱登录）。
3. **激活免费个人许可证（Personal License）**：
   * 点击设置（齿轮图标） -> **Licenses（许可证管理）**；
   * 点击 **Add License（添加许可证）** -> 选择 **Get a free personal license（获取免费个人版许可证）**；
   * 勾选“公司或个人年收入低于 10 万美元”，点击 **Agree and get license（同意并激活）**。
4. **安装对应版本的 Unity Editor**：
   * 推荐版本：`Unity 2020.3.31f1`（此版本生成的 AssetBundle 对 Unity 5.5/5.6 游戏母体具有极佳的向下兼容性）。
   * **必选组件**：在安装选项中，必须勾选 **Android Build Support**（包含 `AndroidPlayer` 扩展组件）。

---

## 4. 全流程模型制作与资产嫁接

### 4.1 母体骨骼真值与层级树逆向提取
为了将第三方模型绑定到铁皮骨架上，必须先获取官方铁皮骨骼的**地面真值（Ground Truth）**。

执行 `tools/demolishor/dump_ironhide_hierarchy.py` 与 `export_80_bones_data.py`：
1. **解析 GameObject 与 Transform 树**：
   遍历官方 `ironhide_cin_rotf.assetbundle`，记录全部 396 个 Transform 节点的 `m_LocalPosition`、`m_LocalRotation`、`m_LocalScale`、父子 PathID 关联。
2. **提取 80 根骨骼世界矩阵**：
   读取主要渲染器 `cha_ironhide_cin_rotf_00` 的 SkinnedMeshRenderer (SMR)，取得 80 根骨骼的原始排序与 $m\_BindPose$。
   通过公式 $\mathbf{M}_{\text{world}} = (\mathbf{B}_i)^{-1}$ 计算每一根骨骼在世界空间下的真实坐标，导出为 `ironhide_80_bones.json`。

### 4.2 空间坐标系变换与轴向重映射
不同游戏引擎与建模软件使用的坐标系各不相同：
* **原始《塞伯坦陨落》(FOC) 模型**：右手系，$Z$-up，正前方朝向 $+X$ 轴，左右宽度为 $Y$ 轴；
* **TFTF (Unity 游戏端)**：左手系，$Y$-up，正前方朝向 $+Z$ 轴，左右宽度为 $X$ 轴；
* **Blender**：右手系，$Z$-up，正前方朝向 $-Y$ 轴，左右宽度为 $X$ 轴。

#### 顶点坐标绝对映射公式（Stream 0 变换）
在资产打包注入时，直接对网格数据流中的顶点坐标执行绝对变换：
$$X_{\text{new}} = P_x \quad (\text{左右宽度})$$
$$Y_{\text{new}} = P_z \quad (\text{垂直高度，范围 } [0.00, 10.42\text{m}])$$
$$Z_{\text{new}} = -P_y \quad (\text{前后进深})$$

> **高度缩放系数**：FOC 原生导出的网格经过 $1.775$ 倍等比缩放后，站立高度正好达到 $10.42$ 米，与游戏内铁皮的身高与重心包围盒完美贴合。

### 4.3 手部双轨绑定策略（标准 30 根灵动指节 vs 兜底手掌折叠）与刚体子件权重审计

#### 1. 手部双轨策略（重要勘误与升级！）
早期移植破坏者（`demolishor_gs`）时，曾在未对第三方手骨做 Pose 对齐的情况下直接映射指骨名，导致手部因逆绑定矩阵轴心错位炸成尖刺，误以为“电影铁皮的手指蜷缩在炮管内不可用”。  
**经 `ironhide_80_authoritative_bindposes.json` 与 `arcee_bindposes.json` 逆向实测证实**：无论是阿尔茜（63 骨）还是电影版铁皮（80 骨），其官方 `m_BindPose` 中的 **30 根手指关节均为标准张手姿态**（四指垂直朝下 `Y: 4.395 -> 4.042 -> 3.757`，拇指水平朝前 `Z: 0.345 -> 0.726 -> 0.918`，左手局部 `+Z` / 右手局部 `-Z` 旋转即可自然屈指握拳）。因此手部绑定按原模条件执行双轨标准：
* **轨道 A（标准推荐方案——全 30 根灵动指节 1:1 对齐）**：  
  凡是原模拥有独立手指几何体（如艾丽塔、袭击、吵闹、声波等），一律在 Blender 中**先将骨架整体接地（`arm.location.z -= min_z`），再逐节把 `Thumb1..3`、`Index1..3`、`Middle1..3`、`Ring1..3`、`Pinky1..3` 对齐至母壳 `m_BindPose` 世界坐标**（误差 $\le 0.001\text{ mm}$；若 UE3 原模四指仅有两根骨骼但包含两块分离装甲壳体，按 **9.4 节** 拓扑连通分量拆分为真三节指骨），并在 Unity 挂载 `<Bot>FingerTester.cs` + `<Bot>HandFixer.cs`。这样角色在待机时手指自然微张松弛，出拳时自动收拢紧握！
* **轨道 B（兜底方案——刚体手掌折叠）**：  
  仅当第三方模型本身没有独立手指（例如手臂末端直接是封闭重炮筒或一体死拳，如破坏者 Demolishor）时，才将手部子顶点组统一折叠至 `LeftHand` / `RightHand`；脚趾统一合并至 `LeftFoot` / `RightFoot`。

#### 2. 静态子网格（车轮 / 肩甲盖 / 背炮）零权重必查铁律
许多主机/PC 游戏提取模型（如 FOC 的 `.mo.dmx` / `.fbx`）中，车轮（`RB_Onslaught_STAT_Wheel.mo.005..008`）、护盾或武器是**直接作为子物体挂在某根骨骼下（Bone Parenting），自身 `vertex_groups` 完全为空**！
* **致命后果**：一旦执行 `bpy.ops.object.join()` 合并全身网格，这些车轮变成 `len(v.groups) == 0` 的零权重孤立顶点；或者回退逻辑把肩部车轮绑到了大臂 `LeftArm`，而包裹车轮的肩甲外壳 `CapL` 绑在了 `LeftShoulderPad`——待机站立时看似正常，但一做高踢腿或挥拳动作，**车轮就会穿破肩甲或悬空飞在半空中**！
* **强制审计准则**：
  1. 在 `join()` 前或权重重映射时，显式检查所有 `not w_acc`（零权重）构件，按空间位置精确赋予 `1.0` 刚体权重；
  2. **同壳同骨铁律**：凡是视觉上嵌在某块护甲内部的车轮/装饰件，必须与该护甲绑定在**完全相同的单一骨骼**上（例如肩轮 + 肩甲盖统一归 `LeftShoulderPad` / `RightShoulderPad`，小腿轮 + 胫甲统一归 `LeftLeg` / `RightLeg`，背部双炮归 `Spine1`）；
  3. **硬表面刚体截断**：主导骨骼权重 $\ge 0.65$ 的顶点一律截断为 `1.0` 纯刚体权重，杜绝金属装甲像橡胶一样拉伸。

### 4.4 PBR 贴图转码、多材质 2048 图集与眼睛/能量纹一次点亮
TFTF 的 `Character/PBR` 着色器采用三贴图通道规范（详见 **8.2** 与 **8.5** 节）：
1. **`_base_tex`（漫反射图集，RGBA）**：**Alpha 通道必须强制填满 `255`（纯不透明）**，严禁携带透明镂空 Alpha；对于眼睛护目镜与赛星能量纹，直接读取原模 `_E / _Emis / _Glow` 贴图，在发光像素处将漫反射底色提亮为高饱和发光色（如护目镜金黄、狂派紫纹、汽车人冰青），避免底色暗灰导致发光浑浊。
2. **`_normal_tex`（法线 + 金属度复合图）**：外部 DirectX 法线必须先翻转绿通道（`G = 255 - G`）转为 Unity OpenGL 标准；在启用 `_METALLIC_TEX` 的 Kabam 材质中，**蓝通道 `NM.B` 实为逐像素金属度遮罩**（陶瓷/白甲设 `0`，涂装金属装甲设 `110~140`），`A = 255`；而在给 Unity Editor `Standard` 验收场景预览的贴图中则保留常规三轴 `(Nx, Ny, Nz)`。
3. **`_pbr_composite_tex`（RAOE 复合遮罩图）**：`R = Roughness`（推荐 `180~215` 防油腻镜面反射），`G = AO`，**`B = Emissive Mask`（直接写入原模发光贴图亮度 `0..255`，实现眼睛与全身能量线一次精准点亮！）**，`A = 255`。
4. **多部件零出血 `2048×2048` 棋盘图集法**：当原模包含 6~10 个独立材质槽（胸、腿、头、上臂、前臂、车轮、重机枪、背炮、阵营徽章）时，按固定矩形格（`MAT_UV_BOX`）拼合为单张 `2048×2048` 图集，并在重映射多边形 UV 时先将原始 `(u, v)` 钳制在 `[0.004, 0.996]` 内再缩放到对应格子，彻底杜绝 Mipmap 跨格溢色！

### 4.5 角色头像（Portrait）占位与工业化工作流规范
在开发新机体时，角色在游戏内需要提供全套规格的头像文件并放置在 `assets_redeco/`（同时覆盖带 `_gs` 后缀与不带后缀的键名，共 8 个文件以兼容所有 UI 面板）：
* `portrait_<bot>_gs_large.png` & `portrait_<bot>_large.png` (大图)
* `portrait_<bot>_gs_small.jpg` & `portrait_<bot>_small.jpg` (编队网格小图)
* `portrait_<bot>_gs_quest.png` & `portrait_<bot>_quest.png` (副本棋盘头像)
* `<bot>_gs.png` & `<bot>.png` (对话立绘占位)

#### 严禁行为：切勿直接从 3D 贴图截取头像
严禁从机体 3D UV 展开贴图中裁切所谓“面部”充当头像！在人工/AI 精修专属头像就绪前，直接提取母体官方角色的 3 套头像复制占位即可，后期直接同名覆盖 `assets_redeco/` 热替换。

### 4.6 Unity 验收场景构建、防锁并发编译与人机交接机制
1. **先验收后打包（绝对门禁）**：必须先在 `toolchain/unity_build_project` 构建 `Assets/Scenes/<Character>_Inspection.unity`，左侧放官方母体（如 `Ironhide_Official_Reference`），右侧放新角色（`Onslaught_Candidate`），头顶绘制醒目 3D 标签，挂载同步动作控制器与手指测试器，渲染 9 组动作并等待人类用户在 Unity 中确认无误后，才允许进入网格打包！
2. **双模式零冲突编译 `mesh.assetbundle`**：
   * **模式一（用户已在 Unity Editor 打开 `unity_build_project` 时——推荐沙盒无头编译或菜单点击）**：  
     切勿对已打开的 `unity_build_project` 直接运行 `-batchmode`（会触发工程文件锁报错退出）！Agent 可先用 `Get-Process Unity` 检测：若主工程已打开，要么请用户在顶部菜单点击一键打包，要么将 `Assets/<Character>/*.asset` 与 `Packages/manifest.json` 同步到当前会话的独立无锁沙盒工程（如 `scratch/unity_ab_packer`）中调用 `Unity.exe -batchmode` 秒级编译输出 `AssetBundles/<character>_mesh.assetbundle`！
   * **注意 Play Mode 保护**：任何写入 `Assets/Editor/` 的打包菜单脚本必须先判断 `if (EditorApplication.isPlaying)`，禁止在 Play 模式下直接调用 `BuildPipeline.BuildAssetBundles`。
3. **母体参照 Mesh 磁盘持久化与 Avatar 闭环规范（详见 5.1 与 5.2 节）**：
   * 构建场景时必须使用 `AssetDatabase.CreateAsset(persistedMesh, "Assets/<Bot>/cha_<host>_00.asset")` 将母体网格固化为磁盘资产，严禁直接赋 AssetBundle 临时内存对象，杜绝重开工程或编译后母体网格失联变为 `None (Mesh)`；
   * 制作动作注册包时必须同步注册母体 `Avatar` 与 `Mesh` 的 PathID，控制器严禁给 `anim.avatar` 赋 `null`，确保 Mecanim 骨骼映射树完好，杜绝人物动作僵死或仅位移滑步。

### 4.7 AssetBundle 容器重写、双 Prefab 物理隔离与 BindPose/Hash 注入（防隐形六大铁律）
官方母体资产包（如 `ironhide_cin_rotf.assetbundle`）内包含展示厅 Prefab（`<bot>.prefab`）与战斗轻量 Prefab（`<bot>_lw.prefab`）。**以往 AI 模型直接改完 Mesh 保存后，进游戏人物模型完全空白/隐形，100% 是漏掉了以下六大必改项之一**（完整标准实现见 `tools/onslaught/generate_onslaught_bundle.py`）：

1. **【防隐形第 1 铁律】重写 `AssetBundle.m_Container` 注册键与根 Prefab `m_Name`**：  
   游戏客户端通过 `bundle.LoadAsset("assets/bundles/characters/merged/<new_bot>/<new_bot>.prefab")` 加载角色！若保留了母体的 `ironhide_cin_rotf.prefab` 路径键名，客户端加载直接返回 `null`，角色在展厅与战斗中完全隐形！必须将 `m_Container` 中所有母体路径字符串替换为 `<new_bot>`，同步修改 `m_AssetBundleName` 并重映射内部 `CAB-` 标识（24 字节等长替换），且将两个根 `GameObject.m_Name` 改为 `<new_bot>` 与 `<new_bot>_lw`。
2. **【防隐形第 2 铁律】双 Prefab 骨骼 `Transform` PathID 严格物理隔离**：  
   Prefab 1（展厅）与 Prefab 2（`_lw` 战斗）各自拥有独立的一整套骨骼树。重定向 SMR 的 `m_Bones` 与 `m_RootBone` 时，必须分别在各自根节点子树内查找对应骨骼名 PathID，严禁跨 Prefab 混用（否则切入战斗瞬间 `SIGTRAP` / `SIGSEGV` 闪退）。
3. **【防隐形第 3 铁律】100% 注入母体权威 `m_BindPose` 与 `m_BoneNameHashes`**：  
   将 Unity 嫁接校准好的 `cha_<bot>_grafted`（人形）与 `cha_<bot>_vehicle_grafted`（载具）字节流写入母体对应 Mesh 对象后，必须原封不动拷入母体原始 Mesh 的 `m_BindPose` **以及 `m_BoneNameHashes`**（确保与官方 Avatar TOS 哈希 100% 匹配，杜绝切场景 `fault addr 0x1` 闪退）。
4. **【防隐形第 4 铁律】区分 Mesh `m_LocalAABB` 与 SMR 本地 `m_AABB`**：  
   Mesh 的 `m_LocalAABB` 更新为新网格顶点真实包围盒（且加入硬断言 `center.y > 3.0` 防止躺平网格混入）；而 SMR 组件上的 `m_AABB` 是相对于 `Hips` 根骨骼的本地包围盒（中心接近 `0`），保留母体原值即可，切勿把世界高度填进 SMR `m_AABB` 引发视锥剔除闪烁。
5. **【防隐形第 5 铁律】禁用母体残留挂件 SMR（如手雷/弹链/浮空配件）**：  
   例如电影铁皮 Prefab 除 `_00`（人形）和 `_01`（载具）外，还带有 `grenade` 等独立配件 SMR。遍历所有 SMR 时，凡不属于人形主网格与载具主网格的附属 SMR，一律设 `m_Enabled = 0`，防止脚底或半空漂浮母体残留零件。
6. **【防隐形第 6 铁律】重置材质三通道 UV `m_Scale=(1,1), m_Offset=(0,0)` + 强制 `packer="lz4"`**：  
   母体原材质（如铁皮主材质与载具材质）的 `_base_tex`、`_normal_tex`、`_pbr_composite_tex` 往往带有 `(1.0, 0.5) / (0.0, 0.5)` 半幅裁剪偏移！使用新角色的 `2048×2048` 全幅图集时，必须将三张贴图槽的 `m_Scale` 全部重置为 `(1.0, 1.0)`、`m_Offset` 重置为 `(0.0, 0.0)`，将 SMR 的 `m_Materials` 精简为单一主材质槽 `[mat_pptr]`，最后强制调用 `env.file.save(packer="lz4")`！

### 4.8 全链路服务端注册、双端中文字典与客户端 NativeHook 接入
为了让新角色在脱机服务端与客户端全界面显示正统中文名、专属必杀技与角色传记，必须同步完成以下 5 处闭环：
1. **服务端花名册与模板存档** (`Server/gamedata.py`)：注册 `BASE_HEROES`、`_ART_BASE`、`_BOT_NAMES`，确保离线默认账号拥有该角色。
2. **双端角色中文名字典同步**（缺一不可！）：同时更新 `Server/bot_names_zh.json` **与仓库根目录 `bot_names_zh.json`**（供离线 Payload 导出脚本构建 `@logindata:zh`）。
3. **SP1~SP3 专属中文必杀技编译**：在 `assets/xlate/custom_special_attacks.json` 添加 `"<bot>"` 与 `"<bot>_gs"` 的三招名称与描述，并运行 `python tools/generate_special_attacks.py` 重新生成 `tools/nativehook/special_attacks_zh.h`。
4. **底层 NativeHook 头像路由与传记拦截** (`tools/nativehook/hook.c`)：在 `ART_BASE_MAP` 添加 `{ "<bot>_gs", "<bot>_gs" }`，并在 `hook_162` 中拦截角色名与 `BIO` 传记词条返回中文。
5. **战斗数值基准** (`tools/nativehook/bot_info.h`)：如为全新 `bot_id`，补充 `ENEMY_STATS` 并递增 `NUM_ENEMY_STATS`。

---

## 5. 常见故障排查与已结案死胡同 (Troubleshooting & Settled Dead Ends)

下表汇总了包含破坏者、艾丽塔、袭击三次完整实战后彻底结案的高频故障，排查时第一时间对照：

| 故障现象 | 根因定位 | 正确解法与避坑措施 |
| :--- | :--- | :--- |
| **进游戏人物完全空白/隐形（名字头像都在，但展厅和战斗空无一人）** | 1. `AssetBundle.m_Container` 未把母体路径（如 `ironhide_cin_rotf.prefab`）改成 `<new_bot>.prefab`；<br/>2. FBX 未开启 `isReadable: 1` 导致烘焙出 0 顶点空网格；<br/>3. 手机 `/sdcard/Android/media/com.kabam.bigrobot/tftf_offline_payload.bin` 残留旧热更包覆盖了 APK 内置数据 | 1. 合成脚本必须重写 `m_Container` 键名与根 Prefab `m_Name`；<br/>2. 强制断言 `vertexCount > 5000`；<br/>3. 真机验收前清理 SDCard 旧 `tftf_offline_payload.bin`。 |
| **站立时正常，但出拳或高踢腿时车轮/护甲片悬空飞出体外** | 1. 原模静态子件（如 `STAT_Wheel`）采用骨骼父子挂载，自身顶点组为空，合并网格后变成零权重或被兜底逻辑绑错骨骼；<br/>2. 肩轮绑在 `LeftArm` 而肩甲盖绑在 `LeftShoulderPad`，抬臂时角度差撕裂 | 合并前/后显式审计零权重子件；严格遵守**同壳同骨铁律**（肩轮与肩甲同归 `Left/RightShoulderPad`，小腿轮归 `Left/RightLeg`），并在 Unity 必测 `attackLight_04` 高踢腿！ |
| **手指死板扣死成铁块，或一绑 30 指骨就错位拉扯出尖刺** | 1. 误信“铁皮指骨不可用”而把手指全部焊死在手腕；<br/>2. 对齐了 30 指骨后，又对烘焙网格执行了 `location.z -= min_z` 接地平移，导致 30 个指节偏离 `m_BindPose` 达 19cm+！ | **铁律**：必须**先摆腿并将原模 Armature 整体接地，最后再将手腕与 30 指节 1:1 对齐至母体 `m_BindPose` 坐标**（误差 $\le 0.001\text{ mm}$）；UE3 双骨手指按连通壳体拆分为真三节指骨（见 9.4 节）。 |
| **贴图在游戏里错位半截、眼睛不亮而脸颊/胸口乱亮** | 母体材质残留了 `_base_tex` 或 `_pbr_composite_tex` 的半幅裁剪 `scale=(1, 0.5), offset=(0, 0.5)` | 采用全幅 `2048×2048` 图集时，必须将主材质与载具材质中 Diffuse、Normal、RAOE 三槽的 `m_Scale` 重置为 `(1, 1)`、`m_Offset` 重置为 `(0, 0)`。 |
| **从 Unity Hub 打开 `unity_build_project`，看到的还是上一个角色（如艾丽塔）** | Unity 默认加载上次关闭时的场景或 `EditorBuildSettings.scenes[0]` | 构建新角色验收场景时同步将其设为 `EditorBuildSettings.scenes[0]`，并提示用户在 Project 面板双击 `Assets/Scenes/<Bot>_Inspection.unity`（切换回已打开的 Unity 窗口即可自动热同步）。 |
| **Unity 无头渲染截图里人物保持 T-Pose / 动作没生效，或报工程已打开锁冲突** | 1. 将 Unity 5.6 的 `Avatar` 用 Unity 2020 `CreateAsset` 另存为 `.asset` 会丢失 Mecanim 肌肉表；Edit Mode 下 `Camera.Render()` 未同步刷新 GPU 蒙皮；<br/>2. 用户已打开 `unity_build_project` | 1. 直接从母体 AssetBundle 实时读取 `prefab.GetComponent<Animator>().avatar`，渲染前调用 `smr.BakeMesh(tempMesh, true)` 同步烘焙；<br/>2. 若 `Get-Process Unity` 非空，在独立沙盒 `scratch/unity_ab_packer`（记得复制 `Packages/manifest.json`）运行无头任务。 |
| **模型隐形 / 只有 16cm 蚊子大小** | FBX `useFileScale` 产生 `0.01x` 或 `100x` 缩放差异 | 在 C# 嫁接脚本中根据 `rawMesh.bounds.size` 自动判定 `scaleFix`（`<0.5 -> 100f`, `>100 -> 0.01f`）与 `zIsHeight`，统一输出至 `[0, 10.6m]` 标准高度。 |
| **进入战斗加载界面闪退 (`SIGTRAP` / `SIGSEGV 0x1`)** | 展厅与战斗双 Prefab 骨骼 PathID 混用，或未同步母体 `m_BoneNameHashes` | 严格物理隔离 Prefab 1 / Prefab 2 骨骼映射表，并将母体 `m_BindPose` 与 `m_BoneNameHashes` 成对拷入新网格。 |
| **生成的 AssetBundle 尺寸异常膨胀（1.35GB+ APK）** | `env.file.save()` 未传压缩参数，默认写出未压缩 Raw 包 | **铁律**：严禁无参调用 `save()`，必须显式传 `env.file.save(packer="lz4")`。 |
| **PowerShell 执行 Python 报 `ParameterBindingException` 或 `UnicodeEncodeError`** | PowerShell 误解析多行 `python -c "..."` 字符串，且默认 GBK 控制台打印中文/符号崩溃 | **铁律**：严禁 `python -c` 多行内联命令；所有 `.py` 脚本头部必须加上 `sys.stdout.reconfigure(encoding='utf-8')`。 |
| **母体对照角色在 Unity 场景中丢失/隐形（Hierarchy 有节点但画面空白、SMR 为 `None (Mesh)`）** | 1. 场景生成时直接挂载 AssetBundle 内存 Mesh，保存场景时 Unity 无法序列化外部包对象，关闭或重编译后 Mesh 丢失变全 0 GUID；<br/>2. 注册动作包漏掉了母体 Mesh 映射，导致运行时无法动态恢复；<br/>3. 相机旋转 180° 时被左上角 UI 遮挡 | 1. 构建脚本必须调用 `AssetDatabase.CreateAsset` 将母体 Mesh 转储为本地 `.asset` 磁盘物理资产；<br/>2. 动作包合成脚本必须把母体 Mesh 写入 `m_Container`；<br/>3. 控制器在 `Start()` 自动调用 `RestoreHostMeshes()`，并将相机 `camPivot.x` 左移 `-2.2f`（详见 5.1 节）。 |
| **点击播放动作不播放/人物定格/仅脚底位移滑冰（无四肢骨骼姿态动作）** | 1. 注册动作包未注入 `Avatar`，导致控制器加载出 `null` 并将 Animator 的合法 Avatar 暴力清空，Mecanim 骨骼映射瘫痪只剩 Root Motion；<br/>2. 动作包路径过滤大小写匹配失败，加载了 0 个 Clip；<br/>3. 启用了 `applyRootMotion` 导致角色位移失控 | 1. 动作包打包脚本必须强行注入母体 `Avatar` 到 `m_Container`；<br/>2. 控制器严禁对 `anim.avatar` 赋 `null`，缺失时优先继承 `animHost.avatar`；<br/>3. 强制 `applyRootMotion = false`，大小写不敏感检索并支持 16 基础 + 角色特技全包加载（详见 5.2 节）。 |
| **待机或默认姿势下双腿悬空像在空中蹲坐、膝盖向前弯曲、头部向一侧歪斜** | 外部模型 Armature 在 POSE 模式下残留旧动画/摆姿（如膝关节弯曲达 100°）；Blender 对齐脚本切入 POSE 模式只 pose 手指手臂却未重置全身，导致 `modifier_apply` 将扭曲姿态永久烘焙进网格顶点 | 1. 打开 `.blend` 后及切入 POSE 模式前，强制 `animation_data_clear()` 并遍历全部 PoseBone 重置为单位变换；<br/>2. 材质槽位与 FBX SubMesh 严格 1:1 对应（详见 5.3 节）。 |

### 5.1 故障专题一：母体参照角色丢失/隐形（Host Reference Bot Missing / None Mesh）根因机理与双重持久化解法

#### 1. 现象复现与危害
在 Unity 编辑器中打开 `<Bot>_Inspection.unity` 场景或运行 Play Mode 时，场景 Hierarchy 节点树中明明存在母体参照物体（例如 `Megatron_GS_Leader2015 (Host Reference)` 或 `Ironhide_Official_Reference`），Transform 坐标、骨骼层级均完好，但视口中**母体角色完全隐形/看不到**；
选中其渲染子节点（如 `cha_megatron_gs_leader2015_00`），在 Inspector 面板中查看其 `SkinnedMeshRenderer`，发现：
* `SkinnedMeshRenderer.sharedMesh` 变为 **`None (Mesh)`**（丢失引用，黄色叹号报错）；
* 材质槽（Materials）呈不可用状态或变黄报错；
* 或者在 Play 模式下，双机原本应并排站立，视口中却只有新角色孤零零站立在右侧，左侧原版空无一人，导致根本无法进行任何动作同步与比例比对。

#### 2. 三重根因深度机理剖析
1. **AssetBundle 外部内存资产的 Unity 场景序列化断裂（核心根因）**：
   * 在场景构建脚本（`Build<Bot>InspectionScene.cs`）执行时，母体 Prefab 与网格通常是通过 `AssetBundle.LoadFromFile(...)` 从外部 AssetBundle（如 `cha_megatron_gs_leader2015_00.assetbundle`）直接动态载入内存的。
   * 该 `Mesh` 对象在 Unity 内存中属于临时句柄，没有在当前 Unity Project 的 `AssetDatabase` 中注册合法的磁盘 Asset GUID。
   * 当构建脚本调用 `EditorSceneManager.SaveScene()` 保存场景文件时，Unity 的 YAML 场景序列化器**无法把外部 AssetBundle 内存中的顶点数据流序列化进 `.unity` 场景**，只能记录一个指向空资产的引用：`guid: 00000000000000000000000000000000, type: 0`。
   * 一旦构建脚本结束、AssetBundle 被垃圾回收，或者用户重新打开工程、或者任何 C# 脚本修改触发 Domain Reload（代码重新编译），AssetBundle 内存句柄瞬间销毁，场景里的 `sharedMesh` 立即断链，直接变为 `None (Mesh)`！
2. **注册动作包（`*_anims_registered.assetbundle`）遗漏母体 Mesh 映射**：
   * 以往编写 `register_<host>_anims.py` 时，开发者往往只关注并遍历了 `AnimationClip` 类型，将其 PathID 写入 `m_Container`，而把母体原始包里的 `Mesh` 对象完全丢弃！
   * 结果：即使预览控制器（`<Bot>PreviewController.cs`）写了运行时补救代码（如 `registeredBundle.LoadAsset<Mesh>("cha_<host>_00")`），由于包内根本没有注册该 Mesh 路径键名，`LoadAsset` 必然返回 `null`，导致运行时自动恢复机制形同虚设！
3. **相机轨道 180° 旋转时的 GUI 窗口遮挡（视觉盲区）**：
   * 验收场景的 GUI 控制面板固定在左上角 `Rect(16, 16, 360, 680)`。
   * 官方母体通常站在左侧（$X pprox 0$ 或 $-2.0\text{m}$），新角色站在右侧（$X pprox +3.8\text{m}$）。
   * 当相机 Orbit 控制器处于背面仰视或特定角度（如 `camYaw = 180°`）时，投影到屏幕上的 $X$ 坐标反转。如果相机注视点（`camPivot`）居中，原本位于画面中间靠左的母体模型，会被深色不透明度较高的 UI 窗口 100% 挡住，从视觉上表现为“母体蒸发”。

#### 3. 永久根除标准方案（双重冗余持久化规范）
为了彻底解决此问题，必须建立**“磁盘物理资产持久化 + 运行时 AssetBundle 容器双写兜底 + 视口黄金偏置”**的三重保险：

* **规范一：【Editor 构建落盘铁律】在场景生成时强制将母体 Mesh 写入本地 Asset**  
  在 `Build<Bot>InspectionScene.cs` 中，严禁直接把 AssetBundle 里的临时 Mesh 赋给 SMR 后保存场景！必须通过 `AssetDatabase.CreateAsset` 将其克隆并固化为本地磁盘资产：
  ```csharp
  // 必须深拷贝并写入 Assets/<Bot>/ 目录持久化
  string hostMeshPath = "Assets/" + botName + "/cha_" + hostName + "_00.asset";
  Mesh persistedMesh = AssetDatabase.LoadAssetAtPath<Mesh>(hostMeshPath);
  if (persistedMesh == null) {
      persistedMesh = Object.Instantiate(sourceMesh);
      persistedMesh.name = sourceMesh.name;
      AssetDatabase.CreateAsset(persistedMesh, hostMeshPath);
      AssetDatabase.SaveAssets();
  }
  hostSmr.sharedMesh = persistedMesh;
  ```
  通过此步，Unity 场景文件将记录本地资产的合法 Project GUID，即使关闭重启 Unity，母体网格也永远存在。

* **规范二：【Python 动作包双注册铁律】`register_anims.py` 必须显式注册 Mesh 与 Avatar**  
  在 Python 打包脚本中，必须提取母体 AssetBundle 中的 `Mesh` 和 `Avatar` 对象，并将其 PathID 注入注册动作包的 `m_Container` 中：
  ```python
  # 必须同步提取 Mesh 和 Avatar 并注册到 m_Container
  for obj in donor_bundle.objects:
      if obj.type.name == "Mesh" and donor_name in obj.read().name.lower():
          mesh_name = obj.read().name
          container_entries.append((f"assets/{donor_name}/{mesh_name.lower()}.asset", obj.path_id))
          container_entries.append((mesh_name, obj.path_id))
      elif obj.type.name == "Avatar":
          avatar_name = obj.read().name
          container_entries.append((f"assets/{donor_name}/{avatar_name.lower()}.asset", obj.path_id))
          container_entries.append((avatar_name, obj.path_id))
  ```

* **规范三：【Controller 运行时自愈兜底】在 `Start()` 中执行 `RestoreHostMeshes()`**  
  在 `<Bot>PreviewController.cs` 中，加入网格健康检查与自愈恢复方法：
  ```csharp
  private void RestoreHostMeshes() {
      if (animHost == null || m_RegisteredBundle == null) return;
      var smrs = animHost.GetComponentsInChildren<SkinnedMeshRenderer>(true);
      foreach (var smr in smrs) {
          if (smr.sharedMesh == null) {
              // 优先从注册动作包中按名称查找恢复
              Mesh m = m_RegisteredBundle.LoadAsset<Mesh>("cha_" + hostName + "_00");
              if (m != null) {
                  smr.sharedMesh = m;
                  Debug.Log("[Preview] Successfully restored missing host mesh: " + m.name);
              }
          }
      }
  }
  ```

* **规范四：【视口黄金偏置】注视点向左平移 `camPivot.x = -2.2f`**  
  预览控制器初始相机注视点严禁设为 `(0, 5.0, 0)`！必须设为 `Vector3(-2.2f, 5.0f, 0.0f)`，同时拉大相机距离 `camDist = 17.5f`。这保证母体与新角色双机居中显示在屏幕右侧（$X \ge 380\text{px}$）的无遮挡安全区内，无论相机如何旋转都绝不被 UI 覆盖。

---

### 5.2 故障专题二：点击播放动作不播放/人物定格/仅位移滑步（Animations Frozen or Skating Without Articulation）根因机理与 Mecanim Avatar 闭环规范

#### 1. 现象复现与危害
在 Unity 验收场景点击 Play 运行，或者在 GUI 列表中点击任意动作按钮（如轻击、刺拳、待机、必杀等）时：
* **现象 A（人物僵死定格）**：双机停留在初始绑定站姿（T-Pose 或 A-Pose），无论怎么点击动作切换、拖动播放进度条，关节没有任何位移或旋转；或者界面控制台直接显示：`已加载 0 个官方动作片段 | 双机绑定已就绪`，列表全空无法交互。
* **现象 B（仅位移滑步/太空步）**：点击移动或前冲攻击动作后，角色整体像冰壶一样在地面平移滑行（只有 GameObject Transform 位移），但四肢、手脚、躯干关节完全僵硬锁死，没有任何肢体动画！

#### 2. 三重根因深度机理剖析
1. **Avatar 缺失或被空对象覆写（Mecanim 肌肉骨骼映射树瘫痪，核心根因）**：
   * TFTF 的通用格斗动作（如 `brawler_normal_idle`、`jab` 等）是 Unity Generic / Humanoid 架构的 Mecanim 动画曲线。
   * 在底层使用 Unity `Playables API`（`PlayableGraph` + `AnimationPlayableOutput` + `AnimationClipPlayable`）驱动角色时，`Animator` 组件必须持有一个与模型骨骼层级完全匹配的有效 `Avatar`！
   * **灾难级典型代码**：
     ```csharp
     Avatar regAvatar = m_RegisteredBundle.LoadAsset<Avatar>("cha_megatron_gs_leader2015_00Avatar");
     animCandidate.avatar = regAvatar; // 若 regAvatar 为 null，直接摧毁了原本合法的 Avatar！
     animHost.avatar = regAvatar;
     ```
     如果打包注册动作包时没有将 `Avatar` 写入 `m_Container`，`LoadAsset<Avatar>` 会返回 `null`。
     上述赋值语句就会把场景 Prefab 上原本完好的母体 Avatar **强行暴力清空为 `null`**！
   * **后果**：一旦 `anim.avatar == null`，Unity 的 `AnimationClipPlayable` 根本不知道曲线通道对应层级树中的哪个骨骼，骨骼旋转矩阵全部停止求值；而动画剪辑自带的根运动（Root Transform Position）曲线却依然会加到根物体上，从而造成“四肢如同铁板僵死、整个人在地板上漂移滑冰”的灾难现象！
2. **动作包路径检索与大小写敏感过滤陷阱（导致加载 0 个 Clip）**：
   * 在 UnityFS AssetBundle 的 `m_Container` 中，文件路径字符串通常区分大小写或被统一格式化为小写（如 `assets/anims/brawler_normal_idle.anim`）。
   * 若控制器使用严格的前缀过滤（如 `path.StartsWith("cha_megatron_gs_leader2015_00/")`）且未做 `.ToLowerInvariant()` 泛化匹配，会导致所有动画剪辑全部被过滤丢弃。
   * 控制器在 `Awake()` 结束后 `m_Clips.Count == 0`，由于列表中根本没有加载出任何动作，点击播放自然毫无反应。
3. **根骨骼位移累积（Root Motion Drift）与 PlayableGraph 状态未就绪**：
   * 若未显式设置 `anim.applyRootMotion = false`，攻击动作自带的向前位移会在循环播放中不断累加，导致角色几秒钟后彻底冲出镜头视野；
   * 若使用手动求值模式（`DirectorUpdateMode.Manual`），但在切换动作后未显式调用 `m_ClipPlayable.SetTime(0)` 与 `m_Graph.Evaluate()`，图形管道处于未刷新状态，人物停留在旧帧或默认 T-Pose。

#### 3. 永久根除标准方案（Mecanim Avatar 闭环规范）
为了保证任何第三方新角色在 Unity 验收台都能一键平滑播放全部官方动作，必须遵守以下四道铁律：

* **规范一：【Avatar 防覆写守卫铁律】控制器严禁给 `anim.avatar` 赋 `null`**  
  在 `<Bot>PreviewController.cs` 中，加载 Avatar 必须实施严格的防空守卫，若从包中读取失败，必须自动退化继承现有母体的合法 Avatar：
  ```csharp
  // 必须实施非空守卫，绝对禁止把合法 Avatar 覆写为 null！
  Avatar loadedAvatar = m_RegisteredBundle.LoadAsset<Avatar>(avatarName);
  if (loadedAvatar != null) {
      if (animCandidate.avatar == null) animCandidate.avatar = loadedAvatar;
      if (animHost.avatar == null) animHost.avatar = loadedAvatar;
      Debug.Log("[Preview] Successfully bound registered Avatar: " + loadedAvatar.name);
  } else {
      // 降级回退：母体 Prefab 自身通常带有官方合法 Avatar，新角色直接继承母体 Avatar！
      if (animHost != null && animHost.avatar != null && animCandidate.avatar == null) {
          animCandidate.avatar = animHost.avatar;
          Debug.LogWarning("[Preview] Registered Avatar null, Candidate inherited animHost.avatar: " + animHost.avatar.name);
      }
  }
  ```

* **规范二：【全动作跨包双通道聚合】16 基础格斗 + 角色专属特技全覆盖**  
  动作包必须同时涵盖 `character_anim_procedural.assetbundle` 中的 16 个核心格斗动作（`idle`、`light_1~4`、`medium_1~2`、`heavy`、`knockdown` 等）以及角色专属特技（`special_01~03`、`transformed` 载具动作）：
  * 在 Python 打包脚本中，把 16 个通用动作与母体动作全部注入 `toolchain/<donor>_anims_registered.assetbundle`；
  * 在控制器中，加载动画剪辑时使用小写泛匹配，确保至少加载出 **40+** 个官方动作：
    ```csharp
    string[] assetNames = m_RegisteredBundle.GetAllAssetNames();
    foreach (var name in assetNames) {
        if (name.EndsWith(".anim", System.StringComparison.OrdinalIgnoreCase)) {
            AnimationClip clip = m_RegisteredBundle.LoadAsset<AnimationClip>(name);
            if (clip != null && !m_Clips.Contains(clip)) {
                m_Clips.Add(clip);
            }
        }
    }
    ```

* **规范三：【Root Motion 强制锁死与 Playable 原地评估】**  
  为了在验收台上精确比对母体与新角色的关节摆幅与骨骼蒙皮，必须锁死根位移，让双机严格在原地展示动作：
  ```csharp
  animCandidate.applyRootMotion = false;
  animHost.applyRootMotion = false;
  
  // 切换动作时标准安全刷新流：
  m_ClipPlayableCandidate.SetTime(0.0);
  m_ClipPlayableCandidate.SetApplyFootIK(false);
  m_ClipPlayableHost.SetTime(0.0);
  m_ClipPlayableHost.SetApplyFootIK(false);
  
  m_Graph.Evaluate(); // 强制立即求值刷新骨骼姿态
  ```

* **规范四：【启动自检与断言日志】**  
  预览控制器在 `Start()` 结尾必须执行状态健康断言，并在屏幕左下角或 Console 输出诊断信息：
  ```csharp
  Debug.Assert(m_Clips.Count > 0, "[Preview] 严重错误：未加载到任何动作片段！请检查 Registered AssetBundle！");
  Debug.Assert(animCandidate.avatar != null, "[Preview] 严重错误：Candidate Animator 缺少 Avatar，骨骼将无法正常驱动！");
  Debug.Assert(animHost.avatar != null, "[Preview] 严重错误：Host Animator 缺少 Avatar，母体骨骼将无法正常驱动！");
  ```

### 5.3 故障专题三：骨骼残留姿态烘焙导致体态畸变（膝盖向前弯曲悬空、头颈歪斜、双脚离地）与多材质槽位反转

#### 1. 现象复现与危害
在 Unity 验收场景中：
* 官方母体（如 Megatron G1）在待机（`Preflight Idle`、`Combat Stance Idle`）甚至默认姿态下平稳站立在地面上，双腿垂直笔直，足底紧贴 $Y = 0$ 地面，头部水平向前；
* 但嫁接绑定的新角色（如闪电 Blitzwing）却**双腿悬空约 1.0~1.5 米，膝盖向前大角度弯曲（像在半空中坐着或深蹲），脚掌离地漂浮在半空中**，且头部向右侧或上方歪斜扭曲；
* 同时新角色全身材质贴图错乱（例如胸口和头部全变成了纯紫色，原本的黄色头盔与红光镜完全消失，而手部却显示出身体的贴图特征）。

#### 2. 两大深层根因机理剖析
1. **外部模型姿态残留烘焙陷阱（Armature Residual Pose Baking Trap，核心物理根因）**：
   * 许多外部主机/PC 提取的 3D 模型文件（如《变形金刚：毁灭》Devastation 提取出的 `.blend`）在保存时，骨架的 PoseBones 往往记录了战斗准备或飞行冲刺的**非零旋转与位移变换**（例如闪电原模在 Pose 模式下，左膝关节 `bip_knee_L` 带有高达 $100^\circ$ 的向前弯曲，骨盆 `bip_pelvis` 带有倾斜，头部 `bip_head` 带有侧偏）。
   * 在 Blender 自动化处理脚本中，开发者通常在读取文件后调用了 `arm.data.pose_position = 'REST'`。**但注意：`pose_position = 'REST'` 仅仅是在视图上临时冻结为 Rest 姿态，根本没有清除存储在 `arm.pose.bones` 上的局部变换数值！**
   * 当脚本后续执行 `arm.data.pose_position = 'POSE'` 并使用 `pose_segment_world` 去将手臂与 30 根手指对齐到母壳 BindPose 时，**所有未被对齐代码显式覆盖的骨骼（骨盆、大腿、膝盖、脚踝、脚趾、脊椎、颈部、头部）瞬间原形毕露，自动恢复到原文件中那套扭曲的旧姿态！**
   * 紧接着脚本执行了 `bpy.ops.object.modifier_apply(modifier="Armature")`：**Armature 修改器直接将那套扭曲旧姿态（膝盖折叠 100°、双脚悬空 1.485 米、头部歪斜）永久不可逆地烘焙进了网格的每个顶点坐标中！**
   * 进入 Unity 后，即便挂载在完全直立的母体骨架上，网格顶点本身的基准坐标就是悬空和弯腿的，因而在待机与任何动作下都呈现空中蹲坐与歪头的畸形体态！
2. **Blender 材质槽位顺序与 Unity SMR SubMesh 索引映射倒置陷阱**：
   * 在 Blender 中，闪电网格的 3 个材质槽位（Material Slots）严格顺序为：
     * `Slot [0]: Body`（胸腔、头部黄色头盔、面部红光镜、后背机翼与双炮，占 7224 面）；
     * `Slot [1]: Legs`（大腿与紫色坦克履带胫甲战靴，占 4508 面）；
     * `Slot [2]: Hands`（手腕与手指，占 2332 面）。
   * Blender 导出 FBX 时，SubMesh 的索引与材质槽位严格 1:1 对应（Submesh 0 = Body, Submesh 1 = Legs, Submesh 2 = Hands）。
   * 但早期 Unity 脚本中凭主观臆测写成了 `new Material[] { matHands, matLegs, matBody }`，直接将 Submesh 0（身体与头颅）分配给了纯紫色的手部材质 `matHands`，而把 Submesh 2（手部）分配给了 `matBody`，导致角色头脸全部“变紫”失去黄色头盔和红色眼镜！

#### 3. 永久根除标准方案（双零重置与槽位对齐铁律）

* **铁律一：【全骨骼姿态双重清零】载入与切入 POSE 模式必须强制归零**  
  在 Blender 批处理脚本（如 `build_aligned_<bot>.py`）中，必须在**载入模型后立即清除动画并重置所有 PoseBone**，且在**切入 POSE 模式后、开始对齐手臂前再次强制重置所有 PoseBone**：
  ```python
  # 1. 载入模型后立即清空动画数据并归零全部 PoseBone
  arm_obj.animation_data_clear()
  mesh_obj.animation_data_clear()
  for pb in arm_obj.pose.bones:
      pb.location = (0, 0, 0)
      pb.rotation_quaternion = (1, 0, 0, 0)
      pb.rotation_euler = (0, 0, 0)
      pb.scale = (1, 1, 1)

  # ... 进行 edit_bones 的接地与缩放 ...

  # 2. 切入 POSE 模式后，再次确认非手臂/手指骨骼处于纯净的单位矩阵 Rest 姿态
  bpy.ops.object.mode_set(mode='OBJECT')
  arm_obj.data.pose_position = 'POSE'
  for pb in arm_obj.pose.bones:
      pb.location = (0, 0, 0)
      pb.rotation_quaternion = (1, 0, 0, 0)
      pb.rotation_euler = (0, 0, 0)
      pb.scale = (1, 1, 1)
  bpy.context.view_layer.update()

  # 3. 仅对齐手臂与 30 根手指到母体 BindPose，腿部/身体/头部保持 100% 垂直站立与足底 Z=0.000 接地
  ```
  实施后实测数据：导出的 FBX 网格包围盒最低点精确为 $Z = 0.0000$ 米，双足对称平稳接地，头部水平中心 $X = 0.0002$ 米，彻底告别悬空与歪头！

* **铁律二：【材质槽位三角面数对照与真理验证】**  
  严禁盲猜材质数组顺序！Unity ModelImporter 在导入多材质 FBX 时，SubMesh 顺序受材质索引与内部构建规则影响。**最精准的对齐方法是直接核对 Unity Mesh 各 SubMesh 的三角面数与 AABB 高度**：
  * 在 Unity 中核对 `cha_blitzwing_gs_00.asset`：
    * `SubMesh 0`: `indexCount = 6996`（$6996 / 3 = 2332$ 三角面，AABB $Y \in [3.8, 5.6\text{m}]$）$\to$ **`matHands` (双手与手指)**；
    * `SubMesh 1`: `indexCount = 13524`（$13524 / 3 = 4508$ 三角面，AABB $Y \in [1.5, 9.5\text{m}]$）$\to$ **`matLegs` (双腿与履带战靴)**；
    * `SubMesh 2`: `indexCount = 21672`（$21672 / 3 = 7224$ 三角面，AABB $Y \in [5.0, 13.1\text{m}]$）$\to$ **`matBody` (胸甲、黄头盔、红光镜、后背机翼)**。
  * 因此在 Unity 脚本中必须精确赋给：
    ```csharp
    // Submesh 0 = Hands (2332面), Submesh 1 = Legs (4508面), Submesh 2 = Body (7224面)
    smr.sharedMaterials = new Material[] { matHands, matLegs, matBody };
    ```

---

## 6. 十步标准作业流水线模板 (10-Step Foolproof SOP)

后续任何 AI 模型（如 Gemini 3.8 初筛构建）在移植新第三方角色（如战车队吵闹 Brawl、诈骗 Swindle、旋风 Vortex、爆炸 Blast Off、声波、震荡波等）时，**必须严格按以下 10 步顺序执行，严禁跳过第 2、5、6、7 步视觉与人工门禁**：

```bash
# 步骤 1：从源 FBX/合集包剥离目标角色（人形 + 武器 + 载具）并自动重连贴图
& "E:\Agent\TFTF-blender\toolchain\blender\blender.exe" -b -P tools/<bot>/extract_<bot>.py
# -> 【门禁 1】读取渲染出的提取总览 PNG，确认人形/武器/载具完整、0 丢贴图！

# 步骤 2：构建 2048x2048 零出血 PBR 图集（Diffuse Alpha=255 + OpenGL 法线/NM.B + RAOE 眼睛/能量纹遮罩）
python tools/<bot>/build_<bot>_texture_atlases.py

# 步骤 3：提取母体权威骨骼 BindPose 真值（含全部 30 根手指关节矩阵）
python tools/<bot>/extract_host_authoritative_bindposes.py

# 步骤 4：Blender 姿态对齐（先摆腿接地 -> 拆双壳三节指骨 -> 1:1 对齐 30 指节 -> 刚体挂载外臂武器 -> 审计车轮零权重）
& "E:\Agent\TFTF-blender\toolchain\blender\blender.exe" -b -P tools/<bot>/build_aligned_<bot>.py
& "E:\Agent\TFTF-blender\toolchain\blender\blender.exe" -b -P tools/<bot>/build_aligned_<bot>_vh.py
# -> 【门禁 2】读取 Blender 站姿对比图与手部微距图，确认指节误差 <= 0.005mm、足底 Z=0、车轮归属正确！

# 步骤 5：在 Unity 构建权威并排验收场景（含 <Bot>PreviewController + <Bot>FingerTester + <Bot>HandFixer）并烘焙渲染 9 组动作图
# （注意：先跑 Get-Process Unity，若用户已打开主工程，则在独立沙盒 unity_ab_packer 执行无头渲染验证！）

# =====================================================================
# 步骤 6：【强制人工验收门禁 (Human-in-the-Loop Gate) —— 严禁擅自越过！】
#   1) Agent 逐张检查 9 张同步动作图（尤其高踢腿车轮、刺拳握拳、SP1 开炮、载具水平朝向、30 指节松弛度）；
#   2) 生成验收报告交付人类用户在 Unity (<Bot>_Inspection.unity) 中实地检阅；
#   3) 只有收到用户明确指令“验收通过，可以输出打包”后，才允许进入步骤 7！
# =====================================================================

# 步骤 7：编译 Android 原生网格包 (<bot>_mesh.assetbundle)
# （通过菜单项点击，或在同步了 Packages/manifest.json 的独立沙盒工程中无头编译）

# 步骤 8：执行防隐形六铁律合成最终资产包 (assets_redeco/<bot>_gs.assetbundle, packer="lz4")
python tools/<bot>/generate_<bot>_bundle.py

# 步骤 9：全链路中文汉化与头像同步（gamedata.py + 双 bot_names_zh.json + custom_special_attacks.json + hook.c + 8 张占位头像）
python tools/generate_special_attacks.py

# 步骤 10：构建签名离线 APK 并运行 4 项完整性自动门禁（严禁未经用户指令擅自 ADB 安装或 git push！）
python build_apk.py
```

---

## 7. 架构复盘与真机渲染失真根因分析及演进路线 (Architecture Retrospective & Runtime Distortion Root Cause)

在连续经历 **Demolishor（破坏者）** 与 **Elita One（艾丽塔）** 两个不同模具（Ironhide / Arcee）的实机测试后，真机均暴露出了严重的渲染与形态缺陷：
1. **站姿与体态畸变**：如艾丽塔在游戏展厅与战斗中呈现“双肩极度后翻、双膝向内并拢扭曲、重心严重后倾”，与母体 Arcee 的自然直立垂手站姿大相径庭；
2. **材质透明与镂空破碎**：如艾丽塔面部、躯干大面积缺失，呈现“碎面漂浮、玻璃透明”的灾难性效果；
3. **战斗部件隐形消失**：在战斗对抗和胜利结算特写中，多个肢体部位直接丢失。

这证明了：**“在 Blender 视口中对齐动作一致，绝不等于打包成 AssetBundle 后游戏引擎能够正确读取和渲染。”**

### 7.1 核心失真机理与盲区复盘

#### 1. Blender 视口欺骗性与 Unity Bindpose 逆绑定矩阵冲突
在 Blender 中通过导入的动作对齐，仅证明网格在 **Blender 内部生成的自洽骨架** 下运动平滑。但在 Unity 引擎底层，蒙皮网格顶点位置由下式决定：
$$\text{Vertex}_{\text{world}} = \sum w_i \cdot M_{\text{bone}, i}(t) \cdot B^{-1}_i \cdot \text{Vertex}_{\text{mesh}}$$
* **根因**：Unity Mesh 内部储存了每个骨骼的逆绑定矩阵 $B^{-1}_i$（`m_Bindpose`）。当 FBX 从 Blender 导出时，Blender 根据其自身的坐标系（Z-Up 转 Y-Up、骨骼 Roll 轴）重新烘焙了 $B^{-1}$。
* **致命冲突**：游戏内的母体 Prefab 拥有 Kabam 官方在 3ds Max/Maya 烘焙的原始骨骼 Transform 层级 $M_{\text{bone}, i}(0)$。当这个新 Mesh 被强行嫁接到原版 Prefab 骨骼上时，$M_{\text{bone}, i}(0) \cdot B^{-1}_i \neq I$（初始状态不为单位矩阵），从而在每个关节上引入了恒定的旋转偏差 $\Delta R$。脊椎与骨盆微小的偏差向上传导导致肩膀后翻，向下传导导致膝盖内旋与重心后仰。

#### 2. 着色器背面剔除（Backface Culling）与法线/顶点绕序反转
* **根因**：Blender 实体着色视口默认通常为双面渲染。而 TFTF 手机端着色器（`Kabam/Character/...`）底层强制开启硬件背面剔除（`Cull Back`）。
* **致命冲突**：第三方游戏（如《Galactic Trials》）提取的模型在镜像复制（如右肩镜像到左肩）、网格分离重组时，部分三角形的面法线或顶点绕序（Winding Order）发生反转。进游戏后，正对相机的面被当作背面丢弃，直接导致机体呈碎片化镂空。

#### 3. 材质混合模式（Mode）与 Alpha 通道语义污染
* **根因**：Unity Standard 材质模式有 4 种：`0 = Opaque`, `1 = Cutout`, `2 = Fade`, `3 = Transparent`。
* **致命冲突**：
  - 检查导出的资产包发现，部分材质的 `_Mode` 被自动识别或设为了透明/混合模式；
  - TFTF 官方角色机体几乎全为严格的 **Opaque（不透明）**。其 Diffuse 贴图的 Alpha 通道在官方 Shader 中通常承载高光强度、金属遮罩或自发光掩模，绝不能承载镂空透明度。当第三方贴图自带了 Alpha 透明通道时，Shader 会将低 Alpha 像素当作完全透明剔除，导致整块身体“隐形”。

---

### 7.2 下一步演进技术路线（Roadmap）

为彻底根除上述结构性盲区，后续管线必须从“Blender 闭门造车”切换为“以 Unity 真机环境为权威基准”：

```
[第三方模型 FBX]
       │
       ▼
【第 1 步：拓扑与法线规范化】
  ├─ 统一法线外向（Recalculate Outside）
  ├─ 消除双面穿插与多材质碎片
  └─ 漫反射贴图 Alpha 通道强制全白 (1.0 Opaque)
       │
       ▼
【第 2 步：Unity 原生骨架严格对齐与 Bindpose 标定】
  ├─ 严禁在 Blender 中篡改骨骼 Roll 角
  ├─ 直接读取游戏 Prefab 导出的骨架层级作为唯一绝对空间
  └─ 在 Unity 中挂载官方母体动画 Clip (idle / combat) 进行真机视口实时播放校验
       │
       ▼
【第 3 步：真机渲染材质沙盒校验】
  ├─ 材质强制锁定为 Opaque (_Mode=0, _ZWrite=1)
  ├─ 标准 RAOE 贴图通道烘焙与 Shader 匹配
  └─ 视口验收通过后，再行触发 AssetBundle 构建与逆向注入
```

1. **废除单纯依赖 Blender 对齐动作的验收标准**：必须在 Unity 编辑器中挂载 Arcee 的原生动画进行动态形变与法线剔除验证；
2. **材质与贴图强制 Opaque 清洗**：所有身体 Diffuse 贴图必须清洗 Alpha 通道，材质参数必须锁死为单面不透明；
3. **骨骼 Bindpose 逆矩阵精准拟合**：确保导出的 Mesh Bindpose 与 Prefab 骨骼的 Local Transform 完全一致。

---

## 8. 高难实战攻坚专题：全 30 根手指灵活卷曲、3D 独立发光眼与载具 180° 朝向逆转深度避坑指南
### Advanced Practice: 30 Articulated Fingers, True 3D Eye Glow, and 180° Vehicle Orientation Correction

> **开发背景**：  
> 本专题凝结了艾丽塔（Elita One 移植到 Arcee 母体）攻坚近半个月、历经数千次排查与真机验证的**顶级硬核工程经验**。  
> 区别于破坏者（Demolishor）的“手指折叠（全部绑在手掌）”硬表面处理，对于女性、高敏捷或刺客型机器人（如阿尔茜、艾丽塔、风刃），角色的战斗动画极度依赖细腻的手指动作（持枪、拔剑、结印、胜利特写挑衅等）。如果简单粗暴折叠进手掌，手部将变成僵硬的铁块；但若直接蒙皮，极易引发手部严重炸裂、手指扭曲脱节、倒卷进手掌等灾难性问题。  
> 此外，模型眼睛发光错位与载具 180° 倒退也是第三方模型移植的典型高频暗坑。以下为彻底结案的根因剖析与标准工业化解决方案。

---

### 8.1 第一攻坚难题：30 根手指灵活卷曲与 1:1 关节轴向精准对齐

#### 1. 历史弯路与核心失真机理
* **Maya Euler 曲线与局部旋转轴（Local Curl Axis）强制约束**：  
  TFTF 官方动画全部由 Maya 烘焙，手指骨骼在弯曲时，只沿着特定的局部旋转轴（如阿尔茜手指主要沿局部 X/Z 轴）做单一维度的旋转。第三方模型（如《Galactic Trials》）的手部骨架轴向与 rest pose 与母体必然存在差异。
* **致命陷阱：逆绑定矩阵 $B_i^{-1}$ 与顶点初始空间脱节**：  
  根据 GPU LBS 公式：$\mathbf{v}_{\text{world}} = \sum w_i (\mathbf{M}_i^{\text{anim}} \mathbf{B}_i) \mathbf{v}_{\text{mesh}}$。  
  如果第三方网格顶点围绕的关节轴心（Pivot）与阿尔茜官方逆绑定矩阵 $B_i^{-1}$ 对应的世界坐标存在数毫米偏差，动画施加旋转时，顶点就会以错误的轴心发生旋转，导致**手指与手掌骨肉分离（拉开几十厘米悬空断裂）或向后反折穿透**。
* **拇指鞍状关节（Thumb Saddle Joint）的空间孤立**：  
  阿尔茜的拇指关节根部深入在手腕内侧，且指骨较长。第三方模型的拇指通常较平展短小。如果未建立平滑的鞍状过渡桥接，拇指在做蜷缩时，虎口处会出现严重的空洞与拉丝撕裂。

#### 2. 标准自动化解决方案：`build_and_export_prepared_fbx.py`
为彻底解决此问题，我们确立了**“微米级骨骼姿态逐段对齐 + 100% 官方 BindPose 强行注入”**的绝对法则：

```mermaid
flowchart TD
    A["官方母体真值提取<br/>arcee_bindposes.json"] -->|求逆 u = M_bp^-1.translation| B["阿尔茜 63 根骨骼世界坐标真值<br/>(含左右手各 15 根手指关节)"]
    C["第三方模型 FBX<br/>(SK_CH_11 骨架 + 52k 网格)"] --> D["Blender 自动化脚本<br/>build_and_export_prepared_fbx.py"]
    B --> D
    D --> E["1. 断开手指 Edit Bones 父子连结<br/>(解耦头部强制牵引约束)"]
    E --> F["2. Pose Segment 逐级旋转平移标定<br/>(对齐精度 <= 0.0007 mm)"]
    F --> G["3. 拇指鞍状过渡桥接权重分配<br/>(LeftHand / RightHand 虎口平滑)"]
    G --> H["4. 导出 prepared.fbx<br/>(强制开启 isReadable: 1)"]
    H --> I["Unity 实时动态检验<br/>ElitaFingerTester.cs (30 指全 Curl)"]
    I -->|验证通过 Delta=0.0mm| J["逆向注入 AssetBundle<br/>100% 采用阿尔茜官方 BindPose 与 Transform"]
```

* **断开 Edit Bones 连结（Disconnect Edit Bones）**：  
  在 Blender 编辑模式下，必须断开手指骨骼的 `use_connect` 属性。否则修改父级关节位置时会强制拉扯子级 Head，导致各指骨无法独立精准贴合阿尔茜对应的空间关节球心。
* **Pose Segment 逐级向量对齐**：  
  按关节链层级（`Thumb1 -> 2 -> 3`，`Index1 -> 2 -> 3` 等）逐级计算单位旋转四元数与位移向量，将第三方手骨姿态逐节调整至母体关节位置。实测 30 根手指与母体关节中心距离误差全部收敛在 **$\le 0.0007\text{ mm}$**。
* **网格资产读写权限铁律（`isReadable: 1`）**：  
  在 Unity 的 `Assets/ElitaOne/elita_one_prepared.fbx.meta` 中，必须确保 `isReadable: 1`。若为 `0`，Unity C# 脚本调用 `sourceMesh.vertices` 会直接返回长度为 0 的空数组，导致一键烘焙网格资产时角色瞬间消失隐形！
* **Unity 专用动态交互测试器（`ElitaFingerTester.cs`）**：  
  在 Unity 视口中提供图形化滑条，测试拇指、食指、中指、无名指、小指的单根及整体卷曲，并运行 Auto Wiggle 自动摆动程序。控制台输出全绿诊断日志：
  ```text
  [OK] Bone [56] 'RightHandRing1': Delta=0.0mm (Perfect match)
  [OK] Bone [57] 'RightHandPinky2': Delta=0.0mm (Perfect match)
  [Diagnose Done] Finger bone mismatches (>5cm): 0 ===
  [✓ 完美重构完成] 艾丽塔 30 根手指数学级关节枢轴与网格 1:1 对齐!
  ```

---

### 8.2 第二攻坚难题：眼睛点亮位置与发光遮罩（独立 3D 眼球镜片与 RAOE 通道图集错位）

#### 1. 现象与误区分析
* **现象**：角色眼睛始终处于暗黑状态，而额头正上方、领口乃至胸前却亮起了巨大的白色/青色光斑，宛如“贴错膏药”。
* **两大致命认知误区**：
  1. **误区一：把眼睛当成了面部皮肤贴图**：早期排查者误以为眼睛是画在脸部银灰色皮肤上的二维色块，于是尝试在 `elita_main_diffuse.png` 与 `elita_main_raoe.png` 的面部区域手绘涂抹白色亮斑。然而深入检查 3D 拓扑发现：**艾丽塔的眼睛根本不是贴图，而是眼眶内部两片独立的 3D 眼球镜片多边形（Dedicated 3D Eye Polygons）**！其 UV 坐标严格位于 $U \in [0.118, 0.124], V \in [0.568, 0.575]$（对应原版发光图 `MI_CH11_00_glow.tga.png` 中间的冰青色眼片）；而贴图左上角（$V \in [0.91, 1.0]$）是镂空的银灰色面孔皮肤。手绘涂抹只会破坏原本干净的脸部材质。
  2. **误区二：无视 Kabam PBR 材质中 `_pbr_composite_tex` 的半幅 UV 偏移（核心罪魁祸首！）**：  
     TFTF 原版阿尔茜的身体主材质 `Mat(-737396187749761411)` 中：
     * `_base_tex`（漫反射）的采样参数为：`scale=(1.0, 1.0), offset=(0.0, 0.0)`（整张采样）；
     * 但其 `_pbr_composite_tex`（RAOE 粗糙度/发光复合图）的采样参数为：**`scale=(1.0, 0.5), offset=(0.0, 0.5)`**！  
     
     这意味着着色器在采样发光遮罩时，纵向坐标计算公式为：
     $$V_{\text{raoe}} = 0.5 \times V_{\text{mesh}} + 0.5$$
     它只采样贴图的**上半幅**！之前脚本传入的是全幅的 `1024x1024` RAOE，导致整张发光贴图在纵向上被**强制压缩了一半并向上平移了 50%**。原本位于额头金冠的发光遮罩被生生推到了脸颊和下巴上，而真正的 3D 眼睛位置采样到了 `B = 0` 的漆黑死区！

#### 2. 标准解决方案：零碰撞三材质复合图集架构 (`build_clean_elita_textures.py`)
为了彻底解决人形 Submesh 0（头胸）、Submesh 1（腿部轮毂）以及载具多套贴图的冲突，设计了规范的复合图集方案：

```mermaid
flowchart TD
    subgraph RAOE_Atlas ["main_tform_misc_RAOE (1024 x 2048)"]
        R0["上半幅 (1024 x 1024)<br/>CH11_00 RAOE<br/>(Submesh 0: 3D眼睛打满 B=255, 额头金冠)"]
        R1["左下幅 (512 x 1024)<br/>CH11_01 RAOE<br/>(Submesh 1: 腿部与轮毂发光)"]
        R2["右下幅 (512 x 1024)<br/>[VH00 | VH01] RAOE<br/>(载具车灯与尾灯发光)"]
    end

    subgraph Diffuse_Atlas ["tform_misc_A (2048 x 2048)"]
        D0["上半幅 (2048 x 1024)<br/>载具横向图集 [VH11_00 | VH11_01]"]
        D1["下半幅 (2048 x 1024)<br/>人形 Submesh 1 贴图 CH11_01"]
    end

    M0["人形 Submesh 0 材质 (-737396187749761411)<br/>base_tex: (1.0, 1.0) / (0.0, 0.0)<br/>pbr_composite: (1.0, 0.5) / (0.0, 0.5)"] -->|1:1 完美映射| R0
    M1["人形 Submesh 1 材质 (5182645448333425879)<br/>base_tex: (1.0, 0.5) / (0.0, 0.0)<br/>pbr_composite: (0.5, 0.5) / (0.0, 0.0)"] -->|映射左下| R1
    M1 -->|采样下半幅| D1
    MV["载具材质 (6920099848281342549)<br/>base_tex: (1.0, 0.5) / (0.0, 0.5)<br/>pbr_composite: (0.5, 0.5) / (0.5, 0.0)"] -->|映射右下| R2
    MV -->|采样上半幅| D0
```

* **脸部皮肤发光物理归零**：清洗所有手绘痕迹，在生成 CH11_00 RAOE 时，强制将面部皮肤区域的发光遮罩置为 0（`e[:380, :430] = 0`），确保银灰面孔绝无杂斑；
* **3D 独立眼睛注入纯净冰青色**：在真实眼球镜片 UV 范围打满 `B = 255`，漫反射注入 `RGB = [150, 230, 255]`，触发 Kabam Shader 的 HDR 高光 Bloom 辉光；
* **材质 Scale/Offset 严格对标**：
  * 人形主材质（Submesh 0）：`_pbr_composite_tex` 设为 `scale=(1.0, 0.5), offset=(0.0, 0.5)`，与 `1024 x 2048` 的上半幅 1:1 像素级吻合；
  * 人形下半身材质（Submesh 1）：`scale=(0.5, 0.5), offset=(0.0, 0.0)`，映射至左下幅，与载具材质彻底物理隔离，杜绝腿部贴图被载具贴图覆盖；
  * 载具材质：`scale=(0.5, 0.5), offset=(0.5, 0.0)`，映射至右下幅，前大灯、雾灯与尾灯全部精准点亮。

---

### 8.3 第三攻坚难题：载具模式朝向 180° 反转（Vehicle Mode Yaw Flip）

#### 1. 现象与轴向拓扑根因
* **现象**：艾丽塔在进入展示厅变形待机以及释放 SP3 特技驾车撞击敌人时，赛星超跑呈现“倒车冲撞”的滑稽姿态（车尾朝向敌人，车头朝后）。
* **根因深度溯源**：
  * 原始提取的 `SK_TR_11.001` 车体网格在 FBX 中，车头朝向 $+X$ 轴（长度 7.41m）；
  * Blender 的 FBX 导出器在配置 `axis_forward='-Z', axis_up='Y'` 时，其内置的转换矩阵为：
    $$\text{Blender } (-Y) \longrightarrow \text{Unity } (+Z \text{ 正前方})$$
  * 早期脚本误以为 Blender 的 `+Y` 对应 Unity 的正前方，于是将车体在 Blender 中绕 Z 轴旋转了 `+90°`，使得车头指向了 Blender 的 `+Y`。这一错误导致模型导出进入 Unity 后，车头被硬生生映射到了 **Unity 的 `-Z`（正后方）**，从而与阿尔茜官方底盘骨骼（`chop1_interior_center_hidden`，骨骼 8，以 Unity $+Z$ 为前进方向）正好产生了 **$180^\circ$ 的朝向反转**！

#### 2. 正确修正准则：刚体旋转与手性保护
* **Blender 角度修正**：在 `extract_elita_vehicle.py` 中，将旋转角度改为绕 Z 轴 **`-90°`（即 `math.radians(-90)`）**：
  $$\text{原 } +X \text{ (车头)} \xrightarrow{R_z(-90^\circ)} -Y \text{ (Blender 正前方)} \xrightarrow{\text{FBX 导出}} +Z \text{ (Unity 正前方)}$$
* **严格保护三维手性（Chirality & Winding Order）**：  
  严禁采用负缩放（如 `Scale X = -1` 或 `Scale Z = -1`）来反转车头！负缩放会导致变换矩阵行列式 $\det = -1$，不仅会造成表面法线反转（背面剔除黑屏），还会导致汽车人（Autobot）立体车标左右反转镜像。绕竖直轴做纯刚体旋转（$\det = +1$）是唯一能 100% 保持车标正确、三角形绕序完全一致的正确手段。
* **载具 UV 横向排布与暗色玻璃**：  
  在 `atlas_vehicle_uvs.py` 中，将 VH11_00 压缩排布在 `U ∈ [0.0, 0.5]`，VH11_01 压缩排布在 `U ∈ [0.5, 1.0]`，座舱玻璃多边形 UV 强制钉在深黑色均质采样点（`U=0.5732, V=0.9219`），在单张图集中完美实现车漆、车灯发光与半透座舱玻璃质感。

---

### 8.4 关键资产与核心脚本速查表

| 功能模块 | 核心脚本 / 资产路径 | 职责与技术规范 |
| :--- | :--- | :--- |
| **30指骨骼姿态对齐** | `tools/elita_one/build_and_export_prepared_fbx.py` | 提取 63 根骨骼 BindPose 真值，Pose Segment 逐节对齐，误差 $\le 0.0007\text{ mm}$ |
| **30指动态卷曲测试器** | `tools/elita_one/unity_scripts/ElitaFingerTester.cs` | Unity 视口图形化手指测试，动态卷曲/摆动，Delta 距离诊断 |
| **网格一键自愈与编译** | `tools/elita_one/unity_scripts/ElitaHandFixer.cs` | `[InitializeOnLoad]` 自动编译 52,449 顶点网格，防空顶点保护 |
| **车体 180° 正向提取** | `tools/elita_one/extract_elita_vehicle.py` | 绕 Z 轴 $-90^\circ$ 刚体旋转，严格对齐 Unity $+Z$ 正前方与底盘 8 号骨骼 |
| **载具横向 UV 展开** | `tools/elita_one/atlas_vehicle_uvs.py` | 横向 `[VH00 \| VH01]` 图集重构与暗色座舱玻璃采样点锁定 |
| **全套权威贴图构建** | `tools/elita_one/build_clean_elita_textures.py` | 3D 眼睛注入冰青发光、清洗面部手绘杂色、构建 $1024\times 2048$ 零碰撞 RAOE 图集 |
| **底层 AssetBundle 逆向注入** | `tools/elita_one/generate_elita_one_bundle.py` | 跨 Prefab 物理隔离、修正材质 UV Scale/Offset、强制 LZ4 压缩保存 |

---

### 8.5 第四攻坚难题：Kabam 法线蓝通道隐藏金属度（`NM.Blue`）导致全身镜面发暗与珍珠白提亮

#### 1. 现象与 PBR 通道错位根因
* **现象**：在 Unity Editor（`Standard` 着色器）中，艾丽塔与阿尔茜并排站立时脸部、大腿、胸口与手指均呈现明亮白净的质感；但打包进游戏实机后，全身显得灰暗油腻，白色部位变成灰褐色，甚至在深色/暗黄关卡（如香港码头集装箱、夜晚城市废墟）中把背景环境色像镜子一样反射在身上。
* **三大精确根因**：
  1. **法线贴图蓝通道（`NM.Blue`）在 Kabam `Character/PBR` 中实为逐像素金属度遮罩（Metallic Mask）**：  
     当材质启用 `_METALLIC_TEX` 宏时，`_normal_tex`（`main_NM` / `tform_misc_NM`）的通道定义为 **`R = Nx, G = Ny, B = Metallic, A = 255`**（法线 $N_z$ 由着色器实时重构）。官方阿尔茜在所有白色装甲、脸部、粉色装甲上的 `NM.B` 中位数均为 **`0`（纯非金属电介质陶瓷/烤漆）**，仅在裸露深灰机械关节处为 `180~255`。若直接塞入 UE4/常规法线图（`Nz ≈ 254`），引擎会将角色全身 100% 判定为裸露铬金属，大幅压暗漫反射 `Albedo * (1 - Metallic)` 并把全身变成环境反射镜！
  2. **粗糙度贴图与材质球 `_roughness_range` 双重相乘导致 `0.07` 极滑镜面**：  
     将粗糙度贴图乘以 `0.35`（降至 `~0.20`）的同时又把材质 `_roughness_range` 设为 `0.35`，叠加 `_MODE_CLEARCOAT` 的 `_clearcoat_reflectance_range = 0.10`，会产生 `0.07` 粗糙度的湿滑镜面反射。
  3. **第三方主机/PC 原模漫反射“白甲”底色偏暖灰褐（Taupe）**：  
     《Galactic Trials》原图白色区域均值仅为 `RGB ≈ [194, 168, 167]`（线性空间反射率不足官方阿尔茜 `[241, 241, 241]` 的一半）。

#### 2. 工业化修正铁律
* **严格按 Kabam `(Nx, Ny, Metallic, 255)` 规范打包法线贴图**：在 `build_clean_elita_textures.py` 中，100% 保留原始 `Nx, Ny` 微法线细节，将所有白色装甲、面部皮肤、彩色烤漆装甲、轮胎与发光灯带的 `NM.B` 强制置为 **`0`（纯电介质）**，仅在深灰中性机械关节（`lum ∈ [44, 116], sat < 0.15`）赋予柔和金属度（`~95`）；同步输出给 Unity Editor `Standard` 预览的法线图则保留常规三轴 `(Nx, Ny, Nz)`。
* **丝绒哑光陶瓷粗糙度与清漆抑制**：人形白甲与面部 `RAOE.R` 保持在 `185~215` 丝滑哑光陶瓷区间，材质 `_roughness_range` 设为 `0.95`（对齐官方铁皮/阿尔茜的 `1.0`），并将 `_clearcoat_reflectance_range` 压低至 `0.02`，彻底隔绝暗色关卡环境贴图染色。
* **保留立体雕塑细节的连续珍珠白提亮曲线**：采用无硬阈值连续权重与高光软膝（`tanh` soft-knee）曲线，将灰褐白甲平滑提亮至 `RGB ≈ [240, 238, 240]` 珍珠白，100% 保留嘴唇、鼻梁、眼窝雕塑层次与银色汽车人徽章内部刻线。

---

## 9. 高难实战攻坚专题二：合集包角色剥离、射击游戏武器格斗化、飞轮归属修复与双壳三节灵动手指（FOC 袭击 Onslaught 全案）
### Advanced Practice II: Multi-Character Pack Extraction, Shooter-to-Brawler Weapon Adaptation, Flying-Wheel Rigid Housing Audit, and 2-Shell-to-3-Phalanx Finger Splitting

> **开发背景**：  
> 第三方主机游戏模型（如《塞伯坦的陨落》FOC 战车队 Combaticons 合集包，内含袭击 Onslaught、吵闹 Brawl、诈骗 Swindle、旋风 Vortex、爆炸 Blast Off 及混天豹 Bruticus）具有四大共性难点：  
> 1. 所有角色挤在同一个超大 FBX 中，且贴图子目录路径大小写/扩展名失效；  
> 2. 源自第三人称射击游戏，手臂常驻重型武器（带大臂断臂转接座），直接套入格斗游戏会遮挡拳头或穿模；  
> 3. 车轮等静态子件（`STAT_Wheel`）通过骨骼父子关系挂载、自身无顶点组权重，极易在踢腿时飞到半空；  
> 4. UE3 引擎手部仅有两节指骨（`bip_index_0`、`bip_index_1`），直接绑定不够细腻，焊死握拳又显得僵硬。  
> 本节完整沉淀了 **袭击（`onslaught_gs` $\rightarrow$ 电影铁皮 `ironhide_cin_rotf`）** 的全流程标准解法，后续制作战车队其余成员或其他射击游戏机甲时可直接按模板套用。

---

### 9.1 多角色合集 FBX 精准剥离与大小写无关贴图重连
1. **按骨架与命名前缀精准剥离三件套**：  
   导入合集 FBX 后，先枚举所有 `ARMATURE` 与 `MESH` 的父子关系及材质名，严格保留目标角色的人形骨架（如 `Onslaught_ARM`）、载具骨架（`Onslaught_VH_ARM`）、身体与车轮部件（`RB_Onslaught_*`）、载具车体（`VH_Onslaught_*`）及专属武器（`RB_HeavyMG*`、`WEP_RocketLauncher*`），其余无关角色对象一律 `bpy.data.objects.remove(o, do_unlink=True)` 彻底清除，另存为干净的母版文件 `3rd-party-models/<bot>/<bot>_master.blend`。
2. **大小写无关贴图扫描重连 + 门禁一渲染检验**：  
   第三方 FBX 内嵌的绝对路径往往指向原作者硬盘。编写扫描器建立 `textures/` 目录下所有贴图的小写无后缀索引表，按材质名前缀自动关联漫反射（`_D / _Diff`）、法线（`_N / _Norm`）与自发光（`_E / _Emis / _Glow`），立即在 Blender 中并排摆开**人形 + 武器 + 载具**渲染一张高清三栏总览图，肉眼确认 0 粉紫丢贴图、护目镜与能量纹贴图位置准确后再推进。

---

### 9.2 射击游戏常驻武器格斗化适配（母壳对比选型与前臂外挂重炮方案）
面对射击游戏原模的常驻大枪，动工前必须先对比候选官方母壳的武器显隐机制并向用户提供清晰选型方案：
* **类型一（平时藏枪、开火显枪母壳，如 G1 铁皮 `ironhide`）**：武器挂在独立 `Prop` / 武器显隐骨骼上，仅在远程重击与 SP 动画帧由曲线控制弹出，适合手持步枪/手枪型角色。
* **类型二（双臂外挂常驻重炮 + 裸拳近战母壳，如电影铁皮 `ironhide_cin_rotf`）**：双臂前臂外侧长期挂载重炮，抬手即可远程轰击，同时双拳完全裸露可执行刺拳、勾拳等近战肉搏，背部还支持常驻重炮。

**袭击（Onslaught）采用的电影铁皮外挂重炮标准工艺**：
1. **保留背部标志性双联重炮**：原模胸背网格自带的双联防空炮 `100%` 刚体绑定于 `Spine1`，随上半身挺胸/转身自然联动。
2. **剥离射击游戏断臂转接座**：原模 `RB_HeavyMGL/R_SKEL` 包含两个材质槽——槽 0 为纯转管机炮炮身（`WEP_HeavyMG`），槽 1 为替换整个小臂的臃肿转接支架。进入编辑模式直接删除 `material_index != 0` 的转接座多边形，提取纯净炮身。
3. **紧凑化外挂于前臂外侧导轨**：将纯净炮身旋转至枪口严格朝向手腕方向（Blender `-Z`），等比缩放到 **`0.50x`**，贴合安装在前臂外侧（`X = ±3.18m, Y = -0.05m`），且**枪口底端严格停在手腕高度 `Z = 4.65m`**（绝不超过拳峰！），赋予 `100%` `LeftForeArm` / `RightForeArm` 刚体权重。既完美契合电影铁皮抬手开炮动画，又完全不遮挡近战出拳与手指活动！

---

### 9.3 “车轮飞在半空/护甲脱节”根因排查与同壳同骨铁律
在袭击初版动作测试中，待机站姿一切正常，但在 **`brawler_normal_attackLight_04_frontkick`（高踢腿）** 与 **`jab`（刺拳）** 渲染图中暴露出车轮飞出体外的典型硬表面隐患：
* **根因 1（零顶点组父子挂载陷阱）**：`RB_Onslaught_STAT_Wheel.mo.005..008` 四个车轮在原模中是通过 `parent_bone` 直接挂在骨骼上的静态网格，自身 `vertex_groups` 为空。一旦应用修改器并 `join()` 进全身网格，车轮顶点的权重表为空（`not w_acc`）！
* **根因 2（同部位异骨旋转差撕裂）**：肩部车轮（`006/008`）嵌在肩甲外罩（`CapL/CapR`）内部。若把肩甲外罩绑在 `LeftShoulderPad`，却把肩轮绑在大臂 `LeftArm`——当角色挥拳平举大臂（旋转 $90^\circ$）时，肩甲只随 `ShoulderPad` 抬起 $30^\circ$，肩轮就会直接穿透肩甲飞到半空！
* **根治铁律**：
  1. 在权重汇总循环中，对 `not w_acc` 的无顶点组构件按烘焙后高度精准兜底：`v.co.z > 6.5`（肩轮）强制归入 `LeftShoulderPad` / `RightShoulderPad`；`v.co.z <= 6.5`（小腿轮）强制归入 `LeftLeg` / `RightLeg`；
  2. 同时在 `BONE_MAPPING` 字典中将 `STAT_Wheel.006/008` 与 `CapL/CapR` 显式锁定到同一个 `Left/RightShoulderPad`；
  3. **验收必测高踢腿**：任何带车轮、机翼、裙甲、肩甲的角色，Unity 同步渲染矩阵中**必须包含一帧大幅度高踢腿（如 `attackLight_04_frontkick`）与一帧大跨度挥拳**，一眼即可揪出任何漏网的孤立飞件！

---

### 9.4 UE3 双骨手指拆分为真三节灵动指骨（连通壳体拓扑切分 + 先接地后对齐 `0.001mm` 铁律）
FOC 等虚幻 3（UE3）模型的四根主手指在骨架上只有两节骨骼：`bip_{index,middle,ring,pinky}_0`（近节）与 `bip_{fn}_1`（远端合并节）。若想让手指像艾丽塔一样完美贴合电影铁皮/阿尔茜的 **30 根三节手指骨骼**，需执行以下两步核心工艺（完整代码见 `tools/onslaught/build_aligned_onslaught.py`）：

1. **连通壳体拓扑自动切分（Connected-Shell Distal Phalanx Split）**：  
   对 `bip_{fn}_1_{L/R}` 顶点组（各 38 个顶点）构建网格边邻接图求连通分量（`find_connected_shells`）并沿手指轴向投影排序——可发现这 38 个顶点在几何上原本就是**两块完全不相连的独立刚体指节装甲壳**：近端中节指骨壳（19 顶点）与远端指尖装甲壳（19 顶点）！  
   * 自动取两块壳体投影间隙的中点 `hinge_proj = 0.5 * (mid_shell_max + tip_shell_min)` 创建第三节骨骼 `bip_{fn}_2_{L/R}` 及指尖辅助骨 `bip_{fn}_tip_{L/R}`；
   * 将远端指尖壳体的 19 个顶点从 `bip_{fn}_1` 移入新建顶点组 `bip_{fn}_2`，分别一对一映射至母体的 `Hand{Fn}2` 与 `Hand{Fn}3`。由此在不破坏任何一块硬表面装甲刚性的前提下，无损升级为真三节机械手指！
2. **【血泪铁律】必须“先摆腿接地，最后对齐手腕与 30 指节”**：  
   * **错误顺序**：先将 30 根手指对齐到铁皮 `m_BindPose` 世界坐标，烘焙网格后再执行 `o.location.z -= min_z` 将脚底接地——若脚底抬升了 `0.197m`，全部 30 个手指关节就会整体向上偏离铁皮 `m_BindPose` 轴心 **`19.7 cm`**，一旋转就骨肉分离！
   * **唯一正确顺序**：
     1) 先在 Pose 模式下摆正大腿、小腿与脚掌；
     2) 用 `evaluated_depsgraph_get()` 测量腿部最低点 `min_z`，直接平移整副骨架 `ons_arm.location.z -= min_z` 完成接地（此后严禁再对烘焙网格做任何 Z 轴平移！）；
     3) 将手腕对齐至 `ih_b_pos["Left/RightHand"]`，用双轴约束锁死手掌朝向（手腕 $\rightarrow$ 指根中点垂直朝下，小指 $\rightarrow$ 食指跨度严格朝向 `+Y_blender` 正前方），再逐节调用 `pose_segment_world` 将全部指骨对齐至 `(ux, uz, uy)`（实测 30 指节最大误差 **`0.0010 mm`**！）；
     4) 烘焙修改器后，对 `bip_hand_{L/R}` 虎口顶点施加半径 `0.18m` 的高斯平滑位移桥接（Thumb Saddle Bridge），消除拇指移位后的虎口折痕。

---

### 9.5 Unity 验收台四大工程暗坑（必防清单）
在 `toolchain/unity_build_project` 搭建 `<Bot>_Inspection.unity` 与无头自检时，务必避开以下四个工程陷阱：
1. **无头截图 T-Pose 陷阱（必须 `BakeMesh`）**：在 Unity `-batchmode`（注意**不要加 `-nographics`**，以便启用 DX11 GPU 渲染器）的 Edit Mode 下，仅调用 `clip.SampleAnimation(go, t)` 后直接 `cam.Render()`，SkinnedMeshRenderer 往往不会刷新蒙皮矩阵。必须在拍照前调用 `smr.BakeMesh(tempMesh, true)` 挂载到临时 `MeshFilter + MeshRenderer` 上渲染，拍完立即销毁临时物体。
2. **Unity 5.6 `Avatar` 肌肉表丢失陷阱**：切勿把从官方 `ironhide_cin_rotf.assetbundle` 读取的 `Avatar` 通过 Unity 2020 的 `AssetDatabase.CreateAsset(Object.Instantiate(avatar), ...)` 序列化保存为 `.asset` 文件！Unity 2020 重序列化会清空旧版 5.6 Mecanim 的人形肌肉映射表，导致 `brawler_normal_idle` 等 Humanoid 通用动作失效。正确做法是在 `Build<Bot>InspectionScene.cs` 和 `<Bot>PreviewController.Start()` 中直接从 AssetBundle 内存实时读取 `prefab.GetComponent<Animator>().avatar` 赋给 `Animator`。
3. **载具展示姿态的世界包围盒水平校验**：部分母体动画下 `transformed` 子节点在静止态可能带有 $90^\circ$ 俯仰旋转（车头朝天立起）。构建载具并排截图与展示模式时，必须用 `BakeMesh` 后的真实世界 `MeshRenderer.bounds` 校验 `size.y < 5.5f && size.z > 7.5f`（例如铁皮 `Ironhide_Normal_attackHeavy` + `_transformed` 在 `0.45s` 处为完美水平直立车姿）。
4. **主工程已打开时的无锁沙盒机制**：运行任何 `-batchmode` 命令前先执行 `Get-Process Unity`。若用户已在 Unity Editor 打开 `unity_build_project`：
   * 交互式脚本采用 `[InitializeOnLoad]`（如 `OnslaughtHandFixer.cs`，带 `isCompiling / isUpdating` 延迟重试队列），用户切回 Unity 窗口即可全自动重导 FBX、刷新 `.asset` 网格并弹出右上角手指测试面板；
   * 需要后台无头渲染验证或编译 `<bot>_mesh.assetbundle` 时，将 `Packages/manifest.json` 与 `Assets/<Bot>/` 复制到会话临时目录 `scratch/unity_ab_packer` 中执行，彻底杜绝文件锁冲突！

---

### 9.6 袭击（Onslaught）完整可复用脚本索引（供后续新角色直接套用）

后续开发新角色时，强烈建议直接以 `tools/onslaught/` 与对应 Unity 脚本作为黄金母版复制改名：

| 阶段 | 标准参考脚本路径 | 核心功能说明 |
| :--- | :--- | :--- |
| **1. 合集包拆解与贴图重连** | `tools/onslaught/extract_onslaught.py`（或母版 `3rd-party-models/onslaught/onslaught_master.blend`） | 从 Combaticons 合集剥离人形、武器、载具并自动修复贴图 |
| **2. 零出血 2048 图集与一次点亮眼睛** | `tools/onslaught/build_onslaught_texture_atlases.py` | 合成人形+武器 / 载具双套 `2048×2048` Diffuse、OpenGL 法线、`NM.B` 与 RAOE 发光图集 |
| **3. 母壳 80 骨权威真值表** | `tools/onslaught/ironhide_80_authoritative_bindposes.json` | 电影铁皮全部 80 根骨骼（含 30 指骨）的精确 `m_BindPose` 逆矩阵世界坐标与父子表 |
| **4. 人形 30 指节+外臂重炮+四轮对齐** | `tools/onslaught/build_aligned_onslaught.py` | 先摆腿接地 $\rightarrow$ 双壳拆三节指骨 $\rightarrow$ 30 指节 `0.001mm` 对齐 $\rightarrow$ 挂载 `0.5x` 外臂重炮与四轮刚体权重 |
| **5. 载具正向水平对齐导出** | `tools/onslaught/build_aligned_onslaught_vh.py` | 赛星导弹车朝向 `+Z`、轮胎贴地 `Y=0`、刚体绑入载具底盘根骨 |
| **6. Unity 并排验收场景与 9 图烘焙** | `toolchain/unity_build_project/Assets/Editor/BuildOnslaughtInspectionScene.cs` | 一键搭建母体 vs 新角色并排场景、实时绑定 5.6 Avatar、同步烘焙输出 9 张动作验收图 |
| **7. Unity 16 动作实时切换台** | `toolchain/unity_build_project/Assets/Onslaught/OnslaughtPreviewController.cs` | 头顶蓝/紫双角色标签、自由轨道相机、16 组战斗/必杀/变身/载具动作一键播放 |
| **8. Unity 30 指节热同步与测试器** | `toolchain/unity_build_project/Assets/Editor/OnslaughtHandFixer.cs`<br/>`toolchain/unity_build_project/Assets/Onslaught/OnslaughtFingerTester.cs` | `[InitializeOnLoad]` 自动感知 FBX 更新重构网格、`Delta=0.0mm` 诊断、滑块屈指与 Auto Wiggle |
| **9. 防隐形六铁律 AssetBundle 合成** | `tools/onslaught/generate_onslaught_bundle.py` | 重写 `m_Container`、隔离双 Prefab SMR、同步 `m_BindPose`+`m_BoneNameHashes`、禁用 `grenade`、归零 UV Scale/Offset、`packer="lz4"` |



---

## 10. 旋风（Vortex）与直升机/战机类空军角色专属流水线（借壳 Grindor 实战）

直升机与战机类角色相比地面轮式装甲车，在载具形态、近战光刃、折叠背包与母壳选型上有显著不同的物理拓扑特征：

### 10.1 载具朝向防垂直与纯刚体正交变换方程（Anti-Vertical Yaw-Pitch Standard）
* **陷阱现象**：源模型直升机在 Blender 中导出 FBX 进 Unity 后，展厅与战斗检视中直升机像火箭发射一样垂直竖立在地面上（机头朝天 $+Y$、机尾朝地 $-Y$、主旋翼像风车一样朝向前方 $+Z$）。
* **Unity 空间直升机标准拓扑基线**：
  * **机身长轴（机尾 $\rightarrow$ 机头）**：必须严格对齐 Unity $Z$ 轴（机头 $+Z$、机尾 $-Z$）；
  * **机身高度（机腹 $\rightarrow$ 旋翼）**：必须严格对齐 Unity $Y$ 轴（主旋翼顶 $+Y$、机腹贴地 $Y \approx 0.3\text{m}$）；
  * **左右机翼（副翼/武器挂架）**：必须严格对齐 Unity $X$ 轴（左翼 $-X$、右翼 $+X$）。
* **纯刚体正交变换方程（$\det = +1$，零翻转法线与三角形绕序）**：
  若源网格发生置换（机长在 $Y$、旋翼在 $Z$），严禁使用负缩放或轴向镜像！必须采用正交旋转：
  $$x' = -x$$
  $$y' = z + dy$$
  $$z' = y + dz$$
  其变换矩阵 $\mathbf{R} = \begin{pmatrix} -1 & 0 & 0 \\ 0 & 0 & 1 \\ 0 & 1 & 0 \end{pmatrix}$，行列式 $\det(\mathbf{R}) = (-1) \times (0 - 1) = +1$！
  - 物理意义：相当于先绕 $X$ 轴俯仰低头 $90^\circ$（将竖立机头放平），再绕机身 $Z$ 轴横滚 $180^\circ$（将翻倒朝地的旋翼翻回天空）；
  - 偏移参数：取 $dy = 0.60\text{m}$（机腹悬空离地 $0.29\text{m}$，旋翼顶升至 $5.26\text{m}$）、$dz = -1.50\text{m}$（机头位于 $+5.69\text{m}$，机尾位于 $-9.34\text{m}$，完美对准展厅与战斗镜头中点）；
  - 法线与切线同步变换：
    $$n_x' = -n_x, \quad n_y' = n_z, \quad n_z' = n_y$$
    $$t_x' = -t_x, \quad t_y' = t_z, \quad t_y' = t_y, \quad t_w' = t_w$$
  经此变换，全部 6,203 个三角形法线与顶点法线点积点乘夹角 $100\%$ 大于 0，零破面、零反向黑洞！

### 10.2 载具 45 骨骼多部件权重挂载与副 SMR 屏蔽
* 母体 Grindor 载具包含 45 根骨骼（包含机身中枢 `BodyTopCenterRight`、4 联主旋翼旋转轴 `RotorMain`、8 支桨叶 `RotorMainBlade1~8`、尾桨 `TailRotor`、武器挂架与机身副翼等）。
* **静态机身分配规则**：将旋风直升机非旋转的全部主体网格（除主旋翼旋转体外的 5,481 顶点）作为刚体统一绑定至载具中枢骨骼 `BodyTopCenterRight`（或细分至 `Tail` 与 `WingLeft/Right`）。
* **母壳次要 SMR 屏蔽**：在 `generate_vortex_bundle.py` 阶段，Grindor 原生载具包含多个分离的 SMR（如悬空挂载的导弹、机头探针、备用副油箱等），这些次要 SMR 必须一律设为 `m_Enabled = 0`，仅保留承载我们嫁接网格的主载具 SMR，并对齐 PBR 材质 `scale=(1, 1), offset=(0, 0)`，防止外壳穿模。

### 10.3 直升机主旋翼持续旋转动画机制与双重暗坑排查标准（Rotor Continuous Spin Engineering Protocol）
直升机角色在变形为载具形态后，与普通地面轮式/履带装甲车辆有本质区别：地面车辆在展示台静止待机时车身完全静止，而直升机在待机悬停与展厅中**主旋翼必须保持高速匀速旋转**。在实战中排查并攻克了三大工程暗坑：

#### 10.3.1 Grindor 旋翼待机动画真理源与 Mecanim 驱动机制
* **驱动骨骼**：通过解构 Grindor 的载具展厅与待机动画（`frontend_Grindor_levelup_vehicle_idle_transformed`），真理源确认驱动旋转的唯一核心骨骼为：
  `Reference/COG/RotorMain`（CRC32 Hash: `3459633487`）。
* **曲线特征**：Mecanim 曲线在该骨骼的 `m_LocalRotation` 上烘焙了密集的四元数旋转帧，动画周期为 20 帧完成一整圈 $360^\circ$ 旋转（在 30 FPS 下相当于 90 RPM 的待机悬停转速）。
* **子骨骼无旋转曲线**：其下属的子骨骼 `RotorMainBlade1~8` 在该待机动画中并没有独立的局部旋转曲线，所有自转完全依靠父骨骼 `RotorMain` 的旋转带动。
* **绑定铁律**：第三方直升机模具的所有旋转桨叶顶点，**必须直接绑定至 `RotorMain` 骨骼**（权重设为 1.0）。若错误绑定至 `BodyTopCenterRight`，旋翼在游戏中将成为死肉一块，绝不旋转。

#### 10.3.2 致命暗坑一：顶点组模糊子串匹配引发的“全身像电风扇一样暴转”
* **现象与录屏复盘**：在初版权重导出脚本中，使用模糊子串逻辑（如 `"bodyrobo18" in vg_name.lower()`）寻找旋翼。结果在游戏中，不仅螺旋桨在转，**机身两侧的短翼、火箭发射巢挂架、甚至半个机腹都在绕着机顶疯狂翻滚自转**（见复盘录屏），角色瞬间破相。
* **根因剖析**：源模型 Blender 顶点组命名规律极其隐蔽：
  * `C_BodyRobo18_XT` 代表中央（Center）旋翼连杆；
  * 但模型同时存在 `L_BodyRobo18_XT`、`R_BodyRobo18_XT`、`L_BodyRobo19_XT` 等，代表机身左/右两侧的机翼与武器挂架！
  * 粗暴的子串匹配导致整整 920 个机身与机翼顶点被错误分配进了 `RotorMain`。
* **直升机主旋翼 11 组绝对白名单**：
  在提取直升机旋转体时，必须无条件采用严格白名单匹配，仅允许 `C_` 前缀的 11 个旋转部件：
  ```python
  ROTOR_EXACT_VGS = {
      "C_BodyRobo06_XT",   # 旋翼顶盖帽
      "C_BodyRobo16_XT",   # 主轴立柱
      "C_BodyRobo17_XT",   # 十字倾斜盘
      "C_BodyRobo18_XT",   # 1号桨叶根部轴承
      "C_BodyRobo19_XT",   # 2号桨叶根部轴承
      "C_BodyRobo20_XT",   # 3号桨叶根部轴承
      "C_BodyRobo21_XT",   # 4号桨叶根部轴承
      "C_PropRobo18_XT",   # 1号主旋转桨叶
      "C_PropRobo19_XT",   # 2号主旋转桨叶
      "C_PropRobo20_XT",   # 3号主旋转桨叶
      "C_PropRobo21_XT",   # 4号主旋转桨叶
  }
  ```
  在 Blender 中精确统计为 974 个顶点（Unity 拆点后为 976 顶点）。所有带有 `L_` (Left) 与 `R_` (Right) 前缀的顶点组一律严禁归入旋翼！

#### 10.3.3 致命暗坑二：FBX 拆点导致跨语言顶点索引错位与直升机“瞬间升天”
* **现象与录屏复盘**：若在 Python 中把 Blender 识别出的 974 个顶点索引导出为 `rotor_indices.json`，再由 Unity C# 脚本读取该 JSON 来设置 `rawMesh.boneWeights`，会导致直升机在检视场景或展厅刚开场的一瞬间，整个机体以超高速垂直飞向天空消失不见，Unity Game 视图报错 `Display 1: No cameras rendering`！
* **根因剖析**：
  * **FBX UV 缝合线拆点机制**：Blender 中该直升机模型原始顶点数为 6,331；但当 Blender 导出 FBX 并由 Unity 导入时，Unity 会根据 UV 接缝（UV Seams）与硬法线边缘（Hard Normals）对共享顶点进行拆分复制，Unity 内的顶点总数骤增至 6,457！
  * 顶点数组长度由 6,331 变为 6,457，两端的顶点下标发生非线性错位。
  * Unity C# 读取 JSON 中粗暴的顶点索引去计算旋转中心和位移时，将机腹甚至尾部的顶点误判为旋翼，计算出了高达 $dy = +2.32\text{m}$ 的虚假几何中心偏移，直接将机体坐标轴抛向外太空！
* **防坑铁律**：**严禁在外部跨工具（Blender Python $\rightarrow$ Unity C#）传递裸顶点索引数组**！
  * 正确方案：在 Blender 端直接为网格建立顶点组并分配权重导出为标准带皮 FBX；
  * Unity 端若需重构 SMR，直接在 C# 中查询 FBX 原生导入的 `rawMesh.boneWeights[i].boneIndex0 == fbxRotorBoneIndex` 来识别旋翼顶点，保证拓扑与顶点标识 100% 自洽无缝！

#### 10.3.4 旋转轴心同轴对齐与偏心进动消除（Pivot Coincidence & Precession Elimination）
* 直升机主旋翼是绕其旋转轴的局部原点 $(0, 0, 0)$ 高速旋转的。
* 若旋翼模型的几何旋转中心与 Grindor `RotorMain` 骨骼的局部坐标原点存在偏移 $(\Delta x, \Delta y, \Delta z)$，旋翼在旋转时就会产生明显的**离心进动晃动（Precession Wobble）**，如同摇摇欲坠的陀螺。
* 经精密几何回归，旋翼 11 组零件在刚体正交变换后的几何对称轴心为：
  $$X_c = +0.0359\text{m}, \quad Y_c = +0.0631\text{m}, \quad Z_c = -0.0039\text{m}$$
* 将旋翼顶点在绑定前减去该偏心量，使其对称轴与 `RotorMain` 骨骼完全同轴对齐，彻底消除一切晃动偏心，实现真机展厅中如瑞士钟表般平稳顺滑的 90 RPM 悬停旋转。

#### 10.3.5 直升机空军角色专属质量门禁检查清单
- [x] **1. 载具朝向**：正交旋转矩阵消除直立，机头 $+Z$、机腹贴地 $+Y \approx 0.3\text{m}$、左右副翼 $\pm X$。
- [x] **2. 旋翼白名单**：仅限 `C_` 开头的旋转盘与桨叶顶点组（974 顶点），严防 `L_`/`R_` 侧机身与武器挂架污染。
- [x] **3. 骨骼绑定归属**：机身全部顶点绑定至 `BodyTopCenterRight`，旋翼全部顶点绑定至 `RotorMain`（hash `3459633487`）。
- [x] **4. FBX 权重自洽**：在 Unity 内部直接由 C# 解析 FBX 原生骨骼权重，规避 UV 拆点索引位移引发的“升天 Bug”。
- [x] **5. 动画实测**：在 Unity 检视场景中切换 `Vehicle Mode Hover`，逐帧观察是否只有 4 片主桨叶与顶盖在平稳高速旋转，机身其余部分保持绝对刚性静止。


---

## 11. 铁腕（Strongarm）与战术轮式警用皮卡专属流水线（借壳 Prowl 实战）

铁腕（Strongarm，来自 RID 2015）作为战术（Tactician）职业的女性汽车人，借壳警车（Prowl）的底盘与动作模组，胜利姿势借调通天晓（Ultra Magnus）。在制作过程中攻克了六大关键工程陷阱：

### 11.1 战斗面罩永久剥离与精致女性面容重塑（Mask Removal & Clean Jaw Standard）
* **陷阱现象**：原模型默认装配了突兀笨重的战术面罩（Battle Mask），遮盖了铁腕标志性的女性清秀下颌与唇形。
* **剔除与重塑准则**：
  * 在 Blender 导入阶段，精准识别并彻底剥离 `bot:mask_geo` 与 `bot:faceMaskOn_jaw_geo` 两组子网格；
  * 保留完整的金色立体头冠与面颊女性弧度轮廓；
  * 在贴图图集烘焙中，将眼眸通道注入纯净高亮的水蓝（Cyan）自发光（Emission），嘴唇映射微调，使角色在无面罩下依然具备极具辨识度的神采。

### 11.2 低模车轮 32 分段径向细分平滑（Radial Wheel Smoothing & Subdivision）
* **陷阱现象**：提取自早年手游的警用皮卡载具多边形面数较低，车轮为明显的粗糙多棱柱体，在百炼为战 60 FPS 镜头特写下极易穿帮。
* **平滑解决方案**：
  * 将车轮几何独立分离，应用局部径向 32 分段细分平滑（Subdivision Surface / Smooth）；
  * 轮轴顶点精确吸附回 Prowl 车轮骨骼（`WheeFrontlLeft_R`, `WheelFrontRight_R`, `WheelRearLeft_R`, `WheelRearRight_R`）；
  * 警车红蓝双色警灯、车头车尾车灯注入自发光图集，车漆辅以金属/粗糙度烘焙。

### 11.3 跨骨骼空间变换三重取反陷阱与手性保护（Coordinate Flip Defense）
* **陷阱现象**：在初版 Unity 检视中，铁腕出现左手臂反折穿过躯干、右臂脱节飞出数米外的严重畸变。
* **根本溯源**：
  * Blender FBX 导出在无 `bake_space_transform` 下保留高度在 $Z$、进深在 $Y$；
  * Unity 导入 FBX 时内置规则会将 $X$ 轴取反（$X_{unity} = -X_{blender}$）；
  * 在对齐脚本中骨骼坐标已被映射为 $(-ux, uz, uy)$；若在 Unity C# 顶点重映射代码中再次画蛇添足加上 `-v.x`，就会引发**第三次镜像取反**，导致左侧顶点被绑到右侧骨骼，骨骼向左拉扯、顶点向右撕裂！
* **铁律**：C# 顶点映射必须使用标准的 `new Vector3(v.x, v.z, v.y)` 正向通道转换，严禁在外部再次对 $X$ 轴取负！

### 11.4 严格子串匹配优先级铁律（Submesh Substring Precedence）
* **陷阱现象**：角色大腿和手掌发生奇异拉扯，小腹到胯部产生 1 米巨大的悬空断裂。
* **根本溯源**：
  1. `upperleg` 冲突：`"leg_geo"` 的模糊匹配会错误截获 `"upperleg_geo"`，导致本应属于大腿根（`LeftUpLeg`/`RightUpLeg`）的顶点被强制归入了小腿（`LeftLeg`/`RightLeg`）；
  2. `hand_geo` 遗漏：原模型手掌命名为 `bot:hand_geo_L/R`，模糊匹配只搜索了 `"palm"` 和 `"finger"`，导致整只手跌入兜底骨骼 `Spine1`，手掌像长在胸口一样；
  3. `body_geo` 归属：小腹腰部属于 `bot:body_geo`，若绑定至 Prowl 几乎没有权重的 `Spine`，角色在战斗待机或叉腰时腰部瞬间上下脱节断裂！
* **铁律**：
  * 判定大腿必须严格先检查 `if "upperleg" in k:`，再检查普通小腿；
  * 手部显式匹配 `"hand_geo"` 绑入 `LeftHand`/`RightHand`；
  * `body_geo` 强制归入骨盆 `Hips`，消除腰部空洞。

### 11.5 AssetBundle 官方 Avatar 容器注册与运行时动画解冻（Mecanim Avatar Container Gate）
* **陷阱现象**：在 Unity Play 模式下，无论点击什么战斗动作，两个角色均毫无反应、纹丝不动卡在初始站姿。
* **根本溯源**：
  * TFTF 的通用战斗动作（如 `tactical_normal_attacklight_01`）为 Mecanim 骨骼动作，必须配合有效的 `Avatar` 骨骼映射表；
  * 注入动画的工具若仅把 AnimationClip 写入 `m_Container`，未将母体官方 Avatar（`cha_prowl_gs_deluxe2016_00Avatar` 等）写入容器，Unity C# 的 `bundle.LoadAsset<Avatar>()` 将返回 `null`！
  * 当 Animator 的 `avatar == null` 时，Unity 内部由于缺少骨骼映射，会直接丢弃所有动作帧求值，导致动画全面瘫痪冻结。
* **铁律**：
  * 必须使用 UnityPy 将全部官方 Avatar 注入 `m_Container`，且保存时强制使用 `packer="lz4"`；
  * 在 C# 控制器中建立多层防御：若 `LoadAsset<Avatar>()` 失败，必须从官方预制体的 `prefab.GetComponent<Animator>().avatar` 中提取并赋予给新角色 Animator。

### 11.6 交互预览控制器生命周期与根运动锚定（PlayableGraph Lifecycle & Root Anchor）
* **陷阱现象**：动作点击后角色像踩着滑板一样在地面上向外漂移滑动；连续点击多个动作后动画失效。
* **根本溯源**：
  * `PlayableGraph` 在单次初始化后其全局时间 $T$ 持续流逝，直接替换片段会导致新动作被求值在 `T >> clip.length` 的末尾超时帧；
  * 官方预制体的 `applyRootMotion` 默认为 `true`，出拳位移动作会将位移增量每帧累加到 Transform 上。
* **铁律**：
  * 每次切换动作，必须先调用 `DestroyGraphs()` 与 `RestoreInitialBones()`，重新创建独立图从 $T=0.0\text{s}$ 开始播放；
  * 在 `Update()` 中加入循环重置判定：`if (loop && t >= clip.length) playable.SetTime(0.0);`；
  * 强制禁用根运动 `animator.applyRootMotion = false`；在 `LateUpdate()` 中通过动态减去骨盆中心偏移量，将角色分别硬锁定在 $\pm 3.2\text{m}$，确保出拳永远原地爆发。

### 11.7 载具形态骨盆倾角补偿方程（Hips Tilt Compensation for Vehicles）
* **陷阱现象**：切入载具模式时，皮卡与巡逻车像火箭一样竖直立在地面上（车头朝天）。
* **根本溯源**：
  * 母体底盘的载具节点 `transformed` 挂载在骨盆 `Hips` 下方，而在人形待机骨骼位姿下，`Hips` 内部天然带有约 $-90^\circ$ 的 X 轴俯仰倾角；
  * 若直接将根节点旋转设为 `Quaternion.identity`，下层的载具将完整继承骨盆的 $-90^\circ$ 倾角。
* **铁律**：
  * 在载具展示模式下，根节点必须施加 **$+90^\circ$ 的 X 轴水平低头俯仰补偿**：
    $$\text{Strongarm} \rightarrow \text{Quaternion.Euler}(90^\circ, 180^\circ, 0^\circ)$$
    $$\text{Prowl} \rightarrow \text{Quaternion.Euler}(90^\circ, 0^\circ, 0^\circ)$$
  * 消除倾角后，两辆车水平平贴地面（$Y = 0$），车头呈现标准的前侧 45° 视角。

### 11.8 非变身战斗动作纯净性（Pure Humanoid Heavy & SP Actions）
* 警车与铁腕的重击（`Car_Normal_attackHeavy`）与 S 技并非空中悬停变身，而是人形向前滑铲突刺。严禁在此类动作中误套用直升机类的 `SetMode(false)` 隐藏机器人网格，战斗动作全程必须保持纯净的人形姿态。

### 11.9 Kabam RAOE 3 通道自发光核爆陷阱与 `ContactShadow` 隔离铁律（White Supernova Fix）
* **陷阱现象**：实机展厅与战斗中角色变成一个**刺眼的纯白色巨型发光剪影**（仅可见白色人形轮廓光晕），UI、动作和数值一切正常但材质完全过曝白化。
* **三大精准根因**：
  1. **误把 3 通道 `RAOE` 当成 4 通道 `RGBA` 打包，金属度漏入蓝通道变成全身自发光**：
     Kabam `_pbr_composite_tex`（`RAOE`）为严格 **3 通道 RGB 贴图**（**R = Roughness 粗糙度、G = AO、B = Emissive 自发光蒙版**，而**金属度在 `_normal_tex` 的 `NM.B` 中**）。若错误地以 RGBA 四通道方式将 `Metallic = 50` 塞进第 3 通道（B）而将真正的 Emissive 放在第 4 通道（Alpha），随后 `.convert("RGB")` 会直接丢弃 Alpha，把 **`B = 50/255 ≈ 0.196` 喂给着色器当作全身 100% 像素的自发光系数**！叠加 `_emissive_overbright_range = 45.0`，全身产生 $8.8\times$ HDR 过曝核爆白光！
  2. **颜色阈值误伤彩色装甲烤漆**：仅用泛泛的高蓝/高红阈值生成自发光，会误将铁腕肩部、翅膀、小腿大面积蓝色装甲与红条刷涂成灯泡。
  3. **误覆写 `ContactShadowB` 脚底阴影贴图**：`ContactShadowA/B` 被预制体 `MonoBehaviour.TextureHip / TextureFoot` 引用作为角色地面接触阴影，严禁借用其 PathID 存放载具 RAOE！
* **修正铁律**：
  1. `RAOE` 必须严格生成 **`RGB` 3 通道**：`R = Roughness`、`G = AO`、`B = Emissive`（**非发光装甲与白/蓝车漆 `B` 必须严格为 `0`！仅眼眸、小灯带与警灯为非零，且全局非零像素占比 $< 2\%$**）；
  2. 独立制作两套法线：**`_NM_unity.png`**（`B=Nz≈255` 专供 Unity Editor `Standard` 预览），**`_NM.png`**（`B=Metallic`，高光白/蓝车漆仅 `14~16`，深色金属骨架 `95~110` 专供真机 Kabam 着色器）；
  3. 当母体武器（`wpns_RAOE`）仍需保留时，**严禁覆写 `ContactShadowB`**，应将载具 `512x512` RAOE 嵌入 `main_tform_misc_RAOE` 未使用的右下角空白象限（OpenGL UV `U∈[0.75, 1.0], V∈[0.0, 0.25]`），并在载具材质 `_pbr_composite_tex` 上配置 `Scale=(0.25, 0.25), Offset=(0.75, 0.0)`；
  4. 对于明白色卡通烤漆角色（原图漫反射 `p95=255`），`Material._Color` 与 `_base_col` 宜控制在 `0.65~0.68`、`_emissive_overbright_range ≈ 18.0`，防止高光裁剪吞噬面部雕塑与板件刻线。

### 11.10 进对战瞬秒闪退（`Matinee` 根节点改名禁忌）与艳蓝色烤漆 `NM.B=0` 校准
* **故障现象 1（进对战加载阶段黑屏/弹窗退出）**：展厅一切正常，点击进入战斗在场景加载完毕瞬间触发 `NullReferenceException: PlayMecanimAnimationEvent.RestoreControllerAnimClipIfNeeded()`（由 `MatineeStage.PreInitializeMatinee` 调起）。
* **根本溯源**：
  1. 含 `PlayMecanimAnimationEvent` 轨迹（如警车 `Matinee_Prowl_Special03`、`Arcee` SP3）的过场数据 `jSONData` 中硬编码了按名称查找的路径前缀（例如 `transformed|Hips|Reference|character_model|Prowl_GS_Deluxe2016|Actor0_locator`）。
  2. 一旦在 `generate_*_bundle.py` 中将预制体 Root `GameObject.m_Name` 从母体名（`Prowl_GS_Deluxe2016` / `Prowl_GS_Deluxe2016_lw`）改成 `<new_bot>`，战斗初始化绑定 `Matinee` 时就找不到该子节点，导致 `_animator == null`，进战清零重置阶段即刻崩溃！
  3. 同时，构建真机包必须直接以纯净官方原始 Bundle 为母体，禁止使用 Unity 编辑器调试阶段克隆注入额外剪辑、撑大 `m_Container` 却未更新 `m_PreloadTable` 的临时 `*_anims_registered.assetbundle`。
* **根治铁律**：
  1. 仅重映射 `AssetBundle.m_Container` 中的 `.prefab` 虚拟资源路径键名（`assets/bundles/characters/merged/<new_bot>/<new_bot>.prefab`），**绝对保留母体 Root `GameObject.m_Name` 不改名**（对齐艾丽塔保留 `Arcee_GS_Deluxe2014`、袭击保留 `IronHide_Cin_ROTF`）；
  2. 切换胜利姿势可直接借 Stage：将 `PlayerReferences.VictoryStagePrefab` 重定向至 `TFormStage_Brute_Victory`（`-902189099669460623`），并在战斗 AOC 与 `m_PreloadTable` 中同步替换为通天晓胜利剪辑；
  3. 同步在 `Server/sp3_timings.json` 添加动作与道具区间，并调用 `gamedata.export_bot_info_header()` 生成 `tools/nativehook/bot_info.h`，补齐 `crit_damage` 与 `SP3` 形态切换时机。
* **故障现象 2（蓝色变暗蓝 + 前臂红蓝警灯发白）**：若仅按灰度亮度判断金属度，低亮度高饱和度的宝蓝/青灰警车车漆会被误判为金属（`NM.B=110`）并在暗背景展厅中被压成暗海军蓝；而前臂红蓝大色块自发光给 `100` 会在 HDR Bloom 下过曝发白。
* **视觉修正规范**：加入 HSV 饱和度判据，凡彩色烤漆与白色装甲 `NM.B` 必须强制为 `0`（纯电介质），仅中性深灰（`sat < 0.22`）机械骨架保留 `85~95`；在漫反射先做轻量饱和度提亮与白区柔顶限幅（`max≈238`），材质球保留 `_base_col = 1.0`；前臂与车顶红蓝大块警灯给 `RAOE.B = 8~20` 微自发光即可保色防白化。

### 11.11 载具等比缩放、碎面焊接与统一 `CenterBackCarFront` 绑定铁律（Vehicle Uniform Scale & Weld Gate）
* **故障现象**：载具车轮呈扁平椭圆（横向拉长）、车身纵向扁平；车灯、引擎盖与车门出现碎裂暗斑、锐利对角反光条纹以及金属箔般镜面反光，且警灯在真机 HDR 过曝发白。
* **根本溯源**：
  1. **非均匀缩放毁灭圆轮**：若强行用 `scale = (1.0, 1.45, 1.07)` 将短轴距皮卡拉伸对齐跑车轴距，会把原本 `1:1` 的正圆车胎拉成 `1.35:1` 椭圆；
  2. **第三方提取 `.obj` 先天碎裂与法线倒置**：移动手游提取的载具 `.obj` 常含数百个未焊接孤立微面片（铁腕载具高达 `478` 块碎面）、向内包裹的多边形绕序（`poly.n < 0`）与相反朝外顶点法线（`loop.n > 0`），分拆平滑后碎裂加剧，导致相邻三角面产生 $180^\circ$ 对立阴影；
  3. **多材质子网格 UV Atlas 错位与过曝 Emissive**：载具 `Mat 8471270994157717165` 的 `_emissive_overbright_range = 16.0`，若 `RAOE.B = 65`（$4.08\times$ HDR）会将红/青警灯洗成粉白色；而 Unity 检查场景左侧官方警车若漏配 `3` 个子网格材质与 `(1, 0.5) / (0, 0.5)` UV 偏移也会大面积花屏。
* **铁律规范**：
  1. **焊接优先 + 清零旧裂法线**：在 Blender 分离车轮前必须先执行 `bmesh.ops.remove_doubles(bm, dist=0.0002)`（保留 Loop UV 不变）将碎面焊合为少量清晰部件，清除破损自定义法线，重算向外法线并启用 `Auto Smooth`（约 $38^\circ$ / `0.66 rad`）让弯角平滑、平面锐利；
  2. **100% 等比缩放 + 刚性骨绑定 + +Z 正前朝向校验**：载具必须使用等比缩放（`s, s, s`，如 `1.18`）维持正圆轮胎与天然比例；车体及 4 个车轮统一全权重绑定至 `CenterBackCarFront`；旋转落地后须确保车头位于 Blender `+Y`（Unity `+Z` 正前方，与 Prowl `CenterBackCarFront`、`WheeFrontlLeft` 的 `restZ > 0` 一致，否则重击冲锋 `Car_Prowl_Normal_attackHeavy_transformed` 会倒车撞击），并在预览台禁用任何视觉绕 Y 轴 `180°` 临时偏置。
  3. **统一压缩前纹理清污与自发光定标**：将同步后的漫反射贴图清除低模烘焙残留的车顶灰污，纯白/宝蓝车漆保持 `NM.B <= 10`，将写入统一 `main_tform_misc_RAOE` 右下角象限 `[1536:2048, 1536:2048]` 内的载具 `RAOE.B` 限幅到 `<= 22`（防过曝），并在修改 `cha_strongarm_vh_tform_misc_RAOE.png` 后**务必同步刷新统一图集右下象限**再重合成 `.assetbundle`。

### 11.12 Y/Z 轴交换奇偶性护栏与 Unity Mesh `.asset` 持久化铁律（Det=-1 Winding & Clear-Setter Gate）
* **故障现象**：模型在 Game/Unity 窗口或手机中外表面半透明剔除，或者虽然外表面可见但受光面极度暗沉、呈反向高光（与官方角色同向均值 `+0.83` 相反，`fn · vn ≈ -0.80 ~ -0.90`）。
* **根本溯源**：
  1. **轴交换行列式为 `-1` 的法线陷阱**：将 Blender 坐标 `(x, y, z)` 映射为 `(x, z, y)` 时变换行列式 $\det = -1$。若未对三角形索引反转 `(t0, t1, t2) -> (t0, t2, t1)` 且未将切线分量 `.w` 取反为 `-t.w`，就会反转正面绕序；当原始模型凑巧本来绕序反了时，“负负得正”会让模型不被剔除却把顶点法线 `vn` 留在模型**内部**，酿成正面对光变黑、背面异常亮起的鬼影效果；
  2. **`EditorUtility.CopySerialized` 序列化 Mesh 静默失灵**：在 Unity 2020 Editor 中对运行时 `new Mesh()` 调用 `EditorUtility.CopySerialized(built, existing)` 无法可靠覆写 `m_VertexData` 与 `m_IndexBuffer` 缓冲区，导致旧版顶点与新版索引混杂甚至撕裂爆炸。
* **验收门禁**：
  1. **Blender 出厂必为朝外正法线**（人形直接 `reverse_faces`，载具焊接后 `recalc_face_normals`），随后 Unity 导入脚本在 `(x, z, y)` 与 `(t.x, t.z, t.y, -t.w)` 后显式校验 $\sum \text{Cross}(p_1 - p_0, p_2 - p_0) \cdot n_0 > 0$（必要时翻转三角形），直至用解析脚本实测 `fn · vn > +0.85` 且 `+X` 外侧面 `fn.x > 0` 与 `vn.x > 0` 双正对齐；
  2. **更新现有 `.asset` Mesh 资产**时严禁 `CopySerialized`，必须调用 `existing.Clear(false)` 后逐项赋值 `.vertices`、`.normals`、`.tangents`、`.uv`、`.boneWeights`、`.bindposes`、`.SetTriangles()` 并 `EditorUtility.SetDirty` + `AssetDatabase.SaveAssets()`；更新贴图/Mesh 后务必重新导出 `strongarm_mesh.assetbundle` 与 `strongarm_gs.assetbundle`。

### 11.13 手臂外展角真实关节测算、三指节原始权重保真与拇指前向 Rest-Pose 对齐铁律（Arm Flare, 30-Finger Rig & Thumb Align）
* **故障现象**：
  1. 角色双臂明显向内收紧，手腕直接怼入大腿/膝盖护甲（LeftHand 位于 `X=+0.87m` 内侧穿模），而官方 Prowl 双臂自然微张外撇；
  2. 战斗或待机时五指僵硬笔直不会握拳；
  3. 开启原始多指节权重后，左右前臂外侧白色袖口壁出现黑色三角形穿模尖刺（在 `Prefight_Tactical_idle` 与 `jab_L` 中尤为明显）。
* **根本溯源**：
  1. **Submesh 命名错位陷阱（`hand_geo` 実為大臂）**：外部 Maya FBX 中名为 `bot:hand_geo_L` 的子网权重全绑在 `bot:jt_shoulder_L`，实则是上臂外壳而非手掌；拿它当手腕重心反推手臂夹角会错算约 $12^\circ\sim14^\circ$ 导致手臂反向内扣。必须直接读取 `orig_arm.data.bones["bot:jt_shoulder_L/R"].head_local` 到 `"bot:jt_wrist_L/R"].head_local` 的真实骨骼矢量来旋转手臂，将 A-Pose `50.33°` 对齐至约 **`+11.5°` 自然外展角**；
  2. **子网质心一刀切抹杀 30 根指骨**：早期粗粒度子网重绑会清空 `palm_geo` 顶点组并统一写成 `LeftHand/RightHand=1.0`，直接丢掉原模型自带的全部 `jt_thumb1..3`、`index1..3`、`middle1..3`、`ring1..3`、`pinky1..3`（共 30 根三指节权重）；改为 `MAYA_TO_PROWL_BONE` 原生顶点权重 1:1 映射，即可无损继承官方 `Avatar00` 全套握拳、张手与武器动作；
  3. **拇指默认朝向与官方 `Avatar00` 绑定态垂直正交**：官方 Prowl `Avatar00` 的 `LeftHandThumb1..3` 静止朝向水平正前方（Unity `+Z` / Blender `+Y`），动画剪辑从该基准向前下方收拢握拳；而第三方模型拇指静止时垂直朝下（Blender `-Z`，夹角差约 $80^\circ\sim83^\circ$），直接套用 Prowl 曲拳增量会让拇指逆向翻折约 $160^\circ$，从腕内直刺并贯穿前臂白色外墙。此外，腕部防脱袖套锚定（`v.co.z > 4.34` 渐混至 `ForeArm`）若不排除含拇指权重的顶点（`w_thumb < 0.05`），会把拇指根死锁到前臂引发拉扯。
* **铁律规范**：
  1. **真实骨骼起止点定角**：测算臂展一律使用骨骼 `jt_shoulder` -> `jt_wrist` 真实关节点，以肩关节为轴心精确调至 `+11.5°` 外展，并通过包含全指骨组名匹配收集左/右整臂子网（含护甲与 15 根指节关联网格）；
  2. **原生权重 1:1 映射 + 腕袖隔离**：保留 `palm_geo` 全部 30 根指骨三指节平滑权重；仅对非手指/非拇指纯袖领顶点在袖口内侧做 `ForeArm` 渐变锚定；
  3. **拇指 Rest-Pose 前向校准**：依据 `Thumb` 权重平滑围绕拇指根枢轴将垂直朝下的原始拇指前旋约 $+82^\circ$ 对齐至水平 `+Y`（Matching `Avatar00`），重打包 `strongarm_mesh.assetbundle` 与 `strongarm_gs.assetbundle` 后，务必在 Unity 预览台实际驱动 `PlayableGraph + Avatar00`（`Prefight_Tactical_idle` 与 `tactical_normal_attacklight_01_jab_L`）并截图确认前臂零黑刺、手部无穿膝且拳头握紧自然。

### 11.14 三变金刚（闪电 Blitzwing）双载具单骨 `COG` 逆矩阵绑定与 16 字节顶点流对齐铁律
* **故障现象**：
  1. 坦克网格（`6645` 顶点）在展厅和战斗中完全隐形，而相同流程导出的喷气机网格（`6330` 顶点）却能显示；
  2. 将载具顶点在 `Stream 0` 中预旋转至 Unity 正向直立（`+Y` 朝上贴地、`+Z` 朝前）并将 `COG` 的 `m_BindPose[0]` 设为单位矩阵 `Identity` 后，进游戏载具却侧翻 $90^\circ$ 且车头朝向 `-X`；
  3. 喷气机重击（借用 Ramjet `move_heavy_ramjet_donut`）只在地面平移，不飞升空大回环，且导致坦克重击无法开炮。
* **根本溯源**：
  1. **奇数顶点数触发 Unity `m_VertexData` 16 字节流对齐偏移**：Unity 对每个顶点流（Stream 0: `40B/v`，Stream 1: `8B/v`，Stream 2: `4B/v`）起始地址强制按 **16 字节对齐（`(vcount * stride + 15) & ~15`）**。`6330` 为偶数，`6330 * 40` 和 `6330 * 8` 均为 16 的倍数；而坦克 `6645` 为奇数，Stream 0 填充 8 字节（`265808`）、Stream 1 填充 8 字节（`53168`），Stream 2 真实偏移为 `318976` 而非 `6645 * 48 = 318960`。少算 16 字节导致最后 4 个顶点保留了 `boneIndex = 20`，在单骨骼 SMR（`m_Bones.size() == 1`）上越界产生 `NaN` 被整网剔除；
  2. **`_transformed` 动画剪辑恒定覆写 `Reference/COG` 局部旋转**：所有官方载具动画每帧都会把 `Reference/COG`（Avatar TOS Hash = **`239972378`**）的 `localRotation` 设为 $q = (0.5, 0.5, -0.5, -0.5)$（矩阵 $M_{\text{tf}\leftarrow\text{COG}}$ 的 $e_{02}=-1, e_{10}=1, e_{21}=-1$）。若 `BindPose[0] = I_4`，已转正的顶点会被 $M_{\text{tf}\leftarrow\text{COG}}$ 强行侧翻；
  3. **飞行轨迹位于主骨骼动画且 `MoveSet` 存在 `_animStateName` 哈希冲突**：Ramjet 重击的三维升空回环轨迹烘焙在角色主 Animator 的 `Ramjet_Normal_attackHeavy`（`5:-8287216037977883126`）的 `Reference/Hips` 上，且若两个重击 MoveInfo 都设为 `"Base.HeavyAttack"`，后者会在 `MoveSet.LoadMoves()` 中覆盖前者。
* **铁律规范**：
  1. **16 字节对齐计算 Stream 偏移**：修改 `m_VertexData` 时一律使用 `s0 = (vcount * 40 + 15) & ~15`、`s1 = (vcount * 8 + 15) & ~15`、`stream2_off = s0 + s1`；
  2. **`Reference/COG` 逆矩阵 `BindPose`**：单骨绑定 `COG` 时，`m_BoneNameHashes` 必须设为 `[239972378]`，`m_BindPose[0]` 必须设为 $M_{\text{tf}\leftarrow\text{COG}}^{-1}$（`e01 = 1.0, e12 = -1.0, e20 = -1.0, e33 = 1.0`），并将 Prefab 中 `COG` 的 `m_LocalRotation` 同步设为 `(0.5, 0.5, -0.5, -0.5)`；
  3. **双载具同挂 `Hips` + `Base.Misc01` 分流**：在 `PropsController` 中移除 `staticCannon`/`mace`，将 `"transformed"`（坦克）与 `"transformed_2"`（飞机）统一挂载至 `"character_model/Reference/Hips"`（`RotationOffset = (0, -90, 90)`）；将 `Ramjet_Normal_attackHeavy` 绑入战斗 AOC 的 `char_misc_01` 槽位，将 `move_heavy_ramjet_donut` 注册为 `"Base.Misc01"`，并在 `hook.c` 的 `PlayerController.PlayAnimatorState` 中按形态动态分流 `"HeavyAttack"` 与 `"Misc01"`（详见 [`TRIPLE_CHANGER_ARCHITECTURE_GUIDE.md`](file:///e:/Agent/TFTF-blender/re_notes/TRIPLE_CHANGER_ARCHITECTURE_GUIDE.md) 第九节）。

### 11.15 三变金刚连环 SP3 混剪、粒子发射与接地校验铁律
* 闪电 `7.40s`（`222f`）连环三变 SP3 的完整工艺（风刃前半 + 三次 Hermite 过渡 + 汽车大师锚定后半、Unity `-batchmode` 按实测 `Hips` 反算双载具 `COG` 动画、`track_44` 与三网互斥显隐、清除母包粒子 `ClampVelocityModule` 死锁使子弹射出、砸地后 `Actor1` 下沉 `-14.0m` 瞬失及消除坦克 `+1.199m` 悬空偏置等七大实战避坑规范）详见 [`TRIPLE_CHANGER_ARCHITECTURE_GUIDE.md`](file:///e:/Agent/TFTF-blender/re_notes/TRIPLE_CHANGER_ARCHITECTURE_GUIDE.md) **第十节**。

### 11.16 第三方持械角色（史达 Star Saber）Unity HITL 握剑精调台、0.01x 外壳缩放泄露与 `CopySerialized` 刷盘失败铁律
* **故障现象**：
  1. 导出带独立手指骨（`Hand_R_1..9`）的 Unity HITL 调优 FBX 后，进入 Unity 一摆预设，右手几块手指竟集体飞到角色脚底与地面周围散落（`StarSaber.001` 包围盒被撑大），而 `RightHand` 节点处空空如也；
  2. 在 Unity HITL 场景中肉眼和 `BakeMesh()` 实测手指都已经弯进掌心并握住剑柄（`Live BakeMesh tip verts Y=[5.835, 6.152]`），但点击烘焙并跑真机 `FE_Idle` 渲染却发现右手手指依然笔直下垂未弯（磁盘上的 `.asset` 顶点仍停在 `Y=[5.168, 5.478]`），且无头渲染画面中混入了 HITL 原场景站在原地的静态角色残影。
* **三大精确根因**：
  1. **FBX 外层 `0.01x` 包装节点缩放泄露**：第三方手游 FBX（如《Transformers: Alliance》）骨架 `Bip001` 外往往包有一层父容器（如 `StarSaber_pbr`，`scale = (0.01, 0.01, 0.01), rot_x = 90°`）。脚本若在解绑 `mesh.parent = None` 之前直接用 `orig_arm.matrix_world @ b.head_local` 读取手指关节坐标，骨骼坐标会自带 `0.01x` 缩小并旋转倒地，掉在 `(0, 0, 0)` 原点地板上；而网格顶点仍处在半空 `Y ≈ 6.0m` 处。一旦对位于地板的枢轴施加上手腕旋转，手指网格就被以 6 米为半径甩到地面四周！
  2. **`EditorUtility.CopySerialized` 静默遗漏原生网格顶点流**：当 `BakeAndSaveGrip()` 使用 `EditorUtility.CopySerialized(combinedMesh, existing)` 覆写已存在的 `Mesh` `.asset` 时，Unity 2020.3 仅更新了 `m_LocalAABB` 等外围字段，并未可靠刷新 C++ 底层的 `m_VertexData` 原生字节流（即使调用 `SetDirty` + `SaveAssets` 也可能仍留旧顶点），导致磁盘 `cha_*_00.asset` 里保存的还是未弯曲的 Rest Pose！
  3. **左手坐标系 `Cross` 屈指符号陷阱与域重载覆盖手动微调**：
     * 在 Unity 左手坐标系中手算 `Vector3.Cross(fingerDown, worldInward)` 配合 `AngleAxis(+deg, axis)` 极易差一个负号把“向掌心内扣”变成“向手背外翻”；
     * `[ExecuteInEditMode]` 脚本若未在 `OnEnable()` 中同步 `prevCurlAll = curlAll` 与剑 Transform 缓存，Unity 每次代码域重载后 `Update()` 会判定滑块变更并把用户刚在 Scene 手动捏好的指节或剑位覆盖回旧值；
     * HITL 工程同时保留天火 15 根无用死手指骨（`RightHandIndex1..Pinky3`）会让 `RightHand` 层级混乱；验证脚本 `Verify*RealGameAnimator.cs` 若仅在 `!Application.isBatchMode` 时隐藏现场景根节点，从命令行 `OpenScene` 后调起验证仍会让场景里的 `StarSaber_Candidate` 与 `Stage Floor` 穿帮入镜。
* **可复用工程铁律**：
  1. **读取原模骨骼位置一律经 `mesh.matrix_local.inverted()`**：先用 `mesh.matrix_local.inverted() @ b.head_local` 把骨骼关节点变换到**未解绑时的原始网格局部空间**，再施加与网格完全一致的 `SCALE_FACTOR` 与 `ground_z_offset`；导出前在 Blender 重新导入 FBX 渲染对比张手与握拳，并校验所有指节头与对应顶点组质心距离 $< 0.05\text{m}$；
  2. **HITL 屈指轴必用 `Quaternion.FromToRotation` 零歧义直算**：
     ```csharp
     Quaternion q = Quaternion.FromToRotation(worldFrom.normalized, worldTo.normalized);
     q.ToAngleAxis(out float ang, out Vector3 worldAxis);
     if (ang < 0f) worldAxis = -worldAxis;
     Vector3 localAxis = Quaternion.Inverse(bone.rotation) * worldAxis.normalized;
     ```
     严禁在 Unity 左手坐标系手猜 `Cross` 符号；剑体旋转轴同样按 `swordMesh.bounds.size` 最长轴与 `FromToRotation` 对齐；
  3. **烘焙保存 Mesh 资产严禁用 `CopySerialized`，改用 `DeleteAsset + CreateAsset`（或 `Clear(false)` 逐字段赋值）并当场回读校验顶点**：在 `BakeAndSaveGrip()` 中先加载官方母体 SMR 的**权威 54 骨 `bones` 与 `bindposes`**（将 HITL 指骨 `Hand_R_*` 与剑网格 `100%` 刚性折叠映射至 `RightHand`），再用 `AssetDatabase.DeleteAsset(path)` + `AssetDatabase.CreateAsset(combinedMesh, path)` + `AssetDatabase.SaveAssets()` 落盘，随后立即从磁盘回读 `savedAsset.vertices[tipIdx]` 与 `Live BakeMesh` 比对确认误差 $= 0.000\text{mm}$；
  4. **HITL 调整台交互四大体验守则**：
     * 清除 `RightHand` 下母体死指骨仅保留真实受控骨（`Hand_R_1..9` + 剑子物体），剑 Pivot 居中于剑柄中点并锚定至左右指根中点掌心口袋；
     * `OnEnable()` 同步滑块旧值防止域重载覆盖手调姿态（仅当持久化版本号升级时重算内卷轴并保护剑 Transform）；
     * `OnSceneGUI` 为指骨与剑柄绘制彩色球体与骨连线，且把**【💾 烘焙并保存】绿色按钮置顶于 Inspector 最上方 + 挂载顶部 `TFTF/` 菜单项**（避免用户选中剑或指骨时找不到宿主身上的按钮）；
     * 验证脚本在 `try/finally` 中无条件临时隐藏当前已加载场景全部 `RootGameObjects`（不区分是否 `isBatchMode`），且每次修改 C# 后用批处理日志与回读图片 `read_file` 双重验收。

### 11.17 《Transformers: Alliance》系列模具 9 骨合并手指防崩铁律、默认载具轨道与纹理 `RGBA` 预乘清零陷阱
* **适用范围**：所有源自《Transformers: Alliance》的手游模具（如史达 Star Saber，共同特征为 `Bip001` 骨架 + 外层 `0.01x` `*_pbr` 父容器 + `Hand_L/R_1..9` 指骨命名 + `Tx_*_D/N/S.png` 贴图集）。
* **四大核心暗坑与根因**：
  1. **非 5 指对称的“3 分支 × 3 节 = 9 骨”合并拓扑（直接硬绑母体 15 根指骨必崩）**：
     * 不同于 UE3/FOC（双节 5 指）或 Maya 标准 30 指骨（`Thumb/Index/Middle/Ring/Pinky 1..3`），Alliance 模具每只手仅有 **`1` 根掌骨 + `9` 根跳跃编号指骨**，真实拓扑分工为：
       * 掌骨：`Dummy_hand_01`（左）/ `Dummy_hand_002`（右）
       * 大拇指 3 节：`Hand_L/R_1 -> 4 -> 5`
       * 食指 3 节：`Hand_L/R_2 -> 6 -> 7`
       * **中指+无名指+小指“三指合一”3 节**：`Hand_L/R_3 -> 8 -> 9`
     * **致命踩坑**：若按常规 5 指角色习惯把 `Hand_*_1..9` 直接一对一映射去驱动母体 `LeftHandThumb1..Pinky3`，不仅编号完全不连续，更因为 `Hand_*_3/8/9` 同时拖拽三根手指、且 Alliance 局部骨轴与 Kabam `Avatar` 固有静止轴正交/反向，进战斗或待机动画瞬间就会触发手指各指节**拧断、反向翻折与散架穿模**（“手指明显崩了”）。
  2. **源 FBX 默认激活载具动画轨道（一导入只剩飞机）**：
     * Alliance `StarSaber.fbx` 等原档把 `Bip001|vehicle_idle01_Garage|Base Layer` 等变形动作直接存为当前默认 Action；在 Blender/Unity 中不清理或未先清零 Pose/Action 直接看，只能看到变形后的载具而看不到人形，清动画前必须先 `animation_data_clear()` + 全骨复位或仅在提取载具时显式切回 `vehicle_idle` 并 `eval_mesh.to_mesh()` 烘出。
  3. **`0.01x` 外壳缩放与父子坐标空间错位**：
     * 同 §11.16，Alliance `*_pbr` 外包装自带 `scale=(0.01, 0.01, 0.01)` 与 `rot_x=90°`；任何指关节位置采集必须通过 **`mesh.matrix_local.inverted() @ b.head_local`** 转回未解绑网格局部空间，严禁直接用解绑前 `arm.matrix_world @ b.head_local`。
  4. **Alliance 贴图 `Tx_*_D.png` Alpha 全零预乘清黑与 `Tx_*_S.png` 通道错读**：
     * Alliance `Tx_*_D.png` 的 **Alpha 通道实为极窄眼部/眼罩自发光遮罩**（非眼部区域 `Alpha = 0`，眼区约占 `0.06%~0.10%`），而漫反射 RGB 眼区底色偏暗灰（`[48, 48, 48]`）；若使用 Pillow 对 `RGBA` 直接 `.resize(..., LANCZOS)`，LANCZOS 会把 `RGB × Alpha` 预乘，**瞬间把 99% 身体漫反射涂成纯黑 `[1.6, 1.6, 1.6]`**！
     * `Tx_*_S.png` 三通道语义：`R ≈ 金属/磨损高光`，`G ≈ 源粗糙度`，**`B = 极高质量烘焙环境光遮蔽 (AO)`**（而非金属度）；严禁从漫反射粗略按颜色（如“蓝色/金色”）提取 `RAOE.B` 自发光，否则会把全部蓝甲大腿/金甲胸口点亮成 HDR 过曝白光（`>10%`）。
  5. **3D 程序化无贴图阵营标（`Symbol_AB` / `Symbol_DC`）UV 采样脏噪与共面 Z-Fighting 撕裂陷阱**：
     * Alliance 模具的博派/狂派标志（如 `Symbol_AB.001`，530 面 826 顶点的独立立体浮雕）在原档中并未展平至机体 UV，而是挂载了 3ds Max 程序化纯色材质（`M_Symbol_AB` 纯红 + `M_Symbol_Black` 纯黑底托）；
     * **致命踩坑**：一旦直接合并进身体主网格 `cha_*_main` 并共用身体贴图，其未初始化的 UV（默认堆叠在 `[0.02..0.89, 0.03..0.98]`）会胡乱采样机体漫反射上的螺丝、暗部接缝与划痕噪点；且标志网格与胸部/肩甲挡板完全共面（$Y = -0.215$），在移动端深度缓冲精度下会触发极具破坏力的 **Z-Fighting 剧烈闪烁穿模与黑洞镂空撕裂**（呈现为“标志破破烂烂”）；
     * **标准解法（安全调色板隔离 + 法向微抬升）**：
       * 在身体主贴图 `cha_*_main_Diffuse.png`、`_RAOE.png`、`_Normal.png` 寻找空置 UV 孤岛（如 $U \in [0.35, 0.40], V \in [0.40, 0.45]$），分别烙印纯净的 **博派亮红**（Diff=`[215, 25, 28]`，RAOE=`[175, 255, 0]`，Norm=`[128, 128, 0]`）与 **炭黑底衬**（Diff=`[22, 22, 26]`，RAOE=`[160, 255, 0]`，Norm=`[128, 128, 40]`）；
       * 将阵营标立体几何的红面与黑面 UV 分别定向坍缩映射至这两个色块中心；
       * 将标志沿外法向（$-Y$ 方向）**整体微抬升 $3.6\text{mm}$（模型空间 $+0.015\text{m}$）**，彻底物理消除与肩甲底面的深度共面竞争，呈现博物馆级纯净立体的金属徽章。
  6. **对称型冷兵器（王者之剑/双刃阔剑）纵轴 90° 刀刃朝向纠正与 Unity 免二次调手重做机制**：
     * 史达王者之剑等重剑几何在模型局部空间中，局部 Z 轴为剑身纵深轴（$Z \in [-0.39, 6.86]$），剑格护手延展在 X 轴，双面刃口延展在 Y 轴；
     * 若人工在 Unity HITL 中微调握姿时，误将剑格顺着手掌贴合（导致宽面朝外、刃口向侧面），**切勿让用户重新打开 Unity 重调手指**；
     * 剑格与双刃具备 $180^\circ$ 双边几何对称性，只需在配置文件 `starsaber_grip_config.json` 中直接将 `swordLocalRotationEuler.z` 偏转 $+90^\circ$（由 $\approx 0^\circ$ 改为 $89.58^\circ$），并在 Unity 批处理脚本中调用 `studio.BakeAndSaveGrip()` 重新将武器顶点与手指顶点融合烘焙到 54 骨网格资产 `cha_jetfire_gs_leader2014_00.asset`，即可在 100% 保持用户已调好的完美手指屈度与握拳姿态的前提下，实现刀刃自然朝前、剑格横护拳面的标准实战握剑手位。
  7. **副手远程武器动态显隐系统（`PropsController` + Motormaster 左手射击）与武器材质图集共用规范（Off-Hand Dynamic Conjure & Atlas Sharing Standard）**：
     * **设计初衷与逻辑合理性**：持械角色（如史达右手持王者之剑）若继续借用天火的双手机枪动作进行远程攻击，会导致“一边右手持剑一边双手端枪”的视觉逻辑崩坏。合理的战斗逻辑应为：右手保持常驻持剑，远程攻击时由空闲的左手（`LeftHand`）动态变出激光步枪进行单手射击，击发完毕后步枪隐去恢复常态持剑。
     * **动态道具机制（`PropsController` 与 `PropMoveEvent`）**：
       * 远程枪械不可像常驻近战武器那样烘焙在机体网格中，必须作为独立 GameObject 挂载在手腕骨骼下（如 `gun` 挂载在 `LeftHand`），并通过预制体上的 `PropsController._props["gun"]` 进行纳管；
       * `PropsController` 中枪械道具配置：`InitFlags = 0`, `_startActive = False`, `_renderers = [{'m_FileID': 0, 'm_PathID': gun_smr_pid}]`。角色待机、走位与近战普通连招时枪械保持绝对隐形；
       * 当触发远程招式（借调自汽车大师 Motormaster 的 `move_attackRanged_handGun_left_XL_01..03B`）时，动作事件流中的 `PropMoveEvent` 会在开枪帧区间（Duration $d \approx 16\text{f}$）自动激活该渲染器，开枪完成后自动归隐。
     * **左手远程招式与动画剪辑嫁接**：
       * `moves.assetbundle` 中替换远程攻击动作 42/43/44 槽位为左手版本：
         * `move_attackRanged_handGun_left_XL_01` (PID: `6811001981586741581`)
         * `move_attackRanged_handGun_left_XL_02` (PID: `4776763212269214863`)
         * `move_attackRanged_handGun_left_XL_03B` (PID: `-4795991277224341066`)
       * `FIGHT_AOC` 中将对应的 51/52/53 剪辑槽位重定向至 `character_anim_procedural.assetbundle` 中的左手开枪动作：
         * Slot 51: `handGun_L_attackRanged_01` (PID: `-3948795660449728024`, FileID=2)
         * Slot 52: `handGun_L_attackRanged_02` (PID: `6078334979657561662`, FileID=2)
         * Slot 53: `handGun_L_attackRanged_03_B` (PID: `8599663582438923052`, FileID=2)
     * **武器贴图零开销图集拼合（$U \in [0.5, 1.0]$ Atlas Sharing）**：
       * 近战常驻剑在 `cha_*_wpns_*` 贴图集（512x512）中通常仅占用左半区（$U \in [0.0, 0.5]$）；
       * 将 Alliance 原生激光步枪（`Tx_StarSaberGun_D/N/S.png`，256x256）缩放至 256x512 并拼入武器贴图右半区（$X \in [256, 512]$），步枪网格 UV 统一施加线性映射 $U' = 0.5 + 0.5U$；
       * 如此近战王者之剑与远程激光步枪 **100% 共享唯一的 `cha_*_wpns` Kabam 材质球**（`MAT_WPNS_PID`），无需在母体预制体中引入任何额外材质定义或增加 DrawCall。
     * **枪体层级重父化与汽车大师（Motormaster）原生挂载点标准**：
       * 天火母壳的 `gun` 原挂载在 `RightHand` 下，左手开枪必须在两个预制体（正常版与 `_lw` 版）中将其父节点重定向到 `LeftHand`（更新 `RightHand.m_Children` 与 `LeftHand.m_Children`）；
        * **PropsController 运行时强制覆写铁律（PropsController Runtime Reset Rule，核心物理根因）**：
          * 游戏启动及战前初始化时，`PropsController.InitProps()` 会严格依据自身 `_props["gun"]` 中的 `RootPath`（字符串骨骼全路径）将道具 `_instance` 动态 Re-parent 挂载到目标骨骼，并将其 `localPosition` 强制覆写为 `PositionOffset`、`localEulerAngles` 强制覆写为 `RotationOffset`！
          * 若仅在预制体层级中修改了 Transform，而未同步更新 `PropsController`：`RootPath` 仍为母壳的 `.../RightHand`，且 `PositionOffset = (0,0,0)`，游戏在运行时将无视 Transform 设置，把枪重新挂回右手（臀部位置），导致在游戏实机中枪体永远停留在右手/腰际下方悬空！
          * **必须同步更新 PropsController**：
            * `RootPath = "character_model/Reference/Hips/Spine/Spine1/LeftShoulder/LeftArm/LeftArmRoll/LeftForeArm/LeftForeArmRoll/LeftHand"`；
            * `PositionOffset = {"x": -1.0465, "y": -0.8073, "z": 2.5779}`；
            * `RotationOffset = {"x": 0.0, "y": -90.0, "z": 0.0}`；
            * `Scale = {"x": 1.0, "y": 1.0, "z": 1.0}`。
       * **左手持枪坐标系黄金基准（Motormaster Donor Truth）**：
         * `LeftHand` 下的 `gun` 节点 Transform 标准姿态：`LocalPosition = (-1.0465, -0.8073, 2.5779)`（以 $0.04\text{mm}$ 精度严丝合缝嵌入左掌心挂载点 `LeftProp`），`LocalRotation = (0.0, -0.707107, 0.0, 0.707107)`（Euler $Y = -90^\circ$ 前倾使枪管正对敌人）；
         * 挂载在 `gun` 下的步枪子网格 Transform 具有固定的 $Z$ 轴 $-90^\circ$ 偏转：`LocalPosition = (-1.04534, 0.30061, 1.47442)`，`LocalRotation = (0.0, 0.0, -0.707106, 0.707107)`；
         * 在网格局部空间中，$-Y$ 轴为枪管正前方、$-Z$ 轴为握把下沿方向、$+Z$ 轴为枪身顶部导轨、$X$ 轴为枪身横宽；
         * 提取 `StarSaberGun_R` 时通过 Blender 等比放大 $4.0\times$（使包围盒与汽车大师重枪 $x=0.406, y=2.943, z=0.873$ 严丝合缝匹配），对齐握把中心至 $(0.0001, 0.4582, -1.9340)$，导出 FBX 时使用 `axis_forward='Y', axis_up='Z'`，并设置枪口 `Reference` 节点为 `LocalPosition = (-0.599203, 0.297155, 0.0)`，`LocalRotation = (0, 0, -0.707107, 0.707107)`；
         * 此标准彻底根除了“步枪斜插在左肩后方反向朝天”的几何翻转缺陷，使枪管笔直指向正前方锁定敌人。
   8. **副手远程招式子弹预制体匹配、命中伤害判定与汽车大师重型枪声音效注入铁律（Ranged Projectile Pool Mapping, Hit Reaction & Motormaster Audio FSB5 Injection）**：
      * **子弹实体缺失与不掉血根因（Projectile Pool Mismatch）**：
        * 汽车大师的左手远程招式 `move_attackRanged_handGun_left_XL_01..03B` 在击发帧触发 `ProjectileMoveEvent`，事件内部硬编码要求发射名为 `"projectile_optimus_bullet"` 的激光子弹实体；
        * 母体（如天火）Bundle 内部原对象池和 `PrefabList` 只有 `projectile_jetfire_bullet`，引擎在子弹池中通过字符串查找 `"projectile_optimus_bullet"` 失败，`SpawnProjectile` 返回 NULL，导致**屏幕上既不生成飞行的红光/激光弹丸，敌人也不会触发任何受击动画与伤害判定**（“没射出子弹，敌人也没中枪”）；
        * **标准根治解法**：在母壳 Bundle 中将现有的子弹 GameObject（PID `-3806194776990344199`）直接更名为 `"projectile_optimus_bullet"`，并将其 `MoveSet` 重新挂载/重定向为标准激光弹招式：
          * `fire` $\rightarrow$ `move_optimus_bullet_fire` (`6337232768847846927`, FileID=3)
          * `explode` $\rightarrow$ `move_optimus_bullet_explode` (`98785653677070406`, FileID=3)
          * `explode_special` $\rightarrow$ `move_optimus_bullet_explode_special` (`182607865359928388`, FileID=3)
          * 并在其 `Projectile` 组件上配置 `CollisionPointOffset = {"x": 0, "y": 0, "z": 3.0}`，确保子弹飞出时具有完整的碰撞体并精准命中敌人触发真实受击硬直与扣血；
          * 角色预制体上的 `PrefabList` 组件将该 PID 注册在 `m_Prefabs` 中（Amount=2），为战斗提供即插即用的对象池。
      * **开枪音效软弱无力根因与正统 FSB5 音频注入（Gunshot Audio Injection）**：
        * 天火母体的 `CharacterAudio._events["gen_projectile_fire"]` 默认指向 `jetfire_projectile_fire`，其对应的 4 个 AudioClip 采用的是天火原装的细声滋水枪音效（时长仅 0.5s~0.8s，单薄无威慑力）；
        * **标准根治解法**：
          * 从全局 `character_audio_procedural.assetbundle` 中提取汽车大师/擎天柱正统重型枪械击发音频样本（`optimus_prime_gs_projectile_fire_a..d`，每个 21,984 字节，时长 2.664s，FSB5 Vorbis 音频流）；
          * 将这 4 段 FSB5 数据直接追加写进史达 Bundle 的 `.resource` 二进制流末尾（+87,936 字节）；
          * 回写修正 `jetfire_projectile_fire_1..4` 的 `m_Resource` Offset 与 Size，并将 `m_Length` 设为 `2.664s`；
          * 保留 `CharacterAudio._events["gen_projectile_fire"] -> "jetfire_projectile_fire"`。开枪瞬间即可爆发出汽车大师浑厚霸气的重型爆鸣射击声！
   9. **红光激光粒子束与爆破火花缺失根因与预制体池双层级纳管铁律（Projectile PrefabList Dual-Registration Rule）**：
      * **视觉缺失现象**：实机测试中虽然开枪音效震撼、敌人扣血硬直，但从枪口到敌人之间没有飞行的红色激光束，击中敌人时也没有爆破火花；
      * **根因复盘**：
        * 汽车大师激光子弹依赖两个核心粒子预制体：`fx_p_red_projectile`（飞行光束粒子，PID `-6715103446334267986`）与 `fx_p_red_projectile_impact`（击中爆炸粒子，PID `-8062247508178286595`）；
        * 仅在子弹 GameObject 的 `PrefabList`（PID `7976934786116503278`）中配置这两项仍不够，因为 Unity 战斗场景的全局对象池管理器在战前只会扫描并实例化**角色根节点预制体上的 `PrefabList`（PID `9200960997345802874`）**；
        * 若角色根预制体的 `PrefabList` 缺少这两项粒子或子弹本身，对象池 `PrefabPool` 无法在战斗初始化时完成预热缓存，导致运行时 `SpawnParticle` 静默失败；
      * **标准解法**：在母壳重构脚本中，将 `projectile_optimus_bullet`、`fx_p_red_projectile`、`fx_p_red_projectile_impact` **同时注册进子弹与角色根节点这两层 `PrefabList`**，彻底激活完整的红色激光弹道与爆鸣命中火花。
   10. **SP3 电影化必杀技 Matinee 轨道节点名强绑定与大剑/机体变形互斥隐显铁律（SP3 Cutscene Matinee Name Binding & Weapon Exclusion Rule）**：
       * **问题复盘**：在 SP3 连招测试中，进入大招动画后大剑悬空浮在半空不消失，或者飞机形态变成透明隐形；
       * **根因定位**：
         * SP3 电影级动画剪辑（如 `cin_sp3_jetfire_gs_01`）中的骨骼运动、网格显隐（Renderer `m_Enabled`）以及拖尾粒子发射（Trail FX），在 Unity Matinee / Animation 系统中是通过 **GameObject 的层级字符串全路径或节点名称严格绑定**的；
         * 母壳原装动画绑定的对象名为 `cha_jetfire_gs_leader2014_00`（人形）、`cha_jetfire_gs_leader2014_01`（载具）、`fx_r_trail_jetfire_gs`（喷气尾迹）；
         * 若随意重命名预制体层级内的 GameObject 为新角色名字，Matinee 轨道在动画第 0 帧触发时查找节点名失败，导致隐藏人形与显示飞机的曲线失效；
       * **标准解法**：
         * 保持 SP3 动画轨道关键 GameObject 的命名与母体动画曲线完全一致；
         * 由于王者之剑已在 §11.16 作为 SubMesh 1 烘焙进入 `_00` 网格中，因此当 SP3 轨道关停 `_00` 的 SkinnedMeshRenderer 时，王者之剑会伴随人形身体自然、完美地隐去，随后战机 `_01` 正常亮起变出飞行动作，实现零穿帮的纯正原生级变形体验。
   11. **左手持枪微调的局部坐标轴向投影陷阱（LeftHand Local Axis Mapping Precision）**：
       * **现象**：用户在微调左手握枪高低时，多次调整 $Y$ 轴坐标却发现实机中枪体完全没有上下移动；
       * **根因**：`LeftHand` 手腕骨骼经过人体工学摆姿后，其局部坐标系存在大幅欧拉角偏转。在手掌坐标系中，垂直于掌心平面的法向轴实际上是 **局部 $X$ 轴**，而非直觉上的世界 $Y$ 轴；
       * **标准定位数值**：将枪身在 `LeftHand` 下的 `LocalPosition.x` 从原始 `-1.0465` 调升至 `-0.8000`（偏移量 $\Delta X = +0.2465\text{m}$），恰好克服手掌空隙，使枪柄精准平稳地卡在手心横纹上方；同时必须同步回写 `PropsController._props["gun"].PositionOffset.x = -0.8000`，杜绝运行时覆盖。
   12. **多 SubMesh 网格资产跨版本还原的“精度污染”与分流拼接铁律（Multi-SubMesh Buffer Splicing Standard）**：
       * **严重踩坑复盘**：为了将王者之剑的角度恢复到平直角度，若通过脚本直接用旧 Commit（如 `6f315e6`）的完整 `00` 网格覆盖当前 Bundle，会引发极其隐蔽的“修复倒退”惨剧：
         * 旧 Commit 虽然具有正确的平直剑身（SubMesh 1），但它是在**胸口立体标志修复之前提交的**；
         * 粗暴整件替换导致 SubMesh 0（身体与徽章）中已做好的 828 个顶点 $+0.015\text{m}$ 法向抬升与纯净安全调色板映射被无差别抹除，重新引发严重的共面 Z-Fighting 撕裂噪点！
       * **标准解法（Stream 0 / Stream 1 顶点分流切片拼接）**：
         * 对于包含多个 SubMesh 的复杂网格资产，任何单部件姿态或几何回滚**严禁整件覆盖**，必须采用二进制切片拼接：
           * `Stream 0`（坐标/法线/切线）：前 21,929 顶点（SubMesh 0）取自已修复标志版，后 1,316 顶点（SubMesh 1）取自平直剑身版；
           * `Stream 1`（UV 坐标）：前 21,929 顶点取自已修复标志版（保持纯净红/黑调色板），后 1,316 顶点取自平直剑身版；
           * `Stream 2`（骨骼权重）：保持两者一致的 54 骨蒙皮流；
           * `IndexBuffer` 与 SubMesh 0 AABB 保持不变，SubMesh 1 AABB 继承平直剑身包围盒；
         * 凭借这种显微镜级切片嫁接，可在瞬间同时兼得完美的平直握剑角度与毫无破损的纯净博派金属徽章。
* **Alliance 系列模具标准执行双轨铁律**：
  1. **左手 / 非持械手（默认 Track B 掌心刚性折叠）**：在自动化对齐脚本（如 `tools/starsaber/build_aligned_starsaber_robot.py`）中，将 `Dummy_hand_01`、`Hand_L_1..9` 全部权重安全折叠并入 **`LeftHand`**，保留原模雕塑级微合掌造型；整手随手腕刚性摆动，零撕裂风险；
  2. **需要握持武器之手（HITL 屈指 + 烘焙僵化合并回 `RightHand`）**：
     * 建调优工程时在 `RightHand` 下屏蔽母体 15 根死指骨，仅基于 `mesh.matrix_local.inverted()` 重建真实的 **`Hand_R_1->4->5` / `Hand_R_2->6->7` / `Hand_R_3->8->9`** 三条链；
     * 在 Unity HITL 工具中人工微调剑柄方位与手指内卷贴合度后，执行 **`BakeMesh()` 冻结顶点**并将手指顶点连同武器 Submesh 1 **100% 合并重绑回母体 `RightHand`**（`DeleteAsset + CreateAsset` 写入 54 骨 `.asset`），最终使游服内既具备完美实体握持姿势、又完全免疫官方指骨动画覆写导致的畸变；
     * 贴图构建脚本必须**先 `im.convert("RGB")` 与 `im.getchannel("A")` 拆离后再分别重采样**，严格限定 `RAOE.B` 仅点亮头部眼罩 ROI（`< 0.2%`），并使用 `sat < 0.22` 确保红/白/蓝/黄彩漆盔甲 `NM.B = 0`（纯电介质）。


### 11.18 飞标（Swoop）与飞行动物/鸟兽模具：Blender FBX 非单位 BindPose 缩放剥离大爆炸破局、原生 58 帧拍翅循环解构与胸口翼龙嘴火球重击
* **详见独立专题工程指南**：[`re_notes/BIRD_BEAST_TRANSFORMATION_PIPELINE.md`](file:///e:/Agent/TFTF-blender/re_notes/BIRD_BEAST_TRANSFORMATION_PIPELINE.md)
* **适用模具**：飞标（Swoop，`swoop_gs_deluxe2008`，科技系 `tech`）等借用喷气机/空军骨架的鸟形、飞龙形野兽金刚。
* **三大核心攻坚复盘与沉淀**：
  1. **Blender FBX 导入剥离 `Lcl Scaling != 1.0` 触发断头断喙大爆炸根治（FK 绝对矩阵重算）**：
     * 3ds Max 制作的模型常在 `bird_neck` (0.3366)、`bird_Head` (0.6236)、`beak` (0.4659) 等骨骼带有非单位缩放；
     * Blender `io_scene_fbx` 会将 EditBone 缩放强制置 1，但在应用动画或读取骨骼姿态时导致 BindMatrix 与局部变换脱节，子部件（如鸟嘴、长颈、翅膀）沿轴向飞脱数米之外；
     * **根本解法**：在 `tools/swoop/build_aligned_swoop_vh.py` 中直接解析 FBX 文本的 `Properties70["Lcl Scaling"]`，在纯 Python 中按正向运动学递归重算 $\mathbf{W}_{\text{rest}}$ 与 $\mathbf{W}_{\text{pose}}$，并进行局部线性混合蒙皮（LBS）顶点烘焙，彻底杜绝几何撕脱断裂，误差 $< 0.0001\text{mm}$。
  2. **翼龙原生 58 帧拍翅循环（`vehicle_idle01`）解构与喷气机 10 骨平滑映射**：
     * 将源模型自带的 58 帧双周波扑翼（内翼 $22.4^\circ$、外翼 $34.3^\circ$、下喙 $3.8^\circ$、爪子 $13.9^\circ$）精准映射到 Ramjet 喷气机的 10 根主要骨骼；
     * 翼膜连接处采用 50/50 线性渐变权重，消除折叠锐角；
     * 通过 Unity `BuildSwoopWingFlapClip()` 烘焙为标准 `AnimationClip` 注入 Car AOC，使载具悬停飞行充满生物扑翼生机感。
  3. **胸口翼龙嘴吐火重击（借用钢锁 `projectile_grimlock_fireball`）与跨包克隆序列化安全矩阵**：
     * 在飞标胸口上喙与下喙交汇处（Beak Tip）设立发射定位器 `joint_Torso/loc_mouth_flame`，在 `moves.assetbundle` 中将重击发射节点与事件重定向；
     * 跨包克隆 Prefab 严格遵循 `ORIGINAL_CHARACTER_CREATION_GUIDE.md` 铁律：`script_types` 必须按 `(FileID, PathID)` 严格升序排列并同步回写所有 `script_type_index`，全量更新 `m_PreloadTable` 与 `m_Container` 切片，动作总数强制断言 $\ge 945$。

### 11.19 横炮（Sideswipe ROTF）双刀刺客与反关节轮滑模具：3 指非对称手掌安全收敛、正面朝向确认门禁、跨角色直立待机（Necrotronus）反关节自适应、SP3 跨角色 Stage 借用载具变形三重齿轮与混合连招招式缝合
* **适用模具**：横炮（Sideswipe ROTF，`sideswipe_cin_rotf`，勇士系 `warr`）及所有反关节足部（Digitigrade / Wheel Piston）、异形手指（3 指 / 双刀手）、以及跨角色深度缝合 SP3/招式组合的变形金刚模具。
* **六大核心攻坚复盘、暗坑规避与沉淀**：
  1. **异形 3 指/双刀手与母体 15 指骨（5 指 × 3 节）的不一致处理（安全并指收敛方案）**：
     * **现象与痛点**：横炮 ROTF 电影风格模型每只手仅有 3 根粗大机械手指（拇指 + 食指 + 中指）及常驻前臂刀刃，而 TFTF 原版母壳（如路障）具有标准 15 根指骨（`Thumb/Index/Middle/Ring/Pinky 1..3`）。
     * **三大方案评估与结论**：
       * 方案 A（**主推收敛方案**）：主 3 指精准 1:1 映射至母壳 `Thumb1..3`、`Index1..3`、`Middle1..3`；母壳多余的 `Ring1..3` 与 `Pinky1..3` 不赋顶点权重（保持空置，手掌邻近过渡顶点权重安全并入 `Hand` 或与中指平滑过渡）。
       * 方案 B（拓扑补面切骨）：在 Blender 中为模型手动切割生成无名指与小拇指，工期漫长且极易破坏电影原模硬表面拓扑风格。
       * 方案 C（整手刚性折叠）：全部 3 指折叠至 `Hand`，损失手指在挥刀中的微动态。
     * **核心经验**：双刀刺客常驻手持臂刃，战斗中不需要五指独立握拳抓握细小道具；方案 A 既保留了 3 根主机械手指的灵活伸展，又完全避免了未映射骨骼造成的网格撕扯或反向翻折，实机表现极其自然。
  2. **Blender 姿态对齐与正面朝向确认门禁（Front/Back Orientation Gate）**：
     * **踩坑惨痛教训**：异形机械金刚（尤其是前后胸背皆挂载车壳、且下肢为反关节单轮对称结构的角色）在纯灰模或未贴图状态下，前后轮廓极具迷惑性（极易误将背部引擎/车顶挡板当成胸甲）。若在 Stage 1 骨骼对齐时误将模型背部对齐至母壳正面（180° 朝向逆转），后续所有权重绑定、动作测试和贴图都将全面报错，造成重大返工。
     * **强制门禁标准**：
       * 在 Blender 视口中，必须依据车灯、博派标志、面部细节严格确认正面（`-Y` 面向摄像机，`+Y` 为深度，`+Z` 为头部正上方）；
       * **必须在对齐完骨骼后、进入权重绑定前，先带材质渲染一张正面与 3/4 侧面全身高清图供人类用户核验确认**，确认无误后方可推进后续管线。
  3. **反关节机械腿（Digitigrade Wheel Legs）与跨角色站姿移植（Cross-Character Idle Stance Borrowing）**：
     * **现象与痛点**：横炮下肢为独特的反向双关节、后置活动液压连杆与单轮滑行结构。若直接沿用路障原版的战斗待机动作（`feral_normal_idle_02`），路障深蹲、前倾、大角度屈膝的恶犬姿势会导致横炮膝关节过度折叠，后侧液压连接杆被拉长至极端怪异的大角度斜向外伸，严重破坏机械美感与重心平衡。
     * **机制解法（Mecanim Humanoid 动作切片无损自适应）**：
       * TFTF 所有标准角色的战斗待机动作（Slot 00 `char_idle`）均为 Mecanim Humanoid 肌肉动作切片（Class ID 74 `AnimationClip`，`typeID: 95`）；
       * 从内克罗特隆（Necrotronus，`necrotronus_gs_kabam.assetbundle`）中克隆其专属直立待机动作 **`Prefight_Brawler_idle_Megatron`**（PID `-8455018533602519118`）；
       * 该动作的特征是双腿自然笔挺绷直站立、膝关节几乎不弯曲；
       * 仅重定向 Fight AOC 的 Slot 00（`char_idle`）以及 MatineeAOC 的 `Base.Idle`（StateHash `-1405706489`），**其余所有普攻、重击冲撞与特技技能保持不变**。横炮在战斗中立即呈现出双腿笔挺、高挑威严的轮滑刺客站姿，反关节连接杆平滑紧凑，视觉瑕疵彻底消除。
  4. **SP3 特技3 跨角色 Stage 借用与载具变形三大齿轮咬合铁律（Cross-Bot SP3 Cutscene & Vehicle Transformation Architecture）**：
     * **现象与痛点**：借用电影擎天柱 SP3（双形态 Stage 大招特写）后，横炮特写全程只有机器人形态，在特写镜头切到汽车飞撞时未变形为跑车（仍显示机器人）。
     * **根本原因与三重齿轮咬合机制**：
       1. **齿轮一：MatineeData 动画轨道骨骼网格实体名称失联（`FixupEntity` NULL）**：
          * 擎天柱原版 Stage 的 `MatineeData`（PID `8781936353626196161`）中，**Track 29**（机器人网格轨道）绑定的实体名称为 `cha_optimus_cin_tf_00`，**Track 06**（载具网格轨道）绑定的实体名称为 `cha_optimusprime_cin_tf_01`；
          * 横炮 Prefab 网格名称基于路障母壳为 `cha_barricade_cin_dotm_00` 与 `cha_barricade_cin_dotm_01`；
          * 运行时引擎 C# 层的 `FixupEntity()` 在尝试为轨道绑定 GameObject 时因名称不符返回 NULL（`FIXUP_UNBOUND`），导致在变形时间点机器人网格无法被隐藏、载具网格也无法显形；
          * **解法**：在 `MatineeData.jSONData` 中做全局字符串替换：`cha_optimus_cin_tf_00` $\to$ `cha_barricade_cin_dotm_00`，`cha_optimusprime_cin_tf_01` $\to$ `cha_barricade_cin_dotm_01`。
       2. **齿轮二：Car AOC Slot 63 载具变形动作切片必须精准绑定**：
          * 横炮的 Car AOC（`override_barricade_cin_dotm_car`，PID `9188181967379678347`）Slot 63（`Base.SpecialAttack03`）默认仍指向路障的载具动作，必须重定向至擎天柱的载具变形动作切片 `optimus_prime_attackSpecial_03_transformed`（FileID 5, PathID `-341215899653024`），否则载具在特写中无动画或定格。
       3. **齿轮三：NativeHook 运行时安全重映射双保险**：
          * 在 `tools/nativehook/hook.c` 的 `remap_track_for_redeco()` 中为横炮增加拦截规则，在底层动态拦截 Track 的 `entityFullId`，确保即使遇到未补丁的 Stage 资产，引擎也能自动重映射为当前角色的真实网格路径。
  5. **多角色动作混合缝合与打击手感定制标准（Hybrid Multi-Bot Moveset Stitching）**：
     * 为契合横炮作为“双刀刺客 + 高速轮滑”的独特格斗定位，采用了多位官方角色的动作精准混剪缝合：
       * **M2（中击2）**：黄豹 `cheetor_attackMedium_02`（前翻滚双刀下劈刺击）；
       * **S1（特技1）**：路障 `barricade_cin_attackSpecial_01`（疾速轮滑突进连击与重踢，纯肉搏无需外挂武器）；
       * **S2（特技2）**：阿尔茜 `Arcee_Normal_attackSpecial_02`（双臂战刃灵动疾速乱舞穿刺，纯肉搏无需外挂武器）；
       * **Heavy（重击）**：路障重击改轮滑前冲撞击（NativeHook `0xEA1090`，保留疾速冲锋打击感并禁用原版手炮发射）；
       * **S3（特技3）**：电影擎天柱 SP3（双形态 Stage 借用，拔刀斩切入 $\to$ 概念跑车飞撞 $\to$ 终结斩）；
       * **Victory（胜利姿态）**：漂移收刀入鞘胜利 Stage（双刀收拢入背气势特写）。
     * 混剪多角色动作时，必须通过 `tools/validate_port_gates.py` 严格校验各动作槽位 OriginalClip 与 OverrideClip 的 FileID/PathID 依赖链，确保所有被引用的动作切片在预加载表与依赖包（如 `moves`、`character_anim_procedural`）中 100% 解析成功。
  6. **Kabam PBR 单材质全局发光着色限制与多 SubMesh/多材质槽物理分离实战（Multi-Submesh Dual-Color Emissive & Metallic Lacquer Polish Protocol）**：
     * **核心机理与根本限制**：
       * Kabam `EB/Character/PBR` 着色器的发光计算公式为：
         $$\text{Emissive} = (\text{RAOE.B})^2 \times (\text{\_emissive\_intensity\_col.rgb})^2 \times \text{Overbright}$$
       * **关键限制**：`_emissive_intensity_col` 是材质级全局统一变量（Uniform Vector4），而非逐像素贴图！因此，**单个 Material/Shader 实例在物理数学上绝不可能同时发出蓝色和红色两种不同色相的光**（单材质发光只能是单色发光乘以强弱灰度）。
     * **母体多 SubMesh 物理分离架构（解法）**：
       * 官方母体（如路障 Barricade DOTM）正是采用双 SubMesh 结构：`SubMesh 0` 绑定红眼材质（`MAT_ROBOT_PID`），`SubMesh 1` 绑定警灯蓝光材质（`MAT_WEAPON_PID`）。
       * **实战改版方案**：
         1. **胸口车灯独立 SubMesh 剥离**：在源 FBX 中将胸前 2 块车灯面板（Mesh 20，42 顶点，56 个三角形面）分配给材质槽 1（`M_Sideswipe_Lights`），其余全身 23,472 个三角形面分配给材质槽 0（`M_Sideswipe_Main`）；
         2. **UV 独立色块隔离**：将 Mesh 20 车灯面 UV 统一平移至左下角独立色块区（UV $\approx 0.012, 0.011$），漫反射赋予红色 `[255, 30, 20]`，RAOE.B 发光遮罩设为 `225`，彻底切断与主躯干车壳的贴图复用溢色；
         3. **双 Material 槽位精准绑定**：在 Unity 编译与 AssetBundle 容器重写中，将 SkinnedMeshRenderer 的 `m_Materials` 明确绑定为两个材质：
            * `m_Materials[0] = MAT_WEAPON_PID`：胸口车灯红色材质，`_emissive_intensity_col = (1.0, 0.05, 0.05, 0.0)`，Overbright `22.0`；
            * `m_Materials[1] = MAT_ROBOT_PID`：主身体银漆与蓝眼材质，`_emissive_intensity_col = (0.05, 0.45, 1.0, 0.0)`，Overbright `18.0`；
         4. **瞳孔点状蓝眼防扩散（Pinpoint Optics Isolation）**：
            * 避免在贴图上粗暴绘制大矩形发光色块（会导致前额与护目镜连片发光变成大白板）；
            * 逆向定位原模真正瞳孔像素：左眼 `[1748..1753, 744..748]`，右眼 `[1748..1753, 828..832]`（仅 4×5 像素范围）；
            * 仅在瞳孔核心像素写入天蓝色 `[30, 165, 255]` 与 `RAOE.B = 200`，面部其余部位 RAOE.B 全部清零，完美还原电影设定中深嵌在银色金属面具下的锐利电蓝双瞳！
         5. **亮银车漆高光与金属度调校（Metallic Lacquer Polish）**：
            * 原版贴图漫反射均值仅为 78.8（31% 亮度），导致游戏内呈现深灰黑炭色；
            * 漫反射亮度算法：针对车身银甲区域（`lum >= 35`）应用非线性曲线提亮至均值 170.1（峰值 245），同时严密保留内部黑色机械关节在 19.4 纯深色；
            * 粗糙度从哑光粉质的 178 降至 105，法线蓝通道金属度 `NM.B` 赋予 75，材质端启用 `_clearcoat_reflectance_range = 0.08`，彻底呈现电影原版 Corvette Stingray 概念跑车闪闪发光的金属亮银清漆质感！
         6. **车灯透光腔体与黑底遮挡深度冲突巨坑与双重根治（Chest Headlight Cavity & Depth Occlusion Pitfall）**：
            * **现象表征**：在 Unity 中 Mesh 20（车灯透光板）虽然赋予了独立红光材质槽，但在游戏视线下却像“一片红色玻璃被内部黑色挡板完全挡住”，仅有边缘一圈透红光，中心大面积发黑。
            * **根本原因**：
              1. **贴图黑腔残留**：原模型作者在主身体 Diffuse 贴图上的车灯底舱区域（UV 坐标 $(0.41, 0.61)$ 处）绘制了超过 6,400 像素的纯黑底色（$\text{RGB} = [5, 5, 5]$）；
              2. **几何共面与深度遮挡（Z-Fighting & Depth Occlusion）**：主身体网格（Slot 0）内部含有 14 个朝前的车灯凹槽底板多边形（Pocket Cavity Polygons），其空间三维坐标与外挂车灯面板 Mesh 20 几乎共面（间距仅 $1 \sim 3\text{ cm}$）。在 Unity PBR 不透明渲染通道中，Slot 0 的凹槽黑底多边形在深度测试中胜出或发生严重 Z-Fighting，导致黑腔覆压在透光面板之上，直观呈现为“黑挡板遮挡红玻璃”。
            * **双重物理根治方案**：
              1. **贴图底舱红光覆盖**：在贴图管线脚本 `build_sideswipe_atlased_textures.py` 中，精准锁定底舱 UV 区域，将黑腔低明度区域统一填充为高饱和鲜红 `[235, 25, 20]`，彻底消除任何残留黑底；
              2. **几何微移与材质槽并入发光组**：在模型准备脚本 `build_aligned_sideswipe_robot.py` 中：
                 * 将 Mesh 20 沿外侧法线方向微调前推 `0.025m`（`v.co.y -= 0.025`），确保透光面板稳定浮出底舱外沿；
                 * 将主躯干网格中原本属于 Slot 0 的 14 个凹槽底板三角形（共 70 个面）同步划归材质槽 1（`M_Sideswipe_Lights`），并将 UV 全部重映射至左下角红光发射色块区，使整个凹陷腔体与透光透镜统一作为一体化红光光源，彻底消灭深度遮挡与伪影！
      * **成品 AssetBundle 多 SubMesh 热拆、3-SubMesh 内构还原与旋风/战车队实操铁律**（参考 `tools/vortex/fix_vortex_final.py`、`tools/onslaught/patch_onslaught_dual_emissive.py`、`tools/brawl/patch_brawl_dual_emissive.py`）：
        1. **共用 `RAOE` 贴图禁写铁律（防载具/全身泛粉）**：修改任何 `RAOE` 前必须先扫描全包所有 Material 的 `_pbr_composite_tex` 引用；`wpns_RAOE` 等常被载具主材质与武器共用的贴图**严禁直写局部高亮**（如旋风直接写 `wpns_RAOE` 会导致直升机机身与机炮大面积泛粉），必须剥离独立 `SubMesh` 并绑定独占贴图槽。
        2. **三步原地热拆与双容器 `PreloadTable` 闭环**：无需回 Unity 重导完整 Prefab，可在 `UnityPy` 层面直接按三角面集合重排 `m_IndexBuffer` 并扩充 `m_SubMeshes`（`firstByte` 按 `uint16` 字节递增）：
           * **同形态 Shader 深拷贝**：Robot 新槽深拷贝宿主 `MAT_ROBOT_PID`、Vehicle 新槽深拷贝宿主 `MAT_VEHICLE_PID`（保持完全一致的 `m_Shader` 与关键字布局），仅覆写 `_emissive_intensity_col`、`_emissive_overbright_range` 与纹理槽；
           * **双 SMR 与 `m_PreloadTable` 同步**：必须同步绑定标准版（`*.prefab`）与轻量化版（`*_lw.prefab`）两份 `SkinnedMeshRenderer.m_Materials`，并在保存前调用 `rebuild_container_preload_table` 重建两份 Container 的 `m_PreloadTable`（防止 `_lw` 容器漏预加载新材质 PathID）。
        3. **`m_VertexData` Stream 1 16 字节对齐法则（致命坑）**：Unity 对顶点缓冲各 Stream 强制按 **16 字节边界对齐**。当顶点数 `vc` 为奇数且 Stream 0 步长为 `40B` 时（如旋风载具 `vc = 6457`，`6457 * 40 = 258,280`），`UV0`（Stream 1）真实偏移在 **`258,288`** 而非 `vc * 40`！所有热改 UV 脚本必须严格使用 `s1_off = (vc * stride0 + 15) & ~15`（`align16`），否则差 8 字节会直接把整片 UV 拧乱花屏。
        4. **复用冗余 `Texture2D` 槽位必清 `.resS` 指针与锁死 WrapMode**：借用空闲武器贴图槽位前必须在 `t.save()` 前显式清零 `t.m_StreamData`（`offset = 0, size = 0, path = ""`），按贴图语义设定 `t.m_TextureSettings.m_WrapU / m_WrapV`（孤立标志图集设为 `1 = Clamp` 防渗边；平铺机械管道设为 `0 = Repeat`），再调用 `t.set_image(img, target_format=TextureFormat.RGB24, mipmap_count=1)`（且禁止随后再用旧 `typetree` 覆盖写回）。
        5. **保留平铺内构第 3 材质（如 FOC `TR_Test_Mat_INST`）**：第三方载具除壳体和阵营标外，往往另有靠 `Repeat` UV 驱动的推进器/进气道/风挡内构（如 `vh_interior_mat`）；不可强行合入单一 UV 图集，必须分入第 3 `SubMesh` 并配专属原生平铺纹理 + 非发光克隆材质（`_emissive_range = 0`）。
        6. **浮雕/贴花阵营标“射线融底 + 法线微抬 + RAOE 平方衰减防糊白”**：
           * 对独立 Quad 贴花面，按面片外法线反向 Raycast 采样背部机身真实 `Diffuse` 生成无缝底色后再叠加锐化标志，并沿外法线微抬 **`+0.008m`** 防共面 Z-Fighting；
           * 因 Kabam 着色器按 $(\text{RAOE.B})^2$ 放大，精细黑缝标志只建议 **`RAOE.B ≈ 85~90`**（且内部黑眼/轮廓像素严格保留 **`0`** 防 Bloom 糊成白块），斜向蜂窝散热槽通过像素颜色/位置精确掩码赋 `155~170`，剑刃与大条灯带可赋 `155~220`。
        7. **邻近部位精切与 `HEAD` 基线幂等重算**：当头雕存在相邻多结构（如水平目镜与鼻梁竖条、额头圆点）时，仅将水平目镜划入黄色 `SubMesh 1` 并把无关邻区 `RAOE.B` 显式抹 `0`；凡改写 `m_IndexBuffer` 或法线微抬的脚本必须**开头先从 `git show HEAD:...` 拉取干净基线全量重算**，严禁对已改包原地二次增量执行导致三角面序号错乱冲毁 `SubMesh`。

---

### 11.20 闪电（Eternal War Blitzwing）三变模具：跨周期负 U 镜像平铺还原、世界轴心拳头烘焙与载具材质防泛白铁律
* **适用模具**：`H_shandian_G1` 类第三方三变/双形态对称建模（Robot + Tank + Jet，`blitzwing_gs`，宿主 `megatron_gs_leader2015`）。参考实现见 `tools/blitzwing/build_aligned_blitzwing_ew.py`、`tools/blitzwing/generate_blitzwing_bundle.py`。
* **四大隐蔽高危坑复盘与根治方案**：
  1. **对称载具负象限 UV（`U ∈ [-1.0, 0.0)`）被 `clamp(0,1)` 拍扁导致的“半边车身花白拉丝”大坑**：
     * **现象表征**：坦克与战机在 Unity/真机中沿着身体中轴线 `X = 0` 被一刀切开，一侧贴图完全正常（如右侧沙黄炮塔+霸天虎标），另一侧沿竖直方向拉满混乱的紫色、白色条纹；人形局部胸甲也有小块错花。
     * **根本原因**：此类模型使用 `Repeat` 贴图并在另一半对称网格中将 UV 直接平移到了 **`U ∈ [-1.0, 0.0)` 负象限**（实测对称面满足 $U_{\text{neg}} + 1.0 = U_{\text{pos}}$，坦克负 `U` 占比高达 **57.7%**，战机占比 **49.9%**，人形 **576** 个环）。重映射进 2048 图集象限时若误写 `u_c = min(max(uv.x, 0.0), 1.0)`，就会将整整一半车身的所有顶点 UV 压死在贴图最左缘 `U = 0.004` 这条像素列上。
     * **标准解法 (`remap_polygon_uv_to_tile`)**：严格在**多边形（`poly`）粒度**计算均值整数周期偏移 `shift_u = math.floor(mean_u)`、`shift_v = math.floor(mean_v)`，整张三角面同步平移 `-shift` 回 `[0, 1]`，再缩放到目标象限内并做 `[0.004, 0.996]` 微缩防渗色：
       ```python
       mean_u = sum(uv_layer.data[li].uv.x for li in poly.loop_indices) / len(poly.loop_indices)
       shift_u = math.floor(mean_u)  # 将 [-1, 0) 精确平移 +1.0 回 [0, 1]，且绝不撕裂跨缝边
       ```
  2. **前臂非等比拉伸沿层级污染手掌（`Hand` Shear）与 `Biped` 指骨“全反手折断 / 拇指消失”大坑**：
     * **现象表征**：
       1. 若在 Blender 对 `UpperArm -> Forearm` 进行 `pose_segment_world` 拉长对位威震天手腕 `Hand`（或连带用 `pose_segment_world(Hand -> Finger2)`），父骨非等比缩放沿着骨骼层级传递给子指骨，直接把五指剪爆/拉离 4 米（初版真机“四指变形”主因）；
       2. 转为轨道 B 在 Blender 中弯指握拳时，若误在加了额外 `Rz(-90°)` 的脚本测试角度再抄回无 `Rz` 主脚本、或未区分 `Bip001 L/R` 镜像骨骼局部轴正反，左右手四指会全部朝**手背外侧反关节折断 175°**，大拇指斜插入腕内消失。
     * **标准解法（正交隔离 `pose_hand_rigid_world` + 世界空间铰链轴 `curl_bone_world_axis`）**：
       1. 对齐 `UpperArm -> Forearm -> Hand` 后，立刻执行 `pose_hand_rigid_world`：提取 `Hand` 世界矩阵 `3x3` 旋转并强制**四元数正交归一化（`Scale = (1, 1, 1)`）**，将前臂非等比拉伸彻底隔绝于腕关节之上；
       2. 弃用易左右混淆的 Biped 局部欧拉角，直接实时读取世界中 `Finger1`（食指根）到 `Finger4`（小指根）的矢量构造**确定性世界空间铰链轴**：左拳取 `(f4_pos - f1_pos).normalized()`、右拳取 `(f1_pos - f4_pos).normalized()`，用右手定则正角（如 `58° / 68° / 52°`）驱动四指精准向**掌心内侧**自然扣拢；
       3. 大拇指 `Finger0..02` 围绕世界内折轴向轻扣（`14° / 26° / 28°`）平稳环抱于食指中指正面，随后 `Apply Armature` 并 100% 合并权重至 `LeftHand` / `RightHand`。导出后**必须在 Blender 中多角度渲染双手正面与掌心内侧微距图并 `read_file` 验图**。
  3. **材质兜底脚本无差别覆写载具贴图槽（Tank 误采 Robot 黄胸块）**：
     * **现象表征**：坦克全身呈现人形紫色，右履带莫名出现一小块人形胸口的亮黄色涂装。
     * **根本原因**：`generate_*_bundle.py` 末尾的材质兜底循环未设白名单且调用 `patch_kabam_character_mat(mat, TEX_ROBOT_DIFF_PID, ...)`，顺手把已独立配置好的载具材质 `MAT_VEHICLE_PID`（`1722215546450231611`）的主贴图指针强制覆盖成了 `TEX_ROBOT_DIFF_PID`。
     * **标准解法**：兜底循环必须使用只改自发光参数而不碰 `m_TexEnvs` 的 `neutralize_emissive_only(mat)`，并将主要角色与载具材质加入豁免集合；出包验证末尾增加强制断言核对 `MAT_VEHICLE_PID._base_tex == TEX_VEH_DIFF_PID`。
  4. **非全金属浅色漆面误设高金属度导致的“载具高光过曝泛白”问题**：
     * **根本原因**：Kabam `EB/Character/PBR` Shader（尤其是载具独立 Shader）以 `_base_col ≈ 0.50` 为原色基准、以法线贴图 `NM.B` 区分金属度；当全局 `_metallic_range` 被人为抬高到 `0.65`、`_clearcoat_reflectance_range = 0.10`、`_base_col = 0.72` 时，坦克/战机大面积哑光沙黄装甲在强方向灯照射下泛出刺眼白边与银灰过曝。
     * **标准调校准则**：参考官方母版及 Brawl/Swoop 成功经验，设为 `_metallic_range = 0.0`（完全由 `NM.B` 精准驱动关节/履带金属反光）、`_roughness_range = 0.90`、`_clearcoat_reflectance_range = 0.03`、`_Color = 0.72`（满足 Gate 4 `>= 0.65` 阈值）且 `_base_col = 0.56`，即可完美还原原模醇厚的沙土黄与深紫漆面。
  5. **A 字外八字源模“脚踝杠杆偏心悬空”与机械脚靴开裂根治（Ground-First 对位 + 锥头深嵌球窝渐变）**：
     * **现象与双重机理**：原模站姿常带较宽外八字（脚踝中心在 `X = ±2.20m`），而 TFTF 宿主垂直双腿骨（如威震天 `LeftFoot`）位于 `X = ±0.838m`，**横偏 `1.36 米`**；且原模小腿末端仅带一截浅插 15cm 的锥形球头。未对正下肢直接绑骨后，在真机大跨步下蹲/斜踢动作下，`LeftLeg` 与 `LeftFoot` 的 `1.36m` 杠杆臂差叠加浅插销使整条小腿向上漂浮脱离脚窝悬空（并连带 `ToeBase` 将刚性前脚甲与侧翼撕开）。
     * **标准解法（三合一闭环）**：
       1. 严格执行 **Ground-First** 先对齐下肢：在对齐双臂之前，先把 `Thigh -> Calf -> Foot` 对齐至接近宿主垂轴的挺拔站位（如 `X = ±1.05m`，保留双脚舒适间距的同时缩减偏心距 85%+），保持 `Foot` 水平踩平地面并重置 `Z = 0`；
       2. 刚性整靴并入 **`LeftFoot` / `RightFoot`**：无分体前趾需求的机械坦克靴部件（前甲、后跟、外侧尾翼）统一绑回 `Foot`，消除脚面开裂；
       3. **脚踝插头深嵌 + 球形渐变权重**：将小腿底端 `Bone005*` 最末圈锥头顶点垂直延伸深扎入脚窝底部（留足离底安全距 `>= 0.28m`），并对靠近脚踝旋转心的插柱区域（`Z ∈ [0.65, 1.15]`）做 `LeftLeg <-> LeftFoot` 线性渐变柔顺权重，实现全角度弯折无死角、零悬空实心联动！
  6. **双 Prefab（Showcase vs Combat）骨骼交错重父化闪退与“节点零交集”门禁**：
     * **现象与根因**：威震天等母包内部包含两棵完全独立的骨骼树——展厅标准 Prefab（`PROPS_SHOWCASE_PID = -8490429130128858862`，`RightHand` PID `-8402135396370300167`）与战斗轻量化 Prefab（`PROPS_COMBAT_PID = -3021806434293993593`，`RightHand` PID `-4088132481749495149`）。在重父化外挂武器（如将 `staticCannon` 改名为 `sword` 并从 `RightForeArm` 移至 `RightHand`）时，一旦把 Showcase 与 Combat 两条记录的 `rh_tr_pid` 写反，就会把战斗 Prefab 的武器塞进展示 Prefab 的 `RightHand`（或反之），在实例化角色或 `PropsController.InitProps()` 阶段直接引发**进入游戏/开战闪退**！
     * **铁律**：重父化前后必须在脚本中递归遍历 Showcase 与 Combat 两条树的全量 `Transform` 与 `GameObject` PID，强制断言两者集合严格零交集（`Overlap transforms == 0, Overlap GOs == 0`）。
  7. **Unity C# 打包脚本禁止重复 `RemapSubmeshUVs`、严禁残留高度偏置入地、Mesh 落盘必用 `DeleteAsset + CreateAsset`**：
     * **重复 UV 重映射导致人形全身贴图彻底花屏**：当模型已经在 Blender 预处理脚本中按图集象限完成了 UV 归一化（例如 `cha_blitzwing_gs_00` UV 已收敛在 `U ∈ [0.004, 0.496], V ∈ [0.004, 0.996]`），Unity 侧打包脚本（如 [`PackBlitzwingBundle.cs`](file:///e:/Agent/TFTF-blender/toolchain/unity_build_project/Assets/Editor/PackBlitzwingBundle.cs)）中**绝对不可再次调用 `RemapSubmeshUVs`**，否则会把已就位的图集 UV 二次缩放并加上偏移量，导致游戏内人形全身贴图完全错乱；
     * **载具坐标严禁叠加过时高度偏置**：若 Blender 侧已将坦克底部接地至局部 `Z = 0.0`（且展厅视角对齐正常），Unity C# 旋转 `(x, y, z) -> (x, z, -y)` 时不可叠加遗留负偏置（如 `-1.549f`），否则坦克模型会沿竖直轴深陷地下甚至掉出屏幕外；
     * **Unity 2020 Mesh 覆写**：保存 `.asset` 一律使用 `AssetDatabase.DeleteAsset(path)` + `AssetDatabase.CreateAsset(mesh, path)`，配合临时验证脚本用完即删，避免残留 `.cs` 或旧顶点流。
  8. **动态武器（`gun@LeftHand` / `sword@RightHand`）与外部依赖特效精准映射**：
     * 当角色需要按动作临时掏出武器（左手配汽车大师手枪 `gun` 仅在远程普攻显形、右手配大剑 `sword` 仅在指定 SP 技显形）时，两者在 `PropsController._props` 中均设为 `InitFlags = 0, _startActive = False`，由动作 `moves` 中的 `PropMoveEvent` 驱动显隐（参见 [`TRIPLE_CHANGER_ARCHITECTURE_GUIDE.md`](file:///e:/Agent/TFTF-blender/re_notes/TRIPLE_CHANGER_ARCHITECTURE_GUIDE.md) **第十一节**）；
     * 引用外部特效 Prefab（如 `fx_p_optimus_muzzle_flash` 在 `character_fx` FileID `9` 下的真实 PathID `3861076792284877566`）时，必须先查实其真实 `FileID`（`3=cfxp, 5=animp, 7=moves, 9=cfx`）与 `PathID`，不可凭记忆填写，且需同步加入根节点 `PrefabList` 与 `AssetBundle.m_PreloadTable`（同步更新 `m_Container` 的 `preloadSize`）。
  9. **禁止就地覆盖仍在使用的母体投射物（坦克重击炮弹消失根因）与 `UnityPy` 单次读改写防脏读铁律**：
     * **现象与根因**：威震天母包原本只有 3 个投射物预制体（坦克重击 `projectile_megatron_gs_bullet` `9003878510878022874`、普通远程 `4196009027374098921`、SP2 `2836027833803039595`）。为闪电扩充“坦克重击 + 左手枪远程 + 坦克 S1 + 飞机 S2”共 4 套投射需求时，若把原 `9003878510878022874` 就地改名为 `projectile_special_bullet` 给坦克 S1 使用，就会直接导致坦克重击 `move_heavy_megatron_gs_shoot`（在 `f=12` 请求发射 `projectile_megatron_gs_bullet`）在对象池查无此弹，游戏内表现为**开炮有火光却射不出炮弹**！
     * **`UnityPy` 克隆组件二次 `read_typetree()` 脏读陷阱**：当通过 `clone_object` 克隆第 4 个投射物预制体（6 个对象：`GameObject` + `Transform` + `Projectile` + `MoveSet` + `PrefabLib` + `MoveSequencer`）时，若先在一个循环里调用 `save_typetree()` 写入克隆后的 `m_GameObject`，紧接着在第二个循环里对同一个对象再次调用 `read_typetree()` 修改其余属性，**`UnityPy` 第二次 `read_typetree()` 仍会从旧的 `self.reader` 字节读取旧内容**，结果第二次 `save_typetree()` 会把刚才更新好的 `m_GameObject` 覆盖回母体旧 PID！
     * **铁律解法**：
       1. 原 `9003878510878022874`（`projectile_megatron_gs_bullet`）保持完整不动，为第 4 个投射物 `projectile_special_bullet` 整套克隆独立 PathID（`-8888888888888888920..-925`），并将全部 4 个投射物一同登记在 `Root PrefabList`；
       2. 在同一脚本运行周期内，每个对象严格做到**单次 `read_typetree` -> 合并修改所有字段 -> 单次 `save_typetree` 落盘**（如将 `m_GameObject` 修正直接合并进配置循环一起写回），并在保存后重新 `UnityPy.load` 验证 4 个投射物的名称、挂载组件以及每条组件的 `m_GameObject == go_pid`。


---

### 11.21 爆炸（Blast Off / FOC Combaticons）基于高大母壳（震天尊）的四重隔离、等比缩放与自发光防白化铁律
* **适用模具**：赛博坦陨落（FOC）战车队 **爆炸（Blast Off，`blastoff_gs`，爆破系 `demo`）** 等需要大幅下调身高体格、且多角色打包同源的 UE3/FOC 角色模具（宿主：`megatronus_gs_kabam`）。参考实现：`tools/blastoff/build_blastoff_atlased_textures.py`、`tools/blastoff/build_aligned_blastoff_robot.py`、`tools/blastoff/generate_blastoff_bundle.py`。
* **五大核心攻坚复盘、暗坑机制与标准解法**：
  1. **严禁在 Blender 预缩网格破坏宿主 BindPose（“侏儒矮人 + 手指缩进前臂”灾难根治与 `character_model` 等比缩放铁律）**：
     * **现象与血泪教训**：当需要让大母壳衍生角色（如 12.84m 震天尊骨架上的爆炸）在身高上低于队友（袭击 10.61m、吵闹 12.58m，原版设定爆炸处于 10.5m 区间）时，**绝对严禁在 Blender 对网格尺寸和骨骼坐标乘以 `SCALE_FACTOR = 0.80` 后导出！**
     * **数学根因**：Unity 运行时蒙皮公式为 $\mathbf{v}_{\text{world}} = \sum w_i \cdot \mathbf{M}_{\text{bone\_i}} \cdot \mathbf{M}_{\text{bind\_i}}^{-1} \cdot \mathbf{v}_{\text{mesh}}$。Prefab 骨骼在 `megatronus_gs_kabam` 预制体中仍维持 $1.0\times$ 长度，而若 `m_BindPose` 在 Blender 被压缩至 $0.80\times$，两者就会产生严重错位：过长的宿主小臂骨把 $0.80\times$ 网格的手腕向外拖拽，将**全部手指活生生吸进前臂护甲内部**；过长的大腿骨将双膝向外掰开并把胸腰下压，使挺拔身材退化成严重的**蹲姿“侏儒”畸变**！
     * **标准解法（1.0x 纯正网格 + `character_model.m_LocalScale` 容器级等比缩放）**：
       1. Blender 对齐阶段必须严格维持 `SCALE_FACTOR = 1.0` 与宿主 55 骨 1:1 吻合（确保 $\mathbf{M}_{\text{bone}} \cdot \mathbf{M}_{\text{bind}}^{-1} \equiv \mathbf{I}$、30 节手指完全舒展）；
       2. 在 `generate_blastoff_bundle.py` 中，直接对**标准版与轻量化双 Prefab 内的 `character_model` 子节点 `Transform.m_LocalScale`** 设置统一等比系数（如 `(0.82, 0.82, 0.82)`，输出 $12.84\text{m} \times 0.82 = 10.53\text{m}$）；
       3. **原理优势**：`character_model` 坐标原点位于地面 `(0, 0, 0)`，且同时统领 `cha_*_00`、`Reference` 全身骨骼与 `transformed` 载具；同时游戏代码仅通过 `PropsController.SetActive` 控制其显隐、从不覆写 `character_model.localScale`（不同于根节点和 `Reference` 会在 `CharacterDetailScreen` / `BattleArbiter` 被动态重设）。从而实现 100% 零畸变的真·等比例缩小！
  2. **母体同场共存四重物理隔离（根治爆炸与震天尊同台双隐形崩溃）**：
     * **根因**：仅在代码中声明新的 `CAB` 字符串变量而不改写 `env.file.files` 底层字典键名，导致运行时两个包在 Unity 底层产生相同 CAB 命名空间冲突，双机同时上场即全部隐形；未保护重写 `AssetBundle.m_Container` 或未改名根节点亦会导致加载空指针。
     * **标准四重隔离**：
       1. 分配全局唯一 `NEW_CAB`（如 `CAB-7b0f00007b0f00007b0f00007b0f0001`）；
       2. 保存前遍历全包对象替换 typetree 内的 `m_StreamData.path` / `m_Resource.m_Source` 字符串，并在写出前对 **`env.file.files` 执行 100% 字典键名与 `.resS`/`.resource` 重映射**；
       3. 独立重命名双 Prefab 根 GameObject（`<Bot>_GS`、`<Bot>_GS_lw`）与网格节点（`cha_<bot>_00`、`cha_<bot>_01`）；
       4. 同步重写 `AssetBundle.m_Name`、`m_AssetBundleName`、`m_Container` 键名（含 `_lw` 轻量化容器），按闭包精确重建 `m_PreloadTable` 切片。
  3. **多角色合包中 FOC `*_e.jpg` 错配陷阱与“骨骼+UV+色度”三合一精准发光提取（修复头顶误亮、肩/胸/腿暗哑）**：
     * **隐蔽大坑**：FOC 战车队多角色解包贴图目录（`O:\agent\transformers-fall-of-cybertron-combaticons\textures`）中的通用名称发光图（如 `head_e.jpg`、`chest_e.jpg`、`armup_e.jpg`、`legs_e.jpg`、`armlo_e.jpg`、`vh.jpg`）**实际属于包内其他角色**而非爆炸！若直接将其作为爆炸的 `RAOE.B` 掩码，会导致**头顶散热孔误点亮**，而真正的**肩甲齿轮弧、胸口格栅竖条、下胸双月牙散热槽、小腿竖光条、前臂腕部光槽全部熄灭不亮**！
     * **标准定位与提取方法**：
       1. 先用 Blender 读取 FBX 网格各多边形的真实**主导骨骼权重 + 3D 空间坐标**并绘制 UV 分区图，直接锁定目标人物独有的漫反射原图（如 `rb_blastoff_*_cust_matinst.jpg`）内的真实发光结构所在 UV 区域（胸格栅 `[0..375, 350..495]`、下胸月牙 `[340..488, 415..535]`、肩甲弧 `[92..200, 240..348]` & 轮辐、小腿条纹、前臂槽、双眼、航天飞机进气/喷口）；
       2. 在目标区域内提取紫蓝通道差值信号（`B - G >= 5` 且 `B >= R * 0.84`），将其漫反射微提饱和至纯紫 `[155, 25, 245]` 并写入 `RAOE.B`；
       3. **严格剔除哑光紫色涂装区**：明确跳过 `bip_pelvis`（胯部）与 `Lumbar02Robo02`（衣领）及头顶皇冠区域（`Y < 195`），确保胯部、衣领和头顶保持哑光紫/铜质感而不误发亮。
  4. **高饱纯紫防白化校准铁律（根治“白眼”与“粉白胸标”过曝）**：
     * **根因**：对 `RAOE.B` 满涂 `230~255`、底图 Diffuse 使用高亮粉紫 `[245, 60, 255]`、并将材质设为 `_emissive_overbright_range >= 20.0` 且 `_emissive_intensity_col.g = 0.15`（同时漏设 `_emissive_range = 1.0`）时，HDR 通道叠加 `G = 3.0+ > 1.0`，经由手游后处理 Bloom 直接全通道裁剪成**刺眼纯白或淡粉白**。
     * **黄金校准配方**：
       * 发光区 `RAOE.B` 精准控制在 **`105 ~ 155`**（双眼 `150`、霸天虎标 `105`、胸/肩/腿槽 `125~150`），底图漫反射赋高饱纯紫 `[145..165, 22..32, 235..255]`；
       * 材质强制开启 **`_emissive_range = 1.0`**，`_emissive_overbright_range` 收敛至 **`15.0`**，并将 `_emissive_intensity_col` 的绿通道压死为 **`0.02`**（`{"r": 0.62, "g": 0.02, "b": 1.0, "a": 0.0}`）；确保所有部位发光在战斗与展厅界面皆呈现饱满深邃的赛博坦霓虹紫色、绝不泛白。
  5. **驼背宽胸宿主颈胸净空保护（Spine/Neck Natural Clearance）**：
     * 在对齐震天尊等宽胸宽肩基模时，保持新角色躯干、锁骨与颈/头部自然高度，绝不把 `Spine/Spine1` 强行拉伸或压向宿主高低肩部位，防止胸甲/领口上移遮挡下巴与面部轮廓。

---

## 12. 生成式 3D 模具（Tripo AI 等）导入与工业化抢救规范（小淘气 Nautica 借壳克劳莉娅全案）

当目标角色没有现成的官方或游戏解包 3D 模型（如 IDW 漫画人气女性角色 **小淘气 Nautica，`nautica_gs`**），需要通过 **Tripo AI / Meshy / Hunyuan3D** 等生成式 3D 工具从 2D 三视图生成 `.glb` 模具再接入 TFTF 时，其拓扑结构、UV 切分、对称性与封口质量与传统游戏解包模型截然不同。本章完整沉淀小淘气（借壳克劳莉娅 `chromia_gs_kabam`）从原始 Tripo GLB 抢救到人形+载具双形态实机验收的全套经验，供后续生成式 3D 角色直接复用。

### 12.1 生成式 3D（Tripo GLB）五大先天通病与预处理铁律

1. **UV 岛碎裂与坏法线导致的“满脸折纸三角面”**：
   * **成因**：Tripo 导出的网格通常把每个 UV 岛拆成独立断开的顶点壳（单个头部常含 300~500 个孤立岛），同时携带损坏的自定义拆分法线（`custom_splitnormals`），导致着色出现密集锯齿和硬折痕。
   * **标准解法**：导入后第一步无条件执行：`customdata_custom_splitnormals_clear()` → `bmesh.ops.remove_doubles(dist=0.0006~0.0008)` 焊合 UV 接缝 → 删除微小飞点孤岛 → 对面部/头盔执行 `tris_to_quads` + 选择性硬边折痕 + `Subsurf(level=1)` → 开启 `use_auto_smooth(42°~45°)`。
2. **【已结案死胡同】严禁对生成式 3D 做“2D 三视图强行多视角重投影”**：
   * **教训**：Tripo 生成的 3D 曲面与 2D 设定图之间必然存在数毫米的轮廓偏差。强行把 2D 正/侧视图重新投影回 3D 网格，会在脸颊、额头与护目镜交界处产生严重的**双眼重影与花纹鬼影**。
   * **正解**：**100% 保留 Tripo 原生精确对齐的 UV 映射**，仅在原图空间做色度分层 PBR（金属度/粗糙度/自发光）；凡是对称度与锐利度要求极高的硬表面特征（如黄色开槽耳盘、42° 后掠肋条天线、小臂笔直双段能量炮管、机械腕/肩关节），一律在 Blender 中**切掉软塌原件、用参数化硬表面零件直接替换**。
3. **【黄金技巧】单侧干净半边镜像法（一次根治 AI 不对称瑕疵）**：
   * **现象**：生成式 3D 极易在单侧出现明显破绽（如小淘气原模一侧耳朵长歪天线坑疤、一只脚变形、载具右侧涡轮带黑斑阴影）。
   * **正解**：对头盔、脚掌及整个载具壳体，直接用 `bmesh.ops.bisect_plane` 沿 `X = 0` 切去瑕疵半边，保留干净半边再施加 `MIRROR` 修改器并 `use_mirror_merge = True`，可 100% 瞬间获得完美对称的高精模型。
4. **多件拆模未封口 + 切手切炮误伤导致的“游戏内空心透明穿帮”**：
   * **隐蔽陷阱**：Blender Cycles 默认双面渲染会彻底掩盖未封口的空心截面，但 Unity/Android 的 Kabam PBR Shader 开启了 **`Cull Back`（单面背面剔除）**。一旦拆件截面（如躯干肩窝、手臂肩窝）或脚本删顶点切口（如切手、切旧炮管）未封口，游戏内从侧面/斜角就会直接看穿内部变成“透明缺块”。
   * **强制门禁**：
     * 切手/切零件前先核对精确坐标范围（例如小淘气切手必须收窄至 `|X| < 1.54`，避免把外侧紫色小臂护甲盖板尖端一起削开）；
     * 所有拆件清洗与顶点裁切结束后，**必须调用 `bmesh.ops.holes_fill(bm, edges=bnd, sides=64)` 封口**并打印各主要部件剩余 `bnd` 边界边数；
     * 在胸肩连接处补入暗枪灰机械肩轴（50/50 过渡绑定 `Spine2` 与 `Left/RightArm`），在手腕补入暗枪灰腕球/套筒（过渡绑定 `ForeArm` 与 `Hand`），彻底封死动画旋转露缝。
5. **内嵌防漏缝关节球尺寸铁律（防“屁股大黑球”穿模）**：
   * 为防高抬腿露胯而在 `LeftUpLeg/RightUpLeg` 补内嵌髋关节球时，**严禁给过大半径**（实测 `radius=0.46` 会直接从女性修身骨盆背面鼓出两个巨大黑球）。必须压小至 `radius <= 0.25`、沿前后轴压扁（`scale=(0.85, 0.68, 0.88)`）并向内/向前（`-Y`）收进骨盆腔内，在常规站姿背面 **100% 不可见**。

### 12.2 Kabam 不透明单材质下的面部、护目镜与 Blender 节点避坑

1. **女性瓷白人脸必须“纯哑光去油光”**：
   * 若面部误给高金属度/低粗糙度，在游戏展厅强光下会显得油腻且放大网格微起伏；人脸区域必须精准分离为 `Metallic = 0.0, Roughness = 0.82` 的干爽哑光瓷质。
2. **Blender 半透明玻璃护目镜 vs Android 不透明单材质的“贴纸/凸透镜放大”陷阱**：
   * **现象**：在 Blender 预览中给脸前悬浮曲面护目镜加 `Alpha = 0.42` 玻璃材质效果极佳（能透视看到底下凹陷的小巧立体眼眶）；但在游戏单材质不透明体系下，如果保留外层不透明曲面壳并把 2D 眼睛直接贴在壳外、再叠加全局底发光，进游戏就会变成**“灰白平面贴纸 + 曲面凸透镜放大怪眼”**。
   * **正解**：单材质不透明体系下，直接去掉悬浮不透明外壳，**还原脸部原生立体眼眶与贴面护目镜**；护目镜区域设 `Roughness = 0.16, Metallic = 0.16` 模拟深邃冰蓝玻璃高光（不加灰白底发光），仅在真正的小瞳孔区域给柔和青蓝自发光（`RAOE.B` 适中），即可 100% 还原原画眼形比例与立体景深。
3. **Blender 3.6 `ShaderNodeMix` 端口索引坑**：
   * 在 Blender 3.6+ 中对 `ShaderNodeMix`（`data_type='RGBA'`）按名称访问 `inputs["A"] / inputs["B"]` 会误抓到隐藏的 Float 端口而非 Color 端口，必须使用索引 `inputs[6] / inputs[7]`。

### 12.3 女性母体选型、原生灵动手掌嫁接与载具 `0.01x` 蚂蚁隐形门禁

1. **女性角色优先选用克劳莉娅（`chromia_gs_kabam`）63 骨母体 + 原生 5 指手掌嫁接**：
   * Tripo 生成的手掌多为粘连“连指手套”，无法驱动 30 根手指骨。直接从克劳莉娅母包提取其原生 5 指女性手掌网格与 30 指节 `m_BindPose`，在手腕处无缝嫁接并补上暗枪灰机械腕关节，实测 30 指骨最大偏差仅 **`0.007 mm`**，且完美继承克劳莉娅优雅敏捷的女性战斗动作。
2. **【高危铁律】载具 FBX 导出必须传 `apply_scale_options="FBX_SCALE_ALL"`（防 `0.01x` 载具完全空白）**：
   * **血泪复盘**：Blender 默认导出 FBX 会写入厘米单位缩放，把 `scale=100` 留在骨架节点而把 Mesh 顶点缩成 `0.01x`。若漏传 `apply_scale_options="FBX_SCALE_ALL"`，Unity 烘焙出的载具网格 `LocalAABB` 半径只有 **`0.04` 单位（4 毫米蚂蚁大小）**，实机切换载具画面看起来完全是空的！
   * **强制防线**：
     1. 所有 Blender FBX 导出调用**必须统一携带 `apply_scale_options="FBX_SCALE_ALL"`**；
     2. `generate_<bot>_bundle.py` 嫁接载具网格时**强制加入尺寸门禁断言**：`assert v_vcount > 3000 and v_ext_z > 2.5`，杜绝任何 `0.01x` 微缩网格混入 APK。
3. **载具朝向、单骨 `COG` 稳固绑定与独立 2K 材质槽隔离**：
   * Tripo 载具默认常为船头/车头朝 `-Y`（Blender），导入对齐时需绕 Z 旋转 `180°` 使车头正对 Blender `+Y`（即 Unity `+Z` 正前方）；
   * 克劳莉娅载具 `cha_chromia_gs_kabam_01`（`PID=-7367088041117200473`）共 26 根骨，全车 100% 绑定至主车身骨 **`COG`**（索引 0）即可零形变撕裂；
   * **防材质互踩**：切勿让载具与人形共用 `RAOE` 贴图槽！克劳莉娅母包中 `MAT_VEH_PID = 5822027465645199640` 可独享 `7133747904476210902`（Diffuse）、`3213259163015266866`（KabamNM）与闲置贴图槽 `-9127602367306282163`（RAOE），实现人形 2K 与载具 2K 材质 100% 物理隔离。

### 12.4 打包链路、模拟器残留热更包与同母体个性化待机复用

1. **`build_apk.py` 首次新增角色的顺序陷阱**：
   * `build_apk.py` 先编译 `libdothook.so`（依赖 `bot_info.h`），后运行 `Server/gamedata.py`。首次注册全新角色时，必须**先运行 `sync_<bot>_metadata.py`（提前刷新 `bot_info.h` 与 `special_attacks_zh.h`）**，再运行 `build_apk.py`。
2. **模拟器/真机“新角色死活找不到人”排查第一反应——清理外置旧热更包**：
   * `tools/nativehook/inapk_server.c` 启动时会优先探测外置热更路径（如 `/sdcard/Android/data/com.kabam.bigrobot/files/tftf_offline_payload.bin`）。若设备上残留了旧时间点的热更包，即便覆盖安装了最新 APK，游戏依然会加载旧名册。验收前务必先确认并清理外置 `tftf_offline_payload.bin`。
3. **`hook.c` 本地化拦截同步登记**：
   * 除 `Server/bot_names_zh.json` 与根目录 `bot_names_zh.json` 外，必须在 `tools/nativehook/hook.c` 的 `hook_162` 中同步添加角色名与 `BIO` 传记拦截，否则名册 UI 会显示原始键名 `MS_ID_CHARACTER_*`。
4. **同母体个性化展厅待机零成本移植**：
   * 借壳克劳莉娅的新角色，可直接按 [`custom_idle_animation_guide.md`](file:///e:/Agent/TFTF-blender/re_notes/custom_idle_animation_guide.md) 方案四将 576 帧 / 130 通道纯 `DenseClip`（`TeamSelect_Female_idle`，`PID=807675994726628539`）序列化为本地 JSON 后原位注入目标包，完整保留 `m_ClipBindingConstant` 与 Foot IK，不产生跨仓库文件依赖。

### 12.5 小淘气（Nautica）可复用脚本与资产速查表

| 阶段 | 脚本 / 资产路径（`E:\Agent\TFTF-blender`） | 核心职责 |
| :--- | :--- | :--- |
| 人形 2K 图集 | `tools/nautica/build_nautica_chromia_atlases.py` | 11 部件打包 2048 图集、人脸哑光去油、贴面冰蓝护目镜高光、KabamNM + RGB24 RAOE |
| 人形精修与对齐 | `tools/nautica/build_nautica_chromia_aligned.py` | 头部镜像精修、手搓耳盘/天线/笔直炮管、克劳莉娅原生 5 指嫁接、腕/肩/髋机械关节与全孔洞封口 |
| 载具精修与绑定 | `tools/nautica/build_nautica_chromia_vehicle.py` | Tripo 载具左半边镜像去黑斑、180° 朝向修正、26 骨 `COG` 绑定、`FBX_SCALE_ALL` 防微缩、独立 2K 载具 PBR |
| Unity 网格打包 | `toolchain/unity_build_project/Assets/Editor/BuildNauticaChromiaInspection.cs` | 同步嫁接并导出人形 `cha_nautica_chromia_00` + 载具 `cha_nautica_chromia_01` 至 Android `nautica_mesh.assetbundle` |
| AssetBundle 合成 | `tools/nautica/generate_nautica_bundle.py` | 嫁接双形态网格与独立 2K 材质、校验 `extZ > 2.5`、注入 576 帧个性化展厅待机 `nautica_custom_idle_clip.json`、LZ4 输出与头像生成 |
| 全链路元数据同步 | `tools/nautica/sync_nautica_metadata.py` | 同步 `gamedata.py`、`character_data/nautica_gs.json`、双端中文字典、`custom_special_attacks.json`、`tftf_database.db`、`bot_info.h` |

# 渲染管线、Shader 与画质对齐排查指南（Unity 2020.3 正向工程）

> **文档定位**：供后续在具备 `Unity 2020.3.31f1` 编辑器与完整 Android 构建链的环境下执行“画质追平与渲染修复”时，作为智能体（Agent）与开发者的标准作业指南（SOP）。
> **核心原则**：停止在无编辑器环境下“盲目替换 AssetBundle 硬碰运气”；画质、粒子丢失与切镜 UI 异常属于**工程配置、Shader 变体保留与相机管线级问题**，必须结合静态包体对比 + 本地真机抓帧，在 Unity 源码工程内一次性收口修复。

---

## 1. 三类已观测的渲染问题边界

在基于早期源码工程（`3.1.0` 底包）接入高版本资产（`9.2.0` AssetBundles）的构建中，核心差距收敛为三类具体可定位问题：

1. **整体质感偏糙 / 金属塑料感 / 光影发灰**
   - 典型诱因：
     - **色彩空间不匹配**：`Linear` vs `Gamma` 错位（高版本金属 PBR 贴图在 `Gamma` 空间下高光衰减与粗糙度计算严重失真）。
     - **Shader 变体（Keywords）被构建期裁剪**：Unity 构建时会积极剥离未在初始场景直接引用的 Shader Variant，导致高版本 Bundle 材质加载后丢失法线/金属度/环境反射宏，退化为粗糙着色。
     - **环境反射（IBL / Cubemap / ReflectionProbe）与后处理缺失**：变形金刚金属外观极度依赖环境贴图反射与主相机 Bloom / ToneMapping 链路。
2. **SP3 必杀技动画过后 UI 丢失**
   - 典型诱因：SP3 切镜演出（特写相机激活/退出）期间，`Camera` 的 `ClearFlags`、`Depth`、`CullingMask` 或全屏 `RenderTexture` / `CommandBuffer` 遮罩未能正确还原，覆盖或清除了 UI 层绘制。
3. **跨版本角色特有特效 / 远程弹道缺失（如部分角色重击或远程子弹不可见）**
   - 典型诱因：`9.2.0` 特效 Prefab 依赖的特定粒子 Shader 变体丢失、或者 `3.1.0` C# 源码中的特效挂载名/组件接口与 `9.2.0` Bundle 结构存在版本错位（真机 `logcat` 通常会直接报缺失脚本或找不到 Shader/Prefab）。

---

## 2. 标准诊断工作流：静态参考提取 + 本机单帧抓帧

在手头拥有：
- **`<reference_build.apk>`**：渲染效果已达到预期水平、同样基于早期底层架构构建的**外部参考成品安装包**（即使该参考包因网络/账号鉴权无法登录进实战，**其静态 APK 内容依然包含 80% 以上的渲染配置真相**）；
- **`<official_920.apk>`**：原厂高版本资产参考包；
- **当前正向工程编译出的本机可运行 APK**（可正常进离线战斗、支持真机调试）。

按以下 **两步法** 即可在不依赖参考包联网运行的前提下完成精确定位：

### 第一步：对 `<reference_build.apk>` 进行静态拆包取证（无需启动游戏）

使用 `UnityPy` / `AssetStudio` / 解包脚本读取参考 APK 的 `assets/bin/Data/`、`globalgamemanagers`、`resources.assets` 及托管/原生二进制，重点提取以下 4 张清单：

1. **`PlayerSettings` / `GraphicsSettings` / `QualitySettings`（往往一句话决定 70% 观感）**
   - 从 `globalgamemanagers` 读取：
     - `m_ActiveColorSpace`：**核对是否为 `Linear`（1）还是 `Gamma`（0）**；
     - `m_LightmapStreamingEnabled` / HDR 开启状态 / MSAA 抗锯齿级别 / `pixelLightCount` / `shadowResolution` / `anisotropicTextures`；
     - `m_AlwaysIncludedShaders` 列表：**完整导出参考包强制打进底包的每一个 Shader 名称与 GUID**。
2. **全量 Shader 与 `ShaderVariantCollection` 清单**
   - 检查参考包是否将大量 Shader / 变体直接内置或随包散放（例如数千至上万条独立 Shader/变体资产）；
   - 导出所有 Shader 名称与激活的 Keywords（例如 `_METALLICGLOSSMAP`、`_NORMALMAP`、`_EMISSION`、定制金属/战损/边缘光关键字），与当前正向工程打包产物的 Shader 清单做集合差集，**找出被 Unity 2020.3 剥离掉的具体 Shader 与变体**。
3. **同名关键 Shader 的 Pass / SubShader 属性对比**
   - 抽样对比角色主金属 Shader、特效 Additive/AlphaBlend Shader、全屏遮罩 Shader（对比 `<reference_build.apk>` 与 `<official_920.apk>` / `<3.1.0>` 原版）：
     - 确认参考包是“直接通过正确 Unity 设置原样编译”，还是“作者手工重写/替换过某些不兼容 3.1.0 管线的 ShaderLab/HLSL”。
     - 若有手工改写迹象，提取其材质属性声明（`Properties`）、渲染队列（`RenderType`/`Queue`）与 Blend/ZWrite 模式，作为在 Unity 2020.3 中重建兼容 Shader 的规范依据。
4. **C# 渲染脚本改动轨迹排查**
   - 若参考包为 Mono 构建，反编译对比 `Assembly-CSharp.dll`；若为 IL2CPP 构建，结合 `global-metadata.dat` 与符号表（`dump.cs`）检索涉及渲染控制的类（重点看 `CombatCamera`、`CameraManager`、`SpecialAttack*`、`Shader*`、`PostProcess*`、`AssetBundle*`）。
   - 重点关注作者是否新增或修改了：**战斗环境 Cubemap 注入时机、SP3 镜头切换后 UI 相机的恢复逻辑、Bloom/调色脚本挂载、材质重绑定 Hook**。

---

### 第二步：对当前“正向工程真机 APK”抓取战斗单帧（RenderDoc + Logcat）

由于当前正向工程可以离线直接开打，因此**真机动态帧抓包必须在我们自己的 APK 上做**：

1. **采集 `adb logcat` 渲染与资源警告**
   - 重点过滤 `Shader`、`Material`、`Unsupported`、`NullReference`、`Missing`、`AssetBundle`、`Hidden/InternalErrorShader`，先清零缺失脚本、缺失粒子 Prefab 与回退粉色/隐身 Shader。
2. **用 RenderDoc（Android USB 连接）抓取 1 帧战斗画面 + 1 帧 SP3 退出后画面**
   - **对比金属角色主体 DrawCall**：
     - 看当前角色网格实际绑定的是哪个 Shader Pass；
     - 看采样器（Texture Slots）里 **Albedo / Normal / Metallic / Cubemap(IBL)** 是否全部非黑且绑定正常；
     - 看 Fragment Shader 阶段是否有某张贴图为空（黑贴图会导致反射全黑或粗糙度异常）、或者色彩空间未转线性导致偏灰。
   - **对比战斗末尾 PostProcess / UI DrawCall**：
     - 确认主相机末尾是否存在 Bloom / ToneMapping Pass；
     - 抓取 SP3 结束 UI 消失那一帧，检查 **UI Camera 的 RenderTarget 与 Depth/ClearFlags 是否被 SP3 残留的状态覆盖或清空**。

---

## 3. 在 Unity 2020.3.31f1 源码工程中的收口修改原则

拿到上面两步的精确差集清单后，回到具备 Unity 编辑器的机器按顺序落地：

1. **统一全局图形基线**：在 `ProjectSettings`（`GraphicsSettings.asset`、`QualitySettings.asset`、`PlayerSettings`）对齐 `ColorSpace`（优先按参考结论确认 `Linear` vs `Gamma`）、HDR 与抗锯齿配置。
2. **禁止变体误裁剪**：将高版本战斗与角色必需的核心 Shader 加入 `Always Included Shaders`，或维护一份由扫描工具自动生成的 `ShaderVariantCollection` 并在启动/战斗预热阶段 `WarmUp()`。
3. **修复跨版本 Shader 与相机管线兼容层**：
   - 将针对 `9.2.0` 材质属性与渲染状态的兼容修补统一固化在 Unity 工程的 Shader / C# 脚本中（不要依赖打包后再用 Python 脚本临时魔改外部 Bundle）；
   - 显式加固 SP3 演出结束时的 Camera / Canvas 恢复钩子，防止 UI 丢失；
   - 修复跨版本特效 Prefab 挂点与子弹材质引用。
4. **独立回归核验**：每次调整渲染管线后，真机验证以下 4 项最小门禁：
   - 金属质感、高光反射与贴图细节正常，无整片灰暗或塑料噪点；
   - 角色普通远程、重击弹道及命中粒子全数可见；
   - SP1 / SP2 / **SP3 演出完毕后战斗 HUD 与结算 UI 100% 保留**；
   - 帧率维持在目标档位且 `logcat` 无持续 Shader Fallback 刷屏。

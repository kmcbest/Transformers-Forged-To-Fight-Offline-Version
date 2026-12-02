# TFTF 角色手搓组件半透明（玻璃 / 护目镜 / 能量罩）材质实现指南

> **适用范围**：为手搓 3D 组件（如 Nautica 护目镜、载具透明座舱盖、能量护盾、透明镜片等）配置**真实 Alpha Blended 半透明效果**，同时保持角色主体继续使用原版 Opaque PBR Shader 不变。
>
> **数据来源**：基于 `tools/search_alpha_materials.py` 对 `extracted_apk` 全量 104 个资产源（2,338 个 Material、384 个 Shader）及实际编译后 GLSL 子程序的扫描与逆向核验。

---

## 1. 为什么前面四种常见尝试全部翻车？（根因实证）

在 TFTF（Unity 2017 + IL2CPP，APK 打包时开启了极激进的 Shader 变体裁剪）中，几乎所有角色本体和载具表面都使用不透明 Shader，只有少数特效/场景/UI 资产保留了透明变体。以下 4 类常见失败原因均已在 APK 二进制 Shader 数据中定位到确切证据：

| 失败现象 | 表面原因 | APK 底层真实原因 |
| :--- | :--- | :--- |
| **1. 全不透的淡蓝色** | 直接沿用了角色本体的官方 Shader（如 `Hidden/PBR_*`）并调低贴图/颜色 Alpha | 角色本体 Shader 的渲染队列固定为 `QUEUE = Geometry (2000)`，底层 Pass **未开启 Alpha Blend**；显卡直接按不透明实心铁板光栅化，忽略 Alpha 值。 |
| **2. 幽幽发光但不透明** | 启用了官方 Shader 的自发光通道（RAOE Alpha + `_emissive_intensity_col`） | 依然运行在 `Geometry (2000)` 队列中，属于表面自发光而非 Alpha 混合，无法透出背面的眼部或机械结构。 |
| **3. BUG 紫（洋红色报错）** | 强行将 Shader 替换为 Unity `Standard`（如 Fade 模式）或 `Legacy Shaders/Transparent/Diffuse` | 1. `Legacy Shaders/Transparent/Diffuse` 在整个 APK 中**完全不存在**。<br>2. `assets/bin/Data` 内置的 `Standard`（`PID=5`, 58 KB）**零透明变体**（未编译 `_ALPHABLEND_ON` 或 `_ALPHAPREMULTIPLY_ON`）。<br>3. `assets/bin/Data` 中的 `EB/PBRTransparent` 仅剩 **10 字节空壳**。<br>4. 即便使用了 `character_fx_procedural.assetbundle` 内嵌的 `Standard`（`PID=-4850512016903265157`, 94 KB），它**只编译了 `_ALPHAPREMULTIPLY_ON`（`_Mode=3`）**；若填写 `_ALPHABLEND_ON`（`_Mode=2`）或 `_NORMALMAP` / `_EMISSION`，变体同样缺失导致报错/降级异常。 |
| **4. 变成全黑 / 隐身** | 替换了带光照贴图或粒子/UI 混合的内置 Shader | 1. 误用场景半透明 Shader（如 `Hidden/PBRTransparent_*__STATIC`），其依赖 `LIGHTMAP_ON` 烘焙贴图 `_lm`，动态角色无此输入导致输出全黑。<br>2. 误用带顶点色乘算的 UI/粒子 Shader（如 `EB/UI/Ember/Transparent/Blend Color` 片元直接计算 `tex * in_COLOR0 * _Color`），手搓网格若无顶点色或顶点色为黑 `(0,0,0,0)` 会直接乘零变黑。<br>3. 使用 `EB/Particle/PBR/Base` 时开启了 `EB_PARTICLE_ALPHA_FROM_EMISSIVE_ON` 却未绑定有效 `_emissive_tex` 或 `_emissive_overbright_range=0`。 |

---

## 2. APK 内置可用透明 Shader 与原生语义对照

扫描 `extracted_apk` 共命中 1,528 个透明/关键词候选材质，其中 **450 个为常规 Alpha Blended**（`Dst = OneMinusSrcAlpha (10)`），**907 个为 Additive / Light 叠加**（`Dst = One (1)` 或 `EB_ADDITIVE_ON`）。

> **重要机制差异**：TFTF 自研 `EB/*` 系列 Shader 的混合模式**不看 `_SrcBlend` / `_DstBlend`**（材质上常残留 `(1, 0)` 默认废值），而是由 **`_SrcFactor` / `_DstFactor`** 与 **`EB_ADDITIVE`** 控制！
> - `Alpha Blended`：`_SrcFactor = 5 (SrcAlpha)`，`_DstFactor = 10 (OneMinusSrcAlpha)`，`EB_ADDITIVE = 0`。
> - `Additive`（纯发光叠加，不能遮罩背景）：`_DstFactor = 1 (One)` 或 `EB_ADDITIVE = 1` / `EB_ADDITIVE_ON`。
> - `Crystal` 抽卡水晶 Shader（`Hidden/Transformers/Crystal_*`）：虽然名称带 `Translucent`，但 `QUEUE = Geometry`，本质是不透明视差伪折射，并非真半透明。

### 真正可用于 3D 网格的三大可用家族

| Shader 名称 | 所在资产包（完整编译版） | 默认队列 | 已编译关键限制 | 适用场景 |
| :--- | :--- | :--- | :--- | :--- |
| **`Standard`** (`PID=-4850512016903265157`) | `assets/assetpack/characters_fx_procedural_odr/character_fx_procedural.assetbundle` | `3000` (需 Material 指定) | **仅编译了 `_ALPHAPREMULTIPLY_ON`**；`Local Keywords` 唯一可用，不支持 `_ALPHABLEND_ON` / `_NORMALMAP` / `_EMISSION` | **首选**：需要高光反射与透光底色的真实玻璃护目镜 / 座舱罩 |
| **`EB/Particle/PBR/Base`** (`PID=-6819097818903621761`) | `character_fx_procedural.assetbundle` (347 KB, 最全 384 变体) / `assets_base.assetbundle` (130 KB) | `3100` (`Transparent+100`) | 需严格匹配已编译组合（见第 4 节）；默认 `Cull Off`（双面渲染）；建议保持 `EB_ADDITIVE = 0`、`_SrcFactor = 5`、`_DstFactor = 10` | **备选**：需要接入 TFTF 原生 `EB_POSTFX_COLOR` 泛光/带轻微发光的能量护目镜、双面薄片 |
| **`EB/UI/Ember/Transparent/Blend Color`** (`PID=-2060281358214142426`) / **`No Fog`** | `assets_common.assetbundle` / `assets/bin/Data` | `3000` (`Transparent`) | 纯 Unlit，**强制乘算顶点色 `in_COLOR0`**，无高光、无 PBR 光照 | 仅限纯平面/全白顶点色且不需要立体高光的指示面 |

---

## 3. 首选推荐方案：克隆 `lambert4`（`Standard` Premultiply 真实玻璃）

`lambert4` 是原版在 `character_fx_procedural.assetbundle` 中已实际挂载于 3D `MeshRenderer`（`fx_msh_strange_refractorBeams`）的原生半透明材质。

### 3.1 母本指纹
- **源 AssetBundle**：`extracted_apk/assets/assetpack/characters_fx_procedural_odr/character_fx_procedural.assetbundle`
- **Material 名称 / PathID**：`lambert4` / `839096929152319332`
- **关联 Shader 名称 / PathID**：`Standard` / `-4850512016903265157`（Blob `94,127 B`，`Pass[0]` 实测含 `_ALPHAPREMULTIPLY_ON`）

### 3.2 核心参数配置表（青蓝色半透明护目镜推荐值）

| 字段路径 | 原版 `lambert4` 值 | 护目镜推荐修改值 | 说明 |
| :--- | :--- | :--- | :--- |
| `m_Name` | `lambert4` | `nautica_visor_glass` | 自定义材质名 |
| `m_Shader` | `fid=0, pid=-4850512016903265157` | 指向**克隆进当前角色包内**的 `Standard` Shader PathID | **严禁**引用 `assets/bin/Data` 的 `Standard`（无透明变体） |
| `m_CustomRenderQueue` | `3000` | `3000` | 强制进入 Transparent 队列 |
| `m_ShaderKeywords` | `"_ALPHAPREMULTIPLY_ON"` | **`"_ALPHAPREMULTIPLY_ON"`** | **绝对不可改为 `_ALPHABLEND_ON`**，否则变体缺失 |
| `_Mode` (Float) | `3.0` | `3.0` | Standard Transparent 模式 |
| `_SrcBlend` / `_DstBlend` | `1.0` (`One`) / `10.0` (`OneMinusSrcAlpha`) | `1.0` / `10.0` | Premultiply Alpha 混合公式 |
| `_ZWrite` (Float) | `0.0` | `0.0` | 关闭深度写入，防止遮挡护目镜内部眼睛/脸部 |
| `_Metallic` / `_Glossiness` | `0.0` / `0.5` | `0.1` / `0.85` | 拉高光滑度产生清晰玻璃镜面高光 |
| `_SpecularHighlights` / `_GlossyReflections` | `1.0` / `1.0` | `1.0` / `1.0` | 保留环境高光与反射 |
| `_Color` (Color) | `(1.0, 1.0, 1.0, 1.0)` | `(0.12, 0.78, 1.0, 0.42)` | 青蓝色半透明；`_ALPHAPREMULTIPLY_ON` 下 `a` 控制漫反射透明遮罩，同时保留完整镜面反射高光 |
| `_EmissionColor` (Color) | `(0.0, 0.0, 0.0, 1.0)` | `(0.0, 0.0, 0.0, 1.0)` | 保持纯黑（因 `_EMISSION` 变体未编译） |
| `_MainTex` (TexEnv) | `fx_t_refractorbeam` | **必须替换**为纯白 `4x4` RGBA 贴图或 `pid=0` | 否则会带出原母本的竖条光束纹理 |

> **关键建模与渲染提示（强烈建议）**：
> - `Standard` 不依赖网格顶点色 `in_COLOR0`，自带真实高光反射（`_Glossiness = 0.85`），战术玻璃质感远胜粒子 Shader；但它默认开启了**背面剔除（`Cull Back`）**。
> - **Blender 实体化规范**：在 Blender 手搓护目镜时，务必添加极薄的 **实体化（Solidify）修改器**（厚度设为 **`0.002` 左右**并**应用修改器**），且执行一次法线朝外（`Recalculate Outside`）。这样护目镜形成闭合薄壳：正面看内壁因法线背对相机被自动剔除（不会叠层发灰），而侧视/仰视边缘能捕捉到真实的玻璃厚度高光反射，彻底杜绝单面片特定角度“消失穿帮”问题。

---

## 4. 备选方案：克隆 `rlc_active_fx` / `mod_strange_refractor_glow`（`EB/Particle/PBR/Base` 原生发光玻璃）

如果希望护目镜带有 TFTF 原生的 `PostFX` 青蓝微光、或手搓护目镜为无厚度单面网格（需 `Cull Off` 双面渲染），选用 `EB/Particle/PBR/Base`。

### 4.1 推荐母本指纹
1. **`rlc_active_fx`**（`assets_base.assetbundle`，PathID `2450994923822803818`）：原生已是青蓝色（`_emissive_intensity_col = (0.0, 0.462, 1.0, 0.203)`，`_emissive_overbright_range = 1.9`，`_ZWrite = 0.0`，`_SrcFactor = 5`，`_DstFactor = 10`），实际挂载于 `MeshRenderer:RelicActive`。
2. **`mod_strange_refractor_glow`**（`character_fx_procedural.assetbundle`，PathID `-9178060862492473582`）：使用 `_BASE_TEX _EMISSIVE_TEX _MODE_EMISSIVERGB`，`_SrcFactor = 5`，`_DstFactor = 10`，实际挂载于 `MeshRenderer:fx_msh_strange_refractorGlow`。

### 4.2 使用 `EB/Particle/PBR/Base` 的防踩坑铁律
1. **必须克隆 `character_fx_procedural.assetbundle` 的 Shader**（PathID `-6819097818903621761`，347,399 B，变体最全）。
2. **混合参数必须锁死 Alpha Blend**：
   - `EB_ADDITIVE = 0.0`（且 keywords **严禁**包含 `EB_ADDITIVE_ON`）
   - `_SrcFactor = 5.0`（`SrcAlpha`），`_DstFactor = 10.0`（`OneMinusSrcAlpha`）
   - `_ZWrite = 0.0`（推荐关闭深度写入），`m_CustomRenderQueue = 3100`
3. **贴图与关键字必须匹配已编译组合**（防止全黑）：
   - 该 Shader 已编译的局部关键字集合仅限：`EBG_HUE_SHIFT_ON`, `EB_ADDITIVE_ON`, `EB_DECAY_ON`, `EB_PARTICLE_ALPHA_FROM_EMISSIVE_ON`, `EB_PARTICLE_HEIGHT_FADE_ON`, `EB_PARTICLE_TINT_EMISSIVE_ON`, `EB_POSTFX_COLOR_NONE`, `EB_POSTFX_COLOR_TINT_OFFSET`, `EB_TEXTURE_SHEET_ANIM_NONE`, `_EMISSIVE_NONE`, `_EMISSIVE_TEX`, `_MODE_EMISSIVE`, `_MODE_EMISSIVERGB`, `_NORMAL_TEX`, `_NORMAL_VERTEX`。
   - **稳妥组合 1（纯发光透光罩，复用 `rlc_active_fx` 思路）**：
     - `m_ShaderKeywords`: `"EB_PARTICLE_ALPHA_FROM_EMISSIVE_ON EB_PARTICLE_TINT_EMISSIVE_ON EB_POSTFX_COLOR_NONE _EMISSIVE_TEX _MODE_EMISSIVE"`
     - 给 `_emissive_tex` 绑定一张**均匀半透青蓝或纯白贴图**（不能留空！），通过 `_emissive_intensity_col` 调青蓝 RGB 与 Alpha（如 `(0.05, 0.72, 1.0, 0.45)`），`_emissive_overbright_range` 控制亮度（`1.0 ~ 2.5`，**不要拉到 20+ 否则会过曝成纯白不透明霓虹块**），`_emissive_ramp_range = 1.0`。
   - **稳妥组合 2（贴图 Alpha 控制透光，复用 `mod_strange_refractor_glow` 思路）**：
     - `m_ShaderKeywords`: `"EB_POSTFX_COLOR_TINT_OFFSET EB_TEXTURE_SHEET_ANIM_NONE _EMISSIVE_TEX _MODE_EMISSIVERGB _NORMAL_VERTEX"`
     - 给 `_base_tex` 绑定带 Alpha 通道（如 `A = 110/255`）的青蓝贴图，`_emissive_tex` 绑定暗青蓝低过曝贴图（`_emissive_overbright_range = 1.0 ~ 1.5`）。
4. **网格顶点色检查**：手搓 Mesh 若包含 `Color` 通道，必须保证顶点色为纯白 `(1, 1, 1, 1)`，否则会被乘暗或变全黑。

---

## 5. 双材质槽挂载与 Bundle 打包 Checklist

1. **保持角色主体 Opaque 不变**：
   - 将角色模型 Mesh 拆为两个 SubMesh：`SubMesh[0]` 为机器人主体，`SubMesh[1]` 为护目镜独立网格。
2. **跨包克隆完整依赖链**：
   - 将选定的 `Shader`、`Material`（以及你新建或引用的纯色/半透明 `Texture2D`）一并注入目标角色 `.assetbundle` 的主 `SerializedFile` 中，使 `Material.m_Shader` 与贴图 PPtr 全部为 `m_FileID = 0` 自包含引用。
3. **双 Prefab 同步绑定（严禁漏改低配包）**：
   - 高清主模型（`*.prefab`）与低配模型（`*_lw.prefab`）**两个 Prefab 内部**各自的 `SkinnedMeshRenderer.m_Materials` 数组都必须同步修改为双材质槽，按顺序写入 `[主体Opaque材质_PPtr, 护目镜半透明材质_PPtr]`。若漏改 `*_lw.prefab`，在部分低画质/特定战斗镜头下会直接报错闪退。
4. **严格重建 `m_PreloadTable` 与 `m_Container` 并压缩保存**：
   - TFTF 引擎进入战斗前会严格校验 `AssetBundle.m_PreloadTable`。跨包克隆后，必须将新注入的 **`Shader`**、**`Material`**、以及配套的 **`4x4` 纯白/半透明 `Texture2D`** 全部写入 `m_PreloadTable`，同时更新 `m_Container` 对应切片（含主 Prefab 与 `_lw` Prefab 切片）的 `preloadSize` 并顺延后续切片的 `preloadIndex`（保持每个切片内按 `(m_FileID, m_PathID)` 升序分段排列）。漏填任意一项都会触发 `"Position out of bounds"` / 黑屏或 `SIGTRAP` 闪退。
   - 保存 AssetBundle 时必须显式传入 `packer="lz4"`。

---

## 6. 复查与检索命令

如后续需要重新在 `extracted_apk` 中检索或核对某张材质/Shader：

```powershell
# 全量扫描并输出前 15 个非粒子优先的 Alpha Blended 候选材质
python tools/search_alpha_materials.py --top 15

# 指定输出完整 JSON 报告供脚本消费
python tools/search_alpha_materials.py --top 25 --json-out build/alpha_materials_report.json
```

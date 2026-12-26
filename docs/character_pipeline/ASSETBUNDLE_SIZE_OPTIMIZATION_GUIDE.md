# 原创角色 AssetBundle 体积瘦身与工业级贴图压缩指南

> **适用范围**：本仓库（`TFTF-blender`）所有通过借壳流水线（[THIRD_PARTY_3D_MODEL_PIPELINE.md](./THIRD_PARTY_3D_MODEL_PIPELINE.md) / [Hunyuan_generated_3d_model_pipeline.md](./Hunyuan_generated_3d_model_pipeline.md)）生成的原创角色 `.assetbundle`。
>
> **核心目标**：在不损失实机观感的前提下，将当前 40–46 MB 的原创角色包瘦身至与 Kabam 官方同级（**6–10 MB**），同时将手机端显存（VRAM）占用降低 **80%+**。

---

## 1. 现状诊断：为什么官方包 4–8 MB，我们的原创包却高达 40–46 MB？

通过对**官方风刃 (`windblade_gs`)**、**赛天骄 (`solus_gs`)** 与**小淘气 (`nautica_gs`)** 的 AssetBundle 逐对象字节拆解，实测数据如下：

| 对比维度 | 官方风刃 (Kabam) | 赛天骄 (`solus_gs`) | 小淘气 (`nautica_gs`) |
| :--- | :--- | :--- | :--- |
| **磁盘体积 (LZ4)** | **4.20 MB** | **40.54 MB** | **45.65 MB** |
| **贴图总原始数据** | **4.35 MB**（全在 `.resS`） | **78.75 MB**（内联）+ **4.35 MB** 旧 `.resS` | **88.00 MB**（内联）+ **5.68 MB** 旧 `.resS` |
| **主贴图规格** | Albedo `1024×1024` `ETC_RGB4` (4 bpp)<br>NM / RAOE `512×512` `RGB565` (16 bpp)<br>武器 `256×256` | 5 张 `2048×2048`<br>**未压缩 `RGBA32` / `RGB24`** | 6 张 `2048×2048`<br>**未压缩 `RGBA32` / `RGB24`** |
| **Mesh 总大小** | **1.97 MB** (3 个 Mesh) | **5.23 MB** (3 个 Mesh) | **5.23 MB** (5 个 Mesh) |
| **人形面数 / 顶点数** | 19,722 面 / 14,497 顶点 | 27,637 面 / 30,530 顶点 | 25,434 面 / 31,970 顶点 |
| **动画 + 特效 + 脚本** | ~1.6 MB | ~1.6 MB | ~1.7 MB |

### 四大膨胀根因（按影响权重排序）

1. **第一大元凶（占 ~90% 体积差距）：贴图未做 GPU 硬件压缩 + 全线 2K 分辨率**
   - 目前打包脚本（如 `tools/solus/generate_solus_bundle.py`）使用 `TextureFormat.RGBA32`（32 bit/像素）与 `TextureFormat.RGB24`（24 bit/像素）写入贴图，相比官方主图 `ETC_RGB4`（4 bit/像素）单像素大了 **6–8 倍**。
   - 同时人形/载具的 Albedo、Normal、RAOE 全部拉到了 `2048×2048`（像素数是 `1024×1024` 的 **4 倍**、是 `512×512` 的 **16 倍**）。
   - 单张 `2048×2048 RGBA32` 未压缩即达 **16.00 MB**；6 张 2K 贴图原始数据高达 **88 MB**。外层 LZ4 对高频法线与噪声压缩率仅 ~50%，最终落地便膨胀到 40–46 MB。
   - **显存副作用**：`RGBA32/RGB24` 加载进游戏后会在手机 GPU 显存中按未压缩态实打实吃满 80+ MB；而 `ETC/ETC2/ASTC` 在 GPU 中保持硬件压缩态直接采样，显存占用直降 75%–87.5%。
2. **第二原因（占 ~3–4 MB）：借壳残留的旧 `.resS` 未清理（“幽灵数据”）**
   - 替换贴图时，脚本将新贴图清空 `m_StreamData` 并内联写进主 `CAB-*` 文件，但**原壳自带的 `.resS` 文件依然原封不动留在包里**（如风刃 4.35 MB、克劳莉娅 5.68 MB）。
   - 除少量保留的 `ContactShadow` 或复用武器贴图外，原壳主体贴图已彻底废弃却仍占据包体空间。
3. **第三原因（占 ~2 MB）：Mesh 顶点裂分偏高（但只是小头）**
   - 我们的面数仅比官方高 ~35%，但顶点数达到官方的 **2.1–3.2 倍**（3 万+ vs 1.0–1.4 万），主要是自动化 UV 切缝过多和硬边拆分导致顶点裂分。不过即便如此，Mesh 总计只多占 ~3.2 MB（压缩后 < 2 MB）。
4. **动画/粒子/逻辑零膨胀**
   - 复用官方的 15 个 `AnimationClip`、粒子特效、Shader 等合计仅 ~1.6 MB，与官方基本一致。

---

## 2. 工业级瘦身方案（4 步落地）

### 方案一（收益最大，立省 75%–85%）：启用 GPU 硬件纹理压缩 + 分级分辨率

本仓库 Python 环境已验证预装 **`UnityPy 1.25.4` + `etcpak`**，原生支持以下硬件纹理编码器（均已实测通过）：

| 格式 (`TextureFormat`) | 枚举值 | 每像素位深 | `1024×1024` 原始大小 | `2048×2048` 原始大小 | TFTF Android (Unity 5.5 / GLES 3.0+) 兼容性 |
| :--- | :---: | :---: | :---: | :---: | :--- |
| **`ETC_RGB4`** | `34` | 4 bpp (0.5 B) | **0.50 MB** | **2.00 MB** | 官方同款，100% 全机型兼容（无 Alpha） |
| **`ETC2_RGB`** | `45` | 4 bpp (0.5 B) | **0.50 MB** | **2.00 MB** | GLES 3.0+ 全兼容，画质显著优于 ETC1（无 Alpha） |
| **`ETC2_RGBA8`** | `47` | 8 bpp (1.0 B) | **1.00 MB** | **4.00 MB** | GLES 3.0+ 全兼容，带独立高质量 Alpha 通道 |
| **`ASTC_RGBA_6x6`** | `56` | 3.56 bpp | **0.45 MB** | **1.78 MB** | 需 GPU 支持 ASTC（主流现代安卓均支持，极老机型慎用） |

> [!WARNING]
> **避坑提醒（实机踩坑铁律）**：
> 1. **`RAOE` 与 `NM` 严禁使用 `ETC_RGB4` / `ETC2_RGB`**：`ETC1/ETC2` 是按 4×4 像素块共享亮度调制的压缩算法。`RAOE` 的三通道（R=粗糙度、G=AO、B=自发光）互不相关，实测给赛天骄 `RAOE` 用 `ETC_RGB4` 会将亮黄自发光（B）剧烈串扰进粗糙度（R，最大误差 **101/255**），导致银灰金属反射斑驳发土！官方 Kabam 也**仅给 Albedo (`_a`) 用 `ETC_RGB4`，`NM` 与 `RAOE` 一律用无串扰格式**。
> 2. **不要在 UnityPy 1.25.4 中使用 `TextureFormat.RGB565` 编码**：实测 `Texture2DConverter.image_to_texture2d(img, TextureFormat.RGB565)` 会回退输出 3 字节/像素（未降体积）。`NM` 与 `RAOE` 请直接使用无损无串扰的 **`TextureFormat.RGB24`**（搭配 `512×512` 或 `1024×1024` 体积同样极小）。
> 3. **法线贴图 (`_NM`) 严禁做 DXT5nm 通道交换**：TFTF 角色 Shader 直接按 RGB 读取切线空间法线（官方包法线亦为标准 RGB）。
> 4. **通用现成脚本**：直接使用 [compress_character_bundle.py](../tools/compress_character_bundle.py)（已内置上述全部防串扰策略与 `.resS` 紧缩逻辑）。

#### 推荐分辨率与格式配置表（实机验证通过的黄金档）

| 贴图类型 | 推荐分辨率 | 推荐压缩格式 | 单张原始大小 | 说明 |
| :--- | :---: | :---: | :---: | :--- |
| **人形主色 Albedo (`_main_a`)** | `2048×2048`（或 `1024`） | **`ETC_RGB4`**（含透明用 `ETC2_RGBA8`） | **2.00 MB** / 0.50 MB | 官方同款 4 bpp，保 2K 清晰度 |
| **人形法线 Normal (`_main_NM`)** | `1024×1024` | **`RGB24`（无损无串扰）** | **3.00 MB** | 保住机械金属倒角锐利高光 |
| **人形 RAOE (`_main_RAOE`)** | `512×512` | **`RGB24`（无损无串扰）** | **0.75 MB** | 0 通道串扰，彻底杜绝金属发土 |
| **载具主色 Albedo (`_veh_a`)** | `1024×1024` | **`ETC_RGB4`** | **0.50 MB** | 官方同款 4 bpp |
| **载具法线 / RAOE** | `512×512` | **`RGB24`（无损无串扰）** | **0.75 MB** | 0 串扰、0 块状伪影 |
| **武器 Albedo (`_wpns_a`)** | `512×512` | **`ETC_RGB4`** | **0.13 MB** | 极省空间 |
| **武器 NM / RAOE** | `256×256` | **`RGB24`（无损无串扰）** | **0.19 MB** | 与官方武器 256×256 对齐 |

> 实测赛天骄按此配置从 **`40.54 MB → 7.71 MB` (-81.0%)**，小淘气从 **`45.65 MB → 8.85 MB` (-80.6%)**，无任何通道串扰！

#### `replace_texture` 改造代码模板（直接替换原有 `RGBA32/RGB24` 逻辑）

```python
from PIL import Image
from UnityPy.enums import TextureFormat


def replace_texture_compressed(
    obj,
    img_path,
    name,
    max_size=1024,
    target_fmt=TextureFormat.ETC2_RGB,
    keep_alpha=False,
    mipmap_count=1,
):
    """将外部 PNG/TGA 贴图按目标分辨率与 GPU 硬件格式压入 Texture2D。"""
    t = obj.read()
    img = Image.open(img_path)

    # 1. 等比降采样到目标分辨率（必须为 4 的倍数以满足 ETC2/ASTC 块对齐）
    w, h = img.size
    if max(w, h) > max_size:
        scale = max_size / float(max(w, h))
        nw = max(4, int(round(w * scale / 4.0)) * 4)
        nh = max(4, int(round(h * scale / 4.0)) * 4)
        img = img.resize((nw, nh), Image.Resampling.LANCZOS)

    # 2. 通道整理
    if keep_alpha or target_fmt == TextureFormat.ETC2_RGBA8:
        img = img.convert("RGBA")
        if not keep_alpha:
            r, g, b, _ = img.split()
            img = Image.merge("RGBA", (r, g, b, Image.new("L", img.size, 255)))
    else:
        img = img.convert("RGB")

    # 3. 清空旧 .resS 流引用并写入硬件压缩贴图
    t.m_Name = name
    t.m_StreamData.offset = 0
    t.m_StreamData.size = 0
    t.m_StreamData.path = ""
    t.set_image(img, target_format=target_fmt, mipmap_count=mipmap_count)
    t.save()
```

---

### 方案二（立省 2–4 MB）：紧缩重建 `.resS`，清除原壳废贴图

当新贴图全部内联后，原壳的 `.resS` 中仍有极少数未替换对象（例如 `ContactShadowA`、`ContactShadowB` 或复用原壳武器贴图）通过 `m_StreamData` 引用其中一小段字节，因此**不能直接粗暴删除 `.resS`**，而应当做**按引用紧缩重建（Compaction）**：

```python
def compact_ress(env, cab_name):
    """只保留仍在被 AssetBundle 对象引用的 .resS 字节片段，剔除原壳废弃贴图。"""
    ress_key = None
    for k in env.file.files.keys():
        if k.lower().endswith(".ress"):
            ress_key = k
            break
    if not ress_key:
        return

    ress_file = env.file.files[ress_key]
    old_bytes = ress_file.bytes if hasattr(ress_file, "bytes") else bytes(ress_file.save())
    new_chunks = bytearray()
    kept_count = 0

    for obj in env.objects:
        if obj.type.name not in ("Texture2D", "Mesh"):
            continue
        tt = obj.read_typetree()
        sd = tt.get("m_StreamData")
        if not isinstance(sd, dict):
            continue
        size = int(sd.get("size", 0) or 0)
        offset = int(sd.get("offset", 0) or 0)
        path = sd.get("path", "") or ""
        if size <= 0 or not path.lower().endswith(".ress"):
            continue

        # 4 字节对齐拷贝有效切片并回写新 offset
        while len(new_chunks) % 4 != 0:
            new_chunks.append(0)
        new_offset = len(new_chunks)
        new_chunks.extend(old_bytes[offset : offset + size])

        sd["offset"] = new_offset
        sd["path"] = f"archive:/{cab_name}/{cab_name}.resS"
        obj.save_typetree(tt)
        kept_count += 1

    # 覆盖原 .resS 内容（UnityPy 1.25+ 需用 EndianBinaryReader 并继承原 flags）
    from UnityPy.streams import EndianBinaryReader
    if len(new_chunks) == 0:
        del env.file.files[ress_key]
    else:
        new_reader = EndianBinaryReader(bytes(new_chunks))
        new_reader.flags = getattr(ress_file, "flags", 0)
        env.file.files[ress_key] = new_reader
    print(
        f"  [Compact .resS] {len(old_bytes)/1048576:.2f} MB -> "
        f"{len(new_chunks)/1048576:.2f} MB (kept {kept_count} live refs)"
    )
```

> **效果**：赛天骄与小淘气的 `.resS` 可从 **4.35–5.68 MB** 直接缩减到 **< 0.1–0.6 MB**（仅保留 ContactShadow 及实际复用的武器贴图）。

---

### 方案三（立省 1–2 MB + 降低 GPU 顶点开销）：Mesh 顶点瘦身

在 Blender 导出 FBX 之前，按以下标准控制网格复杂度即可与官方持平：

1. **面数预算**：人形 `15,000–22,000` 三角面，载具 `12,000–18,000` 三角面，武器 `600–1,500` 三角面。
2. **消除无谓顶点裂分**：
   - 导出前执行一次 `bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=0.0002)`，合并肉眼不可见的重合点（混元 AI 模型尤为常见）。
   - 减少破碎 UV 岛（每个 UV 缝边缘都会在 Unity 导入时把 1 个顶点拆成 2 个顶点）。
   - 若已采用 Smooth Shading + 局部法线修复（如赛天骄面部平滑），避免对全身大面积勾选 Sharp Edge。
3. **关于 `m_MeshCompression`**：Unity 支持 `Low / Medium / High` 网格压缩，但对带精密蒙皮和面部法线的角色可能引入轻微顶点量化抖动，**仅在有极限瘦身需求且实机验收无抖动时才建议开启 `Low`**，通常靠方案一 + 方案二已完全足够。

---

### 方案四（底线护栏）：UnityFS 容器打包与验收检查

1. **必须显式指定 LZ4 压缩**：
   ```python
   # 严禁无参调用 env.file.save()（默认无压缩，会导致 APK 暴涨 400+ MB）
   out_bytes = env.file.save(packer="lz4")
   ```
2. **打包后自动体检项**（建议集成到各 `generate_*_bundle.py` 末尾）：
   - 打印所有 `Texture2D` 的 `width × height`、`m_TextureFormat`（确认无遗漏的 `RGBA32`/`RGB24` 大图）。
   - 打印 `.resS` 最终大小（确认旧壳贴图已清除）。
   - 断言最终 `.assetbundle` 磁盘体积 **≤ 12 MB**（标准目标 **6–10 MB**）。

---

## 3. 瘦身前后收益预估（以赛天骄 / 小淘气为例）

| 阶段 | 贴图原始数据 | `.resS` 大小 | Mesh 大小 | 磁盘总大小 (LZ4) | 手机显存占用（贴图） |
| :--- | :---: | :---: | :---: | :---: | :---: |
| **当前状态（2K RGBA32 + 未清 `.resS`）** | 78–88 MB | 4.35–5.68 MB | 5.23 MB | **40.5–45.7 MB** | **~80–90 MB** |
| **仅启用方案一（高清档：2K/1K `ETC2`）** | ~5.0 MB | 4.35–5.68 MB | 5.23 MB | **~11–13 MB** | **~5–6 MB** |
| **方案一（标准档 `1K/512 ETC2`）+ 方案二（清 `.resS`）** | ~2.2 MB | < 0.5 MB | 5.23 MB | **~6.0–7.5 MB** | **~2.5–3 MB** |
| **方案一 + 方案二 + 方案三（Mesh 顶点数对标官方）** | ~2.2 MB | < 0.5 MB | ~2.5 MB | **~4.5–6.0 MB** | **~2.5–3 MB** |

> **实操建议**：后续新角色打包脚本直接把**方案一（高清档或标准档 `ETC2`）+ 方案二（`.resS` 紧缩）**做成默认模板，即可零额外美术成本地把所有原创角色稳控在 **6–10 MB**，且画质与当前 45 MB 版本在手机屏幕上几乎无肉眼差异。

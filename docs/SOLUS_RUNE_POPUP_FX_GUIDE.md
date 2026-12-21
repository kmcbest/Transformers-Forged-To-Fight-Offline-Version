# 赛天骄（Solus Prime）头顶透明发光符文弹出特效 — 正向版制作与接入指南

> 适用分支：`kmcgo`（Unity 2020.3.31f1正向工程，`mono310` + `ShellProject`）  
> 目标效果：施加符文时，在目标头顶弹出一个**约半身高、带外发光与透明通道的赛伯坦几何符文**，**弹出放大 → 悬停旋转 → 淡出上浮消失**（不常驻遮挡对手抬手动作，常驻状态由血条下方小图标承担）。

---

## 1. 符文资产清单与重绘脚本

已通过 Python 矢量 + 多层高斯外发光（2× 超采样）程序化生成 5 张 `512×512` RGBA 透明底 PNG，边缘锐利无黑边：

- **生成脚本**：`tools/solus/gen_solus_runes.py`
- **输出目录**：`tools/solus/runes/`
- **预览总览**：`tools/solus/runes/solus_runes_preview.png`

| 文件名 | 符文 | 配色 | 触发序列 | 弹出目标 |
| :--- | :--- | :--- | :--- | :--- |
| `rune_eternal_night.png` | 永夜符文 | 深紫 `#9B4DFF`（月蚀封印） | `M1-L1-L2-M2` | **对手头顶** |
| `rune_flowing_legacy.png` | 流芳符文 | 蓝紫 `#7C5CFF` + 青 `#38BDF8`（护盾回流） | `M1-L1-L2-L3-L4` | **赛天骄自己头顶** |
| `rune_anti_crit.png` | 防爆符文 | 琥珀金 `#F59E0B`（准星封爆） | `R1-M1-L1`（0.5s 窗口） | **对手头顶** |
| `rune_forbidden.png` | 禁断符文 | 绯红 `#EF4444`（三格封锁） | `L1-M1-L2-M2` | **对手头顶** |
| `rune_nightingale.png` | 夜莺符文 | 冰青 `#22D3EE`（羽翼斩刃） | `R1-R2-R3` / SP3 | **对手头顶** |

### 如需调整配色、线条粗细或造型
```powershell
$env:PYTHONIOENCODING="utf-8"
python tools/solus/gen_solus_runes.py
```
需要 `Pillow` 与 `numpy`。重绘后直接覆盖 `tools/solus/runes/*.png` 即可。

---

## 2. 放入 Unity 工程（免 AssetBundle / 免 Prefab）

将 5 张符文 PNG（**不需要**复制 `solus_runes_preview.png`）复制到 `ShellProject` 的 `Resources` 目录：

```text
C:\tftf_nvme_cache\ShellProject\Assets\Resources\runes\
  ├─ rune_eternal_night.png
  ├─ rune_flowing_legacy.png
  ├─ rune_anti_crit.png
  ├─ rune_forbidden.png
  └─ rune_nightingale.png
```

> **为什么放 `Resources/runes/` 而不是打 AssetBundle？**  
> 1. 零 Prefab 依赖，不污染任何现有 `.assetbundle` 或 `museum_overlay/`；  
> 2. 5 张 512×512 PNG 总体积约 800 KB，运行时按需 `Resources.Load<Texture2D>` 缓存即可；  
> 3. Texture Import Settings 保持 `Texture Type: Default`、`Alpha Is Transparency: Checked`、`Wrap Mode: Clamp`、`sRGB: Checked`。

---

## 3. Shader 与材质注意事项（防踩坑）

- 优先使用 Unity 内建且不会被 `gen_shaders.py` 占位成透传的透明着色器，按顺序回退：
  1. `Shader.Find("Particles/Additive")` 或 `Shader.Find("Mobile/Particles/Additive")`（发光最通透，适合半透明能量符文）
  2. `Shader.Find("Sprites/Default")`（保留完整 RGBA Alpha 通道）
  3. `Shader.Find("Unlit/Transparent")`
- 若使用 `Additive` 系列，确保 `color` 同时乘以透明度（`new Color(1, 1, 1, alpha)` 配合 RGB 淡出），因为 Additive 混合靠 RGB 归零实现消失。
- 若在 `mono310/launcher/shell/Tftf/` 中编写，注意编译层级：
  - **可引用游戏类（如 `FightManager` / 角色 `Transform`）的控制器**：放在 `Assets/Scripts/Assembly-CSharp/`（或与 `TftfRosterHelper.cs` 同层）。
  - **纯粹的通用 Billboard 特效组件（只依赖 `UnityEngine`）**：可放 `Assets/Plugins/Assembly-CSharp-firstpass/Tftf/`，由 `Skills/` 下赛天骄技能脚本调用。

---

## 4. C# 弹出特效参考实现（`TftfRunePopupFx.cs`）

```csharp
using System.Collections.Generic;
using UnityEngine;

namespace Tftf
{
    /// <summary>
    /// 赛天骄（Solus Prime）头顶透明发光符文弹出动画：
    /// 0.00~0.20s 放大弹出并淡入 → 0.20~0.90s 悬停缓慢旋转 → 0.90~1.20s 上浮淡出销毁。
    /// 零 AssetBundle / 零 Prefab，直接从 Resources/runes/ 加载 PNG。
    /// </summary>
    public class TftfRunePopupFx : MonoBehaviour
    {
        public enum RuneKind
        {
            EternalNight,   // 永夜（对手头顶）
            FlowingLegacy,  // 流芳（自己头顶）
            AntiCrit,       // 防爆（对手头顶）
            Forbidden,      // 禁断（对手头顶）
            Nightingale     // 夜莺（对手头顶）
        }

        private static readonly Dictionary<RuneKind, string> RunePaths = new Dictionary<RuneKind, string>
        {
            { RuneKind.EternalNight,  "runes/rune_eternal_night" },
            { RuneKind.FlowingLegacy, "runes/rune_flowing_legacy" },
            { RuneKind.AntiCrit,      "runes/rune_anti_crit" },
            { RuneKind.Forbidden,     "runes/rune_forbidden" },
            { RuneKind.Nightingale,   "runes/rune_nightingale" },
        };

        private static readonly Dictionary<RuneKind, Texture2D> TexCache = new Dictionary<RuneKind, Texture2D>();
        private static Shader _cachedShader;

        private Transform _followTarget;
        private Camera _cam;
        private Material _mat;
        private Renderer _renderer;
        private float _elapsed;
        private float _duration = 1.20f;
        private float _baseHeightOffset = 2.6f; // 相对目标根节点，按模型身高微调
        private float _targetScale = 1.8f;      // 约半身高，可在真机按角色比例微调
        private float _rotSpeedDeg = 55f;       // 悬停自转角速度
        private float _spinAngle;

        public static void Spawn(RuneKind kind, Transform target, Camera cam = null, float heightOffset = 2.6f, float scale = 1.8f)
        {
            if (target == null) return;
            Texture2D tex = LoadTexture(kind);
            if (tex == null) return;

            GameObject go = GameObject.CreatePrimitive(PrimitiveType.Quad);
            go.name = "TftfRunePopup_" + kind;
            Collider col = go.GetComponent<Collider>();
            if (col != null) Destroy(col);

            Material mat = CreateRuneMaterial(tex);
            Renderer rend = go.GetComponent<Renderer>();
            rend.sharedMaterial = mat;
            rend.shadowCastingMode = UnityEngine.Rendering.ShadowCastingMode.Off;
            rend.receiveShadows = false;

            TftfRunePopupFx fx = go.AddComponent<TftfRunePopupFx>();
            fx._followTarget = target;
            fx._cam = cam != null ? cam : Camera.main;
            fx._mat = mat;
            fx._renderer = rend;
            fx._baseHeightOffset = heightOffset;
            fx._targetScale = scale;
            fx.transform.position = target.position + Vector3.up * heightOffset;
            fx.transform.localScale = Vector3.one * (scale * 0.35f);
        }

        private static Texture2D LoadTexture(RuneKind kind)
        {
            Texture2D tex;
            if (TexCache.TryGetValue(kind, out tex) && tex != null) return tex;
            string path;
            if (!RunePaths.TryGetValue(kind, out path)) return null;
            tex = Resources.Load<Texture2D>(path);
            if (tex != null) TexCache[kind] = tex;
            return tex;
        }

        private static Material CreateRuneMaterial(Texture2D tex)
        {
            if (_cachedShader == null)
            {
                _cachedShader = Shader.Find("Sprites/Default");
                if (_cachedShader == null) _cachedShader = Shader.Find("Unlit/Transparent");
                if (_cachedShader == null) _cachedShader = Shader.Find("Mobile/Particles/Additive");
            }
            Material mat = new Material(_cachedShader);
            mat.mainTexture = tex;
            mat.renderQueue = 3200; // 确保渲染在角色主体之后，不被遮挡
            if (mat.HasProperty("_Color")) mat.SetColor("_Color", new Color(1f, 1f, 1f, 0f));
            return mat;
        }

        private void LateUpdate()
        {
            _elapsed += Time.deltaTime;
            if (_elapsed >= _duration || _followTarget == null)
            {
                Destroy(gameObject);
                return;
            }

            float t = _elapsed;
            float alpha;
            float scaleMul;
            float extraRise = 0f;

            if (t < 0.20f)
            {
                // 弹出阶段：快速放大 + 淡入
                float p = t / 0.20f;
                float ease = 1f - (1f - p) * (1f - p);
                alpha = ease;
                scaleMul = Mathf.Lerp(0.35f, 1.05f, ease);
            }
            else if (t < 0.90f)
            {
                // 悬停阶段：回弹到 1.0x 并轻微呼吸
                float p = (t - 0.20f) / 0.70f;
                alpha = 0.92f;
                scaleMul = Mathf.Lerp(1.05f, 1.0f, p) + Mathf.Sin(p * Mathf.PI * 2f) * 0.03f;
                extraRise = p * 0.12f;
            }
            else
            {
                // 消失阶段：上浮 + 放大淡出
                float p = (t - 0.90f) / 0.30f;
                alpha = Mathf.Clamp01(1f - p) * 0.92f;
                scaleMul = Mathf.Lerp(1.0f, 1.25f, p);
                extraRise = 0.12f + p * 0.45f;
            }

            transform.position = _followTarget.position + Vector3.up * (_baseHeightOffset + extraRise);
            transform.localScale = Vector3.one * (_targetScale * scaleMul);

            // 始终面向镜头并绕视线轴缓慢旋转
            if (_cam == null) _cam = Camera.main;
            if (_cam != null)
            {
                _spinAngle += _rotSpeedDeg * Time.deltaTime;
                transform.rotation = _cam.transform.rotation * Quaternion.Euler(0f, 0f, _spinAngle);
            }

            if (_mat != null && _mat.HasProperty("_Color"))
            {
                // 同时乘 alpha 兼容 AlphaBlend 与 Additive 材质
                _mat.SetColor("_Color", new Color(1f, 1f, 1f, alpha));
            }
        }

        private void OnDestroy()
        {
            if (_mat != null) Destroy(_mat);
        }
    }
}
```

---

## 5. 赛天骄技能接入与体验微调要点

1. **弹出时机与归属**：
   - 在赛天骄 C# 技能模块成功施加对应符文时调用一次 `TftfRunePopupFx.Spawn(...)`：
     - `EternalNight`、`AntiCrit`、`Forbidden`、`Nightingale` → `target` 传**对手**角色根节点；
     - `FlowingLegacy` → `target` 传**赛天骄自己**角色根节点。
2. **SP 过场兼容**：
   - 若 SP3 施放期间触发夜莺符文，建议在 SP3 过场镜头切回主战斗视角后再调用 `Spawn`，避免近景过场贴脸挡镜头。
3. **双向同步铁律（`kmcgo` 规范）**：
   - 正式接入时，需同时将 PNG 与 `TftfRunePopupFx.cs` 同步拷贝到 `C:\tftf_nvme_cache\ShellProject\Assets\...` 后再静默编译 Android ARM64 APK。
4. **真机验收参数**：
   - 默认参数 `heightOffset = 2.6f`、`scale = 1.8f`、`duration = 1.20f`；如在不同体型对手（如威震天/擎天柱 vs 大黄蜂）头上高度不一，改为读取对手 `Renderer.bounds.max.y + 0.45f` 作为动态起点即可完美自适应。

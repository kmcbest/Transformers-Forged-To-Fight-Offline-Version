using System;
using System.Collections.Generic;
using UnityEngine;

namespace Tftf
{
    /// <summary>
    /// 赛天骄（Solus Prime）头顶透明发光符文弹出动画：
    /// 0.00~0.20s 放大弹出并淡入 → 0.20~0.90s 悬停缓慢旋转 → 0.90~1.20s 上浮淡出销毁。
    /// 零 AssetBundle / 零 Prefab，直接从 Resources/runes/ 加载 512x512 透明底 PNG。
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
        private float _elapsed;
        private float _duration = 1.20f;
        private float _baseHeightOffset = 2.6f;
        private float _targetScale = 1.8f;
        private float _rotSpeedDeg = 55f;
        private float _spinAngle;

        public static void SpawnByKey(string key, Transform target, Camera cam = null, float scale = 0f)
        {
            if (string.IsNullOrEmpty(key) || target == null) return;
            RuneKind kind;
            string k = key.ToLowerInvariant();
            if (k.IndexOf("eternal") >= 0 || k.IndexOf("night") >= 0 && k.IndexOf("nightingale") < 0)
                kind = RuneKind.EternalNight;
            else if (k.IndexOf("flowing") >= 0 || k.IndexOf("legacy") >= 0)
                kind = RuneKind.FlowingLegacy;
            else if (k.IndexOf("anti") >= 0 || k.IndexOf("crit") >= 0)
                kind = RuneKind.AntiCrit;
            else if (k.IndexOf("forbid") >= 0)
                kind = RuneKind.Forbidden;
            else if (k.IndexOf("nightingale") >= 0)
                kind = RuneKind.Nightingale;
            else
                return;

            float charHeight = ComputeCharacterHeight(target, 9.5f);
            float dynamicOffset = charHeight + Mathf.Clamp(charHeight * 0.18f, 0.8f, 2.5f);
            float dynamicScale = (scale > 0.1f) ? scale : Mathf.Clamp(charHeight * 0.48f, 2.6f, 6.0f);
            Debug.Log("[SOLUS_RUNE_FX] spawn=" + kind + " target=" + target.name +
                " charH=" + charHeight.ToString("0.00") +
                " offset=" + dynamicOffset.ToString("0.00") +
                " scale=" + dynamicScale.ToString("0.00"));
            Spawn(kind, target, cam, dynamicOffset, dynamicScale);
        }

        private static float ComputeCharacterHeight(Transform target, float fallback)
        {
            try
            {
                Renderer[] rends = target.GetComponentsInChildren<SkinnedMeshRenderer>(false);
                if (rends == null || rends.Length == 0)
                    rends = target.GetComponentsInChildren<Renderer>(false);
                if (rends != null && rends.Length > 0)
                {
                    float maxY = float.MinValue;
                    for (int i = 0; i < rends.Length; i++)
                    {
                        var r = rends[i];
                        if (r != null && r.enabled && r.bounds.size.sqrMagnitude > 0.01f)
                        {
                            float y = r.bounds.max.y;
                            if (y > maxY) maxY = y;
                        }
                    }
                    if (maxY > float.MinValue)
                    {
                        float rel = maxY - target.position.y;
                        if (rel > 1.5f && rel < 30.0f) return rel;
                    }
                }
            }
            catch (Exception) { }
            return fallback;
        }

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
            if (rend != null)
            {
                rend.sharedMaterial = mat;
                rend.shadowCastingMode = UnityEngine.Rendering.ShadowCastingMode.Off;
                rend.receiveShadows = false;
            }

            TftfRunePopupFx fx = go.AddComponent<TftfRunePopupFx>();
            fx._followTarget = target;
            fx._cam = cam != null ? cam : Camera.main;
            fx._mat = mat;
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
                if (_cachedShader == null) _cachedShader = Shader.Find("Particles/Additive");
            }
            Material mat = new Material(_cachedShader);
            mat.mainTexture = tex;
            mat.renderQueue = 3200;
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
                float p = t / 0.20f;
                float ease = 1f - (1f - p) * (1f - p);
                alpha = ease;
                scaleMul = Mathf.Lerp(0.35f, 1.05f, ease);
            }
            else if (t < 0.90f)
            {
                float p = (t - 0.20f) / 0.70f;
                alpha = 0.92f;
                scaleMul = Mathf.Lerp(1.05f, 1.0f, p) + Mathf.Sin(p * Mathf.PI * 2f) * 0.03f;
                extraRise = p * 0.12f;
            }
            else
            {
                float p = (t - 0.90f) / 0.30f;
                alpha = Mathf.Clamp01(1f - p) * 0.92f;
                scaleMul = Mathf.Lerp(1.0f, 1.25f, p);
                extraRise = 0.12f + p * 0.45f;
            }

            transform.position = _followTarget.position + Vector3.up * (_baseHeightOffset + extraRise);
            transform.localScale = Vector3.one * (_targetScale * scaleMul);

            if (_cam == null) _cam = Camera.main;
            if (_cam != null)
            {
                _spinAngle += _rotSpeedDeg * Time.deltaTime;
                transform.rotation = _cam.transform.rotation * Quaternion.Euler(0f, 0f, _spinAngle);
            }

            if (_mat != null && _mat.HasProperty("_Color"))
                _mat.SetColor("_Color", new Color(1f, 1f, 1f, alpha));
        }

        private void OnDestroy()
        {
            if (_mat != null) Destroy(_mat);
        }
    }
}

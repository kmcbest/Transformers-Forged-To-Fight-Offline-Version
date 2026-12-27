# 眩晕（Blackout）EMP 冰蓝光圈特效版本备份

本文档用于留存 `mono310/launcher/shell/TftfMain/UnitySkillBridge.cs` 中 `SpawnBlackoutEmpPulseFx` 的两个实机验收版本，方便日后随时在“**原大小脉冲版**”与“**全屏扩散版**”之间切换。

- 配方依赖（`Server/data/runtime_kitbash.json`）：
  ```json
  "blackout_cin_tf": {
    "donors": ["cyclonus_gs_uw06"],
    "prefab_clones": [
      {
        "name": "fx_p_blackout_emp_pulse",
        "source": "fx_p_cyclonus_black_hole",
        "tint": "#29EBF4",
        "emissive_boost": 2.2,
        "amount": 2
      }
    ]
  }
  ```

---

## 版本 A：原大小脉冲版（当前线上启用）

特点：与原版狂飙黑暗场 `fx_p_cyclonus_black_hole` 尺寸、播放速度 1:1 一致，仅在眩晕自身 `Hips` 周围炸开一圈紧致冰蓝脉冲后原地消散。

```csharp
    private static void SpawnBlackoutEmpPulseFx(int playerIndex)
    {
        try
        {
            var f = GetFighter(playerIndex);
            if (f == null) return;
            GameObject proto = TftfRuntimeKitbash.GetClonedPrefab("fx_p_blackout_emp_pulse");
            if (proto == null)
            {
                Debug.LogWarning("[EMP_FX] fx_p_blackout_emp_pulse prototype not ready");
                return;
            }
            Transform anchor = f.transform;
            Transform[] children = f.GetComponentsInChildren<Transform>(true);
            for (int i = 0; i < children.Length; i++)
            {
                if (children[i] != null && string.Equals(children[i].name, "Hips", StringComparison.Ordinal))
                {
                    anchor = children[i];
                    break;
                }
            }
            Vector3 pos = anchor != f.transform ? anchor.position : (f.transform.position + Vector3.up * 4.5f);
            Camera cam = Camera.main;
            Quaternion baseRot = cam != null ? cam.transform.rotation : Quaternion.Euler(0f, 90f, 0f);
            Quaternion rot = baseRot * Quaternion.Euler(90f, 0f, 0f);
            GameObject fx = UnityEngine.Object.Instantiate(proto, pos, rot);
            fx.name = "fx_p_blackout_emp_pulse_inst";
            fx.SetActive(true);
            ParticleSystem[] psList = fx.GetComponentsInChildren<ParticleSystem>(true);
            for (int i = 0; i < psList.Length; i++)
            {
                if (psList[i] != null)
                {
                    psList[i].Clear(true);
                    psList[i].Play(true);
                }
            }
            UnityEngine.Object.Destroy(fx, 1.8f);
        }
        catch (Exception ex)
        {
            Debug.LogWarning("[EMP_FX] SpawnBlackoutEmpPulseFx failed: " + ex.Message);
        }
    }
```

---

## 版本 B：全屏扩散版（备份）

特点：保留平行屏幕正圆朝向，增加 `TftfExpandingPulseFx` 组件，将粒子设为 `Hierarchy` 缩放 + `simulationSpeed = 0.55f`，并在 `0.75s` 内从 `0.6x` 平滑扩张至 `8.5x` 冲出屏幕边缘消散。

```csharp
            ParticleSystem[] psList = fx.GetComponentsInChildren<ParticleSystem>(true);
            for (int i = 0; i < psList.Length; i++)
            {
                if (psList[i] != null)
                {
                    var main = psList[i].main;
                    main.simulationSpeed = 0.55f;
                    main.scalingMode = ParticleSystemScalingMode.Hierarchy;
                    psList[i].Clear(true);
                    psList[i].Play(true);
                }
            }
            TftfExpandingPulseFx expander = fx.AddComponent<TftfExpandingPulseFx>();
            expander.Init(0.6f, 8.5f, 0.75f);
            UnityEngine.Object.Destroy(fx, 1.8f);
```

```csharp
    private sealed class TftfExpandingPulseFx : MonoBehaviour
    {
        private float _startScale = 0.6f;
        private float _endScale = 8.5f;
        private float _duration = 0.75f;
        private float _elapsed;

        public void Init(float startScale, float endScale, float duration)
        {
            _startScale = startScale;
            _endScale = endScale;
            _duration = duration > 0.05f ? duration : 0.75f;
            _elapsed = 0f;
            transform.localScale = Vector3.one * _startScale;
        }

        private void Update()
        {
            _elapsed += Time.deltaTime;
            float t = Mathf.Clamp01(_elapsed / _duration);
            float ease = 1f - (1f - t) * (1f - t);
            float s = Mathf.Lerp(_startScale, _endScale, ease);
            transform.localScale = Vector3.one * s;
        }
    }
```

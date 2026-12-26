# SP3 导演剧本 DSL 规范 (`Server/data/sp3_scripts/<bot_id>.json`)

正向工程中，`TftfSp3RuntimeCompiler.cs` 会在每次播放 SP3（实战 & 角色详情页「技能展示」SP3 预览）前热读取 `Server/data/sp3_scripts/<bot_id>.json`，直接将导演曲线、伤害段与 680 官方 FX 积木注入原生 `TFormMatineeStage`，**无需改动任何 `.assetbundle` 或重编 Unity**。

## 字段规范

```json
{
  "frame_count": 210,
  "curves": {
    "speed": [
      [0.0, 1.0],
      [2.1, 0.25],
      [2.8, 1.0]
    ],
    "camera_lookat_roll": [
      [0.0, 0.0],
      [2.1, 18.0],
      [3.0, 0.0]
    ],
    "Vignette_Mix": [
      [0.0, 0.2],
      [2.1, 0.65],
      [6.5, 0.0]
    ]
  },
  "hits": [
    { "t": 1.4, "dp": 0.25, "db": false },
    { "t": 2.6, "dp": 0.30, "db": false },
    { "t": 4.8, "dp": 0.45, "db": true }
  ],
  "extra_fx": [
    {
      "donor": "megatron_gs_leader2015",
      "fx": "fx_p_hit_large_matinee_01",
      "t": 4.8,
      "duration": 1.8,
      "target": "actor1",
      "bone": "Hips",
      "offset": [0.0, 0.5, 0.0],
      "rot": [0.0, 0.0, 0.0],
      "scale": 1.2
    }
  ]
}
```

- `curves`：键为 `MatineeData` 中的原生属性名（参见 [SP3_DIRECTOR_ENCYCLOPEDIA.md](SP3_DIRECTOR_ENCYCLOPEDIA.md)），如 `speed`、`camera_lookat_roll`、`position_Amplitude`、`position_Frequency`、`Vignette_Mix`、`Bloom_Mix`、`Bloom_Ramp`、`ColorTint_Mix`、`fieldOfView`；值为 `[[time_sec, value], ...]`。
- `hits`：覆盖 `MatineeHitEvent`，`sum(dp)` 必须严格等于 `1.00`，仅终结击设置 `"db": true`。
- `extra_fx`：从任意供体角色 Prefab 或其 `SpecialStagePrefab` 动态挂载 680 官方 FX 积木之一；`target` 支持 `"stage"` / `"actor0"`（攻方）/ `"actor1"`（守方）。

## 静态校验门禁
```powershell
$env:PYTHONIOENCODING="utf-8"; python tools/check_sp3_scripts.py
```

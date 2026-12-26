---
name: tftf_upstream_character_pipeline
description: Forward-engineered (Unity 3.1.0 + Go Stage 4) custom/original character creation, asset packaging, Museum-only registration, and beta side-by-side APK release pipeline for Transformers: Forged to Fight Revival.
---

# TFTF 正向工程原创/自定义角色制作与接入指南

本技能适用于 `TFTF-upstream` 正向工程（Unity 3.1.0 源码 + Go Stage 4 离线服务端）。

## 核心工作纪律（铁律）

1. **本地独立资产目录 (`assets_custom/`)**：
   - 所有新制作的角色 `.assetbundle` 和头像 `.png`/`.jpg` 统一放入仓库本地的 `assets_custom/bundles/` 与 `assets_custom/portraits/`（已被 `.gitignore` 忽略，不提交二进制资产）。
   - `tools/build_standalone_1_0.py` 以**最高优先级**嵌入 `assets_custom/`，不再依赖外部 `TFTF-blender/assets_redeco/`。
2. **默认只进纪念版 (Museum-Only Default)**：
   - 所有新角色默认**仅注册在纪念版**（`server_go/internal/gamedata/roster_data.go` 中的 `museum` 切片），**严禁未经用户明确指令加入 `base` 列表或成长版卡池/商店**。
   - 客户端 `TftfMuseumOverlay` 会自动在成长版禁用 `museum_overlay/` 角色资产，确保成长版 100% 纯净。
3. **内测版独立包名共存 (Beta Coexistence Rule)**：
   - 凡角色处于内测阶段，打包必须使用 `--beta` 参数：
     ```powershell
     $env:PYTHONIOENCODING="utf-8"; python tools/build_standalone_1_0.py --beta
     ```
   - `--beta` 自动将包名替换为 `com.tftf.revival.beta`，输出 `build/tftf-revival-1.0-standalone-arm64-beta.apk`，与正式发布版 `com.tftf.revival` 在手机/模拟器上**共存安装、存档完全隔离**。
4. **AssetBundle 压缩与贴图体积优化规范（必做）**：
   - 使用 `UnityPy` 保存任何 `.assetbundle` 时，必须显式传入 `packer="lz4"` 或 `packer="original"`，严禁不带压缩参数直接 `save()`。
   - 任何新打出的角色 `.assetbundle` 放入 `assets_custom/bundles/` 前，**必须运行**通用贴图与 `.resS` 紧缩工具：
     ```powershell
     $env:PYTHONIOENCODING="utf-8"; python tools/compress_character_bundle.py assets_custom/bundles/<bot_id>.assetbundle
     ```
     该工具严格遵循 Kabam 通道安全策略（Albedo→`ETC_RGB4`，RAOE/法线→无损 `RGB24` 防通道串扰，自动回收 `.resS` 死数据），通常可将 15–35 MB 角色包压至 3–8 MB。

---

## 新角色接入完整清单（正向工程）

### 阶段 A：3D 资产与头像准备（参考 `docs/character_pipeline/`）
- 仅当需要**新建 3D 网格/换头/换武器/新载具变形/自定义骨骼权重**时，使用 Blender + UnityPy 制作 `.assetbundle`。
- 工艺文档索引（均已沉淀在 `docs/character_pipeline/`）：
  - 原创角色总流程：`docs/character_pipeline/ORIGINAL_CHARACTER_CREATION_GUIDE.md`
  - 第三方 3D 模型管线：`docs/character_pipeline/THIRD_PARTY_3D_MODEL_PIPELINE.md`
  - AI 3D（混元等）建模管线：`docs/character_pipeline/Hunyuan_generated_3d_model_pipeline.md` & `ADVANCED_REDECO_3D_AI_PIPELINE.md`
  - 半透明护目镜/玻璃材质：`docs/character_pipeline/TRANSPARENT_VISOR_AND_GLASS_MATERIAL_GUIDE.md`
  - 三变金刚架构（闪电/弹簧）：`docs/character_pipeline/TRIPLE_CHANGER_ARCHITECTURE_GUIDE.md` & `SPRINGER_HANDOFF.md`
  - 鸟/兽变形管线：`docs/character_pipeline/BIRD_BEAST_TRANSFORMATION_PIPELINE.md`
  - 打包前自检门禁与体积优化：`docs/character_pipeline/BOT_PORTING_SELF_CHECK_PROTOCOL.md` & `ASSETBUNDLE_SIZE_OPTIMIZATION_GUIDE.md`
- 资产放置路径：
  - `assets_custom/bundles/<bot_id>.assetbundle`
  - `assets_custom/portraits/portrait_<bot_id>_large.png`
  - `assets_custom/portraits/portrait_<bot_id>_small.jpg`
  - `assets_custom/portraits/portrait_<bot_id>_quest.png`（如有）
  - `assets_custom/portraits/<bot_id>.png`（如有）

### 阶段 B：正向工程数据注册（仅纪念版）
1. **`server_go/internal/gamedata/roster_data.go`**：
   - 在 `museum := []RosterEntry{ ... }` 中追加 `{BID: "<bot_id>", Faction: "...", Klass: "...", Star: 5}`；
   - 在 `exactBotStatsTable()` 中补充 5★ 满级 `{HP, Atk}`。
2. **`Server/responses/GET__bcg_getLoginData_museum.json`（必须！否则客户端会过滤掉角色不显示）**：
   - 在 `result.heroes.<bot_id>`、`result.blueprints.<bot_id>`、`result.characters.<bot_id>` 中写入角色蓝图、各阶数值与中英文本地化名称（严禁写入 `GET__bcg_getLoginData_progression.json`）。
3. **`Server/data/bot_names.json`**：添加 `"<bot_id>": { "en": "...", "zh": "..." }`。
3. **`Server/data/bot_stats.json`**：添加 `hp`, `atk`, `pi`, `r_hp`, `r_atk`, `cc`, `cd`。
4. **`Server/data/museum_custom_strings.txt` & `museum_custom_strings_en.txt`**：
   - 添加角色显示名与简介（`ID_BOT_NAME_<UPPER>`、`ID_BOT_BIO_<UPPER>` 等）以及必杀技风味描述。
5. **（可选）展示界面三变支持**：若为三变金刚（如弹簧 `springer_gs`），检查 `mono310/launcher/shell/Tftf/` 中的展示切换逻辑是否已包含该 `bot_id`。

### 阶段 C：免改包运行时换弹 / 借招 (`TftfRuntimeKitbash`)
正向工程已实现**身体模型与招式/投射物解耦**，凡涉及**换子弹、换枪口/命中特效、跨角色借整招（SP1/SP2/重击）**，**无需拆改任何 `.assetbundle`，也无需重编 Unity**，直接编辑 `Server/data/runtime_kitbash.json` 并重新打包 APK 即可同时在**实战**与**技能展示界面**生效：

- 核心实现：`mono310/launcher/shell/TftfMain/TftfRuntimeKitbash.cs`（已接入 `BattleArbiterInitState.cs` 与 `TftfBotShowcase.cs`）。
- 工作原理：
  1. 通过 `TFormAssetManager.Instance.Load` 仅加载供体角色 Prefab 原型（不实例化多余 3D 模型），调用其 `PrefabLib.RegisterAll()` 自动注册供体子弹/火焰/爆炸对象池；
  2. 克隆独立 `AnimatorOverrideController` 替换目标招式 `AnimationClip`（绝不污染共享骨架的其他角色）；
  3. 替换 `MoveSet` 中的 `MoveInfo` 与 `PrefabMoveEvent.PrefabName` 并重建事件池。
- 配置范例（已实机验收：热链接借野牛火焰弹 + 野牛 SP1）：
  ```json
  {
    "hotlink_gs_leader2015": {
      "donors": ["tantrum_gs_kabam"],
      "prefab_swaps": {
        "projectile_ramjet_bullet": "projectile_tantrum_bullet",
        "fx_p_purple_muzzle_flash": "fx_p_tantrum_muzzle_flame"
      },
      "move_swaps": [
        {
          "target_move": "move_thundercracker_special_01",
          "donor": "tantrum_gs_kabam",
          "donor_move": "move_tantrum_special_01",
          "anim_state": "Base.SpecialAttack01",
          "anim_key_match": "Special_01"
        }
      ]
    }
  }
  ```
- 适用边界：
  - 标准人形骨架之间（共享 `Pelvis/Spine/Chest/L_Arm/R_Arm/RightHand/LeftHand` 等标准挂点）可直接免改包互借；
  - 跨特殊体型（如翼龙翅膀、蝎子尾巴专属骨骼）或需要新建全新 3D 武器网格时，仍需在 Blender 中制作。

### 阶段 D：技能与视觉实现
- 详见同目录下的 `tftf_upstream_ability_authoring/SKILL.md`。

### 阶段 E：验证与内测打包
1. `python tools/build_go_server.py --test`（验证 Go 服务端单测并重编二进制）
2. `python tools/check_csharp_skills.py`（验证所有 C# 技能、stat_modifiers、HUD 图标配色门禁）
3. `python tools/build_standalone_1_0.py --beta`（打包内测共存版 APK，**严禁未经用户指令擅自 ADB 安装**）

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

### 阶段 C：免改包运行时换弹 / 克隆染色 / 跨槽借拳脚 / 多段特殊技缝合 (`TftfRuntimeKitbash`)
正向工程已实现**身体模型与招式/投射物彻底解耦**，凡涉及**换子弹并独立染色、枪口挂载点校准、跨槽位重编普攻拳脚、跨角色多段特殊技缝合（SP1/SP2）**，**无需拆改任何 `.assetbundle`，也无需重编 Unity**，直接编辑 `Server/data/runtime_kitbash.json` 并重新打包 APK（~30s）即可同时在**实战**与**技能展示界面**生效：

- 核心实现：
  - `mono310/launcher/shell/TftfMain/TftfRuntimeKitbash.cs`（已接入 `BattleArbiterInitState.cs` 与 `TftfBotShowcase.cs`）
  - `mono310/launcher/shell/TftfMain/TftfStitchedMovePlayer.cs`（基于 Unity `PlayableGraph` + `AnimationMixerPlayable` 的运行时多段动画缝合器，自动跟随展厅慢放与暂停）
- **完整架构、JSON Schema 与九大血泪踩坑铁律（必读）**：
  - 详见 [docs/character_pipeline/RUNTIME_KITBASH_AND_STITCHED_SP_GUIDE.md](../../docs/character_pipeline/RUNTIME_KITBASH_AND_STITCHED_SP_GUIDE.md)
- 已实机验收标杆：
  - **热链接 (`hotlink_gs_leader2015`)**：借野牛火焰弹 + 野牛 SP1；
  - **火翼星 (`novastar_gs`)**：风刃波纹弹暖橙补偿染亮黄 + `LeftHand` 枪口对齐 + 6 供体跨槽位普攻重编（`M1←大黄蜂L4`、`L1←热破L2`、`L2←亡灵天尊L1`、`L3←斗擎M2`、`L4←猩猩L4`、`M2←狂飙M2`）+ 2 段缝合 SP1（喷气机 S2 飞踩 + 铁皮 S2 举右枪发射亮黄爵士 S2 冲击波）+ 5 段缝合 SP2（爵士 S1 倒立旋风腿 3 击真连 + 红蜘蛛 S2 肩撞空落踩 2 击）。
- 关键速查铁律：
  1. 供体名必须填**真实模型资源名**（如 `starscream_gs`，而非图鉴 BID `fte_stars_gs_t3`）；
  2. 青/蓝底贴图（如风刃波纹）染亮黄需用暖橙补偿色（`#FF4400` + `emissive_boost: 2.6`）防变绿；
  3. 特殊技投射物若自带前伸 `CollisionPointOffset.z`（如爵士 S2 `+4.0`），必须锚定 `Root` 中轴面并设负 `Z` 偏移（`-2.5`）防贴脸第 0 帧判空；
  4. 普攻跨槽位换动作省略 `donor_move` 仅换剪辑以保住轻/重击等级与连段窗口；
  5. 多段缝合 `stitched_moves` 的 `base_donor` 一律用超长基底（`jazz_gs_twm05:Special_03`），并在前段用 `non_knockdown: true` + `knockback: 3` + `slide_to_target: true` 保证真连。
- 适用边界：
  - 标准人形骨架之间（共享 `Pelvis/Spine/Chest/L_Arm/R_Arm/RightHand/LeftHand` 等标准挂点）可直接免改包互借与缝合；
  - 跨特殊体型（如翼龙翅膀、蝎子尾巴专属骨骼）或需要新建全新 3D 武器网格时，仍需在 Blender 中制作。

### 阶段 D：技能与视觉实现
- 详见同目录下的 `tftf_upstream_ability_authoring/SKILL.md`。

### 阶段 E：验证与内测打包
1. `python tools/build_go_server.py --test`（验证 Go 服务端单测并重编二进制）
2. `python tools/check_csharp_skills.py`（验证所有 C# 技能、stat_modifiers、HUD 图标配色门禁）
3. `python tools/build_standalone_1_0.py --beta`（打包内测共存版 APK，**严禁未经用户指令擅自 ADB 安装**）

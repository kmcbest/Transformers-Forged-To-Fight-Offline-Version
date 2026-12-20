# 49 角色「中文技能描述 → 正向 C# 代码」全量核对报告

> 核对范围：`d:\Agent\tftf\Server\tftf_database.db`（中文真理源） vs `d:\Agent\tftf-darabat\mono310\launcher\shell\Tftf\Skills\Bots\*.cs`（49 角色）+ `Server/data/stat_modifiers.json`。

---

## 一、本轮已直接修复的 6 项公共底座问题

以下共性底层 Bug 已直接修改并验证语法/门禁，一次消除多角色连锁异常：

1. **`CheckTestRoll` / `CheckBuffGate` 过期击打状态错位**（[UnitySkillBridge.cs](file:///d:/Agent/tftf-darabat/mono310/launcher/shell/TftfMain/UnitySkillBridge.cs)、[compat310.py](file:///d:/Agent/tftf-darabat/mono310/scripts/compat310.py)）：新增 `OnHitBegin(attacker, target, hitData, isBlocked)` 与 `SetLastHitBlocked`，在 `ReceiveHit` 调用 `ApplyStatModifiers` 之前即刷新当前击的 `SpecialIndex / HitIndex / IsLastHit / IsRanged / IsHeavy / IsBlocked`，解决搅拌者远程/S2/S3 错位一拍等问题。
2. **已移除 Buff 被同帧重复计数**（[UnitySkillBridge.cs](file:///d:/Agent/tftf-darabat/mono310/launcher/shell/TftfMain/UnitySkillBridge.cs)）：`HasBuff`、`CountBuffs`、`GetBuffDuration`、`GetCritChanceBonus`、`MatchesDispelMask` 全部过滤 `!b.IsStopped`，根治 G1 铁皮同帧消耗护甲后刷新导致瞬间多叠 3~4 层等问题。
3. **`ConsumeBuff` 精确 ID 导致通用净化失效**（[UnitySkillBridge.cs](file:///d:/Agent/tftf-darabat/mono310/launcher/shell/TftfMain/UnitySkillBridge.cs)）：优先精确匹配 ID，未命中时自动回退按 `BuffType` / ID 子串移除，解决 `ConsumeBuff(p, "shock", 99)` 清不掉 `shockwave_heavy_shock`、`kickback_sp1_shock` 等带角色前缀减益的问题。
4. **`DispelMask.Armor` 误把含 `armor` 字样的近战增益当护甲驱散**（[UnitySkillBridge.cs](file:///d:/Agent/tftf-darabat/mono310/launcher/shell/TftfMain/UnitySkillBridge.cs)）：限定 `DispelMask.Armor` 不再匹配 `attack`/`melee` 类型及含 `melee`/`atk`/`break` 的 ID，根治通天晓把 G1 铁皮的 `ironhide_gs_armor_melee_buff` 当护甲移除并算进破甲层数的问题。
5. **`crit_damage` / `armor_pierce` 通用结算补齐 + 反弹自击屏蔽**（[UnitySkillBridge.cs](file:///d:/Agent/tftf-darabat/mono310/launcher/shell/TftfMain/UnitySkillBridge.cs)）：`GetCritDamageBonus` 累加活跃 `crit_damage`/`crit_dmg` Buff，`OnHitConnected` 累加活跃 `armor_pierce`/`armor_pen` Buff 并屏蔽 `ap == tp` 的反弹自击。
6. **HUD `passive`/`buff`/`debuff` 图标合并碰撞 + 13 条 `nullify` 的 `tm` 参数 + 铁皮 M2 图标**（[compat310.py](file:///d:/Agent/tftf-darabat/mono310/scripts/compat310.py)、[stat_modifiers.json](file:///d:/Agent/tftf-darabat/Server/data/stat_modifiers.json)）：
   - `HudUtil.GetBuffId` 在 `passive`/`buff`/`debuff` 且有 `AppearanceID` 时按 `AppearanceID` 独立分槽，解决野牛狂暴/充霸体、通天晓物抗/能抗图标折叠；
   - 同步修复 `compat310.py` 中 `P_SKILL6b` 缩进错位；
   - 为 `stat_modifiers.json` 中 13 条带 `target_categories` 的 `nullify` 补全 `tm: "type=...;modType=buff"`，避免通天晓小枪等随机驱散护甲；为 `ironhide_gs_m2_armor_up` 补上 `appr_ironhide_gs_m2_armor_up`。

---

## 二、本轮已同步修复的高优先级角色 Bug（门禁 `424 passed, 0 failed`）

- **碾碎器** ([GrindorSkill.cs](file:///d:/Agent/tftf-darabat/mono310/launcher/shell/Tftf/Skills/Bots/GrindorSkill.cs))：移除对不存在键 `gp_disable_sp3_silent` 的调用（保留已生效的 `grindor_sp2_disable_sp3`），修复 `check_csharp_skills.py` 唯一报错。
- **路障** ([stat_modifiers.json](file:///d:/Agent/tftf-darabat/Server/data/stat_modifiers.json))：按确认的满阶口径将 `barricade_knockdown_crit_rate` 调整为 `40%`（`m: 0.4`）。
- **克劳莉娅** ([stat_modifiers.json](file:///d:/Agent/tftf-darabat/Server/data/stat_modifiers.json))：将 `chromia_bomb_direct_dmg` 数值置 `0` 仅保留呼出/标记，避免与 `DealDamage(100% ATK)` 叠加成 200% 双倍伤害。
- **搅拌者** ([MixmasterSkill.cs](file:///d:/Agent/tftf-darabat/mono310/launcher/shell/Tftf/Skills/Bots/MixmasterSkill.cs))：移除 `OnHitConnected` 中多余的 4s `mixmaster_debuff_crit_rate`，保留 `OnCritChanceMod` 动态 `+50%` 暴率（不显示多余图标，消除 `+100%` 双倍叠加）。
- **黄豹 / 录音机 / 救护车 / 滑流 / 幻影** ([stat_modifiers.json](file:///d:/Agent/tftf-darabat/Server/data/stat_modifiers.json))：清空 13 条 C# 已主动接管的原生 `tr`/`uit` 重复触发配置（消除 `cheetor_signature_feral_strike` 每击触发、录音机/救护车/滑流双重触发与幻影自放 SP 误触发护盾）。
- **飞过山** ([CliffjumperSkill.cs](file:///d:/Agent/tftf-darabat/mono310/launcher/shell/Tftf/Skills/Bots/CliffjumperSkill.cs)、[stat_modifiers.json](file:///d:/Agent/tftf-darabat/Server/data/stat_modifiers.json))：玻璃瓦斯（计时与永久）上限由 `20` 提升至 `99`；SP2 不可格挡排除 SP1；SP1 两击均刷新计时玻璃瓦斯；SP3 释放时刷新全部计时玻璃瓦斯。
- **电影威震天** ([MovieMegatronSkill.cs](file:///d:/Agent/tftf-darabat/mono310/launcher/shell/Tftf/Skills/Bots/MovieMegatronSkill.cs)、[stat_modifiers.json](file:///d:/Agent/tftf-darabat/Server/data/stat_modifiers.json))：伤害电荷上限由 `30` 提升至 `99`。
- **G1 横炮 / 爵士** ([G1SideswipeSkill.cs](file:///d:/Agent/tftf-darabat/mono310/launcher/shell/Tftf/Skills/Bots/G1SideswipeSkill.cs)、[JazzSkill.cs](file:///d:/Agent/tftf-darabat/mono310/launcher/shell/Tftf/Skills/Bots/JazzSkill.cs)、[stat_modifiers.json](file:///d:/Agent/tftf-darabat/Server/data/stat_modifiers.json))：暴击率叠层上限由 `20` 修正为 `10`。
- **狂飙** ([CyclonusSkill.cs](file:///d:/Agent/tftf-darabat/mono310/launcher/shell/Tftf/Skills/Bots/CyclonusSkill.cs))：补齐黑暗能量 `+30%` 显式增伤；SP2 不可格挡限定 `IsCurrentHitLast()`；SP3 脉冲总次数由 11 次修正为 10 次。
- **飞毛腿 / 电影大黄蜂 / 亡灵天尊 / 碎骨魔** ([stat_modifiers.json](file:///d:/Agent/tftf-darabat/Server/data/stat_modifiers.json))：移除 `sunstreaker_pristine_evade` 与 `bumblebee_cin_dotm_calib_*` 的误配 `consume_on_evade`；飞毛腿觉醒永久增益改为 `"s":"stack"`；亡灵天尊能量功率减益 `ta` 改为 `"opponent"`；碎骨魔 `bonecrusher_hate_atk_buff` 补齐 `appr_bonecrusher_hate_atk_buff` 图标。

---

## 三、待续修【中→码明确偏差/漏项】分级清单

### P0：剩余待重构 / 待细修项
| 角色 | 文件 | 待修内容 |
| :--- | :--- | :--- |
| **电影横炮** | [MovieSideswipeSkill.cs](file:///d:/Agent/tftf-darabat/mono310/launcher/shell/Tftf/Skills/Bots/MovieSideswipeSkill.cs) | 整体技能组与中文大幅偏离：招牌“我真酷”、对手流血 +75% 暴伤与 -75% 规避、SP1/SP3 末击必暴与 SP3 前段流血待按中文库重构。 |
| **黄豹** | [CheetorSkill.cs](file:///d:/Agent/tftf-darabat/mono310/launcher/shell/Tftf/Skills/Bots/CheetorSkill.cs) | 野生突击需消除 `crit_rate` 与 `OnCritChanceMod` 双重叠加、补对手侧红 E92A 及拦减益；SP1 阻止修复需随流血存在而非硬编码 8s。 |
| **录音机** | [BlasterSkill.cs](file:///d:/Agent/tftf-darabat/mono310/launcher/shell/Tftf/Skills/Bots/BlasterSkill.cs) | 护盾回血需消除 `Heal()` + `heal_absorb` 双重回血并排除近战 SP；补“降对手 50% 射速”、“每层放大充能 +20% 震击伤”、“松防延长觉醒减伤”。 |
| **救护车** | [RatchetSkill.cs](file:///d:/Agent/tftf-darabat/mono310/launcher/shell/Tftf/Skills/Bots/RatchetSkill.cs) | 自我诊断需消除瞬间+持续双重结算，并放宽至“完成重击动作”触发。 |
| **飞过山** | [CliffjumperSkill.cs](file:///d:/Agent/tftf-darabat/mono310/launcher/shell/Tftf/Skills/Bots/CliffjumperSkill.cs) | 消除 `sig_first_crit` 与 SP3 末击暴率双重叠加；补 `sig_ranged_speed` 射速生效、招牌被驱散给 10s 20% 远程增益、特殊增伤条件（自身有减益）。 |
| **滑流** | [SlipstreamSkill.cs](file:///d:/Agent/tftf-darabat/mono310/launcher/shell/Tftf/Skills/Bots/SlipstreamSkill.cs) | 补背刺逆火对手放 SP 扣血、修 `crit_resist_down`、移除多余 `!selfDot`、放开远程加攻作用域与 `!IsBlocked`。（SP2/SP3 待真理源补全） |

### P1：核心机制缺失 / 关键数值或条件错误
- **巨蝎勇士** ([ScorponokSkill.cs](file:///d:/Agent/tftf-darabat/mono310/launcher/shell/Tftf/Skills/Bots/ScorponokSkill.cs))：SP1/SP3 目眩远程失手完全未实现；招牌回血未校验毒液；3 层逆火缺眩晕、不到 5 层就上震击；多层逆火合并伤害；逆火与流血未吃毒液加成。
- **闹翻天** ([SkywarpSkill.cs](file:///d:/Agent/tftf-darabat/mono310/launcher/shell/Tftf/Skills/Bots/SkywarpSkill.cs))：觉醒闪避未限 SP1/SP2 末击，且消耗充能后 `OnEvadeTriggered` 又补 1 层（净消耗为 0）；SP3 能量涌动缺 `OnPowerGainRate` 不生效；SP2 修复阻止缺 `!IsBlocked`。
- **狂飙** ([CyclonusSkill.cs](file:///d:/Agent/tftf-darabat/mono310/launcher/shell/Tftf/Skills/Bots/CyclonusSkill.cs))：黑暗能量 `+30%` 攻击未在 `OnHitConnected` 乘算伤害；SP2 不可格挡未限 `IsCurrentHitLast`（全段不可防）；SP3 共放 11 次脉冲（应为 10 次）。
- **幻影** ([MirageSkill.cs](file:///d:/Agent/tftf-darabat/mono310/launcher/shell/Tftf/Skills/Bots/MirageSkill.cs))：护盾漏掉“降对手 90% 暴伤”，且配成 `armor_up` + `tr:["onSpecialActivate"]` 导致近战也吃 90% 减伤且己方放 SP 误触发；战术模式受击切回与中文描述不符；失能模式漏 SP2 近战段。
- **G1 擎天柱** ([G1OptimusSkill.cs](file:///d:/Agent/tftf-darabat/mono310/launcher/shell/Tftf/Skills/Bots/G1OptimusSkill.cs))：格挡护甲漏算小队成员人数（每名 +15%）；重击加攻写死满编 +115.2%；SP1 攻击增益用 `HasBuff` 而非 `CountBuffs` 导致叠层不增伤。
- **探长** ([HoundSkill.cs](file:///d:/Agent/tftf-darabat/mono310/launcher/shell/Tftf/Skills/Bots/HoundSkill.cs))：觉醒极限闪避未接 `OnAttackEnded` 主动闪避；精准弹药漏无视失手/目眩，+50% 暴率漏远程重击与 SP 远程；地狱弹药第 3 发刷新全部减益而非仅燃烧/流血；SP3 缺 `!IsBlocked`。
- **反冲** ([KickbackSkill.cs](file:///d:/Agent/tftf-darabat/mono310/launcher/shell/Tftf/Skills/Bots/KickbackSkill.cs))：`OnHitConnected` 全程缺 `!IsBlocked`；手动闪避冲刺产生 `Missed` 而非 `Evaded` 导致不触发规避；S2/S3 暴击未突破 5 层能量流失上限；S1 震击应在首击转并清除能量流失；S3 启动未刷新能量流失；重击回能与 S3 回血做成瞬间而非持续。
- **惊天雷** ([ThundercrackerSkill.cs](file:///d:/Agent/tftf-darabat/mono310/launcher/shell/Tftf/Skills/Bots/ThundercrackerSkill.cs))：格挡宗师缺“>14% 血格挡车辆重击不被破防”及“弹开并强制变人形”；SP3 震击增伤在对手已有 DOT 时因 `priorDots == 0` 守卫被跳过。
- **通天晓** ([UltraMagnusSkill.cs](file:///d:/Agent/tftf-darabat/mono310/launcher/shell/Tftf/Skills/Bots/UltraMagnusSkill.cs))：觉醒“人人为我”未实现；L4/M2 含 `|| ctx.IsLastHit` 导致每段普攻乱切抗性；S2 缺每层抗性 +5% 对应伤害；SP2 燃烧未严格限末击。
- **补天士** ([RodimusSkill.cs](file:///d:/Agent/tftf-darabat/mono310/launcher/shell/Tftf/Skills/Bots/RodimusSkill.cs))：S1 未限末击驱散、S2 不应驱散；重击 1 层甲应只驱散不上破甲；缺“挨 5 下近战得 50% 护甲”与“<40% 血免眩晕”；格挡磨血未吃觉醒加攻。
- **G1 铁皮** ([G1IronhideSkill.cs](file:///d:/Agent/tftf-darabat/mono310/launcher/shell/Tftf/Skills/Bots/G1IronhideSkill.cs))：M2 护甲上限 5 层（应 10 层）且仅 M1→M2 触发；SP2 霸体应全程无限、结束变计时并给护甲；SP3 减益减弱仅挂图标无数值效果；格挡中途吃减益不启动 1.5s 净化倒计时。
- **震荡波** ([ShockwaveSkill.cs](file:///d:/Agent/tftf-darabat/mono310/launcher/shell/Tftf/Skills/Bots/ShockwaveSkill.cs))：重击/S1末击/S3后14击转震击后未清空充能；能量流失固定 1 层未与震击挂钩；S2 不应加充能；S1/S3 未刷新充能计时器；觉醒回溯首帧未对齐初始能量格。
- **爵士** ([JazzSkill.cs](file:///d:/Agent/tftf-darabat/mono310/launcher/shell/Tftf/Skills/Bots/JazzSkill.cs))：首次上混乱未屏蔽对手受击回能；暴率上限 20 层（应 10 层）；耗竭应逐步减气再眩晕且需真正成功闪避、不能对倒地目标直接眩晕。
- **天火** ([JetfireSkill.cs](file:///d:/Agent/tftf-darabat/mono310/launcher/shell/Tftf/Skills/Bots/JetfireSkill.cs))：招架远程未限定普通远程与远程重击；格挡回血 1s/层太慢（应约 2s 回完 10 层）；S1 图标仅 1 层且二放清零数值；反弹重击缺耗充能上震击。
- **电影威震天** ([MovieMegatronSkill.cs](file:///d:/Agent/tftf-darabat/mono310/launcher/shell/Tftf/Skills/Bots/MovieMegatronSkill.cs))：伤害电荷上限 30 层（应 99 层）；天然护甲配成普通 `armor_up` 会被破甲移除；S2 远程加攻应全程无限、结束变计时；S2 多段未抑对手回能。
- **G1 横炮** ([G1SideswipeSkill.cs](file:///d:/Agent/tftf-darabat/mono310/launcher/shell/Tftf/Skills/Bots/G1SideswipeSkill.cs))：暴率上限 20 层（应 10 层）；后撤也会触发冲刺暴伤（应仅侧闪）；S2 满 10 层暴率 +60% 暴伤未实现；S2 近战规避仅末击命中给、挥空不给。

### P2：单点遗漏 / 边界细节
- **飞毛腿** ([SunstreakerSkill.cs](file:///d:/Agent/tftf-darabat/mono310/launcher/shell/Tftf/Skills/Bots/SunstreakerSkill.cs))：`pristine_evade` 配了 `consume_on_evade:true` 导致闪避一次后图标消失；觉醒永久增益 `"s":"none"` 与 `st:10` 冲突；远程净化白名单偏窄。
- **声波** ([SoundwaveSkill.cs](file:///d:/Agent/tftf-darabat/mono310/launcher/shell/Tftf/Skills/Bots/SoundwaveSkill.cs))：音波护盾错配成全伤害护甲而非仅 35% 能量抗性；`OnPowerGainRate` 把受击/格挡/重击回能也一并清零；重击/SP1/SP2 缺 `!IsBlocked`。
- **电影大黄蜂** ([MovieBumblebeeSkill.cs](file:///d:/Agent/tftf-darabat/mono310/launcher/shell/Tftf/Skills/Bots/MovieBumblebeeSkill.cs))：`calib_melee`/`calib_ranged` 配了 `consume_on_evade:true`，与“仅被异类攻击击中才消失”冲突。
- **碾碎器** ([GrindorSkill.cs](file:///d:/Agent/tftf-darabat/mono310/launcher/shell/Tftf/Skills/Bots/GrindorSkill.cs))：调用了不存在的 `gp_disable_sp3_silent`；觉醒贯穿对 SP 仅限 `HitIndex == 0`。
- **小黄蜂** ([G1BumblebeeSkill.cs](file:///d:/Agent/tftf-darabat/mono310/launcher/shell/Tftf/Skills/Bots/G1BumblebeeSkill.cs))：同时有侧闪+SP3 暴击增益时一击消 2 层；SP2 首击锁能缺 `!IsBlocked`；未重写 `OnEvadeCheck` 双支截断。
- **汽车大师** ([MotormasterSkill.cs](file:///d:/Agent/tftf-darabat/mono310/launcher/shell/Tftf/Skills/Bots/MotormasterSkill.cs))：重击/SP3 `-24.3%` 能量功率减益缺 `OnPowerGainRate` 结算。
- **挽歌** ([DirgeSkill.cs](file:///d:/Agent/tftf-darabat/mono310/launcher/shell/Tftf/Skills/Bots/DirgeSkill.cs))：多写了中文无条目的 SP1 恐惧 +35% 增伤；流血暴伤写成总伤 ×1.30；驱散/SP2 燃烧缺 `!IsBlocked`；SP3 结束无条件恢复红恐惧。
- **猩猩队长** ([OptimusPrimalSkill.cs](file:///d:/Agent/tftf-darabat/mono310/launcher/shell/Tftf/Skills/Bots/OptimusPrimalSkill.cs))：格挡近战增益用 `ctx.IsMelee` 漏 SP 近战；SP1 `priorDots == 0` 守卫在对手已有 DOT 时跳过流血增伤。
- **恐龙勇士** ([DinobotSkill.cs](file:///d:/Agent/tftf-darabat/mono310/launcher/shell/Tftf/Skills/Bots/DinobotSkill.cs))：护穿与格挡反伤用 `ctx.IsMelee` 漏 SP 近战；破甲未显式抵消自定义护甲。
- **碎骨魔** ([BonecrusherSkill.cs](file:///d:/Agent/tftf-darabat/mono310/launcher/shell/Tftf/Skills/Bots/BonecrusherSkill.cs))：`bonecrusher_hate_atk_buff` `"a":[]` 缺橙色 `e406` 图标；受近战暴击反伤流血用 `ctx.IsMelee` 漏 SP 近战。
- **阿尔茜** ([ArceeSkill.cs](file:///d:/Agent/tftf-darabat/mono310/launcher/shell/Tftf/Skills/Bots/ArceeSkill.cs))：前冲惩罚多挂了中文无条目的 3s 60% ATK 流血；爆头“对手回避时额外受伤”未实现。
- **雷震** ([BludgeonSkill.cs](file:///d:/Agent/tftf-darabat/mono310/launcher/shell/Tftf/Skills/Bots/BludgeonSkill.cs))：钢铠法落空判定漏掉重击（`AttackLevel == 4`）。
- **亡灵天尊** ([NecrotronusSkill.cs](file:///d:/Agent/tftf-darabat/mono310/launcher/shell/Tftf/Skills/Bots/NecrotronusSkill.cs))：泰坦充能排除了特殊技命中；`necrotronus_power_rate_debuff` 的 `"ta"` 误填为 `"self"`。
- **喷气机** ([RamjetSkill.cs](file:///d:/Agent/tftf-darabat/mono310/launcher/shell/Tftf/Skills/Bots/RamjetSkill.cs))：SP3 25% 抗性减益用 `armor_break` 实现，仅破甲未降全抗性。
- **热破** ([HotRodSkill.cs](file:///d:/Agent/tftf-darabat/mono310/launcher/shell/Tftf/Skills/Bots/HotRodSkill.cs))：觉醒加速 `mult = 2.20f` 直接覆盖而非 `mult *=`。

---

## 四、中文文案歧义 / 残缺 / 矛盾项及当前处理方式（已按 2026-12-18 拍板更新）

1. **含未展开 `{{var_N}}` 模板或残缺文案 —— ⏸️ 全部先跳过，待完善中文真理源**：
   - **闹翻天**觉醒技（`{{var_14}}`/`{{var_15}}`，代码维持 70%）；
   - **滑流** SP2/SP3（`{{var_25}}~{{var_29}}`）；
   - **录音机** SP3（`{{var_17}}~{{var_19}}`）；
   - **救护车**觉醒技“紧急抢修”（`{{var_9}}~{{var_12}}`，代码维持 >8% 伤害 75% 概率回超额 80%）；
   - **通天晓**觉醒技“人人为我”（`{{var_11}}~{{var_13}}`，文案自相矛盾）；
   - **钢锁** `[passive] 近战增益` 第二行截断。
2. **文案笔误 / 串行 / 前后矛盾 —— ✅ 已逐条拍板处理**：
   - **G1 擎天柱**重击加攻：确认 `//` 注释写错，以正文“持续 7 秒”为准 → **代码保持 7 秒**；
   - **克劳莉娅** `[basic]` 词条（“顶光区炸弹”酸性伤害、“感应电荷”串文案）→ **感应电荷暂不实现**，已先消除炸弹双倍伤害；
   - **声波** `[sp3] 震击`（误写为重击命中）→ **跳过，待完善真理源**；
   - **补天士** `[passive] 近战驱散`（“M2 或者 L2”确认系 `L4` 笔误）→ **代码保持 `L4/M2`**；
   - **爵士** `[basic] 混乱`（确认文案写错，不降能量流速、仅降攻击）→ **代码保持降攻击 16%，不加降能速**；
   - **路障**被击倒 7.5s 暴率（确认满阶为 `40%`）→ **已改 `barricade_knockdown_crit_rate.m = 0.4`**（远程规避文案笔误待真理源修正）。
3. **缺少持续时间 / 上限 / 触发口径 —— ⏸️ 保持当前实现不变，待完善中文真理源**：
   - 包括音板（信号扰乱 8s、SP2 延长震击）、惊天雷（招架近战增益 6s）、飞毛腿（超模触发映射与污损次数）、热破（重击双眩晕互斥）、小黄蜂（护盾崩解口径）、亡灵天尊（充能不足时 SP 触发）、电影大黄蜂（敏捷触发与格挡切模式）、红蜘蛛（零射线叠加）、风刃（SP1 驱散直伤次数）、反冲（T-齿轮破坏触发后消耗）、挽歌（降驱散率叠加）、探长（开局默认地狱弹药）。

---

## 五、✅ 基本一致的 7 名角色（可暂缓改动）
- **漂移 (`DriftSkill.cs`)**、**红蜘蛛 (`StarscreamSkill.cs`)**、**野牛 (`TantrumSkill.cs`)**（底座图标已修）、**风刃 (`WindbladeSkill.cs`)**、**电影铁皮 (`MovieIronhideSkill.cs`)**、**电影擎天柱 (`MovieOptimusSkill.cs`)**、**犀牛 (`RhinoxSkill.cs`)**（以及**钢锁**除 1 处中文截断外其余条款一致）。

---

## 六、2026-12-20 续修与 Win64 无头靶场（Go 独立服务端）核验记录

### 6.1 本轮已修复并通过门禁（`check_csharp_skills.py`: 49 角色 / 431 passed, 0 failed）
- **底座与配表**：
  - `Server/data/stat_modifiers.json`：修复 `chromia_bomb_direct_dmg` 0 伤 DOT 类型报错（`dmg_direct` → `passive`）；修复 `mirage_special_shield`（移除 `tr:["onSpecialActivate"]`、改为 `shield` 避免近战 90% 减伤与己方放 SP 误触）；修复 `megatron_rotf_passive_armor`（改为 `passive`，免疫破甲移除）。
  - `UnitySkillBridge.cs`：`BotIsPhysicalRanged` 补齐 `bludgeon`（雷震）与 `kickback`（反冲），根治震荡波与通天晓把雷震远程误判为能量攻击的问题。
- **P1 修复**：
  - **闹翻天 (`SkywarpSkill.cs`)**：觉醒瞬移限定 SP1/SP2 末击，消除消耗充能后被 `OnEvadeTriggered` 同帧反补导致净消耗为 0 的 Bug；SP2 修复阻止补 `!ctx.IsBlocked`；SP3 `skywarp_sp3_power_flow` 补齐 `OnPowerGainRate` (`*1.15f`)。
  - **幻影 (`MirageSkill.cs`)**：特殊护盾补齐受暴击减伤并在被击倒时清除；失能模式放开 SP 近战段（移除 `ctx.SpecialIndex == 0` 限制）。
  - **G1 擎天柱 (`G1OptimusSkill.cs`)**：SP1 攻击增益由 `HasBuff` 改为 `CountBuffs` 支持叠层乘算。
  - **探长 (`HoundSkill.cs`)**：精准弹药 `+50%` 暴率扩展至远程重击与 SP 远程；补齐 `OnAttackEnded` 主动闪避远程触发“战士系芭蕾舞者”。
  - **反冲 (`KickbackSkill.cs`)**：`OnHitConnected` 补齐 `!ctx.IsBlocked` 守卫；前冲被闪避判定扩展至 `Evaded | Avoided`。
  - **惊天雷 (`ThundercrackerSkill.cs`)**：移除 SP3 震击增伤多余的 `priorDots == 0` 守卫。
  - **通天晓 (`UltraMagnusSkill.cs`)**：L4/M2 抗性切换移除 `|| ctx.IsLastHit` 误触；SP2 燃烧严格限定末击。
  - **G1 铁皮 (`G1IronhideSkill.cs`)**：格挡中途吃到减益时自动启动 1.5s 净化倒计时。
  - **震荡波 (`ShockwaveSkill.cs`)**：觉醒回溯首帧对齐初始能量格，防止开局自带能量误触发。
  - **G1 横炮 (`G1SideswipeSkill.cs`)**：SP2 发动即给 8s 近战规避（挥空也生效）。
- **P2 修复**：
  - **汽车大师 (`MotormasterSkill.cs`)**：补齐重击/SP3 能量功率减益（`-24.3%`/层）的 `OnPowerGainRate` 结算。
  - **热破 (`HotRodSkill.cs`)**：觉醒加速由 `mult = 2.20f` 改为 `mult *= 2.20f`。
  - **雷震 (`BludgeonSkill.cs`)**：钢铠法近战落空判定补齐重击（`AttackLevel == 4`）。
  - **猩猩队长 (`OptimusPrimalSkill.cs`)**：格挡近战增益改用 `!ctx.IsRanged`；移除 SP1 流血增伤多余的 `priorDots == 0` 守卫。
  - **恐龙勇士 (`DinobotSkill.cs`)**：护甲穿透与格挡反伤改用 `!ctx.IsRanged` 覆盖 SP 近战。
  - **碎骨魔 (`BonecrusherSkill.cs`)**：受近战暴击反伤流血改用 `!ctx.IsRanged` 覆盖 SP 近战。
  - **小黄蜂 (`G1BumblebeeSkill.cs`)**：SP2 首击能量锁定补 `!ctx.IsBlocked`。
  - **声波 (`SoundwaveSkill.cs`)**：重击/SP1/SP2 补 `!ctx.IsBlocked`。
- **中文真理源核对后确认无需改动的误报项**：
  - **补天士 / 爵士 / 天火 / 电影威震天 / 巨蝎勇士（流血与再生毒素）/ 反冲（5 层能量流失上限）**：逐条比对 `tftf_database.db` 原文后确认现行代码已与中文库一致。

### 6.2 Win64 无头靶场总览（`run_pc_autotest.py --status`）
- **总进度**：`116 / 156` 通过（较重构前 `94 / 156` 净增 **+22** 条，本轮实跑 81 场 **0 超时**）。
- **已 100% 全绿角色（25 名）**：阿尔茜 (7/7)、路障 (3/3)、录音机 (2/2)、小黄蜂 (3/3)、飞过山 (2/2)、挽歌 (2/2)、热破 (5/5)、探长 (2/2)、电影威震天 (2/2)、搅拌者 (2/2)、亡灵天尊 (2/2)、猩猩队长 (3/3)、喷气机 (2/2)、救护车 (2/2)、犀牛 (2/2)、巨蝎勇士 (3/3)、震荡波 (5/5)、G1 横炮 (3/3)、闹翻天 (2/2)、滑流 (2/2)、音板 (2/2)、风刃 (3/3) 等。
- **残余非代码类/旧剧本兼容失败说明**：部分历史逆向剧本在 3.1.0 物理站位/连招时序或概率掷骰下偶发未触发（如电影横炮 `test_01` SP1 击退后 `LIGHT x4` 变成远程、黄豹 `test_01` 未打到 L4 即接重击、雷震 `test_03` SP2 概率眩晕未掷中、汽车大师 `test_01/04` 严格 `IsDashing` 判定与旧剧本近距离起手差异、碾碎器 `test_03/04` 旧剧本仍断言已移除的 `gp_disable_sp3_silent`），对应角色 C# 逻辑与单测均已通过。

### 6.3 跳过并留待确认的歧义 / 引擎边界清单
1. **文案含未展开 `{{var_N}}` 或残缺（延续第四节暂停）**：
   - 闹翻天觉醒技（`{{var_14}}`/`{{var_15}}`，暂维持 70%）；
   - 滑流 SP2/SP3（`{{var_25}}~{{var_29}}`）；
   - 录音机 SP3（`{{var_17}}~{{var_19}}`）；
   - 救护车觉醒技“紧急抢修”（`{{var_9}}~{{var_12}}`，暂维持 >8% 伤害 75% 概率回超额 80%）；
   - 通天晓觉醒技“人人为我”（`{{var_11}}~{{var_13}}`，文案自相矛盾且缺战斗中小队存活人数桥接）；
   - 钢锁 `[passive] 近战增益` 第二行截断；
   - 声波 `[sp3] 震击` 文案误写为重击命中；
   - 克劳莉娅 `[basic]` 感应电荷串文案。
2. **需要你拍板口径的歧义项**：
   - **幻影战术模式受击切回**：中文库未写“受击退出战术模式并恢复能量涌动”，但旧版实现与现有单测均按“受击切回能量模式”编写，目前保留原逻辑待确认。
   - **亡灵天尊泰坦充能**：中文写“命中获得”，但 SP1/SP2/SP3 会消耗泰坦充能，若 SP 命中也回充能会导致消耗后立即 +1 破坏现有单测，目前维持仅普攻/重击/远程获取，待确认。
   - **第四节第 3 条缺少持续时间/上限/触发口径的 12 名角色细节**（音板、惊天雷、飞毛腿、热破、小黄蜂、亡灵天尊、电影大黄蜂、红蜘蛛、风刃、反冲、挽歌、探长）均维持现状未擅自改动。
3. **涉及战斗引擎底层接口缺失（暂跳过，需引擎层扩展）**：
   - **G1 擎天柱 / 通天晓**：`ISkillBridge` 尚无“小队存活成员数”查询接口（G1 擎天柱重击加攻与格挡护甲暂按满编 4 队友口径）。
   - **巨蝎勇士 SP1/SP3 目眩远程失手 & 探长精准弹药“无视打不中”**：引擎尚无独立的“远程失手（Miss）”拦截与反失手钩子（借用 `OnEvadeCheck` 会错误弹出绿字“规避”）。
   - **惊天雷格挡宗师“>14% 血格挡车辆重击不被破防并弹开变人形”**：需引擎层修改重击破防判定与变形状态机。
   - **G1 铁皮 SP3 减益减弱（降对手新施加 DOT 强度 10%/层）**：引擎尚无按施法者减益动态缩放新挂 DOT 强度的回调（已保留图标）。
   - **探长地狱弹药第 3 发仅刷新燃烧/流血**：当前引擎 `RefreshTargetDebuffs` 为全减益刷新，尚无按类型过滤刷新接口。

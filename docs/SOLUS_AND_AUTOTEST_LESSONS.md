# 赛天骄集成、靶场剧本编写与战斗表现避坑指南

> 沉淀自 2026-12-21/22 `kmcgo` 分支赛天骄（`solus_gs`）全链路开发与 PC 无头/GUI 实机靶场验收。

---

## 1. 靶场剧本编写避坑规范

### 1.1 不要把易冲突的机制混搭在同一场
- **反例**：将「2 次后撤得蓝盾 + 重击远程穿透 + `M-L-L-L-L` 流芳蓝转紫 + 狂飙反击触发紫盾回血」全塞进同一个剧本。后撤两次把距离拉到 `dist=49` 导致重击挥空，同时对手的远程子弹容易打断随后的冲刺起手。
- **正例**：拆分为职责单一、距离清晰的独立剧本：
  - `#2` 专测：免疫黑暗燃烧 + 空闪无盾 / 闪避对手近战冲刺得蓝盾 + `M-L-L-L-L` 蓝转紫 -> 3s 受击回血 -> 6s 降抗期间对手再次反击验证 `+50%` 伤害；
  - `#5` 专测：中距离（`dist ~ 18`）迎着对手远程弹道直接 `HEAVY`，清晰验证黄色免疫标、无伤穿弹并砸中对手。

### 1.2 敌人攻击与我方“极限闪避”窗口对齐
- **技能侧双序判定**（参考 `MovieBumblebeeSkill` / `JazzSkill` / `SolusPrimeSkill`）：
  - **绝不能**在 `OnDodgeEnter` 里无条件发奖（否则原地空闪白嫖护盾/增益）。
  - 必须双向接住两种先后顺序，并加 `800ms` 防重复冷却：
    1. 对手先出招、我方后闪：`OnDodgeEnter` 检查 `env.IsMeleeAttacking(opp) || env.IsDashing(opp)` 或 `oppMeleeMs`/`oppDashMs` 在 `650ms` 内；
    2. 我方先闪、对手紧接着出招：**必须重写 `OnOpponentAttackStart`**（注意：`TftfSkillDispatcher.NotifyAttackStart` 对防守方派发的是 `OnOpponentAttackStart`，**不是** `OnAttackStart`！），检查 `env.GetLastBackdashMs(self)` 在 `650ms` 内。
- **剧本侧对齐方法**：
  - 剧本开头先做一次对手静止时的 `DODGE:1` 作为**负向验证**（断言 `solus_blue_shield` 不增加）；
  - 第二次 `DODGE:1` 提前约 `30ms` 对齐对手的 `DASH:1`（例如 `p1` 在 `1400ms` 冲刺，`p0` 在 `1370ms` 后撤），既能稳定避开受击硬直又能命中 `650ms` 窗口。

### 1.3 连招节奏：PC 无头（~200fps）vs GUI（60fps）不断连铁律
- **根因**：`TftfAutotest.cs` 里单次 `LIGHT` 默认耗时 `0.05s + 0.16s = 0.21s`：
  - 直接写 `LIGHT:2` / `LIGHT:4` **太快**，后续点击在轻击取消窗口打开前就被吞掉；
  - 写 `WAIT:170` 在 60fps GUI 下因每段 `WaitForSeconds` 向上圆整 1 帧（`~16.7ms`）累计偏慢，容易在第 3 击后掉回 `PlayerIdleState`；
  - `DASH:1` 后立刻接 `LIGHT:1` 会吞掉第 1 下轻击。
- **黄金连招写法**（无头 & 60fps GUI 双通）：
  - **`M-L-L-M`**：`DASH:1` -> `WAIT:120` -> `LIGHT:1` -> `WAIT:150` -> `LIGHT:1` -> `WAIT:150` -> `MEDIUM:1`；
  - **`M-L-L-L-L`（5 连击）**：`DASH:1` -> `WAIT:130` -> `LIGHT:1` -> `WAIT:145` -> `LIGHT:1` -> `WAIT:145` -> `LIGHT:1` -> `WAIT:145` -> `LIGHT:1` -> **`WAIT:145` -> `LIGHT:1`（末尾兜底 1 击）**。满 5 连击后多余 1 次点击会被引擎安全忽略，可彻底消除 60fps 帧对齐抖动导致的末击丢失；
  - **`R-M-L`（`<= 500ms` 冲刺取消）**：`TftfAutotest` 的 `RANGED` 硬编码了 `0.45s` 后摇等待，必然超时；应先 `BACK:1` 拉开至远程距离，再调用 **`LIGHT:1`**（远程距离下自动开火但仅等 `0.16s`）紧接 `DASH:1` -> `WAIT:140` -> `LIGHT:1`；
  - **`L-M-L-M`**：前段 `L-M` 收尾会把对手击退至中距离，中间穿插 `BLOCK:800` + `WAIT:250`（等格挡硬直结束）让对手 `DASH:1` 贴脸，再接第二段 `LIGHT:1 -> WAIT:150 -> MEDIUM:1`；
  - **避开控制/眩晕期**：对手释放带眩晕的 SP（如铁皮 SP2）后，必须把 `WAIT` 留足到眩晕结束（如 `7200ms`）再按 `BACK` / `RANGED`。

---

## 2. 多跳假伤害（红字 / 白字）根源屏蔽方案

当技能通过 `OnFilterDamage` 将伤害过滤为 `0f` 并转为回血（如赛天骄紫盾 3s 受击回血、招牌 `<30% HP` 吃 DOT 转回血）时，容易出现**「绿字加血与假红字/假白字同时跳出」**的显示 Bug（血量实际纯涨未扣，纯属假飘字）：

1. **吃 DOT 跳假红字**：
   - `Damage_BuffEffect.OnTick` 根据 `_player.ApplyDamage(damage)` 的布尔返回值决定是否往 `_ftd` 塞红字飘字；
   - **修复**：在 `PlayerController.ApplyDamage` 中，`amount = UnitySkillBridge.FilterDamage(this, amount);` 之后立即加：
     ```csharp
     if (amount <= 0f) { return false; }
     ```
2. **紫盾受击跳假白字**：
   - `BattleArbiter.cs` 会用 `hitResultData.Damage` 弹出普通命中白字；
   - **修复**：在 `PlayerController.ReceiveHit` 中将 `ApplyDamage` 改为：
     ```csharp
     if (!ApplyDamage(result.Damage, knockoutIfDead: false)) { result.Damage = 0f; }
     ```
3. **回血绿字触发**：
   - `PlayerAttributes.ApplyHealing(amount)` 只改血量不弹字；
   - **修复**：在 `UnitySkillBridge.Heal` 中补充 `FloatingText_BuffEffect.Play(amount, f, HudFloatingTextStyleFlags.Healing);`。
4. **反编译文件双写铁律**：上述对 `PlayerController.cs` 的修改已同步固化到 `mono310/scripts/compat310.py`（`P_SKILL1b` 与 `P_SKILL1e`）。

---

## 3. 数值防双倍叠加与资源/环境避坑

- **禁止 JSON 与 C# 双重计算减抗/增伤**：
  - 如 `solus_rune_flowing_cd` 若在 `stat_modifiers.json` 配 `armor_break m=0.5` 又在 C# 乘 `ctx.ModifiedDamage *= 1.50f`，会叠成 `2.25x`。
  - 统一规范：JSON 仅负责图标与外观（`m=0.0`，如红色 `\ue60a` 图标），数值倍率 100% 收口到 C# 精确乘算（实测 `594.8 -> 892.2`，严格 `1.50x`）。
- **Buff 图标必须写 PUA 字段 `"t"`**：
  - 客户端图标由 `stat_mod_appears.json` 的 `"t"`（如 `"\ue914"` / `"\ue60a"`）与 `"tc"/"gt"/"gb"` 渲染，不读 `"ic"`。
- **Win64 本地加载 Android AssetBundle 改平台头**：
  - 用 `UnityPy` 将 PC 缓存副本改为 `StandaloneWindows64 (19)` 时，必须同时改私有字段 `f._m_target_platform = 19`（`SerializedFile.save()` 实际读取该私有字段），保存时传 `packer="lz4"` 并重新 `UnityPy.load` 校验。
- **Win64 GUI 连续测试防端口冲突与数据覆盖**：
  - 强杀 `TFTF.exe` 时子进程 `tftf_server.exe` 会残留占用 `:18090`/`:18080`，`run_pc_autotest.py` 必须在启动前同步 `taskkill /F /IM tftf_server.exe`；
  - 重编 Win64 会刷新 `buildGUID` 并触发重解压 `TFTF_Data\StreamingAssets\tftf_server.zip`，改完 `Server/` 后应运行 `tools/solus/refresh_win64_server_zip.py` 同步 zip 内文件。
- **GUI 可视化验证 HUD**：
  - `TftfAutotest.cs` 已支持读取 `banner=` 与 `gui_auto_quit=1`，在 GUI 模式下开场居中显示 3 秒测试内容倒计时，战斗中常驻顶部状态栏并实时展示当前步骤，测完自动优雅退出切下一场（无头模式下自动跳过，零性能开销）。

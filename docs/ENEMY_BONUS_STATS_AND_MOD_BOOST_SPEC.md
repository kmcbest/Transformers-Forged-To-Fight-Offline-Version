# 敌方额外攻击力加成（Bonus Attack）与高难地图/模块 Boost 接入规范

本文档记录 3.1.0 原生引擎中 **基础攻击力（Base Attack）** 与 **加成攻击力（Bonus Attack）** 的分离机制，以及后续在 `tftf-darabat` 中制作**高难度特殊地图、关卡节点（Node）与突袭模块（Mod）数值 Boost** 时的标准服务端/客户端契约，避免重复反查 3.1.0 源码。

---

## 1. 3.1.0 引擎原生三层属性架构（真理源）

在 3.1.0 反编译源码中，所有战斗数值属性（`StatAttribute`）原生维护三层值：

| 字段 / 方法 | 源码位置 | 含义 |
| :--- | :--- | :--- |
| `_baseValue` / `GetBase()` | `StatAttribute.cs` | 角色同星、同阶、同级未受任何节点/模块/克制/局内 Buff 加成的**裸基础值** |
| `_modifiedBaseValue` / `GetModifiedBaseValue()` | `StatAttribute.cs` | 进战时经关卡节点、突袭模块、协同、精通及职业克制放大后的**开局面板值** |
| `_safeValue` / `Get()` | `StatAttribute.cs` | 局内叠加实时 Buff 后的**当前实时值** |

### 关键源码锚点
- `PlayerAttributes.cs`：
  ```csharp
  public float BaseAttack => _attack.GetBase();
  public float Attack => _attack.Get();

  // 初始化时分别写入裸基础攻击 (_baseAttributes.Attack) 与加成后开局攻击 (_attributes.Attack + 职业克制增量)
  SetStatAttributeBaseValue(
      "attack",
      _baseAttributes.Attack,
      (float)_attributes.Attack + (float)_baseAttributes.Attack * (num2 - 1f)
  );
  ```
- `GetAttributeModValue_BuffValue.cs`（原版引擎计算 `bonus Attack` 的原生取值器）：
  ```csharp
  return _attribute.Get() - _attribute.GetBase();
  ```

> **核心结论**：原版技能描述中出现的 **`enemies' bonus Attack`（敌人攻击力加成）**，在引擎底层就是：
> $$\text{BonusAttack} = \max(0,\ \text{Attributes.Attack} - \text{Attributes.BaseAttack})$$

---

## 2. 服务端下发契约（后续做高难地图 / 模块 Boost 必读）

为了让客户端自动、准确地算出 `BaseAttack` 与 `BonusAttack`，**无需新增任何私有协议字段**，只需严格遵守 3.1.0 原生数据的两路分工：

1. **裸基础属性路（`/bcg/getBaseHeroData`）**：
   - 始终返回 `(bid, star, rank, level)` 对应的**未加成裸面板**（客户端写入 `_baseAttributes` → `Attributes.BaseAttack`）。
   - **严禁**在 `getBaseHeroData` 中混入地图节点或模块倍率，否则 `Attack - BaseAttack` 会归零，导致所有依赖 `bonus Attack` 的技能失效。
2. **入场实战属性路（`battleEnemy` / 棋盘节点敌人 / 突袭守卫数据）**：
   - 当高难关卡节点或突袭模块对敌人施加面板 Boost（例如 `+200% 攻击力`、`+300% 生命值`）时，直接把入场敌人数据中的 `attack`（及 `max_hp`）乘上对应总倍率（客户端写入 `_attributes` → `Attributes.Attack`）。
   - 客户端进入战斗后，会自动得到：
     - `Attributes.BaseAttack` = 裸面板攻击
     - `Attributes.Attack` = Boost 后攻击（叠加职业克制及局内攻击 Buff）
     - `GetBonusAttack()` = 节点/模块/克制/局内 Buff 带来的全部额外攻击力

---

## 3. 客户端技能底座标准 API

`ISkillBridge` 与 `UnitySkillBridge` 已完成统一封装（同时已接入无头单测 `MockSkillBridge`）：

| 方法 | 实现位置 | 返回值说明 |
| :--- | :--- | :--- |
| `env.GetAttack(p)` | `SkillTypes.cs` / `UnitySkillBridge.cs` | 当前实时总攻击力 `f.Attributes.Attack` |
| `env.GetBaseAttack(p)` | `SkillTypes.cs` / `UnitySkillBridge.cs` | 裸基础攻击力 `f.Attributes.BaseAttack` |
| `env.GetBonusAttack(p)` | `SkillTypes.cs` / `UnitySkillBridge.cs` | 额外攻击力加成 `Mathf.Max(0f, Attack - BaseAttack)` |

### 典型用法示例：惊天雷招牌“上升（Ascension）”
- 规则：开局时，每 1 级招牌能力，获得相当于敌方 `bonus Attack` `0.2%` 的攻击力（满 100 级为 `20%`）。
- 实现（`mono310/launcher/shell/Tftf/Skills/Bots/ThundercrackerSkill.cs`）：
  ```csharp
  float oppBonusAtk = env.GetBonusAttack(opp);
  if (oppBonusAtk > 0f)
  {
      float addedAtk = oppBonusAtk * 0.002f * (float)sigLvl;
      float myBaseAtk = env.GetBaseAttack(p);
      float mult = (myBaseAtk > 0f) ? (addedAtk / myBaseAtk) : 0f;
      // 挂上 thundercracker_sig_atk_buff 并在 OnHitConnected 中按 (1 + mult) 放大伤害
  }
  ```
- 兜底兼容：若对手 `GetBonusAttack(opp) == 0`（如无节点加成的常规对战），但开局挂了仅由 C# 侧结算的 `attack_buff` 类增益，则回退按 `0.2% × sigLvl` 触发。

---

## 4. 无头单测写法（`tools/test_skills_csharp.cs`）

`MockSkillBridge` 提供独立数组 `BaseAtk[2]`（默认与 `Atk[2]` 同为 `200f`，因此常规测试默认 `BonusAttack == 0`）。测试模块/节点 Boost 场景时，只需拉高 `Atk[opp]`：

```csharp
env.BaseAtk[1] = 200f;
env.Atk[1] = 1000f; // 模拟 +400% 模块/节点攻击加成 => GetBonusAttack(1) == 800f
```

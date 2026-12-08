#include "../skill_types.h"
#include "../skill_env.h"
#include <string.h>

// ===========================================================================
// 惊破天 (Galvatron) 技能模块
// Bot ID: galvatron_gs_voyager2016 | 职业: 破坏系 (Demolition)
// ===========================================================================
// 1. [被动 - 黑暗能量充能 + 专属紫光特效]
//    - 在远程攻击距离 (!skill_is_in_melee_range) 格挡时，每 65ms 获得 1 层黑暗能量充能 (无倒计时)
//    - 充能过程中激活惊破天专属全身紫光 VFX ("charge" -> move_galvatron_channel_01)
//    - 达到 30 层之前停止格挡，每 65ms 失去 1 层充能并熄灭充能紫光
//    - 达到 30 层之后停止格挡不会流失，转而触发满能震荡特效 ("charge_done") 并开启 6 秒倒计时
//    - 充能过程中格挡精通 +20% (buff p.block_proficiency=0.20)
// 2. [觉醒技 - 宇宙大帝的意志]
//    - 完全充能 (30层) 时，按 (对手已损失生命比例 * 0.5) 概率获得 6s 不可阻挡，并在 6s 内获得 30% 最大能量 (0.90格)
// 3. [被动 - 远程/暴伤/连招暴击/重击黑暗燃烧]
//    - 每层充能提升远程伤害 +5% 与近战暴击伤害 +5%
//    - L4 与 M2 命中增加 50% 暴击几率 (无图标)
//    - 重击命中每层充能 1.7% 概率消耗全部充能并造成 140% ATK 即时黑暗燃烧伤害
// 4. [SP1/SP2/SP3]
//    - SP1 末击：每层充能 2% 概率眩晕 3s
//    - SP2：发动时暂停 6s 倒计时，末击每层充能 2% 概率消耗全部充能并造成 140% ATK 黑暗燃烧；未消耗则继续倒计时
//    - SP3：发动暂停倒计时并立即获 30 层充能；末击每层 3.3% (30层=100%) 消耗全部充能并造成 140% ATK 黑暗燃烧
// ===========================================================================

static int      s_charges[2]           = {0, 0};
static int      s_blocking[2]          = {0, 0};
static int      s_charging_started[2]  = {0, 0};
static int      s_vfx_charge_on[2]     = {0, 0};
static int      s_vfx_full_on[2]       = {0, 0};
static int      s_full_timer_active[2] = {0, 0};
static int64_t  s_full_timer_rem_ms[2] = {0, 0};
static int      s_sp_paused[2]         = {0, 0};
static uint64_t s_last_tick_ms[2]      = {0, 0};
static uint64_t s_charge_accum_ms[2]   = {0, 0};
static int      s_power_ticks_left[2]  = {0, 0};
static uint64_t s_next_power_ms[2]     = {0, 0};
static int      s_unicron_rolled[2]    = {0, 0};

static void galvatron_set_vfx(int p, int want_charge, int want_full) {
    if (want_charge && !s_vfx_charge_on[p]) {
        s_vfx_charge_on[p] = 1;
        skill_apply_buff_dur(p, "galvatron_channel_vfx", -1.0f);
        skill_play_bot_move(p, "charge");
        skill_log("GALVATRON_VFX: P%d started channel glow ('charge')", p);
    } else if (!want_charge && s_vfx_charge_on[p]) {
        s_vfx_charge_on[p] = 0;
        skill_consume_buff(p, "galvatron_channel_vfx", 99);
        skill_stop_bot_move(p, "charge");
        skill_log("GALVATRON_VFX: P%d stopped channel glow ('charge')", p);
    }

    if (want_full && !s_vfx_full_on[p]) {
        s_vfx_full_on[p] = 1;
        skill_apply_buff_dur(p, "galvatron_channel_full_vfx", -1.0f);
        skill_play_bot_move(p, "charge_done");
        skill_log("GALVATRON_VFX: P%d started full buildup VFX ('charge_done')", p);
    } else if (!want_full && s_vfx_full_on[p]) {
        s_vfx_full_on[p] = 0;
        skill_consume_buff(p, "galvatron_channel_full_vfx", 99);
        skill_stop_bot_move(p, "charge_done");
    }
}

static void galvatron_consume_all_charges(int p, const char* reason) {
    if (s_charges[p] > 0 || s_full_timer_active[p]) {
        s_charges[p] = 0;
        s_full_timer_active[p] = 0;
        s_full_timer_rem_ms[p] = 0;
        s_charge_accum_ms[p] = 0;
        s_unicron_rolled[p] = 0;
        skill_consume_buff(p, "galvatron_dark_energy_charge", 99);
        skill_consume_buff(p, "galvatron_dark_energy_full_cd", 99);
        galvatron_set_vfx(p, 0, 0);
        skill_log("GALVATRON_CONSUME: P%d consumed all dark charges (%s)", p, reason);
    }
}

static void galvatron_trigger_unicron_will(int p) {
    if (s_unicron_rolled[p]) return;
    s_unicron_rolled[p] = 1;
    int opp = (p == 0) ? 1 : 0;
    float opp_hp_r = skill_get_hp_ratio(opp);
    if (opp_hp_r < 0.0f) opp_hp_r = 1.0f;
    if (opp_hp_r > 1.0f) opp_hp_r = 1.0f;
    float chance = (1.0f - opp_hp_r) * 0.50f;
    if (skill_random_float() < chance) {
        skill_set_unstoppable(p, 6000);
        skill_apply_buff_dur(p, "galvatron_unicron_unstoppable", 6.0f);
        skill_apply_buff_dur(p, "galvatron_unicron_power", 6.0f);
        s_power_ticks_left[p] = 12; // 12 * 0.5s = 6s, 0.075 格/次 = 0.90 格 (30% 最大能量)
        s_next_power_ms[p] = skill_now_ms() + 500;
        skill_overlay("[%s] 宇宙大帝的意志！6秒不可阻挡与能量涌流！",
                      p == 0 ? "惊破天" : "敌方惊破天");
        skill_log("GALVATRON_UNICRON: P%d full charge triggered Unicron's Will (chance=%.1f%%)",
                  p, chance * 100.0f);
    }
}

static void galvatron_reach_full_30(int p) {
    s_charges[p] = 30;
    s_full_timer_active[p] = 1;
    s_full_timer_rem_ms[p] = 6000;
    if (!s_sp_paused[p]) {
        skill_apply_buff_dur(p, "galvatron_dark_energy_full_cd", 6.0f);
    }
    galvatron_set_vfx(p, 0, 1);
    galvatron_trigger_unicron_will(p);
    skill_overlay("[%s] 黑暗能量满层 (30/30)！", p == 0 ? "惊破天" : "敌方惊破天");
    skill_log("GALVATRON_FULL: P%d reached 30 dark energy charges -> 6s timer armed", p);
}

static void galvatron_on_fight_reset(int player_index) {
    if (player_index >= 0 && player_index < 2) {
        galvatron_set_vfx(player_index, 0, 0);
        s_charges[player_index]           = 0;
        s_blocking[player_index]          = 0;
        s_charging_started[player_index]  = 0;
        s_full_timer_active[player_index] = 0;
        s_full_timer_rem_ms[player_index] = 0;
        s_sp_paused[player_index]         = 0;
        s_last_tick_ms[player_index]      = skill_now_ms();
        s_charge_accum_ms[player_index]   = 0;
        s_power_ticks_left[player_index]  = 0;
        s_next_power_ms[player_index]     = 0;
        s_unicron_rolled[player_index]    = 0;
        skill_consume_buff(player_index, "galvatron_dark_energy_charge", 99);
        skill_consume_buff(player_index, "galvatron_dark_energy_full_cd", 99);
        skill_consume_buff(player_index, "galvatron_unicron_unstoppable", 99);
        skill_consume_buff(player_index, "galvatron_unicron_power", 99);
    }
}

static void galvatron_on_block_state(int player_index, int entered) {
    if (player_index < 0 || player_index >= 2) return;
    const char* bid = skill_get_bot_id(player_index);
    if (!bid || strstr(bid, "galvatron") == NULL) return;

    s_blocking[player_index] = entered ? 1 : 0;
    if (!entered) {
        s_charging_started[player_index] = 0;
        if (!s_full_timer_active[player_index]) {
            galvatron_set_vfx(player_index, 0, 0);
        }
    }
}

static void galvatron_on_hitreact_enter(int player_index) {
    if (player_index < 0 || player_index >= 2) return;
    const char* bid = skill_get_bot_id(player_index);
    if (!bid || strstr(bid, "galvatron") == NULL) return;
    s_blocking[player_index] = 0;
    s_charging_started[player_index] = 0;
    if (!s_full_timer_active[player_index]) {
        galvatron_set_vfx(player_index, 0, 0);
    }
}

static void galvatron_on_special_state(int player_index, int sp_level, int entered) {
    if (player_index < 0 || player_index >= 2) return;
    const char* bid = skill_get_bot_id(player_index);
    if (!bid || strstr(bid, "galvatron") == NULL) return;

    if (entered && (sp_level == 2 || sp_level == 3)) {
        s_sp_paused[player_index] = 1;
        s_charging_started[player_index] = 0;
        if (s_full_timer_active[player_index]) {
            // 真正暂停 UI 倒计时条（保留剩余毫秒到退出 SP2/SP3 再恢复）
            skill_consume_buff(player_index, "galvatron_dark_energy_full_cd", 99);
            skill_log("GALVATRON_SP_PAUSE: P%d SP%d paused full countdown (rem_ms=%lld)",
                      player_index, sp_level, (long long)s_full_timer_rem_ms[player_index]);
        }
        if (sp_level == 3) {
            // SP3 发动立即额外获得 30 个黑暗能量充能 (最大 60 层)，无新增倒计时且原有倒计时保持暂停
            int add = 30;
            if (s_charges[player_index] + add > 60) {
                add = 60 - s_charges[player_index];
            }
            for (int i = 0; i < add; i++) {
                skill_apply_buff_dur(player_index, "galvatron_dark_energy_charge", -1.0f);
            }
            s_charges[player_index] += add;
            galvatron_set_vfx(player_index, 0, 1);
            galvatron_trigger_unicron_will(player_index);
            skill_log("GALVATRON_SP3_CHARGE: P%d granted %d charges on SP3 start (total=%d/60)",
                      player_index, add, s_charges[player_index]);
        }
    } else if (!entered && (sp_level == 2 || sp_level == 3)) {
        s_sp_paused[player_index] = 0;
        if (s_full_timer_active[player_index] && s_full_timer_rem_ms[player_index] > 0 && s_charges[player_index] > 0) {
            skill_apply_buff_dur(player_index, "galvatron_dark_energy_full_cd",
                                 (float)s_full_timer_rem_ms[player_index] / 1000.0f);
            skill_log("GALVATRON_SP_RESUME: P%d SP%d resumed full countdown (rem_ms=%lld, charges=%d)",
                      player_index, sp_level, (long long)s_full_timer_rem_ms[player_index], s_charges[player_index]);
        } else if (!s_full_timer_active[player_index] && s_charges[player_index] >= 30) {
            galvatron_reach_full_30(player_index);
        }
    }
}

static void galvatron_on_simulation_tick(uint64_t now_ms) {
    for (int p = 0; p < 2; p++) {
        const char* bid = skill_get_bot_id(p);
        if (!bid || strstr(bid, "galvatron") == NULL) continue;

        if (s_last_tick_ms[p] == 0) {
            s_last_tick_ms[p] = now_ms;
            continue;
        }
        uint64_t dt_ms = now_ms - s_last_tick_ms[p];
        s_last_tick_ms[p] = now_ms;

        // 1. 觉醒能量流：6 秒内回复 30% 最大能量 (12 x 0.075 = 0.90 格)
        if (s_power_ticks_left[p] > 0 && now_ms >= s_next_power_ms[p]) {
            s_power_ticks_left[p]--;
            s_next_power_ms[p] = now_ms + 500;
            skill_add_mana(p, 0.075f);
        }

        // 2. SP2 / SP3 期间完全暂停充能与倒计时（既不衰减也不倒计时）
        if (s_sp_paused[p]) {
            continue;
        }

        // 2.1 满层后的 6 秒倒计时逻辑
        if (s_full_timer_active[p]) {
            s_full_timer_rem_ms[p] -= (int64_t)dt_ms;
            if (s_full_timer_rem_ms[p] <= 0) {
                galvatron_consume_all_charges(p, "6s_full_timer_expired");
            }
            continue;
        }

        // 3. 充能阶段 (< 30 层)：只有在远程距离开始格挡后才激活充能；一旦开启充能，只要不松手且未被击倒就可一直充
        int is_blocking_now = s_blocking[p] || (skill_get_block_enter_ms(p) > 0);
        int in_hitreact = skill_is_hitreacting(p);
        int is_ranged_dist = !skill_is_in_melee_range(p);

        if (is_blocking_now && !in_hitreact) {
            if (!s_charging_started[p] && is_ranged_dist) {
                s_charging_started[p] = 1;
                skill_log("GALVATRON_CHARGE: P%d started dark energy charge at ranged distance", p);
            }
            if (s_charging_started[p]) {
                galvatron_set_vfx(p, 1, 0);
                s_charge_accum_ms[p] += dt_ms;
                while (s_charge_accum_ms[p] >= 65 && s_charges[p] < 30) {
                    s_charge_accum_ms[p] -= 65;
                    s_charges[p]++;
                    skill_apply_buff_dur(p, "galvatron_dark_energy_charge", -1.0f);
                    if (s_charges[p] >= 30) {
                        s_charging_started[p] = 0;
                        galvatron_reach_full_30(p);
                        break;
                    }
                }
            } else {
                galvatron_set_vfx(p, 0, 0);
                s_charge_accum_ms[p] = 0;
            }
        } else {
            s_charging_started[p] = 0;
            galvatron_set_vfx(p, 0, 0);
            if (!is_blocking_now && s_charges[p] > 0) {
                s_charge_accum_ms[p] += dt_ms;
                while (s_charge_accum_ms[p] >= 65 && s_charges[p] > 0) {
                    s_charge_accum_ms[p] -= 65;
                    s_charges[p]--;
                    skill_consume_buff(p, "galvatron_dark_energy_charge", 1);
                }
            } else {
                s_charge_accum_ms[p] = 0;
            }
        }
    }
}

static int galvatron_on_crit_chance_mod(int player_index, int atk_level, float* out_bonus) {
    if (player_index < 0 || player_index >= 2 || !out_bonus) return 0;
    const char* bid = skill_get_bot_id(player_index);
    if (!bid || strstr(bid, "galvatron") == NULL) return 0;

    // L4 (light_idx == 3) 与 M2 (med_idx == 1) +50% 暴击几率 (无图标)
    if (atk_level == 1 && skill_get_combo_light_index(player_index) >= 3) {
        *out_bonus += 0.50f;
        return 1;
    }
    if (atk_level == 2 && skill_get_combo_medium_index(player_index) >= 1) {
        *out_bonus += 0.50f;
        return 1;
    }
    return 0;
}

static int galvatron_on_test_roll(SkillTestRollContext* ctx, int* out_res) {
    (void)out_res;
    if (!ctx || !ctx->owner_bot_id || strstr(ctx->owner_bot_id, "galvatron") == NULL) return 0;
    if (!ctx->is_ranged && ctx->current_special_index == 0 && !ctx->is_heavy &&
        (ctx->last_hit_index == 1 || ctx->last_hit_index >= 3) && ctx->p_chance) {
        *ctx->p_chance += 0.50f;
    }
    return 0;
}

static void galvatron_on_hit_connected(SkillHitContext* ctx) {
    if (!ctx || !ctx->attacker_bot_id || strstr(ctx->attacker_bot_id, "galvatron") == NULL) return;
    int ap = ctx->attacker_player_index;
    int tp = ctx->target_player_index;
    int charges = s_charges[ap];

    // 1. 每层充能提升远程攻击 +5% 伤害
    if (ctx->is_ranged && charges > 0) {
        ctx->modified_damage *= (1.0f + 0.05f * (float)charges);
        skill_apply_buff_dur(ap, "galvatron_dark_ranged_boost", 0.5f);
    }

    // 2. 每层充能提升近战暴击 +5% 伤害
    if (!ctx->is_ranged && ctx->special_index == 0 && ctx->is_crit && charges > 0) {
        ctx->modified_damage *= (1.0f + 0.05f * (float)charges);
        skill_apply_buff_dur(ap, "galvatron_dark_crit_damage", 0.5f);
    }

    // 3. 重击命中：每层充能 1.7% 概率消耗全部充能并造成 140% ATK 即时黑暗燃烧
    if (ctx->is_heavy && !ctx->is_blocked && charges > 0) {
        float chance = 0.017f * (float)charges;
        if (skill_random_float() < chance) {
            float burn_dmg = skill_get_attack(ap) * 1.40f;
            skill_deal_damage(tp, burn_dmg);
            skill_apply_buff_dur(tp, "galvatron_heavy_dark_burn", 0.5f);
            galvatron_consume_all_charges(ap, "heavy_dark_burn");
            skill_overlay("[%s] 重击黑暗燃烧！造成 %.0f 即时伤害！",
                          ap == 0 ? "惊破天" : "敌方惊破天", burn_dmg);
        }
    }

    // 4. SP1 最后一击：每层充能 2% 概率眩晕对手 3 秒
    if (ctx->special_index == 1 && ctx->is_last_hit && !ctx->is_blocked && charges > 0) {
        float stun_chance = 0.02f * (float)charges;
        if (stun_chance > 1.0f) stun_chance = 1.0f;
        if (skill_random_float() < stun_chance) {
            skill_apply_buff_dur(tp, "galvatron_sp1_stun", 3.0f);
            skill_stun_player(tp, 3.0f);
            skill_log("GALVATRON_SP1_STUN: P%d stunned P%d for 3.0s (charges=%d, ch=%.0f%%)",
                      ap, tp, charges, stun_chance * 100.0f);
        }
    }

    // 5. SP2 最后一击：每层充能 2% 概率消耗全部充能并造成 140% ATK 黑暗燃烧
    if (ctx->special_index == 2 && ctx->is_last_hit && !ctx->is_blocked && charges > 0) {
        float burn_chance = 0.02f * (float)charges;
        if (burn_chance > 1.0f) burn_chance = 1.0f;
        if (skill_random_float() < burn_chance) {
            float burn_dmg = skill_get_attack(ap) * 1.40f;
            skill_deal_damage(tp, burn_dmg);
            skill_apply_buff_dur(tp, "galvatron_sp2_dark_burn", 0.5f);
            galvatron_consume_all_charges(ap, "sp2_dark_burn");
            skill_overlay("[%s] SP2 黑暗燃烧！造成 %.0f 即时伤害！",
                          ap == 0 ? "惊破天" : "敌方惊破天", burn_dmg);
        }
    }

    // 6. SP3 最后一击：每层充能 3.3% (30层视为 100%) 消耗全部充能并造成 140% ATK 黑暗燃烧
    if (ctx->special_index == 3 && ctx->is_last_hit && charges > 0) {
        float burn_chance = (charges >= 30) ? 1.0f : (0.033f * (float)charges);
        if (skill_random_float() < burn_chance) {
            float burn_dmg = skill_get_attack(ap) * 1.40f;
            skill_deal_damage(tp, burn_dmg);
            skill_apply_buff_dur(tp, "galvatron_sp3_dark_burn", 0.5f);
            galvatron_consume_all_charges(ap, "sp3_dark_burn");
            skill_overlay("[%s] SP3 黑暗燃烧！造成 %.0f 即时伤害！",
                          ap == 0 ? "惊破天" : "敌方惊破天", burn_dmg);
        }
    }
}

BotSkillModule g_module_galvatron = {
    .bot_prefix          = "galvatron",
    .display_name_zh     = "惊破天",
    .on_hit_connected    = galvatron_on_hit_connected,
    .on_test_roll        = galvatron_on_test_roll,
    .on_crit_chance_mod  = galvatron_on_crit_chance_mod,
    .on_block_state      = galvatron_on_block_state,
    .on_hitreact_enter   = galvatron_on_hitreact_enter,
    .on_special_state    = galvatron_on_special_state,
    .on_simulation_tick  = galvatron_on_simulation_tick,
    .on_fight_reset      = galvatron_on_fight_reset,
};

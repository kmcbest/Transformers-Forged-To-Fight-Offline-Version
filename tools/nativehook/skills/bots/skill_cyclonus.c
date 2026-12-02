#include "../skill_types.h"
#include "../skill_env.h"
#include <string.h>

// ===========================================================================
// 狂飙 (Cyclonus UW-06) 技能模块
// Bot ID: cyclonus_gs_uw06
// ===========================================================================
// 1. 被动 黑暗能量 (0xE90A): 满一格能量获得 1 层黑暗能量 (+30% ATK, 6s, 上限 3 层)
// 2. 被动 黑暗场 (0xE701) + 觉醒 黑暗奴役 (0xE810):
//    - 获得黑暗能量时 或 持有黑暗能量使用 L4/M2 命中时，释放黑暗场脉冲
//    - 造成黑暗燃烧即时伤害 20% * (1 + 120%) = 44% ATK；70% 概率驱散 1 个增益 (对手不可阻挡时 100%)
//    - 具有不可阻挡增益的对手冲向狂飙时：立即获得黑暗能量、驱散不可阻挡、施加 1.5s 眩晕 (+脉冲)
// 3. SP1 护甲穿透: 100% 护甲穿透
// 4. SP2 不可防御: 最后一击 (全 1 击) 不可防御
// 5. 训诫1 (0xE507): 被近战击中 5 次 -> 9s 28% 抗性增益 (1~4 灰标计数，5 变蓝)
// 6. 训诫2 (0xE41B): 远程普攻命中 6 次 -> 7s 远程增益 (+25% 伤害, +40% 射速) (1~5 灰标计数，6 变橙)
// 7. 训诫3 (0xE412): 近战命中 10 次 -> 7s 25% 近战增益 (1~9 灰标计数，10 变橙)
// 8. SP3 黑暗场 (0xE90A): 获得黑暗能量并在 10s 内每秒释放 1 次黑暗场脉冲，放完移除黑暗能量图标
// ===========================================================================

static int      s_last_power_bars[2]     = {0, 0};
static int      s_sp2_active[2]          = {0, 0};
static int      s_sp3_pulses_left[2]     = {0, 0};
static uint64_t s_sp3_next_pulse_ms[2]   = {0, 0};
static uint64_t s_last_dash_counter_ms[2]= {0, 0};
static int      s_disc1_hits[2]          = {0, 0};
static uint64_t s_disc1_end_ms[2]        = {0, 0};
static int      s_disc2_hits[2]          = {0, 0};
static int      s_disc3_hits[2]          = {0, 0};
static uint64_t s_disc3_end_ms[2]        = {0, 0};

static int cyclonus_is_self(const char* bid) {
    return (bid != NULL && strstr(bid, "cyclonus") != NULL);
}

static const char* const k_cyclonus_general_buffs[] = {
    "attack_buff", "atk_buff", "atk_boost", "optimus_heavy_atk_buff",
    "optimus_sp1_atk_buff", "dark_energy", "frenzy",
    "ranged_boost", "ranged_buff", "crit_rate", "crit_damage",
    "power_gain", "power_rate_buff", "regen", "shield",
    "evade_melee", "evade_ranged", "unblockable", "resistance", "dmg_resist"
};

static int cyclonus_dispel_one_any(int tp, char* out_name, int out_len) {
    // 优先驱散不可阻挡
    if (skill_is_unstoppable(tp) || skill_has_buff(tp, "unstoppable")) {
        skill_consume_buff(tp, "unstoppable", 1);
        skill_set_unstoppable(tp, 0);
        if (out_name && out_len > 0) {
            strncpy(out_name, "unstoppable", (size_t)out_len - 1);
            out_name[out_len - 1] = '\0';
        }
        return 1;
    }
    if (skill_dispel_random_buff_by_category(tp, 1, 1, out_name, out_len) > 0) {
        return 1;
    }
    int n = (int)(sizeof(k_cyclonus_general_buffs) / sizeof(k_cyclonus_general_buffs[0]));
    for (int i = 0; i < n; i++) {
        if (skill_has_buff(tp, k_cyclonus_general_buffs[i])) {
            skill_consume_buff(tp, k_cyclonus_general_buffs[i], 1);
            if (out_name && out_len > 0) {
                strncpy(out_name, k_cyclonus_general_buffs[i], (size_t)out_len - 1);
                out_name[out_len - 1] = '\0';
            }
            return 1;
        }
    }
    return 0;
}

static void cyclonus_fire_dark_field_pulse(int ap, int tp, const char* reason) {
    if (ap < 0 || ap >= 2 || tp < 0 || tp >= 2) return;
    float atk = skill_get_attack(ap);
    if (atk <= 0.0f) atk = 2950.0f;

    // 被动 20% ATK + 觉醒 黑暗奴役 (+120%) = 44% ATK 即时黑暗燃烧伤害
    float dark_burn_dmg = atk * 0.20f * 2.20f;
    skill_deal_damage(tp, dark_burn_dmg);
    skill_apply_buff_dur(tp, "cyclonus_dark_burn_callout", 0.5f);

    int opp_unstop = (skill_is_unstoppable(tp) || skill_has_buff(tp, "unstoppable"));
    float nullify_chance = opp_unstop ? 1.0f : 0.70f;
    char dispelled[64] = {0};
    int did_dispel = 0;

    if (skill_random_float() < nullify_chance) {
        if (cyclonus_dispel_one_any(tp, dispelled, sizeof(dispelled))) {
            did_dispel = 1;
            skill_apply_buff_dur(tp, "cyclonus_dark_field_nullify", 0.5f);
        }
    }

    skill_overlay("[%s] 黑暗场脉冲(%s)！黑暗燃烧 %.0f%s！",
                  ap == 0 ? "狂飙" : "敌方狂飙",
                  reason ? reason : "脉冲",
                  dark_burn_dmg,
                  did_dispel ? " + 驱散增益" : "");
    skill_log("CYCLONUS_DARK_FIELD: P%d pulse (%s) on P%d -> dark_burn=%.1f (20%%*2.2), opp_unstop=%d, dispelled=%s",
              ap, reason ? reason : "pulse", tp, dark_burn_dmg, opp_unstop, did_dispel ? dispelled : "none");
}

static void cyclonus_grant_dark_energy(int p, float duration_s, const char* reason) {
    skill_apply_buff_dur(p, "cyclonus_dark_energy_power_fill", duration_s);
    cyclonus_fire_dark_field_pulse(p, 1 - p, reason);
}

static void cyclonus_start_sp3_storm(int p, uint64_t now_ms) {
    cyclonus_grant_dark_energy(p, 12.0f, "SP3黑暗能量");
    s_sp3_pulses_left[p] = 10;
    s_sp3_next_pulse_ms[p] = now_ms + 1000ULL;
    skill_log("CYCLONUS_SP3_START: P%d gained dark_energy & armed 10x 1s dark_field pulses", p);
}

static void cyclonus_on_fight_reset(int player_index) {
    if (player_index >= 0 && player_index < 2) {
        s_last_power_bars[player_index]      = 0;
        s_sp2_active[player_index]           = 0;
        s_sp3_pulses_left[player_index]      = 0;
        s_sp3_next_pulse_ms[player_index]    = 0;
        s_last_dash_counter_ms[player_index] = 0;
        s_disc1_hits[player_index]           = 0;
        s_disc1_end_ms[player_index]         = 0;
        s_disc2_hits[player_index]           = 0;
        s_disc3_hits[player_index]           = 0;
        s_disc3_end_ms[player_index]         = 0;
    }
}

static void cyclonus_on_simulation_tick(uint64_t now_ms) {
    for (int p = 0; p < 2; p++) {
        if (!cyclonus_is_self(skill_get_bot_id(p))) continue;

        // 1. 填满一格能量 -> 获得黑暗能量 (+30% ATK, 6s) + 释放黑暗场脉冲
        float mana = skill_get_mana(p);
        int bars = (mana >= 2.999f) ? 3 : (mana >= 1.999f) ? 2 : (mana >= 0.999f) ? 1 : 0;
        if (bars > s_last_power_bars[p]) {
            int gained = bars - s_last_power_bars[p];
            for (int i = 0; i < gained; i++) {
                cyclonus_grant_dark_energy(p, 6.0f, "满能量格");
            }
        }
        s_last_power_bars[p] = bars;

        // 2. SP3 10秒连续脉冲 (每秒 1 次，放完移除黑暗能量图标)
        if (s_sp3_pulses_left[p] > 0 && now_ms >= s_sp3_next_pulse_ms[p]) {
            s_sp3_pulses_left[p]--;
            s_sp3_next_pulse_ms[p] = now_ms + 1000ULL;
            cyclonus_fire_dark_field_pulse(p, 1 - p, "SP3每秒脉冲");
            if (s_sp3_pulses_left[p] == 0) {
                skill_consume_buff(p, "cyclonus_dark_energy_power_fill", 99);
                skill_log("CYCLONUS_SP3_END: P%d finished 10 dark_field pulses -> cleared dark_energy icon", p);
            }
        }
    }
}

static void cyclonus_on_attack_start(int attacker_index, int action_type) {
    if (attacker_index < 0 || attacker_index >= 2) return;
    int opp = 1 - attacker_index;
    if (!cyclonus_is_self(skill_get_bot_id(opp))) return;

    // 具有不可阻挡增益的对手冲向狂飙: 立即获得黑暗能量、驱散不可阻挡、造成 1.5s 眩晕 (+脉冲)
    if ((action_type == 32 || action_type == 2) &&
        (skill_is_unstoppable(attacker_index) || skill_has_buff(attacker_index, "unstoppable"))) {
        uint64_t now_ms = skill_now_ms();
        if (s_last_dash_counter_ms[opp] > 0 && now_ms - s_last_dash_counter_ms[opp] < 500ULL) {
            return;
        }
        s_last_dash_counter_ms[opp] = now_ms;

        skill_consume_buff(attacker_index, "unstoppable", 99);
        skill_set_unstoppable(attacker_index, 0);
        skill_apply_buff_dur(attacker_index, "cyclonus_unstoppable_counter_stun", 1.5f);
        skill_stun_player(attacker_index, 1.5f);
        cyclonus_grant_dark_energy(opp, 6.0f, "反制不可阻挡冲锋");
        skill_overlay("[%s] 黑暗场反制霸体冲锋！驱散+1.5秒眩晕！",
                      opp == 0 ? "狂飙" : "敌方狂飙");
        skill_log("CYCLONUS_COUNTER: P%d countered Unstoppable dash from P%d -> dark_energy + dispel + 1.5s stun",
                  opp, attacker_index);
    }
}

static void cyclonus_on_special_state(int player_index, int sp_level, int entered) {
    if (player_index < 0 || player_index >= 2) return;
    if (!cyclonus_is_self(skill_get_bot_id(player_index))) return;

    uint64_t now_ms = skill_now_ms();
    if (sp_level == 1 && entered) {
        skill_apply_buff_dur(player_index, "cyclonus_sp1_armor_pierce", 2.5f);
        skill_log("CYCLONUS_SP1: P%d activated 100%% armor_penetration", player_index);
    } else if (sp_level == 2) {
        s_sp2_active[player_index] = entered ? 1 : 0;
        if (entered) {
            skill_apply_buff_dur(player_index, "cyclonus_sp2_unblockable", 2.5f);
            skill_log("CYCLONUS_SP2: P%d armed Unblockable last hit", player_index);
        } else {
            skill_consume_buff(player_index, "cyclonus_sp2_unblockable", 99);
        }
    } else if (sp_level == 3 && entered) {
        cyclonus_start_sp3_storm(player_index, now_ms);
    }
}

static int cyclonus_on_unblockable_check(int attacker_player_index, int* out_unblockable) {
    if (attacker_player_index < 0 || attacker_player_index >= 2 || !out_unblockable) return 0;
    if (!cyclonus_is_self(skill_get_bot_id(attacker_player_index))) return 0;

    if (s_sp2_active[attacker_player_index]) {
        *out_unblockable = 1;
        return 1;
    }
    return 0;
}

static void cyclonus_on_buff_applied(SkillBuffAppliedContext* ctx) {
    if (!ctx || !ctx->modifier_id || !ctx->modifier_id[0]) return;
    int tp = ctx->target_player_index;
    if (tp < 0 || tp >= 2) return;

    if (strstr(ctx->modifier_id, "cyclonus_disc2_ranged_buff") != NULL) {
        skill_set_ranged_boost(tp, 7000, 0.25f, 0.40f);
        skill_log("CYCLONUS_DISC2: P%d ranged buff active (+25%% dmg, +40%% spd, 7.0s)", tp);
    } else if (strstr(ctx->modifier_id, "cyclonus_sp3_dark_field") != NULL) {
        if (s_sp3_pulses_left[tp] == 0) {
            cyclonus_start_sp3_storm(tp, ctx->now_ms);
        }
    }
}

static void cyclonus_on_hit_connected(SkillHitContext* ctx) {
    if (!ctx) return;
    uint64_t now_ms = skill_now_ms();

    // 1. 狂飙作为受击方：训诫1 (被对手近战攻击击中 5 次 -> 9s 28% 抗性)
    if (cyclonus_is_self(ctx->target_bot_id) && !ctx->is_blocked && !ctx->is_ranged) {
        int tp = ctx->target_player_index;
        if (tp >= 0 && tp < 2) {
            s_disc1_hits[tp]++;
            if (s_disc1_hits[tp] < 5) {
                skill_apply_buff_dur(tp, "cyclonus_disc1_counter", -1.0f);
                skill_log("CYCLONUS_DISC1_COUNT: P%d melee hit taken %d/5", tp, s_disc1_hits[tp]);
            } else {
                skill_consume_buff(tp, "cyclonus_disc1_counter", 99);
                s_disc1_hits[tp] = 0;
                s_disc1_end_ms[tp] = now_ms + 9000ULL;
                skill_apply_buff_dur(tp, "cyclonus_disc1_resistance", 9.0f);
                skill_overlay("[%s] 训诫1激活！获得 28%% 抗性 (9秒)！",
                              tp == 0 ? "狂飙" : "敌方狂飙");
                skill_log("CYCLONUS_DISC1: P%d reached 5 melee hits taken -> 9.0s 28%% resistance", tp);
            }
        }
    }

    // 2. 狂飙作为攻击方
    if (!cyclonus_is_self(ctx->attacker_bot_id) || ctx->is_blocked) return;

    int ap = ctx->attacker_player_index;
    int tp = ctx->target_player_index;
    if (ap < 0 || ap >= 2 || tp < 0 || tp >= 2) return;

    // 2a. SP1 100% 护甲穿透
    if (ctx->special_index == 1) {
        ctx->armor_penetration = 1.0f;
        skill_log("CYCLONUS_SP1_PIERCE: P%d SP1 hit %d armor_penetration=1.0", ap, ctx->hit_index);
    }

    // 2b. 训诫3 (+25% 近战伤害) 生效与 10 次近战命中计数
    if (!ctx->is_ranged) {
        if (skill_has_buff(ap, "cyclonus_disc3_melee_buff") || s_disc3_end_ms[ap] > now_ms) {
            ctx->modified_damage *= 1.25f;
        }
        s_disc3_hits[ap]++;
        if (s_disc3_hits[ap] < 10) {
            skill_apply_buff_dur(ap, "cyclonus_disc3_counter", -1.0f);
        } else {
            skill_consume_buff(ap, "cyclonus_disc3_counter", 99);
            s_disc3_hits[ap] = 0;
            s_disc3_end_ms[ap] = now_ms + 7000ULL;
            skill_apply_buff_dur(ap, "cyclonus_disc3_melee_buff", 7.0f);
            skill_overlay("[%s] 训诫3激活！获得 25%% 近战增益 (7秒)！",
                          ap == 0 ? "狂飙" : "敌方狂飙");
            skill_log("CYCLONUS_DISC3: P%d reached 10 melee hits -> 7.0s 25%% melee buff", ap);
        }
    }

    // 2c. 训诫2 (远程普攻命中 6 次 -> 7s 远程伤害+25% / 射速+40%)
    if (ctx->is_ranged && ctx->special_index == 0) {
        s_disc2_hits[ap]++;
        if (s_disc2_hits[ap] < 6) {
            skill_apply_buff_dur(ap, "cyclonus_disc2_counter", -1.0f);
        } else {
            skill_consume_buff(ap, "cyclonus_disc2_counter", 99);
            s_disc2_hits[ap] = 0;
            skill_apply_buff_dur(ap, "cyclonus_disc2_ranged_buff", 7.0f);
            skill_set_ranged_boost(ap, 7000, 0.25f, 0.40f);
            skill_overlay("[%s] 训诫2激活！远程伤害+25%% / 射速+40%% (7秒)！",
                          ap == 0 ? "狂飙" : "敌方狂飙");
            skill_log("CYCLONUS_DISC2: P%d reached 6 ranged hits -> 7.0s ranged buff", ap);
        }
    }

    // 2d. 黑暗场: 拥有黑暗能量时使用 L4 或 M2 命中 -> 释放黑暗场脉冲
    int is_l4 = (ctx->special_index == 0 && !ctx->is_ranged && ctx->action_type == 1 &&
                 (skill_get_combo_light_index(ap) >= 4 || ctx->hit_index == 3));
    int is_m2 = (ctx->special_index == 0 && !ctx->is_ranged && ctx->action_type == 2 &&
                 (skill_get_combo_medium_index(ap) >= 2 || ctx->hit_index == 1));
    if ((is_l4 || is_m2) && skill_has_buff(ap, "cyclonus_dark_energy_power_fill")) {
        cyclonus_fire_dark_field_pulse(ap, tp, is_l4 ? "L4收招" : "M2收招");
    }
}

static float cyclonus_on_filter_damage(int target_player_index, float final_damage) {
    if (target_player_index < 0 || target_player_index >= 2) return final_damage;
    if (!cyclonus_is_self(skill_get_bot_id(target_player_index))) return final_damage;

    uint64_t now_ms = skill_now_ms();
    if (skill_has_buff(target_player_index, "cyclonus_disc1_resistance") ||
        s_disc1_end_ms[target_player_index] > now_ms) {
        return final_damage * 0.72f;
    }
    return final_damage;
}

BotSkillModule g_module_cyclonus = {
    .bot_prefix           = "cyclonus",
    .display_name_zh      = "狂飙",
    .on_hit_connected     = cyclonus_on_hit_connected,
    .on_buff_applied      = cyclonus_on_buff_applied,
    .on_fight_reset       = cyclonus_on_fight_reset,
    .on_simulation_tick   = cyclonus_on_simulation_tick,
    .on_attack_start      = cyclonus_on_attack_start,
    .on_special_state     = cyclonus_on_special_state,
    .on_unblockable_check = cyclonus_on_unblockable_check,
    .on_filter_damage     = cyclonus_on_filter_damage,
};

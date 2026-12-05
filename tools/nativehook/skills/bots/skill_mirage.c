#include "../skill_types.h"
#include "../skill_env.h"
#include <string.h>

static int      s_heavy_active[2]        = {0, 0};
static uint64_t s_heavy_end_ms[2]        = {0, 0};
static int      s_incap_applied_cnt[2]   = {0, 0};
static uint64_t s_pf_cd_end_ms[2]        = {0, 0};
static int      s_sp_level[2]            = {0, 0};
static uint64_t s_sp2_enter_ms[2]        = {0, 0};
static int      s_sp2_hit0_done[2]       = {0, 0};
static int      s_sp1_speed_active[2]    = {0, 0};
static int32_t  s_agility_last_ev_id[2]  = {0, 0};
static uint64_t s_agility_last_ms[2]     = {0, 0};

static int mirage_is_self(const char* bid) {
    return (bid != NULL && strstr(bid, "mirage") != NULL);
}

static void mirage_on_fight_reset(int player_index) {
    if (player_index < 0 || player_index >= 2) return;
    s_heavy_active[player_index]       = 0;
    s_heavy_end_ms[player_index]       = 0;
    s_incap_applied_cnt[player_index]  = 0;
    s_pf_cd_end_ms[player_index]       = 0;
    s_sp_level[player_index]           = 0;
    s_sp2_enter_ms[player_index]       = 0;
    s_sp2_hit0_done[player_index]      = 0;
    s_sp1_speed_active[player_index]   = 0;
    s_agility_last_ev_id[player_index] = 0;
    s_agility_last_ms[player_index]    = 0;
    skill_set_ranged_boost(player_index, 0ULL, 0.0f, 0.0f);
}

static void mirage_on_attack_start(int player_index, int action_type) {
    if (player_index < 0 || player_index >= 2) return;
    if (!mirage_is_self(skill_get_bot_id(player_index))) return;

    if (action_type == 4 || action_type == 0x100) {
        s_heavy_active[player_index] = 1;
        s_heavy_end_ms[player_index] = skill_now_ms() + 1500ULL;
        if (!skill_has_buff(player_index, "mirage_heavy_range_evade")) {
            skill_apply_buff_dur(player_index, "mirage_heavy_range_evade", 1.5f);
        }

        // 重击净化所有燃烧伤害
        if (skill_has_buff(player_index, "burn") || skill_has_buff(player_index, "dmg_burn")) {
            skill_consume_buff(player_index, "burn", 99);
            skill_consume_buff(player_index, "dmg_burn", 99);
            skill_log("MIRAGE_HEAVY: P%d purified all burn debuffs", player_index);
        }
    }
}

static int mirage_on_ranged_pierce_check(int player_index, int atk_level) {
    (void)atk_level;
    if (player_index < 0 || player_index >= 2) return 0;
    if (!mirage_is_self(skill_get_bot_id(player_index))) return 0;
    if (s_heavy_active[player_index] || skill_is_heavy_attacking(player_index)) {
        return 1;
    }
    return 0;
}

static int mirage_on_unblockable_check(int attacker_player_index, int* out_unblockable) {
    if (attacker_player_index < 0 || attacker_player_index >= 2 || !out_unblockable) return 0;
    if (!mirage_is_self(skill_get_bot_id(attacker_player_index))) return 0;

    // K.E.R.S SP2: 近战攻击变得无法防御 (19s)，包含 SP2 自身末击近战飞踢与常规近战
    if (!skill_has_buff(attacker_player_index, "mirage_kers_sp2_unblockable")) {
        return 0;
    }

    if (skill_is_special_attacking(attacker_player_index)) {
        if (s_sp_level[attacker_player_index] == 2) {
            uint64_t now_ms = skill_now_ms();
            int hit1_window = s_sp2_hit0_done[attacker_player_index] ||
                              (s_sp2_enter_ms[attacker_player_index] > 0 && now_ms >= s_sp2_enter_ms[attacker_player_index] &&
                               (now_ms - s_sp2_enter_ms[attacker_player_index] >= 750ULL));
            if (hit1_window) {
                *out_unblockable = 1;
                return 1;
            }
        }
        return 0;
    }

    if (!skill_is_heavy_attacking(attacker_player_index) &&
        skill_get_current_action(attacker_player_index) != 8) {
        *out_unblockable = 1;
        return 1;
    }
    return 0;
}

static int mirage_on_power_gain_rate(int player_index, float* out_mult) {
    if (player_index < 0 || player_index >= 2 || !out_mult) return 0;
    if (!mirage_is_self(skill_get_bot_id(player_index))) return 0;

    if (skill_has_buff(player_index, "mirage_power_flow")) {
        *out_mult = 1.30f;
        return 1;
    }
    return 0;
}

static void mirage_clear_tactical_modes(int player_index) {
    if (player_index < 0 || player_index >= 2) return;
    skill_consume_buff(player_index, "mirage_mode_disruption", 99);
    skill_consume_buff(player_index, "mirage_mode_incapacitation", 99);
    skill_consume_buff(player_index, "mirage_mode_agility", 99);
    skill_consume_buff(player_index, "mirage_kers_sp1_speed", 99);
    skill_consume_buff(player_index, "mirage_kers_sp2_unblockable", 99);
    skill_consume_buff(player_index, "mirage_kers_sp3_atk", 99);
    s_sp1_speed_active[player_index] = 0;
    skill_set_ranged_boost(player_index, 0ULL, 0.0f, 0.0f);
}

static void mirage_on_special_state(int player_index, int sp_level, int entered) {
    if (player_index < 0 || player_index >= 2) return;
    if (!mirage_is_self(skill_get_bot_id(player_index))) return;

    if (!entered) {
        s_sp_level[player_index] = 0;
        s_sp2_enter_ms[player_index] = 0;
        s_sp2_hit0_done[player_index] = 0;
        return;
    }

    if (sp_level < 1 || sp_level > 3) return;
    s_sp_level[player_index] = sp_level;
    if (sp_level == 2) {
        s_sp2_enter_ms[player_index] = skill_now_ms();
        s_sp2_hit0_done[player_index] = 0;
    }

    // 1. 若为幻影自己发动特殊技：自动退出能量模式 + 清理上一模式的紫色/K.E.R.S橙色图标 + 激活新模式
    skill_consume_buff(player_index, "mirage_power_flow", 99);
    skill_consume_buff(player_index, "mirage_power_flow_cd", 99);
    s_pf_cd_end_ms[player_index] = 0;

    mirage_clear_tactical_modes(player_index);

    if (sp_level == 1) {
        skill_apply_buff_dur(player_index, "mirage_kers_sp1_speed", 19.0f);
        skill_set_ranged_boost(player_index, 19000ULL, 0.0f, 0.50f);
        s_sp1_speed_active[player_index] = 1;
        skill_apply_buff(player_index, "mirage_mode_disruption");
        skill_log("MIRAGE_SP1: P%d K.E.R.S Speed (+50%%, 19s) + Disruption Mode (exited Power Flow)", player_index);
    } else if (sp_level == 2) {
        skill_apply_buff_dur(player_index, "mirage_kers_sp2_unblockable", 19.0f);
        skill_apply_buff(player_index, "mirage_mode_incapacitation");
        skill_log("MIRAGE_SP2: P%d K.E.R.S Unblockable Melee (19s) + Incapacitation Mode (exited Power Flow)", player_index);
    } else if (sp_level == 3) {
        skill_apply_buff_dur(player_index, "mirage_kers_sp3_atk", 19.0f);
        skill_apply_buff(player_index, "mirage_mode_agility");
        skill_log("MIRAGE_SP3: P%d K.E.R.S +90%% ATK (19s) + Agility Mode (exited Power Flow)", player_index);
    }
}

static void mirage_on_opponent_special_state(int opponent_index, int sp_level, int entered) {
    if (opponent_index < 0 || opponent_index >= 2 || !entered || sp_level < 1 || sp_level > 3) return;
    int self_p = 1 - opponent_index;
    if (mirage_is_self(skill_get_bot_id(self_p))) {
        skill_apply_buff(self_p, "mirage_special_shield");
        skill_log("MIRAGE_SHIELD: P%d activated SP%d -> P%d gained Special Shield",
                  opponent_index, sp_level, self_p);
    }
}

static void mirage_grant_agility_atk(int evader_player_index, const char* reason) {
    if (evader_player_index < 0 || evader_player_index >= 2) return;
    if (!mirage_is_self(skill_get_bot_id(evader_player_index))) return;
    if (!skill_has_buff(evader_player_index, "mirage_mode_agility")) return;

    uint64_t now_ms = skill_now_ms();
    if (s_agility_last_ms[evader_player_index] > 0 && now_ms >= s_agility_last_ms[evader_player_index] &&
        (now_ms - s_agility_last_ms[evader_player_index] < 250ULL)) {
        return;
    }
    int cur = skill_count_buffs(evader_player_index, "mirage_agility_atk_stack");
    if (cur >= 20) return;

    s_agility_last_ms[evader_player_index] = now_ms;
    skill_apply_buff_dur(evader_player_index, "mirage_agility_atk_stack", -1.0f);
    int after = skill_count_buffs(evader_player_index, "mirage_agility_atk_stack");
    skill_overlay("[%s] 敏捷极限闪避！获得15%%永久攻击 (%d/20)",
                  evader_player_index == 0 ? "幻影" : "敌方幻影", after);
    skill_log("MIRAGE_AGILITY: P%d dodged (%s) -> +15%% permanent ATK stack (%d/20)",
              evader_player_index, reason ? reason : "evade", after);
}

static void mirage_on_evade_triggered(int evader_player_index, int is_ranged) {
    (void)is_ranged;
    mirage_grant_agility_atk(evader_player_index, "passive_evade");
}

static void mirage_on_attack_ended(SkillAttackEndContext* ctx) {
    if (!ctx) return;
    int ap = ctx->attacker_player_index;
    int tp = ctx->target_player_index;

    if (ap >= 0 && ap < 2 && mirage_is_self(ctx->attacker_bot_id) && s_sp_level[ap] == 2) {
        s_sp2_hit0_done[ap] = 1;
    }

    if (!ctx->is_missed || tp < 0 || tp >= 2) return;
    if (!mirage_is_self(ctx->target_bot_id)) return;
    if (!skill_has_buff(tp, "mirage_mode_agility")) return;
    if (skill_is_dash_attacking(tp) || skill_is_heavy_attacking(tp)) return;

    uint64_t now_ms = skill_now_ms();
    uint64_t back_ms = skill_get_last_backdash_ms(tp);
    uint64_t side_ms = skill_get_last_sidestep_ms(tp);
    uint64_t last_dodge_ms = (back_ms > side_ms) ? back_ms : side_ms;

    int explicit_evade_flag = ((ctx->flags & (HIT_FLAG_EVADED | HIT_FLAG_AVOIDED)) != 0);
    int active_dodge_window = (last_dodge_ms > 0 && now_ms >= last_dodge_ms && (now_ms - last_dodge_ms <= 850ULL));
    if (!explicit_evade_flag && !active_dodge_window) return;

    if (ctx->event_id > 1 && ctx->event_id == s_agility_last_ev_id[tp]) return;
    s_agility_last_ev_id[tp] = ctx->event_id;
    mirage_grant_agility_atk(tp, "well_timed_dodge");
}

static void mirage_on_hit_connected(SkillHitContext* ctx) {
    if (!ctx) return;
    int ap = ctx->attacker_player_index;
    int tp = ctx->target_player_index;

    // 0. C# AttributeDefs 不自动结算 attack_debuff：对持有 mirage_incap_atk_debuff 的任意攻击方扣减攻击 (-4.75%/层, 最多15层)
    if (ap >= 0 && ap < 2) {
        int incap_stacks = skill_count_buffs(ap, "mirage_incap_atk_debuff");
        if (incap_stacks > 15) incap_stacks = 15;
        if (incap_stacks > 0) {
            float mult = 1.0f - 0.0475f * (float)incap_stacks;
            if (mult < 0.10f) mult = 0.10f;
            float old_dmg = ctx->modified_damage;
            ctx->modified_damage *= mult;
            skill_log("MIRAGE_INCAP_ATK_DEBUFF: P%d weakened x%.3f (%.1f -> %.1f, stacks=%d)",
                      ap, mult, old_dmg, ctx->modified_damage, incap_stacks);
        }
    }

    // 1. 幻影作为防守方：特殊护盾降低 90% 远程伤害；被对手击中退出战术模式并回到能量模式
    if (tp >= 0 && tp < 2 && mirage_is_self(ctx->target_bot_id)) {
        if (ctx->is_ranged && skill_has_buff(tp, "mirage_special_shield")) {
            ctx->modified_damage *= 0.10f;
        }
        if (!ctx->is_blocked) {
            int in_sp_mode = skill_has_buff(tp, "mirage_mode_disruption") ||
                             skill_has_buff(tp, "mirage_mode_incapacitation") ||
                             skill_has_buff(tp, "mirage_mode_agility");
            if (in_sp_mode) {
                mirage_clear_tactical_modes(tp);
                skill_consume_buff(tp, "mirage_power_flow_cd", 99);
                s_pf_cd_end_ms[tp] = 0;
                if (!skill_has_buff(tp, "mirage_power_flow")) {
                    skill_apply_buff(tp, "mirage_power_flow");
                }
                skill_overlay("[%s] 受击切换！退出战术模式并恢复能量涌动！", tp == 0 ? "幻影" : "敌方幻影");
                skill_log("MIRAGE_POWER_FLOW: P%d struck -> exited tactical mode and restored Power Flow Mode", tp);
            } else if (ctx->is_heavy || (ctx->special_index > 0 && ctx->is_last_hit)) {
                if (skill_has_buff(tp, "mirage_power_flow")) {
                    skill_consume_buff(tp, "mirage_power_flow", 99);
                    skill_apply_buff_dur(tp, "mirage_power_flow_cd", 15.0f);
                    s_pf_cd_end_ms[tp] = skill_now_ms() + 15000ULL;
                    skill_log("MIRAGE_POWER_FLOW: P%d knocked down -> Power Flow 15s cooldown", tp);
                }
            }
        }
    }

    if (ap < 0 || ap >= 2 || !mirage_is_self(ctx->attacker_bot_id)) return;

    // 1b. C# AttributeDefs 不自动结算 attack_buff：按场上 K.E.R.S SP3 (+90%) 与敏捷极限闪避叠层 (+15%/层, 最多20层) 实时缩放攻击伤害
    {
        int sp3_atk_cnt = skill_has_buff(ap, "mirage_kers_sp3_atk") ? 1 : 0;
        int agil_stacks = skill_count_buffs(ap, "mirage_agility_atk_stack");
        if (agil_stacks > 20) agil_stacks = 20;
        float atk_bonus = 0.90f * (float)sp3_atk_cnt + 0.15f * (float)agil_stacks;
        if (atk_bonus > 0.0f) {
            float old_dmg = ctx->modified_damage;
            ctx->modified_damage *= (1.0f + atk_bonus);
            skill_log("MIRAGE_ATK_BOOST: P%d dmg boosted x%.2f (%.1f -> %.1f, kers_sp3=%d agility=%d)",
                      ap, 1.0f + atk_bonus, old_dmg, ctx->modified_damage, sp3_atk_cnt, agil_stacks);
        }
    }

    if (s_sp_level[ap] == 2 && ctx->special_index == 2 && !ctx->is_last_hit) {
        s_sp2_hit0_done[ap] = 1;
    }

    if (ctx->is_heavy) {
        s_heavy_active[ap] = 0;
        s_heavy_end_ms[ap] = 0;
        skill_consume_buff(ap, "mirage_heavy_range_evade", 99);
    }

    // 2. 破坏模式 (Disruption): 远程命中或被防 60% 概率扣除对手 9% 最大能量 (0.27 格) 并触发"能量燃烧"效果
    if (ctx->is_ranged && skill_has_buff(ap, "mirage_mode_disruption")) {
        float roll = skill_random_float();
        if (roll < 0.60f) {
            skill_add_mana(tp, -0.27f);
            skill_apply_buff_dur(tp, ctx->is_blocked ? "mirage_disrupt_drain_block" : "mirage_disrupt_drain_hit", 0.5f);
            skill_overlay("[%s] 能量燃烧！扣除对手9%%最大能量！", ap == 0 ? "幻影" : "敌方幻影");
            skill_log("MIRAGE_DISRUPTION: P%d ranged burned 9%% max power on P%d (blk=%d roll=%.2f < 0.60)",
                      ap, tp, ctx->is_blocked ? 1 : 0, roll);
        } else {
            skill_log("MIRAGE_DISRUPTION_MISS: P%d ranged burn missed on P%d (blk=%d roll=%.2f >= 0.60)",
                      ap, tp, ctx->is_blocked ? 1 : 0, roll);
        }
    }

    // 3. 失能模式 (Incapacitation): 近战非格挡每击 -4.75% 攻击力(20s, 上限15层)，每满 7 层眩晕 1.5s
    if (!ctx->is_blocked && !ctx->is_ranged && ctx->special_index == 0 &&
        skill_has_buff(ap, "mirage_mode_incapacitation")) {
        skill_apply_buff_dur(tp, "mirage_incap_atk_debuff", 20.0f);
        s_incap_applied_cnt[tp]++;
        if (s_incap_applied_cnt[tp] % 7 == 0) {
            skill_apply_buff_dur(tp, "mirage_incap_stun", 1.5f);
            skill_stun_player(tp, 1.5f);
            skill_log("MIRAGE_INCAP: P%d hit 7th stack -> stunned P%d (1.5s)", ap, tp);
        }
    }
}

static void mirage_on_simulation_tick(uint64_t now_ms) {
    for (int p = 0; p < 2; p++) {
        if (s_heavy_active[p] && (!skill_is_heavy_attacking(p) || now_ms >= s_heavy_end_ms[p])) {
            s_heavy_active[p] = 0;
            s_heavy_end_ms[p] = 0;
            skill_consume_buff(p, "mirage_heavy_range_evade", 99);
        }
        if (mirage_is_self(skill_get_bot_id(p))) {
            if (s_sp1_speed_active[p] && !skill_has_buff(p, "mirage_kers_sp1_speed")) {
                s_sp1_speed_active[p] = 0;
                skill_set_ranged_boost(p, 0ULL, 0.0f, 0.0f);
            }
            if (skill_has_buff(p, "mirage_power_flow_cd") && s_pf_cd_end_ms[p] == 0) {
                s_pf_cd_end_ms[p] = now_ms + 15000ULL;
            } else if (s_pf_cd_end_ms[p] > 0 && now_ms >= s_pf_cd_end_ms[p]) {
                s_pf_cd_end_ms[p] = 0;
                skill_consume_buff(p, "mirage_power_flow_cd", 99);
                skill_apply_buff(p, "mirage_power_flow");
                skill_log("MIRAGE_POWER_FLOW: P%d 15s CD finished -> restored Power Flow", p);
            }
        }
    }
}

BotSkillModule g_module_mirage = {
    .bot_prefix             = "mirage",
    .display_name_zh        = "幻影",
    .on_fight_reset         = mirage_on_fight_reset,
    .on_attack_start        = mirage_on_attack_start,
    .on_ranged_pierce_check = mirage_on_ranged_pierce_check,
    .on_unblockable_check   = mirage_on_unblockable_check,
    .on_power_gain_rate     = mirage_on_power_gain_rate,
    .on_special_state          = mirage_on_special_state,
    .on_opponent_special_state = mirage_on_opponent_special_state,
    .on_evade_triggered        = mirage_on_evade_triggered,
    .on_attack_ended           = mirage_on_attack_ended,
    .on_hit_connected       = mirage_on_hit_connected,
    .on_simulation_tick     = mirage_on_simulation_tick,
};

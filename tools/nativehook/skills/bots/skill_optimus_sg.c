#include "../skill_types.h"
#include "../skill_env.h"
#include <string.h>

static int      s_spark_stacks[2]            = {0, 0};
static int      s_sp_unblockable_active[2]   = {0, 0};
static int      s_sp_unblockable_hit[2]      = {0, 0};
static int      s_melee_unblockable_ready[2] = {0, 0};
static int      s_melee_unblockable_swing[2] = {0, 0};
static int      s_sp3_debuff_applied[2]      = {0, 0};
static uint64_t s_last_sync_ms[2]            = {0, 0};

static int optimus_sg_is_self(const char* bot_id) {
    return (bot_id && strstr(bot_id, "optimusprime_sg") != NULL);
}

static int optimus_sg_has_damage_debuff(int p) {
    if (p < 0 || p >= 2) return 0;
    return (skill_has_buff(p, "bleed") ||
            skill_has_buff(p, "burn") ||
            skill_has_buff(p, "shock") ||
            skill_has_buff(p, "acid") ||
            skill_has_buff(p, "poison") ||
            skill_has_buff(p, "corrode"));
}

static void optimus_sg_sync_struggle(int p) {
    if (p < 0 || p >= 2) return;
    int has_dot = optimus_sg_has_damage_debuff(p);
    int has_atk = skill_has_buff(p, "optimusprime_sg_struggle_attack_buff");
    if (has_dot && !has_atk) {
        skill_apply_buff_dur(p, "optimusprime_sg_struggle_attack_buff", 30.0f);
    } else if (!has_dot && has_atk) {
        skill_consume_buff(p, "optimusprime_sg_struggle_attack_buff", 99);
    }
}

static void optimus_sg_apply_random_two_dots(int target_p, const char* const pool[4]) {
    int i0 = (int)(skill_random_float() * 4.0f);
    if (i0 < 0) i0 = 0;
    if (i0 > 3) i0 = 3;
    int off = 1 + (int)(skill_random_float() * 3.0f);
    if (off < 1) off = 1;
    if (off > 3) off = 3;
    int i1 = (i0 + off) % 4;
    skill_apply_buff_dur(target_p, pool[i0], 3.0f);
    skill_apply_buff_dur(target_p, pool[i1], 3.0f);
}

static void optimus_sg_on_fight_reset(int player_index) {
    if (player_index < 0 || player_index >= 2) return;
    s_spark_stacks[player_index]            = 0;
    s_sp_unblockable_active[player_index]   = 0;
    s_sp_unblockable_hit[player_index]      = 0;
    s_melee_unblockable_ready[player_index] = 0;
    s_melee_unblockable_swing[player_index] = 0;
    s_sp3_debuff_applied[player_index]      = 0;
    s_last_sync_ms[player_index]            = 0;
}

static void optimus_sg_on_simulation_tick(uint64_t now_ms) {
    for (int p = 0; p < 2; p++) {
        if (!optimus_sg_is_self(skill_get_bot_id(p))) continue;
        if (now_ms >= s_last_sync_ms[p] && (now_ms - s_last_sync_ms[p] >= 250)) {
            s_last_sync_ms[p] = now_ms;
            optimus_sg_sync_struggle(p);
        }
    }
}

static void optimus_sg_on_buff_applied(SkillBuffAppliedContext* ctx) {
    if (!ctx || !ctx->modifier_id) return;
    int tp = ctx->target_player_index;
    if (!optimus_sg_is_self(skill_get_bot_id(tp))) return;

    if (strstr(ctx->modifier_id, "bleed") != NULL ||
        strstr(ctx->modifier_id, "burn") != NULL ||
        strstr(ctx->modifier_id, "shock") != NULL ||
        strstr(ctx->modifier_id, "acid") != NULL ||
        strstr(ctx->modifier_id, "poison") != NULL) {
        if (!skill_has_buff(tp, "optimusprime_sg_struggle_attack_buff")) {
            skill_apply_buff_dur(tp, "optimusprime_sg_struggle_attack_buff", 30.0f);
        }
    }
}

static void optimus_sg_on_special_state(int player_index, int sp_level, int entered) {
    if (player_index < 0 || player_index >= 2) return;
    if (!optimus_sg_is_self(skill_get_bot_id(player_index))) return;

    if (entered && sp_level >= 1 && sp_level <= 3) {
        s_sp3_debuff_applied[player_index] = 0;

        // SP2 发动即获得 +30% 攻击增益持续 7 秒（无论命中与否）
        if (sp_level == 2) {
            skill_apply_buff_dur(player_index, "optimusprime_sg_sp2_attack_buff", 7.0f);
            skill_log("SG_OP_SP2: P%d activated SP2 -> +30%% Attack Buff (7.0s)", player_index);
        }

        // 暴虐火种：根据已有充能检定本次特殊技是否不可防御
        int stacks = s_spark_stacks[player_index];
        float chance = (float)stacks * 0.30f;
        int proc = (stacks > 0 && (stacks >= 4 || skill_random_float() < chance));

        if (proc) {
            s_sp_unblockable_active[player_index] = sp_level;
            s_sp_unblockable_hit[player_index]    = 0;
            s_spark_stacks[player_index]          = 0;
            skill_consume_buff(player_index, "optimusprime_sg_spark_charge", 99);
            skill_consume_buff(player_index, "optimusprime_sg_spark_charge_max", 99);
            skill_log("SG_OP_SIG: P%d SP%d UNBLOCKABLE triggered (was %d stacks, %.0f%%) -> charge consumed",
                      player_index, sp_level, stacks, chance * 100.0f);
        } else {
            s_sp_unblockable_active[player_index] = 0;
            if (s_spark_stacks[player_index] < 4) {
                s_spark_stacks[player_index]++;
            }
            if (s_spark_stacks[player_index] >= 4) {
                skill_consume_buff(player_index, "optimusprime_sg_spark_charge", 99);
                skill_apply_buff(player_index, "optimusprime_sg_spark_charge_max");
            } else {
                skill_apply_buff(player_index, "optimusprime_sg_spark_charge");
            }
            skill_log("SG_OP_SIG: P%d SP%d gained spark charge -> %d stacks (%.0f%%)",
                      player_index, sp_level, s_spark_stacks[player_index],
                      (float)s_spark_stacks[player_index] * 30.0f);
        }
    } else if (!entered) {
        s_sp_unblockable_active[player_index] = 0;
        s_sp_unblockable_hit[player_index]    = 0;
        s_sp3_debuff_applied[player_index]    = 0;
    }
}

static void optimus_sg_on_attack_start(int player_index, int action_type) {
    if (player_index < 0 || player_index >= 2) return;
    if (!optimus_sg_is_self(skill_get_bot_id(player_index))) return;

    // 1=L, 2=M: 若已备好“下次L1/M1不可防御”，在起手时激活本次挥击破防
    if (s_melee_unblockable_ready[player_index] && (action_type == 1 || action_type == 2)) {
        s_melee_unblockable_swing[player_index] = 1;
    } else {
        s_melee_unblockable_swing[player_index] = 0;
    }
}

static void optimus_sg_on_attack_ended(SkillAttackEndContext* ctx) {
    if (!ctx) return;
    int ap = ctx->attacker_player_index;
    if (ap < 0 || ap >= 2) return;
    if (!optimus_sg_is_self(ctx->attacker_bot_id)) return;

    if (s_melee_unblockable_swing[ap]) {
        s_melee_unblockable_swing[ap] = 0;
        s_melee_unblockable_ready[ap] = 0;
        skill_consume_buff(ap, "optimusprime_sg_unblockable_melee", 99);
        skill_log("SG_OP_SIG: P%d consumed unblockable L1/M1 on attack end", ap);
    }
}

static int optimus_sg_on_unblockable_check(int attacker_player_index, int* out_unblockable) {
    if (attacker_player_index < 0 || attacker_player_index >= 2 || !out_unblockable) return 0;
    if (!optimus_sg_is_self(skill_get_bot_id(attacker_player_index))) return 0;

    if (s_sp_unblockable_active[attacker_player_index] > 0 && skill_is_special_attacking(attacker_player_index)) {
        *out_unblockable = 1;
        return 1;
    }
    if (s_melee_unblockable_swing[attacker_player_index]) {
        *out_unblockable = 1;
        return 1;
    }
    return 0;
}

static void optimus_sg_on_hit_connected(SkillHitContext* ctx) {
    if (!ctx) return;
    int ap = ctx->attacker_player_index;
    int tp = ctx->target_player_index;

    // 防守方为倾天柱：被对手特殊技真实击中(不含防御)时，解除对手身上的 SP3 攻击减益
    if (optimus_sg_is_self(ctx->target_bot_id) && ctx->special_index > 0 && !ctx->is_blocked) {
        if (skill_has_buff(ap, "optimusprime_sg_sp3_attack_debuff")) {
            skill_consume_buff(ap, "optimusprime_sg_sp3_attack_debuff", 99);
            skill_log("SG_OP_SP3: P%d landed SP%d on SG Optimus -> cleared SP3 Attack Debuff", ap, ctx->special_index);
        }
        return;
    }

    if (!optimus_sg_is_self(ctx->attacker_bot_id)) return;
    optimus_sg_sync_struggle(ap);
    if (ctx->is_blocked) return;

    // 1. 暴虐火种：若为不可防御的 SP1/SP2 击中对手，获得下一次 L1/M1 必破防
    if ((s_sp_unblockable_active[ap] == 1 || s_sp_unblockable_active[ap] == 2) &&
        (ctx->special_index == 1 || ctx->special_index == 2) &&
        !s_sp_unblockable_hit[ap]) {
        s_sp_unblockable_hit[ap]      = 1;
        s_melee_unblockable_ready[ap] = 1;
        skill_apply_buff_dur(ap, "optimusprime_sg_unblockable_melee", 10.0f);
        skill_log("SG_OP_SIG: P%d unblockable SP%d hit -> next L1/M1 guaranteed unblockable", ap, ctx->special_index);
    }

    // 若本次是以 L1/M1 破防命中，立即消耗近战破防层数
    if (s_melee_unblockable_swing[ap] && ctx->special_index == 0) {
        s_melee_unblockable_swing[ap] = 0;
        s_melee_unblockable_ready[ap] = 0;
        skill_consume_buff(ap, "optimusprime_sg_unblockable_melee", 99);
        skill_log("SG_OP_SIG: P%d unblockable L1/M1 hit -> consumed", ap);
    }

    // 2. 逆境暴发已于上方同步，以下触发均需真实命中 (!ctx->is_blocked)

    // 3. 减益控制：自身处于伤害减益时，重击命中将所有伤害减益强度 -99% 且时间 +300% (x4)
    if (ctx->is_heavy && optimus_sg_has_damage_debuff(ap)) {
        int modified = skill_modify_active_dots(ap, 0.01f, 4.0f);
        if (modified > 0) {
            skill_apply_buff_dur(ap, "optimusprime_sg_debuff_control", 3.0f);
            skill_log("SG_OP_CTRL: P%d Heavy hit -> reduced %d DoT(s) by 99%% and extended duration +300%%", ap, modified);
        }
    }

    // 4. 被动减益循环：流血->燃烧->震击->酸液->流血 (各 10% 概率, 70% ATK, 3s)
    int has_bleed = skill_has_buff(ap, "bleed");
    int has_burn  = skill_has_buff(ap, "burn");
    int has_shock = skill_has_buff(ap, "shock");
    int has_acid  = skill_has_buff(ap, "acid");

    if (has_bleed && skill_random_float() < 0.10f) {
        skill_apply_buff_dur(tp, "optimusprime_sg_cycle_burn", 3.0f);
    }
    if (has_burn && skill_random_float() < 0.10f) {
        skill_apply_buff_dur(tp, "optimusprime_sg_cycle_shock", 3.0f);
    }
    if (has_shock && skill_random_float() < 0.10f) {
        skill_apply_buff_dur(tp, "optimusprime_sg_cycle_acid", 3.0f);
    }
    if (has_acid && skill_random_float() < 0.10f) {
        skill_apply_buff_dur(tp, "optimusprime_sg_cycle_bleed", 3.0f);
    }

    // 5. SP1 减益循环：除第1击外(hit_index >= 1)，每击 30% 概率随机施加 2 种 (50% ATK, 3s)
    if (ctx->special_index == 1 && ctx->hit_index >= 1 && skill_random_float() < 0.30f) {
        static const char* const sp1_pool[4] = {
            "optimusprime_sg_sp1_burn",
            "optimusprime_sg_sp1_shock",
            "optimusprime_sg_sp1_acid",
            "optimusprime_sg_sp1_bleed",
        };
        optimus_sg_apply_random_two_dots(tp, sp1_pool);
        skill_log("SG_OP_SP1: P%d hit %d procced 2 random DoTs (50%% ATK, 3s)", ap, ctx->hit_index);
    }

    // 6. SP2 减益循环：每击 30% 概率随机施加 2 种 (70% ATK, 3s)
    if (ctx->special_index == 2 && skill_random_float() < 0.30f) {
        static const char* const sp2_pool[4] = {
            "optimusprime_sg_cycle_burn",
            "optimusprime_sg_cycle_shock",
            "optimusprime_sg_cycle_acid",
            "optimusprime_sg_cycle_bleed",
        };
        optimus_sg_apply_random_two_dots(tp, sp2_pool);
        skill_log("SG_OP_SP2: P%d hit %d procced 2 random DoTs (70%% ATK, 3s)", ap, ctx->hit_index);
    }

    // 7. SP3 最后1击施加 30% 攻击减益，直到被对手特殊攻击击中
    if (ctx->special_index == 3 && ctx->is_last_hit && !s_sp3_debuff_applied[ap]) {
        s_sp3_debuff_applied[ap] = 1;
        skill_apply_buff(tp, "optimusprime_sg_sp3_attack_debuff");
        skill_log("SG_OP_SP3: P%d last hit applied -30%% Attack Debuff to P%d", ap, tp);
    }
}

BotSkillModule g_module_optimus_sg = {
    .bot_prefix          = "optimusprime_sg",
    .display_name_zh     = "倾天柱",
    .on_fight_reset      = optimus_sg_on_fight_reset,
    .on_simulation_tick  = optimus_sg_on_simulation_tick,
    .on_buff_applied     = optimus_sg_on_buff_applied,
    .on_special_state    = optimus_sg_on_special_state,
    .on_attack_start     = optimus_sg_on_attack_start,
    .on_attack_ended     = optimus_sg_on_attack_ended,
    .on_unblockable_check = optimus_sg_on_unblockable_check,
    .on_hit_connected    = optimus_sg_on_hit_connected,
};

#include "../skill_types.h"
#include "../skill_env.h"
#include <string.h>

// ===========================================================================
// 抢劫 (Drag Strip) 底层战斗技能模块
// Bot ID: dragstrip_gs_deluxe2016 | 阵营: 霸天虎 | 职业: 勇士系 (warr)
// ===========================================================================

enum {
    OH_NONE   = 0,
    OH_RANGED = 1,
    OH_MELEE  = 2,
};

enum {
    ATK_NONE         = 0,
    ATK_MELEE        = 1,
    ATK_RANGED_HEAVY = 2,
    ATK_SP           = 3,
};

static int      s_overheat_mode[2]            = {OH_NONE, OH_NONE};
static int      s_ranged_cnt[2]               = {0, 0};
static uint64_t s_ranged_window_end_ms[2]     = {0, 0};
static uint64_t s_last_ranged_start_ms[2]     = {0, 0};
static int      s_swing_counted_ranged[2]     = {0, 0};
static int      s_melee_cnt[2]                = {0, 0};

static int      s_active_sp[2]                = {0, 0};
static int      s_sp_consumed_oh[2]           = {OH_NONE, OH_NONE};
static int      s_sp_hit_connected[2]         = {0, 0};

static uint64_t s_last_dash_roll_ms[2]        = {0, 0};
static uint64_t s_dash_unblockable_until[2]   = {0, 0};

static int      s_last_self_atk_kind[2]       = {ATK_NONE, ATK_NONE};
static uint64_t s_last_self_atk_ms[2]         = {0, 0};
static uint64_t s_last_sp_cmd_ms[2]           = {0, 0};

static int dragstrip_is_self(const char* bot_id) {
    return (bot_id && strstr(bot_id, "dragstrip") != NULL);
}

static void dragstrip_clear_counters(int p) {
    if (p < 0 || p > 1) return;
    if (s_ranged_cnt[p] > 0 || skill_has_buff(p, "dragstrip_ranged_oh_counter")) {
        skill_consume_buff(p, "dragstrip_ranged_oh_counter", 99);
    }
    if (s_melee_cnt[p] > 0 || skill_has_buff(p, "dragstrip_melee_oh_counter")) {
        skill_consume_buff(p, "dragstrip_melee_oh_counter", 99);
    }
    s_ranged_cnt[p] = 0;
    s_ranged_window_end_ms[p] = 0;
    s_swing_counted_ranged[p] = 0;
    s_melee_cnt[p] = 0;
}

static void dragstrip_enter_overheat(int p, int mode) {
    if (p < 0 || p > 1 || (mode != OH_RANGED && mode != OH_MELEE)) return;
    dragstrip_clear_counters(p);
    s_overheat_mode[p] = mode;
    if (mode == OH_RANGED) {
        skill_apply_buff_dur(p, "dragstrip_ranged_overheat", -1.0f);
        skill_overlay("[%s] 进入远程过热！近战回能+100%%、近战暴击必流血！", p == 0 ? "抢劫" : "敌方抢劫");
        skill_log("DRAGSTRIP_OH_ENTER: P%d entered RANGED OVERHEAT", p);
    } else {
        skill_apply_buff_dur(p, "dragstrip_melee_overheat", -1.0f);
        skill_overlay("[%s] 进入近战过热！远程/重击+70%%伤害/+30%%射速！", p == 0 ? "抢劫" : "敌方抢劫");
        skill_log("DRAGSTRIP_OH_ENTER: P%d entered MELEE OVERHEAT", p);
    }
}

static int dragstrip_exit_overheat(int p, const char* reason) {
    if (p < 0 || p > 1) return OH_NONE;
    int prev = s_overheat_mode[p];
    int has_r = skill_has_buff(p, "dragstrip_ranged_overheat");
    int has_m = skill_has_buff(p, "dragstrip_melee_overheat");
    if (prev == OH_NONE && !has_r && !has_m) return OH_NONE;

    s_overheat_mode[p] = OH_NONE;
    s_last_self_atk_kind[p] = ATK_NONE;
    if (has_r) skill_consume_buff(p, "dragstrip_ranged_overheat", 99);
    if (has_m) skill_consume_buff(p, "dragstrip_melee_overheat", 99);
    skill_log("DRAGSTRIP_OH_EXIT: P%d exited overheat mode=%d (%s)", p, prev, reason ? reason : "");
    return prev;
}

static void dragstrip_clear_dash_unblockable(int p, const char* reason) {
    if (p < 0 || p > 1) return;
    if (s_dash_unblockable_until[p] > 0 || skill_has_buff(p, "dragstrip_dash_unblockable")) {
        s_dash_unblockable_until[p] = 0;
        skill_consume_buff(p, "dragstrip_dash_unblockable", 99);
        skill_log("DRAGSTRIP_DASH_UNBLOCKABLE_CLR: P%d cleared (%s)", p, reason ? reason : "");
    }
}

static void dragstrip_sync_hp_lead_buff(int p) {
    if (p < 0 || p > 1 || !dragstrip_is_self(skill_get_bot_id(p))) return;
    int opp = 1 - p;
    float self_hp = skill_get_hp_ratio(p);
    float opp_hp = skill_get_hp_ratio(opp);
    int leading = (self_hp > opp_hp + 0.0001f);
    int has = skill_has_buff(p, "dragstrip_sig_hp_lead_atk");
    if (leading && !has) {
        skill_apply_buff_dur(p, "dragstrip_sig_hp_lead_atk", -1.0f);
        skill_log("DRAGSTRIP_SIG_ATK: P%d HP %.1f%% > P%d HP %.1f%% -> +20%% Attack Buff ON",
                  p, self_hp * 100.0f, opp, opp_hp * 100.0f);
    } else if (!leading && has) {
        skill_consume_buff(p, "dragstrip_sig_hp_lead_atk", 99);
        skill_log("DRAGSTRIP_SIG_ATK: P%d HP %.1f%% <= P%d HP %.1f%% -> +20%% Attack Buff OFF",
                  p, self_hp * 100.0f, opp, opp_hp * 100.0f);
    }
}

static void dragstrip_advance_ranged_counter(int p, uint64_t now_ms, const char* src) {
    if (p < 0 || p > 1) return;
    if (s_overheat_mode[p] != OH_NONE || s_ranged_cnt[p] < 1) return;

    if (now_ms >= s_ranged_window_end_ms[p]) {
        s_ranged_cnt[p] = 0;
        s_ranged_window_end_ms[p] = 0;
        skill_consume_buff(p, "dragstrip_ranged_oh_counter", 99);
        return;
    }

    s_ranged_cnt[p]++;
    skill_log("DRAGSTRIP_RANGED_CNT: P%d %d/3 via %s", p, s_ranged_cnt[p], src ? src : "");
    if (s_ranged_cnt[p] >= 3) {
        dragstrip_enter_overheat(p, OH_RANGED);
    } else {
        float rem_s = (float)(s_ranged_window_end_ms[p] - now_ms) / 1000.0f;
        if (rem_s < 0.2f) rem_s = 0.2f;
        skill_apply_buff_dur(p, "dragstrip_ranged_oh_counter", rem_s);
    }
}

static void dragstrip_consume_oh_for_sp(int p, int sp_level, const char* reason) {
    if (p < 0 || p > 1 || sp_level < 1 || sp_level > 3) return;
    if (s_active_sp[p] == sp_level) return;

    s_active_sp[p] = sp_level;
    s_sp_hit_connected[p] = 0;
    s_sp_consumed_oh[p] = dragstrip_exit_overheat(p, reason);
    if (s_sp_consumed_oh[p] != OH_NONE) {
        skill_overlay("[%s] 冷却系统爆裂！SP%d 伤害+20%%！", p == 0 ? "抢劫" : "敌方抢劫", sp_level);
        skill_log("DRAGSTRIP_SP_BURST: P%d SP%d consumed overheat mode=%d (+20%% dmg armed)",
                  p, sp_level, s_sp_consumed_oh[p]);
    }
}

static void dragstrip_on_fight_reset(int player_index) {
    if (player_index < 0 || player_index > 1) return;
    s_overheat_mode[player_index] = OH_NONE;
    s_ranged_cnt[player_index] = 0;
    s_ranged_window_end_ms[player_index] = 0;
    s_last_ranged_start_ms[player_index] = 0;
    s_swing_counted_ranged[player_index] = 0;
    s_melee_cnt[player_index] = 0;
    s_active_sp[player_index] = 0;
    s_sp_consumed_oh[player_index] = OH_NONE;
    s_sp_hit_connected[player_index] = 0;
    s_last_dash_roll_ms[player_index] = 0;
    s_dash_unblockable_until[player_index] = 0;
    s_last_self_atk_kind[player_index] = ATK_NONE;
    s_last_self_atk_ms[player_index] = 0;
    s_last_sp_cmd_ms[player_index] = 0;
}

static void dragstrip_on_simulation_tick(uint64_t now_ms) {
    for (int p = 0; p < 2; p++) {
        if (!dragstrip_is_self(skill_get_bot_id(p))) continue;

        dragstrip_sync_hp_lead_buff(p);

        if (s_overheat_mode[p] == OH_NONE && s_ranged_cnt[p] > 0 &&
            s_ranged_window_end_ms[p] > 0 && now_ms >= s_ranged_window_end_ms[p]) {
            s_ranged_cnt[p] = 0;
            s_ranged_window_end_ms[p] = 0;
            skill_consume_buff(p, "dragstrip_ranged_oh_counter", 99);
            skill_log("DRAGSTRIP_RANGED_EXPIRE: P%d 10s window expired -> counter reset", p);
        }

        if (s_dash_unblockable_until[p] > 0 && now_ms >= s_dash_unblockable_until[p]) {
            dragstrip_clear_dash_unblockable(p, "timeout");
        }
    }
}

static void dragstrip_on_attack_start(int player_index, int action_type) {
    if (player_index < 0 || player_index > 1) return;
    if (!dragstrip_is_self(skill_get_bot_id(player_index))) return;

    uint64_t now_ms = skill_now_ms();
    int p = player_index;

    // 1. 记录主动攻击类型，供能量功率倍率判定（并覆盖防御清窗）
    int is_sp_cmd = (action_type == 16 || action_type == 64 ||
                     action_type == 0x200 || action_type == 0x201 ||
                     action_type == 0x202 || action_type == 0x203 ||
                     (action_type == 32 && (skill_is_special_attacking(p) ||
                      (s_last_sp_cmd_ms[p] > 0 && now_ms >= s_last_sp_cmd_ms[p] && now_ms - s_last_sp_cmd_ms[p] < 80ULL))));
    if (is_sp_cmd) {
        s_last_sp_cmd_ms[p] = now_ms;
        s_last_self_atk_kind[p] = ATK_SP;
        s_last_self_atk_ms[p] = now_ms;
        dragstrip_clear_dash_unblockable(p, "special_start");
    } else if (action_type == 4 || action_type == 0x100 || action_type == 8) {
        s_last_self_atk_kind[p] = ATK_RANGED_HEAVY;
        s_last_self_atk_ms[p] = now_ms;
        dragstrip_clear_dash_unblockable(p, "ranged_or_heavy_start");

        if (s_overheat_mode[p] == OH_NONE && s_ranged_cnt[p] >= 1) {
            if (s_last_ranged_start_ms[p] == 0 || now_ms < s_last_ranged_start_ms[p] ||
                (now_ms - s_last_ranged_start_ms[p] >= 40ULL)) {
                s_last_ranged_start_ms[p] = now_ms;
                s_swing_counted_ranged[p] = 1;
                dragstrip_advance_ranged_counter(p, now_ms, (action_type == 8) ? "ranged_start" : "heavy_start");
            }
        }
    } else if (action_type == 1 || action_type == 2 || action_type == 32) {
        s_last_self_atk_kind[p] = ATK_MELEE;
        s_last_self_atk_ms[p] = now_ms;

        // 前冲攻击判定 (常规 25%, 过热且觉醒时 50%；图标在前冲过程中出现)
        int is_true_dash = ((action_type == 2 || action_type == 32) &&
                            (skill_is_dash_attacking(p) || skill_is_dashing(p) ||
                             (!skill_is_in_melee_range(p) && !skill_is_in_combo(p) &&
                              skill_get_opponent_distance(p) >= 10.0f)));
        if (is_true_dash) {
            if (s_last_dash_roll_ms[p] == 0 || now_ms < s_last_dash_roll_ms[p] ||
                (now_ms - s_last_dash_roll_ms[p] >= 350ULL)) {
                s_last_dash_roll_ms[p] = now_ms;
                float chance = (s_overheat_mode[p] != OH_NONE) ? 0.50f : 0.25f;
                float roll = skill_random_float();
                if (roll < chance) {
                    s_dash_unblockable_until[p] = now_ms + 900ULL;
                    skill_apply_buff_dur(p, "dragstrip_dash_unblockable", 0.90f);
                    skill_log("DRAGSTRIP_DASH_UNBLOCKABLE: P%d PROC (roll=%.2f < %.2f, oh=%d)",
                              p, roll, chance, s_overheat_mode[p]);
                } else {
                    dragstrip_clear_dash_unblockable(p, "dash_roll_miss");
                }
            }
        } else {
            dragstrip_clear_dash_unblockable(p, "non_dash_melee");
        }
    }
}

static void dragstrip_on_special_state(int player_index, int sp_level, int entered) {
    if (player_index < 0 || player_index > 1) return;
    if (!dragstrip_is_self(skill_get_bot_id(player_index))) return;

    int p = player_index;
    int tp = 1 - p;
    if (entered) {
        dragstrip_clear_dash_unblockable(p, "special_enter");
        dragstrip_consume_oh_for_sp(p, sp_level, "special_enter");
    } else {
        // SP3 结束：2 层流血 (70% ATK, 7s) + 100% 能量锁定 5s (消耗过热延至 8s)
        if (sp_level == 3) {
            for (int i = 0; i < 2; i++) {
                skill_apply_buff_dur(tp, "dragstrip_sp3_bleed", 7.0f);
            }
            float lock_dur = (s_sp_consumed_oh[p] != OH_NONE) ? 8.0f : 5.0f;
            skill_apply_buff_dur(tp, "dragstrip_sp3_power_lock", lock_dur);
            skill_set_power_lock(tp, (uint64_t)(lock_dur * 1000.0f));
            skill_overlay("[%s] 极速碾压！双层流血 + %.0f秒能量锁定！", p == 0 ? "抢劫" : "敌方抢劫", lock_dur);
            skill_log("DRAGSTRIP_SP3_END: P%d applied 2x Bleed (7s) + %.1fs Power Lock (consumed_oh=%d)",
                      p, lock_dur, s_sp_consumed_oh[p]);
        }

        // 觉醒【冷却系统爆裂】：消耗过热且特殊技命中 -> 结束施加 1 层燃烧 (4s, 60% ATK)
        if (s_sp_consumed_oh[p] != OH_NONE && s_sp_hit_connected[p]) {
            skill_apply_buff_dur(tp, "dragstrip_sig_burst_burn", 4.0f);
            skill_log("DRAGSTRIP_BURST_BURN: P%d SP%d ended -> applied Burn (4.0s, 60%% ATK) on P%d",
                      p, sp_level, tp);
        }

        s_active_sp[p] = 0;
        s_sp_consumed_oh[p] = OH_NONE;
        s_sp_hit_connected[p] = 0;
    }
}

static void dragstrip_on_hitreact_enter(int player_index) {
    if (player_index < 0 || player_index > 1) return;
    if (!dragstrip_is_self(skill_get_bot_id(player_index))) return;
    dragstrip_clear_dash_unblockable(player_index, "hitreact");
    dragstrip_exit_overheat(player_index, "hitreact_enter");
}

static void dragstrip_on_attack_ended(SkillAttackEndContext* ctx) {
    if (!ctx) return;
    int ap = ctx->attacker_player_index;
    if (ap < 0 || ap > 1 || !dragstrip_is_self(ctx->attacker_bot_id)) return;

    s_swing_counted_ranged[ap] = 0;
    if ((ctx->attack_level & (1 | 2 | 32)) != 0 && ctx->is_last_hit) {
        dragstrip_clear_dash_unblockable(ap, "attack_ended");
    }
}

static int dragstrip_on_unblockable_check(int attacker_player_index, int* out_unblockable) {
    if (attacker_player_index < 0 || attacker_player_index > 1 || !out_unblockable) return 0;
    if (!dragstrip_is_self(skill_get_bot_id(attacker_player_index))) return 0;

    uint64_t now_ms = skill_now_ms();
    if (!skill_is_special_attacking(attacker_player_index) &&
        !skill_is_heavy_attacking(attacker_player_index) &&
        ((s_dash_unblockable_until[attacker_player_index] > now_ms) ||
         skill_has_buff(attacker_player_index, "dragstrip_dash_unblockable"))) {
        *out_unblockable = 1;
        return 1;
    }
    return 0;
}

static int dragstrip_on_anti_evade_check(int attacker_player_index, const SkillEvadeContext* ctx) {
    if (!ctx || attacker_player_index < 0 || attacker_player_index > 1) return 0;
    if (!dragstrip_is_self(skill_get_bot_id(attacker_player_index))) return 0;

    if (skill_has_buff(ctx->player_index, "dragstrip_melee_oh_decel") ||
        skill_has_buff(ctx->player_index, "dragstrip_sp2_deceleration")) {
        return 1;
    }
    return 0;
}

static int dragstrip_on_crit_damage_mod(int player_index, int atk_level, float* out_bonus) {
    (void)atk_level;
    if (player_index < 0 || player_index > 1 || !out_bonus) return 0;
    if (!dragstrip_is_self(skill_get_bot_id(player_index))) return 0;

    if (s_overheat_mode[player_index] != OH_NONE) {
        *out_bonus += 0.20f;
        return 1;
    }
    return 0;
}

static int dragstrip_on_projectile_speed(int player_index, int is_heavy, float* out_speed_mult) {
    (void)is_heavy;
    if (player_index < 0 || player_index > 1 || !out_speed_mult) return 0;
    if (!dragstrip_is_self(skill_get_bot_id(player_index))) return 0;

    if (s_overheat_mode[player_index] == OH_MELEE) {
        *out_speed_mult = 1.30f;
        return 1;
    }
    return 0;
}

static int dragstrip_on_power_gain_rate(int player_index, float* out_mult) {
    if (player_index < 0 || player_index > 1 || !out_mult) return 0;
    if (!dragstrip_is_self(skill_get_bot_id(player_index))) return 0;

    int mode = s_overheat_mode[player_index];
    if (mode == OH_NONE || skill_get_mana(player_index) >= 2.0f) return 0;

    uint64_t now_ms = skill_now_ms();
    uint64_t age = (now_ms >= s_last_self_atk_ms[player_index]) ? (now_ms - s_last_self_atk_ms[player_index]) : 9999ULL;

    if (mode == OH_RANGED) {
        int is_melee = (s_last_self_atk_kind[player_index] == ATK_MELEE && age <= 450ULL) ||
                       (skill_is_melee_attacking(player_index) && !skill_is_heavy_attacking(player_index) &&
                        !skill_is_special_attacking(player_index));
        if (is_melee && s_last_self_atk_kind[player_index] != ATK_NONE) {
            *out_mult = 2.0f;
            return 1;
        }
    } else if (mode == OH_MELEE) {
        int is_rh = (s_last_self_atk_kind[player_index] == ATK_RANGED_HEAVY && age <= 900ULL) ||
                    skill_is_heavy_attacking(player_index) ||
                    (!skill_is_melee_attacking(player_index) && skill_is_attacking(player_index) &&
                     !skill_is_special_attacking(player_index));
        if (is_rh && s_last_self_atk_kind[player_index] != ATK_NONE) {
            *out_mult = 2.0f;
            return 1;
        }
    }
    return 0;
}

static void dragstrip_on_hit_connected(SkillHitContext* ctx) {
    if (!ctx) return;
    int ap = ctx->attacker_player_index;
    int tp = ctx->target_player_index;
    uint64_t now_ms = skill_now_ms();

    // =========================================================================
    // A. 抢劫作为受击方：未被格挡击中时退出过热并同步血量优势状态
    // =========================================================================
    if (tp >= 0 && tp <= 1 && dragstrip_is_self(ctx->target_bot_id)) {
        s_last_self_atk_kind[tp] = ATK_NONE;
        if (!ctx->is_blocked) {
            dragstrip_exit_overheat(tp, "struck_unblocked");
        }
        dragstrip_sync_hp_lead_buff(tp);
        return;
    }

    // =========================================================================
    // B. 抢劫作为攻击方
    // =========================================================================
    if (ap < 0 || ap > 1 || !dragstrip_is_self(ctx->attacker_bot_id)) return;
    if (tp < 0 || tp > 1) return;

    // 1. 记录本次攻击类型以便回能与重击判定准确对齐
    int is_sp = (ctx->special_index >= 1 && ctx->special_index <= 3);
    int is_rh = (!is_sp && (ctx->is_ranged || ctx->is_heavy));
    int is_melee = (!is_sp && !is_rh);

    s_last_self_atk_ms[ap] = now_ms;
    s_last_self_atk_kind[ap] = is_sp ? ATK_SP : (is_rh ? ATK_RANGED_HEAVY : ATK_MELEE);

    // 2. 觉醒【得意忘形】：生命占比 > 对手时获得 +20% 攻击增益并显式乘算
    dragstrip_sync_hp_lead_buff(ap);
    if (skill_has_buff(ap, "dragstrip_sig_hp_lead_atk")) {
        ctx->modified_damage *= 1.20f;
    }

    // 3. 常规被动：近战暴击 35% 概率施加 40% ATK 流血 (7s)
    if (!ctx->is_blocked && !ctx->is_ranged && !ctx->is_heavy && ctx->is_crit) {
        if (skill_random_float() < 0.35f) {
            skill_apply_buff_dur(tp, "dragstrip_passive_crit_bleed", 7.0f);
        }
    }

    // 4. 特殊技：冷却系统爆裂消耗过热 + SP1/SP2/SP3
    if (is_sp) {
        dragstrip_consume_oh_for_sp(ap, ctx->special_index, "sp_hit_fallback");
        if (s_sp_consumed_oh[ap] != OH_NONE) {
            ctx->modified_damage *= 1.20f;
        }
        if (!ctx->is_blocked) {
            s_sp_hit_connected[ap] = 1;
            if (ctx->special_index == 1 && ctx->is_last_hit) {
                float bleed_prob = (s_sp_consumed_oh[ap] != OH_NONE) ? 1.00f : 0.80f;
                if (skill_random_float() < bleed_prob) {
                    skill_apply_buff_dur(tp, "dragstrip_sp1_bleed", 7.0f);
                    skill_log("DRAGSTRIP_SP1_BLEED: P%d applied Bleed 7s (prob=%.2f)", ap, bleed_prob);
                }
                skill_apply_buff_dur(ap, "dragstrip_sp1_crit_rate", 5.0f);
            } else if (ctx->special_index == 2 && ctx->is_last_hit) {
                skill_apply_buff_dur(tp, "dragstrip_sp2_deceleration", 8.0f);
                skill_apply_buff_dur(ap, "dragstrip_sp2_crit_rate", 8.0f);
                skill_log("DRAGSTRIP_SP2_END: P%d applied 8s Deceleration + 80%% Crit Rate", ap);
            }
        }
        return;
    }

    // 5. 普攻/重击/远程 过热期间效果 与 过热累积计数
    int mode = s_overheat_mode[ap];
    if (mode == OH_RANGED) {
        if (is_rh) {
            ctx->modified_damage *= 0.20f; // 远程和重击伤害 -80%
        } else if (is_melee && !ctx->is_blocked && ctx->is_crit) {
            skill_apply_buff_dur(tp, "dragstrip_ranged_oh_crit_bleed", 3.0f);
            skill_log("DRAGSTRIP_RANGED_OH_BLEED: P%d melee crit -> 100%% Bleed 3s", ap);
        }
    } else if (mode == OH_MELEE) {
        if (is_melee) {
            ctx->modified_damage *= 0.50f; // 近战攻击伤害 -50%
        } else if (is_rh) {
            ctx->modified_damage *= 1.70f; // 远程攻击与重击伤害 +70%
            if (ctx->is_heavy && !ctx->is_blocked) {
                skill_apply_buff_dur(tp, "dragstrip_melee_oh_decel", 5.0f);
                skill_log("DRAGSTRIP_MELEE_OH_DECEL: P%d heavy hit -> 100%% Deceleration 5s", ap);
            }
        }
    } else {
        // 未处于任意过热状态：两种过热互斥倒计时/计数同时累积
        if (ctx->is_heavy && !ctx->is_blocked && s_ranged_cnt[ap] == 0) {
            s_ranged_cnt[ap] = 1;
            s_ranged_window_end_ms[ap] = now_ms + 10000ULL;
            s_swing_counted_ranged[ap] = 0;
            skill_apply_buff_dur(ap, "dragstrip_ranged_oh_counter", 10.0f);
            skill_log("DRAGSTRIP_RANGED_CNT: P%d 1/3 (heavy hit, 10s window)", ap);
        } else if (is_rh && s_ranged_cnt[ap] >= 1) {
            if (!s_swing_counted_ranged[ap]) {
                dragstrip_advance_ranged_counter(ap, now_ms, "ranged_or_heavy_hit_fallback");
            }
            s_swing_counted_ranged[ap] = 0;
        }

        if (is_melee && !ctx->is_blocked && s_overheat_mode[ap] == OH_NONE) {
            s_melee_cnt[ap]++;
            if (s_melee_cnt[ap] >= 16) {
                dragstrip_enter_overheat(ap, OH_MELEE);
            } else {
                skill_apply_buff_dur(ap, "dragstrip_melee_oh_counter", -1.0f);
            }
        }
    }

    // 重击/前冲命中收尾清理前冲不可防御图标
    if (s_dash_unblockable_until[ap] > 0) {
        dragstrip_clear_dash_unblockable(ap, "hit_connected");
    }
}

BotSkillModule g_module_dragstrip = {
    .bot_prefix           = "dragstrip",
    .display_name_zh      = "抢劫",
    .on_fight_reset       = dragstrip_on_fight_reset,
    .on_simulation_tick   = dragstrip_on_simulation_tick,
    .on_attack_start      = dragstrip_on_attack_start,
    .on_special_state     = dragstrip_on_special_state,
    .on_hitreact_enter    = dragstrip_on_hitreact_enter,
    .on_attack_ended      = dragstrip_on_attack_ended,
    .on_unblockable_check = dragstrip_on_unblockable_check,
    .on_anti_evade_check  = dragstrip_on_anti_evade_check,
    .on_crit_damage_mod   = dragstrip_on_crit_damage_mod,
    .on_projectile_speed  = dragstrip_on_projectile_speed,
    .on_power_gain_rate   = dragstrip_on_power_gain_rate,
    .on_hit_connected     = dragstrip_on_hit_connected,
};

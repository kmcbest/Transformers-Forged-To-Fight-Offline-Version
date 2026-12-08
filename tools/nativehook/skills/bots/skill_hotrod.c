#include "../skill_types.h"
#include "../skill_env.h"
#include <string.h>

static int      s_pending_stun_active[2]   = {0, 0};
static int      s_pending_stun_attacker[2] = {0, 0};
static int      s_pending_stun_is_crit[2]  = {0, 0};
static float    s_pending_stun_dur[2]      = {0.0f, 0.0f};
static uint64_t s_pending_stun_armed_ms[2] = {0, 0};
static int      s_pending_stun_saw_hr[2]   = {0, 0};

static int hotrod_is_self(const char* bid) {
    return (bid != NULL && strstr(bid, "hotrod") != NULL);
}

static void hotrod_on_fight_reset(int player_index) {
    if (player_index >= 0 && player_index < 2) {
        s_pending_stun_active[player_index] = 0;
        s_pending_stun_attacker[player_index] = 0;
        s_pending_stun_is_crit[player_index] = 0;
        s_pending_stun_dur[player_index] = 0.0f;
        s_pending_stun_armed_ms[player_index] = 0;
        s_pending_stun_saw_hr[player_index] = 0;
    }
}

static void hotrod_trigger_wakeup_stun(int tp) {
    if (tp < 0 || tp >= 2 || !s_pending_stun_active[tp]) return;
    int ap = s_pending_stun_attacker[tp];
    int is_crit = s_pending_stun_is_crit[tp];
    float dur = s_pending_stun_dur[tp];
    s_pending_stun_active[tp] = 0;
    skill_apply_buff_dur(tp, is_crit ? "hotrod_heavy_crit_stun" : "hotrod_heavy_hit_stun", dur);
    skill_stun_player(tp, dur);
    skill_log("HOTROD_HEAVY_WAKEUP_STUN: P%d Heavy %s stunned P%d after wakeup (%.1fs)",
              ap, is_crit ? "Crit" : "Hit", tp, dur);
}

static void hotrod_on_opponent_hitreact_exit(int victim_player_index) {
    if (victim_player_index < 0 || victim_player_index >= 2) return;
    if (s_pending_stun_active[victim_player_index] && s_pending_stun_saw_hr[victim_player_index]) {
        hotrod_trigger_wakeup_stun(victim_player_index);
    }
}

static void hotrod_on_simulation_tick(uint64_t now_ms) {
    for (int tp = 0; tp < 2; tp++) {
        if (!s_pending_stun_active[tp]) continue;
        if (skill_is_hitreacting(tp)) {
            s_pending_stun_saw_hr[tp] = 1;
            continue;
        }
        if (s_pending_stun_saw_hr[tp] || now_ms >= s_pending_stun_armed_ms[tp] + 150ULL) {
            hotrod_trigger_wakeup_stun(tp);
        }
    }
}

static void hotrod_apply_decel(int attacker_p, int target_p, float dur_s, const char* src) {
    skill_apply_buff_dur(target_p, "hotrod_deceleration", dur_s);
    skill_apply_buff_dur(attacker_p, "hotrod_decel_crit_rate", 2.8f);
    skill_log("HOTROD_DECEL: P%d (%s) applied Deceleration (%.1fs) to P%d -> +18%% crit rate (2.8s)",
              attacker_p, src, dur_s, target_p);
}

static void hotrod_on_special_state(int player_index, int sp_level, int entered) {
    if (player_index < 0 || player_index >= 2) return;
    if (!hotrod_is_self(skill_get_bot_id(player_index))) return;

    if (entered && sp_level >= 1 && sp_level <= 3) {
        // 觉醒技 加速：发动瞬间 +120% 能量功率 + 30% 远程规避 (7.0s)
        skill_apply_buff_dur(player_index, "hotrod_sig_accel_power", 7.0f);
        skill_apply_buff_dur(player_index, "hotrod_sig_accel_evade", 7.0f);
        skill_log("HOTROD_SIG: P%d SP%d activated -> Acceleration (+120%% power rate, 30%% ranged evade, 7.0s)",
                  player_index, sp_level);

        // SP1: 76% 概率获得 +75% 暴击伤害增益 (4.0s)
        if (sp_level == 1 && skill_random_float() < 0.76f) {
            skill_apply_buff_dur(player_index, "hotrod_sp1_crit_dmg", 4.0f);
            skill_log("HOTROD_SP1: P%d gained +75%% Crit Damage (4.0s)", player_index);
        }
    }
}

static int hotrod_on_power_gain_rate(int player_index, float* out_mult) {
    if (player_index < 0 || player_index >= 2 || !out_mult) return 0;

    // 1. 热破自身处于觉醒加速状态 -> +120% 能量功率 (2.20x)
    if (hotrod_is_self(skill_get_bot_id(player_index)) &&
        skill_has_buff(player_index, "hotrod_sig_accel_power")) {
        *out_mult = 2.20f;
        return 1;
    }

    // 2. 对手处于热破减速状态 -> 每层 -37.5% 能量功率 (3层归零)
    int decel_cnt = skill_count_buffs(player_index, "hotrod_deceleration");
    if (decel_cnt > 0) {
        float m = 1.0f - 0.375f * (float)decel_cnt;
        if (m < 0.0f) m = 0.0f;
        *out_mult = m;
        return 1;
    }
    return 0;
}

static int hotrod_on_evade_check(SkillEvadeContext* ctx, int* out_evade) {
    if (!ctx || !out_evade) return 0;
    int p = ctx->player_index;

    // 1. 减速中的目标彻底禁止任何规避
    if (skill_has_buff(p, "hotrod_deceleration")) {
        *out_evade = 0;
        skill_log("HOTROD: P%d evade denied due to Deceleration", p);
        return 1;
    }

    // 2. 热破加速期间 30% 几率规避远程攻击（未掷中时明确返回 *out_evade = 0，防止穿透回 hook_191 orig_evade=1 变成 100% 必闪）
    if (ctx->is_ranged && hotrod_is_self(ctx->bot_id) &&
        skill_has_buff(p, "hotrod_sig_accel_evade")) {
        if (skill_random_float() < 0.30f) {
            *out_evade = 1;
            skill_log("HOTROD_SIG: P%d evaded ranged attack during Acceleration!", p);
        } else {
            *out_evade = 0;
        }
        return 1;
    }
    return 0;
}

static void hotrod_on_evade_triggered(int evader_player_index, int is_ranged) {
    (void)is_ranged;
    if (evader_player_index < 0 || evader_player_index >= 2) return;
    if (!hotrod_is_self(skill_get_bot_id(evader_player_index))) return;
    skill_apply_buff_dur(evader_player_index, "gp_evade_callout", 1.0f);
    skill_log("HOTROD_EVADE_CALLOUT: P%d triggered green evade callout", evader_player_index);
}

static void hotrod_on_hit_connected(SkillHitContext* ctx) {
    if (!ctx) return;
    if (!hotrod_is_self(ctx->attacker_bot_id)) return;
    int ap = ctx->attacker_player_index;
    int tp = ctx->target_player_index;

    // 1. 远程攻击命中或被防御时：60% 概率施加 3.2s 减速
    if (ctx->is_ranged && skill_random_float() < 0.60f) {
        hotrod_apply_decel(ap, tp, 3.2f, "ranged");
    }

    // 2. 非格挡命中判定
    if (!ctx->is_blocked) {
        // 重击暴击 40% 眩晕 1.5s / 重击命中 40% 眩晕 1.2s：等对手击倒起身后再开始倒计时
        if (ctx->is_heavy) {
            int triggered = 0;
            int crit_stun = 0;
            float dur = 0.0f;
            if (ctx->is_crit) {
                if (skill_random_float() < 0.40f) {
                    triggered = 1;
                    crit_stun = 1;
                    dur = 1.5f;
                }
            } else if (skill_random_float() < 0.40f) {
                triggered = 1;
                crit_stun = 0;
                dur = 1.2f;
            }
            if (triggered) {
                s_pending_stun_active[tp] = 1;
                s_pending_stun_attacker[tp] = ap;
                s_pending_stun_is_crit[tp] = crit_stun;
                s_pending_stun_dur[tp] = dur;
                s_pending_stun_armed_ms[tp] = skill_now_ms();
                s_pending_stun_saw_hr[tp] = skill_is_hitreacting(tp) ? 1 : 0;
                skill_log("HOTROD_HEAVY: P%d Heavy %s armed wakeup stun for P%d (%.1fs)",
                          ap, crit_stun ? "Crit" : "Hit", tp, dur);
            }
        }

        // SP2 最后1击施加减速 8.0s；SP3 最后1击施加减速 23.6s
        if (ctx->special_index == 2 && ctx->is_last_hit) {
            hotrod_apply_decel(ap, tp, 8.0f, "SP2");
        } else if (ctx->special_index == 3 && ctx->is_last_hit) {
            hotrod_apply_decel(ap, tp, 23.6f, "SP3");
        }
    }
}

BotSkillModule g_module_hotrod = {
    .bot_prefix                = "hotrod",
    .display_name_zh           = "热破",
    .on_fight_reset            = hotrod_on_fight_reset,
    .on_simulation_tick        = hotrod_on_simulation_tick,
    .on_opponent_hitreact_exit = hotrod_on_opponent_hitreact_exit,
    .on_special_state          = hotrod_on_special_state,
    .on_power_gain_rate        = hotrod_on_power_gain_rate,
    .on_evade_check            = hotrod_on_evade_check,
    .on_evade_triggered        = hotrod_on_evade_triggered,
    .on_hit_connected          = hotrod_on_hit_connected,
};

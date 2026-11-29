#include "../skill_types.h"
#include "../skill_env.h"
#include <string.h>

// ===========================================================================
// 爵士 (Jazz G1) 技能模块
// Bot ID: jazz_gs_twm05
// ===========================================================================
// 1. [被动] 连击暴击: 每 +5 连击获 1 层 +6% 暴击几率 (无倒计时，被击中清空)
// 2. [被动/SP2] 混乱: 重击与SP2 100% 施加 6s 混乱 (-16% ATK，禁规避，降气速，
//    AI 提高 SP 释放率，释放 SP 结束混乱；SP2 命中还锁定 SP3 至混乱结束)
// 3. [觉醒] 耗竭: 对手混乱时，每次成功闪避对方攻击扣除 6% 最大能量 (0.18 格)；
//    若对方因此失去一格满能量 (跨越 3/2/1 整数阈值)，眩晕 1 秒
// 4. [被动] 规避: 成功闪避对手 SP 第 1 击获 6s 规避 (40% 概率规避所有攻击)
// 5. [SP1] 眩晕: 击中混乱对手每击 20% 概率眩晕 3s (刷新不叠加)
// 6. [SP3] 永久逆火: 施加不可移除逆火，对方发动 SP 承受爵士 100% ATK 震击且不消耗
// ===========================================================================

static int      s_combo_hits[2]             = {0, 0};
static int      s_sp2_confused_done[2]      = {0, 0};
static int      s_sp3_backfire_done[2]      = {0, 0};
static int      s_perm_backfire_active[2]   = {0, 0};
static uint64_t s_last_dodge_exhaust_ms[2]  = {0, 0};
static uint64_t s_last_evade_ms[2][2]       = {{0, 0}, {0, 0}};
static int      s_last_evade_res[2][2]      = {{0, 0}, {0, 0}};
static int      s_opp_sp_active[2]          = {0, 0};
static int      s_opp_sp_cast_seq[2]        = {0, 0};
static int      s_opp_sp_first_hit_done[2]  = {0, 0};
static int      s_opp_sp_evade_granted[2]   = {0, 0};

static int jazz_is_self(const char* bid) {
    return (bid && strstr(bid, "jazz") != NULL);
}

static void jazz_try_exhaust_on_dodge(int jazz_p, const char* reason) {
    if (jazz_p < 0 || jazz_p >= 2) return;
    int opp = 1 - jazz_p;
    if (!skill_has_buff(opp, "jazz_confused")) return;

    uint64_t now_ms = skill_now_ms();
    if (now_ms - s_last_dodge_exhaust_ms[jazz_p] < 350) return;
    s_last_dodge_exhaust_ms[jazz_p] = now_ms;

    float old_mana = skill_get_mana(opp);
    int old_bars = (old_mana >= -0.002f) ? (int)(old_mana + 0.002f) : 0;
    skill_add_mana(opp, -0.18f); // 最大能量 3.0 格的 6% = 0.18 格
    float new_mana = skill_get_mana(opp);
    int new_bars = (new_mana >= -0.002f) ? (int)(new_mana + 0.002f) : 0;

    skill_overlay("[%s] 耗竭 (%s) -> 扣除对手 6%% 最大能量",
                  jazz_p == 0 ? "我方" : "敌方", reason);
    skill_log("JAZZ_EXHAUST: P%d dodged (%s) while P%d confused -> mana %.3f -> %.3f (bars %d -> %d)",
              jazz_p, reason, opp, old_mana, new_mana, old_bars, new_bars);

    if (new_mana < old_mana - 0.01f && new_bars < old_bars) {
        skill_stun_player(opp, 1.0f);
        skill_apply_buff_dur(opp, "jazz_sig_exhaust_stun", 1.0f);
        skill_overlay("能量跌格 -> 触发耗竭眩晕 (1.0s)!");
        skill_log("JAZZ_EXHAUST_STUN: P%d lost power bar (%d -> %d) -> stunned 1.0s",
                  opp, old_bars, new_bars);
    }
}

static void jazz_try_grant_sp_evade(int jazz_p, int opp, const char* reason) {
    int sp_state = s_opp_sp_active[opp];
    if (sp_state != 1 && sp_state != 2) return;
    if (s_opp_sp_first_hit_done[opp]) return;
    if (s_opp_sp_evade_granted[opp] == s_opp_sp_cast_seq[opp] && s_opp_sp_cast_seq[opp] > 0) return;

    if (s_opp_sp_cast_seq[opp] == 0) {
        s_opp_sp_cast_seq[opp] = 1;
    }
    s_opp_sp_evade_granted[opp] = s_opp_sp_cast_seq[opp];
    skill_apply_buff_dur(jazz_p, "jazz_sp_evade", 6.0f);
    skill_overlay("[%s] 闪避SP第1击 (%s) -> 获得 6s 规避(40%%)",
                  jazz_p == 0 ? "我方" : "敌方", reason);
    skill_log("JAZZ_SP_EVADE: P%d evaded opp SP%d 1st hit (%s) -> jazz_sp_evade (6.0s)",
              jazz_p, sp_state, reason);
}

static void jazz_on_dodge_enter(int jazz_p) {
    if (jazz_p < 0 || jazz_p >= 2) return;
    if (!jazz_is_self(skill_get_bot_id(jazz_p))) return;

    int opp = 1 - jazz_p;
    uint64_t now_ms = skill_now_ms();
    int sp_state = s_opp_sp_active[opp];

    // 1. 若对方正在释放 SP1/SP2 且第1击尚未命中，触发 6s 全能规避
    if (sp_state == 1 || sp_state == 2) {
        jazz_try_grant_sp_evade(jazz_p, opp, "active_dodge");
    }

    // 2. 主动闪避对手正在进行的任意攻击 -> 检查觉醒耗竭
    uint64_t opp_dash_ms  = skill_get_last_dash_ms(opp);
    uint64_t opp_melee_ms = skill_get_last_melee_ms(opp);
    int opp_active = skill_is_attacking(opp) || skill_is_melee_attacking(opp) ||
                     (sp_state > 0) ||
                     (opp_dash_ms > 0 && now_ms >= opp_dash_ms && (now_ms - opp_dash_ms <= 650)) ||
                     (opp_melee_ms > 0 && now_ms >= opp_melee_ms && (now_ms - opp_melee_ms <= 650));
    if (opp_active) {
        jazz_try_exhaust_on_dodge(jazz_p, "active_dodge");
    }
}

static void jazz_on_evade_triggered(int evader_p, int is_ranged) {
    if (evader_p < 0 || evader_p >= 2) return;
    if (!jazz_is_self(skill_get_bot_id(evader_p))) return;

    skill_apply_buff_dur(evader_p, "gp_evade_callout", 1.0f);
    int opp = 1 - evader_p;
    const char* src = is_ranged ? "evade_ranged" : "evade_melee";
    jazz_try_grant_sp_evade(evader_p, opp, src);
    jazz_try_exhaust_on_dodge(evader_p, src);
}

static int jazz_on_evade_check(SkillEvadeContext* ctx, int* out_evade) {
    if (!ctx || !out_evade || !jazz_is_self(ctx->bot_id)) return 0;
    int p = ctx->player_index;
    if (p < 0 || p >= 2 || !skill_has_buff(p, "jazz_sp_evade")) return 0;

    int r_idx = ctx->is_ranged ? 1 : 0;
    uint64_t now_ms = skill_now_ms();
    if (now_ms - s_last_evade_ms[p][r_idx] < 80) {
        *out_evade = s_last_evade_res[p][r_idx];
        return 1;
    }

    int triggered = (skill_random_float() < 0.40f) ? 1 : 0;
    s_last_evade_ms[p][r_idx] = now_ms;
    s_last_evade_res[p][r_idx] = triggered;
    *out_evade = triggered;
    skill_log("JAZZ_EVADE_%s: P%d -> %s (40%%)", r_idx ? "RANGED" : "MELEE", p, triggered ? "EVADED" : "MISS_ROLL");
    return 1;
}

static void jazz_on_hit_connected(SkillHitContext* ctx) {
    if (!ctx) return;

    // 1. 爵士作为攻击方
    if (jazz_is_self(ctx->attacker_bot_id)) {
        int ap = ctx->attacker_player_index;
        int tp = ctx->target_player_index;

        if (!ctx->is_blocked) {
            // 连击每 +5 层获得 +6% 暴击几率 (无倒计时)
            s_combo_hits[ap]++;
            if ((s_combo_hits[ap] % 5) == 0) {
                skill_apply_buff_dur(ap, "jazz_combo_crit_rate", -1.0f);
                skill_overlay("[%s] %d 连击 -> +6%% 暴击几率",
                              ap == 0 ? "我方" : "敌方", s_combo_hits[ap]);
                skill_log("JAZZ_COMBO: P%d combo=%d -> +1 jazz_combo_crit_rate", ap, s_combo_hits[ap]);
            }

            // 重击命中 100% 施加 6s 混乱 (并同步刷新 SP2 锁定的 SP3)
            if (ctx->special_index == 0 && ctx->is_heavy) {
                int had_sp3_lock = skill_has_buff(tp, "jazz_sp2_disable_sp3");
                skill_apply_buff_dur(tp, "jazz_confused", 6.0f);
                if (had_sp3_lock) {
                    skill_apply_buff_dur(tp, "jazz_sp2_disable_sp3", 6.0f);
                }
                skill_log("JAZZ_HEAVY: P%d hit P%d -> jazz_confused (6.0s, lock_refreshed=%d)", ap, tp, had_sp3_lock);
            }

            // SP1 每击对混乱目标 20% 概率眩晕 3s (仅刷新不叠加)
            if (ctx->special_index == 1 && skill_has_buff(tp, "jazz_confused")) {
                if (skill_random_float() < 0.20f) {
                    skill_stun_player(tp, 3.0f);
                    skill_apply_buff_dur(tp, "jazz_sp1_stun", 3.0f);
                    skill_log("JAZZ_SP1_STUN: P%d hit confused P%d -> stunned 3.0s", ap, tp);
                }
            }

            // SP2 命中施加 6s 混乱 + 锁定对方 SP3 至混乱结束
            if (ctx->special_index == 2 && !s_sp2_confused_done[ap]) {
                s_sp2_confused_done[ap] = 1;
                skill_apply_buff_dur(tp, "jazz_confused", 6.0f);
                skill_apply_buff_dur(tp, "jazz_sp2_disable_sp3", 6.0f);
                skill_overlay("[%s] SP2 施加混乱 + 锁定SP3 (6s)", ap == 0 ? "我方" : "敌方");
                skill_log("JAZZ_SP2: P%d hit P%d -> jazz_confused + jazz_sp2_disable_sp3 (6.0s)", ap, tp);
            }

            // SP3 命中施加不可移除永久逆火
            if (ctx->special_index == 3 && !s_sp3_backfire_done[ap]) {
                s_sp3_backfire_done[ap] = 1;
                s_perm_backfire_active[tp] = 1;
                skill_apply_buff_dur(tp, "jazz_sp3_permanent_backfire", -1.0f);
                skill_log("JAZZ_SP3: P%d applied permanent backfire to P%d", ap, tp);
            }
        }
    }

    // 2. 爵士作为受击方
    if (jazz_is_self(ctx->target_bot_id)) {
        int tp = ctx->target_player_index;
        int ap = ctx->attacker_player_index;

        if (ctx->special_index == 1 || ctx->special_index == 2) {
            s_opp_sp_first_hit_done[ap] = 1;
        }

        // 被对手击中时清空全部连击暴击增益
        if (!ctx->is_blocked) {
            if (s_combo_hits[tp] > 0 || skill_has_buff(tp, "jazz_combo_crit_rate")) {
                s_combo_hits[tp] = 0;
                skill_consume_buff(tp, "jazz_combo_crit_rate", 99);
                skill_log("JAZZ_COMBO_RESET: P%d hit by P%d -> cleared combo crit stacks", tp, ap);
            }
        }
    }
}

static void jazz_on_special_state(int player_index, int sp_level, int entered) {
    if (player_index < 0 || player_index >= 2) return;
    if (!jazz_is_self(skill_get_bot_id(player_index))) return;

    if (entered) {
        if (sp_level == 2) s_sp2_confused_done[player_index] = 0;
        if (sp_level == 3) s_sp3_backfire_done[player_index] = 0;
    } else if (sp_level == 3 && !s_sp3_backfire_done[player_index]) {
        // SP3 结束兜底施加永久逆火
        int opp = 1 - player_index;
        s_sp3_backfire_done[player_index] = 1;
        s_perm_backfire_active[opp] = 1;
        skill_apply_buff_dur(opp, "jazz_sp3_permanent_backfire", -1.0f);
        skill_log("JAZZ_SP3: P%d end fallback applied permanent backfire to P%d", player_index, opp);
    }
}

static void jazz_on_opponent_special_state(int opponent_index, int sp_level, int entered) {
    if (opponent_index < 0 || opponent_index >= 2) return;
    if (!entered) {
        s_opp_sp_active[opponent_index] = 0;
        return;
    }
    if (sp_level <= 0) return;
    s_opp_sp_active[opponent_index] = sp_level;
    int jazz_p = 1 - opponent_index;
    if (!jazz_is_self(skill_get_bot_id(jazz_p))) return;

    // 对手发动 SP3 视为击中爵士，重置连击暴击
    if (sp_level == 3 && (s_combo_hits[jazz_p] > 0 || skill_has_buff(jazz_p, "jazz_combo_crit_rate"))) {
        s_combo_hits[jazz_p] = 0;
        skill_consume_buff(jazz_p, "jazz_combo_crit_rate", 99);
    }

    if (sp_level == 1 || sp_level == 2) {
        s_opp_sp_cast_seq[opponent_index]++;
        s_opp_sp_first_hit_done[opponent_index] = 0;
        // 若爵士在 SP 激活瞬间刚刚按下闪避，也允许衔接闪避第1击
        uint64_t now_ms = skill_now_ms();
        uint64_t b_ms = skill_get_last_backdash_ms(jazz_p);
        uint64_t s_ms = skill_get_last_sidestep_ms(jazz_p);
        if ((b_ms > 0 && now_ms >= b_ms && now_ms - b_ms <= 280) ||
            (s_ms > 0 && now_ms >= s_ms && now_ms - s_ms <= 280)) {
            jazz_try_grant_sp_evade(jazz_p, opponent_index, "pre_dodge_sp_start");
        }
    }

    // 1. 混乱下的对手使用特殊技 -> 结束混乱与SP3锁定
    int was_confused = skill_has_buff(opponent_index, "jazz_confused");
    int had_sp3_lock = skill_has_buff(opponent_index, "jazz_sp2_disable_sp3");
    if (was_confused || had_sp3_lock) {
        skill_consume_buff(opponent_index, "jazz_confused", 99);
        skill_consume_buff(opponent_index, "jazz_sp2_disable_sp3", 99);
        skill_log("JAZZ_CONFUSED_END: P%d used SP%d -> cleared jazz_confused & sp3 lock",
                  opponent_index, sp_level);
    }

    // 2. SP3 永久逆火: 对方发动特殊技瞬间承受爵士 100% ATK 震击且不移除
    if (s_perm_backfire_active[opponent_index] || skill_has_buff(opponent_index, "jazz_sp3_permanent_backfire")) {
        float atk = skill_get_attack(jazz_p);
        float dmg = atk * 1.00f;
        skill_deal_damage(opponent_index, dmg);
        skill_overlay("永久逆火触发 -> 瞬间震击 %.0f 伤害!", dmg);
        skill_log("JAZZ_PERM_BACKFIRE: P%d used SP%d -> dealt %.1f shock dmg (never removed)",
                  opponent_index, sp_level, dmg);
    }
}

static void jazz_on_simulation_tick(uint64_t now_ms) {
    (void)now_ms;
    for (int p = 0; p < 2; p++) {
        if (!jazz_is_self(skill_get_bot_id(p))) continue;
        int opp = 1 - p;

        // 1. SP2 锁定 SP3 仅持续到混乱结束：若混乱自然到期，同步解除锁定
        if (skill_has_buff(opp, "jazz_sp2_disable_sp3") && !skill_has_buff(opp, "jazz_confused")) {
            skill_consume_buff(opp, "jazz_sp2_disable_sp3", 99);
        }

        // 2. SP3 永久逆火绝对不可被移除
        if (s_perm_backfire_active[opp] && !skill_has_buff(opp, "jazz_sp3_permanent_backfire")) {
            skill_apply_buff_dur(opp, "jazz_sp3_permanent_backfire", -1.0f);
            skill_log("JAZZ_PERM_BACKFIRE_LOCK: Restored jazz_sp3_permanent_backfire on P%d", opp);
        }
    }
}

static int jazz_on_ai_special_bait_check(int player_index) {
    if (player_index < 0 || player_index >= 2) return 0;
    return skill_has_buff(player_index, "jazz_confused") ? 1 : 0;
}

static void jazz_on_fight_reset(int player_index) {
    if (player_index >= 0 && player_index < 2) {
        s_combo_hits[player_index]            = 0;
        s_sp2_confused_done[player_index]     = 0;
        s_sp3_backfire_done[player_index]     = 0;
        s_perm_backfire_active[player_index]  = 0;
        s_last_dodge_exhaust_ms[player_index] = 0;
        s_last_evade_ms[player_index][0]      = 0;
        s_last_evade_ms[player_index][1]      = 0;
        s_last_evade_res[player_index][0]     = 0;
        s_last_evade_res[player_index][1]     = 0;
        s_opp_sp_active[player_index]         = 0;
        s_opp_sp_cast_seq[player_index]       = 0;
        s_opp_sp_first_hit_done[player_index] = 0;
        s_opp_sp_evade_granted[player_index]  = 0;
    }
}

BotSkillModule g_module_jazz = {
    .bot_prefix                = "jazz",
    .display_name_zh           = "爵士",
    .on_dodge_enter            = jazz_on_dodge_enter,
    .on_evade_triggered        = jazz_on_evade_triggered,
    .on_evade_check            = jazz_on_evade_check,
    .on_hit_connected          = jazz_on_hit_connected,
    .on_special_state          = jazz_on_special_state,
    .on_opponent_special_state = jazz_on_opponent_special_state,
    .on_simulation_tick        = jazz_on_simulation_tick,
    .on_ai_special_bait_check  = jazz_on_ai_special_bait_check,
    .on_fight_reset            = jazz_on_fight_reset,
};

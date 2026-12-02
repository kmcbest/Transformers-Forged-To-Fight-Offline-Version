#include "../skill_types.h"
#include "../skill_env.h"
#include <string.h>

// ===========================================================================
// 音板 (Soundblaster MP-13B) 技能模块
// Bot ID: soundblaster_gs_mp13b
// ===========================================================================
// 1. 被动 连击保护 (0xE50B): 仅受远程暴击或SP暴击时重置连击，其余攻击保留连击
// 2. 被动 驱散 (0xE950): 远程与重击基础 30% + 连击每5+10% 驱散护甲或近战增益
// 3. 觉醒 信号扰乱 (0xE909): 远程/远程重击命中施加可刷新不叠加减益，降低对手触发增益几率 10%
// 4. 被动 眩晕 (0xE605): 重击命中不可阻挡状态对手立即施加 2.5s 眩晕
// 5. 被动 奇偶连击特技结算:
//    - 任意特殊技结束连击为偶数 -> +25% 攻击增益 (10s)
//    - 任意特殊技结束连击为奇数 -> 对手 -30% 攻击减益 (10s)
// 6. SP1: 末击 80% 施加 8s 20% 破甲；连击每多 20 伤害 +10%
// 7. SP2: 100% 施加 120% ATK 震击，基础 3s，连击每多 10 延长 1s
// 8. SP3: 结束对对手施加 45s 增益控制（缩短其新增益 50% 有效时间）；每击 5%+1%/连击 施加 20s 20% 破甲
// ===========================================================================

#define SB_MAX_CTRL_TIMERS 24

typedef struct {
    int      active;
    int      player_index;
    char     mod_id[80];
    uint64_t expire_ms;
} SbBuffCtrlEntry;

static int             s_sb_combo[2] = {0, 0};
static int             s_last_sp_parity_checked[2] = {0, 0};
static SbBuffCtrlEntry s_ctrl_timers[SB_MAX_CTRL_TIMERS];

static int sb_is_self(const char* bid) {
    return (bid != NULL && strstr(bid, "soundblast") != NULL);
}

static int sb_get_combo(int p) {
    if (p < 0 || p >= 2) return 0;
    int st = skill_count_buffs(p, "soundblaster_combo_guard");
    return (s_sb_combo[p] >= st) ? s_sb_combo[p] : st;
}

static int sb_is_debuff_or_internal(const char* mod_id) {
    if (!mod_id || !mod_id[0]) return 1;
    if (strstr(mod_id, "soundblaster_") != NULL) return 1;
    if (strstr(mod_id, "gp_") != NULL) return 1;
    return (strstr(mod_id, "debuff") != NULL ||
            strstr(mod_id, "bleed") != NULL ||
            strstr(mod_id, "burn") != NULL ||
            strstr(mod_id, "shock") != NULL ||
            strstr(mod_id, "acid") != NULL ||
            strstr(mod_id, "poison") != NULL ||
            strstr(mod_id, "armor_break") != NULL ||
            strstr(mod_id, "power_leak") != NULL ||
            strstr(mod_id, "power_lock") != NULL ||
            strstr(mod_id, "stun") != NULL ||
            strstr(mod_id, "fear") != NULL ||
            strstr(mod_id, "heal_block") != NULL ||
            strstr(mod_id, "counter") != NULL ||
            strstr(mod_id, "callout") != NULL);
}

static void sb_on_fight_reset(int player_index) {
    if (player_index >= 0 && player_index < 2) {
        s_sb_combo[player_index] = 0;
        s_last_sp_parity_checked[player_index] = 0;
        for (int i = 0; i < SB_MAX_CTRL_TIMERS; i++) {
            if (s_ctrl_timers[i].active && s_ctrl_timers[i].player_index == player_index) {
                s_ctrl_timers[i].active = 0;
            }
        }
    }
}

static void sb_on_simulation_tick(uint64_t now_ms) {
    for (int i = 0; i < SB_MAX_CTRL_TIMERS; i++) {
        if (!s_ctrl_timers[i].active) continue;
        if (now_ms >= s_ctrl_timers[i].expire_ms) {
            int tp = s_ctrl_timers[i].player_index;
            char mid[80];
            strncpy(mid, s_ctrl_timers[i].mod_id, sizeof(mid) - 1);
            mid[sizeof(mid) - 1] = '\0';
            s_ctrl_timers[i].active = 0;

            if (tp >= 0 && tp < 2 && skill_has_buff(tp, mid)) {
                skill_consume_buff(tp, mid, 1);
                if (strstr(mid, "unstoppable") != NULL) {
                    skill_set_unstoppable(tp, 0);
                }
                skill_log("SOUNDBLASTER_BUFF_CTRL_EXPIRE: P%d truncated buff '%s' by 50%% duration", tp, mid);
            }
        }
    }
}

static int sb_on_buff_gated(SkillBuffGateContext* ctx) {
    if (!ctx || !ctx->modifier_id || !ctx->modifier_id[0]) return 0;
    int tp = ctx->target_player_index;
    if (tp < 0 || tp >= 2) return 0;

    int opp = 1 - tp;
    if (!sb_is_self(skill_get_bot_id(opp))) return 0;

    if (skill_has_buff(tp, "soundblaster_sig_signal_scramble") && !sb_is_debuff_or_internal(ctx->modifier_id)) {
        if (skill_random_float() < 0.10f) {
            ctx->allow_application = false;
            skill_log("SOUNDBLASTER_SCRAMBLE_BLOCK: blocked opp P%d buff '%s' (10%% scramble)", tp, ctx->modifier_id);
            return 1;
        }
    }
    return 0;
}

static void sb_on_buff_applied(SkillBuffAppliedContext* ctx) {
    if (!ctx || !ctx->modifier_id) return;
    int tp = ctx->target_player_index;
    if (tp < 0 || tp >= 2) return;

    if (strstr(ctx->modifier_id, "soundblaster_combo_guard") != NULL) {
        int st = skill_count_buffs(tp, "soundblaster_combo_guard");
        if (st > s_sb_combo[tp]) s_sb_combo[tp] = st;
    }
}

static void sb_on_opponent_buff_applied(SkillBuffAppliedContext* ctx) {
    if (!ctx || !ctx->modifier_id || !ctx->modifier_id[0]) return;
    int tp = ctx->target_player_index;
    if (tp < 0 || tp >= 2) return;
    if (ctx->override_duration <= 0.20f) return;
    if (!skill_has_buff(tp, "soundblaster_sp3_buff_control")) return;
    if (sb_is_debuff_or_internal(ctx->modifier_id)) return;

    uint64_t half_ms = (uint64_t)(ctx->override_duration * 500.0f);
    if (half_ms < 100ULL) half_ms = 100ULL;

    for (int i = 0; i < SB_MAX_CTRL_TIMERS; i++) {
        if (!s_ctrl_timers[i].active) {
            s_ctrl_timers[i].active = 1;
            s_ctrl_timers[i].player_index = tp;
            strncpy(s_ctrl_timers[i].mod_id, ctx->modifier_id, sizeof(s_ctrl_timers[i].mod_id) - 1);
            s_ctrl_timers[i].mod_id[sizeof(s_ctrl_timers[i].mod_id) - 1] = '\0';
            s_ctrl_timers[i].expire_ms = ctx->now_ms + half_ms;
            skill_log("SOUNDBLASTER_BUFF_CTRL: armed 50%% truncation (%llums) for P%d buff '%s'",
                      (unsigned long long)half_ms, tp, ctx->modifier_id);
            break;
        }
    }
}

static void sb_apply_even_odd_sp_effect(int p) {
    int opp = 1 - p;
    int combo = sb_get_combo(p);
    if ((combo % 2) == 0) {
        skill_apply_buff_dur(p, "soundblaster_even_atk_buff", 10.0f);
        skill_overlay("[%s] 偶数连击(%d)！+25%% 攻击增益 (10秒)！",
                      p == 0 ? "音板" : "敌方音板", combo);
        skill_log("SOUNDBLASTER_SP_EVEN: P%d combo=%d (even) -> 10.0s +25%% atk_buff", p, combo);
    } else {
        skill_apply_buff_dur(opp, "soundblaster_odd_atk_debuff", 10.0f);
        skill_overlay("[%s] 奇数连击(%d)！施加 -30%% 攻击减益 (10秒)！",
                      p == 0 ? "音板" : "敌方音板", combo);
        skill_log("SOUNDBLASTER_SP_ODD: P%d combo=%d (odd) -> 10.0s -30%% atk_debuff on P%d", p, combo, opp);
    }
}

static void sb_on_special_state(int player_index, int sp_level, int entered) {
    if (player_index < 0 || player_index >= 2) return;
    if (!sb_is_self(skill_get_bot_id(player_index))) return;
    int opp = 1 - player_index;

    if (sp_level >= 1 && sp_level <= 3) {
        if (entered) {
            s_last_sp_parity_checked[player_index] = 0;
        } else {
            if (sp_level == 3) {
                skill_apply_buff_dur(opp, "soundblaster_sp3_buff_control", 45.0f);
                skill_log("SOUNDBLASTER_SP3_CTRL: P%d applied 45.0s buff_control to P%d", player_index, opp);
            }
            if (!s_last_sp_parity_checked[player_index]) {
                s_last_sp_parity_checked[player_index] = 1;
                sb_apply_even_odd_sp_effect(player_index);
            }
        }
    }
}

static void sb_on_hit_connected(SkillHitContext* ctx) {
    if (!ctx) return;

    // 1. 音板作为受击方：连击保护 (仅受远程暴击或SP暴击时重置)
    if (sb_is_self(ctx->target_bot_id) && !ctx->is_blocked) {
        int tp = ctx->target_player_index;
        if (tp >= 0 && tp < 2) {
            if (ctx->is_crit && (ctx->is_ranged || ctx->special_index > 0)) {
                int old = s_sb_combo[tp];
                s_sb_combo[tp] = 0;
                skill_consume_buff(tp, "soundblaster_combo_guard", 100);
                skill_log("SOUNDBLASTER_COMBO_RESET: P%d hit by ranged/SP crit (combo %d -> 0)", tp, old);
            } else {
                skill_log("SOUNDBLASTER_COMBO_GUARD: P%d protected combo=%d on non-crit/melee hit",
                          tp, sb_get_combo(tp));
            }
        }
    }

    // 2. 音板作为攻击方
    if (!sb_is_self(ctx->attacker_bot_id) || ctx->is_blocked) return;
    int ap = ctx->attacker_player_index;
    int tp = ctx->target_player_index;

    // 2a. 偶数攻击增益 (+25% 伤害)
    if (skill_has_buff(ap, "soundblaster_even_atk_buff")) {
        ctx->modified_damage *= 1.25f;
    }

    // 2b. 未格挡命中累计连击数
    s_sb_combo[ap]++;
    if (skill_count_buffs(ap, "soundblaster_combo_guard") < 100) {
        skill_apply_buff_dur(ap, "soundblaster_combo_guard", -1.0f);
    }
    int combo = sb_get_combo(ap);

    // 2c. 远程与重击：驱散 (30% + 连击每5+10%) + 觉醒信号扰乱 (刷新10%几率减益)
    if (ctx->is_ranged || ctx->is_heavy || ctx->action_type == 4) {
        skill_apply_buff_dur(tp, "soundblaster_sig_signal_scramble", 8.0f);

        float disp_chance = 0.30f + 0.10f * (float)(combo / 5);
        if (disp_chance > 1.0f) disp_chance = 1.0f;
        if (skill_random_float() < disp_chance) {
            char disp[64] = {0};
            if (skill_dispel_random_buff_by_category(tp, 1, 1, disp, sizeof(disp)) > 0) {
                skill_apply_buff_dur(tp, "soundblaster_ranged_nullify", 0.5f);
                skill_log("SOUNDBLASTER_NULLIFY: P%d combo=%d (%.0f%%) dispelled '%s' on P%d",
                          ap, combo, disp_chance * 100.0f, disp, tp);
            }
        }
    }

    // 2d. 重击命中不可阻挡对手 -> 2.5s 眩晕
    if ((ctx->is_heavy || ctx->action_type == 4) &&
        (skill_is_unstoppable(tp) || skill_has_buff(tp, "unstoppable"))) {
        skill_apply_buff_dur(tp, "soundblaster_heavy_stun", 2.5f);
        skill_stun_player(tp, 2.5f);
        skill_log("SOUNDBLASTER_HEAVY_STUN: P%d stunned Unstoppable P%d for 2.5s", ap, tp);
    }

    // 2e. SP1: 每20连击 +10% 伤害；末击 80% 施加 8s 20% 破甲
    if (ctx->special_index == 1) {
        int steps = combo / 20;
        if (steps > 0) {
            ctx->modified_damage *= (1.0f + 0.10f * (float)steps);
        }
        if (ctx->is_last_hit && skill_random_float() < 0.80f) {
            skill_apply_buff_dur(tp, "soundblaster_sp1_armor_break", 8.0f);
            skill_log("SOUNDBLASTER_SP1: P%d combo=%d last hit applied 8.0s 20%% armor_break to P%d", ap, combo, tp);
        }
    }

    // 2f. SP2: 100% 施加 120% ATK 震击，基础 3s + 每 10 连击延长 1s
    if (ctx->special_index == 2 && ctx->is_last_hit) {
        float shock_dur = 3.0f + (float)(combo / 10);
        skill_apply_buff_dur(tp, "soundblaster_sp2_shock", shock_dur);
        skill_log("SOUNDBLASTER_SP2: P%d combo=%d applied %.1fs 120%% shock to P%d", ap, combo, shock_dur, tp);
    }

    // 2g. SP3: 每击 (5% + 1%*combo) 施加 20s 20% 破甲；末击兜底施加增益控制
    if (ctx->special_index == 3) {
        float brk_chance = 0.05f + 0.01f * (float)combo;
        if (brk_chance > 1.0f) brk_chance = 1.0f;
        if (skill_random_float() < brk_chance) {
            skill_apply_buff_dur(tp, "soundblaster_sp3_armor_break", 20.0f);
            skill_log("SOUNDBLASTER_SP3_BREAK: P%d combo=%d (%.0f%%) applied 20.0s 20%% armor_break to P%d",
                      ap, combo, brk_chance * 100.0f, tp);
        }
        if (ctx->is_last_hit && !skill_has_buff(tp, "soundblaster_sp3_buff_control")) {
            skill_apply_buff_dur(tp, "soundblaster_sp3_buff_control", 45.0f);
            skill_log("SOUNDBLASTER_SP3_CTRL: P%d applied 45.0s buff_control on last hit", ap);
        }
    }
}

static float sb_on_filter_damage(int target_player_index, float final_damage) {
    if (target_player_index < 0 || target_player_index >= 2) return final_damage;
    if (!sb_is_self(skill_get_bot_id(target_player_index))) return final_damage;

    int attacker = 1 - target_player_index;
    if (skill_has_buff(attacker, "soundblaster_odd_atk_debuff")) {
        return final_damage * 0.70f;
    }
    return final_damage;
}

BotSkillModule g_module_soundblaster = {
    .bot_prefix               = "soundblast",
    .display_name_zh          = "音板",
    .on_hit_connected         = sb_on_hit_connected,
    .on_buff_gated            = sb_on_buff_gated,
    .on_buff_applied          = sb_on_buff_applied,
    .on_opponent_buff_applied = sb_on_opponent_buff_applied,
    .on_fight_reset           = sb_on_fight_reset,
    .on_simulation_tick       = sb_on_simulation_tick,
    .on_special_state         = sb_on_special_state,
    .on_filter_damage         = sb_on_filter_damage,
};

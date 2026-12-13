#include "../skill_types.h"
#include "../skill_env.h"
#include <string.h>
#include <stdint.h>
#include <stdbool.h>

// ===========================================================================
// 电影横炮 (Sideswipe ROTF) 专属战斗技能模块
// Bot ID: sideswipe_cin_rotf
// 职业: 格斗系 (Warrior) | 阵营: 汽车人 (Autobot)
// ===========================================================================
// 1. [觉醒 - 我真酷]
//    - 主动避开敌人的一次特殊攻击时（闪避特殊技第一次攻击就算），
//      自身获得 +140% 暴击伤害增益 (sideswipe_cin_sig_cool)，同时对手侧挂 100% 规避克制红图标
//      (sideswipe_cin_sig_anti_evade, E92A)，持续 8 秒（不可叠加、可刷新）。
//    - 若在 8 秒内横炮发动了特殊攻击（SP1/SP2/SP3），则暂停倒计时，延续至本次特殊攻击结束后消耗。
// 2. [被动 - 暴击几率增益]
//    - L4 或 M2 必定暴击（直接结算，无图标、无 callout）。
// 3. [被动 - 远程规避]
//    - 前冲或重击过程中 35% 概率穿透敌方基础远程与远程重击；未穿透则 100% 触发绿色“规避”。
// 4. [被动 - 流血 & 流血联动(暴伤 +75% / 规避克制 -75%)]
//    - 近战(含重击)暴击 45% 施加 65% ATK 4 秒流血；
//    - 对手处于流血状态时：自身挂载黄图标 +75% 暴击伤害、对手侧挂载红图标 E92A 降低 75% 规避概率
//      （与漂移一致采用 80ms 去重 + 75% 乘法压制骰）；流血完全结束后同步消失。
// 5. [SP1 / SP2 / SP3]
//    - SP1 末击 100% 暴击并 100% 施加 110% ATK 2s 流血；
//    - SP2 所有暴击命中 100% 施加 100% ATK 4s 流血；
//    - SP3 除末击外每击 60% 施加 30% ATK 2s 流血；末击必然暴击并 100% 施加 150% ATK 10s 史诗级流血。
// ===========================================================================

static int      s_sig_cool_sp_locked[2]     = {0, 0};
static int      s_last_dodge_ev_id[2]       = {-1, -1};
static uint64_t s_last_cool_ms[2]           = {0, 0};
static uint64_t s_pierce_roll_ms[2]         = {0, 0};
static int      s_pierce_roll_res[2]        = {0, 0};
static uint64_t s_bleed_anti_ms[2][2]       = {{0, 0}, {0, 0}};
static int      s_bleed_anti_res[2][2]      = {{0, 0}, {0, 0}};

static inline int is_movie_sideswipe(const char* bid) {
    return (bid != NULL && strstr(bid, "sideswipe_cin") != NULL);
}

static inline int is_dash_or_heavy_active(int player_index) {
    return (skill_is_heavy_attacking(player_index) || skill_is_dashing(player_index));
}

// 按 350ms 窗口统一掷骰一次 35% 穿透，保证前冲/重击穿透与兜底规避逻辑自洽
static int roll_ranged_pierce_window(int player_index) {
    if (player_index < 0 || player_index >= 2) return 0;
    uint64_t now_ms = skill_now_ms();
    if (s_pierce_roll_ms[player_index] == 0 ||
        now_ms < s_pierce_roll_ms[player_index] ||
        (now_ms - s_pierce_roll_ms[player_index] >= 350)) {
        s_pierce_roll_ms[player_index] = now_ms;
        s_pierce_roll_res[player_index] = (skill_random_float() < 0.35f) ? 1 : 0;
    }
    return s_pierce_roll_res[player_index];
}

// 同步对手流血联动：自身黄图标 +75% 暴击伤害 & 对手侧红图标 -75% 规避克制
static void sync_bleed_link_buffs(int p) {
    if (p < 0 || p >= 2) return;
    const char* bid = skill_get_bot_id(p);
    if (!is_movie_sideswipe(bid)) return;

    int opp = 1 - p;
    int opp_bleeding = skill_has_buff(opp, "bleed");
    if (opp_bleeding) {
        if (!skill_has_buff(p, "sideswipe_cin_bleed_crit_dmg")) {
            skill_apply_buff_dur(p, "sideswipe_cin_bleed_crit_dmg", -1.0f);
            skill_log("SIDESWIPE_CIN: P%d gained +75%% crit dmg (opponent P%d is bleeding)", p, opp);
        }
        if (!skill_has_buff(opp, "sideswipe_cin_anti_evade_passive")) {
            skill_apply_buff_dur(opp, "sideswipe_cin_anti_evade_passive", -1.0f);
            skill_log("SIDESWIPE_CIN: P%d applied -75%% evade debuff icon on bleeding P%d", p, opp);
        }
    } else {
        if (skill_has_buff(p, "sideswipe_cin_bleed_crit_dmg")) {
            skill_consume_buff(p, "sideswipe_cin_bleed_crit_dmg", 99);
            skill_log("SIDESWIPE_CIN: P%d lost +75%% crit dmg (opponent P%d bleed ended)", p, opp);
        }
        if (skill_has_buff(opp, "sideswipe_cin_anti_evade_passive")) {
            skill_consume_buff(opp, "sideswipe_cin_anti_evade_passive", 99);
            skill_log("SIDESWIPE_CIN: P%d removed -75%% evade debuff icon on P%d (bleed ended)", p, opp);
        }
    }
}

static void sideswipe_cin_on_fight_reset(int player_index) {
    if (player_index < 0 || player_index >= 2) return;
    s_sig_cool_sp_locked[player_index] = 0;
    s_last_dodge_ev_id[player_index]   = -1;
    s_last_cool_ms[player_index]       = 0;
    s_pierce_roll_ms[player_index]     = 0;
    s_pierce_roll_res[player_index]    = 0;
    s_bleed_anti_ms[player_index][0]   = 0;
    s_bleed_anti_ms[player_index][1]   = 0;
    s_bleed_anti_res[player_index][0]  = 0;
    s_bleed_anti_res[player_index][1]  = 0;
}

static void sideswipe_cin_on_simulation_tick(uint64_t now_ms) {
    (void)now_ms;
    sync_bleed_link_buffs(0);
    sync_bleed_link_buffs(1);
}

// 觉醒“我真酷”在 8 秒内发动 SP1/SP2/SP3 时暂停倒计时，延续到此次 SP 结束后消耗
static void sideswipe_cin_on_special_state(int player_index, int sp_level, int entered) {
    if (player_index < 0 || player_index >= 2) return;
    const char* bid = skill_get_bot_id(player_index);
    if (!is_movie_sideswipe(bid)) return;

    int opp = 1 - player_index;
    if (entered) {
        if (skill_has_buff(player_index, "sideswipe_cin_sig_cool") ||
            skill_has_buff(opp, "sideswipe_cin_sig_anti_evade")) {
            s_sig_cool_sp_locked[player_index] = sp_level;
            skill_consume_buff(player_index, "sideswipe_cin_sig_cool", 99);
            skill_apply_buff_dur(player_index, "sideswipe_cin_sig_cool", -1.0f);
            skill_consume_buff(opp, "sideswipe_cin_sig_anti_evade", 99);
            skill_apply_buff_dur(opp, "sideswipe_cin_sig_anti_evade", -1.0f);
            skill_log("SIDESWIPE_CIN_SIG_COOL_SP_HOLD: P%d entered SP%d with I'm So Cool -> paused countdown until SP end",
                      player_index, sp_level);
        }
    } else {
        if (s_sig_cool_sp_locked[player_index] != 0) {
            s_sig_cool_sp_locked[player_index] = 0;
            skill_consume_buff(player_index, "sideswipe_cin_sig_cool", 99);
            skill_consume_buff(opp, "sideswipe_cin_sig_anti_evade", 99);
            skill_log("SIDESWIPE_CIN_SIG_COOL_SP_SPENT: P%d exited SP%d -> consumed I'm So Cool (+140%% crit dmg & 100%% anti-evade)",
                      player_index, sp_level);
        }
    }
}

// 反规避检定:
// 1. 觉醒“我真酷”激活期（含 SP 暂停延续期）-> 100% 规避克制
// 2. 对手处于流血状态 -> 降低 75% 规避概率（与漂移同款：80ms 去重 + 独立 75% 乘法压制骰）
static int sideswipe_cin_on_anti_evade_check(int attacker_player_index, const SkillEvadeContext* ctx) {
    if (attacker_player_index < 0 || attacker_player_index >= 2 || !ctx) return 0;
    const char* bid = skill_get_bot_id(attacker_player_index);
    if (!is_movie_sideswipe(bid)) return 0;

    int opp = 1 - attacker_player_index;

    // 1. 觉醒“我真酷” 100% 规避克制
    if (s_sig_cool_sp_locked[attacker_player_index] > 0 ||
        skill_has_buff(attacker_player_index, "sideswipe_cin_sig_cool") ||
        skill_has_buff(opp, "sideswipe_cin_sig_anti_evade")) {
        skill_log("SIDESWIPE_CIN_ANTI_EVADE: P%d I'm So Cool suppressed P%d evade (100%%)",
                  attacker_player_index, ctx->player_index);
        return 1;
    }

    // 2. 对正在流血的对手：降低 75% 规避概率（乘法，对齐漂移 80ms 去重 + 独立压制骰）
    if (skill_has_buff(opp, "bleed") || skill_has_buff(opp, "sideswipe_cin_anti_evade_passive")) {
        int r = ctx->is_ranged ? 1 : 0;
        uint64_t now_ms = skill_now_ms();
        if (s_bleed_anti_ms[attacker_player_index][r] > 0 &&
            now_ms >= s_bleed_anti_ms[attacker_player_index][r] &&
            (now_ms - s_bleed_anti_ms[attacker_player_index][r]) < 80) {
            return s_bleed_anti_res[attacker_player_index][r];
        }

        float roll = skill_random_float();
        int suppress = (roll < 0.75f) ? 1 : 0;
        s_bleed_anti_ms[attacker_player_index][r] = now_ms;
        s_bleed_anti_res[attacker_player_index][r] = suppress;
        if (suppress) {
            skill_log("SIDESWIPE_CIN_ANTI_EVADE: P%d bleed suppressed P%d evade (roll=%.2f < 0.75, ranged=%d)",
                      attacker_player_index, ctx->player_index, roll, r);
        }
        return suppress;
    }

    return 0;
}

// 必暴击检定:
// - 被动 L4 或 M2 必定暴击 (+100% 暴击率，无图标无 callout)
// - SP1 最后一击 100% 暴击
// - SP3 最后一击必然暴击
static int sideswipe_cin_on_crit_chance_mod(int player_index, int atk_level, float* out_bonus) {
    if (player_index < 0 || player_index >= 2 || !out_bonus) return 0;
    const char* bid = skill_get_bot_id(player_index);
    if (!is_movie_sideswipe(bid)) return 0;

    int l_idx = skill_get_combo_light_index(player_index);
    int m_idx = skill_get_combo_medium_index(player_index);

    int is_l4       = (atk_level == 1  && l_idx >= 4);
    int is_m2       = (atk_level == 2  && m_idx >= 2);
    int is_sp1_last = (atk_level == 16 && skill_is_current_hit_last());
    int is_sp3_last = (atk_level == 64 && skill_is_current_hit_last());

    if (is_l4 || is_m2 || is_sp1_last || is_sp3_last) {
        *out_bonus += 1.00f;
        skill_log("SIDESWIPE_CIN_GUARANTEED_CRIT: P%d +100%% crit (al=%d l=%d m=%d last=%d)",
                  player_index, atk_level, l_idx, m_idx, skill_is_current_hit_last());
        return 1;
    }
    return 0;
}

// 远程穿透判定: 前冲或重击过程中 35% 概率直接穿透对方基础远程与远程重击
static int sideswipe_cin_on_ranged_pierce_check(int player_index, int atk_level) {
    (void)atk_level;
    if (player_index < 0 || player_index >= 2) return 0;
    const char* bid = skill_get_bot_id(player_index);
    if (!is_movie_sideswipe(bid)) return 0;
    if (!is_dash_or_heavy_active(player_index)) return 0;

    int pierce = roll_ranged_pierce_window(player_index);
    if (pierce) {
        skill_log("SIDESWIPE_CIN_PIERCE: P%d pierced ranged attack during dash/heavy!", player_index);
    }
    return pierce;
}

// 远程兜底规避: 前冲/重击期间若未触发 35% 穿透，则 100% 触发绿色“规避” Callout
static int sideswipe_cin_on_evade_check(SkillEvadeContext* ctx, int* out_evade) {
    if (!ctx || !out_evade) return 0;
    if (!ctx->is_ranged) return 0;
    if (!is_movie_sideswipe(ctx->bot_id)) return 0;

    int p = ctx->player_index;
    if (!is_dash_or_heavy_active(p)) return 0;

    // 若 35% 穿透检定命中了穿透，则交给穿透通道；未穿透则 100% 规避
    if (roll_ranged_pierce_window(p)) {
        *out_evade = 0;
        return 0;
    }

    *out_evade = 1;
    skill_apply_buff_dur(p, "sideswipe_cin_ranged_evade_callout", 0.8f);
    skill_overlay("[%s] 极速闪影！规避远程打击！", p == 0 ? "电影横炮" : "敌方电影横炮");
    skill_log("SIDESWIPE_CIN_EVADE_RANGED: P%d evaded ranged attack during dash/heavy (callout 规避)", p);
    return 1;
}

// 觉醒技“我真酷”：主动避开敌人的一次特殊攻击时（闪避特殊技第一次攻击就算），
// 获得 +140% 暴击伤害增益（自身黄图标）与 100% 规避克制（对手侧红图标 E92A），持续 8 秒（不可叠加、可刷新）
static void sideswipe_cin_on_attack_ended(SkillAttackEndContext* ctx) {
    if (!ctx || !ctx->is_missed) return;
    if (!is_movie_sideswipe(ctx->target_bot_id)) return;

    int tp = ctx->target_player_index;
    int ap = ctx->attacker_player_index;
    if (tp < 0 || tp >= 2) return;

    // 仅限敌方特殊攻击 (SP1=16, SP2=32, SP3=64 或敌方处于特殊技状态)
    int is_enemy_sp = ((ctx->attack_level & (16 | 32 | 64)) != 0) ||
                      (ap >= 0 && ap <= 1 && skill_is_special_attacking(ap));
    if (!is_enemy_sp) return;

    // 严禁站桩对手空大误触发：必须处于主动后闪/侧闪时间窗 (<= 850ms) 或引擎原生 Avoided (0x0200) 闪避无敌帧
    if (skill_is_dash_attacking(tp) || skill_is_heavy_attacking(tp)) return;
    uint64_t now_ms = skill_now_ms();
    uint64_t back_ms = skill_get_last_backdash_ms(tp);
    uint64_t side_ms = skill_get_last_sidestep_ms(tp);
    uint64_t last_dodge_ms = (back_ms > side_ms) ? back_ms : side_ms;
    bool explicit_avoid_flag = (ctx->flags & HIT_FLAG_AVOIDED) != 0;
    bool active_dodge_window = (last_dodge_ms > 0 && now_ms >= last_dodge_ms && (now_ms - last_dodge_ms <= 850ULL));
    if (!explicit_avoid_flag && !active_dodge_window) return;

    if (ctx->event_id > 1 && ctx->event_id == s_last_dodge_ev_id[tp]) return;
    if (s_last_cool_ms[tp] > 0 && now_ms >= s_last_cool_ms[tp] && (now_ms - s_last_cool_ms[tp] < 150)) return;

    s_last_dodge_ev_id[tp] = ctx->event_id;
    s_last_cool_ms[tp] = now_ms;

    int opp = 1 - tp;
    int was_active = skill_has_buff(tp, "sideswipe_cin_sig_cool");
    if (was_active) {
        skill_consume_buff(tp, "sideswipe_cin_sig_cool", 99);
    }
    if (skill_has_buff(opp, "sideswipe_cin_sig_anti_evade")) {
        skill_consume_buff(opp, "sideswipe_cin_sig_anti_evade", 99);
    }
    skill_apply_buff_dur(tp, "sideswipe_cin_sig_cool", 8.0f);
    skill_apply_buff_dur(opp, "sideswipe_cin_sig_anti_evade", 8.0f);
    skill_overlay("[%s] 我真酷！避开特技 (+140%% 暴伤 & 100%% 规避克制 8秒)",
                  tp == 0 ? "电影横炮" : "敌方电影横炮");
    skill_log("SIDESWIPE_CIN_SIG_COOL: P%d avoided enemy SP (al=%d hit=%d) -> +140%% crit dmg & 100%% anti-evade 8.0s (%s)",
              tp, ctx->attack_level, ctx->hit_index, was_active ? "refreshed" : "applied");
}

static void sideswipe_cin_on_hit_connected(SkillHitContext* ctx) {
    if (!ctx) return;
    if (!is_movie_sideswipe(ctx->attacker_bot_id)) return;

    int ap = ctx->attacker_player_index;
    int tp = ctx->target_player_index;
    if (ap < 0 || ap >= 2 || tp < 0 || tp >= 2) return;

    // 格挡门禁：以下流血仅在未格挡命中时触发
    if (ctx->is_blocked) {
        sync_bleed_link_buffs(ap);
        return;
    }

    // 1. 被动：近战(含重击)暴击 45% 施加 65% ATK 4 秒流血
    if (ctx->special_index == 0 && !ctx->is_ranged && ctx->is_crit) {
        float r = skill_random_float();
        if (r < 0.45f) {
            skill_apply_buff_dur(tp, "sideswipe_cin_crit_bleed", 4.0f);
            skill_log("SIDESWIPE_CIN_MELEE_BLEED: P%d melee crit inflicted bleed (65%% ATK, 4s) on P%d (roll=%.3f<0.45)",
                      ap, tp, r);
        }
    }

    // 2. SP1：末击 100% 暴击，100% 施加 110% ATK 2s 流血
    if (ctx->special_index == 1 && ctx->is_last_hit) {
        skill_apply_buff_dur(tp, "sideswipe_cin_sp1_bleed", 2.0f);
        skill_log("SIDESWIPE_CIN_SP1_BLEED: P%d SP1 lastHit (crit=%d) inflicted bleed (110%% ATK, 2s) on P%d",
                  ap, ctx->is_crit ? 1 : 0, tp);
    }

    // 3. SP2：所有暴击命中 100% 施加 100% ATK 4s 流血
    if (ctx->special_index == 2 && ctx->is_crit) {
        skill_apply_buff_dur(tp, "sideswipe_cin_sp2_bleed", 4.0f);
        skill_log("SIDESWIPE_CIN_SP2_BLEED: P%d SP2 hit%d crit inflicted bleed (100%% ATK, 4s) on P%d",
                  ap, ctx->hit_index, tp);
    }

    // 4. SP3：过程击 60% 施加 30% ATK 2s 流血；末击必然暴击并 100% 施加 150% ATK 10s 史诗级流血
    if (ctx->special_index == 3) {
        if (!ctx->is_last_hit) {
            float r3 = skill_random_float();
            if (r3 < 0.60f) {
                skill_apply_buff_dur(tp, "sideswipe_cin_sp3_bleed_multi", 2.0f);
                skill_log("SIDESWIPE_CIN_SP3_BLEED_MULTI: P%d SP3 hit%d inflicted bleed (30%% ATK, 2s) on P%d (roll=%.3f<0.60)",
                          ap, ctx->hit_index, tp, r3);
            }
        } else {
            skill_apply_buff_dur(tp, "sideswipe_cin_sp3_bleed", 10.0f);
            skill_log("SIDESWIPE_CIN_SP3_BLEED: P%d SP3 lastHit (crit=%d) inflicted bleed (150%% ATK, 10s) on P%d",
                      ap, ctx->is_crit ? 1 : 0, tp);
        }
    }

    // 命中后立即同步对手流血状态 (+75% 暴伤黄图标 & 对手侧 -75% 规避克制红图标)
    sync_bleed_link_buffs(ap);
}

BotSkillModule g_module_sideswipe_cin = {
    .bot_prefix             = "sideswipe_cin",
    .display_name_zh        = "电影横炮",
    .on_fight_reset         = sideswipe_cin_on_fight_reset,
    .on_simulation_tick     = sideswipe_cin_on_simulation_tick,
    .on_special_state       = sideswipe_cin_on_special_state,
    .on_anti_evade_check    = sideswipe_cin_on_anti_evade_check,
    .on_crit_chance_mod     = sideswipe_cin_on_crit_chance_mod,
    .on_ranged_pierce_check = sideswipe_cin_on_ranged_pierce_check,
    .on_evade_check         = sideswipe_cin_on_evade_check,
    .on_attack_ended        = sideswipe_cin_on_attack_ended,
    .on_hit_connected       = sideswipe_cin_on_hit_connected,
};

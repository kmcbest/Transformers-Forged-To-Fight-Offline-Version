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
// 1. [觉醒 - 我真酷！]
//    - 避开敌人的一次特殊攻击时（闪避特殊技第一次攻击就算），获得 +300% 暴击伤害增益 (sideswipe_cin_sig_cool)，
//      持续 6 秒，不可叠加、可刷新。
// 2. [被动 - L4/M2 终结爆发]
//    - L4 或 M2 不可被规避、必定暴击并提升 +75% 暴击伤害；
//    - 可与招牌/流血联动暴伤叠加，直接结算（无额外图标与 callout）。
// 3. [被动 - 前冲/重击远程穿透与规避]
//    - 前冲或重击期间，35% 概率穿透敌方基础远程与远程重击；未触发穿透则 100% 触发绿色“规避”。
// 4. [被动 - 近战暴击流血 & 对流血目标暴击伤害]
//    - 近战(含重击)暴击 45% 施加 65% ATK 4 秒流血；
//    - 对手处于流血状态时挂载黄图标 +75% 暴击伤害，流血完全结束后移除。
// 5. [SP1 / SP2 / SP3]
//    - 技能期间自身 +75% 暴击伤害 (退出 SP 立即回收)；
//    - SP1 全程不可被规避，末击 100% 暴击并 100% 施加 110% ATK 2s 流血；
//    - SP2 最后一击不可被规避，全段暴击 100% 施加 100% ATK 4s 流血；
//    - SP3 末击必然暴击并 100% 施加 150% ATK 10s 史诗级流血。
// ===========================================================================

static int      s_active_sp[2]            = {0, 0};
static int      s_last_dodge_ev_id[2]     = {-1, -1};
static uint64_t s_last_cool_ms[2]         = {0, 0};
static uint64_t s_pierce_roll_ms[2]       = {0, 0};
static int      s_pierce_roll_res[2]      = {0, 0};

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

// 同步“对手流血 -> +75% 暴击伤害”黄图标
static void sync_bleed_crit_dmg_buff(int p) {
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
    } else {
        if (skill_has_buff(p, "sideswipe_cin_bleed_crit_dmg")) {
            skill_consume_buff(p, "sideswipe_cin_bleed_crit_dmg", 99);
            skill_log("SIDESWIPE_CIN: P%d lost +75%% crit dmg (opponent P%d bleed ended)", p, opp);
        }
    }
}

static void sideswipe_cin_on_fight_reset(int player_index) {
    if (player_index < 0 || player_index >= 2) return;
    s_active_sp[player_index]        = 0;
    s_last_dodge_ev_id[player_index] = -1;
    s_last_cool_ms[player_index]     = 0;
    s_pierce_roll_ms[player_index]   = 0;
    s_pierce_roll_res[player_index]  = 0;
}

static void sideswipe_cin_on_simulation_tick(uint64_t now_ms) {
    (void)now_ms;
    sync_bleed_crit_dmg_buff(0);
    sync_bleed_crit_dmg_buff(1);
}

// SP1 / SP2 / SP3 进出同步 +75% 暴击伤害 与 规避克制(SP1全程)
static void sideswipe_cin_on_special_state(int player_index, int sp_level, int entered) {
    if (player_index < 0 || player_index >= 2) return;
    const char* bid = skill_get_bot_id(player_index);
    if (!is_movie_sideswipe(bid)) return;

    if (entered) {
        s_active_sp[player_index] = sp_level;
        skill_apply_buff_dur(player_index, "sideswipe_cin_sp_crit_dmg", 6.0f);
        if (sp_level == 1) {
            skill_apply_buff_dur(player_index, "sideswipe_cin_sp_anti_evade", 6.0f);
        }
        skill_log("SIDESWIPE_CIN: P%d entered SP%d -> +75%% crit dmg%s",
                  player_index, sp_level, (sp_level == 1) ? " + Anti-Evade(all)" : (sp_level == 2 ? " + Anti-Evade(last)" : ""));
    } else {
        if (s_active_sp[player_index] == sp_level) {
            s_active_sp[player_index] = 0;
        }
        skill_consume_buff(player_index, "sideswipe_cin_sp_crit_dmg", 99);
        skill_consume_buff(player_index, "sideswipe_cin_sp_anti_evade", 99);
        skill_log("SIDESWIPE_CIN: P%d exited SP%d -> cleared SP crit dmg & anti-evade",
                  player_index, sp_level);
    }
}

// 反规避检定: SP1 全程、SP2 最后一击、以及普攻 L4/M2 不可规避
static int sideswipe_cin_on_anti_evade_check(int attacker_player_index, const SkillEvadeContext* ctx) {
    (void)ctx;
    if (attacker_player_index < 0 || attacker_player_index >= 2) return 0;
    const char* bid = skill_get_bot_id(attacker_player_index);
    if (!is_movie_sideswipe(bid)) return 0;

    if (s_active_sp[attacker_player_index] == 1 ||
        skill_has_buff(attacker_player_index, "sideswipe_cin_sp_anti_evade")) {
        skill_log("SIDESWIPE_CIN_ANTI_EVADE: P%d SP1 suppressed evade", attacker_player_index);
        return 1;
    }

    if (s_active_sp[attacker_player_index] == 2 && skill_is_current_hit_last()) {
        skill_log("SIDESWIPE_CIN_ANTI_EVADE: P%d SP2 last hit suppressed evade", attacker_player_index);
        return 1;
    }

    int act = skill_get_current_action(attacker_player_index);
    int l_idx = skill_get_combo_light_index(attacker_player_index);
    int m_idx = skill_get_combo_medium_index(attacker_player_index);

    if (l_idx >= 4 || m_idx >= 2) {
        skill_log("SIDESWIPE_CIN_ANTI_EVADE: P%d L4/M2 finisher suppressed evade (act=%d l=%d m=%d)",
                  attacker_player_index, act, l_idx, m_idx);
        return 1;
    }

    return 0;
}

// 必暴击检定:
// - 被动 L4 或 M2 终结击 +100% 暴击率 (必定暴击)
// - SP1 最后一击 +100% 暴击率 (必定暴击)
// - SP3 最后一击 +100% 暴击率 (必然暴击)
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

// 觉醒技“我真酷！”：避开敌人的一次特殊攻击时（闪避特殊技第一次攻击就算），获得 +300% 暴击伤害增益，持续 6 秒（不可叠加、可刷新）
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

    uint64_t now_ms = skill_now_ms();
    if (ctx->event_id > 1 && ctx->event_id == s_last_dodge_ev_id[tp]) return;
    if (s_last_cool_ms[tp] > 0 && now_ms >= s_last_cool_ms[tp] && (now_ms - s_last_cool_ms[tp] < 150)) return;

    s_last_dodge_ev_id[tp] = ctx->event_id;
    s_last_cool_ms[tp] = now_ms;

    // 不可叠加、可刷新：先清旧再重新施加 6.0 秒
    int was_active = skill_has_buff(tp, "sideswipe_cin_sig_cool");
    if (was_active) {
        skill_consume_buff(tp, "sideswipe_cin_sig_cool", 99);
    }
    skill_apply_buff_dur(tp, "sideswipe_cin_sig_cool", 6.0f);
    skill_overlay("[%s] 我真酷！避开特技 (+300%% 暴伤 6秒)",
                  tp == 0 ? "电影横炮" : "敌方电影横炮");
    skill_log("SIDESWIPE_CIN_SIG_COOL: P%d avoided enemy SP (al=%d hit=%d) -> +300%% crit dmg 6.0s (%s)",
              tp, ctx->attack_level, ctx->hit_index, was_active ? "refreshed" : "applied");
}

static void sideswipe_cin_on_hit_connected(SkillHitContext* ctx) {
    if (!ctx) return;
    if (!is_movie_sideswipe(ctx->attacker_bot_id)) return;

    int ap = ctx->attacker_player_index;
    int tp = ctx->target_player_index;
    if (ap < 0 || ap >= 2 || tp < 0 || tp >= 2) return;

    int is_l4 = (ctx->special_index == 0 && !ctx->is_ranged && !ctx->is_heavy &&
                 ctx->action_type == 1 && skill_get_combo_light_index(ap) >= 4);
    int is_m2 = (ctx->special_index == 0 && !ctx->is_ranged && !ctx->is_heavy &&
                 ctx->action_type == 2 && skill_get_combo_medium_index(ap) >= 2);

    // 1. L4 或 M2 终结一击 +75% 暴击伤害 (可与招牌 +300% / 流血联动 +75% 叠加，无图标无 callout 直接结算)
    if ((is_l4 || is_m2) && ctx->is_crit) {
        float cur_mult = 1.50f
                       + (skill_has_buff(ap, "sideswipe_cin_sig_cool") ? 3.00f : 0.0f)
                       + (skill_has_buff(ap, "sideswipe_cin_bleed_crit_dmg") ? 0.75f : 0.0f);
        float target_mult = cur_mult + 0.75f;
        ctx->modified_damage *= (target_mult / cur_mult);
        skill_log("SIDESWIPE_CIN_FINISHER_CDMG: P%d %s crit scaled %.2fx -> %.2fx (dmg=%.1f)",
                  ap, is_l4 ? "L4" : "M2", cur_mult, target_mult, ctx->modified_damage);
    }

    // 格挡门禁：以下流血仅在未格挡命中时触发
    if (ctx->is_blocked) {
        sync_bleed_crit_dmg_buff(ap);
        return;
    }

    // 2. 被动：近战(含重击)暴击 45% 施加 65% ATK 4 秒流血
    if (ctx->special_index == 0 && !ctx->is_ranged && ctx->is_crit) {
        float r = skill_random_float();
        if (r < 0.45f) {
            skill_apply_buff_dur(tp, "sideswipe_cin_crit_bleed", 4.0f);
            skill_log("SIDESWIPE_CIN_MELEE_BLEED: P%d melee crit inflicted bleed (65%% ATK, 4s) on P%d (roll=%.3f<0.45)",
                      ap, tp, r);
        }
    }

    // 3. SP1：末击 100% 暴击、不可规避，100% 施加 110% ATK 2s 流血
    if (ctx->special_index == 1 && ctx->is_last_hit) {
        skill_apply_buff_dur(tp, "sideswipe_cin_sp1_bleed", 2.0f);
        skill_log("SIDESWIPE_CIN_SP1_BLEED: P%d SP1 lastHit (crit=%d) inflicted bleed (110%% ATK, 2s) on P%d",
                  ap, ctx->is_crit ? 1 : 0, tp);
    }

    // 4. SP2：所有暴击命中 100% 施加 100% ATK 4s 流血
    if (ctx->special_index == 2 && ctx->is_crit) {
        skill_apply_buff_dur(tp, "sideswipe_cin_sp2_bleed", 4.0f);
        skill_log("SIDESWIPE_CIN_SP2_BLEED: P%d SP2 hit%d crit inflicted bleed (100%% ATK, 4s) on P%d",
                  ap, ctx->hit_index, tp);
    }

    // 5. SP3：末击必然暴击并 100% 施加 150% ATK 10s 史诗级流血
    if (ctx->special_index == 3 && ctx->is_last_hit) {
        skill_apply_buff_dur(tp, "sideswipe_cin_sp3_bleed", 10.0f);
        skill_log("SIDESWIPE_CIN_SP3_BLEED: P%d SP3 lastHit (crit=%d) inflicted bleed (150%% ATK, 10s) on P%d",
                  ap, ctx->is_crit ? 1 : 0, tp);
    }

    // 命中后立即同步对手流血状态给予 +75% 暴击伤害
    sync_bleed_crit_dmg_buff(ap);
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

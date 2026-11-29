#include "../skill_types.h"
#include "../skill_env.h"
#include <string.h>

// ===========================================================================
// 路障 (Barricade CIN DOTM) 技能模块
// Bot ID: barricade_cin_dotm
// ===========================================================================
// 1. [被动] 被击倒起身: 85% 近战规避(3s)、85% 远程规避(3s)、40% 暴击几率(7.5s)
// 2. [被动] 暴击伤害: 近战暴击额外 +144% * (对手当前能量 / 3.0) 暴伤 (无图标)
// 3. [被动 + 觉醒] 远程普攻命中或被防: 20% 概率施加1层逆火 (10.2s，可叠加)
// 4. [SP1 + 觉醒] 最后一击命中: 100% 施加1层逆火 (15.3s，可叠加)
//    - 对手激活任意 SP 时，每层逆火造成路障 100% ATK 瞬时伤害并消耗全部逆火
// 5. [SP2] 最后一击命中: 立即盗取对手当前能量的 36% 转给自己 (红字呼出，无图标)
// 6. [SP3] 技能发动时: 获得 +25% 暴击几率增益 (25s)
// ===========================================================================

static uint64_t s_knockdown_standup_ms[2] = {0, 0};
static uint64_t s_last_evade_ms[2][2]     = {{0, 0}, {0, 0}};
static int      s_last_evade_res[2][2]    = {{0, 0}, {0, 0}};

static int barricade_is_self(const char* bid) {
    return (bid && strstr(bid, "barricade") != NULL);
}

static void barricade_on_fight_reset(int player_index) {
    if (player_index >= 0 && player_index < 2) {
        s_knockdown_standup_ms[player_index] = 0;
        s_last_evade_ms[player_index][0] = 0;
        s_last_evade_ms[player_index][1] = 0;
        s_last_evade_res[player_index][0] = 0;
        s_last_evade_res[player_index][1] = 0;
    }
}

static void barricade_on_hit_connected(SkillHitContext* ctx) {
    if (!ctx) return;
    uint64_t now_ms = skill_now_ms();

    // 1. 作为受击方: 重击/SP末击被击倒 -> 约900ms起身后结算三项起身增益
    if (barricade_is_self(ctx->target_bot_id)) {
        if (!ctx->is_blocked && (ctx->is_heavy || (ctx->special_index > 0 && ctx->is_last_hit))) {
            s_knockdown_standup_ms[ctx->target_player_index] = now_ms + 900;
        }
    }

    // 2. 作为攻击方: 远程普攻(命中或被防) 20% 逆火、SP1末击逆火、SP2末击能量窃取
    if (barricade_is_self(ctx->attacker_bot_id)) {
        int ap = ctx->attacker_player_index;
        int tp = ctx->target_player_index;

        if (ctx->special_index == 0 && ctx->is_ranged) {
            if (skill_random_float() < 0.20f) {
                skill_apply_buff_dur(tp, "barricade_backfire_ranged", 10.2f);
                skill_overlay("[%s] 远程触发逆火 (10.2s)", ap == 0 ? "我方" : "敌方");
                skill_log("BARRICADE: P%d basic ranged (%s) -> applied barricade_backfire_ranged (10.2s) to P%d",
                          ap, ctx->is_blocked ? "blocked" : "hit", tp);
            }
        } else if (!ctx->is_blocked && ctx->special_index == 1 && ctx->is_last_hit) {
            skill_apply_buff_dur(tp, "barricade_backfire_sp1", 15.3f);
            skill_overlay("[%s] SP1 命中 -> 施加逆火 (15.3s)", ap == 0 ? "我方" : "敌方");
            skill_log("BARRICADE: P%d SP1 last hit -> applied barricade_backfire_sp1 (15.3s) to P%d", ap, tp);
        } else if (!ctx->is_blocked && ctx->special_index == 2 && ctx->is_last_hit) {
            float opp_mana = skill_get_mana(tp);
            float steal = opp_mana * 0.36f;
            if (steal > 0.0f) {
                skill_add_mana(tp, -steal);
                skill_add_mana(ap, steal);
            }
            skill_apply_buff_dur(tp, "barricade_sp2_power_steal", 0.05f);
            skill_overlay("[%s] 能量窃取 %.2f 格!", ap == 0 ? "我方" : "敌方", steal);
            skill_log("BARRICADE: P%d SP2 last hit stole %.3f bars (36%% of %.3f) from P%d",
                      ap, steal, opp_mana, tp);
        }
    }
}

static void barricade_on_simulation_tick(uint64_t now_ms) {
    for (int p = 0; p < 2; p++) {
        if (s_knockdown_standup_ms[p] > 0 && now_ms >= s_knockdown_standup_ms[p]) {
            s_knockdown_standup_ms[p] = 0;
            if (!barricade_is_self(skill_get_bot_id(p))) continue;

            if (skill_random_float() < 0.85f) {
                skill_apply_buff_dur(p, "barricade_knockdown_evade_melee", 3.0f);
            }
            if (skill_random_float() < 0.85f) {
                skill_apply_buff_dur(p, "barricade_knockdown_evade_ranged", 3.0f);
            }
            if (skill_random_float() < 0.40f) {
                skill_apply_buff_dur(p, "barricade_knockdown_crit_rate", 7.5f);
            }
            skill_log("BARRICADE: P%d knockdown standup resolved evade/crit rolls", p);
        }
    }
}

static int barricade_on_evade_check(SkillEvadeContext* ctx, int* out_evade) {
    if (!ctx || !out_evade || !barricade_is_self(ctx->bot_id)) return 0;
    int p = ctx->player_index;
    if (p < 0 || p >= 2) return 0;
    int r_idx = ctx->is_ranged ? 1 : 0;
    const char* buff_key = r_idx ? "barricade_knockdown_evade_ranged" : "barricade_knockdown_evade_melee";
    if (!skill_has_buff(p, buff_key)) return 0;

    uint64_t now_ms = skill_now_ms();
    if (now_ms - s_last_evade_ms[p][r_idx] < 80) {
        *out_evade = s_last_evade_res[p][r_idx];
        return 1;
    }

    int triggered = (skill_random_float() < 0.85f) ? 1 : 0;
    s_last_evade_ms[p][r_idx] = now_ms;
    s_last_evade_res[p][r_idx] = triggered;
    *out_evade = triggered;
    skill_log("BARRICADE_EVADE_%s: P%d -> %s (85%%)", r_idx ? "RANGED" : "MELEE", p, triggered ? "EVADED" : "MISS_ROLL");
    return 1;
}

static void barricade_on_evade_triggered(int evader_player_index, int is_ranged) {
    (void)is_ranged;
    if (evader_player_index < 0 || evader_player_index >= 2) return;
    if (!barricade_is_self(skill_get_bot_id(evader_player_index))) return;
    skill_apply_buff_dur(evader_player_index, "gp_evade_callout", 1.0f);
}

static void barricade_on_special_state(int player_index, int sp_level, int entered) {
    if (player_index < 0 || player_index >= 2 || !entered || sp_level != 3) return;
    if (!barricade_is_self(skill_get_bot_id(player_index))) return;

    skill_apply_buff_dur(player_index, "barricade_sp3_crit_rate", 25.0f);
    skill_overlay("[%s] SP3 暴击几率 +25%% (25s)", player_index == 0 ? "我方" : "敌方");
    skill_log("BARRICADE: P%d SP3 activated -> barricade_sp3_crit_rate (+25%%, 25.0s)", player_index);
}

static void barricade_on_opponent_special_state(int opponent_index, int sp_level, int entered) {
    if (opponent_index < 0 || opponent_index >= 2 || !entered || sp_level <= 0) return;
    int bp = 1 - opponent_index;
    if (!barricade_is_self(skill_get_bot_id(bp))) return;

    int stacks = skill_count_buffs(opponent_index, "barricade_backfire");
    if (stacks <= 0) return;

    float atk = skill_get_attack(bp);
    float dmg = atk * 1.00f * (float)stacks;
    skill_deal_damage(opponent_index, dmg);
    skill_consume_buff(opponent_index, "barricade_backfire", 99);
    skill_overlay("逆火触发 (%d层) -> 造成 %.0f 瞬时伤害!", stacks, dmg);
    skill_log("BARRICADE: Opponent P%d used SP%d -> Backfire %d stacks dealt %.1f instant dmg (atk=%.1f) and consumed",
              opponent_index, sp_level, stacks, dmg, atk);
}

static int barricade_on_crit_damage_mod(int player_index, int atk_level, float* out_bonus) {
    if (!out_bonus || player_index < 0 || player_index >= 2) return 0;
    if (!barricade_is_self(skill_get_bot_id(player_index))) return 0;
    // 仅近战攻击 (非远程 flag 8)
    if ((atk_level & 8) || !(atk_level & (1 | 2 | 4 | 16 | 32 | 64))) return 0;

    float opp_mana = skill_get_mana(1 - player_index);
    if (opp_mana <= 0.0f) return 0;
    float pct = opp_mana / 3.0f;
    if (pct > 1.0f) pct = 1.0f;
    *out_bonus = 1.44f * pct;

    static uint64_t s_last_cd_log_ms[2] = {0, 0};
    uint64_t now_ms = skill_now_ms();
    if (now_ms >= s_last_cd_log_ms[player_index] + 1000) {
        s_last_cd_log_ms[player_index] = now_ms;
        skill_log("BARRICADE_CRIT_DMG: P%d melee bonus=+%.2f (opp_mana=%.2f)", player_index, *out_bonus, opp_mana);
    }
    return 1;
}

BotSkillModule g_module_barricade = {
    .bot_prefix                = "barricade",
    .display_name_zh           = "路障",
    .on_hit_connected          = barricade_on_hit_connected,
    .on_evade_check            = barricade_on_evade_check,
    .on_evade_triggered        = barricade_on_evade_triggered,
    .on_simulation_tick        = barricade_on_simulation_tick,
    .on_special_state          = barricade_on_special_state,
    .on_opponent_special_state = barricade_on_opponent_special_state,
    .on_crit_damage_mod        = barricade_on_crit_damage_mod,
    .on_fight_reset            = barricade_on_fight_reset,
};

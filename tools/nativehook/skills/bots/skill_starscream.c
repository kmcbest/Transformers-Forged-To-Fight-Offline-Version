#include "../skill_types.h"
#include "../skill_env.h"
#include <string.h>

// ===========================================================================
// 红蜘蛛 (Starscream G1) 技能模块
// Bot ID: fte_stars_gs_t3
// ===========================================================================
// 1. 被动 零射线: 基础远程命中 100% 驱散 1 个护甲/近战/攻击增益，成功时造成 95% ATK 即时震击伤害
// 2. 觉醒 驱散所有希望: 远程普攻 70% 驱散任意战斗增益（不含模块/道具），每次造成 95% ATK 即时震击伤害
// 3. SP3 狡猾的背叛: 驱散至多 5 个任意增益，每次造成 95% ATK 即时震击伤害
// 4. 被动 规避近战重击: 20% 概率规避 (无图标，即将命中时检定)
// 5. 被动 暴击几率: 远程普通攻击暴击几率 +40% (atk_level == 8)
// 6. SP1 远程伤害: 远程伤害 +70%, 射速 +40%, 持续 10s
// 7. SP2 破甲: 最后一击 85% 概率施加 70% 破甲, 持续 7s
// 8. 被动 重击燃烧: 重击命中 20% 几率施加 4s 燃烧 (40% ATK)
// ===========================================================================

static int starscream_is_self(const char* bid) {
    return (bid != NULL && strstr(bid, "fte_stars") != NULL);
}

static const char* const k_starscream_atk_buff_tokens[] = {
    "attack_buff", "atk_buff", "atk_boost", "optimus_heavy_atk_buff",
    "optimus_sp1_atk_buff", "dark_energy", "frenzy"
};

static const char* const k_starscream_extra_buff_tokens[] = {
    "ranged_boost", "ranged_buff", "unstoppable", "evade_melee", "evade_ranged",
    "crit_rate", "crit_damage", "power_gain", "power_rate_buff", "regen",
    "shield", "unblockable", "resistance", "dmg_resist"
};

static int starscream_dispel_tokens(int tp, const char* const* tokens, int count, char* out_name, int out_len) {
    for (int i = 0; i < count; i++) {
        if (skill_has_buff(tp, tokens[i])) {
            skill_consume_buff(tp, tokens[i], 1);
            if (strcmp(tokens[i], "unstoppable") == 0) {
                skill_set_unstoppable(tp, 0);
            }
            if (out_name && out_len > 0) {
                strncpy(out_name, tokens[i], (size_t)out_len - 1);
                out_name[out_len - 1] = '\0';
            }
            return 1;
        }
    }
    return 0;
}

// 零射线限定：护甲 / 近战 / 攻击 增益
static int starscream_dispel_one_basic_cat(int tp, char* out_name, int out_len) {
    if (skill_dispel_random_buff_by_category(tp, 1, 1, out_name, out_len) > 0) {
        return 1;
    }
    int n_atk = (int)(sizeof(k_starscream_atk_buff_tokens) / sizeof(k_starscream_atk_buff_tokens[0]));
    return starscream_dispel_tokens(tp, k_starscream_atk_buff_tokens, n_atk, out_name, out_len);
}

// 觉醒 / SP3：任意战斗增益（排除模块/消耗品类）
static int starscream_dispel_one_any(int tp, char* out_name, int out_len) {
    if (starscream_dispel_one_basic_cat(tp, out_name, out_len)) {
        return 1;
    }
    if (skill_is_unstoppable(tp) || skill_has_buff(tp, "unstoppable")) {
        skill_consume_buff(tp, "unstoppable", 1);
        skill_set_unstoppable(tp, 0);
        if (out_name && out_len > 0) {
            strncpy(out_name, "unstoppable", (size_t)out_len - 1);
            out_name[out_len - 1] = '\0';
        }
        return 1;
    }
    int n_extra = (int)(sizeof(k_starscream_extra_buff_tokens) / sizeof(k_starscream_extra_buff_tokens[0]));
    return starscream_dispel_tokens(tp, k_starscream_extra_buff_tokens, n_extra, out_name, out_len);
}

static int starscream_on_evade_check(SkillEvadeContext* ctx, int* out_evade) {
    if (!ctx || !out_evade || !starscream_is_self(ctx->bot_id)) return 0;
    if (!ctx->is_ranged && skill_is_heavy_attacking(1 - ctx->player_index)) {
        if (skill_random_float() < 0.20f) {
            *out_evade = 1;
            skill_log("STARSCREAM_EVADE: P%d evaded incoming heavy melee (no HUD icon)", ctx->player_index);
            return 1;
        }
    }
    return 0;
}

static void starscream_on_evade_triggered(int evader_player_index, int is_ranged) {
    (void)is_ranged;
    if (evader_player_index < 0 || evader_player_index >= 2) return;
    if (!starscream_is_self(skill_get_bot_id(evader_player_index))) return;
    skill_apply_buff_dur(evader_player_index, "gp_evade_callout", 1.0f);
    skill_log("STARSCREAM_EVADE_CALLOUT: P%d triggered green evade callout", evader_player_index);
}

static int starscream_on_crit_chance_mod(int player_index, int atk_level, float* out_bonus) {
    if (player_index < 0 || player_index >= 2 || !out_bonus) return 0;
    if (!starscream_is_self(skill_get_bot_id(player_index))) return 0;

    // 远程普通攻击 (atk_level == 8) 暴击几率提升 40%
    if (atk_level == 8) {
        *out_bonus += 0.40f;
        return 1;
    }
    return 0;
}

static void starscream_on_buff_applied(SkillBuffAppliedContext* ctx) {
    if (!ctx || !ctx->modifier_id || !ctx->modifier_id[0]) return;
    if (strstr(ctx->modifier_id, "starscream_sp1_ranged_buff") != NULL) {
        int tp = ctx->target_player_index;
        skill_set_ranged_boost(tp, 10000, 0.70f, 0.40f);
        skill_overlay("[%s] SP1 远程强化！伤害+70%% / 射速+40%% (10秒)！",
                      tp == 0 ? "红蜘蛛" : "敌方红蜘蛛");
        skill_log("STARSCREAM_SP1: P%d ranged boost active (+70%% dmg, +40%% spd, 10.0s)", tp);
    }
}

static void starscream_on_hit_connected(SkillHitContext* ctx) {
    if (!ctx || !starscream_is_self(ctx->attacker_bot_id)) return;
    if (ctx->is_blocked) return;

    int ap = ctx->attacker_player_index;
    int tp = ctx->target_player_index;
    float atk = skill_get_attack(ap);
    if (atk <= 0.0f) atk = 2859.0f;
    float shock_dmg = atk * 0.95f;
    char dispelled[64] = {0};

    // 1. 基础远程攻击命中: 被动 零射线 (100% 护甲/近战/攻击) + 觉醒 驱散所有希望 (70% 任意增益)
    if (ctx->is_ranged && ctx->special_index == 0) {
        int total_dispelled = 0;

        if (starscream_dispel_one_basic_cat(tp, dispelled, sizeof(dispelled))) {
            total_dispelled++;
            skill_apply_buff_dur(tp, "starscream_null_ray_dispel", 0.5f);
            skill_deal_damage(tp, shock_dmg);
            skill_overlay("[%s] 零射线驱散 [%s]！触发 95%% 震击！",
                          ap == 0 ? "红蜘蛛" : "敌方红蜘蛛", dispelled);
            skill_log("STARSCREAM_NULL_RAY: P%d dispelled %s on P%d -> shock %.1f", ap, dispelled, tp, shock_dmg);
        }

        if (skill_random_float() < 0.70f && starscream_dispel_one_any(tp, dispelled, sizeof(dispelled))) {
            total_dispelled++;
            skill_apply_buff_dur(tp, "starscream_sig_nullify", 0.5f);
            skill_deal_damage(tp, shock_dmg);
            skill_overlay("[%s] 觉醒驱散 [%s]！追加 95%% 震击！",
                          ap == 0 ? "红蜘蛛" : "敌方红蜘蛛", dispelled);
            skill_log("STARSCREAM_SIG_NULLIFY: P%d dispelled %s on P%d -> shock %.1f (total=%d)",
                      ap, dispelled, tp, shock_dmg, total_dispelled);
        }
    }

    // 2. 重击命中: 20% 几率施加 4s 燃烧 (40% ATK)
    if (ctx->special_index == 0 && (ctx->is_heavy || ctx->action_type == 4)) {
        if (skill_random_float() < 0.20f) {
            skill_apply_buff_dur(tp, "starscream_heavy_burn", 4.0f);
            skill_overlay("[%s] 重击灼烧！施加 40%% 燃烧 (4秒)！",
                          ap == 0 ? "红蜘蛛" : "敌方红蜘蛛");
            skill_log("STARSCREAM_HEAVY_BURN: P%d heavy applied 4.0s burn to P%d", ap, tp);
        }
    }

    // 3. SP2 最后一击命中: 85% 概率施加 70% 破甲 (7秒)
    if (ctx->special_index == 2 && ctx->is_last_hit) {
        if (skill_random_float() < 0.85f) {
            skill_apply_buff_dur(tp, "starscream_sp2_armor_break", 7.0f);
            skill_overlay("[%s] SP2 破甲命中！施加 70%% 破甲 (7秒)！",
                          ap == 0 ? "红蜘蛛" : "敌方红蜘蛛");
            skill_log("STARSCREAM_SP2: P%d last hit applied 7.0s 70%% armor_break to P%d", ap, tp);
        }
    }

    // 4. SP3 狡猾的背叛: 驱散至多 5 个任意增益，每次造成 95% ATK 即时震击伤害
    if (ctx->special_index == 3 && ctx->is_last_hit) {
        int dispelled_cnt = 0;
        for (int i = 0; i < 5; i++) {
            if (!starscream_dispel_one_any(tp, dispelled, sizeof(dispelled))) break;
            dispelled_cnt++;
            skill_deal_damage(tp, shock_dmg);
            skill_log("STARSCREAM_SP3_NULLIFY: P%d dispelled #%d (%s) on P%d -> shock %.1f",
                      ap, dispelled_cnt, dispelled, tp, shock_dmg);
        }
        if (dispelled_cnt > 0) {
            skill_apply_buff_dur(tp, "starscream_sp3_nullify", 0.5f);
            skill_overlay("[%s] 狡猾的背叛！驱散 %d 个增益，引爆 %d 次 95%% 震击！",
                          ap == 0 ? "红蜘蛛" : "敌方红蜘蛛", dispelled_cnt, dispelled_cnt);
        }
    }
}

BotSkillModule g_module_starscream = {
    .bot_prefix         = "fte_stars",
    .display_name_zh    = "红蜘蛛",
    .on_evade_check     = starscream_on_evade_check,
    .on_evade_triggered = starscream_on_evade_triggered,
    .on_crit_chance_mod = starscream_on_crit_chance_mod,
    .on_buff_applied    = starscream_on_buff_applied,
    .on_hit_connected   = starscream_on_hit_connected,
};

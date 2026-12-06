#include "../skill_types.h"
#include "../skill_env.h"
#include <string.h>

static int s_is_heavy_active[2] = {0, 0};
static uint64_t s_heavy_end_ms[2] = {0, 0};
static float s_last_recorded_mana[2] = {0.0f, 0.0f};
static int s_heavy_ranged_pierced[2] = {0, 0};

static int cheetor_is_self(const char* bid) {
    return (bid != NULL && strstr(bid, "cheetor") != NULL);
}

static void cheetor_on_attack_start(int player_index, int action_type) {
    if (player_index < 0 || player_index >= 2) return;
    if (!cheetor_is_self(skill_get_bot_id(player_index))) return;
    if (action_type == 4 || action_type == 0x100) {
        uint64_t now_ms = skill_now_ms();
        s_is_heavy_active[player_index] = 1;
        s_heavy_end_ms[player_index] = now_ms + 1500;
        s_heavy_ranged_pierced[player_index] = (skill_random_float() < 0.35f) ? 1 : 0;
        skill_log("CHEETOR_HEAVY_START: P%d started heavy (pierce=%d)", player_index, s_heavy_ranged_pierced[player_index]);
    }
}

static int cheetor_on_crit_chance_mod(int player_index, int atk_level, float* out_bonus) {
    (void)atk_level;
    if (player_index < 0 || player_index >= 2 || !out_bonus) return 0;
    if (!cheetor_is_self(skill_get_bot_id(player_index))) return 0;
    if (skill_has_buff(player_index, "cheetor_signature_feral_strike")) {
        *out_bonus += 0.40f;
        return 1;
    }
    return 0;
}

static int cheetor_on_anti_evade_check(int attacker_player_index, const SkillEvadeContext* ctx) {
    (void)ctx;
    if (attacker_player_index < 0 || attacker_player_index >= 2) return 0;
    if (!cheetor_is_self(skill_get_bot_id(attacker_player_index))) return 0;
    if (skill_has_buff(attacker_player_index, "cheetor_signature_feral_strike")) {
        return 1; // 野生突击期间对手无法规避
    }
    return 0;
}

static int cheetor_on_ranged_pierce_check(int player_index, int atk_level) {
    (void)atk_level;
    if (player_index < 0 || player_index >= 2) return 0;
    if (!cheetor_is_self(skill_get_bot_id(player_index))) return 0;
    if ((s_is_heavy_active[player_index] || skill_is_heavy_attacking(player_index)) &&
        s_heavy_ranged_pierced[player_index]) {
        return 1;
    }
    return 0;
}

static void cheetor_on_hit_connected(SkillHitContext* ctx) {
    if (!ctx) return;
    if (!cheetor_is_self(ctx->attacker_bot_id)) return;

    int ap = ctx->attacker_player_index;
    int tp = ctx->target_player_index;

    if (ctx->is_heavy) {
        s_is_heavy_active[ap] = 0;
        s_heavy_end_ms[ap] = 0;
    }

    if (ctx->is_blocked) return;

    // 1. 近战暴击流血：45% 概率施加 4 秒流血 (65% ATK)
    if (ctx->is_crit && !ctx->is_ranged) {
        if (skill_random_float() < 0.45f) {
            skill_apply_buff_dur(tp, "cheetor_crit_bleed", 4.0f);
            skill_log("CHEETOR_CRIT_BLEED: P%d inflicted bleed on P%d", ap, tp);
        }
    }

    // 2. 连击充能：L4 或 M2 获得 2.5% 最大能量
    int is_l4 = (ctx->action_type == 1 && (skill_get_combo_light_index(ap) >= 4 || ctx->hit_index == 3));
    int is_m2 = (ctx->action_type == 2 && skill_get_combo_medium_index(ap) >= 2 && ctx->hit_index == 0);
    if (!ctx->is_ranged && ctx->special_index == 0 && (is_l4 || is_m2)) {
        skill_add_mana(ap, 0.075f);
        skill_apply_buff_dur(ap, "cheetor_combo_power_gain", 1.0f);
        skill_log("CHEETOR_POWER: P%d %s hit -> +2.5%% max power", ap, is_l4 ? "L4" : "M2");
    }

    // 3. 野生突击期间：无视护甲 (armor_penetration = 1.0f)
    if (skill_has_buff(ap, "cheetor_signature_feral_strike")) {
        ctx->armor_penetration = 1.0f;
    }

    // 4. SP1：阻止修复与收招 100% 流血 8 秒 (100% ATK)
    if (ctx->special_index == 1 && ctx->is_last_hit) {
        skill_apply_buff_dur(tp, "cheetor_sp1_bleed", 8.0f);
        skill_apply_buff_dur(tp, "cheetor_sp1_heal_block", 8.0f);
        skill_log("CHEETOR_SP1: P%d applied heal block and 8s bleed on P%d", ap, tp);
    }

    // 5. SP2：对手能量越少伤害越高 (最高 +50%)，获得 12 秒 +50% 能量功率
    if (ctx->special_index == 2) {
        float opp_ratio = skill_get_mana(tp) / 3.0f;
        if (opp_ratio < 0.0f) opp_ratio = 0.0f;
        if (opp_ratio > 1.0f) opp_ratio = 1.0f;
        float bonus_mult = 0.50f * (1.0f - opp_ratio);
        ctx->modified_damage *= (1.0f + bonus_mult);
        if (ctx->is_last_hit) {
            skill_apply_buff_dur(ap, "cheetor_sp2_power_buff", 12.0f);
            skill_log("CHEETOR_SP2: P%d opp_mana_ratio=%.2f -> +%.0f%% dmg & 12s power rate", ap, opp_ratio, bonus_mult * 100.0f);
        }
    }

    // 6. SP3：对手能量越少伤害越高 (最高 +100%)，能量锁定 10 秒并燃烧 3% 能量
    if (ctx->special_index == 3) {
        float opp_ratio = skill_get_mana(tp) / 3.0f;
        if (opp_ratio < 0.0f) opp_ratio = 0.0f;
        if (opp_ratio > 1.0f) opp_ratio = 1.0f;
        float bonus_mult = 1.00f * (1.0f - opp_ratio);
        ctx->modified_damage *= (1.0f + bonus_mult);
        if (ctx->is_last_hit) {
            skill_apply_buff_dur(tp, "cheetor_sp3_power_lock", 10.0f);
            skill_set_power_lock(tp, 10000);
            skill_add_mana(tp, -0.09f);
            skill_apply_buff_dur(tp, "cheetor_sp3_power_burn", 0.5f);
            skill_log("CHEETOR_SP3: P%d opp_mana_ratio=%.2f -> +%.0f%% dmg, 10s Power Lock & -3%% power", ap, opp_ratio, bonus_mult * 100.0f);
        }
    }
}

static int cheetor_on_evade_check(SkillEvadeContext* ctx, int* out_evade) {
    if (!ctx || !out_evade) return 0;
    if (!cheetor_is_self(ctx->bot_id)) return 0;
    int p = ctx->player_index;

    // 1. 重击过程中未触发穿透时：100% 触发规避远程
    if (ctx->is_ranged && (s_is_heavy_active[p] || skill_is_heavy_attacking(p)) && !s_heavy_ranged_pierced[p]) {
        *out_evade = 1;
        skill_log("CHEETOR_HEAVY_EVADE: P%d evaded ranged attack during heavy!", p);
        return 1;
    }

    // 2. 野生突击状态中：25% 概率规避近战攻击 (双支截断，未掷中显式返回 0)
    if (!ctx->is_ranged && skill_has_buff(p, "cheetor_signature_feral_strike")) {
        if (skill_random_float() < 0.25f) {
            *out_evade = 1;
            skill_log("CHEETOR_FERAL_MELEE_EVADE: P%d evaded melee attack!", p);
        } else {
            *out_evade = 0;
        }
        return 1;
    }
    return 0;
}

static void cheetor_on_evade_triggered(int evader_player_index, int is_ranged) {
    (void)is_ranged;
    if (evader_player_index < 0 || evader_player_index >= 2) return;
    if (!cheetor_is_self(skill_get_bot_id(evader_player_index))) return;
    skill_apply_buff_dur(evader_player_index, "gp_evade_callout", 1.0f);
    skill_log("CHEETOR_EVADE_CALLOUT: P%d triggered green evade callout", evader_player_index);
}

static int cheetor_on_buff_gated(SkillBuffGateContext* ctx) {
    if (!ctx || !ctx->modifier_id || !ctx->modifier_id[0]) return 0;

    // 1. 能量守护：黄豹免疫能量流失与能量燃烧
    if (cheetor_is_self(ctx->target_bot_id)) {
        if (strstr(ctx->modifier_id, "leak") != NULL ||
            strstr(ctx->modifier_id, "drain") != NULL ||
            strstr(ctx->modifier_id, "power_burn") != NULL) {
            ctx->allow_application = false;
            skill_log("CHEETOR_IMMUNITY: Blocked '%s' on Cheetor P%d", ctx->modifier_id, ctx->target_player_index);
            return 1;
        }
    }

    // 2. 野生突击期间：对手无法触发任何技能（拦截对手侧技能增益与减益，豁免引擎底层 gp_*/gb_*/sp_*）
    if (strncmp(ctx->modifier_id, "gp_", 3) == 0 ||
        strncmp(ctx->modifier_id, "gb_", 3) == 0 ||
        strncmp(ctx->modifier_id, "sp_callout_", 11) == 0 ||
        strncmp(ctx->modifier_id, "sp_ui_", 6) == 0) {
        return 0;
    }
    int opp = 1 - ctx->target_player_index;
    if (opp >= 0 && opp < 2 && cheetor_is_self(skill_get_bot_id(opp)) &&
        skill_has_buff(opp, "cheetor_signature_feral_strike") &&
        strstr(ctx->modifier_id, "cheetor_") == NULL) {
        ctx->allow_application = false;
        skill_log("CHEETOR_FERAL: Suppressed opponent buff '%s'", ctx->modifier_id);
        return 1;
    }
    return 0;
}

static void cheetor_on_simulation_tick(uint64_t now_ms) {
    for (int p = 0; p < 2; p++) {
        if (s_is_heavy_active[p]) {
            if (!skill_is_heavy_attacking(p) || now_ms >= s_heavy_end_ms[p]) {
                s_is_heavy_active[p] = 0;
                s_heavy_end_ms[p] = 0;
            }
        }

        if (cheetor_is_self(skill_get_bot_id(p))) {
            int opp = 1 - p;
            // 若对手流血解除，同步移除 SP1 阻止修复
            if (skill_has_buff(opp, "cheetor_sp1_heal_block") && !skill_has_buff(opp, "bleed")) {
                skill_consume_buff(opp, "cheetor_sp1_heal_block", 99);
            }

            float cur_mana = skill_get_mana(p);
            int cur_bars = (int)cur_mana;
            int last_bars = (int)s_last_recorded_mana[p];
            if (cur_bars > last_bars && cur_bars >= 1) {
                skill_apply_buff_dur(p, "cheetor_signature_feral_strike", 4.0f);
                skill_apply_buff_dur(opp, "cheetor_feral_no_evade", 4.0f);
                skill_log("CHEETOR_FERAL_STRIKE: P%d filled bar (%d -> %d) -> Feral Strike 4.0s", p, last_bars, cur_bars);
            }
            s_last_recorded_mana[p] = cur_mana;
        }
    }
}

static void cheetor_on_fight_reset(int player_index) {
    if (player_index >= 0 && player_index < 2) {
        s_is_heavy_active[player_index] = 0;
        s_heavy_end_ms[player_index] = 0;
        s_last_recorded_mana[player_index] = 0.0f;
        s_heavy_ranged_pierced[player_index] = 0;
    }
}

BotSkillModule g_module_cheetor = {
    .bot_prefix           = "cheetor",
    .display_name_zh      = "黄豹",
    .on_hit_connected     = cheetor_on_hit_connected,
    .on_attack_start      = cheetor_on_attack_start,
    .on_buff_gated        = cheetor_on_buff_gated,
    .on_crit_chance_mod   = cheetor_on_crit_chance_mod,
    .on_anti_evade_check  = cheetor_on_anti_evade_check,
    .on_ranged_pierce_check = cheetor_on_ranged_pierce_check,
    .on_evade_check       = cheetor_on_evade_check,
    .on_evade_triggered   = cheetor_on_evade_triggered,
    .on_simulation_tick   = cheetor_on_simulation_tick,
    .on_fight_reset       = cheetor_on_fight_reset,
};

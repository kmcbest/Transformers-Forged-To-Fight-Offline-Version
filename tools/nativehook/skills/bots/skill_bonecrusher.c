#include "../skill_types.h"
#include "../skill_env.h"
#include <string.h>

// ===========================================================================
// 碎骨魔 (Bonecrusher ROTF) 技能模块
// Bot ID: bonecrusher_cin_rotf
// 阵营: 霸天虎 (Decepticon) | 职业: 战士系 (Warrior)
// ===========================================================================
// 1. 被动 受暴击反伤流血: 受到近战暴击时 90% 概率施加 7s 89.6% ATK 流血 (可叠加)
// 2. 被动 重击流血: 重击命中时 70% 概率施加 5.6s 45% ATK 流血
// 3. 觉醒 纯粹的仇恨: 对手每层流血赋予碎骨魔 +16% 攻击/+30% 功率，对手 -16% 攻击/-30% 功率 (同流血倒计时)
// 4. 被动 规避克制 (E92A): 每层流血降低对手 25% 规避概率 (同流血倒计时)
// 5. 被动 暴击几率 (E40D): 对手发动特殊技时，获 1 层 8s +22% 重击及特殊技暴击率
// 6. SP1/SP2/SP3: 90%(2s 115%) / 71%(7s 72%) / 45%(18s 198%) 流血
// ===========================================================================

static int bonecrusher_is_self(const char* bid) {
    return (bid != NULL && strstr(bid, "bonecrusher") != NULL);
}

static void bonecrusher_inflict_bleed_stack(int ap, int tp, const char* mod_id, float dur_s) {
    skill_apply_buff_dur(tp, mod_id, dur_s);
    // 同步施加纯粹仇恨 (自身 2 增益 + 对手 2 减益) 与规避克制 (E92A)，倒计时严格同该层流血
    skill_apply_buff_dur(ap, "bonecrusher_hate_atk_buff", dur_s);
    skill_apply_buff_dur(ap, "bonecrusher_hate_pwr_buff", dur_s);
    skill_apply_buff_dur(tp, "bonecrusher_hate_atk_debuff", dur_s);
    skill_apply_buff_dur(tp, "bonecrusher_hate_pwr_debuff", dur_s);
    skill_apply_buff_dur(tp, "bonecrusher_anti_evade", dur_s);
}

static void bonecrusher_trim_excess(int owner_p, int opp_p, const char* mod_id, int target_max) {
    int cur = skill_count_buffs(owner_p, mod_id);
    if (cur > target_max) {
        skill_consume_buff(owner_p, mod_id, cur - target_max);
    }
    (void)opp_p;
}

static void bonecrusher_on_simulation_tick(uint64_t now_ms) {
    (void)now_ms;
    for (int p = 0; p < 2; p++) {
        if (!bonecrusher_is_self(skill_get_bot_id(p))) continue;
        int opp = 1 - p;
        // 若敌方流血被提前净化/缩短而消失，同步裁去多余仇恨与规避克制层数
        int bleeds = skill_count_buffs(opp, "bleed");
        bonecrusher_trim_excess(p, opp, "bonecrusher_hate_atk_buff", bleeds);
        bonecrusher_trim_excess(p, opp, "bonecrusher_hate_pwr_buff", bleeds);
        bonecrusher_trim_excess(opp, p, "bonecrusher_hate_atk_debuff", bleeds);
        bonecrusher_trim_excess(opp, p, "bonecrusher_hate_pwr_debuff", bleeds);
        bonecrusher_trim_excess(opp, p, "bonecrusher_anti_evade", bleeds);
    }
}

static void bonecrusher_on_opponent_special_state(int opp_index, int sp_level, int entered) {
    if (opp_index < 0 || opp_index >= 2 || !entered) return;
    (void)sp_level;
    int bc_p = 1 - opp_index;
    if (!bonecrusher_is_self(skill_get_bot_id(bc_p))) return;

    skill_apply_buff_dur(bc_p, "bonecrusher_sp_crit_buff", 8.0f);
    skill_overlay("[%s] 仇恨蓄势！重击与特技暴击率 +22%% (8秒)！",
                  bc_p == 0 ? "碎骨魔" : "敌方碎骨魔");
    skill_log("BONECRUSHER_SP_CRIT: Opponent P%d cast SP -> P%d gained +22%% heavy/SP crit buff (8s)",
              opp_index, bc_p);
}

static int bonecrusher_on_crit_chance_mod(int player_index, int atk_level, float* out_bonus) {
    if (player_index < 0 || player_index >= 2 || !out_bonus) return 0;
    if (!bonecrusher_is_self(skill_get_bot_id(player_index))) return 0;

    int is_heavy_or_sp = (atk_level == 4 || atk_level == 16 || atk_level == 32 || atk_level == 64 ||
                          atk_level >= 0x100 ||
                          skill_is_heavy_attacking(player_index) ||
                          skill_is_special_attacking(player_index));
    if (!is_heavy_or_sp) return 0;

    int stacks = skill_count_buffs(player_index, "bonecrusher_sp_crit_buff");
    if (stacks > 0) {
        *out_bonus += 0.22f * (float)stacks;
        return 1;
    }
    return 0;
}

static int bonecrusher_on_anti_evade_check(int attacker_player_index, const SkillEvadeContext* ctx) {
    if (attacker_player_index < 0 || attacker_player_index >= 2 || !ctx) return 0;
    if (!bonecrusher_is_self(skill_get_bot_id(attacker_player_index))) return 0;

    int tp = ctx->player_index;
    int ae_stacks = skill_count_buffs(tp, "bonecrusher_anti_evade");
    if (ae_stacks <= 0) ae_stacks = skill_count_buffs(tp, "bleed");
    if (ae_stacks <= 0) return 0;

    float red = 0.25f * (float)ae_stacks;
    if (red >= 1.0f || skill_random_float() < red) {
        skill_log("BONECRUSHER_ANTI_EVADE: P%d reduced P%d evade by %.0f%% -> suppressed evade",
                  attacker_player_index, tp, red * 100.0f);
        return 1;
    }
    return 0;
}

static void bonecrusher_on_hit_connected(SkillHitContext* ctx) {
    if (!ctx) return;

    // 1. 碎骨魔作为受击方：受到近战暴击时 90% 概率反噬对手 7s 89.6% ATK 流血
    if (bonecrusher_is_self(ctx->target_bot_id)) {
        int ap = ctx->attacker_player_index;
        int tp = ctx->target_player_index;
        if (!ctx->is_blocked && ctx->is_crit && ctx->is_melee) {
            float roll = skill_random_float();
            if (roll < 0.90f) {
                bonecrusher_inflict_bleed_stack(tp, ap, "bonecrusher_struck_crit_bleed", 7.0f);
                skill_log("ROLL_DICE_PASS: [碎骨魔] 被动流血 PASS! (mod=bonecrusher_struck_crit_bleed, opp=P%d)", ap);
                skill_overlay("[%s] 受暴击反噬流血！(90%%)", tp == 0 ? "碎骨魔" : "敌方碎骨魔");
            } else {
                skill_log("ROLL_DICE_FAIL: [碎骨魔] 被动流血 FAIL (Roll: %.1f%% >= 90.0%%)", roll * 100.0f);
            }
        }
    }

    // 2. 碎骨魔作为攻击方：重击与特技命中触发流血 (仅真实非格挡/非落空/非无敌命中，同步纯粹仇恨与规避克制)
    uint32_t non_connect_mask = HIT_FLAG_MISSED | HIT_FLAG_BLOCKED | HIT_FLAG_EVADED | HIT_FLAG_AVOIDED | HIT_FLAG_INVULNERABLE | 2048u | 4096u;
    if (bonecrusher_is_self(ctx->attacker_bot_id) && !ctx->is_blocked && (ctx->hit_flags & non_connect_mask) == 0) {
        int ap = ctx->attacker_player_index;
        int tp = ctx->target_player_index;

        if (ctx->is_heavy) {
            float roll = skill_random_float();
            if (roll < 0.70f) {
                bonecrusher_inflict_bleed_stack(ap, tp, "bonecrusher_heavy_bleed", 5.6f);
                skill_log("ROLL_DICE_PASS: [碎骨魔] 重击流血 PASS! (mod=bonecrusher_heavy_bleed)");
                skill_overlay("[%s] 重击触发流血！(70%%)", ap == 0 ? "碎骨魔" : "敌方碎骨魔");
            } else {
                skill_log("ROLL_DICE_FAIL: [碎骨魔] 重击流血 FAIL (Roll: %.1f%% >= 70.0%%)", roll * 100.0f);
            }
        } else if (ctx->special_index == 1) {
            float roll = skill_random_float();
            if (roll < 0.90f) {
                bonecrusher_inflict_bleed_stack(ap, tp, "bonecrusher_sp1_bleed", 2.0f);
                skill_log("ROLL_DICE_PASS: [碎骨魔] SP1 流血 PASS! (mod=bonecrusher_sp1_bleed)");
                skill_overlay("[%s] SP1 触发蝎尾流血！(90%%)", ap == 0 ? "碎骨魔" : "敌方碎骨魔");
            } else {
                skill_log("ROLL_DICE_FAIL: [碎骨魔] SP1 流血 FAIL (Roll: %.1f%% >= 90.0%%)", roll * 100.0f);
            }
        } else if (ctx->special_index == 2) {
            float roll = skill_random_float();
            if (roll < 0.71f) {
                bonecrusher_inflict_bleed_stack(ap, tp, "bonecrusher_sp2_bleed", 7.0f);
                skill_log("ROLL_DICE_PASS: [碎骨魔] SP2 流血 PASS! (mod=bonecrusher_sp2_bleed)");
                skill_overlay("[%s] SP2 触发强效流血！(71%%)", ap == 0 ? "碎骨魔" : "敌方碎骨魔");
            } else {
                skill_log("ROLL_DICE_FAIL: [碎骨魔] SP2 流血 FAIL (Roll: %.1f%% >= 71.0%%)", roll * 100.0f);
            }
        } else if (ctx->special_index == 3) {
            float roll = skill_random_float();
            if (roll < 0.45f) {
                bonecrusher_inflict_bleed_stack(ap, tp, "bonecrusher_sp3_bleed", 18.0f);
                skill_log("ROLL_DICE_PASS: [碎骨魔] SP3 仇恨风暴流血 PASS! (mod=bonecrusher_sp3_bleed)");
                skill_overlay("[%s] SP3 仇恨风暴流血！(45%%)", ap == 0 ? "碎骨魔" : "敌方碎骨魔");
            } else {
                skill_log("ROLL_DICE_FAIL: [碎骨魔] SP3 流血 FAIL (Roll: %.1f%% >= 45.0%%)", roll * 100.0f);
            }
        }
    }
}

static void bonecrusher_on_fight_reset(int player_index) {
    (void)player_index;
}

BotSkillModule g_module_bonecrusher = {
    .bot_prefix                = "bonecrusher",
    .display_name_zh           = "碎骨魔",
    .on_hit_connected          = bonecrusher_on_hit_connected,
    .on_fight_reset            = bonecrusher_on_fight_reset,
    .on_simulation_tick        = bonecrusher_on_simulation_tick,
    .on_opponent_special_state = bonecrusher_on_opponent_special_state,
    .on_crit_chance_mod        = bonecrusher_on_crit_chance_mod,
    .on_anti_evade_check       = bonecrusher_on_anti_evade_check,
};

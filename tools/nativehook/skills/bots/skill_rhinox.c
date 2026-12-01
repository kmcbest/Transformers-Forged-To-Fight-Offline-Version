#include "../skill_types.h"
#include "../skill_env.h"
#include <string.h>

// ===========================================================================
// 犀牛 (Rhinox) 技能模块
// Bot ID: rhinox_gs_voyager2014 | 职业: 科技系 (Tech)
// ===========================================================================
// 1. [被动 - 护盾 + 觉醒超频]
//    - 开局获得 6 个护盾增益；起效状态下燃烧与震击伤害强度 -35%
//    - 觉醒超频：单次攻击伤害上限限制为对手攻击力的 60% (未觉醒为 80%)
//    - 若未格挡受击的原始单次伤害 > 对手攻击力 60%，触发超频反制：对攻击者施加 4 秒 160% ATK 震击
//    - 被近战攻击命中或防御近战攻击消耗 1 层护盾；6 层全耗尽后进入 8 秒充能，结束后重新获得 6 层
// 2. [被动 - 流血近战增伤]
//    - 基本近战攻击对处于流血状态的敌人额外造成 +20% 伤害
// 3. [被动 - 重击能量锁定]
//    - 重击命中时施加 4 秒能量锁定，并立即扣除对手最大能量值的 12% (0.36 格)
//    - 触发一次后，16 秒内再次触发概率降为 30%，16 秒后恢复 100%
// 4. [SP1 - 驱散转流血]
//    - SP1 成功驱散增益时，每驱散 1 个施加 1 层 14 秒 120% ATK 流血
// 5. [SP3 - 末日之机关枪]
//    - 对方 HP > 90% 伤害 +55%；> 75% 伤害 +25%；> 50% 伤害 +10%
//    - 30% 概率触发 12 秒 45% ATK 流血
// ===========================================================================

static int      s_shields[2]            = {0, 0};
static int      s_shields_inited[2]     = {0, 0};
static int      s_recharging[2]         = {0, 0};
static uint64_t s_recharge_end_ms[2]    = {0, 0};
static uint64_t s_last_power_lock_ms[2] = {0, 0};
static uint64_t s_last_dot_scale_ms[2]  = {0, 0};
static int      s_sp1_bleeds_applied[2] = {0, 0};
static int      s_sp1_dispel_mask[2]    = {0, 0};

static void rhinox_grant_full_shields(int p) {
    s_shields[p] = 6;
    s_recharging[p] = 0;
    s_recharge_end_ms[p] = 0;
    skill_consume_buff(p, "rhinox_shield_recharge", 99);
    skill_consume_buff(p, "rhinox_shield_buff", 99);
    for (int i = 0; i < 6; i++) {
        skill_apply_buff(p, "rhinox_shield_buff");
    }
    skill_overlay("[%s] 护盾就绪！(6/6层)", p == 0 ? "犀牛" : "敌方犀牛");
    skill_log("RHINOX_SHIELD_READY: P%d granted 6 shields", p);
}

static void rhinox_on_fight_reset(int player_index) {
    if (player_index < 0 || player_index >= 2) return;
    s_shields[player_index]            = 0;
    s_shields_inited[player_index]     = 0;
    s_recharging[player_index]         = 0;
    s_recharge_end_ms[player_index]    = 0;
    s_last_power_lock_ms[player_index] = 0;
    s_last_dot_scale_ms[player_index]  = 0;
    s_sp1_bleeds_applied[player_index] = 0;
    s_sp1_dispel_mask[player_index]    = 0;
    skill_consume_buff(player_index, "rhinox_shield_buff", 99);
    skill_consume_buff(player_index, "rhinox_shield_recharge", 99);
}

static void rhinox_on_simulation_tick(uint64_t now_ms) {
    for (int p = 0; p < 2; p++) {
        const char* bid = skill_get_bot_id(p);
        if (!bid || strstr(bid, "rhinox") == NULL) continue;

        if (!s_shields_inited[p]) {
            s_shields_inited[p] = 1;
            rhinox_grant_full_shields(p);
        }

        if (s_recharging[p] && now_ms >= s_recharge_end_ms[p]) {
            rhinox_grant_full_shields(p);
        }
    }
}

static void rhinox_on_special_state(int player_index, int sp_level, int entered) {
    if (player_index < 0 || player_index >= 2) return;
    const char* bid = skill_get_bot_id(player_index);
    if (!bid || strstr(bid, "rhinox") == NULL) return;

    if (entered && sp_level == 1) {
        s_sp1_bleeds_applied[player_index] = 0;
        s_sp1_dispel_mask[player_index]    = 0;
    }
}

static void rhinox_on_hit_connected(SkillHitContext* ctx) {
    if (!ctx) return;
    uint64_t now_ms = skill_now_ms();

    // 1. 犀牛作为攻击方
    if (ctx->attacker_bot_id && strstr(ctx->attacker_bot_id, "rhinox") != NULL) {
        int ap = ctx->attacker_player_index;
        int tp = ctx->target_player_index;

        // a) 基本近战攻击对流血目标 +20% 伤害
        if (!ctx->is_ranged && ctx->special_index == 0 && skill_has_buff(tp, "bleed")) {
            float old_dmg = ctx->modified_damage;
            ctx->modified_damage *= 1.20f;
            skill_log("RHINOX_BLEED_BOOST: P%d melee vs bleeding P%d: %.1f -> %.1f",
                      ap, tp, old_dmg, ctx->modified_damage);
        }

        // b) 重击命中：4秒能量锁定 + 扣除12%最大能量 (16秒内再次触发降频为30%)
        if (ctx->is_heavy && !ctx->is_blocked) {
            float lock_chance = (s_last_power_lock_ms[ap] == 0 ||
                                 now_ms >= s_last_power_lock_ms[ap] + 16000) ? 1.0f : 0.30f;
            if (skill_random_float() < lock_chance) {
                s_last_power_lock_ms[ap] = now_ms;
                skill_apply_buff_dur(tp, "rhinox_heavy_power_lock", 4.0f);
                skill_add_mana(tp, -0.36f); // 12% max mana
                skill_overlay("[%s] 重击能量锁定4秒并扣除12%%能量！", ap == 0 ? "犀牛" : "敌方犀牛");
                skill_log("RHINOX_POWER_LOCK: P%d locked P%d 4.0s & drained 0.36 mana (chance=%.0f%%)",
                          ap, tp, lock_chance * 100.0f);
            }
        }

        // b2) SP1 命中驱散目标武器系统增益（近战/远程/特殊伤害各最多 1 层），每驱散 1 个施加 1 层 14s 120% ATK 流血
        if (ctx->special_index == 1 && !ctx->is_blocked) {
            int added_this_hit = 0;
            if (!(s_sp1_dispel_mask[ap] & 1)) {
                char removed_id[64] = {0};
                if (skill_dispel_random_buff_by_category(tp, 1, 0, removed_id, sizeof(removed_id))) {
                    s_sp1_dispel_mask[ap] |= 1;
                    added_this_hit++;
                }
            }
            if (!(s_sp1_dispel_mask[ap] & 2)) {
                const char* ranged_pats[] = {"ranged_dmg", "ranged_boost", "ranged_buff", "ranged_damage"};
                for (int i = 0; i < 4; i++) {
                    if (skill_has_buff(tp, ranged_pats[i])) {
                        skill_consume_buff(tp, ranged_pats[i], 1);
                        s_sp1_dispel_mask[ap] |= 2;
                        added_this_hit++;
                        break;
                    }
                }
            }
            if (!(s_sp1_dispel_mask[ap] & 4)) {
                const char* sp_pats[] = {"special_dmg", "special_damage", "sp_dmg", "special_boost"};
                for (int i = 0; i < 4; i++) {
                    if (skill_has_buff(tp, sp_pats[i])) {
                        skill_consume_buff(tp, sp_pats[i], 1);
                        s_sp1_dispel_mask[ap] |= 4;
                        added_this_hit++;
                        break;
                    }
                }
            }
            for (int k = 0; k < added_this_hit; k++) {
                s_sp1_bleeds_applied[ap]++;
                skill_apply_buff_dur(tp, "rhinox_sp1_nullify_bleed", 14.0f);
                skill_log("RHINOX_NULLIFY_BLEED: P%d dispelled buff -> applied stack %d on P%d",
                          ap, s_sp1_bleeds_applied[ap], tp);
            }
        }

        // c) SP3 高血量增伤 (>90%: +55%, >75%: +25%, >50%: +10%) + 最后一击 30% 流血
        if (ctx->special_index == 3 && !ctx->is_blocked) {
            float hp_ratio = skill_get_hp_ratio(tp);
            if (hp_ratio > 0.90f) {
                ctx->modified_damage *= 1.55f;
            } else if (hp_ratio > 0.75f) {
                ctx->modified_damage *= 1.25f;
            } else if (hp_ratio > 0.50f) {
                ctx->modified_damage *= 1.10f;
            }

            if (ctx->is_last_hit && skill_random_float() < 0.30f) {
                skill_apply_buff_dur(tp, "rhinox_sp3_bleed", 12.0f);
                skill_overlay("[%s] SP3 末日机枪流血！(30%%触发, 12s)", ap == 0 ? "犀牛" : "敌方犀牛");
                skill_log("RHINOX_SP3_BLEED: applied rhinox_sp3_bleed to P%d", tp);
            }
        }
    }

    // 2. 犀牛作为受击/防御方：被动护盾上限 + 觉醒超频震击 + 近战消耗护盾
    if (ctx->target_bot_id && strstr(ctx->target_bot_id, "rhinox") != NULL) {
        int tp = ctx->target_player_index;
        int ap = ctx->attacker_player_index;

        if (!s_shields_inited[tp]) {
            s_shields_inited[tp] = 1;
            rhinox_grant_full_shields(tp);
        }

        if (s_shields[tp] > 0) {
            float opp_atk = skill_get_attack(ap);
            if (opp_atk > 0.0f) {
                float cap = opp_atk * 0.60f; // 觉醒超频上限：对手攻击力 60%
                if (!ctx->is_blocked && ctx->modified_damage > cap) {
                    skill_apply_buff_dur(ap, "rhinox_overclock_shock", 4.0f);
                    skill_overlay("[%s] 超频反制！受创超60%%施加4秒震击！", tp == 0 ? "犀牛" : "敌方犀牛");
                    skill_log("RHINOX_OVERCLOCK: P%d hit (%.1f > %.1f cap), shocked P%d",
                              tp, ctx->modified_damage, cap, ap);
                }
                if (ctx->modified_damage > cap) {
                    ctx->modified_damage = cap;
                }
            }

            // 被近战攻击命中或防御近战攻击消耗 1 个护盾
            if (!ctx->is_ranged) {
                s_shields[tp]--;
                skill_consume_buff(tp, "rhinox_shield_buff", 1);
                skill_log("RHINOX_SHIELD_CONSUME: P%d melee hit/block, remaining=%d", tp, s_shields[tp]);
                if (s_shields[tp] <= 0) {
                    s_shields[tp] = 0;
                    s_recharging[tp] = 1;
                    s_recharge_end_ms[tp] = now_ms + 8000;
                    skill_apply_buff_dur(tp, "rhinox_shield_recharge", 8.0f);
                    skill_overlay("[%s] 护盾耗尽！进入8秒充能...", tp == 0 ? "犀牛" : "敌方犀牛");
                    skill_log("RHINOX_SHIELD_RECHARGE: P%d shields depleted -> 8s recharge", tp);
                }
            }
        }
    }
}

static void rhinox_on_buff_applied(SkillBuffAppliedContext* ctx) {
    if (!ctx || !ctx->target_bot_id || strstr(ctx->target_bot_id, "rhinox") == NULL) return;
    int tp = ctx->target_player_index;
    if (tp < 0 || tp >= 2 || s_shields[tp] <= 0) return;

    // 护盾起效状态下，燃烧与震击 DOT 伤害强度减少 35%
    int is_burn_or_shock = 0;
    if (ctx->modifier_id && (strstr(ctx->modifier_id, "burn") != NULL || strstr(ctx->modifier_id, "shock") != NULL)) {
        is_burn_or_shock = 1;
    }

    if (is_burn_or_shock) {
        uint64_t now_ms = skill_now_ms();
        if (now_ms >= s_last_dot_scale_ms[tp] + 150) {
            s_last_dot_scale_ms[tp] = now_ms;
            skill_modify_active_dots(tp, 0.65f, 1.0f);
            skill_log("RHINOX_SHIELD_DOT_RESIST: P%d reduced Burn/Shock DOT potency by 35%%", tp);
        }
    }
}

BotSkillModule g_module_rhinox = {
    .bot_prefix         = "rhinox",
    .display_name_zh    = "犀牛",
    .on_hit_connected   = rhinox_on_hit_connected,
    .on_buff_applied    = rhinox_on_buff_applied,
    .on_fight_reset     = rhinox_on_fight_reset,
    .on_simulation_tick = rhinox_on_simulation_tick,
    .on_special_state   = rhinox_on_special_state,
};

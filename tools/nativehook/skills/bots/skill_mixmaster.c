#include "../skill_types.h"
#include "../skill_env.h"
#include <string.h>

// ===========================================================================
// 搅拌者 (Mixmaster ROTF) 技能模块
// Bot ID: mixmaster_cin_rotf | 职业: 破坏系 (Demolition)
// ===========================================================================
// 1. [觉醒技 - 震荡格挡 (Concussive Block)]
//    - 根据当前损血比例，最多减少 40% 格挡物理攻击伤害: dr = (1 - hp_ratio) * 0.40
//    - 适时格挡 (<= 380ms) 招架对手基本近战攻击：不眩晕，造成 40% ATK 反击伤害，并获 1 层特殊伤害或暴击伤害增益
// 2. [被动 - 远程酸液]：仅普通远程第 1 击与第 2 击 30% 概率施加 9s 45% ATK 酸液
// 3. [被动 - 5 秒蓄能循环]
//    - 先每 5 秒获 1 层特殊伤害 (+27%/层，上限 6 层，灰色 5s 倒计时 -> 橙色无倒计时)
//    - 满 6 层特殊伤害后，每 5 秒获 1 层暴击伤害 (+18.9%/层，上限 6 层)
//    - 任何特殊技最后一击命中后消耗全部特殊伤害和暴击伤害增益
// 4. [被动 - 破防暴击]：对手有伤害减益时，所有攻击暴击几率 +50%
// 5. [SP1/SP2/SP3]：仅最后一击命中按概率施加 酸液 / 燃烧
// ===========================================================================

static int      s_sp_dmg_stacks[2]    = {0, 0};
static int      s_crit_dmg_stacks[2]  = {0, 0};
static uint64_t s_next_charge_ms[2]   = {0, 0};
static int      s_cd_shown[2]         = {0, 0};

static int target_has_any_debuff(int tp) {
    return skill_has_buff(tp, "acid") || skill_has_buff(tp, "burn") ||
           skill_has_buff(tp, "bleed") || skill_has_buff(tp, "shock") ||
           skill_has_buff(tp, "armor_break") || skill_has_buff(tp, "stun");
}

static void mixmaster_grant_next_charge(int p, const char* reason) {
    if (s_sp_dmg_stacks[p] < 6) {
        s_sp_dmg_stacks[p]++;
        skill_apply_buff_dur(p, "mixmaster_special_dmg_buff", -1.0f);
        skill_overlay("[%s] 获得特殊伤害增益 (%d/6层 +27%%)", p == 0 ? "搅拌者" : "敌方搅拌者", s_sp_dmg_stacks[p]);
        skill_log("MIXMASTER_CHARGE: P%d +1 special_dmg (%d/6) (%s)", p, s_sp_dmg_stacks[p], reason);
    } else if (s_crit_dmg_stacks[p] < 6) {
        s_crit_dmg_stacks[p]++;
        skill_apply_buff_dur(p, "mixmaster_crit_dmg_buff", -1.0f);
        skill_overlay("[%s] 获得暴击伤害增益 (%d/6层 +18.9%%)", p == 0 ? "搅拌者" : "敌方搅拌者", s_crit_dmg_stacks[p]);
        skill_log("MIXMASTER_CHARGE: P%d +1 crit_dmg (%d/6) (%s)", p, s_crit_dmg_stacks[p], reason);
    }
}

static void mixmaster_consume_all_charges(int p, uint64_t now_ms) {
    if (s_sp_dmg_stacks[p] > 0 || s_crit_dmg_stacks[p] > 0) {
        skill_log("MIXMASTER_CONSUME: P%d consumed %d special_dmg + %d crit_dmg",
                  p, s_sp_dmg_stacks[p], s_crit_dmg_stacks[p]);
        s_sp_dmg_stacks[p] = 0;
        s_crit_dmg_stacks[p] = 0;
        skill_consume_buff(p, "mixmaster_special_dmg_buff", 99);
        skill_consume_buff(p, "mixmaster_crit_dmg_buff", 99);
        s_next_charge_ms[p] = now_ms + 5000;
        s_cd_shown[p] = 1;
        skill_apply_buff_dur(p, "mixmaster_charge_cd", 5.0f);
    }
}

static void mixmaster_on_fight_reset(int player_index) {
    if (player_index >= 0 && player_index < 2) {
        s_sp_dmg_stacks[player_index]   = 0;
        s_crit_dmg_stacks[player_index] = 0;
        s_next_charge_ms[player_index]  = 0;
        s_cd_shown[player_index]        = 0;
        skill_consume_buff(player_index, "mixmaster_special_dmg_buff", 99);
        skill_consume_buff(player_index, "mixmaster_crit_dmg_buff", 99);
        skill_consume_buff(player_index, "mixmaster_charge_cd", 99);
    }
}

static void mixmaster_on_simulation_tick(uint64_t now_ms) {
    for (int p = 0; p < 2; p++) {
        const char* bid = skill_get_bot_id(p);
        if (!bid || strstr(bid, "mixmaster") == NULL) continue;

        if (s_next_charge_ms[p] == 0) {
            s_next_charge_ms[p] = now_ms + 5000;
            s_cd_shown[p] = 1;
            skill_apply_buff_dur(p, "mixmaster_charge_cd", 5.0f);
            continue;
        }

        int need_more = (s_sp_dmg_stacks[p] < 6 || s_crit_dmg_stacks[p] < 6);
        if (need_more && now_ms >= s_next_charge_ms[p]) {
            skill_consume_buff(p, "mixmaster_charge_cd", 99);
            mixmaster_grant_next_charge(p, "5s_timer");
            if (s_sp_dmg_stacks[p] < 6 || s_crit_dmg_stacks[p] < 6) {
                s_next_charge_ms[p] = now_ms + 5000;
                s_cd_shown[p] = 1;
                skill_apply_buff_dur(p, "mixmaster_charge_cd", 5.0f);
            } else {
                s_cd_shown[p] = 0;
            }
        }
    }
}

static int mixmaster_on_crit_chance_mod(int player_index, int atk_level, float* out_bonus) {
    (void)atk_level;
    if (player_index < 0 || player_index >= 2 || !out_bonus) return 0;
    const char* bid = skill_get_bot_id(player_index);
    if (!bid || strstr(bid, "mixmaster") == NULL) return 0;

    int opp = (player_index == 0) ? 1 : 0;
    if (target_has_any_debuff(opp)) {
        *out_bonus += 0.50f;
        return 1;
    }
    return 0;
}

static void mixmaster_on_hit_connected(SkillHitContext* ctx) {
    if (!ctx) return;
    uint64_t now_ms = skill_now_ms();

    // 1. 搅拌者作为攻击方
    if (ctx->attacker_bot_id && strstr(ctx->attacker_bot_id, "mixmaster") != NULL) {
        int ap = ctx->attacker_player_index;
        int tp = ctx->target_player_index;

        if (target_has_any_debuff(tp) && !skill_has_buff(ap, "mixmaster_debuff_crit_rate")) {
            skill_apply_buff_dur(ap, "mixmaster_debuff_crit_rate", 4.0f);
        }

        // 暴击伤害增益: +18.9% / 层
        if (ctx->is_crit && s_crit_dmg_stacks[ap] > 0) {
            ctx->modified_damage *= (1.0f + 0.189f * (float)s_crit_dmg_stacks[ap]);
        }

        // 特殊伤害增益: +27% / 层
        if (ctx->special_index >= 1 && s_sp_dmg_stacks[ap] > 0) {
            ctx->modified_damage *= (1.0f + 0.27f * (float)s_sp_dmg_stacks[ap]);
        }

        // 所有特殊技最后一击命中后消耗全部特殊伤害与暴击伤害增益
        if (ctx->special_index >= 1 && ctx->is_last_hit && !ctx->is_blocked) {
            mixmaster_consume_all_charges(ap, now_ms);
        }
    }

    // 2. 搅拌者作为防御方：觉醒技 震荡格挡
    if (ctx->target_bot_id && strstr(ctx->target_bot_id, "mixmaster") != NULL && ctx->is_blocked) {
        int tp = ctx->target_player_index;
        int ap = ctx->attacker_player_index;

        // a) 格挡物理攻击伤害减少：最多 40% * (1 - 当前生命比例)
        if (!ctx->is_ranged) {
            float hp_r = skill_get_hp_ratio(tp);
            if (hp_r < 0.0f) hp_r = 0.0f;
            if (hp_r > 1.0f) hp_r = 1.0f;
            float dr = (1.0f - hp_r) * 0.40f;
            if (dr > 0.0f) {
                ctx->modified_damage *= (1.0f - dr);
            }

            // b) 适时格挡 (<= 380ms) 招架基本近战攻击：不眩晕，反伤 40% ATK + 获 1 层蓄能增益
            if (ctx->special_index == 0) {
                uint64_t block_start = skill_get_block_enter_ms(tp);
                uint64_t held_ms = (block_start > 0 && now_ms >= block_start) ? (now_ms - block_start) : 999999;
                if (block_start > 0 && held_ms <= 380) {
                    float counter_dmg = skill_get_attack(tp) * 0.40f;
                    ctx->modified_damage = 0.0f;
                    skill_deal_damage(ap, counter_dmg);
                    mixmaster_grant_next_charge(tp, "concussive_parry");
                    skill_overlay("[%s] 震荡招架！反弹 %.0f 伤害并获蓄能！",
                                  tp == 0 ? "搅拌者" : "敌方搅拌者", counter_dmg);
                    skill_log("MIXMASTER_PARRY: P%d parried P%d basic melee (held=%llums) -> %.1f dmg + buff",
                              tp, ap, (unsigned long long)held_ms, counter_dmg);
                }
            }
        }
    }
}

static int mixmaster_on_test_roll(SkillTestRollContext* ctx, int* out_res) {
    if (!ctx || !ctx->modifier_id || !out_res) return 0;

    // 远程酸液仅第 1 击与第 2 击判定
    if (strstr(ctx->modifier_id, "mixmaster_ranged_acid") != NULL) {
        if (ctx->last_hit_index > 1) {
            *out_res = 0;
            return 1;
        }
    }

    if (strstr(ctx->modifier_id, "mixmaster_s2_burn") != NULL ||
        strstr(ctx->modifier_id, "mixmaster_s3_burn") != NULL ||
        strstr(ctx->modifier_id, "mixmaster_sp1_acid") != NULL ||
        strstr(ctx->modifier_id, "mixmaster_sp3_acid") != NULL) {
        if (!ctx->current_hit_is_last) {
            *out_res = 0;
            return 1;
        }
    }

    return 0;
}

BotSkillModule g_module_mixmaster = {
    .bot_prefix         = "mixmaster",
    .display_name_zh    = "搅拌者",
    .on_hit_connected   = mixmaster_on_hit_connected,
    .on_test_roll       = mixmaster_on_test_roll,
    .on_crit_chance_mod = mixmaster_on_crit_chance_mod,
    .on_simulation_tick = mixmaster_on_simulation_tick,
    .on_fight_reset     = mixmaster_on_fight_reset,
};

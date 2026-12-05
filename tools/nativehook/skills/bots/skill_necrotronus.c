#include "../skill_types.h"
#include "../skill_env.h"
#include <string.h>
#include <stdlib.h>

// ===========================================================================
// 亡灵天尊 (Necrotronus) 技能模块
// Bot ID: necrotronus_gs_kabam
// 阵营: 霸天虎 (Decepticon) | 职业: 战士系 (Warrior)
// ===========================================================================
// 1. [被动 - 泰坦充能] (ID: 3209) 所有攻击命中时获得 1 层泰坦充能 (浅紫色E91A)，每层增加 1.5% 攻击力。
// 2. [被动 - 势不可挡] (ID: 3210) 达到 20 层时激活势不可挡模式 (红色E91A)，受近战伤害放大 30%。
// 3. [被动 - 全攻流血] (ID: 3207) 势不可挡激活时，所有攻击 100% 施加 6 秒流血 (25% ATK)，刷新不叠层。
// 4. [被动 - 能量压制] (ID: 3208) 对手能量高于自己时，对手能量功率降低 30% (红色E606)。
// 5. [被动 - 预判霸体] (ID: 3211) 对手放 SP 技时，30% 概率获得 0.95 秒不可阻挡 (黄色E915)。
// 6. [被动 - 重击暴击] (ID: 3212) 重击命中时每个泰坦充能增加 1% 暴击率。
// 7. [被动 - 规避克制] (ID: 3213) 近战攻击降低对手 20% 规避率 (无图标)。
// 8. [SP1 - 能量功率] (ID: 3214) 命中 60% 获 30% 功率 6 秒，消耗 10 层充能 (未命中不扣)。
// 9. [SP2 - 暴击几率] (ID: 3199) 命中 65% 获 20% 暴率 12 秒，消耗 15 层充能 (未命中不扣)。
// 10. [SP3 - 终极流血] (ID: 3200) 命中 85% 施加 40% ATK 流血 7 秒，消耗 20 层充能。
// 11. [觉醒 - 愤怒]   (ID: 3197) 泰坦充能上限提升至 40 层；势不可挡激活时暴伤增加 80.3% (E906)。
// ===========================================================================

static int s_sp_consumed_this_attack[2] = {0, 0};
static int s_necrotronus_charges[2]     = {0, 0};
static int s_power_debuff_active[2]     = {0, 0};
static int s_syncing_charges[2]         = {0, 0};

static int necrotronus_is_self(const char* bid) {
    return (bid != NULL && strstr(bid, "necrotronus") != NULL);
}

static void necrotronus_update_overwhelming_state(int ap) {
    if (ap < 0 || ap >= 2) return;
    int charges = s_necrotronus_charges[ap];
    int has_overwhelming = skill_has_buff(ap, "necrotronus_overwhelming_power");
    int has_outrage      = skill_has_buff(ap, "necrotronus_signature_outrage");

    if (charges >= 20) {
        if (!has_overwhelming) {
            skill_apply_buff_dur(ap, "necrotronus_overwhelming_power", -1.0f);
            skill_overlay("[%s] 势不可挡！进入势不可挡的力量模式！",
                          ap == 0 ? "亡灵天尊" : "敌方亡灵天尊");
            skill_log("NECROTRONUS_OVERWHELMING_ENTER: P%d reached %d charges, entered Overwhelming Power",
                      ap, charges);
        }
        if (!has_outrage) {
            skill_apply_buff_dur(ap, "necrotronus_signature_outrage", -1.0f);
            skill_log("NECROTRONUS_OUTRAGE: P%d Overwhelming active -> +80.3%% Crit Damage", ap);
        }
    } else {
        if (has_overwhelming) {
            skill_consume_buff(ap, "necrotronus_overwhelming_power", 99);
            skill_overlay("[%s] 势不可挡的力量模式已解除",
                          ap == 0 ? "亡灵天尊" : "敌方亡灵天尊");
            skill_log("NECROTRONUS_OVERWHELMING_EXIT: P%d charges dropped to %d, exited Overwhelming Power",
                      ap, charges);
        }
        if (has_outrage) {
            skill_consume_buff(ap, "necrotronus_signature_outrage", 99);
        }
    }
}

static void necrotronus_on_buff_applied(SkillBuffAppliedContext* ctx) {
    if (!ctx || !ctx->modifier_id) return;
    int tp = ctx->target_player_index;
    if (tp < 0 || tp >= 2 || !necrotronus_is_self(ctx->target_bot_id)) return;
    if (s_syncing_charges[tp]) return;

    if (strstr(ctx->modifier_id, "necrotronus_titan_charge") != NULL) {
        int real_c = skill_count_buffs(tp, "necrotronus_titan_charge");
        if (real_c > 40) real_c = 40;
        if (real_c > s_necrotronus_charges[tp]) {
            s_necrotronus_charges[tp] = real_c;
        }
        necrotronus_update_overwhelming_state(tp);
    }
}

static void necrotronus_on_special_state(int player_index, int sp_level, int entered) {
    if (player_index < 0 || player_index >= 2) return;
    (void)sp_level;
    if (!necrotronus_is_self(skill_get_bot_id(player_index))) return;
    if (entered) {
        s_sp_consumed_this_attack[player_index] = 0;
    }
}

static void necrotronus_on_attack_start(int player_index, int action_type) {
    if (player_index < 0 || player_index >= 2) return;
    int opp_index = 1 - player_index;

    s_sp_consumed_this_attack[player_index] = 0;

    int is_special = (action_type >= 0x200 && action_type <= 0x203) ||
                     action_type == 16 || action_type == 64 || action_type == 320;
    if (is_special) {
        const char* defender_bot = skill_get_bot_id(opp_index);
        if (necrotronus_is_self(defender_bot)) {
            float roll = skill_random_float();
            if (roll < 0.30f) {
                skill_set_unstoppable(opp_index, 950ULL);
                skill_apply_buff_dur(opp_index, "necrotronus_unstoppable", 0.95f);
                skill_overlay("[%s] 预判霸体！获得0.95秒不可阻挡！",
                              opp_index == 0 ? "亡灵天尊" : "敌方亡灵天尊");
                skill_log("NECROTRONUS_UNSTOPPABLE: Necrotronus P%d gained 0.95s unstoppable against P%d SP (roll=%.1f%%)",
                          opp_index, player_index, roll * 100.0f);
            } else {
                skill_log("NECROTRONUS_UNSTOPPABLE_FAIL: Opponent P%d SP, Necrotronus P%d roll=%.2f >= 0.30",
                          player_index, opp_index, roll);
            }
        }
    }
}

static int necrotronus_on_crit_chance_mod(int player_index, int atk_level, float* out_bonus) {
    if (player_index < 0 || player_index >= 2 || !out_bonus) return 0;
    if (!necrotronus_is_self(skill_get_bot_id(player_index))) return 0;

    if (atk_level == 4 || skill_is_heavy_attacking(player_index)) {
#ifdef __ANDROID__
        int ch = s_necrotronus_charges[player_index];
        if (ch > 0) {
            *out_bonus += 0.01f * (float)ch;
            return 1;
        }
#else
        (void)out_bonus; // Desktop Sim sim_bridge.c 已直接累加 necro_heavy_crit
#endif
    }
    return 0;
}

static int necrotronus_on_anti_evade_check(int attacker_player_index, const SkillEvadeContext* ctx) {
    if (attacker_player_index < 0 || attacker_player_index >= 2 || !ctx) return 0;
    if (!necrotronus_is_self(skill_get_bot_id(attacker_player_index))) return 0;

    // 近战攻击降低对手 20% 规避几率 (无图标)
    if (!ctx->is_ranged && skill_random_float() < 0.20f) {
        skill_log("NECROTRONUS_ANTI_EVADE: P%d melee suppressed P%d evade (20%% reduction)",
                  attacker_player_index, ctx->player_index);
        return 1;
    }
    return 0;
}

static void necrotronus_on_hit_connected(SkillHitContext* ctx) {
    if (!ctx) return;
    int ap = ctx->attacker_player_index;
    int tp = ctx->target_player_index;

    // 1. 亡灵天尊作为受击方：势不可挡模式下自身受到的近战伤害放大 30% (含 SP 近战段，排除远程)
    if (necrotronus_is_self(ctx->target_bot_id)) {
        if (!ctx->is_ranged && skill_has_buff(tp, "necrotronus_overwhelming_power")) {
            float old_dmg = ctx->modified_damage;
            ctx->modified_damage *= 1.30f;
            skill_log("NECROTRONUS_MELEE_VULN: P%d Overwhelming active -> melee dmg %.1f -> %.1f (+30%%)",
                      tp, old_dmg, ctx->modified_damage);
        }
    }

    // 2. 亡灵天尊作为攻击方
    if (necrotronus_is_self(ctx->attacker_bot_id)) {
        // 同步外部注入的充能数
        int real_c = skill_count_buffs(ap, "necrotronus_titan_charge");
        if (real_c > s_necrotronus_charges[ap]) s_necrotronus_charges[ap] = real_c;

        // 势不可挡模式下：未格挡命中 100% 施加 6 秒 25% ATK 流血 (不叠加，刷新倒计时)
        if (!ctx->is_blocked && skill_has_buff(ap, "necrotronus_overwhelming_power")) {
            if (skill_has_buff(tp, "necrotronus_overwhelming_bleed")) {
                skill_consume_buff(tp, "necrotronus_overwhelming_bleed", 1);
            }
            skill_apply_buff_dur(tp, "necrotronus_overwhelming_bleed", 6.0f);
            skill_overlay("[%s] 势不可挡！攻击刷新持续流血！", ap == 0 ? "亡灵天尊" : "敌方亡灵天尊");
            skill_log("NECROTRONUS_OVERWHELMING_BLEED: P%d applied/refreshed 6s bleed on P%d", ap, tp);
        }

        // SP 技能命中消耗充能（未命中不扣；每个 SP 仅消耗 1 次）
        if (ctx->special_index > 0 && !ctx->is_blocked && !s_sp_consumed_this_attack[ap]) {
            s_sp_consumed_this_attack[ap] = 1;

            if (ctx->special_index == 1) {
                int cost = 10;
                s_necrotronus_charges[ap] -= cost;
                if (s_necrotronus_charges[ap] < 0) s_necrotronus_charges[ap] = 0;
                skill_consume_buff(ap, "necrotronus_titan_charge", cost);
                necrotronus_update_overwhelming_state(ap);
                if (skill_random_float() < 0.60f) {
                    skill_apply_buff_dur(ap, "necrotronus_sp1_power_rate", 6.0f);
                    skill_overlay("[%s] 跌倒并再次崛起！能量功率提升30%%！",
                                  ap == 0 ? "亡灵天尊" : "敌方亡灵天尊");
                    skill_log("NECROTRONUS_SP1_POWER: P%d consumed 10 charges, gained 30%% power rate (6s)", ap);
                }
            } else if (ctx->special_index == 2) {
                int cost = 15;
                s_necrotronus_charges[ap] -= cost;
                if (s_necrotronus_charges[ap] < 0) s_necrotronus_charges[ap] = 0;
                skill_consume_buff(ap, "necrotronus_titan_charge", cost);
                necrotronus_update_overwhelming_state(ap);
                if (skill_random_float() < 0.65f) {
                    skill_apply_buff_dur(ap, "necrotronus_sp2_crit_buff", 12.0f);
                    skill_overlay("[%s] 暴击专精！暴击率提升20%%！",
                                  ap == 0 ? "亡灵天尊" : "敌方亡灵天尊");
                    skill_log("NECROTRONUS_SP2_CRIT: P%d consumed 15 charges, gained 20%% crit rate (12s)", ap);
                }
            } else if (ctx->special_index == 3) {
                int cost = 20;
                s_necrotronus_charges[ap] -= cost;
                if (s_necrotronus_charges[ap] < 0) s_necrotronus_charges[ap] = 0;
                skill_consume_buff(ap, "necrotronus_titan_charge", cost);
                necrotronus_update_overwhelming_state(ap);
                if (skill_random_float() < 0.85f) {
                    skill_apply_buff_dur(tp, "necrotronus_sp3_bleed", 7.0f);
                    skill_overlay("[%s] 终极流血！造成40%% ATK流血伤害！",
                                  ap == 0 ? "亡灵天尊" : "敌方亡灵天尊");
                    skill_log("NECROTRONUS_SP3_BLEED: P%d consumed 20 charges, inflicted 7s bleed on P%d", ap, tp);
                }
            }
        }

        // 普攻/重击/远程命中获取 1 层泰坦充能 (觉醒上限 40 层)
        if (ctx->special_index == 0 && !ctx->is_blocked) {
            if (s_necrotronus_charges[ap] < 40) {
                s_necrotronus_charges[ap]++;
                s_syncing_charges[ap] = 1;
                skill_apply_buff_dur(ap, "necrotronus_titan_charge", -1.0f);
                s_syncing_charges[ap] = 0;
                skill_log("NECROTRONUS_CHARGE: P%d gained 1 Titan Charge (total: %d/40)",
                          ap, s_necrotronus_charges[ap]);
            }
            necrotronus_update_overwhelming_state(ap);
        }
    }
}

static void necrotronus_on_simulation_tick(uint64_t now_ms) {
    (void)now_ms;
    for (int p = 0; p < 2; p++) {
        if (!necrotronus_is_self(skill_get_bot_id(p))) continue;

        int real_c = skill_count_buffs(p, "necrotronus_titan_charge");
        if (real_c > 40) real_c = 40;
        if (real_c != s_necrotronus_charges[p]) {
            s_necrotronus_charges[p] = real_c;
            necrotronus_update_overwhelming_state(p);
        }

        // 对手能量高于我方时，施加 -30% 能量功率减益 (红色 E606)
        int opp = 1 - p;
        float my_mana = skill_get_mana(p);
        float opp_mana = skill_get_mana(opp);

        if (opp_mana > my_mana) {
            if (!s_power_debuff_active[p]) {
                s_power_debuff_active[p] = 1;
                skill_apply_buff_dur(opp, "necrotronus_power_rate_debuff", -1.0f);
                skill_overlay("[%s] 能量压制！对手能量功率降低30%%！",
                              p == 0 ? "亡灵天尊" : "敌方亡灵天尊");
                skill_log("NECROTRONUS_POWER_DEBUFF: Opponent P%d mana (%.2f) > Necrotronus P%d mana (%.2f), applied power debuff",
                          opp, opp_mana, p, my_mana);
            }
        } else {
            if (s_power_debuff_active[p]) {
                s_power_debuff_active[p] = 0;
                skill_consume_buff(opp, "necrotronus_power_rate_debuff", 99);
                skill_log("NECROTRONUS_POWER_DEBUFF: Opponent P%d mana (%.2f) <= Necrotronus P%d mana (%.2f), removed power debuff",
                          opp, opp_mana, p, my_mana);
            }
        }
    }
}

static void necrotronus_on_fight_reset(int player_index) {
    if (player_index >= 0 && player_index < 2) {
        s_sp_consumed_this_attack[player_index] = 0;
        s_necrotronus_charges[player_index]     = 0;
        s_power_debuff_active[player_index]     = 0;
        s_syncing_charges[player_index]         = 0;
    }
}

BotSkillModule g_module_necrotronus = {
    .bot_prefix          = "necrotronus",
    .display_name_zh     = "亡灵天尊",
    .on_hit_connected    = necrotronus_on_hit_connected,
    .on_buff_applied     = necrotronus_on_buff_applied,
    .on_anti_evade_check = necrotronus_on_anti_evade_check,
    .on_crit_chance_mod  = necrotronus_on_crit_chance_mod,
    .on_fight_reset      = necrotronus_on_fight_reset,
    .on_simulation_tick  = necrotronus_on_simulation_tick,
    .on_attack_start     = necrotronus_on_attack_start,
    .on_special_state    = necrotronus_on_special_state,
};

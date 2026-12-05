#include "../skill_types.h"
#include "../skill_env.h"
#include <string.h>

// ===========================================================================
// 通天晓 (Ultra Magnus) 技能模块
// Bot ID: ultramagnus_gs_leader
// ===========================================================================
// 1. 被动 驱散 (0xE950): 普通远程命中 100% 驱散 1 个攻击或近战增益
// 2. 被动 抗性切换 (0xE507 / 0xE506):
//    - 受物理攻击 或 L4 击中对手: +1 层 3.5% 物理抗性 (max 10), -1 层能量抗性
//    - 受能量攻击 或 M2 击中对手: +1 层 2.5% 能量抗性 (max 10), -1 层物理抗性
// 3. 被动 重击燃烧: 65% 几率施加 12s 80% ATK 燃烧
// 4. SP1: 50% 护甲穿透；移除所有护甲增益并按层数施加 16.2% 破甲 (无甲保底 1 层, 10s)
// 5. SP2: 75% 护甲穿透；首击同上碎甲；末击导弹 65% 施加 12s 80% ATK 燃烧
// 6. SP3: 首击同上碎甲；末击导弹 65% 施加 12s 80% ATK 燃烧
// ===========================================================================

static int s_sp_break_done[2][4]     = {{0}};
static int s_sp_burn_done[2][4]      = {{0}};
static int s_last_incoming_energy[2] = {0, 0};

static int ultramagnus_is_self(const char* bid) {
    return (bid != NULL && strstr(bid, "ultramagnus_gs") != NULL);
}

static int ultramagnus_is_phys_ranged(const char* bid) {
    if (!bid) return 0;
    return (strstr(bid, "drift") != NULL ||
            strstr(bid, "kickback") != NULL ||
            strstr(bid, "ramjet") != NULL);
}

static int ultramagnus_dispel_atk_or_melee(int tp, char* out_name, int out_len) {
    if (skill_dispel_random_buff_by_category(tp, 1, 0, out_name, out_len) > 0) {
        return 1;
    }
    const char* tokens[] = {
        "melee_buff", "melee_bonus", "attack_buff", "atk_buff", "atk_boost",
        "optimus_heavy_atk_buff", "optimus_sp1_atk_buff", "frenzy", "dark_energy"
    };
    int n = (int)(sizeof(tokens) / sizeof(tokens[0]));
    for (int i = 0; i < n; i++) {
        if (skill_has_buff(tp, tokens[i])) {
            skill_consume_buff(tp, tokens[i], 1);
            if (out_name && out_len > 0) {
                strncpy(out_name, tokens[i], (size_t)out_len - 1);
                out_name[out_len - 1] = '\0';
            }
            return 1;
        }
    }
    return 0;
}

static void ultramagnus_shift_resist(int p, int to_energy, const char* src) {
    if (p < 0 || p >= 2) return;
    if (to_energy) {
        skill_consume_buff(p, "ultramagnus_phys_resist", 1);
        int cur = skill_count_buffs(p, "ultramagnus_energy_resist");
        if (cur < 10) {
            skill_apply_buff_dur(p, "ultramagnus_energy_resist", -1.0f);
            cur++;
        }
        skill_log("ULTRAMAGNUS_RESIST: P%d shifted -> Energy %d/10 (%s)", p, cur, src);
    } else {
        skill_consume_buff(p, "ultramagnus_energy_resist", 1);
        int cur = skill_count_buffs(p, "ultramagnus_phys_resist");
        if (cur < 10) {
            skill_apply_buff_dur(p, "ultramagnus_phys_resist", -1.0f);
            cur++;
        }
        skill_log("ULTRAMAGNUS_RESIST: P%d shifted -> Phys %d/10 (%s)", p, cur, src);
    }
}

static void ultramagnus_apply_shatter_break(int ap, int tp, const char* mod_id, const char* tag) {
    int arm_cnt = skill_count_buffs(tp, "armor_up");
    char arm_name[64] = {0};
    int dispelled_arm = 0;
    while (skill_dispel_random_buff_by_category(tp, 0, 1, arm_name, sizeof(arm_name)) > 0) {
        dispelled_arm++;
    }
    if (dispelled_arm > arm_cnt) arm_cnt = dispelled_arm;
    skill_consume_buff(tp, "armor_up", 99);

    int stacks = (arm_cnt > 0) ? arm_cnt : 1;
    if (stacks > 20) stacks = 20;
    for (int i = 0; i < stacks; i++) {
        skill_apply_buff_dur(tp, mod_id, 10.0f);
    }
    skill_overlay("[%s] %s 碎甲！移除 %d 层护甲并施加 %d 层破甲！",
                  ap == 0 ? "通天晓" : "敌方通天晓", tag, arm_cnt, stacks);
    skill_log("ULTRAMAGNUS_%s_BREAK: P%d cleared %d armor on P%d -> applied %dx 16.2%% armor_break (10.0s)",
              tag, ap, arm_cnt, tp, stacks);
}

static void ultramagnus_on_fight_reset(int player_index) {
    if (player_index < 0 || player_index >= 2) return;
    for (int s = 0; s < 4; s++) {
        s_sp_break_done[player_index][s] = 0;
        s_sp_burn_done[player_index][s]  = 0;
    }
    s_last_incoming_energy[player_index] = 0;
}

static void ultramagnus_on_special_state(int player_index, int sp_level, int entered) {
    if (player_index < 0 || player_index >= 2) return;
    if (!ultramagnus_is_self(skill_get_bot_id(player_index))) return;
    if (entered && sp_level >= 1 && sp_level <= 3) {
        s_sp_break_done[player_index][sp_level] = 0;
        s_sp_burn_done[player_index][sp_level]  = 0;
        if (sp_level == 1) {
            skill_apply_buff_dur(player_index, "ultramagnus_sp1_armor_pierce", 2.5f);
            skill_log("ULTRAMAGNUS_SP1_PIERCE: P%d 50%% armor_penetration active", player_index);
        } else if (sp_level == 2) {
            skill_apply_buff_dur(player_index, "ultramagnus_sp2_armor_pierce", 2.5f);
            skill_log("ULTRAMAGNUS_SP2_PIERCE: P%d 75%% armor_penetration active", player_index);
        }
    }
}

static void ultramagnus_on_hit_connected(SkillHitContext* ctx) {
    if (!ctx) return;

    // 1. 通天晓作为受击方：受到物理/能量攻击触发抗性切换
    if (ultramagnus_is_self(ctx->target_bot_id)) {
        int tp = ctx->target_player_index;
        if (tp >= 0 && tp < 2) {
            int is_energy = (ctx->is_ranged && !ultramagnus_is_phys_ranged(ctx->attacker_bot_id)) ? 1 : 0;
            s_last_incoming_energy[tp] = is_energy;
            ultramagnus_shift_resist(tp, is_energy, is_energy ? "受能量攻击" : "受物理攻击");
        }
    }

    // 2. 通天晓作为攻击方
    if (!ultramagnus_is_self(ctx->attacker_bot_id) || ctx->is_blocked) return;
    int ap = ctx->attacker_player_index;
    int tp = ctx->target_player_index;

    // 2a. 普通远程命中 100% 驱散攻击/近战增益
    if (ctx->is_ranged && ctx->special_index == 0) {
        char disp[64] = {0};
        if (ultramagnus_dispel_atk_or_melee(tp, disp, sizeof(disp))) {
            skill_apply_buff_dur(tp, "ultramagnus_ranged_nullify", 0.5f);
            skill_log("ULTRAMAGNUS_RANGED_NULLIFY: P%d dispelled '%s' on P%d", ap, disp, tp);
        }
    }

    // 2b. L4 物理抗性 / M2 能量抗性切换
    if (!ctx->is_ranged && ctx->special_index == 0 && !ctx->is_heavy) {
        int is_l4 = (ctx->action_type == 1 && (skill_get_combo_light_index(ap) >= 4 || ctx->hit_index >= 3 || ctx->is_last_hit));
        int is_m2 = (ctx->action_type == 2 && (skill_get_combo_medium_index(ap) >= 2 || ctx->hit_index >= 1 || ctx->is_last_hit));
        if (is_l4) {
            ultramagnus_shift_resist(ap, 0, "L4命中");
        } else if (is_m2) {
            ultramagnus_shift_resist(ap, 1, "M2命中");
        }
    }

    // 2c. 重击 65% 概率燃烧 (80% ATK, 12s)
    if (ctx->special_index == 0 && (ctx->is_heavy || ctx->action_type == 4)) {
        if (skill_random_float() < 0.65f) {
            skill_apply_buff_dur(tp, "ultramagnus_heavy_burn", 12.0f);
            skill_log("ULTRAMAGNUS_HEAVY_BURN: P%d applied 12.0s 80%% burn to P%d", ap, tp);
        }
    }

    // 2d. SP1: 50% 护甲穿透 + 移除所有护甲增益并按层数施加 16.2% 破甲 (保底 1 层)
    if (ctx->special_index == 1) {
        if (ctx->armor_penetration < 0.50f) ctx->armor_penetration = 0.50f;
        if (!s_sp_break_done[ap][1]) {
            s_sp_break_done[ap][1] = 1;
            ultramagnus_apply_shatter_break(ap, tp, "ultramagnus_sp1_armor_break", "SP1");
        }
    }

    // 2e. SP2: 75% 护甲穿透 + 第一击碎甲 + 最后一击(或远程导弹) 65% 燃烧
    if (ctx->special_index == 2) {
        if (ctx->armor_penetration < 0.75f) ctx->armor_penetration = 0.75f;
        if (!s_sp_break_done[ap][2] && ctx->hit_index == 0 && !ctx->is_ranged) {
            s_sp_break_done[ap][2] = 1;
            ultramagnus_apply_shatter_break(ap, tp, "ultramagnus_sp2_armor_break", "SP2");
        }
        if (!s_sp_burn_done[ap][2] && (ctx->is_last_hit || ctx->is_ranged || ctx->hit_index >= 1)) {
            s_sp_burn_done[ap][2] = 1;
            if (skill_random_float() < 0.65f) {
                skill_apply_buff_dur(tp, "ultramagnus_sp2_burn", 12.0f);
                skill_log("ULTRAMAGNUS_SP2_BURN: P%d applied 12.0s 80%% burn to P%d", ap, tp);
            }
        }
    }

    // 2f. SP3: 第一击碎甲 + 最后一击 65% 燃烧
    if (ctx->special_index == 3) {
        if (!s_sp_break_done[ap][3] && ctx->hit_index == 0) {
            s_sp_break_done[ap][3] = 1;
            ultramagnus_apply_shatter_break(ap, tp, "ultramagnus_sp3_armor_break", "SP3");
        }
        if (!s_sp_burn_done[ap][3] && ctx->is_last_hit) {
            s_sp_burn_done[ap][3] = 1;
            if (skill_random_float() < 0.65f) {
                skill_apply_buff_dur(tp, "ultramagnus_sp3_burn", 12.0f);
                skill_log("ULTRAMAGNUS_SP3_BURN: P%d applied 12.0s 80%% burn to P%d", ap, tp);
            }
        }
    }
}

static float ultramagnus_on_filter_damage(int target_player_index, float final_damage) {
    if (target_player_index < 0 || target_player_index >= 2) return final_damage;
    if (!ultramagnus_is_self(skill_get_bot_id(target_player_index))) return final_damage;

    if (s_last_incoming_energy[target_player_index]) {
        int stacks = skill_count_buffs(target_player_index, "ultramagnus_energy_resist");
        if (stacks > 10) stacks = 10;
        if (stacks > 0) return final_damage * (1.0f - 0.025f * (float)stacks);
    } else {
        int stacks = skill_count_buffs(target_player_index, "ultramagnus_phys_resist");
        if (stacks > 10) stacks = 10;
        if (stacks > 0) return final_damage * (1.0f - 0.035f * (float)stacks);
    }
    return final_damage;
}

BotSkillModule g_module_ultramagnus = {
    .bot_prefix       = "ultramagnus_gs",
    .display_name_zh  = "通天晓",
    .on_hit_connected = ultramagnus_on_hit_connected,
    .on_fight_reset   = ultramagnus_on_fight_reset,
    .on_special_state = ultramagnus_on_special_state,
    .on_filter_damage = ultramagnus_on_filter_damage,
};

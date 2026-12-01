#include "../skill_types.h"
#include "../skill_env.h"
#include <string.h>

// ===========================================================================
// 飞过山 (Cliffjumper) 技能模块
// Bot ID: cliffjumper_gs_kabam | 职业: 破坏系 (Demolition)
// ===========================================================================
// 1. [觉醒技 - 身先士卒 (First to Fight)]
//    - 飞过山先击中对方：获得 1 层 30% 永久暴击几率增益
//    - 对方先击中飞过山：获得 1 层 15% 永久远程射速增益
//    - 若增益被驱散，10 秒后自动恢复
// 2. [被动 - 玻璃瓦斯减益 (Glass Gas)]
//    - 普通远程命中或被防 100% 施加 1 层 8s 玻璃瓦斯 (灰色图标，上限 20 层)
//    - 每层玻璃瓦斯降低对手格挡精通 5% (格挡伤害放大 5%)，并提升飞过山特殊技伤害 5%
//    - 重击命中刷新所有倒计时玻璃瓦斯至 8s
// 3. [被动 - 特殊伤害]
//    - 无伤害减益状态下使用特殊技，伤害增加 20%
// 4. [SP1] 末击施加 1 层永久玻璃瓦斯并刷新所有倒计时玻璃瓦斯 (永久与倒计时分两个图标)
// 5. [SP2] 对手 >= 3 层瓦斯本技能伤害 +20%；>= 10 层最后一击无法格挡
// 6. [SP3] 施加 5 层永久玻璃瓦斯，并将所有倒计时玻璃瓦斯转为永久，末击暴击几率 +60%
// ===========================================================================

static int      s_sig_mode[2]        = {0, 0}; // 0=未定, 1=先手(+30%暴击), 2=后手(+15%射速)
static int      s_sig_waiting_cd[2]  = {0, 0};
static uint64_t s_sig_restore_ms[2]  = {0, 0};

static int cliffjumper_count_total_gas(int tp) {
    int timed = skill_count_buffs(tp, "cliffjumper_ranged_glass_gas");
    int perm  = skill_count_buffs(tp, "cliffjumper_sp1_perm_glass_gas");
    return timed + perm;
}

static void cliffjumper_refresh_timed_gas(int tp) {
    int timed = skill_count_buffs(tp, "cliffjumper_ranged_glass_gas");
    if (timed <= 0) return;
    skill_consume_buff(tp, "cliffjumper_ranged_glass_gas", 99);
    for (int i = 0; i < timed; i++) {
        skill_apply_buff_dur(tp, "cliffjumper_ranged_glass_gas", 8.0f);
    }
    skill_log("CLIFFJUMPER_REFRESH: refreshed %d timed glass gas stack(s) on P%d to 8.0s", timed, tp);
}

static void cliffjumper_add_perm_gas(int tp, int count) {
    int perm = skill_count_buffs(tp, "cliffjumper_sp1_perm_glass_gas");
    int room = 20 - perm;
    if (room <= 0 || count <= 0) return;
    int to_add = (count < room) ? count : room;
    for (int i = 0; i < to_add; i++) {
        skill_apply_buff_dur(tp, "cliffjumper_sp1_perm_glass_gas", -1.0f);
    }
    skill_log("CLIFFJUMPER_PERM_GAS: P%d + %d perm stack(s) (total perm=%d)",
              tp, to_add, perm + to_add);
}

static void cliffjumper_on_fight_reset(int player_index) {
    if (player_index >= 0 && player_index < 2) {
        s_sig_mode[player_index]       = 0;
        s_sig_waiting_cd[player_index] = 0;
        s_sig_restore_ms[player_index] = 0;
    }
}

static void cliffjumper_on_simulation_tick(uint64_t now_ms) {
    for (int p = 0; p < 2; p++) {
        const char* bid = skill_get_bot_id(p);
        if (!bid || strstr(bid, "cliffjumper") == NULL) continue;

        if (s_sig_mode[p] != 0) {
            const char* expected = (s_sig_mode[p] == 1)
                                   ? "cliffjumper_sig_first_crit"
                                   : "cliffjumper_sig_ranged_speed";
            if (!skill_has_buff(p, expected)) {
                if (!s_sig_waiting_cd[p]) {
                    s_sig_waiting_cd[p] = 1;
                    s_sig_restore_ms[p] = now_ms + 10000;
                    skill_apply_buff_dur(p, "cliffjumper_sig_cooldown", 10.0f);
                    skill_log("CLIFFJUMPER_SIG_DISPELLED: P%d mode=%d -> restoring in 10s", p, s_sig_mode[p]);
                } else if (now_ms >= s_sig_restore_ms[p]) {
                    s_sig_waiting_cd[p] = 0;
                    s_sig_restore_ms[p] = 0;
                    skill_consume_buff(p, "cliffjumper_sig_cooldown", 99);
                    skill_apply_buff_dur(p, expected, -1.0f);
                    skill_overlay("[%s] 身先士卒增益已恢复！", p == 0 ? "飞过山" : "敌方飞过山");
                    skill_log("CLIFFJUMPER_SIG_RESTORED: P%d mode=%d restored", p, s_sig_mode[p]);
                }
            } else {
                s_sig_waiting_cd[p] = 0;
            }
        }
    }
}

static void cliffjumper_on_attack_start(int player_index, int action_type) {
    if (player_index < 0 || player_index >= 2) return;
    const char* bid = skill_get_bot_id(player_index);
    if (!bid || strstr(bid, "cliffjumper") == NULL) return;

    if (action_type == 16 || action_type == 32 || action_type == 64 ||
        action_type == 0x201 || action_type == 0x202 || action_type == 0x203) {
        if (!skill_has_buff(player_index, "dmg_bleed") &&
            !skill_has_buff(player_index, "dmg_burn") &&
            !skill_has_buff(player_index, "dmg_shock") &&
            !skill_has_buff(player_index, "armor_break")) {
            skill_apply_buff_dur(player_index, "cliffjumper_clean_special_boost", 6.0f);
        }
        int opp = (player_index == 0) ? 1 : 0;
        if ((action_type == 32 || action_type == 0x202) && cliffjumper_count_total_gas(opp) >= 3) {
            skill_apply_buff_dur(player_index, "cliffjumper_sp2_gas_special_dmg", 3.5f);
        }
    }
}

static void cliffjumper_on_special_state(int player_index, int sp_level, int entered) {
    if (player_index < 0 || player_index >= 2) return;
    const char* bid = skill_get_bot_id(player_index);
    if (!bid || strstr(bid, "cliffjumper") == NULL) return;

    if (!entered && sp_level == 2) {
        skill_consume_buff(player_index, "cliffjumper_sp2_gas_special_dmg", 99);
        skill_consume_buff(player_index, "cliffjumper_sp2_unblockable", 99);
    }
}

static int cliffjumper_on_unblockable_check(int attacker_player_index, int* out_unblockable) {
    if (attacker_player_index < 0 || attacker_player_index >= 2 || !out_unblockable) return 0;
    const char* bid = skill_get_bot_id(attacker_player_index);
    if (!bid || strstr(bid, "cliffjumper") == NULL) return 0;

    int opp = (attacker_player_index == 0) ? 1 : 0;
    if (skill_is_special_attacking(attacker_player_index) &&
        skill_is_current_hit_last() &&
        cliffjumper_count_total_gas(opp) >= 10) {
        *out_unblockable = 1;
        return 1;
    }
    return 0;
}

static int cliffjumper_on_crit_chance_mod(int player_index, int atk_level, float* out_bonus) {
    if (player_index < 0 || player_index >= 2 || !out_bonus) return 0;
    const char* bid = skill_get_bot_id(player_index);
    if (!bid || strstr(bid, "cliffjumper") == NULL) return 0;

    int applied = 0;
    if (s_sig_mode[player_index] == 1 && !s_sig_waiting_cd[player_index]) {
        *out_bonus += 0.30f;
        applied = 1;
    }
    if (atk_level == 64 && skill_is_current_hit_last()) {
        *out_bonus += 0.60f;
        applied = 1;
    }
    return applied;
}

static int cliffjumper_on_test_roll(SkillTestRollContext* ctx, int* out_res) {
    (void)out_res;
    if (!ctx || !ctx->owner_bot_id || strstr(ctx->owner_bot_id, "cliffjumper") == NULL) return 0;
    if (ctx->current_special_index == 3 && ctx->current_hit_is_last && ctx->p_chance) {
        *ctx->p_chance += 0.60f;
    }
    return 0;
}

static void cliffjumper_on_hit_connected(SkillHitContext* ctx) {
    if (!ctx) return;

    // 1. 觉醒技「身先士卒」首次命中归属判定 (先手+30%暴击，后手+15%远程射速)
    if (!ctx->is_blocked) {
        if (ctx->attacker_bot_id && strstr(ctx->attacker_bot_id, "cliffjumper") != NULL) {
            int ap = ctx->attacker_player_index;
            if (s_sig_mode[ap] == 0) {
                s_sig_mode[ap] = 1;
                skill_apply_buff_dur(ap, "cliffjumper_sig_first_crit", -1.0f);
                skill_overlay("[%s] 身先士卒！先手命中获+30%%永久暴击！", ap == 0 ? "飞过山" : "敌方飞过山");
                skill_log("CLIFFJUMPER_SIG: P%d hit first -> +30%% crit", ap);
            }
        }
        if (ctx->target_bot_id && strstr(ctx->target_bot_id, "cliffjumper") != NULL) {
            int tp = ctx->target_player_index;
            if (s_sig_mode[tp] == 0) {
                s_sig_mode[tp] = 2;
                skill_apply_buff_dur(tp, "cliffjumper_sig_ranged_speed", -1.0f);
                skill_overlay("[%s] 后发制人！获+15%%永久远程射速！", tp == 0 ? "飞过山" : "敌方飞过山");
                skill_log("CLIFFJUMPER_SIG: P%d hit first by opponent -> +15%% ranged speed", tp);
            }
        }
    }

    if (!ctx->attacker_bot_id || strstr(ctx->attacker_bot_id, "cliffjumper") == NULL) return;
    int ap = ctx->attacker_player_index;
    int tp = ctx->target_player_index;

    // 2. 计算当前对手玻璃瓦斯总层数 -> 格挡伤害放大(+5%/层) 与 特殊技伤害提升(+5%/层)
    int gas_before = cliffjumper_count_total_gas(tp);
    if (gas_before > 0) {
        if (ctx->is_blocked) {
            ctx->modified_damage *= (1.0f + 0.05f * (float)gas_before);
        }
        if (ctx->special_index >= 1) {
            ctx->modified_damage *= (1.0f + 0.05f * (float)gas_before);
        }
    }

    // 3. 普通远程命中或被防：100% 施加 1 层 8s 玻璃瓦斯
    if (ctx->is_ranged && ctx->special_index == 0) {
        int timed = skill_count_buffs(tp, "cliffjumper_ranged_glass_gas");
        if (timed < 20) {
            skill_apply_buff_dur(tp, "cliffjumper_ranged_glass_gas", 8.0f);
        }
        skill_log("CLIFFJUMPER_GAS: P%d ranged applied 8s glass gas on P%d (total=%d)",
                  ap, tp, cliffjumper_count_total_gas(tp));
    }

    // 4. 重击命中：刷新所有带倒计时的玻璃瓦斯至 8s
    if (ctx->is_heavy && !ctx->is_blocked) {
        cliffjumper_refresh_timed_gas(tp);
    }

    // 5. SP1 最后一击命中：施加 1 层永久玻璃瓦斯并刷新全部倒计时玻璃瓦斯
    if (ctx->special_index == 1 && ctx->is_last_hit && !ctx->is_blocked) {
        cliffjumper_add_perm_gas(tp, 1);
        cliffjumper_refresh_timed_gas(tp);
    }

    // 6. SP2：对手 >= 3 层玻璃瓦斯 +20% 特殊技伤害；>= 10 层最后一击无法格挡
    if (ctx->special_index == 2) {
        if (gas_before >= 3) {
            ctx->modified_damage *= 1.20f;
        }
        if (ctx->is_last_hit && gas_before >= 10) {
            if (ctx->is_blocked) {
                ctx->is_blocked = false;
                ctx->modified_damage *= 2.0f;
            }
            skill_apply_buff_dur(ap, "cliffjumper_sp2_unblockable", 1.5f);
            skill_log("CLIFFJUMPER: SP2 lastHit Unblockable triggered vs %d glass gas stacks", gas_before);
        }
    }

    // 7. SP3 最后一击：施加 5 层永久玻璃瓦斯，并将所有带倒计时瓦斯转化为永久，暴击率 +60%
    if (ctx->special_index == 3 && ctx->is_last_hit) {
        int timed = skill_count_buffs(tp, "cliffjumper_ranged_glass_gas");
        if (timed > 0) {
            skill_consume_buff(tp, "cliffjumper_ranged_glass_gas", 99);
        }
        cliffjumper_add_perm_gas(tp, 5 + timed);
        skill_apply_buff_dur(ap, "cliffjumper_sp3_last_hit_crit_rate", 2.0f);
        skill_overlay("[%s] 永久性断裂！5层永久瓦斯并转化%d层倒计时瓦斯！",
                      ap == 0 ? "飞过山" : "敌方飞过山", timed);
    }
}

BotSkillModule g_module_cliffjumper = {
    .bot_prefix           = "cliffjumper",
    .display_name_zh      = "飞过山",
    .on_hit_connected     = cliffjumper_on_hit_connected,
    .on_attack_start      = cliffjumper_on_attack_start,
    .on_special_state     = cliffjumper_on_special_state,
    .on_simulation_tick   = cliffjumper_on_simulation_tick,
    .on_fight_reset       = cliffjumper_on_fight_reset,
    .on_test_roll         = cliffjumper_on_test_roll,
    .on_crit_chance_mod   = cliffjumper_on_crit_chance_mod,
    .on_unblockable_check = cliffjumper_on_unblockable_check,
};

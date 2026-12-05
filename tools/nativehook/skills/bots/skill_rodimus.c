#include "../skill_types.h"
#include "../skill_env.h"
#include <string.h>

// ===========================================================================
// 补天士 (Rodimus Prime MP-09) 技能模块
// Bot ID: rodimusprime_gs_mp09
// ===========================================================================
// 1. 前冲净化: 前冲时 70% 概率净化自身 1 个减益 (无图标，显示“净化！”)
// 2. 近战驱散: M2 或连击终结命中时 50% 驱散近战增益，50% 驱散护甲增益
// 3. 重击破甲: 对手有几个增益就施加几层 15% 破甲 (7s)，并移除全部护甲增益
// 4. 觉醒 补天士崛起: 每失去 10% 生命值获 1 层 10% 攻击增益
// 5. SP1: 发动时驱散对手不可阻挡（无论命中）；命中 50% 驱散 1 增益；结束时若对手有增益获 8s 50% 护甲
// 6. SP2: 每击 100% 驱散 1 近战+1 护甲增益；发动时 HP < 5% 则 3s 修复 5% 最大生命
// 7. SP3: 100% 护甲穿透；发动时 HP < 10% 则 3s 修复 10% 最大生命
// ===========================================================================

static uint64_t s_last_purify_ms[2] = {0, 0};

static int rodimus_is_self(const char* bid) {
    return (bid != NULL && strstr(bid, "rodimus") != NULL);
}

static const char* const k_rodimus_debuffs[] = {
    "dmg_bleed", "dmg_burn", "dmg_shock", "dmg_acid", "dmg_poison",
    "armor_break", "power_leak", "power_lock", "attack_debuff",
    "atk_debuff", "crit_rate_debuff", "heal_block", "fear",
    "scramble", "buff_control", "stun"
};

static const char* const k_rodimus_buff_tokens[] = {
    "armor_up", "block_armor", "armor_buff", "melee_buff", "melee_bonus", "attack_buff", "atk_buff",
    "atk_boost", "optimus_heavy_atk_buff", "optimus_sp1_atk_buff", "dark_energy",
    "frenzy", "ranged_boost", "ranged_buff", "unstoppable", "evade_melee",
    "evade_ranged", "crit_rate", "crit_damage", "power_gain", "power_rate_buff",
    "regen", "shield", "unblockable", "resistance", "dmg_resist", "arise_atk"
};

static int rodimus_count_all_buffs(int p) {
    int total = 0;
    int n = (int)(sizeof(k_rodimus_buff_tokens) / sizeof(k_rodimus_buff_tokens[0]));
    for (int i = 0; i < n; i++) {
        total += skill_count_buffs(p, k_rodimus_buff_tokens[i]);
    }
    if (skill_is_unstoppable(p) && !skill_has_buff(p, "unstoppable")) {
        total += 1;
    }
    if (total > 20) total = 20;
    return total;
}

static int rodimus_dispel_one_any(int tp, char* out_name, int out_len) {
    if (skill_is_unstoppable(tp) || skill_has_buff(tp, "unstoppable")) {
        skill_consume_buff(tp, "unstoppable", 1);
        skill_set_unstoppable(tp, 0);
        if (out_name && out_len > 0) {
            strncpy(out_name, "unstoppable", (size_t)out_len - 1);
            out_name[out_len - 1] = '\0';
        }
        return 1;
    }
    if (skill_dispel_random_buff_by_category(tp, 1, 1, out_name, out_len) > 0) {
        return 1;
    }
    int n = (int)(sizeof(k_rodimus_buff_tokens) / sizeof(k_rodimus_buff_tokens[0]));
    for (int i = 0; i < n; i++) {
        if (skill_has_buff(tp, k_rodimus_buff_tokens[i])) {
            skill_consume_buff(tp, k_rodimus_buff_tokens[i], 1);
            if (out_name && out_len > 0) {
                strncpy(out_name, k_rodimus_buff_tokens[i], (size_t)out_len - 1);
                out_name[out_len - 1] = '\0';
            }
            return 1;
        }
    }
    return 0;
}

static int rodimus_dispel_melee_or_atk(int tp, char* out_name, int out_len) {
    if (skill_dispel_random_buff_by_category(tp, 1, 0, out_name, out_len) > 0) {
        return 1;
    }
    const char* atk_tokens[] = {
        "melee_buff", "melee_bonus", "attack_buff", "atk_buff", "atk_boost", "frenzy", "dark_energy"
    };
    int n = (int)(sizeof(atk_tokens) / sizeof(atk_tokens[0]));
    for (int i = 0; i < n; i++) {
        if (skill_has_buff(tp, atk_tokens[i])) {
            skill_consume_buff(tp, atk_tokens[i], 1);
            if (out_name && out_len > 0) {
                strncpy(out_name, atk_tokens[i], (size_t)out_len - 1);
                out_name[out_len - 1] = '\0';
            }
            return 1;
        }
    }
    return 0;
}

static int rodimus_dispel_one_armor(int tp, char* out_name, int out_len) {
    if (skill_dispel_random_buff_by_category(tp, 0, 1, out_name, out_len) > 0) {
        return 1;
    }
    if (skill_has_buff(tp, "armor_up")) {
        skill_consume_buff(tp, "armor_up", 1);
        if (out_name && out_len > 0) {
            strncpy(out_name, "armor_up", (size_t)out_len - 1);
            out_name[out_len - 1] = '\0';
        }
        return 1;
    }
    return 0;
}

static void rodimus_try_dash_purify(int p) {
    if (p < 0 || p >= 2 || !rodimus_is_self(skill_get_bot_id(p))) return;
    uint64_t now_ms = skill_now_ms();
    if (s_last_purify_ms[p] > 0 && now_ms - s_last_purify_ms[p] < 450ULL) {
        return;
    }
    s_last_purify_ms[p] = now_ms;

    if (skill_random_float() < 0.70f) {
        int n = (int)(sizeof(k_rodimus_debuffs) / sizeof(k_rodimus_debuffs[0]));
        for (int i = 0; i < n; i++) {
            if (skill_has_buff(p, k_rodimus_debuffs[i])) {
                skill_consume_buff(p, k_rodimus_debuffs[i], 1);
                skill_apply_buff_dur(p, "rodimus_dash_purify", 0.5f);
                skill_overlay("[%s] 净化！", p == 0 ? "补天士" : "敌方补天士");
                skill_log("RODIMUS_PURIFY: P%d purified debuff %s on dash", p, k_rodimus_debuffs[i]);
                break;
            }
        }
    }
}

static void rodimus_on_fight_reset(int player_index) {
    if (player_index >= 0 && player_index < 2) {
        s_last_purify_ms[player_index] = 0;
    }
}

static void rodimus_on_simulation_tick(uint64_t now_ms) {
    (void)now_ms;
    for (int p = 0; p < 2; p++) {
        if (!rodimus_is_self(skill_get_bot_id(p))) continue;
        float hp_r = skill_get_hp_ratio(p);
        if (hp_r <= 0.0f) continue;

        int want = (int)((1.0f - hp_r + 0.0001f) / 0.10f);
        if (want < 0) want = 0;
        if (want > 9) want = 9;

        int cur = skill_count_buffs(p, "rodimus_sig_arise_atk");
        if (cur < want) {
            for (int i = 0; i < want - cur; i++) {
                skill_apply_buff_dur(p, "rodimus_sig_arise_atk", -1.0f);
            }
            skill_log("RODIMUS_ARISE: P%d hp=%.1f%% -> synced %d stack(s) (+%d%% ATK)",
                      p, hp_r * 100.0f, want, want * 10);
        } else if (cur > want) {
            skill_consume_buff(p, "rodimus_sig_arise_atk", cur - want);
            skill_log("RODIMUS_ARISE: P%d hp=%.1f%% -> reduced to %d stack(s)", p, hp_r * 100.0f, want);
        }
    }
}

static void rodimus_on_attack_start(int player_index, int action_type) {
    if (action_type == 2 || action_type == 32) {
        rodimus_try_dash_purify(player_index);
    }
}

static void rodimus_on_special_state(int player_index, int sp_level, int entered) {
    if (player_index < 0 || player_index >= 2) return;
    if (!rodimus_is_self(skill_get_bot_id(player_index))) return;
    int opp = 1 - player_index;

    if (sp_level == 1) {
        if (entered) {
            if (skill_is_unstoppable(opp) || skill_has_buff(opp, "unstoppable")) {
                skill_consume_buff(opp, "unstoppable", 99);
                skill_set_unstoppable(opp, 0);
                skill_apply_buff_dur(opp, "rodimus_sp1_nullify", 0.5f);
                skill_overlay("[%s] SP1 发动驱散不可阻挡！", player_index == 0 ? "补天士" : "敌方补天士");
                skill_log("RODIMUS_SP1_UNSTOP: P%d dispelled Unstoppable on P%d at SP1 start", player_index, opp);
            }
        } else {
            if (rodimus_count_all_buffs(opp) > 0) {
                skill_apply_buff_dur(player_index, "rodimus_sp1_armor_up", 8.0f);
                skill_overlay("[%s] SP1 护甲强化！+50%% 护甲 (8秒)！", player_index == 0 ? "补天士" : "敌方补天士");
                skill_log("RODIMUS_SP1_ARMOR: P%d opp still had buffs -> granted 8.0s 50%% armor_up", player_index);
            }
        }
    } else if (sp_level == 2 && entered) {
        float hp_r = skill_get_hp_ratio(player_index);
        if (hp_r > 0.0f && hp_r < 0.05f) {
            skill_apply_buff_dur(player_index, "rodimus_sp2_repair", 3.0f);
            skill_log("RODIMUS_SP2_REPAIR: P%d hp=%.1f%% < 5%% -> 3.0s 5%% repair", player_index, hp_r * 100.0f);
        }
    } else if (sp_level == 3 && entered) {
        skill_apply_buff_dur(player_index, "rodimus_sp3_armor_pierce", 2.5f);
        skill_log("RODIMUS_SP3_PIERCE: P%d activated 100%% armor_penetration", player_index);
        float hp_r = skill_get_hp_ratio(player_index);
        if (hp_r > 0.0f && hp_r < 0.10f) {
            skill_apply_buff_dur(player_index, "rodimus_sp3_repair", 3.0f);
            skill_log("RODIMUS_SP3_REPAIR: P%d hp=%.1f%% < 10%% -> 3.0s 10%% repair", player_index, hp_r * 100.0f);
        }
    }
}

static void rodimus_on_hit_connected(SkillHitContext* ctx) {
    if (!ctx || !rodimus_is_self(ctx->attacker_bot_id)) return;
    if (ctx->is_blocked) return;

    int ap = ctx->attacker_player_index;
    int tp = ctx->target_player_index;

    // 觉醒 补天士崛起: +10% * 层数 攻击力加成
    int arise_stacks = skill_count_buffs(ap, "rodimus_sig_arise_atk");
    if (arise_stacks > 0) {
        ctx->modified_damage *= (1.0f + 0.10f * (float)arise_stacks);
    }

    // 1. 近战终结技 (L4/M2): 50% 驱散近战增益，50% 驱散护甲增益 (排除 DASH 与首击误判)
    int is_combo_ender = (ctx->special_index == 0 && !ctx->is_ranged && !ctx->is_heavy &&
                          !skill_is_dash_attacking(ap) &&
                          ((ctx->action_type == 1 && (skill_get_combo_light_index(ap) >= 4 || ctx->hit_index >= 3)) ||
                           (ctx->action_type == 2 && (skill_get_combo_medium_index(ap) >= 2 || ctx->hit_index >= 1))));
    if (is_combo_ender) {
        char disp[64] = {0};
        if (skill_random_float() < 0.50f && rodimus_dispel_melee_or_atk(tp, disp, sizeof(disp))) {
            skill_apply_buff_dur(tp, "rodimus_melee_nullify_melee", 0.5f);
            skill_log("RODIMUS_MELEE_NULLIFY: P%d combo finisher dispelled melee/atk '%s' on P%d", ap, disp, tp);
        }
        if (skill_random_float() < 0.50f && rodimus_dispel_one_armor(tp, disp, sizeof(disp))) {
            skill_apply_buff_dur(tp, "rodimus_melee_nullify_armor", 0.5f);
            skill_log("RODIMUS_MELEE_NULLIFY: P%d combo finisher dispelled armor '%s' on P%d", ap, disp, tp);
        }
    }

    // 2. 重击破甲: 对手有几个增益就施加几层 15% 破甲 (7s)，并移除全部护甲增益
    if (ctx->special_index == 0 && (ctx->is_heavy || ctx->action_type == 4)) {
        int buff_cnt = rodimus_count_all_buffs(tp);
        char arm[64] = {0};
        while (skill_dispel_random_buff_by_category(tp, 0, 1, arm, sizeof(arm)) > 0) {}
        skill_consume_buff(tp, "armor_up", 99);
        skill_consume_buff(tp, "block_armor", 99);

        if (buff_cnt > 0) {
            for (int i = 0; i < buff_cnt; i++) {
                skill_apply_buff_dur(tp, "rodimus_heavy_armor_break", 7.0f);
            }
            skill_overlay("[%s] 重击破甲！清除护甲并叠加 %d 层破甲！",
                          ap == 0 ? "补天士" : "敌方补天士", buff_cnt);
            skill_log("RODIMUS_HEAVY_BREAK: P%d counted %d buffs on P%d -> cleared armor & applied %dx 15%% break (7.0s)",
                      ap, buff_cnt, tp, buff_cnt);
        }
    }

    // 3. SP1 命中 50% 概率驱散 1 个增益
    if (ctx->special_index == 1) {
        char disp[64] = {0};
        if (skill_random_float() < 0.50f && rodimus_dispel_one_any(tp, disp, sizeof(disp))) {
            skill_apply_buff_dur(tp, "rodimus_sp1_nullify", 0.5f);
            skill_log("RODIMUS_SP1_HIT_NULLIFY: P%d dispelled '%s' on P%d", ap, disp, tp);
        }
    }

    // 4. SP2 每击 100% 驱散 1 个近战 + 1 个护甲增益
    if (ctx->special_index == 2) {
        char d1[64] = {0};
        char d2[64] = {0};
        int c1 = rodimus_dispel_melee_or_atk(tp, d1, sizeof(d1));
        int c2 = rodimus_dispel_one_armor(tp, d2, sizeof(d2));
        if (c1 || c2) {
            skill_apply_buff_dur(tp, "rodimus_sp2_nullify", 0.5f);
            skill_log("RODIMUS_SP2_NULLIFY: P%d dispelled melee=%s armor=%s on P%d",
                      ap, c1 ? d1 : "none", c2 ? d2 : "none", tp);
        }
    }

    // 5. SP3 100% 护甲穿透
    if (ctx->special_index == 3) {
        ctx->armor_penetration = 1.0f;
    }
}

BotSkillModule g_module_rodimus = {
    .bot_prefix         = "rodimus",
    .display_name_zh    = "补天士",
    .on_hit_connected   = rodimus_on_hit_connected,
    .on_fight_reset     = rodimus_on_fight_reset,
    .on_simulation_tick = rodimus_on_simulation_tick,
    .on_attack_start    = rodimus_on_attack_start,
    .on_special_state   = rodimus_on_special_state,
};

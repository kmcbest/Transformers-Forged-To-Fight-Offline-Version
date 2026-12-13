#include "../skill_types.h"
#include "../skill_env.h"
#include <string.h>

static int      s_pristine_active[2]       = {0, 0};
static int      s_blemish_used[2]          = {0, 0};
static int      s_sp_last_unblockable[2]   = {0, 0};
static int      s_prev_temp_melee_cnt[2]   = {0, 0};
static int      s_prev_temp_armor_cnt[2]   = {0, 0};
static int      s_perm_melee_stacks[2]     = {0, 0};
static int      s_perm_armor_stacks[2]     = {0, 0};
static uint64_t s_last_tick_sync_ms[2]     = {0, 0};
static uint64_t s_evade_roll_ms[2][2]      = {{0, 0}, {0, 0}};
static int      s_evade_roll_res[2][2]     = {{0, 0}, {0, 0}};

static int sunstreaker_is_self(const char* bot_id) {
    return (bot_id && strstr(bot_id, "sunstreaker") != NULL);
}

static void sunstreaker_on_premium_model_expire(int p, const char* kind) {
    if (skill_random_float() < 0.60f && s_perm_melee_stacks[p] < 10) {
        s_perm_melee_stacks[p]++;
        skill_apply_buff(p, "sunstreaker_sig_perm_melee");
        skill_log("SUNSTREAKER_SIG: P%d %s expired -> +10%% perm melee (%d/10)",
                  p, kind, s_perm_melee_stacks[p]);
    }
    if (skill_random_float() < 0.60f && s_perm_armor_stacks[p] < 10) {
        s_perm_armor_stacks[p]++;
        skill_apply_buff(p, "sunstreaker_sig_perm_armor");
        skill_log("SUNSTREAKER_SIG: P%d %s expired -> +10%% perm armor (%d/10)",
                  p, kind, s_perm_armor_stacks[p]);
    }
}

static void sunstreaker_on_fight_reset(int player_index) {
    if (player_index < 0 || player_index >= 2) return;
    s_pristine_active[player_index]     = 0;
    s_blemish_used[player_index]        = 0;
    s_sp_last_unblockable[player_index] = 0;
    s_prev_temp_melee_cnt[player_index] = 0;
    s_prev_temp_armor_cnt[player_index] = 0;
    s_perm_melee_stacks[player_index]   = 0;
    s_perm_armor_stacks[player_index]   = 0;
    s_last_tick_sync_ms[player_index]   = 0;
    s_evade_roll_ms[player_index][0]    = 0;
    s_evade_roll_ms[player_index][1]    = 0;
    s_evade_roll_res[player_index][0]   = 0;
    s_evade_roll_res[player_index][1]   = 0;
}

static void sunstreaker_on_simulation_tick(uint64_t now_ms) {
    for (int p = 0; p < 2; p++) {
        const char* bid = skill_get_bot_id(p);
        if (!sunstreaker_is_self(bid)) continue;
        if (now_ms < s_last_tick_sync_ms[p] + 200ULL) continue;
        s_last_tick_sync_ms[p] = now_ms;

        float hp_r = skill_get_hp_ratio(p);
        if (hp_r <= 0.0f) continue;

        // 1. 整洁状态 (HP > 60%)：常驻 10% 近战规避 + 20% 护甲
        if (hp_r > 0.60f && !s_pristine_active[p]) {
            s_pristine_active[p] = 1;
            skill_apply_buff(p, "sunstreaker_pristine_evade");
            skill_apply_buff(p, "sunstreaker_pristine_armor");
            skill_log("SUNSTREAKER_PRISTINE: P%d HP=%.1f%% > 60%% -> Pristine State ON", p, hp_r * 100.0f);
        } else if (hp_r <= 0.60f && s_pristine_active[p]) {
            s_pristine_active[p] = 0;
            skill_consume_buff(p, "sunstreaker_pristine_evade", 99);
            skill_consume_buff(p, "sunstreaker_pristine_armor", 99);
            sunstreaker_on_premium_model_expire(p, "pristine_armor");
            skill_log("SUNSTREAKER_PRISTINE: P%d HP=%.1f%% <= 60%% -> Pristine State OFF", p, hp_r * 100.0f);
        }

        // 2. 污损状态 (HP < 40%)：5s 不可阻挡
        if (!s_blemish_used[p] && hp_r < 0.40f) {
            s_blemish_used[p] = 1;
            skill_set_unstoppable(p, 5000);
            skill_apply_buff_dur(p, "sunstreaker_low_hp_unstoppable", 5.0f);
            skill_apply_buff_dur(p, "sunstreaker_low_hp_unstoppable_vfx", 5.0f);
            skill_log("SUNSTREAKER_BLEMISH: P%d HP=%.1f%% < 40%% -> Blemish Unstoppable (5.0s)", p, hp_r * 100.0f);
        }

        // 3. 觉醒超模：监测临时近战/护甲增益自然到期
        int cur_melee = skill_count_buffs(p, "sunstreaker_heavy_melee_buff");
        if (cur_melee < s_prev_temp_melee_cnt[p]) {
            int diff = s_prev_temp_melee_cnt[p] - cur_melee;
            for (int i = 0; i < diff; i++) {
                sunstreaker_on_premium_model_expire(p, "melee_buff");
            }
        }
        s_prev_temp_melee_cnt[p] = cur_melee;

        int cur_armor = skill_count_buffs(p, "sunstreaker_sp_armor");
        if (cur_armor < s_prev_temp_armor_cnt[p]) {
            int diff = s_prev_temp_armor_cnt[p] - cur_armor;
            for (int i = 0; i < diff; i++) {
                sunstreaker_on_premium_model_expire(p, "sp_armor");
            }
        }
        s_prev_temp_armor_cnt[p] = cur_armor;
    }
}

static void sunstreaker_on_attack_start(int player_index, int action_type) {
    if (player_index < 0 || player_index >= 2) return;
    if (!sunstreaker_is_self(skill_get_bot_id(player_index))) return;

    // 重击发起时，30% 概率获得 14% 近战增益 5 秒
    if (action_type == 4 && skill_random_float() < 0.30f) {
        skill_apply_buff_dur(player_index, "sunstreaker_heavy_melee_buff", 5.0f);
        s_prev_temp_melee_cnt[player_index] = skill_count_buffs(player_index, "sunstreaker_heavy_melee_buff");
        skill_log("SUNSTREAKER: P%d Heavy start -> +14%% melee buff (5.0s)", player_index);
    }
}

static void sunstreaker_on_special_state(int player_index, int sp_level, int entered) {
    if (player_index < 0 || player_index >= 2) return;
    if (!sunstreaker_is_self(skill_get_bot_id(player_index))) return;

    float hp_r = skill_get_hp_ratio(player_index);
    int is_pristine = (hp_r > 0.60f);
    int is_blemish  = (hp_r > 0.0f && hp_r < 0.40f);

    if (entered) {
        s_sp_last_unblockable[player_index] = 0;
        if (sp_level == 1) {
            if (is_pristine) {
                skill_set_unstoppable(player_index, 4000);
                skill_apply_buff_dur(player_index, "sunstreaker_sp_unstoppable", 4.0f);
                skill_log("SUNSTREAKER_SP1: P%d Pristine -> 4s Unstoppable", player_index);
            } else if (is_blemish) {
                s_sp_last_unblockable[player_index] = 1;
                skill_log("SUNSTREAKER_SP1: P%d Blemish -> Last hit unblockable", player_index);
            } else {
                skill_set_unstoppable(player_index, 4000);
                skill_apply_buff_dur(player_index, "sunstreaker_sp_unstoppable", 4.0f);
                skill_apply_buff_dur(player_index, "sunstreaker_sp_armor", 4.0f);
                skill_apply_buff_dur(player_index, "sunstreaker_sp_evade", 4.0f);
                s_prev_temp_armor_cnt[player_index] = skill_count_buffs(player_index, "sunstreaker_sp_armor");
                skill_log("SUNSTREAKER_SP1: P%d Neutral -> 4s Unstop + Armor + Evade", player_index);
            }
        } else if (sp_level == 2) {
            if (is_pristine) {
                s_sp_last_unblockable[player_index] = 2;
                skill_log("SUNSTREAKER_SP2: P%d Pristine -> Last hit unblockable", player_index);
            } else if (is_blemish) {
                skill_apply_buff_dur(player_index, "sunstreaker_sp_armor", 6.0f);
                skill_apply_buff_dur(player_index, "sunstreaker_sp_evade", 6.0f);
                s_prev_temp_armor_cnt[player_index] = skill_count_buffs(player_index, "sunstreaker_sp_armor");
                skill_log("SUNSTREAKER_SP2: P%d Blemish -> 6s Armor + Evade", player_index);
            } else {
                skill_set_unstoppable(player_index, 6000);
                skill_apply_buff_dur(player_index, "sunstreaker_sp_unstoppable", 6.0f);
                skill_apply_buff_dur(player_index, "sunstreaker_sp_armor", 6.0f);
                skill_apply_buff_dur(player_index, "sunstreaker_sp_evade", 6.0f);
                s_prev_temp_armor_cnt[player_index] = skill_count_buffs(player_index, "sunstreaker_sp_armor");
                skill_log("SUNSTREAKER_SP2: P%d Neutral -> 6s Unstop + Armor + Evade", player_index);
            }
        }
    } else {
        s_sp_last_unblockable[player_index] = 0;
        if (sp_level == 3) {
            skill_set_unstoppable(player_index, 6000);
            skill_apply_buff_dur(player_index, "sunstreaker_sp_unstoppable", 6.0f);
            skill_apply_buff_dur(player_index, "sunstreaker_sp_armor", 6.0f);
            skill_apply_buff_dur(player_index, "sunstreaker_sp_evade", 6.0f);
            s_prev_temp_armor_cnt[player_index] = skill_count_buffs(player_index, "sunstreaker_sp_armor");
            skill_log("SUNSTREAKER_SP3: P%d exited -> 6s Unstop + Armor + Evade", player_index);
        }
    }
}

static int sunstreaker_on_unblockable_check(int attacker_player_index, int* out_unblockable) {
    if (attacker_player_index < 0 || attacker_player_index >= 2 || !out_unblockable) return 0;
    if (!sunstreaker_is_self(skill_get_bot_id(attacker_player_index))) return 0;

    int sp = s_sp_last_unblockable[attacker_player_index];
    if (sp > 0 && skill_is_special_attacking(attacker_player_index) && skill_is_current_hit_last()) {
        *out_unblockable = 1;
        return 1;
    }
    return 0;
}

static int sunstreaker_on_evade_check(SkillEvadeContext* ctx, int* out_evade) {
    if (!ctx || !out_evade) return 0;
    int p = ctx->player_index;
    if (p < 0 || p > 1 || !sunstreaker_is_self(ctx->bot_id)) return 0;
    if (ctx->is_ranged) {
        *out_evade = 0;
        return 1;
    }

    uint64_t now_ms = skill_now_ms();
    if (s_evade_roll_ms[p][0] > 0 && now_ms >= s_evade_roll_ms[p][0] &&
        (now_ms - s_evade_roll_ms[p][0]) < 80ULL) {
        *out_evade = s_evade_roll_res[p][0];
        return 1;
    }

    float hp_r = skill_get_hp_ratio(p);
    int res = 0;
    if (hp_r > 0.60f) {
        // 整洁状态下规避对方近战暴击的概率升至 30%（普通近战保持 10%）
        int opp = 1 - p;
        float opp_crit = skill_get_total_crit_chance(opp);
        if (opp_crit < 0.0f) opp_crit = 0.0f;
        if (opp_crit > 1.0f) opp_crit = 1.0f;
        float chance = (skill_random_float() < opp_crit) ? 0.30f : 0.10f;
        float roll = skill_random_float();
        res = (roll < chance) ? 1 : 0;
        skill_log("SUNSTREAKER_EVADE_ROLL: P%d pristine melee chance=%.2f roll=%.3f (opp_crit=%.2f) -> %d",
                  p, chance, roll, opp_crit, res);
    } else if (skill_has_buff(p, "sunstreaker_sp_evade")) {
        float roll = skill_random_float();
        res = (roll < 0.10f) ? 1 : 0;
        skill_log("SUNSTREAKER_EVADE_ROLL: P%d sp_evade melee chance=0.10 roll=%.3f -> %d",
                  p, roll, res);
    }
    s_evade_roll_ms[p][0] = now_ms;
    s_evade_roll_res[p][0] = res;
    *out_evade = res;
    return 1;
}

static void sunstreaker_on_evade_triggered(int evader_player_index, int is_ranged) {
    (void)is_ranged;
    if (evader_player_index < 0 || evader_player_index >= 2) return;
    if (!sunstreaker_is_self(skill_get_bot_id(evader_player_index))) return;
    skill_apply_buff_dur(evader_player_index, "gp_evade_callout", 1.0f);
    skill_log("SUNSTREAKER_EVADE_CALLOUT: P%d triggered green evade callout", evader_player_index);
}

static void sunstreaker_on_hit_connected(SkillHitContext* ctx) {
    if (!ctx || ctx->is_blocked) return;
    int ap = ctx->attacker_player_index;
    if (!sunstreaker_is_self(ctx->attacker_bot_id)) return;

    // 1. 仅限普攻近战 L4 或 M2 命中 -> 5% 最大能量 (严格排除 M1/重击/远程/特技及多段重复触发)
    if (ctx->special_index == 0 && !ctx->is_ranged && !ctx->is_heavy) {
        int is_l4 = (ctx->action_type == 1 && skill_get_combo_light_index(ap) >= 4 && ctx->hit_index == 0);
        int is_m2 = (ctx->action_type == 2 && skill_get_combo_medium_index(ap) >= 2 && ctx->hit_index == 0);
        if (is_l4 || is_m2) {
            skill_add_mana(ap, 0.15f); // 5% of 3.0 bars = 0.15
            skill_apply_buff_dur(ap, "sunstreaker_combo_power_gain", 1.0f);
            skill_log("SUNSTREAKER_POWER: P%d %s hit -> +5%% max power",
                      ap, is_l4 ? "L4" : "M2");
        }
    }

    // 2. 远程攻击命中时，20% 概率净化自身 1 个减益
    if (ctx->is_ranged && skill_random_float() < 0.20f) {
        static const char* const debuffs[] = {
            "bleed", "burn", "shock", "acid", "poison", "armor_break", "attack_debuff", "stun", "headshot"
        };
        for (int i = 0; i < 9; i++) {
            if (skill_has_buff(ap, debuffs[i])) {
                skill_consume_buff(ap, debuffs[i], 1);
                skill_apply_buff_dur(ap, "sunstreaker_purify", 1.5f);
                skill_log("SUNSTREAKER_PURIFY: P%d ranged hit purified '%s'", ap, debuffs[i]);
                break;
            }
        }
    }
}

BotSkillModule g_module_sunstreaker = {
    .bot_prefix           = "sunstreaker",
    .display_name_zh      = "飞毛腿",
    .on_fight_reset       = sunstreaker_on_fight_reset,
    .on_simulation_tick   = sunstreaker_on_simulation_tick,
    .on_attack_start      = sunstreaker_on_attack_start,
    .on_special_state     = sunstreaker_on_special_state,
    .on_unblockable_check = sunstreaker_on_unblockable_check,
    .on_evade_check       = sunstreaker_on_evade_check,
    .on_evade_triggered   = sunstreaker_on_evade_triggered,
    .on_hit_connected     = sunstreaker_on_hit_connected,
};

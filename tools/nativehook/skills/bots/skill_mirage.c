#include "../skill_types.h"
#include "../skill_env.h"
#include <string.h>

static int      s_heavy_active[2]        = {0, 0};
static uint64_t s_heavy_end_ms[2]        = {0, 0};
static int      s_incap_applied_cnt[2]   = {0, 0};
static uint64_t s_pf_cd_end_ms[2]        = {0, 0};

static int mirage_is_self(const char* bid) {
    return (bid != NULL && strstr(bid, "mirage") != NULL);
}

static void mirage_on_fight_reset(int player_index) {
    if (player_index < 0 || player_index >= 2) return;
    s_heavy_active[player_index]      = 0;
    s_heavy_end_ms[player_index]      = 0;
    s_incap_applied_cnt[player_index] = 0;
    s_pf_cd_end_ms[player_index]      = 0;
}

static void mirage_on_attack_start(int player_index, int action_type) {
    if (player_index < 0 || player_index >= 2) return;
    if (!mirage_is_self(skill_get_bot_id(player_index))) return;

    if (action_type == 4 || action_type == 0x100) {
        s_heavy_active[player_index] = 1;
        s_heavy_end_ms[player_index] = skill_now_ms() + 1500ULL;
        if (!skill_has_buff(player_index, "mirage_heavy_range_evade")) {
            skill_apply_buff_dur(player_index, "mirage_heavy_range_evade", 1.5f);
        }

        // 重击净化所有燃烧伤害
        if (skill_has_buff(player_index, "burn") || skill_has_buff(player_index, "dmg_burn")) {
            skill_consume_buff(player_index, "burn", 99);
            skill_consume_buff(player_index, "dmg_burn", 99);
            skill_log("MIRAGE_HEAVY: P%d purified all burn debuffs", player_index);
        }
    }
}

static int mirage_on_ranged_pierce_check(int player_index, int atk_level) {
    (void)atk_level;
    if (player_index < 0 || player_index >= 2) return 0;
    if (!mirage_is_self(skill_get_bot_id(player_index))) return 0;
    if (s_heavy_active[player_index] || skill_is_heavy_attacking(player_index)) {
        return 1;
    }
    return 0;
}

static int mirage_on_unblockable_check(int attacker_player_index, int* out_unblockable) {
    if (attacker_player_index < 0 || attacker_player_index >= 2 || !out_unblockable) return 0;
    if (!mirage_is_self(skill_get_bot_id(attacker_player_index))) return 0;

    // K.E.R.S SP2: 近战攻击变得无法防御 (19s)
    if (!skill_is_special_attacking(attacker_player_index) &&
        !skill_is_heavy_attacking(attacker_player_index) &&
        skill_has_buff(attacker_player_index, "mirage_kers_sp2_unblockable")) {
        *out_unblockable = 1;
        return 1;
    }
    return 0;
}

static int mirage_on_power_gain_rate(int player_index, float* out_mult) {
    if (player_index < 0 || player_index >= 2 || !out_mult) return 0;
    if (!mirage_is_self(skill_get_bot_id(player_index))) return 0;

    if (skill_has_buff(player_index, "mirage_power_flow")) {
        *out_mult = 1.30f;
        return 1;
    }
    return 0;
}

static void mirage_on_special_state(int player_index, int sp_level, int entered) {
    if (player_index < 0 || player_index >= 2) return;
    if (!entered || sp_level < 1 || sp_level > 3) return;

    // 1. 若为幻影自己发动特殊技：激活 K.E.R.S 加成 + 切换三态模式
    if (mirage_is_self(skill_get_bot_id(player_index))) {
        skill_consume_buff(player_index, "mirage_mode_disruption", 99);
        skill_consume_buff(player_index, "mirage_mode_incapacitation", 99);
        skill_consume_buff(player_index, "mirage_mode_agility", 99);

        if (sp_level == 1) {
            skill_apply_buff_dur(player_index, "mirage_kers_sp1_speed", 19.0f);
            skill_apply_buff(player_index, "mirage_mode_disruption");
            skill_log("MIRAGE_SP1: P%d K.E.R.S Speed (19s) + Disruption Mode", player_index);
        } else if (sp_level == 2) {
            skill_apply_buff_dur(player_index, "mirage_kers_sp2_unblockable", 19.0f);
            skill_apply_buff(player_index, "mirage_mode_incapacitation");
            skill_log("MIRAGE_SP2: P%d K.E.R.S Unblockable Melee (19s) + Incapacitation Mode", player_index);
        } else if (sp_level == 3) {
            skill_apply_buff_dur(player_index, "mirage_kers_sp3_atk", 19.0f);
            skill_apply_buff(player_index, "mirage_mode_agility");
            skill_log("MIRAGE_SP3: P%d K.E.R.S +90%% ATK (19s) + Agility Mode", player_index);
        }
    }
}

static void mirage_on_opponent_special_state(int opponent_index, int sp_level, int entered) {
    if (opponent_index < 0 || opponent_index >= 2 || !entered || sp_level < 1 || sp_level > 3) return;
    int self_p = 1 - opponent_index;
    if (mirage_is_self(skill_get_bot_id(self_p))) {
        skill_apply_buff(self_p, "mirage_special_shield");
        skill_log("MIRAGE_SHIELD: P%d activated SP%d -> P%d gained Special Shield",
                  opponent_index, sp_level, self_p);
    }
}

static void mirage_on_evade_triggered(int evader_player_index, int is_ranged) {
    (void)is_ranged;
    if (evader_player_index < 0 || evader_player_index >= 2) return;
    if (!mirage_is_self(skill_get_bot_id(evader_player_index))) return;

    if (skill_has_buff(evader_player_index, "mirage_mode_agility")) {
        skill_apply_buff(evader_player_index, "mirage_agility_atk_stack");
        skill_log("MIRAGE_AGILITY: P%d evaded -> +15%% permanent ATK stack", evader_player_index);
    }
}

static void mirage_on_hit_connected(SkillHitContext* ctx) {
    if (!ctx) return;
    int ap = ctx->attacker_player_index;
    int tp = ctx->target_player_index;

    // 1. 幻影作为防守方：特殊护盾降低 90% 远程伤害
    if (mirage_is_self(ctx->target_bot_id) && ctx->is_ranged &&
        skill_has_buff(tp, "mirage_special_shield")) {
        ctx->modified_damage *= 0.10f;
    }

    if (!mirage_is_self(ctx->attacker_bot_id)) return;

    if (ctx->is_heavy) {
        s_heavy_active[ap] = 0;
        s_heavy_end_ms[ap] = 0;
        skill_consume_buff(ap, "mirage_heavy_range_evade", 99);
    }

    // 2. 破坏模式 (Disruption): 远程命中或被防 60% 概率扣除对手 9% 最大能量 (0.27 格)
    if (ctx->is_ranged && skill_has_buff(ap, "mirage_mode_disruption")) {
        if (skill_random_float() < 0.60f) {
            skill_add_mana(tp, -0.27f);
            skill_log("MIRAGE_DISRUPTION: P%d ranged burned 9%% max power on P%d", ap, tp);
        }
    }

    // 3. 失能模式 (Incapacitation): 近战非格挡每击 -4.75% 攻击力(20s, 上限15层)，每满 7 层眩晕 1.5s
    if (!ctx->is_blocked && !ctx->is_ranged && ctx->special_index == 0 &&
        skill_has_buff(ap, "mirage_mode_incapacitation")) {
        skill_apply_buff_dur(tp, "mirage_incap_atk_debuff", 20.0f);
        s_incap_applied_cnt[tp]++;
        if (s_incap_applied_cnt[tp] % 7 == 0) {
            skill_apply_buff_dur(tp, "mirage_incap_stun", 1.5f);
            skill_stun_player(tp, 1.5f);
            skill_log("MIRAGE_INCAP: P%d hit 7th stack -> stunned P%d (1.5s)", ap, tp);
        }
    }
}

static void mirage_on_simulation_tick(uint64_t now_ms) {
    for (int p = 0; p < 2; p++) {
        if (s_heavy_active[p] && (!skill_is_heavy_attacking(p) || now_ms >= s_heavy_end_ms[p])) {
            s_heavy_active[p] = 0;
            s_heavy_end_ms[p] = 0;
            skill_consume_buff(p, "mirage_heavy_range_evade", 99);
        }
        if (mirage_is_self(skill_get_bot_id(p))) {
            if (skill_has_buff(p, "mirage_power_flow_cd") && s_pf_cd_end_ms[p] == 0) {
                s_pf_cd_end_ms[p] = now_ms + 15000ULL;
            } else if (s_pf_cd_end_ms[p] > 0 && now_ms >= s_pf_cd_end_ms[p]) {
                s_pf_cd_end_ms[p] = 0;
                skill_consume_buff(p, "mirage_power_flow_cd", 99);
                skill_apply_buff(p, "mirage_power_flow");
                skill_log("MIRAGE_POWER_FLOW: P%d 15s CD finished -> restored Power Flow", p);
            }
        }
    }
}

BotSkillModule g_module_mirage = {
    .bot_prefix             = "mirage",
    .display_name_zh        = "幻影",
    .on_fight_reset         = mirage_on_fight_reset,
    .on_attack_start        = mirage_on_attack_start,
    .on_ranged_pierce_check = mirage_on_ranged_pierce_check,
    .on_unblockable_check   = mirage_on_unblockable_check,
    .on_power_gain_rate     = mirage_on_power_gain_rate,
    .on_special_state          = mirage_on_special_state,
    .on_opponent_special_state = mirage_on_opponent_special_state,
    .on_evade_triggered        = mirage_on_evade_triggered,
    .on_hit_connected       = mirage_on_hit_connected,
    .on_simulation_tick     = mirage_on_simulation_tick,
};

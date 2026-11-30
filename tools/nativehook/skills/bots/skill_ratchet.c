#include "../skill_types.h"
#include "../skill_env.h"
#include <string.h>

static int ratchet_is_self(const char* bid) {
    return (bid != NULL && strstr(bid, "ratchet") != NULL);
}

static int ratchet_on_crit_chance_mod(int player_index, int atk_level, float* out_bonus) {
    if (player_index < 0 || player_index >= 2 || !out_bonus) return 0;
    if (!ratchet_is_self(skill_get_bot_id(player_index))) return 0;
    // 远程攻击 +20% 暴击率
    if (atk_level == 8) {
        *out_bonus += 0.20f;
        return 1;
    }
    return 0;
}

static void ratchet_on_special_state(int player_index, int sp_level, int entered) {
    if (player_index < 0 || player_index >= 2) return;
    if (!ratchet_is_self(skill_get_bot_id(player_index))) return;

    if (entered && sp_level == 2) {
        // SP2：按已损血量最多获取 28.8% 最大能量 (0.864 格)，并立即修复已受伤害的 17%
        float hp_r = skill_get_hp_ratio(player_index);
        float max_hp = skill_get_max_hp(player_index);
        float cur_hp = skill_get_hp(player_index);
        float lost_ratio = (hp_r >= 0.0f && hp_r <= 1.0f) ? (1.0f - hp_r) : 0.0f;
        float add_mana = 0.864f * lost_ratio;
        float heal_amt = (max_hp - cur_hp) * 0.17f;
        if (add_mana > 0.01f) {
            skill_add_mana(player_index, add_mana);
            skill_apply_buff_dur(player_index, "ratchet_sp2_power_gain", 1.5f);
        }
        if (heal_amt > 1.0f) {
            skill_heal(player_index, heal_amt);
            skill_apply_buff_dur(player_index, "ratchet_sp2_repair", 1.5f);
        }
        skill_log("RATCHET_SP2: P%d lost=%.0f%% -> +%.2f mana & +%.0f HP", player_index, lost_ratio * 100.0f, add_mana, heal_amt);
    }
}

static void ratchet_on_hit_connected(SkillHitContext* ctx) {
    if (!ctx) return;
    int ap = ctx->attacker_player_index;
    int tp = ctx->target_player_index;

    // 1. 救护车作为受击方：觉醒技 紧急抢修 (单次伤害 > 8% 最大生命值时 75% 几率修复超出部分)
    if (ratchet_is_self(ctx->target_bot_id)) {
        float threshold = skill_get_max_hp(tp) * 0.08f;
        if (ctx->modified_damage > threshold && skill_random_float() < 0.75f) {
            float heal_amt = (ctx->modified_damage - threshold) * 0.80f;
            skill_heal(tp, heal_amt);
            skill_log("RATCHET_SIG: P%d Emergency Repair healed %.0f HP", tp, heal_amt);
        }
        return;
    }

    if (!ratchet_is_self(ctx->attacker_bot_id) || ctx->is_blocked) return;

    // 2. 重击末击且 HP < 50% -> 自我诊断 (10% HP + 20% 最大能量)
    if (ctx->is_heavy && ctx->is_last_hit && skill_get_hp_ratio(ap) < 0.50f) {
        skill_apply_buff_dur(ap, "ratchet_self_diagnosis", 10.0f);
        skill_apply_buff_dur(ap, "ratchet_self_diag_pwr", 10.0f);
        skill_heal(ap, skill_get_max_hp(ap) * 0.10f);
        skill_add_mana(ap, 0.60f);
        skill_log("RATCHET_DIAG: P%d Heavy lastHit below 50%% HP triggered Self Diagnosis", ap);
    }

    // 3. 远程暴击 -> 75% ATK 震击 6.5s
    if (ctx->is_ranged && ctx->is_crit) {
        skill_apply_buff_dur(tp, "ratchet_ranged_shock", 6.5f);
        skill_log("RATCHET_RANGED: P%d ranged crit shocked P%d (6.5s)", ap, tp);
    }

    // 4. SP1 末击：40% + 每层震击 +20% 概率眩晕 2.5s
    if (ctx->special_index == 1 && ctx->is_last_hit) {
        int shock_cnt = skill_count_buffs(tp, "shock");
        float stun_ch = 0.40f + 0.20f * (float)shock_cnt;
        if (stun_ch > 1.0f) stun_ch = 1.0f;
        if (skill_random_float() < stun_ch) {
            skill_apply_buff_dur(tp, "ratchet_sp1_wrench_stun", 2.5f);
            skill_stun_player(tp, 2.5f);
            skill_log("RATCHET_SP1: P%d stunned P%d (2.5s, chance=%.0f%%)", ap, tp, stun_ch * 100.0f);
        }
    }

    // 5. SP3 末击：100% 97.5% ATK 震击 4.0s
    if (ctx->special_index == 3 && ctx->is_last_hit) {
        skill_apply_buff_dur(tp, "ratchet_sp3_shock", 4.0f);
        skill_log("RATCHET_SP3: P%d applied 4.0s Shock on P%d", ap, tp);
    }
}

BotSkillModule g_module_ratchet = {
    .bot_prefix         = "ratchet",
    .display_name_zh    = "救护车",
    .on_crit_chance_mod = ratchet_on_crit_chance_mod,
    .on_special_state   = ratchet_on_special_state,
    .on_hit_connected   = ratchet_on_hit_connected,
};

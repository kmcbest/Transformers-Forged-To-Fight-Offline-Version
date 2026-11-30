#include "../skill_types.h"
#include "../skill_env.h"
#include <string.h>

static int blaster_is_self(const char* bid) {
    return (bid != NULL && strstr(bid, "blaster") != NULL);
}

static void blaster_on_special_state(int player_index, int sp_level, int entered) {
    if (player_index < 0 || player_index >= 2) return;
    if (!blaster_is_self(skill_get_bot_id(player_index))) return;

    if (entered && sp_level >= 1 && sp_level <= 3) {
        int add = (sp_level == 2) ? 4 : 1; // 任意 SP +1，SP2 额外最多 +3
        int cur = skill_count_buffs(player_index, "blaster_amp_charge");
        int room = 10 - cur;
        int grant = (add < room) ? add : room;
        for (int i = 0; i < grant; i++) {
            skill_apply_buff(player_index, "blaster_amp_charge");
        }
        skill_log("BLASTER_AMP: P%d SP%d -> +%d Amp Charge (total=%d)", player_index, sp_level, grant, cur + grant);
    }
}

static void blaster_on_block_state(int player_index, int entered) {
    if (player_index < 0 || player_index >= 2) return;
    if (!blaster_is_self(skill_get_bot_id(player_index))) return;

    if (entered) {
        skill_apply_buff_dur(player_index, "blaster_block_shield", 30.0f);
    } else {
        int amp = skill_count_buffs(player_index, "blaster_amp_charge");
        if (amp > 10) amp = 10;
        float dur = 0.5f + 0.25f * (float)amp;
        skill_apply_buff_dur(player_index, "blaster_block_shield", dur);
        skill_log("BLASTER_SHIELD: P%d released block -> shield remains %.2fs (amp=%d)", player_index, dur, amp);
    }
}

static void blaster_on_hit_connected(SkillHitContext* ctx) {
    if (!ctx) return;
    int ap = ctx->attacker_player_index;
    int tp = ctx->target_player_index;

    // 1. 录音机作为攻击方
    if (blaster_is_self(ctx->attacker_bot_id)) {
        int amp = skill_count_buffs(ap, "blaster_amp_charge");
        if (amp > 10) amp = 10;

        // 每层放大充能 +6% 远程伤害 (普通远程/重击/SP远程)
        if (amp > 0 && (ctx->is_ranged || ctx->is_heavy)) {
            ctx->modified_damage *= (1.0f + 0.06f * (float)amp);
        }

        // 普通远程命中或被防 80% 施加干扰
        if (ctx->is_ranged && ctx->special_index == 0 && skill_random_float() < 0.80f) {
            skill_apply_buff_dur(tp, "blaster_interference", 10.0f);
            skill_log("BLASTER_INTERFERENCE: P%d applied interference on P%d", ap, tp);
        }

        // 重击命中 100% 施加 5s 震击
        if (!ctx->is_blocked && ctx->is_heavy) {
            skill_apply_buff_dur(tp, "blaster_heavy_shock", 5.0f);
            skill_log("BLASTER_HEAVY: P%d shocked P%d (5.0s, amp=%d)", ap, tp, amp);
        }
        return;
    }

    // 2. 录音机作为防守方: 吸收护盾受远程/特殊攻击 -> 远程霸体 + 40% 修复
    if (blaster_is_self(ctx->target_bot_id)) {
        int has_shield = skill_has_buff(tp, "blaster_block_shield") ||
                         skill_has_buff(tp, "blaster_sig_absorb_dr") ||
                         skill_has_buff(tp, "armor_up");
        if (has_shield && (ctx->is_ranged || ctx->special_index > 0)) {
            skill_set_unstoppable(tp, 600);
            skill_apply_buff_dur(tp, "blaster_sig_absorb_unstoppable", 0.6f);
            if (skill_random_float() < 0.40f) {
                float atk = skill_get_attack(ap);
                if (ctx->special_index > 0) {
                    skill_heal(tp, atk * 0.34f);
                    skill_apply_buff_dur(tp, "blaster_sig_repair_special", 0.5f);
                } else {
                    skill_heal(tp, atk * 0.17f);
                    skill_apply_buff_dur(tp, "blaster_sig_repair_basic", 0.5f);
                }
                skill_log("BLASTER_SIG: P%d Absorption Shield repaired on incoming hit", tp);
            }
        }
    }
}

BotSkillModule g_module_blaster = {
    .bot_prefix       = "blaster",
    .display_name_zh  = "录音机",
    .on_special_state = blaster_on_special_state,
    .on_block_state   = blaster_on_block_state,
    .on_hit_connected = blaster_on_hit_connected,
};

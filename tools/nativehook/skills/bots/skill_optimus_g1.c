#include "../skill_types.h"
#include "../skill_env.h"
#include <string.h>

// ===========================================================================
// G1 擎天柱 (Optimus Prime G1) 技能模块
// Bot ID: fte_optimus_gs_t3
// ===========================================================================
// 1. 被动 护甲增益: 进入格挡 100% 获 2.5s 16.5% 护甲 (Python 原生触发)
// 2. 被动 重击攻击增益: 发动重击获 7s 115.2% ATK 攻击增益
// 3. SP1: 激活 6s +20% 攻击；第2/3击 92% 移除1层护甲并施加 3.5s 20% 破甲
// 4. SP2: 每击 92% 移除1层护甲并施加 6.0s 35% 破甲
// 5. SP3: 末击 100% 移除1层护甲并施加 35% 永久破甲
// 6. 觉醒 突破口: 对手处于破甲时，暴击 100% 施加 4s 140% ATK 流血
// ===========================================================================

static uint64_t s_last_heavy_buff_ms[2] = {0, 0};

static int optimus_g1_is_self(const char* bid) {
    return (bid != NULL && strstr(bid, "fte_optimus") != NULL);
}

static void optimus_g1_fight_reset(int player_index) {
    if (player_index >= 0 && player_index < 2) {
        s_last_heavy_buff_ms[player_index] = 0;
    }
}

static void optimus_g1_on_attack_start(int player_index, int action_type) {
    if (player_index < 0 || player_index >= 2) return;
    if (!optimus_g1_is_self(skill_get_bot_id(player_index))) return;

    if (action_type == 0x100) {
        uint64_t now_ms = skill_now_ms();
        if (s_last_heavy_buff_ms[player_index] > 0 && now_ms - s_last_heavy_buff_ms[player_index] < 350ULL) {
            return;
        }
        s_last_heavy_buff_ms[player_index] = now_ms;
        skill_apply_buff_dur(player_index, "optimus_heavy_atk_buff", 7.0f);
        skill_overlay("[%s] 重击威势！获得攻击增益 (+115.2%%, 7秒)！",
                      player_index == 0 ? "G1擎天柱" : "敌方G1擎天柱");
        skill_log("OPTIMUS_G1_HEAVY: P%d started Heavy -> applied optimus_heavy_atk_buff (7.0s)", player_index);
    }
}

static void optimus_g1_on_hit_connected(SkillHitContext* ctx) {
    if (!ctx) return;
    if (!optimus_g1_is_self(ctx->attacker_bot_id)) return;
    if (ctx->is_blocked) return;

    int ap = ctx->attacker_player_index;
    int tp = ctx->target_player_index;

    // 1. SP1: 第 2 击与第 3 击 (hit_index >= 1) 92% 施加 3.5s 20% 破甲
    if (ctx->special_index == 1 && ctx->hit_index >= 1) {
        if (skill_random_float() < 0.92f) {
            skill_consume_buff(tp, "armor_up", 1);
            skill_apply_buff_dur(tp, "optimus_sp1_armor_break", 3.5f);
            skill_log("OPTIMUS_G1_SP1: P%d hit %d broke 1 armor & applied 3.5s 20%% armor_break to P%d",
                      ap, ctx->hit_index, tp);
        }
    }
    // 2. SP2: 每一击 92% 施加 6.0s 35% 破甲
    else if (ctx->special_index == 2) {
        if (skill_random_float() < 0.92f) {
            skill_consume_buff(tp, "armor_up", 1);
            skill_apply_buff_dur(tp, "optimus_sp2_armor_break", 6.0f);
            skill_log("OPTIMUS_G1_SP2: P%d hit %d broke 1 armor & applied 6.0s 35%% armor_break to P%d",
                      ap, ctx->hit_index, tp);
        }
    }
    // 3. SP3: 最后一击 100% 移除 1 层护甲并施加 35% 永久破甲
    else if (ctx->special_index == 3 && ctx->is_last_hit) {
        skill_consume_buff(tp, "armor_up", 1);
        skill_apply_buff_dur(tp, "optimus_sp3_armor_break", -1.0f);
        skill_overlay("[%s] 终极粉碎！施加永久破甲！", ap == 0 ? "G1擎天柱" : "敌方G1擎天柱");
        skill_log("OPTIMUS_G1_SP3: P%d last hit broke 1 armor & applied permanent 35%% armor_break to P%d", ap, tp);
    }

    // 4. 觉醒 突破口: 对手有破甲减益时，暴击 100% 造成 4s 140% ATK 流血
    if (ctx->is_crit && skill_has_buff(tp, "armor_break")) {
        skill_apply_buff_dur(tp, "optimus_sig_armor_break_bleed", 4.0f);
        skill_overlay("[%s] 突破口！破甲暴击施加 140%% 流血！", ap == 0 ? "G1擎天柱" : "敌方G1擎天柱");
        skill_log("OPTIMUS_G1_BREACH: P%d crit broken-armor P%d -> applied 4.0s 140%% bleed", ap, tp);
    }
}

BotSkillModule g_module_optimus_g1 = {
    .bot_prefix       = "fte_optimus",
    .display_name_zh  = "G1擎天柱",
    .on_hit_connected = optimus_g1_on_hit_connected,
    .on_fight_reset   = optimus_g1_fight_reset,
    .on_attack_start  = optimus_g1_on_attack_start,
};

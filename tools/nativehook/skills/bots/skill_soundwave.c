#include "../skill_types.h"
#include "../skill_env.h"
#include <string.h>

// ===========================================================================
// 声波 (Soundwave) 技能模块
// Bot ID: soundwave_gs | 职业: 科技系 (Tech)
// ===========================================================================
// 1. [觉醒技 - 音波护盾 (Sonic Shield)]
//    - 每充满一格能量：获得 9 秒音波护盾，能量抗性 +35%，90% 概率反射远程攻击造成 140% 原始伤害
// 2. [被动 - 震击 & 能量涌动]
//    - 普通近战和普通远程攻击不产生能量
//    - 重击命中 100% 震击 (50% ATK, 6s) 并获得能量涌动：每秒 +5.7% 最大能量 (0.171 格/s)，
//      直到充满 2 格能量或释放特殊技 (无倒计时)
// 3. [SP1 - 眩晕 & 能量流失]
//    - 最后一击命中 60% 眩晕 1.5s，85% 能量流失 4s (扣除 1 格能量的 90%)
// 4. [SP2 - 震击 & 能量涌动]
//    - 最后一击命中 100% 震击 (70% ATK, 6s) 并获得能量涌动：每秒 +6.7% 最大能量 (0.201 格/s)，
//      直到充满 3 格能量或释放特殊技 (无倒计时)
// 5. [SP3 - 震击 & 眩晕 & 能量锁定]
//    - 100% 震击 (50% ATK, 6s)，60% 眩晕 1.5s，70% 能量锁定 8s
// ===========================================================================

static int      s_power_flow_mode[2] = {0, 0}; // 0=无, 1=重击(至2格), 2=SP2(至3格)
static uint64_t s_last_tick_ms[2]    = {0, 0};
static int      s_last_mana_bars[2]  = {0, 0};
static uint64_t s_shield_end_ms[2]   = {0, 0};

static void soundwave_stop_power_flow(int p, const char* reason) {
    if (p < 0 || p >= 2) return;
    if (s_power_flow_mode[p] != 0) {
        s_power_flow_mode[p] = 0;
        skill_consume_buff(p, "soundwave_heavy_power_flow", 99);
        skill_consume_buff(p, "soundwave_sp2_power_flow", 99);
        skill_log("SOUNDWAVE_FLOW_STOP: P%d (%s)", p, reason);
    }
}

static void soundwave_on_fight_reset(int player_index) {
    if (player_index < 0 || player_index >= 2) return;
    s_power_flow_mode[player_index] = 0;
    s_last_tick_ms[player_index]    = skill_now_ms();
    s_last_mana_bars[player_index]  = 0;
    s_shield_end_ms[player_index]   = 0;
    skill_consume_buff(player_index, "soundwave_heavy_power_flow", 99);
    skill_consume_buff(player_index, "soundwave_sp2_power_flow", 99);
    skill_consume_buff(player_index, "soundwave_sig_sonic_shield", 99);
}

static void soundwave_on_simulation_tick(uint64_t now_ms) {
    for (int p = 0; p < 2; p++) {
        const char* bid = skill_get_bot_id(p);
        if (!bid || strstr(bid, "soundwave") == NULL) continue;

        if (s_last_tick_ms[p] == 0) {
            s_last_tick_ms[p] = now_ms;
            s_last_mana_bars[p] = (int)skill_get_mana(p);
            continue;
        }
        uint64_t dt_ms = now_ms - s_last_tick_ms[p];
        s_last_tick_ms[p] = now_ms;

        // 1. 音波护盾到期清理
        if (s_shield_end_ms[p] > 0 && now_ms >= s_shield_end_ms[p]) {
            s_shield_end_ms[p] = 0;
            skill_consume_buff(p, "soundwave_sig_sonic_shield", 99);
        }

        // 2. 能量涌动充能推进
        float cur_mana = skill_get_mana(p);
        if (s_power_flow_mode[p] == 1) {
            if (cur_mana >= 2.0f) {
                soundwave_stop_power_flow(p, "reached_2_bars");
            } else if (dt_ms > 0) {
                float add = ((float)dt_ms / 1000.0f) * 0.171f; // 5.7% * 3.0
                if (cur_mana + add >= 2.0f) {
                    skill_add_mana(p, 2.0f - cur_mana);
                    soundwave_stop_power_flow(p, "reached_2_bars");
                } else {
                    skill_add_mana(p, add);
                }
            }
        } else if (s_power_flow_mode[p] == 2) {
            if (cur_mana >= 3.0f) {
                soundwave_stop_power_flow(p, "reached_3_bars");
            } else if (dt_ms > 0) {
                float add = ((float)dt_ms / 1000.0f) * 0.201f; // 6.7% * 3.0
                if (cur_mana + add >= 3.0f) {
                    skill_add_mana(p, 3.0f - cur_mana);
                    soundwave_stop_power_flow(p, "reached_3_bars");
                } else {
                    skill_add_mana(p, add);
                }
            }
        }

        // 3. 觉醒技：检测是否新充满整格能量 (1/2/3格)
        int cur_bars = (int)(skill_get_mana(p) + 0.001f);
        if (cur_bars > s_last_mana_bars[p] && cur_bars >= 1) {
            s_shield_end_ms[p] = now_ms + 9000;
            skill_apply_buff_dur(p, "soundwave_sig_sonic_shield", 9.0f);
            skill_overlay("[%s] 充满%d格能量！展开9秒音波护盾！",
                          p == 0 ? "声波" : "敌方声波", cur_bars);
            skill_log("SOUNDWAVE_SONIC_SHIELD: P%d crossed bar %d -> 9s shield", p, cur_bars);
        }
        s_last_mana_bars[p] = cur_bars;
    }
}

static void soundwave_on_special_state(int player_index, int sp_level, int entered) {
    (void)sp_level;
    if (player_index < 0 || player_index >= 2) return;
    const char* bid = skill_get_bot_id(player_index);
    if (!bid || strstr(bid, "soundwave") == NULL) return;

    if (entered) {
        soundwave_stop_power_flow(player_index, "special_cast");
    }
}

static int soundwave_on_power_gain_rate(int player_index, float* out_mult) {
    if (player_index < 0 || player_index >= 2 || !out_mult) return 0;
    const char* bid = skill_get_bot_id(player_index);
    if (!bid || strstr(bid, "soundwave") == NULL) return 0;

    // 声波的普通近战和普通远程攻击不产生能量
    if (!skill_is_special_attacking(player_index)) {
        *out_mult = 0.0f;
        return 1;
    }
    return 0;
}

static int soundwave_on_reflect_proj(int player_index, float* out_reflect_mod) {
    if (player_index < 0 || player_index >= 2 || !out_reflect_mod) return 0;
    const char* bid = skill_get_bot_id(player_index);
    if (!bid || strstr(bid, "soundwave") == NULL) return 0;
    if (skill_is_special_attacking(player_index)) return 0;

    if (s_shield_end_ms[player_index] > 0 && skill_now_ms() < s_shield_end_ms[player_index]) {
        if (skill_random_float() < 0.90f) {
            *out_reflect_mod = 1.40f;
            skill_overlay("[%s] 音波护盾反射远程攻击！(140%%伤害)",
                          player_index == 0 ? "声波" : "敌方声波");
            skill_log("SOUNDWAVE_REFLECT: P%d reflected projectile at 140%%", player_index);
            return 1;
        }
    }
    return 0;
}

static void soundwave_on_hit_connected(SkillHitContext* ctx) {
    if (!ctx) return;

    // 1. 声波作为攻击方
    if (ctx->attacker_bot_id && strstr(ctx->attacker_bot_id, "soundwave") != NULL) {
        int ap = ctx->attacker_player_index;
        int tp = ctx->target_player_index;

        // 重击命中：启动能量涌动 (5.7%/s 至 2 格)
        if (ctx->is_heavy) {
            if (skill_get_mana(ap) < 2.0f) {
                soundwave_stop_power_flow(ap, "restart_heavy");
                s_power_flow_mode[ap] = 1;
                skill_apply_buff(ap, "soundwave_heavy_power_flow");
                skill_overlay("[%s] 能量涌动！(5.7%%/s 至2格)", ap == 0 ? "声波" : "敌方声波");
                skill_log("SOUNDWAVE_HEAVY_FLOW: P%d started 5.7%%/s power flow", ap);
            }
        }

        if (ctx->special_index == 1 && ctx->is_last_hit) {
            if (skill_random_float() < 0.60f) {
                skill_apply_buff_dur(tp, "soundwave_sp1_stun", 1.5f);
                skill_stun_player(tp, 1.5f);
            }
            if (skill_random_float() < 0.85f) {
                skill_apply_buff_dur(tp, "soundwave_sp1_power_leak", 4.0f);
                skill_set_power_leak(tp, 4000, 0.00225f);
            }
        } else if (ctx->special_index == 2 && ctx->is_last_hit) {
            skill_apply_buff_dur(tp, "soundwave_sp2_shock", 6.0f);
            if (skill_get_mana(ap) < 3.0f) {
                soundwave_stop_power_flow(ap, "restart_sp2");
                s_power_flow_mode[ap] = 2;
                skill_apply_buff(ap, "soundwave_sp2_power_flow");
                skill_overlay("[%s] SP2能量涌动！(6.7%%/s 至3格)", ap == 0 ? "声波" : "敌方声波");
                skill_log("SOUNDWAVE_SP2_FLOW: P%d started 6.7%%/s power flow", ap);
            }
        } else if (ctx->special_index == 3 && ctx->is_last_hit) {
            skill_apply_buff_dur(tp, "soundwave_sp3_shock", 6.0f);
            if (skill_random_float() < 0.60f) {
                skill_apply_buff_dur(tp, "soundwave_sp3_stun", 1.5f);
                skill_stun_player(tp, 1.5f);
            }
            if (skill_random_float() < 0.70f) {
                skill_apply_buff_dur(tp, "soundwave_sp3_power_lock", 8.0f);
            }
        }
    }

    // 2. 声波作为受击方：未被原生投射物反射命中的远程兜底仅在格挡时生效；能量抗性 35% 已由 soundwave_sig_sonic_shield 提供
    if (ctx->target_bot_id && strstr(ctx->target_bot_id, "soundwave") != NULL) {
        int tp = ctx->target_player_index;
        int ap = ctx->attacker_player_index;
        if (!skill_is_special_attacking(tp) &&
            s_shield_end_ms[tp] > 0 && skill_now_ms() < s_shield_end_ms[tp]) {
            if (ctx->is_ranged && ctx->is_blocked) {
                if (skill_random_float() < 0.90f) {
                    float reflect_dmg = ctx->base_damage * 1.40f;
                    ctx->modified_damage = 0.0f;
                    skill_deal_damage(ap, reflect_dmg);
                    skill_overlay("[%s] 音波护盾反射远程！(%.0f伤害)", tp == 0 ? "声波" : "敌方声波", reflect_dmg);
                    skill_log("SOUNDWAVE_REFLECT_FALLBACK: P%d reflected %.1f to P%d", tp, reflect_dmg, ap);
                }
            }
        }
    }
}

BotSkillModule g_module_soundwave = {
    .bot_prefix         = "soundwave",
    .display_name_zh    = "声波",
    .on_hit_connected   = soundwave_on_hit_connected,
    .on_fight_reset     = soundwave_on_fight_reset,
    .on_simulation_tick = soundwave_on_simulation_tick,
    .on_special_state   = soundwave_on_special_state,
    .on_power_gain_rate = soundwave_on_power_gain_rate,
    .on_reflect_proj    = soundwave_on_reflect_proj,
};

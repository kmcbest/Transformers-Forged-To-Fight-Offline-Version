#include "../skill_types.h"
#include "../skill_env.h"
#include <string.h>

// ===========================================================================
// 电影威震天 (Megatron ROTF) 底层战斗技能模块
// Bot ID: megatron_cin_rotf | 职业: 破坏系 (Demolition)
// ===========================================================================
// 1. [觉醒技 - 威震天万岁！]
//    - 当 HP 降至 10% 以下时，3 秒内恢复 30% 最大生命值 (每局 1 次)
//    - 若敌方致命一击一次性造成 >= 10% 最大生命值伤害，不触发，直接 KO
// 2. [被动 - 不可阻挡 & 重击未命中攻击增益]
//    - HP 降至 80%/60%/40% 时各获得 4s 不可阻挡
//    - 不可阻挡状态下重击未命中获得 10s +40% 攻击增益
// 3. [被动/SP1/SP3 - 伤害电荷 (最高 30 层)]
//    - 所有攻击命中给对手施加 1 层伤害电荷；SP1 末击施加 10 层；SP3 第一击施加 20 层
//    - 重击与 SP3 每层电荷 +5% 暴击率；重击暴击或 SP3 末击每层电荷 +2% 暴击伤害并消耗全部电荷
// 4. [SP2 - 远程增益]
//    - 技能结束后 6 秒内增加远程射速与 40% 远程伤害 (未命中也生效)
// ===========================================================================

static int      s_hp_thresh_stage[2]     = {0, 0};
static int      s_sig_used[2]            = {0, 0};
static int      s_sig_ticks_left[2]      = {0, 0};
static uint64_t s_sig_next_tick_ms[2]    = {0, 0};
static int      s_heavy_whiff_pending[2] = {0, 0};
static int      s_heavy_connected[2]     = {0, 0};
static int      s_heavy_unstop[2]        = {0, 0};
static uint64_t s_heavy_start_ms[2]      = {0, 0};

static void megatron_rotf_add_impair_charges(int tp, int count) {
    int cur = skill_count_buffs(tp, "impair_charge");
    int room = 30 - cur;
    if (room <= 0) return;
    int to_add = (count < room) ? count : room;
    for (int i = 0; i < to_add; i++) {
        skill_apply_buff(tp, "megatron_rotf_hit_impair_charge");
    }
}

static void megatron_rotf_on_fight_reset(int player_index) {
    if (player_index >= 0 && player_index < 2) {
        s_hp_thresh_stage[player_index]     = 0;
        s_sig_used[player_index]            = 0;
        s_sig_ticks_left[player_index]      = 0;
        s_sig_next_tick_ms[player_index]    = 0;
        s_heavy_whiff_pending[player_index] = 0;
        s_heavy_connected[player_index]     = 0;
        s_heavy_unstop[player_index]        = 0;
        s_heavy_start_ms[player_index]      = 0;
    }
}

static void megatron_rotf_on_simulation_tick(uint64_t now_ms) {
    for (int p = 0; p < 2; p++) {
        const char* bid = skill_get_bot_id(p);
        if (!bid || strstr(bid, "megatron_cin_rotf") == NULL) continue;

        float hp_r = skill_get_hp_ratio(p);
        if (hp_r > 0.0f) {
            static const float k_thresh[3] = {0.80f, 0.60f, 0.40f};
            while (s_hp_thresh_stage[p] < 3 && hp_r <= k_thresh[s_hp_thresh_stage[p]]) {
                s_hp_thresh_stage[p]++;
                skill_set_unstoppable(p, 4000);
                skill_apply_buff_dur(p, "megatron_rotf_hp_unstoppable", 4.0f);
                skill_apply_buff_dur(p, "megatron_rotf_hp_unstoppable_vfx", 4.0f);
                skill_log("MEGATRON_ROTF: P%d HP threshold stage %d triggered -> 4s Unstoppable",
                          p, s_hp_thresh_stage[p]);
            }
        }

        // 觉醒技 3 秒分 6 段平缓回复 30% 最大生命值 (5% * 6 = 30%)
        if (s_sig_ticks_left[p] > 0 && now_ms >= s_sig_next_tick_ms[p]) {
            s_sig_ticks_left[p]--;
            s_sig_next_tick_ms[p] = now_ms + 500;
            skill_heal(p, skill_get_max_hp(p) * 0.05f);
        }

        if (s_heavy_whiff_pending[p] && !s_heavy_connected[p] &&
            s_heavy_start_ms[p] > 0 && now_ms >= s_heavy_start_ms[p] &&
            (now_ms - s_heavy_start_ms[p] >= 600)) {
            s_heavy_whiff_pending[p] = 0;
            if (s_heavy_unstop[p]) {
                skill_apply_buff_dur(p, "megatron_rotf_heavy_whiff_atk", 10.0f);
                skill_log("MEGATRON_ROTF: P%d heavy whiff while unstoppable -> +40%% ATK (10s)", p);
            }
        }
    }
}

static float megatron_rotf_on_filter_damage(int target_player_index, float final_damage) {
    if (target_player_index < 0 || target_player_index >= 2) return final_damage;
    const char* bid = skill_get_bot_id(target_player_index);
    if (!bid || strstr(bid, "megatron_cin_rotf") == NULL) return final_damage;

    if (!s_sig_used[target_player_index]) {
        float cur_hp = skill_get_hp(target_player_index);
        float max_hp = skill_get_max_hp(target_player_index);
        if (max_hp > 0.0f && (cur_hp - final_damage) < max_hp * 0.10f) {
            // 若致命攻击一次性造成 >= 10% 最大生命值伤害，不触发觉醒技，直接被 KO
            if ((cur_hp - final_damage) <= 0.0f && final_damage >= max_hp * 0.10f) {
                s_sig_used[target_player_index] = 1;
                skill_log("MEGATRON_ROTF_SIG_BYPASSED: P%d lethal hit %.1f >= 10%% max_hp (%.1f) -> KO allowed",
                          target_player_index, final_damage, max_hp * 0.10f);
                return final_damage;
            }
            if ((cur_hp - final_damage) <= 1.0f) {
                final_damage = (cur_hp > 1.0f) ? (cur_hp - 1.0f) : 0.0f;
            }
            s_sig_used[target_player_index] = 1;
            s_sig_ticks_left[target_player_index] = 6;
            s_sig_next_tick_ms[target_player_index] = skill_now_ms() + 300;
            skill_apply_buff_dur(target_player_index, "megatron_rotf_sig_repair", 3.0f);
            skill_overlay("[%s] 威震天万岁！3秒内恢复30%%生命！",
                          target_player_index == 0 ? "电影威震天" : "敌方电影威震天");
            skill_log("MEGATRON_ROTF_SIG: P%d dropped below 10%% HP -> 3s 30%% repair activated",
                      target_player_index);
        }
    }
    return final_damage;
}

static void megatron_rotf_on_attack_start(int player_index, int action_type) {
    if (player_index < 0 || player_index >= 2) return;
    const char* bid = skill_get_bot_id(player_index);
    if (!bid || strstr(bid, "megatron_cin_rotf") == NULL) return;

    if (action_type == 4 || action_type == 0x100) {
        s_heavy_whiff_pending[player_index] = 1;
        s_heavy_connected[player_index]     = 0;
        s_heavy_start_ms[player_index]      = skill_now_ms();
        s_heavy_unstop[player_index]        = skill_is_unstoppable(player_index);
    }
}

static void megatron_rotf_on_attack_ended(SkillAttackEndContext* ctx) {
    if (!ctx || !ctx->attacker_bot_id || strstr(ctx->attacker_bot_id, "megatron_cin_rotf") == NULL) return;
    int ap = ctx->attacker_player_index;
    if (ctx->attack_level == 4 && ctx->is_missed && s_heavy_whiff_pending[ap]) {
        s_heavy_whiff_pending[ap] = 0;
        if (s_heavy_unstop[ap]) {
            skill_apply_buff_dur(ap, "megatron_rotf_heavy_whiff_atk", 10.0f);
            skill_log("MEGATRON_ROTF: P%d heavy whiff ended while unstoppable -> +40%% ATK (10s)", ap);
        }
    }
}

static void megatron_rotf_on_special_state(int player_index, int sp_level, int entered) {
    if (player_index < 0 || player_index >= 2) return;
    const char* bid = skill_get_bot_id(player_index);
    if (!bid || strstr(bid, "megatron_cin_rotf") == NULL) return;

    if (!entered && sp_level == 2) {
        // SP2 技能结束后触发 6 秒远程增益 (不命中也可)
        skill_apply_buff_dur(player_index, "megatron_rotf_sp2_ranged_boost", 6.0f);
        skill_log("MEGATRON_ROTF: P%d SP2 ended -> +40%% ranged dmg/speed (6.0s)", player_index);
    }
}

static int megatron_rotf_on_crit_chance_mod(int player_index, int atk_level, float* out_bonus) {
    if (player_index < 0 || player_index >= 2 || !out_bonus) return 0;
    const char* bid = skill_get_bot_id(player_index);
    if (!bid || strstr(bid, "megatron_cin_rotf") == NULL) return 0;

    if (atk_level == 4 || atk_level == 64) {
        int opp = (player_index == 0) ? 1 : 0;
        int charges = skill_count_buffs(opp, "impair_charge");
        if (charges > 0) {
            *out_bonus += 0.05f * (float)charges;
            return 1;
        }
    }
    return 0;
}

static int megatron_rotf_on_test_roll(SkillTestRollContext* ctx, int* out_res) {
    (void)out_res;
    if (!ctx || !ctx->owner_bot_id || strstr(ctx->owner_bot_id, "megatron_cin_rotf") == NULL) return 0;
    if (ctx->is_heavy || ctx->current_special_index == 3) {
        int charges = skill_count_buffs(ctx->target_player_index, "impair_charge");
        if (charges > 0 && ctx->p_chance) {
            *ctx->p_chance += 0.05f * (float)charges;
        }
    }
    return 0;
}

static void megatron_rotf_on_hit_connected(SkillHitContext* ctx) {
    if (!ctx || !ctx->attacker_bot_id || strstr(ctx->attacker_bot_id, "megatron_cin_rotf") == NULL) return;
    int ap = ctx->attacker_player_index;
    int tp = ctx->target_player_index;

    if (ctx->is_heavy) {
        s_heavy_connected[ap]     = 1;
        s_heavy_whiff_pending[ap] = 0;
    }

    // 1. SP3 第一击施加 20 层伤害电荷 (每层 +5% 暴击几率 -> 拉满 100%)
    if (ctx->special_index == 3 && ctx->hit_index == 0) {
        megatron_rotf_add_impair_charges(tp, 20);
        skill_apply_buff_dur(ap, "megatron_rotf_sp3_crit_rate", 4.0f);
        skill_log("MEGATRON_ROTF: P%d SP3 hit 0 applied 20 impair charges to P%d", ap, tp);
    }

    // 2. SP1 最后一击施加 10 层伤害电荷
    if (ctx->special_index == 1 && ctx->is_last_hit && !ctx->is_blocked) {
        megatron_rotf_add_impair_charges(tp, 10);
        skill_log("MEGATRON_ROTF: P%d SP1 lastHit applied 10 impair charges to P%d", ap, tp);
    } else if (!ctx->is_blocked && ctx->special_index != 3) {
        // 3. 所有攻击命中施加 1 层伤害电荷
        megatron_rotf_add_impair_charges(tp, 1);
    }

    // 4. SP3 最后一击：每层伤害电荷 +2% 暴击伤害并消耗全部电荷
    if (ctx->special_index == 3 && ctx->is_last_hit) {
        int charges = skill_count_buffs(tp, "impair_charge");
        if (charges > 0) {
            ctx->modified_damage *= (1.0f + 0.02f * (float)charges);
            skill_consume_buff(tp, "impair_charge", 99);
            skill_apply_buff_dur(ap, "megatron_rotf_sp3_crit_damage", 2.0f);
            skill_log("MEGATRON_ROTF: P%d SP3 lastHit consumed %d impair charges (+%.0f%% crit dmg)",
                      ap, charges, (float)charges * 2.0f);
        }
    }

    // 5. 重击出暴击：消耗全部伤害电荷，每层 +2% 暴击伤害
    if (ctx->is_heavy && ctx->is_crit) {
        int charges = skill_count_buffs(tp, "impair_charge");
        if (charges > 0) {
            ctx->modified_damage *= (1.0f + 0.02f * (float)charges);
            skill_consume_buff(tp, "impair_charge", 99);
            skill_apply_buff_dur(ap, "megatron_rotf_heavy_crit_dmg", 1.5f);
            skill_log("MEGATRON_ROTF: P%d heavy crit consumed %d impair charges", ap, charges);
        }
    }
}

BotSkillModule g_module_megatron_rotf = {
    .bot_prefix         = "megatron_cin_rotf",
    .display_name_zh    = "电影威震天",
    .on_hit_connected   = megatron_rotf_on_hit_connected,
    .on_test_roll       = megatron_rotf_on_test_roll,
    .on_crit_chance_mod = megatron_rotf_on_crit_chance_mod,
    .on_attack_start    = megatron_rotf_on_attack_start,
    .on_attack_ended    = megatron_rotf_on_attack_ended,
    .on_special_state   = megatron_rotf_on_special_state,
    .on_simulation_tick = megatron_rotf_on_simulation_tick,
    .on_fight_reset     = megatron_rotf_on_fight_reset,
    .on_filter_damage   = megatron_rotf_on_filter_damage,
};

#include "../skill_types.h"
#include "../skill_env.h"
#include <string.h>

// ===========================================================================
// 天火 (Jetfire GS Leader 2014) 技能模块
// Bot ID: jetfire_gs_leader2014
// ===========================================================================
// 1. [2656] 被动：招架护盾 (Parry Shield)
//    - 最接近状态格挡普通远程/远程重击：100% 原始攻击力反弹 (1.2s 连射反弹窗口)
//    - 最接近状态格挡普通近战：完全免伤，对手眩晕 1 秒
// 2. [2657] 被动：能量充能 (Energy Charge)
//    - 每次成功招架 +1 层（上限 10 层，紫色无倒计时），每层提升能量功率 5%
// 3. [2658] 被动：重击震击 — 命中消耗 1 层充能施加 4s 90% ATK 震击
// 4. [2666] 觉醒：损害控制 — HP < 75% 时按住格挡每 1 秒消耗 1 层充能在 0.5s 内修复 6% 最大生命
// 5. [2667/2683] SP1：消耗全部充能得 20s 远程增益(+20%射速, 每层+20%射伤)；消耗>=5层末击锁能 8s
// 6. [2684/2685] SP2：消耗全部充能得 20s 护盾(每层减伤 8%)；消耗>=5层末击阻止修复 15s
// 7. [2681/2682] SP3：消耗全部充能转化为同等层数震击(每层 4s 45% ATK)；技能结束后获得 3 层充能
// ===========================================================================

#define JETFIRE_PARRY_WINDOW_MS     380
#define JETFIRE_SHIELD_DURATION_MS  1200

static int      s_jetfire_energy_charges[2]   = {0, 0};
static uint64_t s_jetfire_shield_expire_ms[2] = {0, 0};
static int      s_blocking[2]                 = {0, 0};
static uint64_t s_block_repair_next_ms[2]     = {0, 0};
static int      s_sp_consumed_charges[2]      = {0, 0};
static int      s_sp3_shock_done[2]           = {0, 0};
static int      s_in_internal_charge_add[2]   = {0, 0};

static int is_jetfire(const char* bid) {
    return bid && strstr(bid, "jetfire") != NULL;
}

static void jetfire_add_energy_charge(int tp) {
    if (tp < 0 || tp >= 2) return;
    if (s_jetfire_energy_charges[tp] < 10) {
        s_jetfire_energy_charges[tp]++;
        s_in_internal_charge_add[tp] = 1;
        skill_apply_buff_dur(tp, "jetfire_energy_charge", -1.0f);
        s_in_internal_charge_add[tp] = 0;
        skill_log("JETFIRE: Gained Energy Charge on P%d! Now %d/10 stacks (+%d%% Power Rate)",
                  tp, s_jetfire_energy_charges[tp], s_jetfire_energy_charges[tp] * 5);
    }
}

static void jetfire_on_buff_applied(SkillBuffAppliedContext* ctx) {
    if (!ctx || !ctx->modifier_id) return;
    int tp = ctx->target_player_index;
    if (tp < 0 || tp >= 2 || !is_jetfire(ctx->target_bot_id)) return;
    if (strstr(ctx->modifier_id, "jetfire_energy_charge") != NULL && !s_in_internal_charge_add[tp]) {
        if (s_jetfire_energy_charges[tp] < 10) {
            s_jetfire_energy_charges[tp]++;
        }
    }
}

static int jetfire_consume_all_charges(int p) {
    if (p < 0 || p >= 2) return 0;
    int n = s_jetfire_energy_charges[p];
    if (n > 0) {
        s_jetfire_energy_charges[p] = 0;
        skill_consume_buff(p, "jetfire_energy_charge", 99);
    }
    return n;
}

static void jetfire_on_block_state(int player_index, int entered) {
    if (player_index < 0 || player_index >= 2) return;
    if (!is_jetfire(skill_get_bot_id(player_index))) return;
    s_blocking[player_index] = entered ? 1 : 0;
    if (entered) {
        s_block_repair_next_ms[player_index] = skill_now_ms() + 1000ULL;
    } else {
        s_block_repair_next_ms[player_index] = 0;
    }
}

static void jetfire_on_simulation_tick(uint64_t now_ms) {
    for (int p = 0; p < 2; p++) {
        if (!is_jetfire(skill_get_bot_id(p))) continue;
        if (s_blocking[p] && s_block_repair_next_ms[p] > 0 && now_ms >= s_block_repair_next_ms[p]) {
            s_block_repair_next_ms[p] = now_ms + 1000ULL;
            float hp_ratio = skill_get_hp_ratio(p);
            if (hp_ratio > 0.0f && hp_ratio < 0.75f && s_jetfire_energy_charges[p] > 0) {
                s_jetfire_energy_charges[p]--;
                skill_consume_buff(p, "jetfire_energy_charge", 1);
                skill_apply_buff_dur(p, "jetfire_sig_repair", 0.5f);
#ifndef __ANDROID__
                skill_heal(p, skill_get_max_hp(p) * 0.06f);
#endif
                skill_overlay("[%s] 损害控制！修复 6%% 最大生命值！(剩余充能 %d)",
                              p == 0 ? "天火" : "敌方天火", s_jetfire_energy_charges[p]);
                skill_log("JETFIRE_DAMAGE_CONTROL: P%d held block -> repaired 6%% MaxHP (rem_charges=%d)",
                          p, s_jetfire_energy_charges[p]);
            }
        }
    }
}

static void jetfire_on_special_state(int player_index, int sp_level, int entered) {
    if (player_index < 0 || player_index >= 2) return;
    if (!is_jetfire(skill_get_bot_id(player_index))) return;

    if (entered) {
        if (sp_level == 1) {
            int n = jetfire_consume_all_charges(player_index);
            s_sp_consumed_charges[player_index] = n;
            float dmg_bonus = 0.20f * (float)n;
            skill_set_ranged_boost(player_index, 20000ULL, dmg_bonus, 0.20f);
            skill_apply_buff_dur(player_index, "jetfire_sp1_ranged_buff", 20.0f);
            skill_overlay("[%s] SP1 消耗 %d 层充能！远程伤害+%d%% 射速+20%% (20秒)",
                          player_index == 0 ? "天火" : "敌方天火", n, n * 20);
            skill_log("JETFIRE_SP1: P%d consumed %d charges -> ranged +%.0f%% dmg, +20%% spd (20s)",
                      player_index, n, dmg_bonus * 100.0f);
        } else if (sp_level == 2) {
            int n = jetfire_consume_all_charges(player_index);
            s_sp_consumed_charges[player_index] = n;
            for (int k = 0; k < n; k++) {
                skill_apply_buff_dur(player_index, "jetfire_sp2_shield", 20.0f);
            }
            skill_overlay("[%s] SP2 消耗 %d 层充能！展开 %d%% 减伤护盾 (20秒)",
                          player_index == 0 ? "天火" : "敌方天火", n, n * 8);
            skill_log("JETFIRE_SP2: P%d consumed %d charges -> %d shield stacks (-%d%% dmg, 20s)",
                      player_index, n, n, n * 8);
        } else if (sp_level == 3) {
            int n = jetfire_consume_all_charges(player_index);
            s_sp_consumed_charges[player_index] = n;
            s_sp3_shock_done[player_index] = 0;
            skill_log("JETFIRE_SP3: P%d started SP3, consumed %d charges for shock conversion",
                      player_index, n);
        }
    } else {
        if (sp_level == 3) {
            for (int k = 0; k < 3; k++) {
                jetfire_add_energy_charge(player_index);
            }
            skill_overlay("[%s] SP3 结束！获得 3 层能量充能 (%d/10)",
                          player_index == 0 ? "天火" : "敌方天火", s_jetfire_energy_charges[player_index]);
            skill_log("JETFIRE_SP3: P%d ended -> granted 3 energy charges (now=%d)",
                      player_index, s_jetfire_energy_charges[player_index]);
        }
    }
}

static int jetfire_on_reflect_proj(int player_index, float* out_reflect_mod) {
    if (player_index < 0 || player_index >= 2 || !out_reflect_mod) return 0;
    uint64_t now_ms = skill_now_ms();
    uint64_t block_start = skill_get_block_enter_ms(player_index);
    uint64_t held_ms = (block_start > 0 && now_ms >= block_start) ? (now_ms - block_start) : 999999;

    bool is_fresh_parry = (block_start > 0 && held_ms <= JETFIRE_PARRY_WINDOW_MS);
    bool is_shield_active = (now_ms <= s_jetfire_shield_expire_ms[player_index]);

    if (is_fresh_parry || is_shield_active) {
        if (!is_shield_active) {
            s_jetfire_shield_expire_ms[player_index] = now_ms + JETFIRE_SHIELD_DURATION_MS;
            skill_apply_buff_dur(player_index, "jetfire_parry_shield", 1.2f);
            jetfire_add_energy_charge(player_index);
            skill_overlay("[%s] 招架护盾展开！反弹远程攻击！能量充能 (%d/10层，能量功率 +%d%%)",
                          player_index == 0 ? "天火" : "敌方天火",
                          s_jetfire_energy_charges[player_index],
                          s_jetfire_energy_charges[player_index] * 5);
        }
        skill_log("JETFIRE: Projectile reflected on P%d! held_ms=%llu, charges=%d",
                  player_index, (unsigned long long)held_ms, s_jetfire_energy_charges[player_index]);
        *out_reflect_mod = 1.0f;
        return 1;
    }
    return 0;
}

static void jetfire_on_hit_connected(SkillHitContext* ctx) {
    if (!ctx) return;
    uint64_t now_ms = skill_now_ms();

    // 一、天火作为受击/防御方 (Defender)
    if (is_jetfire(ctx->target_bot_id)) {
        int tp = ctx->target_player_index;
        int ap = ctx->attacker_player_index;

#ifndef __ANDROID__
        int shd = skill_count_buffs(tp, "jetfire_sp2_shield");
        if (shd > 0) {
            float dr = 0.08f * (float)shd;
            if (dr > 0.80f) dr = 0.80f;
            ctx->modified_damage *= (1.0f - dr);
        }
#endif

        if (ctx->is_blocked) {
            uint64_t block_start = skill_get_block_enter_ms(tp);
            uint64_t held_ms = (block_start > 0 && now_ms >= block_start) ? (now_ms - block_start) : 999999;
            bool is_fresh_parry = (held_ms <= JETFIRE_PARRY_WINDOW_MS);
            bool is_shield_active = (now_ms <= s_jetfire_shield_expire_ms[tp]);

            if (!ctx->is_ranged && ctx->special_index == 0) {
                if (is_fresh_parry) {
                    ctx->modified_damage = 0.0f;
                    skill_apply_buff_dur(tp, "jetfire_parry_shield", 1.2f);
                    skill_stun_player(ap, 1.0f);
                    jetfire_add_energy_charge(tp);
                    skill_overlay("[%s] 完美近战招架！完全免伤，击晕对手1秒！能量充能 (%d/10层)",
                                  tp == 0 ? "天火" : "敌方天火",
                                  s_jetfire_energy_charges[tp]);
                    skill_log("JETFIRE: Melee parry on P%d! Absorbed hit from P%d, stunned 1.0s, charges=%d",
                              tp, ap, s_jetfire_energy_charges[tp]);
                }
            } else if (ctx->is_ranged) {
                if (is_fresh_parry || is_shield_active) {
                    if (!is_shield_active) {
                        s_jetfire_shield_expire_ms[tp] = now_ms + JETFIRE_SHIELD_DURATION_MS;
                        skill_apply_buff_dur(tp, "jetfire_parry_shield", 1.2f);
                        jetfire_add_energy_charge(tp);
                    }
                    float reflect_dmg = ctx->base_damage;
                    ctx->modified_damage = 0.0f;
                    skill_deal_damage(ap, reflect_dmg);
                    skill_overlay("[%s] 招架护盾反弹！反伤 %.0f 点！",
                                  tp == 0 ? "天火" : "敌方天火", reflect_dmg);
                    skill_log("JETFIRE: Fallback reflected %.1f ranged damage to P%d", reflect_dmg, ap);
                }
            }
        } else {
            s_jetfire_shield_expire_ms[tp] = 0;
            skill_consume_buff(tp, "jetfire_parry_shield", 99);
        }
    }

    // 二、天火作为攻击方 (Attacker)
    if (is_jetfire(ctx->attacker_bot_id)) {
        int ap = ctx->attacker_player_index;
        int tp = ctx->target_player_index;

        // [2658] 被动：重击命中消耗 1 层充能对对手施加 4s 90% ATK 震击
        if (ctx->is_heavy && !ctx->is_blocked && s_jetfire_energy_charges[ap] > 0) {
            s_jetfire_energy_charges[ap]--;
            skill_consume_buff(ap, "jetfire_energy_charge", 1);
            skill_apply_buff_dur(tp, "jetfire_heavy_shock", 4.0f);
            skill_overlay("[%s] 重击消耗充能！施加震击！(剩余 %d/10层)",
                          ap == 0 ? "天火" : "敌方天火", s_jetfire_energy_charges[ap]);
            skill_log("JETFIRE: Heavy hit connected! Consumed 1 charge (rem=%d), applied shock to opponent P%d",
                      s_jetfire_energy_charges[ap], tp);
        }

        // SP1 末击：消耗 >= 5 层充能时施加 8 秒能量锁定
        if (ctx->special_index == 1 && ctx->is_last_hit && !ctx->is_blocked) {
            if (s_sp_consumed_charges[ap] >= 5) {
                skill_apply_buff_dur(tp, "jetfire_sp1_power_lock", 8.0f);
                skill_set_power_lock(tp, 8000ULL);
                skill_overlay("[%s] SP1 能量锁定 P%d (8秒)！",
                              ap == 0 ? "天火" : "敌方天火", tp);
                skill_log("JETFIRE_SP1: P%d consumed=%d >=5 -> Power Lock (8.0s) on P%d",
                          ap, s_sp_consumed_charges[ap], tp);
            }
        }

        // SP2 末击：消耗 >= 5 层充能时施加 15 秒修复阻止
        if (ctx->special_index == 2 && ctx->is_last_hit && !ctx->is_blocked) {
            if (s_sp_consumed_charges[ap] >= 5) {
                skill_apply_buff_dur(tp, "jetfire_sp2_heal_block", 15.0f);
                skill_overlay("[%s] SP2 修复阻止 P%d (15秒)！",
                              ap == 0 ? "天火" : "敌方天火", tp);
                skill_log("JETFIRE_SP2: P%d consumed=%d >=5 -> Repair Block (15.0s) on P%d",
                          ap, s_sp_consumed_charges[ap], tp);
            }
        }

        // SP3 末击：将消耗的充能转化为同等层数震击 (4s 45% ATK/层)
        if (ctx->special_index == 3 && ctx->is_last_hit && !s_sp3_shock_done[ap]) {
            s_sp3_shock_done[ap] = 1;
            int n = s_sp_consumed_charges[ap];
            for (int i = 0; i < n; i++) {
                skill_apply_buff_dur(tp, "jetfire_sp3_shock", 4.0f);
            }
            if (n > 0) {
                skill_overlay("[%s] SP3 转化 %d 层震击！",
                              ap == 0 ? "天火" : "敌方天火", n);
            }
            skill_log("JETFIRE_SP3: P%d converted %d charges into shock stacks on P%d",
                      ap, n, tp);
        }
    }
}

static int jetfire_on_power_gain_rate(int player_index, float* out_mult) {
    if (player_index < 0 || player_index >= 2 || !out_mult) return 0;
    if (!is_jetfire(skill_get_bot_id(player_index))) return 0;
    int stacks = s_jetfire_energy_charges[player_index];
    if (stacks > 0) {
        *out_mult = 1.0f + (0.05f * (float)stacks);
        return 1;
    }
    return 0;
}

static void jetfire_on_fight_reset(int player_index) {
    if (player_index >= 0 && player_index < 2) {
        s_jetfire_energy_charges[player_index] = 0;
        s_jetfire_shield_expire_ms[player_index] = 0;
        s_blocking[player_index] = 0;
        s_block_repair_next_ms[player_index] = 0;
        s_sp_consumed_charges[player_index] = 0;
        s_sp3_shock_done[player_index] = 0;
    }
}

BotSkillModule g_module_jetfire = {
    .bot_prefix          = "jetfire",
    .display_name_zh     = "天火",
    .on_hit_connected    = jetfire_on_hit_connected,
    .on_buff_applied     = jetfire_on_buff_applied,
    .on_block_state      = jetfire_on_block_state,
    .on_simulation_tick  = jetfire_on_simulation_tick,
    .on_special_state    = jetfire_on_special_state,
    .on_power_gain_rate  = jetfire_on_power_gain_rate,
    .on_reflect_proj     = jetfire_on_reflect_proj,
    .on_fight_reset      = jetfire_on_fight_reset,
};

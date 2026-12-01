#include "../skill_types.h"
#include "../skill_env.h"
#include <string.h>

// ===========================================================================
// 震荡波 (Shockwave) 技能模块
// Bot ID: shockwave_gs | 职业: 科技系 (Tech)
// ===========================================================================
// 1. [被动 - 能量充能 (Energy Charge)]
//    - 格挡远程能量攻击 (排除漂移/反冲/雷震物理远程) 获得 1 层充能 (6s，最多 3 层)
//    - 充能数 < 3 时，格挡远程能量攻击承受 0 伤害
// 2. [觉醒技 - 回溯 (Undo)]
//    - 每充满一格能量有 35% 概率激活回溯 (4s 灰色图标)，结束时立即修复期间受到的全部伤害
// 3. [被动 - 震击与伴随能量流失]
//    - 普通远程命中：若有充能，消耗 1 层，施加 1 层 85% ATK 4s 震击 (无充能不触发)
//    - 重击命中：每层充能施加 1 层 85% ATK 4s 震击 (不消耗充能，无充能不触发)
//    - 震击同时触发能量流失 (每秒 -0.87% 最大能量，持续 4s；若震击被净化则提前停止)
// 4. [SP1] 发动时获 3 层充能 (6s)；末击按充能层数施加震击 + 能量流失
// 5. [SP2] 技能期间 100% 护甲穿透；发动获 3 层充能 (6s)；末击施加 6.5s 阻止修复
// 6. [SP3] 发动时获 5 层充能 (7s)；末击按充能层数施加震击 + 能量流失，并施加 11s 阻止修复
// ===========================================================================

#define MAX_ENERGY_CHARGES 10

static uint64_t s_charge_exp[2][MAX_ENERGY_CHARGES];
static int      s_charge_cnt[2]      = {0, 0};
static int      s_last_mana_bars[2]  = {0, 0};
static int      s_undo_active[2]     = {0, 0};
static uint64_t s_undo_end_ms[2]     = {0, 0};
static float    s_undo_prev_hp[2]    = {0.0f, 0.0f};
static float    s_undo_dmg_taken[2]  = {0.0f, 0.0f};

static int is_physical_ranged_attacker(const char* bid) {
    if (!bid) return 0;
    return (strstr(bid, "drift") != NULL ||
            strstr(bid, "kickback") != NULL ||
            strstr(bid, "ramjet") != NULL);
}

static void shockwave_prune_charges(int p, uint64_t now_ms) {
    int write_idx = 0;
    for (int i = 0; i < s_charge_cnt[p]; i++) {
        if (s_charge_exp[p][i] > now_ms) {
            s_charge_exp[p][write_idx++] = s_charge_exp[p][i];
        }
    }
    s_charge_cnt[p] = write_idx;
}

static void shockwave_add_charges(int p, int count, uint64_t dur_ms, int cap, const char* reason) {
    uint64_t now_ms = skill_now_ms();
    shockwave_prune_charges(p, now_ms);
    int added = 0;
    float dur_s = (float)dur_ms / 1000.0f;
    for (int i = 0; i < count; i++) {
        if (s_charge_cnt[p] >= cap || s_charge_cnt[p] >= MAX_ENERGY_CHARGES) break;
        s_charge_exp[p][s_charge_cnt[p]++] = now_ms + dur_ms;
        skill_apply_buff_dur(p, "shockwave_block_energy_charge", dur_s);
        added++;
    }
    if (added > 0) {
        skill_overlay("[%s] 能量充能 +%d (当前%d层)", p == 0 ? "震荡波" : "敌方震荡波", added, s_charge_cnt[p]);
        skill_log("SHOCKWAVE_CHARGE_ADD: P%d +%d -> total=%d (%s)", p, added, s_charge_cnt[p], reason);
    }
}

static int shockwave_consume_one_charge(int p) {
    uint64_t now_ms = skill_now_ms();
    shockwave_prune_charges(p, now_ms);
    if (s_charge_cnt[p] <= 0) return 0;
    for (int i = 1; i < s_charge_cnt[p]; i++) {
        s_charge_exp[p][i - 1] = s_charge_exp[p][i];
    }
    s_charge_cnt[p]--;
    skill_consume_buff(p, "shockwave_block_energy_charge", 1);
    skill_log("SHOCKWAVE_CHARGE_USE: P%d consumed 1 charge -> remaining=%d", p, s_charge_cnt[p]);
    return 1;
}

static void shockwave_apply_shock_and_leak(int ap, int tp, const char* mod_id, int stacks) {
    if (stacks <= 0) return;
    for (int i = 0; i < stacks; i++) {
        skill_apply_buff_dur(tp, mod_id, 4.0f);
    }
    skill_apply_buff_dur(tp, "shockwave_shock_power_leak", 4.0f);
    skill_set_power_leak(tp, 4000, 0.00052f);
    skill_overlay("[%s] 施加%d层震击与能量流失！", ap == 0 ? "震荡波" : "敌方震荡波", stacks);
    skill_log("SHOCKWAVE_SHOCK: P%d applied %d stack(s) of %s + power_leak to P%d", ap, stacks, mod_id, tp);
}

static void shockwave_on_fight_reset(int player_index) {
    if (player_index < 0 || player_index >= 2) return;
    s_charge_cnt[player_index]     = 0;
    s_last_mana_bars[player_index] = 0;
    s_undo_active[player_index]    = 0;
    s_undo_end_ms[player_index]    = 0;
    s_undo_prev_hp[player_index]   = 0.0f;
    s_undo_dmg_taken[player_index] = 0.0f;
    skill_consume_buff(player_index, "shockwave_block_energy_charge", 99);
    skill_consume_buff(player_index, "shockwave_sig_undo", 99);
    skill_consume_buff(player_index, "shockwave_sp2_pierce", 99);
}

static void shockwave_on_simulation_tick(uint64_t now_ms) {
    for (int p = 0; p < 2; p++) {
        const char* bid = skill_get_bot_id(p);
        if (!bid || strstr(bid, "shockwave") == NULL) continue;

        shockwave_prune_charges(p, now_ms);

        // 1. 觉醒技「回溯」伤害追踪与倒计时结束回血
        if (s_undo_active[p]) {
            float cur_hp = skill_get_hp(p);
            if (cur_hp < s_undo_prev_hp[p]) {
                s_undo_dmg_taken[p] += (s_undo_prev_hp[p] - cur_hp);
            }
            s_undo_prev_hp[p] = cur_hp;

            if (now_ms >= s_undo_end_ms[p]) {
                float heal_amt = s_undo_dmg_taken[p];
                s_undo_active[p] = 0;
                s_undo_dmg_taken[p] = 0.0f;
                skill_consume_buff(p, "shockwave_sig_undo", 99);
                if (heal_amt > 0.0f) {
                    skill_heal(p, heal_amt);
                    skill_overlay("[%s] 回溯结算！恢复 %.0f 点生命！",
                                  p == 0 ? "震荡波" : "敌方震荡波", heal_amt);
                } else {
                    skill_overlay("[%s] 回溯结束！", p == 0 ? "震荡波" : "敌方震荡波");
                }
                skill_log("SHOCKWAVE_UNDO_HEAL: P%d healed %.1f HP", p, heal_amt);
            }
        }

        // 2. 检测跨越整格能量触发回溯 (35%概率)
        int cur_bars = (int)(skill_get_mana(p) + 0.001f);
        if (cur_bars > s_last_mana_bars[p] && cur_bars >= 1 && !s_undo_active[p]) {
            if (skill_random_float() < 0.35f) {
                s_undo_active[p] = 1;
                s_undo_end_ms[p] = now_ms + 4000;
                s_undo_prev_hp[p] = skill_get_hp(p);
                s_undo_dmg_taken[p] = 0.0f;
                skill_apply_buff_dur(p, "shockwave_sig_undo", 4.0f);
                skill_overlay("[%s] 激活回溯！(4.0s)", p == 0 ? "震荡波" : "敌方震荡波");
                skill_log("SHOCKWAVE_UNDO_START: P%d crossed bar %d -> 4s undo", p, cur_bars);
            }
        }
        s_last_mana_bars[p] = cur_bars;

        // 3. 若对手身上的震击已被净化，同步停止伴随的能量流失
        int opp = (p == 0) ? 1 : 0;
        if (skill_has_buff(opp, "shockwave_shock_power_leak") &&
            !skill_has_buff(opp, "shockwave_heavy_shock") &&
            !skill_has_buff(opp, "shockwave_ranged_shock") &&
            !skill_has_buff(opp, "shockwave_sp1_shock") &&
            !skill_has_buff(opp, "shockwave_sp3_shock")) {
            skill_consume_buff(opp, "shockwave_shock_power_leak", 99);
            skill_set_power_leak(opp, 0, 0.0f);
        }
    }
}

static void shockwave_on_special_state(int player_index, int sp_level, int entered) {
    if (player_index < 0 || player_index >= 2) return;
    const char* bid = skill_get_bot_id(player_index);
    if (!bid || strstr(bid, "shockwave") == NULL) return;

    if (entered) {
        if (sp_level == 1) {
            shockwave_add_charges(player_index, 3, 6000, MAX_ENERGY_CHARGES, "sp1_activate");
        } else if (sp_level == 2) {
            shockwave_add_charges(player_index, 3, 6000, MAX_ENERGY_CHARGES, "sp2_activate");
        } else if (sp_level == 3) {
            shockwave_add_charges(player_index, 5, 7000, MAX_ENERGY_CHARGES, "sp3_activate");
        }
    } else if (sp_level == 2) {
        skill_consume_buff(player_index, "shockwave_sp2_pierce", 99);
    }
}

static void shockwave_on_hit_connected(SkillHitContext* ctx) {
    if (!ctx) return;
    uint64_t now_ms = skill_now_ms();

    // 1. 震荡波作为攻击方
    if (ctx->attacker_bot_id && strstr(ctx->attacker_bot_id, "shockwave") != NULL) {
        int ap = ctx->attacker_player_index;
        int tp = ctx->target_player_index;
        shockwave_prune_charges(ap, now_ms);

        if (!ctx->is_blocked) {
            // a) 普通远程命中：有充能则消耗 1 层，施加 1 层震击 + 能量流失
            if (ctx->is_ranged && ctx->special_index == 0) {
                if (shockwave_consume_one_charge(ap)) {
                    shockwave_apply_shock_and_leak(ap, tp, "shockwave_ranged_shock", 1);
                }
            }
            // b) 重击命中：每层充能施加 1 层震击 + 能量流失 (不消耗充能)
            else if (ctx->is_heavy) {
                int n = s_charge_cnt[ap];
                if (n > 0) {
                    shockwave_apply_shock_and_leak(ap, tp, "shockwave_heavy_shock", n);
                }
            }
            // c) SP1 末击：每层充能施加 1 层震击 + 能量流失
            else if (ctx->special_index == 1 && ctx->is_last_hit) {
                int n = s_charge_cnt[ap];
                if (n > 0) {
                    shockwave_apply_shock_and_leak(ap, tp, "shockwave_sp1_shock", n);
                }
            }
            // d) SP2 末击：施加 6.5s 阻止修复
            else if (ctx->special_index == 2 && ctx->is_last_hit) {
                skill_apply_buff_dur(tp, "shockwave_sp2_repair_block", 6.5f);
                skill_log("SHOCKWAVE_SP2_HEAL_BLOCK: P%d applied 6.5s repair block on P%d", ap, tp);
            }
            // e) SP3 末击：每层充能施加 1 层震击 + 能量流失，并施加 11s 阻止修复
            else if (ctx->special_index == 3 && ctx->is_last_hit) {
                int n = s_charge_cnt[ap];
                if (n > 0) {
                    shockwave_apply_shock_and_leak(ap, tp, "shockwave_sp3_shock", n);
                }
                skill_apply_buff_dur(tp, "shockwave_sp3_repair_block", 11.0f);
                skill_log("SHOCKWAVE_SP3: P%d applied %d shock + 11s repair block on P%d", ap, n, tp);
            }
        }
    }

    // 2. 震荡波作为受击/防御方：格挡远程能量攻击
    if (ctx->target_bot_id && strstr(ctx->target_bot_id, "shockwave") != NULL) {
        int tp = ctx->target_player_index;
        shockwave_prune_charges(tp, now_ms);

        if (ctx->is_blocked && ctx->is_ranged && !is_physical_ranged_attacker(ctx->attacker_bot_id)) {
            if (s_charge_cnt[tp] < 3) {
                ctx->modified_damage = 0.0f;
                skill_overlay("[%s] 零伤格挡能量弹并获得充能！", tp == 0 ? "震荡波" : "敌方震荡波");
                skill_log("SHOCKWAVE_BLOCK_ABSORB: P%d blocked energy ranged for 0 dmg (charges=%d)",
                          tp, s_charge_cnt[tp]);
                shockwave_add_charges(tp, 1, 6000, 3, "block_ranged_energy");
            }
        }
    }
}

BotSkillModule g_module_shockwave = {
    .bot_prefix         = "shockwave",
    .display_name_zh    = "震荡波",
    .on_hit_connected   = shockwave_on_hit_connected,
    .on_fight_reset     = shockwave_on_fight_reset,
    .on_simulation_tick = shockwave_on_simulation_tick,
    .on_special_state   = shockwave_on_special_state,
};

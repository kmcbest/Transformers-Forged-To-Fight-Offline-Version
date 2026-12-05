#include "../skill_types.h"
#include "../skill_env.h"
#include <string.h>

// ===========================================================================
// 闹翻天 (Skywarp) 技能模块
// Bot ID: skywarp_gs_leader2015 | 职业: 战术系 (Tactician)
// ===========================================================================
// 1. [觉醒技 - 闪避 (Cut and Run)]
//    - 受攻击时若有传送充能，70% 几率闪避对手 SP1 或 SP2 攻击，消耗 1 层传送充能
// 2. [被动 - 传送充能 (Teleport Charge)]
//    - 每 8 秒获得 1 层传送充能，最大 3 层
//    - 受到暴击时 25% 概率丢失 1 层 (受到战士系暴击时 50% 概率)
//    - 成功闪避一次特殊攻击获得 1 层传送充能 (多段特攻只算一次)
// 3. [被动 - 传送攻击 (Teleport Attack)]
//    - 拥有传送充能时，SP1 和 SP2 变为传送攻击：
//      * 暴击率 +27%
//      * 不可防御
//      * 50% 概率施加 8 秒能量锁定
//      * 100% 概率净化所有震击减益
// 4. [SP1 - 能量燃烧 (Power Burn)]
//    - 9 秒能量燃烧状态期间，普通远程和远程重击命中或被防扣除对手最大能量的 8% (0.24 格)
// 5. [SP2 - 修复阻止 (Repair Block)]
//    - 最后一击命中 100% 施加 12 秒修复阻止
// 6. [SP3 - 能量窃取 & 能量涌动]
//    - 窃取对手最大能量的 50% (1.50 格)
//    - 若窃取后对手能量为 0，获得永久能量涌动 (+15% 能量功率，上限 1 层)
// ===========================================================================

static int      s_charges[2]          = {0, 0};
static uint64_t s_last_charge_ms[2]   = {0, 0};
static int      s_teleport_active[2]  = {0, 0};
static uint64_t s_last_evade_sp_ms[2] = {0, 0};
static int      s_power_flow_done[2]  = {0, 0};

static void skywarp_add_charge(int p, const char* reason) {
    if (p < 0 || p >= 2) return;
    if (s_charges[p] < 3) {
        s_charges[p]++;
        skill_apply_buff(p, "skywarp_teleport_charge_start");
        skill_overlay("[%s] 获得传送充能 (%d/3层)", p == 0 ? "闹翻天" : "敌方闹翻天", s_charges[p]);
        skill_log("SKYWARP_CHARGE_ADD: P%d charges=%d (%s)", p, s_charges[p], reason);
    }
}

static void skywarp_lose_charge(int p, const char* reason) {
    if (p < 0 || p >= 2) return;
    if (s_charges[p] > 0) {
        s_charges[p]--;
        skill_consume_buff(p, "skywarp_teleport_charge_start", 1);
        skill_overlay("[%s] 消耗/丢失传送充能 (剩余%d层)", p == 0 ? "闹翻天" : "敌方闹翻天", s_charges[p]);
        skill_log("SKYWARP_CHARGE_LOSE: P%d charges=%d (%s)", p, s_charges[p], reason);
    }
}

static void skywarp_on_fight_reset(int player_index) {
    if (player_index < 0 || player_index >= 2) return;
    s_charges[player_index]          = 0;
    s_last_charge_ms[player_index]   = skill_now_ms();
    s_teleport_active[player_index]  = 0;
    s_last_evade_sp_ms[player_index] = 0;
    s_power_flow_done[player_index]  = 0;
    skill_consume_buff(player_index, "skywarp_teleport_charge_start", 99);
    skill_consume_buff(player_index, "skywarp_teleport_crit_rate", 99);
    skill_consume_buff(player_index, "skywarp_teleport_unblockable", 99);
    skill_consume_buff(player_index, "skywarp_sp1_burn_state", 99);
    skill_consume_buff(player_index, "skywarp_sp3_power_flow", 99);
}

static void skywarp_on_simulation_tick(uint64_t now_ms) {
    for (int p = 0; p < 2; p++) {
        const char* bid = skill_get_bot_id(p);
        if (!bid || strstr(bid, "skywarp") == NULL) continue;

        if (s_last_charge_ms[p] == 0) {
            s_last_charge_ms[p] = now_ms;
        }
        if (now_ms >= s_last_charge_ms[p] + 8000) {
            s_last_charge_ms[p] = now_ms;
            skywarp_add_charge(p, "8s_periodic");
        }
    }
}

static void skywarp_on_special_state(int player_index, int sp_level, int entered) {
    if (player_index < 0 || player_index >= 2) return;
    const char* bid = skill_get_bot_id(player_index);
    if (!bid || strstr(bid, "skywarp") == NULL) return;

    if (entered && (sp_level == 1 || sp_level == 2)) {
        if (s_charges[player_index] > 0) {
            s_teleport_active[player_index] = 1;
            skill_apply_buff_dur(player_index, "skywarp_teleport_crit_rate", 4.0f);
            skill_apply_buff_dur(player_index, "skywarp_teleport_unblockable", 4.0f);
            skill_consume_buff(player_index, "dmg_shock", 99);
            skill_apply_buff_dur(player_index, "skywarp_cleanse_shock", 0.5f);
            skill_overlay("[%s] 传送攻击！暴击+27% 不可防御 净化震击！",
                          player_index == 0 ? "闹翻天" : "敌方闹翻天");
            skill_log("SKYWARP_TELEPORT_ATK: P%d SP%d activated (charges=%d)",
                      player_index, sp_level, s_charges[player_index]);
        } else {
            s_teleport_active[player_index] = 0;
        }
    } else if (!entered) {
        if (s_teleport_active[player_index]) {
            s_teleport_active[player_index] = 0;
            skill_consume_buff(player_index, "skywarp_teleport_crit_rate", 99);
            skill_consume_buff(player_index, "skywarp_teleport_unblockable", 99);
        }
    }
}

static int skywarp_on_unblockable_check(int attacker_player_index, int* out_unblockable) {
    if (attacker_player_index < 0 || attacker_player_index >= 2 || !out_unblockable) return 0;
    const char* bid = skill_get_bot_id(attacker_player_index);
    if (!bid || strstr(bid, "skywarp") == NULL) return 0;

    if (s_teleport_active[attacker_player_index]) {
        *out_unblockable = 1;
        return 1;
    }
    return 0;
}

static int skywarp_on_crit_chance_mod(int player_index, int atk_level, float* out_bonus) {
    if (player_index < 0 || player_index >= 2 || !out_bonus) return 0;
    const char* bid = skill_get_bot_id(player_index);
    if (!bid || strstr(bid, "skywarp") == NULL) return 0;

    if (s_teleport_active[player_index] && (atk_level == 16 || atk_level == 32)) {
        *out_bonus = 0.27f;
        return 1;
    }
    return 0;
}

static void skywarp_on_hit_connected(SkillHitContext* ctx) {
    if (!ctx) return;

    // 1. 闹翻天作为攻击方
    if (ctx->attacker_bot_id && strstr(ctx->attacker_bot_id, "skywarp") != NULL) {
        int ap = ctx->attacker_player_index;
        int tp = ctx->target_player_index;

        // a) 传送攻击 50% 概率施加 8 秒能量锁定
        if (s_teleport_active[ap] && (ctx->special_index == 1 || ctx->special_index == 2)) {
            if (skill_random_float() < 0.50f) {
                skill_apply_buff_dur(tp, "skywarp_teleport_power_lock", 8.0f);
                skill_log("SKYWARP_TELEPORT_LOCK: P%d applied power lock on P%d", ap, tp);
            }
        }

        // b) SP1 能量燃烧状态期间：普通远程或远程重击命中/被防扣除对手最大能量 8% (0.24 格)
        if ((ctx->action_type == 8 || ctx->action_type == 4) &&
            skill_has_buff(ap, "skywarp_sp1_burn_state")) {
            skill_add_mana(tp, -0.24f);
            skill_apply_buff_dur(tp, "skywarp_sp1_burn_drain", 0.5f);
            skill_overlay("[%s] 能量燃烧！扣除对手8%%最大能量！", ap == 0 ? "闹翻天" : "敌方闹翻天");
            skill_log("SKYWARP_SP1_BURN: P%d burned 0.24 mana on P%d", ap, tp);
        }

        // c) SP2 最后一击命中：100% 修复阻止 12 秒
        if (ctx->special_index == 2 && ctx->is_last_hit) {
            skill_apply_buff_dur(tp, "skywarp_sp2_repair_block", 12.0f);
            skill_log("SKYWARP_SP2_REPAIR_BLOCK: P%d applied 12s repair block on P%d", ap, tp);
        }

        // d) SP3 最后一击命中：窃取对手最大能量 50% (1.50 格)；若对手能量归零且未叠加过，获得永久能量涌动 (+15%)
        if (ctx->special_index == 3 && ctx->is_last_hit) {
            float before = skill_get_mana(tp);
            float steal = (before > 1.50f) ? 1.50f : before;
            skill_add_mana(tp, -1.50f);
            if (steal > 0.0f) {
                skill_add_mana(ap, steal);
            }
            skill_apply_buff_dur(tp, "skywarp_sp3_drain", 0.5f);
            skill_apply_buff_dur(ap, "skywarp_sp3_gain", 0.5f);

            if (skill_get_mana(tp) <= 0.01f && !s_power_flow_done[ap]) {
                s_power_flow_done[ap] = 1;
                skill_apply_buff(ap, "skywarp_sp3_power_flow");
                skill_overlay("[%s] 能量涌动！永久提升15%%能量功率！", ap == 0 ? "闹翻天" : "敌方闹翻天");
            }
            skill_log("SKYWARP_SP3_STEAL: P%d stole %.2f mana from P%d (after=%.2f)",
                      ap, steal, tp, skill_get_mana(tp));
        }
    }

    // 2. 闹翻天作为受击方：受到暴击有 25% 概率丢失 1 层传送充能 (战士系暴击 50%)
    if (ctx->target_bot_id && strstr(ctx->target_bot_id, "skywarp") != NULL) {
        int tp = ctx->target_player_index;
        int ap = ctx->attacker_player_index;
        if (ctx->is_crit && s_charges[tp] > 0) {
            int is_warr = ((skill_get_bot_class(ap) & BOT_CLASS_WARR) != 0);
            float lose_chance = is_warr ? 0.50f : 0.25f;
            if (skill_random_float() < lose_chance) {
                skywarp_lose_charge(tp, is_warr ? "crit_by_warr" : "crit");
            }
        }
    }
}

static int skywarp_on_evade_check(SkillEvadeContext* ctx, int* out_evade) {
    if (!ctx || !out_evade || !ctx->bot_id || strstr(ctx->bot_id, "skywarp") == NULL) return 0;
    int p = ctx->player_index;
    int opp = (p == 0) ? 1 : 0;
    if (p < 0 || p >= 2) return 0;

    // 觉醒技：拥有传送充能时，70% 几率闪避对手 SP1 或 SP2 攻击并消耗 1 层充能
    if (s_charges[p] > 0 && skill_is_special_attacking(opp)) {
        if (skill_random_float() < 0.70f) {
            *out_evade = 1;
            ctx->force_guaranteed = true;
            skywarp_lose_charge(p, "sig_cut_and_run");
            skill_overlay("[%s] 瞬移闪避特攻！", p == 0 ? "闹翻天" : "敌方闹翻天");
            return 1;
        }
    }
    return 0;
}

static void skywarp_on_evade_triggered(int evader_player_index, int is_ranged) {
    (void)is_ranged;
    if (evader_player_index < 0 || evader_player_index >= 2) return;
    const char* bid = skill_get_bot_id(evader_player_index);
    if (!bid || strstr(bid, "skywarp") == NULL) return;

    skill_apply_buff_dur(evader_player_index, "gp_evade_callout", 1.0f);
    skill_log("SKYWARP_EVADE_CALLOUT: P%d triggered green evade callout", evader_player_index);

    int opp = (evader_player_index == 0) ? 1 : 0;
    if (skill_is_special_attacking(opp)) {
        uint64_t now_ms = skill_now_ms();
        // 多段连击特殊技只算一次
        if (now_ms >= s_last_evade_sp_ms[evader_player_index] + 1500) {
            s_last_evade_sp_ms[evader_player_index] = now_ms;
            skywarp_add_charge(evader_player_index, "evade_special");
        }
    }
}

BotSkillModule g_module_skywarp = {
    .bot_prefix          = "skywarp",
    .display_name_zh     = "闹翻天",
    .on_hit_connected    = skywarp_on_hit_connected,
    .on_evade_check      = skywarp_on_evade_check,
    .on_evade_triggered  = skywarp_on_evade_triggered,
    .on_fight_reset      = skywarp_on_fight_reset,
    .on_simulation_tick  = skywarp_on_simulation_tick,
    .on_special_state    = skywarp_on_special_state,
    .on_crit_chance_mod  = skywarp_on_crit_chance_mod,
    .on_unblockable_check = skywarp_on_unblockable_check,
};

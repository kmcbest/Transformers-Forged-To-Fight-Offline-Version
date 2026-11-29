#include "../skill_types.h"
#include "../skill_env.h"
#include <string.h>

// ===========================================================================
// 雷震 (Bludgeon) 底层战斗技能模块
// Bot ID: bludgeon_gs_rd20
// 职业: 格斗系 (Warrior) | 阵营: 霸天虎 (Decepticon)
// ===========================================================================
// 1. [被动 - 重击启动刷新护甲]
//    - 重击启动时立即刷新雷震身上所有护甲增益 (bludgeon_crit_struck_armor) 的倒计时 (7.0秒)。
// 2. [觉醒 - 钢铠法] (Metallikato)
//    - 当雷震近战出招落空 (对手后滑/侧滑闪避挥空) 时，获得钢铠法暴伤强化 (+250% 暴伤)。
//    - 下一次暴击命中时立即消耗并造成毁天灭地的爆发伤害。
// ===========================================================================

static uint64_t s_bludgeon_last_attack_start_ms[2] = {0, 0};
static int s_bludgeon_attack_action_type[2] = {0, 0};
static int s_bludgeon_attack_connected[2] = {0, 0};

// 雷震出招回调
static void bludgeon_on_attack_start(int attacker_index, int action_type) {
    if (attacker_index < 0 || attacker_index >= 2) return;
    const char* bid = skill_get_bot_id(attacker_index);
    if (!bid || strstr(bid, "bludgeon") == NULL) return;

    uint64_t now_ms = skill_now_ms();

    // 1. 重击启动时立即刷新身上所有护甲增益倒计时 (保持原层数不额外叠层)
    int is_heavy = (action_type == 4 || action_type == 0x100 || action_type == 3);
    if (is_heavy) {
        int arm_cnt = skill_count_buffs(attacker_index, "bludgeon_crit_struck_armor");
        if (arm_cnt > 0) {
            skill_consume_buff(attacker_index, "bludgeon_crit_struck_armor", arm_cnt);
            for (int i = 0; i < arm_cnt; i++) {
                skill_apply_buff_dur(attacker_index, "bludgeon_crit_struck_armor", 7.0f);
            }
            skill_overlay("[%s] 极意霸斩！刷新 %d 层护甲增益倒计时！",
                          attacker_index == 0 ? "雷震" : "敌方雷震", arm_cnt);
            skill_log("BLUDGEON: P%d started Heavy Attack -> refreshed %d armor stack(s) duration (7.0s)",
                      attacker_index, arm_cnt);
        }
    }

    // 记录出招状态
    s_bludgeon_last_attack_start_ms[attacker_index] = now_ms;
    s_bludgeon_attack_action_type[attacker_index] = action_type;
    s_bludgeon_attack_connected[attacker_index] = 0;
}

// 命中连接
static void bludgeon_on_hit_connected(SkillHitContext* ctx) {
    if (!ctx) return;

    int ap = ctx->attacker_player_index;
    const char* atk_id = ctx->attacker_bot_id;

    if (atk_id && strstr(atk_id, "bludgeon") != NULL) {
        int tp = ctx->target_player_index;
        s_bludgeon_attack_connected[ap] = 1;

        if (!ctx->is_blocked) {
            // 1. 钢铠法消耗：下一次暴击命中时消耗 +250% 暴伤增益
            if (ctx->is_crit && skill_has_buff(ap, "bludgeon_metallikato_crit_dmg")) {
                skill_consume_buff(ap, "bludgeon_metallikato_crit_dmg", 1);
                skill_overlay("[%s] 钢铠法爆发！+250%%暴击斩击！", ap == 0 ? "雷震" : "敌方雷震");
                skill_log("BLUDGEON: Metallikato consumed on critical hit by P%d (+250%% crit damage proc)", ap);
            }

            // 2. 剑刃暴击流血 (二层收口 C 侧唯一判定)：
            //    SP1 全部 & SP2/SP3 除末击外 = 85%；其余暴击 (轻/中/重/远程/SP2&3末击) = 25%，5秒 120% ATK
            if (ctx->is_crit) {
                int is_sp_sword = (ctx->special_index == 1) ||
                                  ((ctx->special_index == 2 || ctx->special_index == 3) && !ctx->is_last_hit);
                float bleed_chance = is_sp_sword ? 0.85f : 0.25f;
                const char* bleed_mod = is_sp_sword ? "bludgeon_sp_crit_bleed" : "bludgeon_normal_crit_bleed";
                if (skill_random_float() < bleed_chance) {
                    skill_apply_buff_dur(tp, bleed_mod, 5.0f);
                    skill_log("BLUDGEON_CRIT_BLEED: P%d crit (sp=%d last=%d chance=%.2f) applied %s to P%d",
                              ap, ctx->special_index, ctx->is_last_hit ? 1 : 0, bleed_chance, bleed_mod, tp);
                }
            }

            // 3. 重击 19% 眩晕 1.5 秒
            if (ctx->is_heavy && skill_random_float() < 0.19f) {
                skill_stun_player(tp, 1.5f);
                skill_apply_buff_dur(tp, "bludgeon_heavy_stun", 1.5f);
                skill_log("BLUDGEON_HEAVY_STUN: P%d heavy stunned P%d for 1.5s", ap, tp);
            }

            // 4. SP1 末击：50% 几率施加 6 秒流血
            if (ctx->special_index == 1 && ctx->is_last_hit) {
                if (skill_random_float() < 0.50f) {
                    skill_apply_buff_dur(tp, "bludgeon_sp1_bleed", 6.0f);
                    skill_log("BLUDGEON: SP1 lastHit applied bludgeon_sp1_bleed (6.0s) to P%d", tp);
                }
            }

            // 5. SP2 末击：64% 几率施加 2.5 秒眩晕
            if (ctx->special_index == 2 && ctx->is_last_hit) {
                if (skill_random_float() < 0.64f) {
                    skill_stun_player(tp, 2.5f);
                    skill_apply_buff_dur(tp, "bludgeon_sp2_stun", 2.5f);
                    skill_log("BLUDGEON: SP2 lastHit applied bludgeon_sp2_stun (2.5s) to P%d", tp);
                }
            }
        }
    }

    // 雷震作为防守方：被暴击命中时 60% 几率获得 7 秒 51% 护甲增益
    if (ctx->target_bot_id && strstr(ctx->target_bot_id, "bludgeon") != NULL && ctx->is_crit && !ctx->is_blocked) {
        int tp = ctx->target_player_index;
        if (skill_random_float() < 0.60f) {
            skill_apply_buff_dur(tp, "bludgeon_crit_struck_armor", 7.0f);
            skill_log("BLUDGEON: Struck crit by P%d, gained bludgeon_crit_struck_armor (7.0s) on P%d", ap, tp);
        }
    }
}

// 统一终态落空判定 (参考艾丽塔反击锦囊)：近战普攻 (Light=1, Medium/Dash=2) 落空触发【钢铠法】
static void bludgeon_on_attack_ended(SkillAttackEndContext* ctx) {
    if (!ctx || !ctx->is_missed) return;
    if (!ctx->attacker_bot_id || strstr(ctx->attacker_bot_id, "bludgeon") == NULL) return;
    int ap = ctx->attacker_player_index;
    if (ap < 0 || ap >= 2) return;

    // 仅近战攻击 (Light=1, Medium/Dash=2) 落空生效；已持有时不叠加
    if (ctx->attack_level != 1 && ctx->attack_level != 2) return;
    if (skill_has_buff(ap, "bludgeon_metallikato_crit_dmg")) return;

    skill_apply_buff_dur(ap, "bludgeon_metallikato_crit_dmg", -1.0f);
    skill_overlay("[%s] 近战落空！触发【钢铠法】(+250%%下次暴伤)！", ap == 0 ? "雷震" : "敌方雷震");
    skill_log("BLUDGEON: P%d melee attack missed (al=%d flags=0x%x), granted Metallikato (+250%% crit damage)",
              ap, ctx->attack_level, ctx->flags);
}

static void bludgeon_on_special_state(int player_index, int sp_level, int entered) {
    if (player_index < 0 || player_index >= 2 || entered != 0 || sp_level != 3) return;
    const char* bid = skill_get_bot_id(player_index);
    if (!bid || strstr(bid, "bludgeon") == NULL) return;
    int tp = 1 - player_index;
    if (skill_random_float() < 0.90f) {
        skill_stun_player(tp, 3.5f);
        skill_apply_buff_dur(tp, "bludgeon_sp3_stun", 3.5f);
        skill_log("BLUDGEON: SP3 finished applied bludgeon_sp3_stun (3.5s) to P%d", tp);
    }
}

static void bludgeon_on_fight_reset(int player_index) {
    if (player_index >= 0 && player_index < 2) {
        s_bludgeon_last_attack_start_ms[player_index] = 0;
        s_bludgeon_attack_action_type[player_index] = 0;
        s_bludgeon_attack_connected[player_index] = 0;
    }
}

BotSkillModule g_module_bludgeon = {
    .bot_prefix = "bludgeon",
    .display_name_zh = "雷震",
    .on_hit_connected = bludgeon_on_hit_connected,
    .on_buff_gated = NULL,
    .on_buff_applied = NULL,
    .on_evade_check = NULL,
    .on_test_roll = NULL,
    .on_power_gain_rate = NULL,
    .on_reflect_proj = NULL,
    .on_projectile_speed = NULL,
    .on_fight_reset = bludgeon_on_fight_reset,
    .on_simulation_tick = NULL,
    .on_block_state = NULL,
    .on_dodge_enter = NULL,
    .on_opponent_block_state = NULL,
    .on_opponent_dodge_enter = NULL,
    .on_hitreact_enter = NULL,
    .on_attack_start = bludgeon_on_attack_start,
    .on_attack_ended = bludgeon_on_attack_ended,
    .on_special_state = bludgeon_on_special_state,
};

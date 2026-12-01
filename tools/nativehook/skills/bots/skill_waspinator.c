#include "../skill_types.h"
#include "../skill_env.h"
#include <string.h>

// ===========================================================================
// 黄蜂勇士 (Waspinator) 技能模块
// Bot ID: waspinator_gs_deluxe | 职业: 破坏系 (Demolition)
// ===========================================================================
// 1. [觉醒技 - 复活「不死鸟黄蜂勇士！」]
//    - 每局 1 次，被打到空血时保命 (留 1 HP) 进入 3 秒慢动作倒地 -> 站起来过程：
//      * 呼出“不死鸟黄蜂勇士！”
//      * 1.8 秒真实时间慢动作 (Time.timeScale = 0.35f) 表现慢动作倒地与站起，随后恢复 1.0f
//      * 站起过程 3 秒内平滑回复 30% 最大生命值 (6 次 x 5% Max HP)
//      * 过程期间双方均可自由行动，但黄蜂勇士处于无敌状态 (对手近战/特攻/远程均打不到他)
// 2. [被动 - 远程射速 +50%]：HP < 50% 时激活；回复至 > 50% 后撤除并可再次触发
// 3. [被动 - 垂死特殊技伤害 +30%]：HP < 25% 时获得 +30% 特殊技伤害
// 4. [被动 - 抗性减益]：远程命中 2s / 重击命中 5s -30% 抗性减益
// 5. [SP1] 45% 暴击几率增益 (4s) + 末击 30% 规避克制 (4s)
// 6. [SP2] 末击 30% 抗性减益 (5s)
// 7. [SP3] 末击 100% 燃烧 (100% ATK, 5s)
// ===========================================================================

static int      s_wasp_ranged_on[2]    = {0, 0};
static int      s_wasp_sp_dmg_on[2]    = {0, 0};
static int      s_revive_used[2]       = {0, 0};
static int      s_revive_active[2]     = {0, 0};
static int      s_revive_pending_kd[2] = {0, 0};
static int      s_slowmo_active[2]     = {0, 0};
static uint64_t s_slowmo_end_ms[2]     = {0, 0};
static uint64_t s_revive_end_ms[2]     = {0, 0};
static int      s_heal_ticks_left[2]   = {0, 0};
static uint64_t s_next_heal_ms[2]      = {0, 0};

static void waspinator_on_fight_reset(int player_index) {
    if (player_index >= 0 && player_index < 2) {
        s_wasp_ranged_on[player_index]    = 0;
        s_wasp_sp_dmg_on[player_index]    = 0;
        s_revive_used[player_index]       = 0;
        s_revive_active[player_index]     = 0;
        s_revive_pending_kd[player_index] = 0;
        if (s_slowmo_active[player_index]) {
            s_slowmo_active[player_index] = 0;
            skill_set_time_scale(1.0f);
        }
        s_slowmo_end_ms[player_index]     = 0;
        s_revive_end_ms[player_index]     = 0;
        s_heal_ticks_left[player_index]   = 0;
        s_next_heal_ms[player_index]      = 0;
        skill_consume_buff(player_index, "waspinator_sig_revive", 99);
        skill_consume_buff(player_index, "waspinator_sig_ranged_speed", 99);
        skill_consume_buff(player_index, "waspinator_passive_ranged_speed", 99);
        skill_consume_buff(player_index, "waspinator_low_hp_sp_dmg", 99);
    }
}

static float waspinator_on_filter_damage(int target_player_index, float final_damage) {
    if (target_player_index < 0 || target_player_index >= 2) return final_damage;
    const char* bid = skill_get_bot_id(target_player_index);
    if (!bid || strstr(bid, "waspinator") == NULL) return final_damage;

    // 复活无敌窗口内免疫任何直接伤害与 DOT 伤害
    if (s_revive_active[target_player_index]) {
        return 0.0f;
    }

    if (!s_revive_used[target_player_index]) {
        float cur_hp = skill_get_hp(target_player_index);
        if (cur_hp > 0.0f && (cur_hp - final_damage) <= 1.0f) {
            float clamped = (cur_hp > 1.0f) ? (cur_hp - 1.0f) : 0.0f;
            uint64_t now_ms = skill_now_ms();
            s_revive_used[target_player_index]       = 1;
            s_revive_active[target_player_index]     = 1;
            s_revive_pending_kd[target_player_index] = 1;
            s_slowmo_active[target_player_index]     = 1;
            s_slowmo_end_ms[target_player_index]     = now_ms + 1800;
            s_revive_end_ms[target_player_index]     = now_ms + 3000;
            s_heal_ticks_left[target_player_index]   = 6;
            s_next_heal_ms[target_player_index]      = now_ms + 450;

            skill_apply_buff_dur(target_player_index, "waspinator_sig_revive", 3.0f);
            skill_overlay("[%s] 不死鸟黄蜂勇士！复活站起并进入无敌回血！",
                          target_player_index == 0 ? "黄蜂勇士" : "敌方黄蜂勇士");
            skill_log("WASPINATOR_REVIVE: P%d lethal hit clamped %.1f -> %.1f, revive triggered (3.0s)",
                      target_player_index, final_damage, clamped);
            return clamped;
        }
    }
    return final_damage;
}

static int waspinator_on_invulnerable_check(int victim_player_index) {
    if (victim_player_index < 0 || victim_player_index >= 2) return 0;
    const char* bid = skill_get_bot_id(victim_player_index);
    if (!bid || strstr(bid, "waspinator") == NULL) return 0;

    return s_revive_active[victim_player_index] ? 1 : 0;
}

static void waspinator_on_simulation_tick(uint64_t now_ms) {
    for (int p = 0; p < 2; p++) {
        const char* bid = skill_get_bot_id(p);
        if (!bid || strstr(bid, "waspinator") == NULL) continue;

        // 1. 延迟到主帧安全切换慢动作倒地受击状态与慢动作倍速
        if (s_revive_pending_kd[p]) {
            s_revive_pending_kd[p] = 0;
            skill_set_time_scale(0.35f);
            skill_trigger_knockdown_hit_react(p);
        }

        // 2. 慢动作结束自动恢复 1.0 倍速 (使用真实墙上时钟保证绝不卡慢放)
        if (s_slowmo_active[p] && now_ms >= s_slowmo_end_ms[p]) {
            s_slowmo_active[p] = 0;
            skill_set_time_scale(1.0f);
        }

        // 3. 复活起身过程中平滑回血 (6 x 5% Max HP = 30% Max HP)
        if (s_revive_active[p]) {
            if (s_heal_ticks_left[p] > 0 && now_ms >= s_next_heal_ms[p]) {
                s_heal_ticks_left[p]--;
                s_next_heal_ms[p] = now_ms + 450;
                float heal_amt = skill_get_max_hp(p) * 0.05f;
                skill_heal(p, heal_amt);
                skill_log("WASPINATOR_REVIVE_HEAL: P%d +%.1f HP (ticks_left=%d)", p, heal_amt, s_heal_ticks_left[p]);
            }
            if (now_ms >= s_revive_end_ms[p]) {
                s_revive_active[p] = 0;
                skill_consume_buff(p, "waspinator_sig_revive", 99);
                skill_log("WASPINATOR_REVIVE_END: P%d revive invulnerability finished", p);
            }
        }

        // 4. 残血被动监测 (<50% 远程加速 / <25% 特技增伤)
        float hp_ratio = skill_get_hp_ratio(p);
        if (hp_ratio > 0.0f && hp_ratio <= 0.50f && !s_wasp_ranged_on[p]) {
            s_wasp_ranged_on[p] = 1;
            skill_apply_buff_dur(p, "waspinator_sig_ranged_speed", -1.0f);
            skill_apply_buff_dur(p, "waspinator_passive_ranged_speed", -1.0f);
        } else if (hp_ratio > 0.50f && s_wasp_ranged_on[p]) {
            s_wasp_ranged_on[p] = 0;
            skill_consume_buff(p, "waspinator_sig_ranged_speed", 99);
            skill_consume_buff(p, "waspinator_passive_ranged_speed", 99);
        }

        if (hp_ratio > 0.0f && hp_ratio <= 0.25f && !s_wasp_sp_dmg_on[p]) {
            s_wasp_sp_dmg_on[p] = 1;
            skill_apply_buff_dur(p, "waspinator_low_hp_sp_dmg", -1.0f);
        } else if (hp_ratio > 0.25f && s_wasp_sp_dmg_on[p]) {
            s_wasp_sp_dmg_on[p] = 0;
            skill_consume_buff(p, "waspinator_low_hp_sp_dmg", 99);
        }
    }
}

static void waspinator_on_hit_connected(SkillHitContext* ctx) {
    if (!ctx || !ctx->attacker_bot_id || strstr(ctx->attacker_bot_id, "waspinator") == NULL) return;
    int ap = ctx->attacker_player_index;

    // 生命值 < 25% 时，特殊技伤害 +30%
    if (ctx->special_index >= 1 && s_wasp_sp_dmg_on[ap]) {
        ctx->modified_damage *= 1.30f;
    }
}

static int waspinator_on_test_roll(SkillTestRollContext* ctx, int* out_res) {
    if (!ctx || !ctx->modifier_id || !out_res) return 0;

    if (strstr(ctx->modifier_id, "waspinator_s3_burn") != NULL ||
        strstr(ctx->modifier_id, "waspinator_sp1_anti_evade") != NULL ||
        strstr(ctx->modifier_id, "waspinator_sp2_resist_debuff") != NULL) {
        if (!ctx->current_hit_is_last) {
            skill_log("WASPINATOR_GATE: non-last hit, skip roll: %s", ctx->modifier_id);
            *out_res = 0;
            return 1;
        }
    }

    return 0;
}

BotSkillModule g_module_waspinator = {
    .bot_prefix            = "waspinator",
    .display_name_zh       = "黄蜂勇士",
    .on_hit_connected      = waspinator_on_hit_connected,
    .on_test_roll          = waspinator_on_test_roll,
    .on_simulation_tick    = waspinator_on_simulation_tick,
    .on_fight_reset        = waspinator_on_fight_reset,
    .on_filter_damage      = waspinator_on_filter_damage,
    .on_invulnerable_check = waspinator_on_invulnerable_check,
};

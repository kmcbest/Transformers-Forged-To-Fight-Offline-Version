#include "../skill_types.h"
#include "../skill_env.h"
#include <string.h>

// 0 = 地狱弹药 (默认), 1 = 精准弹药
static int      s_ammo_mode[2]         = {0, 0};
static int      s_ammo_inited[2]       = {0, 0};
static int      s_block_holding[2]     = {0, 0};
static int      s_block_switched[2]    = {0, 0};
static uint64_t s_block_switch_ms[2]   = {0, 0};
static int      s_sp3_cd_started[2]    = {0, 0};
static int      s_ranged_burst_idx[2]  = {0, 0};
static uint64_t s_last_ranged_hit_ms[2] = {0, 0};

static int hound_is_self(const char* bid) {
    return (bid != NULL && strstr(bid, "hound") != NULL);
}

static void hound_apply_mode_icon(int p) {
    skill_consume_buff(p, "hound_mode_inferno", 99);
    skill_consume_buff(p, "hound_mode_precision", 99);
    if (s_ammo_mode[p] == 0) {
        skill_apply_buff(p, "hound_mode_inferno");
    } else {
        skill_apply_buff(p, "hound_mode_precision");
    }
}

static void hound_on_fight_reset(int player_index) {
    if (player_index < 0 || player_index >= 2) return;
    s_ammo_mode[player_index]       = 0;
    s_ammo_inited[player_index]     = 0;
    s_block_holding[player_index]   = 0;
    s_block_switched[player_index]  = 0;
    s_block_switch_ms[player_index] = 0;
    s_sp3_cd_started[player_index]  = 0;
    s_ranged_burst_idx[player_index] = 0;
    s_last_ranged_hit_ms[player_index] = 0;
}

static void hound_on_block_state(int player_index, int entered) {
    if (player_index < 0 || player_index >= 2) return;
    if (!hound_is_self(skill_get_bot_id(player_index))) return;

    if (entered) {
        s_block_holding[player_index]  = 1;
        s_block_switched[player_index] = 0;
        if (!skill_is_in_melee_range(player_index)) {
            s_block_switch_ms[player_index] = skill_now_ms() + 600ULL;
            skill_apply_buff_dur(player_index, "hound_ammo_switching", 0.6f);
        } else {
            s_block_switch_ms[player_index] = 0;
        }
    } else {
        s_block_holding[player_index]  = 0;
        s_block_switched[player_index] = 0;
        s_block_switch_ms[player_index] = 0;
        skill_consume_buff(player_index, "hound_ammo_switching", 99);
    }
}

static void hound_on_simulation_tick(uint64_t now_ms) {
    for (int p = 0; p < 2; p++) {
        if (!hound_is_self(skill_get_bot_id(p))) continue;

        if (!s_ammo_inited[p]) {
            s_ammo_inited[p] = 1;
            hound_apply_mode_icon(p);
        }

        if (s_block_holding[p] && !s_block_switched[p] && s_block_switch_ms[p] > 0 && now_ms >= s_block_switch_ms[p]) {
            s_block_switched[p] = 1;
            skill_consume_buff(p, "hound_ammo_switching", 99);
            s_ammo_mode[p] = 1 - s_ammo_mode[p];
            hound_apply_mode_icon(p);
            if (s_ammo_mode[p] == 1) {
                // 切换到精准弹药时立即净化所有目眩/眩晕效果
                skill_consume_buff(p, "stun", 99);
                skill_consume_buff(p, "daze", 99);
                skill_overlay("[%s] 切换：精准弹药", p == 0 ? "探长" : "敌方探长");
            } else {
                skill_overlay("[%s] 切换：地狱弹药", p == 0 ? "探长" : "敌方探长");
            }
            skill_log("HOUND_AMMO: P%d switched to %s", p, s_ammo_mode[p] ? "Precision" : "Inferno");
        }
    }
}

static void hound_on_evade_triggered(int evader_player_index, int is_ranged) {
    if (evader_player_index < 0 || evader_player_index >= 2) return;
    if (!is_ranged) return;
    if (!hound_is_self(skill_get_bot_id(evader_player_index))) return;

    // 觉醒技：战士系芭蕾舞者 (+200% 远程伤害, +40% 射速, 5.0s)
    skill_set_ranged_boost(evader_player_index, 5000, 2.0f, 0.40f);
    skill_apply_buff_dur(evader_player_index, "hound_sig_ranged_boost", 5.0f);
    skill_log("HOUND_SIG: P%d evaded ranged -> Warrior Ballerina (+200%% ranged dmg, +40%% spd, 5.0s)", evader_player_index);
}

static int hound_on_anti_evade_check(int attacker_player_index, const SkillEvadeContext* ctx) {
    (void)ctx;
    if (attacker_player_index < 0 || attacker_player_index >= 2) return 0;
    if (!hound_is_self(skill_get_bot_id(attacker_player_index))) return 0;
    // 精准弹药模式下远程攻击无法被规避
    if (s_ammo_mode[attacker_player_index] == 1 && ctx && ctx->is_ranged) {
        return 1;
    }
    return 0;
}

static int hound_on_crit_chance_mod(int player_index, int atk_level, float* out_bonus) {
    if (player_index < 0 || player_index >= 2 || !out_bonus) return 0;
    if (!hound_is_self(skill_get_bot_id(player_index))) return 0;

    // 精准弹药状态下远程攻击暴击几率 +50%
    if (s_ammo_mode[player_index] == 1 && atk_level == 8) {
        *out_bonus += 0.50f;
        return 1;
    }
    return 0;
}

static int hound_on_crit_damage_mod(int player_index, int atk_level, float* out_bonus) {
    (void)atk_level;
    if (player_index < 0 || player_index >= 2 || !out_bonus) return 0;
    if (!hound_is_self(skill_get_bot_id(player_index))) return 0;

    int opp = 1 - player_index;
    if (skill_is_burning(opp) || skill_has_buff(opp, "burn")) {
        *out_bonus += 0.80f;
        return 1;
    }
    return 0;
}

static void hound_on_special_state(int player_index, int sp_level, int entered) {
    if (player_index < 0 || player_index >= 2) return;
    if (!hound_is_self(skill_get_bot_id(player_index))) return;

    if (!entered && sp_level == 3) {
        int opp = 1 - player_index;
        skill_apply_buff_dur(player_index, "hound_armor_up", 30.0f);
        skill_apply_buff(opp, "hound_sp3_crit_res_debuff");
        s_sp3_cd_started[opp] = 0;
        skill_log("HOUND_SP3: P%d exited -> +10%% armor (30s) & +40%% crit res debuff on P%d", player_index, opp);
    }
}

static void hound_on_hit_connected(SkillHitContext* ctx) {
    if (!ctx) return;
    int ap = ctx->attacker_player_index;
    int tp = ctx->target_player_index;

    // 对手近战击中探长时：若探长对对手挂有 SP3 暴击抗性减益，开始 20 秒倒计时
    if (hound_is_self(ctx->target_bot_id) && ctx->is_melee && !ctx->is_ranged &&
        skill_has_buff(ap, "hound_sp3_crit_res_debuff") && !s_sp3_cd_started[ap]) {
        s_sp3_cd_started[ap] = 1;
        skill_apply_buff_dur(ap, "hound_sp3_crit_res_debuff", 20.0f);
        skill_log("HOUND_SP3: P%d landed melee on Hound -> SP3 crit res debuff 20s timer started", ap);
    }

    if (!hound_is_self(ctx->attacker_bot_id)) return;

    // 1. 远程连射命中或被防都能触发的效果 (IL2CPP 远程 hit_index 固定为 100，按连射时间窗统计第 1/2/3 发)
    if (ctx->special_index == 0 && ctx->is_ranged) {
        uint64_t now_ms = skill_now_ms();
        int shot_idx = 0;
        if (ctx->hit_index >= 0 && ctx->hit_index <= 2) {
            shot_idx = ctx->hit_index;
        } else {
            if (s_last_ranged_hit_ms[ap] == 0 || now_ms < s_last_ranged_hit_ms[ap] || (now_ms - s_last_ranged_hit_ms[ap]) > 800ULL) {
                s_ranged_burst_idx[ap] = 0;
            } else {
                s_ranged_burst_idx[ap] = (s_ranged_burst_idx[ap] + 1) % 3;
            }
            s_last_ranged_hit_ms[ap] = now_ms;
            shot_idx = s_ranged_burst_idx[ap];
        }
        if (s_ammo_mode[ap] == 0) {
            // 地狱弹药：第3发(shot_idx==2) 100% 刷新对手身上所有燃烧和流血
            if (shot_idx == 2) {
                skill_refresh_target_debuffs(tp);
                skill_log("HOUND_INFERNO: P%d 3rd shot refreshed debuffs on P%d", ap, tp);
            }
        } else {
            // 精准弹药：第2发 60% / 第3发 80% 驱散护盾类增益
            float dispel_ch = (shot_idx == 1) ? 0.60f : ((shot_idx == 2) ? 0.80f : 0.0f);
            if (dispel_ch > 0.0f && skill_random_float() < dispel_ch) {
                char buf[64] = {0};
                if (skill_dispel_random_buff_by_category(tp, 0, 1, buf, sizeof(buf))) {
                    skill_log("HOUND_PRECISION: P%d shot %d dispelled shield '%s' on P%d", ap, shot_idx + 1, buf, tp);
                }
            }
        }
    }

    if (ctx->is_blocked) return;

    // 2. 地狱弹药远程暴击命中 -> 燃烧 (35% ATK, 10s)
    if (ctx->is_ranged && s_ammo_mode[ap] == 0 && ctx->is_crit) {
        skill_apply_buff_dur(tp, "hound_inferno_burn", 10.0f);
        skill_log("HOUND_INFERNO: P%d ranged crit burned P%d (35%% ATK, 10s)", ap, tp);
    }

    // 3. 重击命中 -> 10% 护甲 (6s) + 50% 概率暴击抗性减益 (+27.2%, 8s)
    if (ctx->is_heavy) {
        skill_apply_buff_dur(ap, "hound_armor_up", 6.0f);
        if (skill_random_float() < 0.50f) {
            skill_apply_buff_dur(tp, "hound_heavy_crit_res_debuff", 8.0f);
            skill_log("HOUND_HEAVY: P%d applied +27.2%% crit res debuff (8s)", ap);
        }
    }

    // 4. SP1 末击
    if (ctx->special_index == 1 && ctx->is_last_hit) {
        if (s_ammo_mode[ap] == 1) {
            skill_apply_buff_dur(tp, "hound_sp1_crit_debuff", 20.0f);
            skill_log("HOUND_SP1: P%d Precision last hit -> -100%% crit rate debuff (20s)", ap);
        } else {
            skill_apply_buff_dur(tp, "hound_sp1_burn", 8.0f);
            skill_log("HOUND_SP1: P%d Inferno last hit -> Burn (80%% ATK, 8s)", ap);
        }
    }

    // 5. SP2
    if (ctx->special_index == 2) {
        if (!ctx->is_last_hit && skill_random_float() < 0.50f) {
            skill_apply_buff_dur(tp, "hound_sp2_bleed", 5.0f);
        } else if (ctx->is_last_hit && skill_random_float() < 0.50f) {
            skill_apply_buff_dur(tp, "hound_sp2_burn", 5.0f);
        }
    }
}

BotSkillModule g_module_hound = {
    .bot_prefix         = "hound",
    .display_name_zh    = "探长",
    .on_fight_reset     = hound_on_fight_reset,
    .on_block_state     = hound_on_block_state,
    .on_simulation_tick = hound_on_simulation_tick,
    .on_evade_triggered = hound_on_evade_triggered,
    .on_anti_evade_check = hound_on_anti_evade_check,
    .on_crit_chance_mod = hound_on_crit_chance_mod,
    .on_crit_damage_mod = hound_on_crit_damage_mod,
    .on_special_state   = hound_on_special_state,
    .on_hit_connected   = hound_on_hit_connected,
};

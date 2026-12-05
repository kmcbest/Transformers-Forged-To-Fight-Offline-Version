#include "../skill_types.h"
#include "../skill_env.h"
#include <string.h>

static uint64_t s_bee_last_tick_ms[2] = {0, 0};

static int bumblebee_g1_is_self(const char* bid) {
    return (bid != NULL && strstr(bid, "bumblebee_gs") != NULL);
}

static void bumblebee_g1_on_fight_reset(int player_index) {
    if (player_index >= 0 && player_index < 2) {
        s_bee_last_tick_ms[player_index] = 0;
    }
}

static void bumblebee_g1_on_simulation_tick(uint64_t now_ms) {
    for (int p = 0; p < 2; p++) {
        if (!bumblebee_g1_is_self(skill_get_bot_id(p))) continue;

        int in_close = (skill_is_in_melee_range(p) || skill_get_opponent_distance(p) <= 6.5f);
        if (!in_close) {
            if (skill_has_buff(p, "bumblebee_close_power")) skill_consume_buff(p, "bumblebee_close_power", 99);
            if (skill_has_buff(p, "bumblebee_close_melee")) skill_consume_buff(p, "bumblebee_close_melee", 99);
            s_bee_last_tick_ms[p] = now_ms;
            continue;
        }

        if (!skill_has_buff(p, "bumblebee_close_power")) {
            skill_apply_buff_dur(p, "bumblebee_close_power", 1.5f);
        }
        if (!skill_has_buff(p, "bumblebee_close_melee")) {
            skill_apply_buff_dur(p, "bumblebee_close_melee", -1.0f);
        }

        if (s_bee_last_tick_ms[p] == 0) {
            s_bee_last_tick_ms[p] = now_ms;
            continue;
        }
        if (now_ms >= s_bee_last_tick_ms[p] + 1000) {
            s_bee_last_tick_ms[p] = now_ms;
            skill_apply_buff_dur(p, "bumblebee_close_power", 1.5f);

            // 蜂之勇气：每秒自动产生当前最大剩余能量的 4%，越接近满格越慢，不能靠站桩直接涨满
            float cur_mana = skill_get_mana(p);
            float remaining = 3.0f - cur_mana;
            if (remaining > 0.001f && cur_mana < 2.999f) {
                float add = remaining * 0.04f;
                if (cur_mana + add > 2.999f) {
                    add = 2.999f - cur_mana;
                }
                if (add > 0.0f) {
                    skill_add_mana(p, add);
                    skill_log("BUMBLEBEE_GS_SIG: P%d Bee Brave -> +%.4f mana (cur=%.3f, rem=%.3f)",
                              p, add, cur_mana, remaining);
                }
            }
        }
    }
}

static void bumblebee_g1_on_evade_triggered(int evader_player_index, int is_ranged) {
    if (evader_player_index < 0 || evader_player_index >= 2 || is_ranged) return;
    if (!bumblebee_g1_is_self(skill_get_bot_id(evader_player_index))) return;

    if (skill_has_buff(evader_player_index, "bumblebee_dodge_evade_melee")) {
        skill_consume_buff(evader_player_index, "bumblebee_dodge_evade_melee", 1);
        skill_log("BUMBLEBEE_GS: P%d melee evade triggered -> consumed dodge evade", evader_player_index);
    }
    skill_apply_buff_dur(evader_player_index, "gp_evade_callout", 1.0f);
    skill_log("BUMBLEBEE_GS_EVADE_CALLOUT: P%d triggered green evade callout", evader_player_index);
}

static void bumblebee_g1_on_hit_connected(SkillHitContext* ctx) {
    if (!ctx || !bumblebee_g1_is_self(ctx->attacker_bot_id)) return;
    int ap = ctx->attacker_player_index;
    int tp = ctx->target_player_index;

    // 0. 蜂之勇气近战增益 (+10% 近战攻击伤害，含 SP 近战段，排除远程)
    if (!ctx->is_ranged && skill_has_buff(ap, "bumblebee_close_melee")) {
        ctx->modified_damage *= 1.10f;
        skill_log("BUMBLEBEE_GS_SIG: P%d close melee +10%% dmg (%.1f -> %.1f)",
                  ap, ctx->base_damage, ctx->modified_damage);
    }

    // 1. 护盾崩解：近战或远程暴击时，清除对方所有护盾并施加 90% ATK 震击 5s
    if (!ctx->is_blocked && ctx->is_crit && ctx->special_index == 0) {
        int removed = 0;
        char buf[64];
        while (skill_dispel_random_buff_by_category(tp, 0, 1, buf, sizeof(buf))) {
            removed++;
            if (removed >= 10) break;
        }
        if (removed > 0) {
            skill_apply_buff_dur(tp, "bumblebee_shield_break_shock", 5.0f);
            skill_log("BUMBLEBEE_GS: P%d Shield Break cleared %d shield(s) -> 90%% ATK Shock (5s)", ap, removed);
        }
    }

    // 2. 命中消耗（被防不消耗）：侧闪暴击与 SP3 20层暴击
    if (!ctx->is_blocked) {
        if (skill_has_buff(ap, "bumblebee_sidestep_crit_rate")) {
            skill_consume_buff(ap, "bumblebee_sidestep_crit_rate", 1);
        }
        if (skill_has_buff(ap, "bumblebee_sp3_crit_rate")) {
            skill_consume_buff(ap, "bumblebee_sp3_crit_rate", 1);
        }
    }

    // 3. SP2 首击 100% 能量锁定 10s；SP3 末击 20 层 +28% 暴击
    if (ctx->special_index == 2 && ctx->hit_index == 0) {
        skill_apply_buff_dur(tp, "bumblebee_sp2_power_lock", 10.0f);
        skill_set_power_lock(tp, 10000);
        skill_log("BUMBLEBEE_GS_SP2: P%d first hit -> Power Lock 10s on P%d", ap, tp);
    } else if (ctx->special_index == 3 && ctx->is_last_hit) {
        for (int i = 0; i < 20; i++) {
            skill_apply_buff_dur(ap, "bumblebee_sp3_crit_rate", -1.0f);
        }
        skill_log("BUMBLEBEE_GS_SP3: P%d last hit -> 20x Crit Rate stacks", ap);
    }
}

BotSkillModule g_module_bumblebee_g1 = {
    .bot_prefix         = "bumblebee_gs",
    .display_name_zh    = "大黄蜂G1",
    .on_hit_connected   = bumblebee_g1_on_hit_connected,
    .on_evade_triggered = bumblebee_g1_on_evade_triggered,
    .on_simulation_tick = bumblebee_g1_on_simulation_tick,
    .on_fight_reset     = bumblebee_g1_on_fight_reset,
};

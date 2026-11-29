#include "../skill_types.h"
#include "../skill_env.h"
#include <string.h>

// ===========================================================================
// 漂移 (Drift) 底层战斗技能模块
// Bot ID: drift_cin_aoe
// 职业: 格斗系 (Warrior) | 阵营: 汽车人 (Autobot)
// ===========================================================================
// 1. [集中体系] (Focus Combo Tracking)
//    - 连击达到 5 击：进入集中，暴击几率 +35%，降低对手 85% 规避率。
//    - 重击命中：未达集中时立即获得 5 击进入集中；已在集中则 +1 击。
//    - 连击达到 10 击：中度集中，+45% 暴击伤害。
//    - 连击达到 15 击：高度集中，新施加流血时长增加 150% (x2.5)。
//    - 漂移受创被击中时：连击中断，集中状态清零重计。
// 2. [近战规避] (Melee Evade on Bleeding Opponent)
//    - 对手处于流血状态时获得近战规避：基础 10%，集中 15%，中度 20%，高度 25%。
// ===========================================================================

static int      s_drift_combo[2]            = {0, 0};
static int      s_drift_focus_level[2]      = {0, 0}; // 0=无/蓄势(0..4), 1=集中(5+), 2=中度(10+), 3=高度(15+)
static uint64_t s_drift_evade_ms[2]         = {0, 0};
static int      s_drift_evade_res[2]        = {0, 0};
static uint64_t s_drift_anti_evade_ms[2][2] = {{0, 0}, {0, 0}};
static int      s_drift_anti_evade_res[2][2]= {{0, 0}, {0, 0}};

// 检测对手是否处于流血状态 (任何带 bleed 的 Debuff)
static int drift_is_opponent_bleeding(int drift_p) {
    int opp = 1 - drift_p;
    return skill_has_buff(opp, "bleed");
}

static void drift_sync_evade_buff(int p) {
    int bleeding = drift_is_opponent_bleeding(p);
    if (bleeding) {
        if (!skill_has_buff(p, "drift_evade_buff")) {
            skill_apply_buff_dur(p, "drift_evade_buff", -1.0f);
            skill_log("DRIFT: P%d gained evade buff (opponent is bleeding)", p);
        }
    } else {
        if (skill_has_buff(p, "drift_evade_buff")) {
            skill_consume_buff(p, "drift_evade_buff", 99);
            skill_log("DRIFT: P%d lost evade buff (opponent stopped bleeding)", p);
        }
    }
}

// 模拟帧驱动: 实时监测对手流血状态，动态同步漂移的近战规避图标
static void drift_on_simulation_tick(uint64_t now_ms) {
    (void)now_ms;
    for (int p = 0; p < 2; p++) {
        const char* bid = skill_get_bot_id(p);
        if (!bid || strstr(bid, "drift") == NULL) continue;
        drift_sync_evade_buff(p);
    }
}

static const char* drift_focus_mod_for_combo(int combo) {
    if (combo >= 15) return "drift_focus_bleed_boost";
    if (combo >= 10) return "drift_focus_crit_dmg";
    if (combo >= 5)  return "drift_focus_crit_rate";
    if (combo >= 1)  return "drift_focus_warmup";
    return NULL;
}

static void drift_update_focus(int drift_p) {
    int combo = s_drift_combo[drift_p];
    int old_level = s_drift_focus_level[drift_p];
    int new_level = 0;

    if (combo >= 15)      new_level = 3;
    else if (combo >= 10) new_level = 2;
    else if (combo >= 5)  new_level = 1;
    else                  new_level = 0;

    s_drift_focus_level[drift_p] = new_level;

    int target_stacks = (combo > 99) ? 99 : combo;
    const char* target_mod = drift_focus_mod_for_combo(combo);

    if (combo <= 0) {
        skill_consume_buff(drift_p, "drift_focus_warmup", 99);
        skill_consume_buff(drift_p, "drift_focus_crit_rate", 99);
        skill_consume_buff(drift_p, "drift_focus_crit_dmg", 99);
        skill_consume_buff(drift_p, "drift_focus_bleed_boost", 99);
        skill_consume_buff(drift_p, "drift_focus_crit_dmg_stat", 99);
        return;
    }

    // 同步隐藏 +45% 暴击伤害属性 buff (10 连击及 15+ 高度集中始终保留)
    if (new_level >= 2) {
        if (!skill_has_buff(drift_p, "drift_focus_crit_dmg_stat")) {
            skill_apply_buff_dur(drift_p, "drift_focus_crit_dmg_stat", -1.0f);
        }
    } else {
        if (skill_has_buff(drift_p, "drift_focus_crit_dmg_stat")) {
            skill_consume_buff(drift_p, "drift_focus_crit_dmg_stat", 99);
        }
    }

    // 确认当前显示层的计数，若发生阶段/颜色切换则先清空旧颜色再重建计数器层数，确保只保留 1 个图标
    int cur_target_cnt = target_mod ? skill_count_buffs(drift_p, target_mod) : 0;
    int need_rebuild = 0;
    if (new_level != old_level) need_rebuild = 1;
    if (new_level == 0 && (skill_has_buff(drift_p, "drift_focus_crit_rate") ||
                           skill_has_buff(drift_p, "drift_focus_crit_dmg") ||
                           skill_has_buff(drift_p, "drift_focus_bleed_boost"))) {
        need_rebuild = 1;
    }
    if (new_level == 1 && skill_has_buff(drift_p, "drift_focus_warmup")) need_rebuild = 1;
    if (new_level == 2 && (skill_has_buff(drift_p, "drift_focus_warmup") || skill_has_buff(drift_p, "drift_focus_crit_rate"))) need_rebuild = 1;
    if (new_level == 3 && (skill_has_buff(drift_p, "drift_focus_warmup") || skill_has_buff(drift_p, "drift_focus_crit_rate") || skill_has_buff(drift_p, "drift_focus_crit_dmg"))) need_rebuild = 1;

    if (need_rebuild) {
        skill_consume_buff(drift_p, "drift_focus_warmup", 99);
        skill_consume_buff(drift_p, "drift_focus_crit_rate", 99);
        skill_consume_buff(drift_p, "drift_focus_crit_dmg", 99);
        skill_consume_buff(drift_p, "drift_focus_bleed_boost", 99);
        cur_target_cnt = 0;
    }

    if (target_mod && cur_target_cnt < target_stacks) {
        int add_n = target_stacks - cur_target_cnt;
        for (int i = 0; i < add_n; i++) {
            skill_apply_buff_dur(drift_p, target_mod, -1.0f);
        }
    }

    if (new_level != old_level) {
        if (new_level == 1) {
            skill_overlay("[%s] %d连击！进入集中状态 (+35%%暴击几率, 克制85%%规避)！",
                          drift_p == 0 ? "漂移" : "敌方漂移", combo);
            skill_log("DRIFT: P%d reached %d combo -> Focus Level 1 (+35%% crit rate, -85%% evade)", drift_p, combo);
        } else if (new_level == 2) {
            skill_overlay("[%s] %d连击！进入中度集中 (+45%%暴击伤害)！",
                          drift_p == 0 ? "漂移" : "敌方漂移", combo);
            skill_log("DRIFT: P%d reached %d combo -> Focus Level 2 (+45%% crit damage)", drift_p, combo);
        } else if (new_level == 3) {
            skill_overlay("[%s] %d连击！进入高度集中 (流血时长+150%%)！",
                          drift_p == 0 ? "漂移" : "敌方漂移", combo);
            skill_log("DRIFT: P%d reached %d combo -> Focus Level 3 (+150%% bleed duration)", drift_p, combo);
        }
    }
}

static int drift_on_crit_chance_mod(int player_index, int atk_level, float* out_bonus) {
    (void)atk_level;
    if (player_index < 0 || player_index >= 2 || !out_bonus) return 0;
    const char* bid = skill_get_bot_id(player_index);
    if (!bid || strstr(bid, "drift") == NULL) return 0;
    if (s_drift_focus_level[player_index] >= 1) {
        *out_bonus += 0.35f;
        return 1;
    }
    return 0;
}

static int drift_on_anti_evade_check(int attacker_player_index, const SkillEvadeContext* ctx) {
    if (attacker_player_index < 0 || attacker_player_index >= 2 || !ctx) return 0;
    const char* bid = skill_get_bot_id(attacker_player_index);
    if (!bid || strstr(bid, "drift") == NULL) return 0;
    if (s_drift_focus_level[attacker_player_index] < 1) return 0;

    int r = ctx->is_ranged ? 1 : 0;
    uint64_t now_ms = skill_now_ms();
    if (s_drift_anti_evade_ms[attacker_player_index][r] > 0 &&
        now_ms >= s_drift_anti_evade_ms[attacker_player_index][r] &&
        (now_ms - s_drift_anti_evade_ms[attacker_player_index][r]) < 80) {
        return s_drift_anti_evade_res[attacker_player_index][r];
    }

    float roll = skill_random_float();
    int suppress = (roll < 0.85f) ? 1 : 0;
    s_drift_anti_evade_ms[attacker_player_index][r] = now_ms;
    s_drift_anti_evade_res[attacker_player_index][r] = suppress;
    if (suppress) {
        skill_log("DRIFT: P%d Focus suppressed P%d evade (roll=%.2f < 0.85, ranged=%d)",
                  attacker_player_index, ctx->player_index, roll, r);
    }
    return suppress;
}

static void drift_on_hit_connected(SkillHitContext* ctx) {
    if (!ctx) return;

    int ap = ctx->attacker_player_index;
    int tp = ctx->target_player_index;

    // A) 漂移被非格挡击中：连击直接归零 (兼容 SP3 与无硬直重击)
    if (tp >= 0 && tp < 2 && ctx->target_bot_id && strstr(ctx->target_bot_id, "drift") != NULL) {
        if (!ctx->is_blocked && s_drift_combo[tp] > 0) {
            skill_log("DRIFT: P%d struck (sp=%d blk=0), combo reset from %d to 0",
                      tp, ctx->special_index, s_drift_combo[tp]);
            s_drift_combo[tp] = 0;
            drift_update_focus(tp);
        }
    }

    // B) 漂移作为进攻方命中
    const char* atk_id = ctx->attacker_bot_id;
    if (atk_id && strstr(atk_id, "drift") != NULL && !ctx->is_blocked) {
        // 重击命中且未达 5 击时直接获得 5 击进入集中，已在集中及更高阶段则 +1 层
        if (ctx->is_heavy) {
            if (s_drift_combo[ap] < 5) {
                s_drift_combo[ap] = 5;
            } else {
                s_drift_combo[ap]++;
            }
        } else {
            s_drift_combo[ap]++;
        }
        drift_update_focus(ap);

        // 所有漂移主动施加的流血均受高度集中 (+150% = 2.5x) 加成
        float dur_mult = (s_drift_focus_level[ap] >= 3) ? 2.5f : 1.0f;

        // 1. 剑刃暴击：近战与远程暴击 65% 触发 2 秒 (高度集中 5 秒) 30% ATK 流血
        if (ctx->is_crit && ctx->special_index == 0) {
            if (skill_random_float() < 0.65f) {
                skill_apply_buff_dur(tp, "drift_sword_crit_bleed", 2.0f * dur_mult);
                skill_log("DRIFT: Sword crit applied drift_sword_crit_bleed (%.1fs) to P%d", 2.0f * dur_mult, tp);
            }
        }

        // 2. SP1：每击 85% 3 秒 (高度集中 7.5 秒) 45% ATK 流血
        if (ctx->special_index == 1) {
            if (skill_random_float() < 0.85f) {
                skill_apply_buff_dur(tp, "drift_sp1_bleed", 3.0f * dur_mult);
                skill_log("DRIFT: SP1 hit=%d applied drift_sp1_bleed (%.1fs) to P%d",
                          ctx->hit_index, 3.0f * dur_mult, tp);
            }
        } else if (ctx->special_index == 2 && ctx->is_last_hit) {
            skill_apply_buff_dur(tp, "drift_sp2_bleed", 10.0f * dur_mult);
            skill_log("DRIFT: SP2 lastHit applied drift_sp2_bleed (%.1fs) to P%d", 10.0f * dur_mult, tp);
        } else if (ctx->special_index == 3 && !ctx->is_last_hit) {
            if (skill_random_float() < 0.60f) {
                skill_apply_buff_dur(tp, "drift_sp3_bleed_multi", 2.0f * dur_mult);
                skill_log("DRIFT: SP3 midHit applied drift_sp3_bleed_multi (%.1fs) to P%d", 2.0f * dur_mult, tp);
            }
        } else if (ctx->special_index == 3 && ctx->is_last_hit) {
            skill_apply_buff_dur(tp, "drift_sp3_bleed_finisher", 10.0f * dur_mult);
            skill_log("DRIFT: SP3 lastHit applied drift_sp3_bleed_finisher (%.1fs) to P%d", 10.0f * dur_mult, tp);
        }

        drift_sync_evade_buff(ap);
    }
}

// 漂移受创 (Hitreact): 连击中断，集中状态清零
static void drift_on_hitreact_enter(int player_index) {
    if (player_index < 0 || player_index >= 2) return;
    const char* bid = skill_get_bot_id(player_index);
    if (!bid || strstr(bid, "drift") == NULL) return;

    if (s_drift_combo[player_index] > 0) {
        skill_log("DRIFT: P%d was struck (hitreact), combo reset from %d to 0",
                  player_index, s_drift_combo[player_index]);
        s_drift_combo[player_index] = 0;
        drift_update_focus(player_index);
    }
}

// 闪避检定: 漂移近战规避 (80ms 去重，严格保证 10% / 15% / 20% / 25% 单击概率)
static int drift_on_evade_check(SkillEvadeContext* ctx, int* out_evade) {
    if (!ctx || !out_evade) return 0;

    int def_p = ctx->player_index;
    if (def_p < 0 || def_p >= 2) return 0;

    if (ctx->bot_id && strstr(ctx->bot_id, "drift") != NULL && !ctx->is_ranged) {
        if (!drift_is_opponent_bleeding(def_p)) {
            *out_evade = 0;
            return 1;
        }

        uint64_t now_ms = skill_now_ms();
        if (s_drift_evade_ms[def_p] > 0 && now_ms >= s_drift_evade_ms[def_p] &&
            (now_ms - s_drift_evade_ms[def_p]) < 80) {
            *out_evade = s_drift_evade_res[def_p];
            return 1;
        }

        float evade_chance = 0.10f; // 基础 10%
        int focus_lvl = s_drift_focus_level[def_p];
        if (focus_lvl == 1)      evade_chance = 0.15f;
        else if (focus_lvl == 2) evade_chance = 0.20f;
        else if (focus_lvl >= 3) evade_chance = 0.25f;

        float roll = skill_random_float();
        int passed = (roll < evade_chance) ? 1 : 0;
        s_drift_evade_ms[def_p] = now_ms;
        s_drift_evade_res[def_p] = passed;

        if (passed) {
            *out_evade = 1;
            skill_overlay("[%s] 剑意空蝉！近战规避 (%.0f%%)！",
                          def_p == 0 ? "漂移" : "敌方漂移", evade_chance * 100.0f);
            skill_log("DRIFT: P%d evaded melee vs bleeding opponent (chance=%.2f, roll=%.2f)",
                      def_p, evade_chance, roll);
        } else {
            *out_evade = 0;
            skill_log("DRIFT: P%d melee evade MISSED vs bleeding opponent (chance=%.2f, roll=%.2f)",
                      def_p, evade_chance, roll);
        }
        return 1;
    }

    return 0;
}

static void drift_on_evade_triggered(int evader_player_index, int is_ranged) {
    (void)is_ranged;
    if (evader_player_index < 0 || evader_player_index >= 2) return;
    const char* bid = skill_get_bot_id(evader_player_index);
    if (!bid || strstr(bid, "drift") == NULL) return;
    skill_apply_buff_dur(evader_player_index, "gp_evade_callout", 1.0f);
    skill_log("DRIFT: P%d triggered green evade callout", evader_player_index);
}

static void drift_on_fight_reset(int player_index) {
    if (player_index >= 0 && player_index < 2) {
        s_drift_combo[player_index] = 0;
        s_drift_focus_level[player_index] = 0;
        s_drift_evade_ms[player_index] = 0;
        s_drift_evade_res[player_index] = 0;
        s_drift_anti_evade_ms[player_index][0] = 0;
        s_drift_anti_evade_ms[player_index][1] = 0;
        s_drift_anti_evade_res[player_index][0] = 0;
        s_drift_anti_evade_res[player_index][1] = 0;
        skill_consume_buff(player_index, "drift_evade_buff", 99);
        skill_consume_buff(player_index, "drift_focus_warmup", 99);
        skill_consume_buff(player_index, "drift_focus_crit_rate", 99);
        skill_consume_buff(player_index, "drift_focus_crit_dmg", 99);
        skill_consume_buff(player_index, "drift_focus_bleed_boost", 99);
        skill_consume_buff(player_index, "drift_focus_crit_dmg_stat", 99);
    }
}

BotSkillModule g_module_drift = {
    .bot_prefix = "drift",
    .display_name_zh = "漂移",
    .on_hit_connected = drift_on_hit_connected,
    .on_buff_gated = NULL,
    .on_buff_applied = NULL,
    .on_evade_check = drift_on_evade_check,
    .on_evade_triggered = drift_on_evade_triggered,
    .on_anti_evade_check = drift_on_anti_evade_check,
    .on_crit_chance_mod = drift_on_crit_chance_mod,
    .on_test_roll = NULL,
    .on_power_gain_rate = NULL,
    .on_reflect_proj = NULL,
    .on_projectile_speed = NULL,
    .on_fight_reset = drift_on_fight_reset,
    .on_simulation_tick = drift_on_simulation_tick,
    .on_block_state = NULL,
    .on_dodge_enter = NULL,
    .on_opponent_block_state = NULL,
    .on_opponent_dodge_enter = NULL,
    .on_hitreact_enter = drift_on_hitreact_enter,
    .on_attack_start = NULL,
};

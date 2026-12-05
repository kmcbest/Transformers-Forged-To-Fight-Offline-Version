#include "../skill_types.h"
#include "../skill_env.h"
#include <string.h>

// ===========================================================================
// 野牛 (Tantrum) 技能模块
// Bot ID: tantrum_gs_kabam
// ===========================================================================
// 1. 被动 不可阻挡 (E915):
//    - 进入防御 1.5s 后获 4.5s 不可阻挡 (灰色 -> 黄色)
//    - 每多 1 个近战增益，充能时间减少 8% (10 层 -> 0.3s)
// 2. 被动 近战增益 (E412):
//    - 前冲 100% 获 1 层 +24% 近战增益 (无倒计时, max 10 层)
//    - 后闪且身上没有不可阻挡状态时，失去所有近战增益
// 3. 被动 天然护甲: +10% 永久减伤，无图标，不可被破甲移除
// 4. 觉醒 狂暴 (E951):
//    - 每获得 3 个近战增益后触发狂暴 (6s)：+70% 暴击几率，20% 概率不可阻挡，
//      净化所有伤害减益，期间不能被施加任何伤害减益
// 5. SP1 燃烧: 每个近战增益 +10% 概率施加 4s 70% ATK 燃烧 (0 层不施加)
// 6. SP2 眩晕: 每个近战增益 +10% 概率施加 3s 眩晕 (0 层不施加)
// 7. SP3 结束: 获 7.5s 不可阻挡 + 3 层 24% 近战增益 (上限 10 层)
// ===========================================================================

static uint64_t s_tantrum_block_start_ms[2] = {0, 0};
static uint64_t s_tantrum_charge_ms[2]      = {1500, 1500};
static int      s_tantrum_charge_active[2]  = {0, 0};
static uint64_t s_tantrum_last_dash_ms[2]   = {0, 0};
static int      s_frenzy_gain_counter[2]    = {0, 0};

static int tantrum_is_self(const char* bot_id) {
    return (bot_id != NULL && strstr(bot_id, "tantrum") != NULL);
}

static int tantrum_is_damaging_debuff(const char* mod_id) {
    if (!mod_id || !mod_id[0]) return 0;
    if (strstr(mod_id, "anti") != NULL || strstr(mod_id, "immune") != NULL) return 0;
    return (strstr(mod_id, "bleed") != NULL ||
            strstr(mod_id, "burn") != NULL ||
            strstr(mod_id, "shock") != NULL ||
            strstr(mod_id, "acid") != NULL ||
            strstr(mod_id, "poison") != NULL);
}

static int tantrum_total_melee_stacks(int p) {
    if (p < 0 || p >= 2) return 0;
    int total = skill_count_buffs(p, "tantrum_dash_melee_buff")
              + skill_count_buffs(p, "tantrum_sp3_melee_buff");
    if (total > 10) total = 10;
    return total;
}

static void tantrum_purify_all_damaging_debuffs(int p) {
    static const char* k_dot_pats[] = { "bleed", "burn", "shock", "acid", "poison" };
    for (int i = 0; i < 5; i++) {
        int c = skill_count_buffs(p, k_dot_pats[i]);
        if (c > 0) {
            skill_consume_buff(p, k_dot_pats[i], c);
        }
    }
}

static void tantrum_trigger_frenzy(int p) {
    skill_apply_buff_dur(p, "tantrum_sig_frenzy", 6.0f);
    tantrum_purify_all_damaging_debuffs(p);

    int unstop = 0;
    if (skill_random_float() < 0.20f) {
        unstop = 1;
        skill_set_unstoppable(p, 6000ULL);
        skill_apply_buff_dur(p, "tantrum_block_unstoppable", 6.0f);
    }
    skill_overlay("[%s] 狂暴触发！+70%%暴击且免疫伤害减益%s！",
                  p == 0 ? "野牛" : "敌方野牛", unstop ? " (+不可阻挡)" : "");
    skill_log("TANTRUM_FRENZY: P%d gained Frenzy (6.0s, +70%% crit, purified DOTs, unstop=%d)", p, unstop);
}

static void tantrum_grant_melee_buffs(int p, const char* mod_id, int count) {
    if (p < 0 || p >= 2 || count <= 0) return;
    int cur = tantrum_total_melee_stacks(p);
    int room = 10 - cur;
    if (room <= 0) {
        skill_log("TANTRUM_MELEE: P%d already at 10/10 melee stacks", p);
        return;
    }
    int to_add = (count < room) ? count : room;
    for (int i = 0; i < to_add; i++) {
        skill_apply_buff_dur(p, mod_id, -1.0f);
        s_frenzy_gain_counter[p]++;
        if (s_frenzy_gain_counter[p] >= 3) {
            s_frenzy_gain_counter[p] -= 3;
            tantrum_trigger_frenzy(p);
        }
    }
    skill_log("TANTRUM_MELEE: P%d granted %d '%s' (total=%d/10, frenzy_cnt=%d/3)",
              p, to_add, mod_id, cur + to_add, s_frenzy_gain_counter[p]);
}

static void tantrum_cancel_block_charge(int p, const char* reason) {
    if (s_tantrum_charge_active[p]) {
        s_tantrum_charge_active[p] = 0;
        s_tantrum_block_start_ms[p] = 0;
        skill_consume_buff(p, "tantrum_block_charge", 1);
        skill_log("TANTRUM_CHARGE: P%d cancelled block charge (%s)", p, reason);
    }
}

static void tantrum_on_fight_reset(int player_index) {
    if (player_index < 0 || player_index >= 2) return;
    s_tantrum_block_start_ms[player_index] = 0;
    s_tantrum_charge_ms[player_index]      = 1500;
    s_tantrum_charge_active[player_index]  = 0;
    s_tantrum_last_dash_ms[player_index]   = 0;
    s_frenzy_gain_counter[player_index]    = 0;
}

static void tantrum_on_attack_start(int player_index, int action_type) {
    if (player_index < 0 || player_index >= 2) return;
    if (!tantrum_is_self(skill_get_bot_id(player_index))) return;

    tantrum_cancel_block_charge(player_index, "attack start");

    // 前冲时 100% 获得 1 层 +24% 近战增益 (max 10 层)
    // hook.c:6785 对 P0 前冲/前划(action==32) 派发 action_type=32；远距(!in_melee)或非连招内均视为前冲，仅过滤近身连招 M2
    if (action_type == 2 || (action_type == 32 && (!skill_is_in_melee_range(player_index) || !skill_is_in_combo(player_index)))) {
        uint64_t now_ms = skill_now_ms();
        if (now_ms >= s_tantrum_last_dash_ms[player_index] &&
            (now_ms - s_tantrum_last_dash_ms[player_index] >= 500ULL || s_tantrum_last_dash_ms[player_index] == 0)) {
            s_tantrum_last_dash_ms[player_index] = now_ms;
            tantrum_grant_melee_buffs(player_index, "tantrum_dash_melee_buff", 1);
        }
    }
}

static void tantrum_on_block_state(int p, int entered) {
    if (p < 0 || p >= 2) return;
    if (!tantrum_is_self(skill_get_bot_id(p))) return;

    if (entered) {
        if (skill_is_unstoppable(p)) {
            skill_log("TANTRUM_CHARGE: P%d entered block while already unstoppable, skipping", p);
            return;
        }
        int stacks = tantrum_total_melee_stacks(p);
        float charge_s = 1.5f * (1.0f - 0.08f * (float)stacks);
        if (charge_s < 0.15f) charge_s = 0.15f;

        s_tantrum_charge_active[p]  = 1;
        s_tantrum_block_start_ms[p] = skill_now_ms();
        s_tantrum_charge_ms[p]      = (uint64_t)(charge_s * 1000.0f);
        skill_apply_buff_dur(p, "tantrum_block_charge", charge_s);
        skill_log("TANTRUM_CHARGE: P%d block armed (melee=%d, charge=%.2fs)", p, stacks, charge_s);
    } else {
        tantrum_cancel_block_charge(p, "released block");
    }
}

static void tantrum_on_simulation_tick(uint64_t now_ms) {
    for (int p = 0; p < 2; p++) {
        if (!tantrum_is_self(skill_get_bot_id(p))) continue;
        if (s_tantrum_charge_active[p] && s_tantrum_block_start_ms[p] > 0 && now_ms >= s_tantrum_block_start_ms[p]) {
            uint64_t elapsed = now_ms - s_tantrum_block_start_ms[p];
            if (elapsed >= s_tantrum_charge_ms[p]) {
                s_tantrum_charge_active[p]  = 0;
                s_tantrum_block_start_ms[p] = 0;
                skill_consume_buff(p, "tantrum_block_charge", 1);
                skill_set_unstoppable(p, 4500ULL);
                skill_apply_buff_dur(p, "tantrum_block_unstoppable", 4.5f);
                skill_overlay("[%s] 防御蓄力完成！激活 4.5 秒不可阻挡！", p == 0 ? "野牛" : "敌方野牛");
                skill_log("TANTRUM_UNSTOP: P%d charged %llums -> 4.5s Unstoppable",
                          p, (unsigned long long)s_tantrum_charge_ms[p]);
            }
        }
    }
}

static void tantrum_on_hitreact_enter(int p) {
    if (p < 0 || p >= 2 || !tantrum_is_self(skill_get_bot_id(p))) return;
    tantrum_cancel_block_charge(p, "hitreact");
}

static void tantrum_on_dodge_enter(int p) {
    if (p < 0 || p >= 2 || !tantrum_is_self(skill_get_bot_id(p))) return;

    tantrum_cancel_block_charge(p, "dodge/sidestep");

    uint64_t now_ms  = skill_now_ms();
    uint64_t side_ms = skill_get_last_sidestep_ms(p);
    uint64_t back_ms = skill_get_last_backdash_ms(p);
    int is_sidestep = (side_ms > back_ms && now_ms >= side_ms && (now_ms - side_ms <= 120ULL));
    if (is_sidestep) return; // 仅后闪损失近战增益，侧闪不清除

    if (!skill_is_unstoppable(p)) {
        int cur = tantrum_total_melee_stacks(p);
        s_frenzy_gain_counter[p] = 0;
        if (cur > 0) {
            skill_consume_buff(p, "tantrum_dash_melee_buff", 99);
            skill_consume_buff(p, "tantrum_sp3_melee_buff", 99);
            skill_overlay("[%s] 后闪无霸体！失去所有近战增益！", p == 0 ? "野牛" : "敌方野牛");
            skill_log("TANTRUM_BACKDASH: P%d dodged without Unstoppable -> lost all %d melee stacks", p, cur);
        }
    } else {
        skill_log("TANTRUM_BACKDASH: P%d dodged while Unstoppable -> preserved %d melee stacks",
                  p, tantrum_total_melee_stacks(p));
    }
}

static int tantrum_on_buff_gated(SkillBuffGateContext* ctx) {
    if (!ctx || !ctx->modifier_id) return 0;
    int tp = ctx->target_player_index;
    if (tp < 0 || tp >= 2 || !tantrum_is_self(ctx->target_bot_id)) return 0;

    // 1. 狂暴期间不能被施加任何伤害减益
    if (skill_has_buff(tp, "tantrum_sig_frenzy") && tantrum_is_damaging_debuff(ctx->modifier_id)) {
        ctx->allow_application = false;
        skill_log("TANTRUM_FRENZY_IMMUNE: P%d blocked damaging debuff '%s'", tp, ctx->modifier_id);
        return 1;
    }

    // 2. 已有不可阻挡时抑制灰色充能图标
    if (strstr(ctx->modifier_id, "tantrum_block_charge") != NULL && skill_is_unstoppable(tp)) {
        ctx->allow_application = false;
        return 1;
    }
    return 0;
}

static int tantrum_on_crit_chance_mod(int player_index, int atk_level, float* out_bonus) {
    (void)atk_level;
    if (player_index < 0 || player_index >= 2 || !out_bonus) return 0;
    if (!tantrum_is_self(skill_get_bot_id(player_index))) return 0;
    if (skill_has_buff(player_index, "tantrum_sig_frenzy")) {
        *out_bonus += 0.70f;
        return 1;
    }
    return 0;
}

static void tantrum_on_special_state(int player_index, int sp_level, int entered) {
    if (player_index < 0 || player_index >= 2) return;
    if (!tantrum_is_self(skill_get_bot_id(player_index))) return;

    if (sp_level == 3 && !entered) {
        skill_set_unstoppable(player_index, 7500ULL);
        skill_apply_buff_dur(player_index, "tantrum_sp3_unstoppable", 7.5f);
        tantrum_grant_melee_buffs(player_index, "tantrum_sp3_melee_buff", 3);
        skill_overlay("[%s] SP3 狂暴冲击！7.5 秒不可阻挡 + 3 层近战增益！",
                      player_index == 0 ? "野牛" : "敌方野牛");
        skill_log("TANTRUM_SP3: P%d ended SP3 -> 7.5s Unstoppable & +3 melee stacks", player_index);
    }
}

static void tantrum_on_hit_connected(SkillHitContext* ctx) {
    if (!ctx) return;

    // 1. 野牛作为受击方：天然永久护甲 -10% 伤害 (无图标，不可被破甲移除)
    if (tantrum_is_self(ctx->target_bot_id)) {
        ctx->modified_damage *= 0.90f;
    }

    // 2. 野牛作为攻击方
    if (tantrum_is_self(ctx->attacker_bot_id)) {
        int ap = ctx->attacker_player_index;
        int tp = ctx->target_player_index;
        int m_stacks = tantrum_total_melee_stacks(ap);

        // 近战攻击 (普通/重击) 每层 +24% 伤害
        if (ctx->is_melee && ctx->special_index == 0 && m_stacks > 0) {
            float boost = 1.0f + 0.24f * (float)m_stacks;
            ctx->modified_damage *= boost;
            skill_log("TANTRUM_MELEE_DMG: P%d %d melee stacks -> dmg x%.2f", ap, m_stacks, boost);
        }

        // SP1 燃烧：每个近战增益 +10% 概率施加 4s 70% ATK 燃烧 (0 层不施加)
        if (ctx->special_index == 1 && ctx->is_last_hit && !ctx->is_blocked && m_stacks > 0) {
            float ch = 0.10f * (float)m_stacks;
            if (ch > 1.0f) ch = 1.0f;
            if (skill_random_float() < ch) {
                skill_apply_buff_dur(tp, "tantrum_sp1_burn", 4.0f);
                skill_overlay("[%s] SP1 灼热重锤！施加燃烧 (%.0f%% 概率)",
                              ap == 0 ? "野牛" : "敌方野牛", ch * 100.0f);
                skill_log("TANTRUM_SP1_BURN: P%d (stacks=%d, chance=%.0f%%) burned P%d (4s)",
                          ap, m_stacks, ch * 100.0f, tp);
            }
        }

        // SP2 眩晕：每个近战增益 +10% 概率施加 3s 眩晕 (0 层不施加)
        if (ctx->special_index == 2 && ctx->is_last_hit && !ctx->is_blocked && m_stacks > 0) {
            float ch = 0.10f * (float)m_stacks;
            if (ch > 1.0f) ch = 1.0f;
            if (skill_random_float() < ch) {
                skill_apply_buff_dur(tp, "tantrum_sp2_stun", 3.0f);
                skill_stun_player(tp, 3.0f);
                skill_overlay("[%s] SP2 蛮力震慑！击晕对手 3 秒 (%.0f%% 概率)",
                              ap == 0 ? "野牛" : "敌方野牛", ch * 100.0f);
                skill_log("TANTRUM_SP2_STUN: P%d (stacks=%d, chance=%.0f%%) stunned P%d (3s)",
                          ap, m_stacks, ch * 100.0f, tp);
            }
        }
    }
}

BotSkillModule g_module_tantrum = {
    .bot_prefix          = "tantrum",
    .display_name_zh     = "野牛",
    .on_hit_connected    = tantrum_on_hit_connected,
    .on_buff_gated       = tantrum_on_buff_gated,
    .on_crit_chance_mod  = tantrum_on_crit_chance_mod,
    .on_fight_reset      = tantrum_on_fight_reset,
    .on_simulation_tick  = tantrum_on_simulation_tick,
    .on_block_state      = tantrum_on_block_state,
    .on_dodge_enter      = tantrum_on_dodge_enter,
    .on_hitreact_enter   = tantrum_on_hitreact_enter,
    .on_attack_start     = tantrum_on_attack_start,
    .on_special_state    = tantrum_on_special_state,
};

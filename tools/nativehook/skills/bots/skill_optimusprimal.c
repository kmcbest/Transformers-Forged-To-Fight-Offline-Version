#include "../skill_types.h"
#include "../skill_env.h"
#include <string.h>

// ===========================================================================
// 猩猩队长 (Optimus Primal) 技能模块
// Bot ID: optimusprimal_bw_mp32
// ===========================================================================
// 1. 被动 护甲增益 (黄色 E517):
//    - 受击 20% 概率获得 1 层 -4% 永久护甲 (max 10 层)
//    - 身上没有护甲增益也没有破甲减益时，6 秒后自动获得 1 层护甲增益
//    - 护甲拥有 100% 暴击抗性，有护甲期间任何攻击均无法打出暴击
// 2. 被动 近战增益 (E412): 格挡近战攻击时 30% 概率获 1 层 +18% 近战增益 (6s)
// 3. 被动 增益转换: 发动重击时将所有护甲增益转化为 +18%/层 近战增益 (6s)
// 4. 觉醒 猩猩队长赛高:
//    - 每层护甲减少自身伤害减益有效时间 8%
//    - 流血减益在猩猩队长身上过期时修复 5% 最大生命值
// 5. SP1 血债血偿: 战斗中若受过任何流血减益，末击命中施加 4s 40% ATK 流血；
//    每多被施加 1 层流血，流血强度增加 20%
// 6. SP2 流血: 除第 1 击外每击 50% 概率施加 5s 60% ATK 流血
// 7. SP3 野兽战士 & 攻击减益: 获得 10 层护甲增益；100% 施加 32s -20% 攻击减益
// ===========================================================================

static uint64_t s_armor_regen_start_ms[2] = {0, 0};
static uint64_t s_last_convert_ms[2]      = {0, 0};
static int      s_bleeds_taken[2]         = {0, 0};
static int      s_prev_bleed_cnt[2]       = {0, 0};

static int primal_is_self(const char* bot_id) {
    return (bot_id != NULL && strstr(bot_id, "optimusprimal") != NULL);
}

static int primal_is_damaging_debuff(const char* mod_id) {
    if (!mod_id || !mod_id[0]) return 0;
    if (strstr(mod_id, "anti") != NULL || strstr(mod_id, "immune") != NULL || strstr(mod_id, "heal") != NULL) {
        return 0;
    }
    return (strstr(mod_id, "bleed") != NULL ||
            strstr(mod_id, "burn") != NULL ||
            strstr(mod_id, "shock") != NULL ||
            strstr(mod_id, "acid") != NULL ||
            strstr(mod_id, "poison") != NULL);
}

static void primal_on_fight_reset(int player_index) {
    if (player_index < 0 || player_index >= 2) return;
    s_armor_regen_start_ms[player_index] = 0;
    s_last_convert_ms[player_index]      = 0;
    s_bleeds_taken[player_index]         = 0;
    s_prev_bleed_cnt[player_index]       = 0;
}

static void primal_on_buff_applied(SkillBuffAppliedContext* ctx) {
    if (!ctx || !ctx->modifier_id) return;
    int tp = ctx->target_player_index;
    if (tp < 0 || tp >= 2 || !primal_is_self(ctx->target_bot_id)) return;

    if (!primal_is_damaging_debuff(ctx->modifier_id)) return;

    if (strstr(ctx->modifier_id, "bleed") != NULL) {
        s_bleeds_taken[tp]++;
        s_prev_bleed_cnt[tp] = skill_count_buffs(tp, "bleed");
        skill_log("PRIMAL_BLEED_TAKEN: P%d suffered bleed '%s' (total_taken=%d, active=%d)",
                  tp, ctx->modifier_id, s_bleeds_taken[tp], s_prev_bleed_cnt[tp]);
    }

    int arm = skill_count_buffs(tp, "optimusprimal_passive_armor_up");
    if (arm > 10) arm = 10;
    if (arm > 0 && ctx->override_duration >= 0.0f) {
        float dur_mult = 1.0f - 0.08f * (float)arm;
        if (dur_mult < 0.20f) dur_mult = 0.20f;
        skill_modify_active_dots(tp, 1.0f, dur_mult);
        skill_log("PRIMAL_SIG_DUR: P%d has %d armor stacks -> shortened DOT duration x%.2f",
                  tp, arm, dur_mult);
    }
}

static void primal_on_simulation_tick(uint64_t now_ms) {
    for (int p = 0; p < 2; p++) {
        if (!primal_is_self(skill_get_bot_id(p))) continue;
        if (skill_get_hp_ratio(p) <= 0.0f) continue;

        // 1. 身上无护甲增益且无破甲减益时，6 秒后获得 1 层护甲增益
        int arm = skill_count_buffs(p, "optimusprimal_passive_armor_up");
        int brk = skill_count_buffs(p, "armor_break");
        if (arm == 0 && brk == 0) {
            if (s_armor_regen_start_ms[p] == 0) {
                s_armor_regen_start_ms[p] = now_ms;
            } else if (now_ms >= s_armor_regen_start_ms[p] && (now_ms - s_armor_regen_start_ms[p] >= 6000ULL)) {
                s_armor_regen_start_ms[p] = 0;
                skill_apply_buff_dur(p, "optimusprimal_passive_armor_up", -1.0f);
                skill_overlay("[%s] 无甲重建！获得 1 层护甲增益！", p == 0 ? "猩猩队长" : "敌方猩猩队长");
                skill_log("PRIMAL_REGEN_ARMOR: P%d had no armor/armor_break for 6.0s -> gained +1 armor_up", p);
            }
        } else {
            s_armor_regen_start_ms[p] = 0;
        }

        // 2. 觉醒：流血减益过期恢复 5% 最大生命值
        int cur_bleed = skill_count_buffs(p, "bleed");
        if (cur_bleed < s_prev_bleed_cnt[p]) {
            int expired = s_prev_bleed_cnt[p] - cur_bleed;
            for (int i = 0; i < expired; i++) {
                float heal_amt = skill_get_max_hp(p) * 0.05f;
                skill_heal(p, heal_amt);
                skill_apply_buff_dur(p, "optimusprimal_sig_heal", 1.5f);
                skill_overlay("[%s] 猩猩队长赛高！流血过期修复 5%% 最大生命值！",
                              p == 0 ? "猩猩队长" : "敌方猩猩队长");
                skill_log("PRIMAL_SIG_HEAL: P%d Bleed expired -> healed %.1f (5%% MaxHP)", p, heal_amt);
            }
        }
        s_prev_bleed_cnt[p] = cur_bleed;
    }
}

static void primal_on_attack_start(int player_index, int action_type) {
    if (player_index < 0 || player_index >= 2) return;
    if (!primal_is_self(skill_get_bot_id(player_index))) return;

    // 发动重击时，将所有护甲增益转化为 +18%/层 近战增益 (6s)
    if (action_type == 4 || action_type == 0x100) {
        uint64_t now_ms = skill_now_ms();
        if (s_last_convert_ms[player_index] > 0 && now_ms - s_last_convert_ms[player_index] < 350ULL) {
            return;
        }
        s_last_convert_ms[player_index] = now_ms;

        int arm = skill_count_buffs(player_index, "optimusprimal_passive_armor_up");
        if (arm > 10) arm = 10;
        if (arm > 0) {
            skill_consume_buff(player_index, "optimusprimal_passive_armor_up", 99);
            for (int i = 0; i < arm; i++) {
                skill_apply_buff_dur(player_index, "optimusprimal_convert_melee_buff", 6.0f);
            }
            s_armor_regen_start_ms[player_index] = now_ms;
            skill_overlay("[%s] 增益转换！%d 层护甲转为近战增益 (+%d%%)！",
                          player_index == 0 ? "猩猩队长" : "敌方猩猩队长", arm, arm * 18);
            skill_log("PRIMAL_CONVERT: P%d Heavy converted %d armor -> %d melee buffs (+%d%%, 6.0s)",
                      player_index, arm, arm, arm * 18);
        }
    }
}

static void primal_on_hit_connected(SkillHitContext* ctx) {
    if (!ctx) return;

    // 一、猩猩队长作为受击/防御方
    if (primal_is_self(ctx->target_bot_id)) {
        int tp = ctx->target_player_index;
        int arm = skill_count_buffs(tp, "optimusprimal_passive_armor_up");

        // 1. 护甲 100% 暴击抗性：有护甲时任何攻击均无法打出暴击
        if (arm > 0 && ctx->is_crit) {
            ctx->is_crit = false;
            skill_log("PRIMAL_ANTI_CRIT: P%d armor (%d stacks) negated incoming crit!", tp, arm);
        }

        // 2. 受击 20% 概率获 1 层 -4% 护甲增益 (max 10 层)
        if (arm < 10 && skill_random_float() < 0.20f) {
            skill_apply_buff_dur(tp, "optimusprimal_passive_armor_up", -1.0f);
            skill_log("PRIMAL_PASSIVE_ARMOR: P%d struck -> gained armor_up (%d/10)", tp, arm + 1);
        }

        // 3. 格挡近战攻击 30% 概率获 1 层 +18% 近战增益 (6s)
        if (ctx->is_blocked && ctx->is_melee && skill_random_float() < 0.30f) {
            skill_apply_buff_dur(tp, "optimusprimal_block_melee_buff", 6.0f);
            skill_log("PRIMAL_BLOCK_MELEE: P%d blocked melee -> +18%% melee buff (6.0s)", tp);
        }
    }

    // 二、猩猩队长作为攻击方
    if (primal_is_self(ctx->attacker_bot_id)) {
        int ap = ctx->attacker_player_index;
        int tp = ctx->target_player_index;

        // 1. 近战增益伤害加成 (格挡反击近战增益 + 护甲转换近战增益, 每层 +18%)
        if (ctx->is_melee && ctx->special_index == 0) {
            int m_stacks = skill_count_buffs(ap, "optimusprimal_block_melee_buff")
                         + skill_count_buffs(ap, "optimusprimal_convert_melee_buff");
            if (m_stacks > 0) {
                float mult = 1.0f + 0.18f * (float)m_stacks;
                ctx->modified_damage *= mult;
                skill_log("PRIMAL_MELEE_DMG: P%d %d melee stacks -> dmg x%.2f", ap, m_stacks, mult);
            }
        }

        // 2. SP1 血债血偿：受过任何流血减益，末击命中施加 4s 40% ATK 流血 (+20%/多1层)
        if (ctx->special_index == 1 && ctx->is_last_hit && !ctx->is_blocked) {
            int bt = s_bleeds_taken[ap];
            if (bt > 0) {
                float intensity_mult = 1.0f + 0.20f * (float)(bt - 1);
                int prior_dots = skill_count_buffs(tp, "bleed")
                               + skill_count_buffs(tp, "burn")
                               + skill_count_buffs(tp, "shock");
                skill_apply_buff_dur(tp, "optimusprimal_sp1_bleed", 4.0f);
                if (bt > 1 && prior_dots == 0) {
                    skill_modify_active_dots(tp, intensity_mult, 1.0f);
                }
                skill_overlay("[%s] 血债血偿！施加 %.0f%% 攻击力流血！",
                              ap == 0 ? "猩猩队长" : "敌方猩猩队长", 40.0f * intensity_mult);
                skill_log("PRIMAL_SP1_REVENGE: P%d applied bleed on P%d (bleeds_taken=%d, mult=%.2fx)",
                          ap, tp, bt, intensity_mult);
            }
        }

        // 3. SP2 流血：除第 1 击外每击 50% 概率施加 5s 60% ATK 流血
        if (ctx->special_index == 2 && ctx->hit_index >= 1 && !ctx->is_blocked) {
            if (skill_random_float() < 0.50f) {
                skill_apply_buff_dur(tp, "optimusprimal_sp2_bleed", 5.0f);
                skill_log("PRIMAL_SP2_BLEED: P%d hit %d inflicted 60%% bleed (5.0s) on P%d",
                          ap, ctx->hit_index, tp);
            }
        }
    }
}

static void primal_on_special_state(int player_index, int sp_level, int entered) {
    if (player_index < 0 || player_index >= 2) return;
    if (!primal_is_self(skill_get_bot_id(player_index))) return;

    if (sp_level == 3 && !entered) {
        // SP3 野兽战士：获得 10 层护甲增益 (上限 10)
        int cur = skill_count_buffs(player_index, "optimusprimal_passive_armor_up");
        int add = 10 - cur;
        if (add < 0) add = 0;
        for (int i = 0; i < add; i++) {
            skill_apply_buff_dur(player_index, "optimusprimal_passive_armor_up", -1.0f);
        }
        // SP3 攻击减益：100% 施加降低对手 20% 攻击力，持续 32s
        int opp = 1 - player_index;
        skill_apply_buff_dur(opp, "optimusprimal_sp3_atk_debuff", 32.0f);
        skill_overlay("[%s] 野兽战士！获 10 层护甲并压制对手攻击 (32秒)！",
                      player_index == 0 ? "猩猩队长" : "敌方猩猩队长");
        skill_log("PRIMAL_SP3: P%d gained %d armor_up (now 10/10) and applied 32s atk debuff to P%d",
                  player_index, add, opp);
    }
}

BotSkillModule g_module_optimusprimal = {
    .bot_prefix         = "optimusprimal",
    .display_name_zh    = "猩猩队长",
    .on_hit_connected   = primal_on_hit_connected,
    .on_buff_applied    = primal_on_buff_applied,
    .on_fight_reset     = primal_on_fight_reset,
    .on_simulation_tick = primal_on_simulation_tick,
    .on_attack_start    = primal_on_attack_start,
    .on_special_state   = primal_on_special_state,
};

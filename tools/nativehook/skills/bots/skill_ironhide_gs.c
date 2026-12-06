#include "../skill_types.h"
#include "../skill_env.h"
#include <string.h>

static int      s_gs_opener_armor_applied[2] = {0, 0};
static int      s_gs_sig_thresholds[2]       = {0, 0}; // bit0=75%, bit1=50%, bit2=25%
static uint64_t s_gs_sp2_armor_ms[2]         = {0, 0};
static uint64_t s_gs_block_purify_next_ms[2] = {0, 0};
static int      s_gs_sp_stun_rolled[2]       = {0, 0};
static int      s_gs_refreshing_armor[2]     = {0, 0};

static int ironhide_gs_is_self(const char* bid) {
    return (bid != NULL && strstr(bid, "ironhide_gs") != NULL);
}

static int ironhide_gs_count_armor(int p) {
    return skill_count_buffs(p, "ironhide_gs_passive_armor_up") +
           skill_count_buffs(p, "ironhide_gs_struck_armor_up") +
           skill_count_buffs(p, "ironhide_gs_m2_armor_up") +
           skill_count_buffs(p, "ironhide_sp2_armor_up");
}

static void ironhide_gs_consume_armor(int p, int count) {
    static const char* const armor_ids[4] = {
        "ironhide_gs_m2_armor_up",
        "ironhide_gs_passive_armor_up",
        "ironhide_sp2_armor_up",
        "ironhide_gs_struck_armor_up",
    };
    int rem = count;
    for (int i = 0; i < 4 && rem > 0; i++) {
        int have = skill_count_buffs(p, armor_ids[i]);
        if (have > 0) {
            int take = (have < rem) ? have : rem;
            skill_consume_buff(p, armor_ids[i], take);
            rem -= take;
        }
    }
}

static void ironhide_gs_refresh_all_armor(int p) {
    if (p < 0 || p >= 2) return;
    static const char* const armor_ids[4] = {
        "ironhide_gs_passive_armor_up",
        "ironhide_gs_struck_armor_up",
        "ironhide_gs_m2_armor_up",
        "ironhide_sp2_armor_up",
    };
    s_gs_refreshing_armor[p] = 1;
    for (int i = 0; i < 4; i++) {
        int cnt = skill_count_buffs(p, armor_ids[i]);
        if (cnt > 0) {
            skill_consume_buff(p, armor_ids[i], cnt);
            for (int j = 0; j < cnt; j++) {
                skill_apply_buff_dur(p, armor_ids[i], 10.0f);
            }
        }
    }
    s_gs_refreshing_armor[p] = 0;
}

static int ironhide_gs_has_any_debuff(int p) {
    static const char* const debuffs[] = {
        "bleed", "burn", "shock", "acid", "poison", "armor_break", "attack_debuff", "stun", "headshot"
    };
    for (int i = 0; i < 9; i++) {
        if (skill_has_buff(p, debuffs[i])) return 1;
    }
    return 0;
}

static void ironhide_gs_purify_one_debuff(int p) {
    static const char* const debuffs[] = {
        "bleed", "burn", "shock", "acid", "poison", "armor_break", "attack_debuff", "stun", "headshot"
    };
    for (int i = 0; i < 9; i++) {
        if (skill_has_buff(p, debuffs[i])) {
            skill_consume_buff(p, debuffs[i], 1);
            return;
        }
    }
}

static void ironhide_gs_on_fight_reset(int player_index) {
    if (player_index < 0 || player_index >= 2) return;
    s_gs_opener_armor_applied[player_index] = 0;
    s_gs_sig_thresholds[player_index]       = 0;
    s_gs_sp2_armor_ms[player_index]         = 0;
    s_gs_block_purify_next_ms[player_index] = 0;
    s_gs_sp_stun_rolled[player_index]       = 0;
    s_gs_refreshing_armor[player_index]     = 0;
}

static void ironhide_gs_on_buff_applied(SkillBuffAppliedContext* ctx) {
    if (!ctx || !ctx->modifier_id) return;
    int tp = ctx->target_player_index;
    if (tp < 0 || tp >= 2) return;
    if (!ironhide_gs_is_self(skill_get_bot_id(tp))) return;
    if (s_gs_refreshing_armor[tp]) return; // 刷新旧护甲不视为新获得护甲，严禁白嫖近战增益

    // 每获得 1 层新的护甲增益，50% 概率获得 1 层 +20% 近战增益 (8s)
    if (strstr(ctx->modifier_id, "armor_up") != NULL) {
        if (skill_random_float() < 0.50f) {
            skill_apply_buff_dur(tp, "ironhide_gs_armor_melee_buff", 8.0f);
            skill_log("IRONHIDE_GS: P%d gained armor -> 50%% proc +20%% melee buff (8.0s)", tp);
        }
    }
}

static void ironhide_gs_on_block_state(int player_index, int entered) {
    if (player_index < 0 || player_index >= 2) return;
    if (!ironhide_gs_is_self(skill_get_bot_id(player_index))) return;

    if (entered) {
        if (ironhide_gs_has_any_debuff(player_index) && ironhide_gs_count_armor(player_index) > 0) {
            s_gs_block_purify_next_ms[player_index] = skill_now_ms() + 1500ULL;
            skill_apply_buff_dur(player_index, "ironhide_gs_block_purify", 1.5f);
        } else {
            s_gs_block_purify_next_ms[player_index] = 0;
        }
    } else {
        s_gs_block_purify_next_ms[player_index] = 0;
        skill_consume_buff(player_index, "ironhide_gs_block_purify", 99);
    }
}

static void ironhide_gs_on_special_state(int player_index, int sp_level, int entered) {
    if (player_index < 0 || player_index >= 2) return;
    if (!ironhide_gs_is_self(skill_get_bot_id(player_index))) return;

    if (entered) {
        s_gs_sp_stun_rolled[player_index] = 0;
        if (sp_level == 3) {
            ironhide_gs_refresh_all_armor(player_index);
            skill_log("IRONHIDE_GS_SP3: P%d entered SP3 -> refreshed all armor buffs", player_index);
        }
    } else {
        s_gs_sp_stun_rolled[player_index] = 0;
        if (sp_level == 1) {
            skill_apply_buff_dur(player_index, "ironhide_sp1_melee_buff", 10.0f);
            skill_log("IRONHIDE_GS_SP1: P%d exited -> +35%% melee buff (10.0s)", player_index);
        } else if (sp_level == 2) {
            skill_apply_buff_dur(player_index, "ironhide_sp2_unstoppable", 7.0f);
            skill_set_unstoppable(player_index, 7000);
            s_gs_sp2_armor_ms[player_index] = skill_now_ms() + 7000ULL;
            skill_log("IRONHIDE_GS_SP2: P%d exited -> 7s Unstoppable, queued 3x armor", player_index);
        } else if (sp_level == 3) {
            ironhide_gs_refresh_all_armor(player_index);
            int opp = 1 - player_index;
            skill_apply_buff(opp, "ironhide_gs_sp3_debuff_down");
            skill_log("IRONHIDE_GS_SP3: P%d exited -> refreshed armor & applied Debuff Down to P%d", player_index, opp);
        }
    }
}

static void ironhide_gs_on_simulation_tick(uint64_t now_ms) {
    for (int p = 0; p < 2; p++) {
        if (!ironhide_gs_is_self(skill_get_bot_id(p))) continue;

        // 1. 开场 5 层 4% 护甲
        if (!s_gs_opener_armor_applied[p]) {
            s_gs_opener_armor_applied[p] = 1;
            for (int i = 0; i < 5; i++) {
                skill_apply_buff_dur(p, "ironhide_gs_passive_armor_up", 10.0f);
            }
            skill_log("IRONHIDE_GS: P%d battle start -> applied 5x 4%% armor (10.0s)", p);
        }

        // 2. SP2 霸体结束后给 3 层 4% 护甲
        if (s_gs_sp2_armor_ms[p] > 0 && now_ms >= s_gs_sp2_armor_ms[p]) {
            s_gs_sp2_armor_ms[p] = 0;
            for (int i = 0; i < 3; i++) {
                skill_apply_buff_dur(p, "ironhide_sp2_armor_up", 10.0f);
            }
            skill_log("IRONHIDE_GS_SP2: P%d Unstoppable ended -> granted 3x 4%% armor (10.0s)", p);
        }

        // 3. 觉醒技 三乙基身体 (75% / 50% / 25% 血量)
        float hp_r = skill_get_hp_ratio(p);
        if (hp_r > 0.0f) {
            int triggered = 0;
            if (hp_r <= 0.75f && !(s_gs_sig_thresholds[p] & 1)) { s_gs_sig_thresholds[p] |= 1; triggered = 1; }
            if (hp_r <= 0.50f && !(s_gs_sig_thresholds[p] & 2)) { s_gs_sig_thresholds[p] |= 2; triggered = 1; }
            if (hp_r <= 0.25f && !(s_gs_sig_thresholds[p] & 4)) { s_gs_sig_thresholds[p] |= 4; triggered = 1; }
            if (triggered) {
                skill_apply_buff_dur(p, "ironhide_gs_sig_melee_reflect", 7.5f);
                skill_log("IRONHIDE_GS_SIG: P%d HP=%.1f%% -> Trithyllium Body melee reflect (7.5s)", p, hp_r * 100.0f);
            }
        }

        // 4. 格挡 1.5s 净化循环
        if (s_gs_block_purify_next_ms[p] > 0 && now_ms >= s_gs_block_purify_next_ms[p]) {
            if (skill_get_block_enter_ms(p) > 0 && ironhide_gs_has_any_debuff(p) && ironhide_gs_count_armor(p) > 0) {
                ironhide_gs_consume_armor(p, 1);
                ironhide_gs_purify_one_debuff(p);
                skill_log("IRONHIDE_GS_PURIFY: P%d blocked 1.5s -> consumed 1 armor, purified 1 debuff", p);
                if (ironhide_gs_has_any_debuff(p) && ironhide_gs_count_armor(p) > 0) {
                    s_gs_block_purify_next_ms[p] = now_ms + 1500ULL;
                    skill_apply_buff_dur(p, "ironhide_gs_block_purify", 1.5f);
                } else {
                    s_gs_block_purify_next_ms[p] = 0;
                }
            } else {
                s_gs_block_purify_next_ms[p] = 0;
            }
        }
    }
}

static void ironhide_gs_on_hit_connected(SkillHitContext* ctx) {
    if (!ctx) return;
    int ap = ctx->attacker_player_index;
    int tp = ctx->target_player_index;

    // A. G1 铁皮作为防守方
    if (tp >= 0 && tp < 2 && ironhide_gs_is_self(ctx->target_bot_id)) {
        // 受到攻击时 (打中与防御均算) 30% 概率获得 12% 护甲增益 (10s)
        if (skill_random_float() < 0.30f) {
            skill_apply_buff_dur(tp, "ironhide_gs_struck_armor_up", 10.0f);
            skill_log("IRONHIDE_GS: P%d attacked (blk=%d) -> 30%% proc 12%% armor (10.0s)",
                      tp, ctx->is_blocked ? 1 : 0);
        }

        // 三乙基身体：未格挡被对手近战打中时，90% 几率反伤 75% ATK
        if (!ctx->is_blocked && ctx->is_melee && !ctx->is_ranged &&
            skill_has_buff(tp, "ironhide_gs_sig_melee_reflect")) {
            if (skill_random_float() < 0.90f) {
                float ref_dmg = skill_get_attack(tp) * 0.75f;
                skill_deal_damage(ap, ref_dmg);
                skill_log("IRONHIDE_GS_SIG: P%d reflected %.1f melee dmg to P%d", tp, ref_dmg, ap);
            }
        }
        return;
    }

    // B. G1 铁皮作为攻击方
    if (ap >= 0 && ap < 2 && ironhide_gs_is_self(ctx->attacker_bot_id)) {
        // 0. 近战增益显式 C 伤害结算：覆盖全部真实近战攻击 (!ctx->is_ranged)
        if (!ctx->is_ranged) {
            int arm_melee = skill_count_buffs(ap, "ironhide_gs_armor_melee_buff");
            int sp1_melee = skill_count_buffs(ap, "ironhide_sp1_melee_buff");
            float melee_bonus = 0.20f * (float)arm_melee + 0.35f * (float)sp1_melee;
            if (melee_bonus > 0.0f) {
                float before_dmg = ctx->modified_damage;
                ctx->modified_damage *= (1.0f + melee_bonus);
                skill_log("IRONHIDE_GS_MELEE_DMG: P%d sp=%d arm_melee=%d sp1_melee=%d bonus=+%.0f%% dmg=%.1f->%.1f",
                          ap, ctx->special_index, arm_melee, sp1_melee, melee_bonus * 100.0f, before_dmg, ctx->modified_damage);
            }
        }

        if (ctx->is_blocked) return;

        // 1. M2 命中：若护甲 < 5 层则获得 1 层 2% 护甲，并刷新所有护甲倒计时 (排除 M1 多段 hit_index==1 误触发)
        if (ctx->special_index == 0 && !ctx->is_ranged && ctx->action_type == 2 &&
            skill_get_combo_medium_index(ap) >= 2 && ctx->hit_index == 0) {
            int arm_cnt = ironhide_gs_count_armor(ap);
            if (arm_cnt < 5) {
                skill_apply_buff_dur(ap, "ironhide_gs_m2_armor_up", 10.0f);
            }
            ironhide_gs_refresh_all_armor(ap);
            skill_log("IRONHIDE_GS_M2: P%d M2 hit (armor=%d) -> refreshed all armor", ap, arm_cnt);
        }

        // 2. 重击击中眩晕对手：额外造成 +200% 伤害
        if (ctx->is_heavy && skill_has_buff(tp, "stun")) {
            float extra = ctx->base_damage * 2.0f;
            ctx->modified_damage += extra;
            skill_log("IRONHIDE_GS_HEAVY: P%d Heavy hit stunned P%d -> +200%% bonus damage (+%.1f)", ap, tp, extra);
        }

        // 3. 特殊攻击最后一击命中：每层护甲 10% 几率眩晕 3s；若眩晕则消耗最多 5 层护甲
        if (ctx->special_index > 0 && ctx->is_last_hit && !s_gs_sp_stun_rolled[ap]) {
            s_gs_sp_stun_rolled[ap] = 1;
            int arm_cnt = ironhide_gs_count_armor(ap);
            float chance = (float)arm_cnt * 0.10f;
            if (chance > 1.0f) chance = 1.0f;
            if (arm_cnt > 0 && skill_random_float() < chance) {
                int consume = (arm_cnt > 5) ? 5 : arm_cnt;
                ironhide_gs_consume_armor(ap, consume);
                skill_apply_buff_dur(tp, "ironhide_gs_sp_stun", 3.0f);
                skill_stun_player(tp, 3.0f);
                skill_log("IRONHIDE_GS_STUN: P%d SP%d last hit stunned P%d (3.0s, chance=%.0f%%) -> consumed %d armor",
                          ap, ctx->special_index, tp, chance * 100.0f, consume);
            }
        }
    }
}

BotSkillModule g_module_ironhide_gs = {
    .bot_prefix         = "ironhide_gs",
    .display_name_zh    = "G1铁皮",
    .on_fight_reset     = ironhide_gs_on_fight_reset,
    .on_buff_applied    = ironhide_gs_on_buff_applied,
    .on_block_state     = ironhide_gs_on_block_state,
    .on_special_state   = ironhide_gs_on_special_state,
    .on_simulation_tick = ironhide_gs_on_simulation_tick,
    .on_hit_connected   = ironhide_gs_on_hit_connected,
};

#include "../skill_types.h"
#include "../skill_env.h"
#include <string.h>

// ===========================================================================
// 铁腕 (Strongarm) 底层战斗技能模块
// Bot ID: strongarm_gs
// 职业: 战术系 (Tactician) | 阵营: 汽车人 (Autobot)
// ===========================================================================

enum {
    CIT_HEAVY       = (1 << 0),
    CIT_UNSTOPPABLE = (1 << 1),
    CIT_MELEE_BUFF  = (1 << 2),
    CIT_EVADE       = (1 << 3),
    CIT_DOT         = (1 << 4),
};

static int s_cit_mask[2]            = {0, 0};
static int s_cit_count[2]           = {0, 0};
static int s_active_sp[2]           = {0, 0};
static int s_sp_cashed_done[2]      = {0, 0};
static int s_sp_cashed_count[2]     = {0, 0};
static int s_sp3_last_applied[2]    = {0, 0};

static int s_prev_opp_heavy[2]      = {0, 0};
static int s_prev_opp_unstop[2]     = {0, 0};
static int s_prev_self_dot[2]       = {0, 0};

static int strongarm_is_self(const char* bot_id) {
    return (bot_id && strstr(bot_id, "strongarm") != NULL);
}

static int strongarm_is_prio_target(int opp_idx) {
    const char* faction = skill_get_bot_faction(opp_idx);
    int is_decepticon = (faction && strcmp(faction, "decepticon") == 0);
    int is_brawler = ((skill_get_bot_class(opp_idx) & BOT_CLASS_BRAW) != 0);
    return is_decepticon || is_brawler;
}

static int strongarm_is_decepticon(int opp_idx) {
    const char* faction = skill_get_bot_faction(opp_idx);
    return (faction && strcmp(faction, "decepticon") == 0);
}

static int strongarm_has_break_or_shock(int opp_idx) {
    return skill_has_buff(opp_idx, "armor_break") || skill_has_buff(opp_idx, "shock");
}

static void strongarm_sync_signature_state(int p) {
    if (p < 0 || p > 1 || !strongarm_is_self(skill_get_bot_id(p))) return;
    int opp = 1 - p;
    int active = strongarm_has_break_or_shock(opp);
    int has_sig = skill_has_buff(p, "strongarm_sig_protocol");
    if (active && !has_sig) {
        skill_apply_buff_dur(p, "strongarm_sig_protocol", -1.0f);
    } else if (!active && has_sig) {
        skill_consume_buff(p, "strongarm_sig_protocol", 99);
    }
}

static void strongarm_grant_righteous_melee(int p) {
    if (p < 0 || p > 1 || !strongarm_is_self(skill_get_bot_id(p))) return;
    int cur = skill_count_buffs(p, "strongarm_righteous_melee_buff");
    if (cur < 4) {
        skill_apply_buff_dur(p, "strongarm_righteous_melee_buff", 8.0f);
        skill_log("STRONGARM_RIGHTEOUS: P%d gained 20%% Melee Buff (stacks %d -> %d)", p, cur, cur + 1);
    }
}

static void strongarm_record_citation(int p, int cat_bit, const char* reason) {
    if (p < 0 || p > 1 || !strongarm_is_self(skill_get_bot_id(p))) return;
    if (s_cit_count[p] >= 4) return;
    if ((s_cit_mask[p] & cat_bit) != 0) return;

    s_cit_mask[p] |= cat_bit;
    s_cit_count[p]++;
    skill_apply_buff_dur(p, "strongarm_citation", -1.0f);
    skill_overlay("[%s] 违章罚单 #%d（%s）", p == 0 ? "铁腕" : "敌方铁腕", s_cit_count[p], reason ? reason : "");
    skill_log("STRONGARM_CIT: P%d recorded citation bit=0x%x (%s) -> total=%d",
              p, cat_bit, reason ? reason : "", s_cit_count[p]);
}

static void strongarm_cash_citations(int ap, int sp_lvl) {
    if (ap < 0 || ap > 1 || sp_lvl < 1 || sp_lvl > 3) return;
    if (s_sp_cashed_done[ap]) return;

    s_sp_cashed_done[ap] = 1;
    int live_cnt = skill_count_buffs(ap, "strongarm_citation");
    if (live_cnt > s_cit_count[ap] && live_cnt <= 4) {
        s_cit_count[ap] = live_cnt;
    }
    int cashed = s_cit_count[ap];
    if (cashed > 4) cashed = 4;
    s_sp_cashed_count[ap] = cashed;

    if (cashed > 0) {
        skill_consume_buff(ap, "strongarm_citation", 99);
        s_cit_count[ap] = 0;
        s_cit_mask[ap] = 0;
        skill_overlay("[%s] 核销 %d 张违章罚单！SP%d 伤害 +%d%%",
                      ap == 0 ? "铁腕" : "敌方铁腕", cashed, sp_lvl, cashed * 20);
        skill_log("STRONGARM_CASHOUT: P%d cashed %d citations on SP%d (+%d%% dmg)",
                  ap, cashed, sp_lvl, cashed * 20);
    }
}

static int strongarm_is_dot_mod(const char* mod_id) {
    if (!mod_id || !mod_id[0]) return 0;
    if (strstr(mod_id, "gp_") != NULL || strstr(mod_id, "immune") != NULL || strstr(mod_id, "resist") != NULL) {
        return 0;
    }
    return strstr(mod_id, "bleed") != NULL || strstr(mod_id, "burn") != NULL ||
           strstr(mod_id, "shock") != NULL || strstr(mod_id, "acid") != NULL ||
           strstr(mod_id, "poison") != NULL || strstr(mod_id, "corrode") != NULL;
}

static int strongarm_has_active_dot(int p) {
    return skill_has_buff(p, "bleed") || skill_has_buff(p, "burn") ||
           skill_has_buff(p, "shock") || skill_has_buff(p, "acid");
}

static void strongarm_on_fight_reset(int player_index) {
    if (player_index < 0 || player_index > 1) return;
    s_cit_mask[player_index] = 0;
    s_cit_count[player_index] = 0;
    s_active_sp[player_index] = 0;
    s_sp_cashed_done[player_index] = 0;
    s_sp_cashed_count[player_index] = 0;
    s_sp3_last_applied[player_index] = 0;
    s_prev_opp_heavy[player_index] = 0;
    s_prev_opp_unstop[player_index] = 0;
    s_prev_self_dot[player_index] = 0;
}

static void strongarm_on_simulation_tick(uint64_t now_ms) {
    (void)now_ms;
    for (int p = 0; p < 2; p++) {
        if (!strongarm_is_self(skill_get_bot_id(p))) continue;
        int opp = 1 - p;

        // 1. 觉醒状态同步 (+20% 格挡精通)
        strongarm_sync_signature_state(p);

        // 2. 罚单边沿检测：重击发起、不可阻挡、DOT减益（兼容模拟器和真实战斗）
        int opp_heavy = skill_is_heavy_attacking(opp) ? 1 : 0;
        if (opp_heavy && !s_prev_opp_heavy[p]) {
            strongarm_record_citation(p, CIT_HEAVY, "重击");
        }
        s_prev_opp_heavy[p] = opp_heavy;

        int opp_unstop = skill_is_unstoppable(opp) ? 1 : 0;
        if (opp_unstop && !s_prev_opp_unstop[p]) {
            strongarm_record_citation(p, CIT_UNSTOPPABLE, "不可阻挡");
        }
        s_prev_opp_unstop[p] = opp_unstop;

        int self_dot = strongarm_has_active_dot(p) ? 1 : 0;
        if (self_dot && !s_prev_self_dot[p]) {
            strongarm_record_citation(p, CIT_DOT, "持续伤害");
        }
        s_prev_self_dot[p] = self_dot;
    }
}

static void strongarm_on_attack_start(int player_index, int action_type) {
    if (player_index < 0 || player_index > 1) return;
    int opp = 1 - player_index;
    if (strongarm_is_self(skill_get_bot_id(opp)) && (action_type == 4 || action_type == 0x100)) {
        if (!s_prev_opp_heavy[opp]) {
            s_prev_opp_heavy[opp] = 1;
            strongarm_record_citation(opp, CIT_HEAVY, "重击");
        }
    }
}

static void strongarm_on_buff_applied(SkillBuffAppliedContext* ctx) {
    if (!ctx || !ctx->modifier_id) return;
    int tp = ctx->target_player_index;
    if (tp >= 0 && tp <= 1 && strongarm_is_self(skill_get_bot_id(tp))) {
        if (strongarm_is_dot_mod(ctx->modifier_id)) {
            s_prev_self_dot[tp] = 1;
            strongarm_record_citation(tp, CIT_DOT, "持续伤害");
        }
    }
}

static void strongarm_on_opponent_buff_applied(SkillBuffAppliedContext* ctx) {
    if (!ctx || !ctx->modifier_id) return;
    int opp_tp = ctx->target_player_index;
    if (opp_tp < 0 || opp_tp > 1) return;
    int p = 1 - opp_tp;
    if (!strongarm_is_self(skill_get_bot_id(p))) return;

    const char* id = ctx->modifier_id;
    if (strstr(id, "debuff") != NULL || strstr(id, "break") != NULL ||
        strstr(id, "pierce") != NULL || strstr(id, "evade") != NULL ||
        strstr(id, "resist") != NULL || strstr(id, "gp_") != NULL) {
        strongarm_sync_signature_state(p);
        return;
    }

    if (strstr(id, "unstop") != NULL) {
        s_prev_opp_unstop[p] = 1;
        strongarm_record_citation(p, CIT_UNSTOPPABLE, "不可阻挡");
    } else if (strstr(id, "melee") != NULL &&
               (strstr(id, "buff") != NULL || strstr(id, "boost") != NULL ||
                strstr(id, "bonus") != NULL || strstr(id, "charge") != NULL)) {
        strongarm_record_citation(p, CIT_MELEE_BUFF, "近战增益");
    }

    strongarm_sync_signature_state(p);
}

static void strongarm_on_evade_triggered(int evader_player_index, int is_ranged) {
    (void)is_ranged;
    if (evader_player_index < 0 || evader_player_index > 1) return;
    int strongarm_idx = 1 - evader_player_index;
    if (strongarm_is_self(skill_get_bot_id(strongarm_idx))) {
        strongarm_record_citation(strongarm_idx, CIT_EVADE, "规避");
    }
}

static void strongarm_on_attack_ended(SkillAttackEndContext* ctx) {
    if (!ctx) return;
    int ap = ctx->attacker_player_index;
    if (ap >= 0 && ap <= 1 && strongarm_is_self(ctx->attacker_bot_id)) {
        if ((ctx->flags & (HIT_FLAG_EVADED | HIT_FLAG_AVOIDED)) != 0) {
            strongarm_record_citation(ap, CIT_EVADE, "规避");
        }
    }
}

static void strongarm_on_special_state(int player_index, int sp_level, int entered) {
    if (player_index < 0 || player_index > 1) return;
    if (!strongarm_is_self(skill_get_bot_id(player_index))) return;

    int tp = 1 - player_index;
    if (entered) {
        s_active_sp[player_index] = sp_level;
        s_sp_cashed_done[player_index] = 0;
        s_sp_cashed_count[player_index] = 0;
        s_sp3_last_applied[player_index] = 0;
    } else {
        if (sp_level == 3) {
            // SP3 结束：100% 施加 12 秒能量锁定
            skill_apply_buff_dur(tp, "strongarm_sp3_power_lock", 12.0f);
            skill_set_power_lock(tp, 12000);
            skill_overlay("[%s] SP3 执法封锁！对手能量锁定 12 秒！", player_index == 0 ? "铁腕" : "敌方铁腕");
            skill_log("STRONGARM_SP3_END: P%d exited SP3 -> applied 12.0s Power Lock on P%d", player_index, tp);
        }
        s_active_sp[player_index] = 0;
        s_sp_cashed_done[player_index] = 0;
        s_sp_cashed_count[player_index] = 0;
        s_sp3_last_applied[player_index] = 0;
    }
}

static int strongarm_on_unblockable_check(int attacker_player_index, int* out_unblockable) {
    if (attacker_player_index < 0 || attacker_player_index > 1 || !out_unblockable) return 0;
    if (!strongarm_is_self(skill_get_bot_id(attacker_player_index))) return 0;

    // 仅 SP2 最后一击触发执法破防不可防御
    if (s_active_sp[attacker_player_index] != 2 || !skill_is_current_hit_last()) {
        return 0;
    }

    int tp = 1 - attacker_player_index;
    int eff_cit = s_sp_cashed_done[attacker_player_index]
                      ? s_sp_cashed_count[attacker_player_index]
                      : s_cit_count[attacker_player_index];

    if (strongarm_has_break_or_shock(tp) || eff_cit >= 3) {
        *out_unblockable = 1;
        skill_log("STRONGARM_SP2_UNBLOCKABLE: P%d SP2 last hit unblockable (debuffed=%d, cashed=%d)",
                  attacker_player_index, strongarm_has_break_or_shock(tp), eff_cit);
        return 1;
    }
    return 0;
}

static void strongarm_on_hit_connected(SkillHitContext* ctx) {
    if (!ctx) return;
    int ap = ctx->attacker_player_index;
    int tp = ctx->target_player_index;

    // =========================================================================
    // A. 铁腕作为受击/防御方
    // =========================================================================
    if (tp >= 0 && tp <= 1 && strongarm_is_self(ctx->target_bot_id)) {
        strongarm_sync_signature_state(tp);

        // SP3 霸天虎 30% 攻击减益：由 C 在 on_hit_connected 显式扣减伤害
        if (ap >= 0 && ap <= 1) {
            int atk_debuff_cnt = skill_count_buffs(ap, "strongarm_sp3_attack_debuff");
            if (atk_debuff_cnt > 0) {
                float red = 0.30f * (float)atk_debuff_cnt;
                if (red > 0.75f) red = 0.75f;
                ctx->modified_damage *= (1.0f - red);
            }
        }

        // 被动：格挡对手近战攻击或被重击命中时，50% 获 1 层 25% 护甲（6秒，最多3层）
        int trigger_armor = (ctx->is_blocked && !ctx->is_ranged) || (!ctx->is_blocked && ctx->is_heavy);
        if (trigger_armor && skill_random_float() < 0.50f) {
            if (skill_count_buffs(tp, "strongarm_passive_armor_up") < 3) {
                skill_apply_buff_dur(tp, "strongarm_passive_armor_up", 6.0f);
                skill_log("STRONGARM_ARMOR: P%d gained 25%% Armor Up 6.0s (blocked=%d heavy=%d)",
                          tp, ctx->is_blocked, ctx->is_heavy);
            }
        }
        return;
    }

    // =========================================================================
    // B. 铁腕作为攻击方
    // =========================================================================
    if (ap < 0 || ap > 1 || !strongarm_is_self(ctx->attacker_bot_id)) return;
    if (tp < 0 || tp > 1) return;

    float dur_mult = strongarm_is_prio_target(tp) ? 1.35f : 1.0f;

    // 1. 觉醒【警例至上】：对手存在破甲或震击减益时，铁腕攻击获得 100% 护甲穿透
    strongarm_sync_signature_state(ap);
    if (strongarm_has_break_or_shock(tp)) {
        ctx->armor_penetration = 1.0f;
    }

    // 2. 【正义重拳】近战增益显式 C 结算（覆盖所有近战打击及 SP 近战，!ctx->is_ranged）
    if (!ctx->is_ranged) {
        int melee_stacks = skill_count_buffs(ap, "strongarm_righteous_melee_buff");
        if (melee_stacks > 0) {
            ctx->modified_damage *= (1.0f + 0.20f * (float)melee_stacks);
        }
    }

    // 3. 重击【违章没收】：100% 驱散对手 1 个攻击/近战/护甲增益 + 100% 25%破甲（7s * dur_mult）
    if (!ctx->is_blocked && ctx->special_index == 0 && ctx->is_heavy) {
        char removed_id[64] = {0};
        if (skill_dispel_random_buff_by_mask(tp, 1 | 2 | 4, removed_id, sizeof(removed_id)) > 0) {
            strongarm_grant_righteous_melee(ap);
            skill_overlay("[%s] 违章没收！驱散 %s", ap == 0 ? "铁腕" : "敌方铁腕", removed_id);
        }
        skill_apply_buff_dur(tp, "strongarm_heavy_armor_break", 7.0f * dur_mult);
        strongarm_grant_righteous_melee(ap);
        strongarm_sync_signature_state(ap);
    }

    // 4. 特殊技：核销全部违章罚单（每张 +20% 伤害）+ SP1/SP2/SP3 专属效果
    if (ctx->special_index >= 1 && ctx->special_index <= 3) {
        if (s_active_sp[ap] != ctx->special_index) {
            s_active_sp[ap] = ctx->special_index;
            s_sp_cashed_done[ap] = 0;
            s_sp3_last_applied[ap] = 0;
        }
        strongarm_cash_citations(ap, ctx->special_index);
        int cashed = s_sp_cashed_count[ap];
        if (cashed > 0) {
            ctx->modified_damage *= (1.0f + 0.20f * (float)cashed);
        }

        // SP1：每击 50% 震击（4s）；最后一击若对手破甲或核销>=3张罚单则80%（核销>=3为100%）眩晕2.5s
        if (ctx->special_index == 1 && !ctx->is_blocked) {
            int opp_had_break = skill_has_buff(tp, "armor_break");
            if (skill_random_float() < 0.50f) {
                skill_apply_buff_dur(tp, "strongarm_sp1_shock", 4.0f * dur_mult);
                strongarm_sync_signature_state(ap);
            }
            if (ctx->is_last_hit && (opp_had_break || cashed >= 3)) {
                float stun_chance = (cashed >= 3) ? 1.00f : 0.80f;
                if (skill_random_float() < stun_chance) {
                    skill_apply_buff_dur(tp, "strongarm_sp1_stun", 2.5f);
                    skill_stun_player(tp, 2.5f);
                    skill_log("STRONGARM_SP1_STUN: P%d stunned P%d 2.5s (cashed=%d break=%d chance=%.2f)",
                              ap, tp, cashed, opp_had_break, stun_chance);
                }
            }
        }
        // SP2：第1击移除全部护甲；第2击40%破甲（8s）；最后一击满足条件额外+50%特殊伤害
        else if (ctx->special_index == 2) {
            if (ctx->is_last_hit && (strongarm_has_break_or_shock(tp) || cashed >= 3)) {
                ctx->modified_damage *= 1.50f;
                skill_log("STRONGARM_SP2_BONUS: P%d last hit +50%% SP dmg (cashed=%d debuff=%d)",
                          ap, cashed, strongarm_has_break_or_shock(tp));
            }
            if (!ctx->is_blocked) {
                if (ctx->hit_index == 0) {
                    int removed = skill_dispel_all_armor_buffs(tp);
                    for (int i = 0; i < removed; i++) {
                        strongarm_grant_righteous_melee(ap);
                    }
                    if (removed > 0) {
                        skill_overlay("[%s] SP2 违章拆甲！移除 %d 层护甲！", ap == 0 ? "铁腕" : "敌方铁腕", removed);
                    }
                }
                if (ctx->hit_index == 1 || ctx->is_last_hit) {
                    skill_apply_buff_dur(tp, "strongarm_sp2_armor_break", 8.0f * dur_mult);
                    strongarm_grant_righteous_melee(ap);
                    strongarm_sync_signature_state(ap);
                }
            }
        }
        // SP3：最后一击 100% 高压震击（6s 120%ATK），对霸天虎额外30%攻击减益（10s），核销>=3张永久禁SP3
        else if (ctx->special_index == 3 && ctx->is_last_hit && !s_sp3_last_applied[ap]) {
            s_sp3_last_applied[ap] = 1;
            skill_apply_buff_dur(tp, "strongarm_sp3_shock", 6.0f * dur_mult);
            strongarm_sync_signature_state(ap);
            if (strongarm_is_decepticon(tp)) {
                skill_apply_buff_dur(tp, "strongarm_sp3_attack_debuff", 10.0f);
            }
            if (cashed >= 3) {
                skill_apply_buff_dur(tp, "strongarm_sp3_disable_sp3", -1.0f);
                skill_overlay("[%s] 吊销执照！永久禁用对手特殊技3！", ap == 0 ? "铁腕" : "敌方铁腕");
                skill_log("STRONGARM_SP3_REVOKE: P%d permanently disabled P%d SP3 (cashed=%d)", ap, tp, cashed);
            }
        }
    }
}

BotSkillModule g_module_strongarm = {
    .bot_prefix = "strongarm",
    .display_name_zh = "铁腕",
    .on_fight_reset = strongarm_on_fight_reset,
    .on_simulation_tick = strongarm_on_simulation_tick,
    .on_attack_start = strongarm_on_attack_start,
    .on_buff_applied = strongarm_on_buff_applied,
    .on_opponent_buff_applied = strongarm_on_opponent_buff_applied,
    .on_evade_triggered = strongarm_on_evade_triggered,
    .on_attack_ended = strongarm_on_attack_ended,
    .on_special_state = strongarm_on_special_state,
    .on_unblockable_check = strongarm_on_unblockable_check,
    .on_hit_connected = strongarm_on_hit_connected,
};

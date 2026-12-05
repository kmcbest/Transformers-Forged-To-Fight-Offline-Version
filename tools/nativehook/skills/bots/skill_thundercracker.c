#include "../skill_types.h"
#include "../skill_env.h"
#include <string.h>

// ===========================================================================
// 惊天雷 (Thundercracker Leader 2015) 技能模块
// Bot ID: thundercracker_gs_leader2015
// ===========================================================================
// 1. 被动 近战0暴: 所有攻击不产生暴击，强制纯白字且不触发敌方暴击被动
// 2. 被动 近战刷新: 成功的近战攻击刷新所有近战增益倒计时
// 3. 被动 侧闪: 近战距离侧闪刷新所有近战增益倒计时；侧闪时敌人使用近战攻击获 0.2s 不可阻挡
// 4. 被动 净化并燃烧: 重击开始时净化流血/燃烧/震击/酸液/逆火/目眩，重击命中按净化数量施加 7s 80% 燃烧
// 5. 被动 近战增益: 远程攻击命中获得 1 层 10% 近战增益 (0.9s)
// 6. 被动 格挡宗师: 格挡近战减伤 15% (地面车辆额外 15%)；即时格挡刷新所有近战增益，
//                   即时格挡地面车辆重击获 1 层 10% 近战增益
// 7. 觉醒 上升: 无减益时每 5 次连续近战攻击获 1 层 17% 近战增益 (7s)；
//               近战攻击 20% 概率净化任意减益；开局对手有攻击力增益时获 1 层 20% 永久攻击力增益
// 8. SP1: 除第 1 击外获得 1 层 10% 近战增益 (2s)
// 9. SP2: 每层近战增益额外 +2% 特殊伤害
// 10. SP3: 末击施加 6s 110% ATK 震击 (自身每层近战+2%, 对手每层增益+5%)
// ===========================================================================

static int      s_purified_count[2]     = {0, 0};
static int      s_melee_streak[2]       = {0, 0};
static uint64_t s_fight_start_ms[2]     = {0, 0};
static int      s_start_atk_checked[2]  = {0, 0};
static int      s_refreshing_melee[2]   = {0, 0};

static int tc_is_self(const char* bid) {
    return (bid != NULL && strstr(bid, "thundercracker") != NULL);
}

static int tc_is_ground_vehicle(const char* bid) {
    if (!bid || !bid[0]) return 0;
    // 排除所有飞行/战机/直升机系角色
    static const char* const k_flyers[] = {
        "acidstorm", "bitstream", "hotlink", "ionstorm", "novastorm",
        "skywarp", "starscream", "sunstorm", "thundercracker", "fte_stars",
        "dirge", "ramjet", "thrust", "slipstream", "jetfire",
        "cyclonus", "blitzwing", "blackout", "grindor", "megatron_cin_rotf",
        "galvatron", "windblade", "starsaber", "blastoff", "vortex", NULL
    };
    for (int i = 0; k_flyers[i] != NULL; i++) {
        if (strstr(bid, k_flyers[i]) != NULL) return 0;
    }
    // 排除所有野兽/虫类/鲨鱼精角色
    static const char* const k_beasts[] = {
        "optimusprimal", "cheetor", "rhinox", "dinobot", "grimlock",
        "waspinator", "scorponok", "swoop", "kickback", "sharkticon",
        "tantrum", NULL
    };
    for (int i = 0; k_beasts[i] != NULL; i++) {
        if (strstr(bid, k_beasts[i]) != NULL) return 0;
    }
    return 1;
}

static int tc_purify_curable_debuffs(int p) {
    static const char* const k_pats[] = {
        "bleed", "burn", "shock", "acid", "poison", "backfire", "daze", NULL
    };
    int purified = 0;
    for (int i = 0; k_pats[i] != NULL; i++) {
        int cnt = skill_count_buffs(p, k_pats[i]);
        if (cnt > 0) {
            skill_consume_buff(p, k_pats[i], cnt);
            purified += cnt;
        }
    }
    return purified;
}

static int tc_count_all_debuffs(int p) {
    static const char* const k_debuffs[] = {
        "bleed", "burn", "shock", "acid", "poison", "backfire",
        "daze", "armor_break", "attack_debuff", "power_lock",
        "power_leak", "heal_block", "stun", NULL
    };
    int total = 0;
    for (int i = 0; k_debuffs[i] != NULL; i++) {
        total += skill_count_buffs(p, k_debuffs[i]);
    }
    return total;
}

static int tc_purify_one_debuff(int p) {
    static const char* const k_debuffs[] = {
        "bleed", "burn", "shock", "acid", "poison", "backfire",
        "daze", "armor_break", "attack_debuff", "power_lock",
        "power_leak", "heal_block", NULL
    };
    for (int i = 0; k_debuffs[i] != NULL; i++) {
        if (skill_count_buffs(p, k_debuffs[i]) > 0) {
            skill_consume_buff(p, k_debuffs[i], 1);
            return 1;
        }
    }
    return 0;
}

static void tc_refresh_one_melee(int p, const char* mod_id, float dur) {
    int cnt = skill_count_buffs(p, mod_id);
    if (cnt <= 0) return;
    skill_consume_buff(p, mod_id, cnt);
    for (int i = 0; i < cnt; i++) {
        skill_apply_buff_dur(p, mod_id, dur);
    }
}

static void tc_refresh_all_melee_buffs(int p) {
    if (p < 0 || p >= 2 || s_refreshing_melee[p]) return;
    s_refreshing_melee[p] = 1;
    tc_refresh_one_melee(p, "thundercracker_ranged_melee_buff", 0.9f);
    tc_refresh_one_melee(p, "thundercracker_sp1_melee_buff", 2.0f);
    tc_refresh_one_melee(p, "thundercracker_parry_melee_buff", 6.0f);
    tc_refresh_one_melee(p, "thundercracker_sig_melee_buff", 7.0f);
    s_refreshing_melee[p] = 0;
}

static int tc_total_melee_stacks(int p) {
    if (p < 0 || p >= 2) return 0;
    return skill_count_buffs(p, "thundercracker_ranged_melee_buff")
         + skill_count_buffs(p, "thundercracker_sp1_melee_buff")
         + skill_count_buffs(p, "thundercracker_parry_melee_buff")
         + skill_count_buffs(p, "thundercracker_sig_melee_buff");
}

static int tc_opponent_has_atk_buff(int opp) {
    static const char* const k_atk_pats[] = {
        "attack_buff", "atk_buff", "atk_boost", "atk_up", "melee_buff", "ranged_boost", "fury", NULL
    };
    for (int i = 0; k_atk_pats[i] != NULL; i++) {
        if (skill_has_buff(opp, k_atk_pats[i])) return 1;
    }
    return 0;
}

static int tc_count_opponent_buffs(int opp) {
    static const char* const k_buff_pats[] = {
        "armor_up", "shield", "attack_buff", "melee_buff", "ranged_boost",
        "unstoppable", "evade", "crit_rate", "crit_damage", "power_gain",
        "power_rate", "regen", "frenzy", NULL
    };
    int total = 0;
    for (int i = 0; k_buff_pats[i] != NULL; i++) {
        total += skill_count_buffs(opp, k_buff_pats[i]);
    }
    return total;
}

static void tc_check_start_atk_buff(int p) {
    if (p < 0 || p >= 2 || s_start_atk_checked[p]) return;
    if (!tc_is_self(skill_get_bot_id(p))) return;
    int opp = 1 - p;
    if (tc_opponent_has_atk_buff(opp)) {
        s_start_atk_checked[p] = 1;
        skill_apply_buff_dur(p, "thundercracker_sig_atk_buff", -1.0f);
        skill_overlay("[%s] 上升共鸣！侦测敌方攻击增益，获得 20%% 永久攻击增益！",
                      p == 0 ? "惊天雷" : "敌方惊天雷");
        skill_log("THUNDERCRACKER_SIG: P%d detected opponent P%d attack buff at start -> +20%% perm ATK buff", p, opp);
    }
}

static void thundercracker_on_fight_reset(int player_index) {
    if (player_index < 0 || player_index >= 2) return;
    s_purified_count[player_index]    = 0;
    s_melee_streak[player_index]      = 0;
    s_fight_start_ms[player_index]    = skill_now_ms();
    s_start_atk_checked[player_index] = 0;
    s_refreshing_melee[player_index]  = 0;
}

static void thundercracker_on_simulation_tick(uint64_t now_ms) {
    for (int p = 0; p < 2; p++) {
        if (!tc_is_self(skill_get_bot_id(p))) continue;
        if (s_fight_start_ms[p] == 0) s_fight_start_ms[p] = now_ms;
        if (!s_start_atk_checked[p] && now_ms >= s_fight_start_ms[p] && (now_ms - s_fight_start_ms[p] <= 6000ULL)) {
            tc_check_start_atk_buff(p);
        }
    }
}

static void thundercracker_on_opponent_buff_applied(SkillBuffAppliedContext* ctx) {
    if (!ctx) return;
    int tc_p = 1 - ctx->target_player_index;
    if (tc_p < 0 || tc_p >= 2) return;
    if (!tc_is_self(skill_get_bot_id(tc_p))) return;
    uint64_t now_ms = skill_now_ms();
    if (!s_start_atk_checked[tc_p] && s_fight_start_ms[tc_p] > 0 &&
        now_ms >= s_fight_start_ms[tc_p] && (now_ms - s_fight_start_ms[tc_p] <= 6000ULL)) {
        tc_check_start_atk_buff(tc_p);
    }
}

static int thundercracker_on_crit_chance_mod(int player_index, int atk_level, float* out_bonus) {
    (void)atk_level;
    if (player_index < 0 || player_index >= 2 || !out_bonus) return 0;
    if (!tc_is_self(skill_get_bot_id(player_index))) return 0;
    *out_bonus = -10.0f; // 惊天雷所有攻击不产生暴击，彻底阻止触发敌方暴击被动
    return 1;
}

static void thundercracker_on_attack_start(int player_index, int action_type) {
    if (player_index < 0 || player_index >= 2) return;
    if (!tc_is_self(skill_get_bot_id(player_index))) return;

    // 重击开始时净化流血/燃烧/震击/酸液/逆火/目眩
    if (action_type == 4 || action_type == 0x100) {
        int purified = tc_purify_curable_debuffs(player_index);
        if (purified > 0) {
            s_purified_count[player_index] += purified;
            skill_overlay("[%s] 重击净化 %d 层减益！命中将转化为燃烧！",
                          player_index == 0 ? "惊天雷" : "敌方惊天雷", purified);
            skill_log("THUNDERCRACKER_PURIFY: P%d Heavy start purified %d debuffs (queued=%d)",
                      player_index, purified, s_purified_count[player_index]);
        }
    }
}

static void thundercracker_on_attack_ended(SkillAttackEndContext* ctx) {
    if (!ctx) return;
    int ap = ctx->attacker_player_index;
    if (ap < 0 || ap >= 2 || !tc_is_self(ctx->attacker_bot_id)) return;
    if (ctx->attack_level == 4 && ctx->is_last_hit && ctx->is_missed) {
        if (s_purified_count[ap] > 0) {
            skill_log("THUNDERCRACKER_PURIFY: P%d Heavy missed -> cleared %d queued burn(s)", ap, s_purified_count[ap]);
            s_purified_count[ap] = 0;
        }
    }
}

static void thundercracker_on_dodge_enter(int p) {
    if (p < 0 || p >= 2 || !tc_is_self(skill_get_bot_id(p))) return;
    uint64_t now_ms  = skill_now_ms();
    uint64_t side_ms = skill_get_last_sidestep_ms(p);
    uint64_t back_ms = skill_get_last_backdash_ms(p);
    int is_sidestep = (side_ms > back_ms && now_ms >= side_ms && (now_ms - side_ms <= 120ULL));
    if (!is_sidestep) return;

    // 近战距离进行侧闪 -> 刷新所有近战增益倒计时
    if (skill_is_in_melee_range(p) || skill_get_opponent_distance(p) <= 4.5f) {
        tc_refresh_all_melee_buffs(p);
        skill_log("THUNDERCRACKER_SIDESTEP: P%d sidestepped in melee range -> refreshed melee buffs", p);

        int opp = 1 - p;
        int opp_melee = (skill_is_melee_attacking(opp) ||
                         skill_is_heavy_attacking(opp) ||
                         skill_is_dash_attacking(opp) ||
                         (skill_get_last_melee_ms(opp) > 0 && now_ms >= skill_get_last_melee_ms(opp) && (now_ms - skill_get_last_melee_ms(opp) <= 450ULL)));
        if (opp_melee) {
            skill_set_unstoppable(p, 200ULL);
            skill_apply_buff_dur(p, "thundercracker_sidestep_unstoppable", 0.2f);
            skill_overlay("[%s] 侧闪迎敌！刷新近战增益并获得 0.2 秒不可阻挡！",
                          p == 0 ? "惊天雷" : "敌方惊天雷");
            skill_log("THUNDERCRACKER_SIDESTEP: P%d opponent attacking melee -> 0.2s Unstoppable", p);
        }
    }
}

static void thundercracker_on_hitreact_enter(int p) {
    if (p < 0 || p >= 2 || !tc_is_self(skill_get_bot_id(p))) return;
    s_melee_streak[p] = 0;
}

static void thundercracker_on_hit_connected(SkillHitContext* ctx) {
    if (!ctx) return;

    // 一、惊天雷作为防御/受击方：格挡宗师
    if (tc_is_self(ctx->target_bot_id)) {
        int tp = ctx->target_player_index;
        int is_ground_veh = tc_is_ground_vehicle(ctx->attacker_bot_id);

        if (ctx->is_blocked) {
            if (ctx->is_melee) {
                float blk_mult = is_ground_veh ? 0.70f : 0.85f;
                ctx->modified_damage *= blk_mult;
                skill_log("THUNDERCRACKER_BLOCK: P%d blocked melee from %s (ground_veh=%d) -> dmg x%.2f",
                          tp, ctx->attacker_bot_id ? ctx->attacker_bot_id : "?", is_ground_veh, blk_mult);
            }

            uint64_t now_ms = skill_now_ms();
            uint64_t block_start = skill_get_block_enter_ms(tp);
            uint64_t held_ms = (block_start > 0 && now_ms >= block_start) ? (now_ms - block_start) : 999999ULL;
            if (held_ms <= 380ULL) {
                tc_refresh_all_melee_buffs(tp);
                skill_log("THUNDERCRACKER_PARRY: P%d instant block (%llums) refreshed all melee buffs",
                          tp, (unsigned long long)held_ms);
                if (ctx->is_heavy && is_ground_veh && skill_get_hp_ratio(tp) > 0.14f) {
                    skill_apply_buff_dur(tp, "thundercracker_parry_melee_buff", 6.0f);
                    skill_apply_buff_dur(tp, "thundercracker_block_master", 1.5f);
                    skill_overlay("[%s] 格挡宗师！招架车辆重击获 10%% 近战增益！",
                                  tp == 0 ? "惊天雷" : "敌方惊天雷");
                }
            }
        } else {
            s_melee_streak[tp] = 0;
        }
    }

    // 二、惊天雷作为攻击方
    if (tc_is_self(ctx->attacker_bot_id)) {
        int ap = ctx->attacker_player_index;
        int tp = ctx->target_player_index;

        // 1. 全攻击零暴击：强制白字伤害
        ctx->is_crit = false;

        // 2. 近战增益伤害结算 (普通近战/重击): ranged/sp1/parry 各 +10%, sig 各 +17%
        if (ctx->is_melee && ctx->special_index == 0) {
            int c10 = skill_count_buffs(ap, "thundercracker_ranged_melee_buff")
                    + skill_count_buffs(ap, "thundercracker_sp1_melee_buff")
                    + skill_count_buffs(ap, "thundercracker_parry_melee_buff");
            int c17 = skill_count_buffs(ap, "thundercracker_sig_melee_buff");
            float boost = 1.0f + 0.10f * (float)c10 + 0.17f * (float)c17;
            if (boost > 1.0f) {
                ctx->modified_damage *= boost;
                skill_log("THUNDERCRACKER_MELEE_DMG: P%d melee dmg x%.2f (10%%x%d, 17%%x%d)",
                          ap, boost, c10, c17);
            }
        }

        // 3. 远程攻击命中：获得 1 层 10% 近战增益 (0.9s)
        if (ctx->is_ranged && ctx->special_index == 0 && !ctx->is_blocked) {
            skill_apply_buff_dur(ap, "thundercracker_ranged_melee_buff", 0.9f);
            skill_log("THUNDERCRACKER_RANGED: P%d ranged hit -> +10%% melee buff (0.9s)", ap);
        }

        // 4. 成功的近战攻击：刷新近战增益 + 上升觉醒 (20%净化 / 无减益每5次近战+17%)
        if (ctx->is_melee && !ctx->is_blocked) {
            tc_refresh_all_melee_buffs(ap);

            int debuffs = tc_count_all_debuffs(ap);
            if (debuffs > 0) {
                if (skill_random_float() < 0.20f) {
                    tc_purify_one_debuff(ap);
                    skill_overlay("[%s] 上升净化！近战击散 1 层减益！",
                                  ap == 0 ? "惊天雷" : "敌方惊天雷");
                    skill_log("THUNDERCRACKER_SIG: P%d melee purified 1 debuff (20%% roll)", ap);
                }
            } else {
                s_melee_streak[ap]++;
                if (s_melee_streak[ap] >= 5) {
                    s_melee_streak[ap] = 0;
                    skill_apply_buff_dur(ap, "thundercracker_sig_melee_buff", 7.0f);
                    skill_overlay("[%s] 上升连击！获 17%% 近战增益 (7秒)！",
                                  ap == 0 ? "惊天雷" : "敌方惊天雷");
                    skill_log("THUNDERCRACKER_SIG: P%d 5 clean melee hits -> +17%% melee buff (7.0s)", ap);
                }
            }
        }

        // 5. 重击净化转燃烧：未格挡末击施加 s_purified_count 层 7s 80% 燃烧，格挡则清空
        if (ctx->is_heavy && ctx->is_last_hit) {
            if (!ctx->is_blocked && s_purified_count[ap] > 0) {
                int n = s_purified_count[ap];
                for (int i = 0; i < n; i++) {
                    skill_apply_buff_dur(tp, "thundercracker_purify_burn", 7.0f);
                }
                skill_overlay("[%s] 重击反噬！施加 %d 层 80%% 燃烧 (7秒)！",
                              ap == 0 ? "惊天雷" : "敌方惊天雷", n);
                skill_log("THUNDERCRACKER_PURIFY_BURN: P%d heavy hit applied %d burn stack(s) to P%d", ap, n, tp);
            }
            s_purified_count[ap] = 0;
        }

        // 6. SP1：除第 1 击外，所有攻击获 1 层 10% 近战增益 (2s)
        if (ctx->special_index == 1 && ctx->hit_index >= 1) {
            skill_apply_buff_dur(ap, "thundercracker_sp1_melee_buff", 2.0f);
            skill_log("THUNDERCRACKER_SP1: P%d hit %d -> +10%% melee buff (2.0s)", ap, ctx->hit_index);
        }

        // 7. SP2：每层近战增益额外增加 2% 特殊伤害
        if (ctx->special_index == 2) {
            int m = tc_total_melee_stacks(ap);
            if (m > 0) {
                float sp_mult = 1.0f + 0.02f * (float)m;
                ctx->modified_damage *= sp_mult;
                skill_log("THUNDERCRACKER_SP2: P%d %d melee stacks -> SP2 dmg x%.2f", ap, m, sp_mult);
            }
        }

        // 8. SP3：末击施加 6s 110% ATK 震击 (自身每层近战+2%, 对手每层增益+5%)
        if (ctx->special_index == 3 && ctx->is_last_hit && !ctx->is_blocked) {
            int m = tc_total_melee_stacks(ap);
            int opp_b = tc_count_opponent_buffs(tp);
            float shock_mult = 1.0f + 0.02f * (float)m + 0.05f * (float)opp_b;
            int prior_dots = skill_count_buffs(tp, "shock")
                           + skill_count_buffs(tp, "burn")
                           + skill_count_buffs(tp, "bleed");
            skill_apply_buff_dur(tp, "thundercracker_sp3_shock", 6.0f);
            if ((m > 0 || opp_b > 0) && prior_dots == 0) {
                skill_modify_active_dots(tp, shock_mult, 1.0f);
            }
            skill_overlay("[%s] SP3 粉碎震击！(倍率 %.0f%%)",
                          ap == 0 ? "惊天雷" : "敌方惊天雷", shock_mult * 110.0f);
            skill_log("THUNDERCRACKER_SP3: P%d shocked P%d (6s, melee=%d, opp_buffs=%d, mult=%.2fx)",
                      ap, tp, m, opp_b, shock_mult);
        }
    }
}

BotSkillModule g_module_thundercracker = {
    .bot_prefix                = "thundercracker",
    .display_name_zh           = "惊天雷",
    .on_hit_connected          = thundercracker_on_hit_connected,
    .on_opponent_buff_applied  = thundercracker_on_opponent_buff_applied,
    .on_crit_chance_mod        = thundercracker_on_crit_chance_mod,
    .on_fight_reset            = thundercracker_on_fight_reset,
    .on_simulation_tick        = thundercracker_on_simulation_tick,
    .on_dodge_enter            = thundercracker_on_dodge_enter,
    .on_hitreact_enter         = thundercracker_on_hitreact_enter,
    .on_attack_start           = thundercracker_on_attack_start,
    .on_attack_ended           = thundercracker_on_attack_ended,
};

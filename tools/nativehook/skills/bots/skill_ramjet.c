#include "../skill_types.h"
#include "../skill_env.h"
#include <stdio.h>
#include <string.h>

// 喷气机 (Ramjet) 技能模块
// 迁移自 hook.c: SP1 随机 1~4 层燃烧叠层门禁

static int s_ramjet_s1_stacks = 0;

static void ramjet_on_hit_begin(void) {
    s_ramjet_s1_stacks = 0;
}

static void ramjet_on_fight_reset(int player_index) {
    (void)player_index;
    s_ramjet_s1_stacks = 0;
}

static int ramjet_on_test_roll(SkillTestRollContext* ctx, int* out_res) {
    if (!ctx || !ctx->modifier_id || !out_res) return 0;

    if (strstr(ctx->modifier_id, "ramjet_s1_burn_stack_") != NULL) {
        int stack_idx = 2;
        if (strstr(ctx->modifier_id, "stack_3") != NULL) stack_idx = 3;
        else if (strstr(ctx->modifier_id, "stack_4") != NULL) stack_idx = 4;

        *out_res = (s_ramjet_s1_stacks >= stack_idx) ? 1 : 0;
        return 1;
    }

    if (strstr(ctx->modifier_id, "ramjet_heavy_burn_stun") != NULL) {
        if (!skill_is_burning(ctx->target_player_index)) {
            *out_res = 0;
            return 1;
        }
    }

    return 0;
}

static void ramjet_on_test_roll_post(SkillTestRollContext* ctx, int roll_result) {
    if (!ctx || !ctx->modifier_id) return;

    if (strcmp(ctx->modifier_id, "ramjet_s1_burn") == 0) {
        if (roll_result) {
            int n = 1 + (int)(skill_random_float() * 4.0f);
            if (n < 1) n = 1;
            if (n > 4) n = 4;
            s_ramjet_s1_stacks = n;
            float roll_v = ctx->p_roll ? *ctx->p_roll : 0.0f;
            float chance_v = ctx->p_chance ? *ctx->p_chance : 0.0f;
            skill_log("RAMJET_SP1_ROLL: passed, decided target stacks = %d (roll=%.3f, chance=%.3f)",
                      s_ramjet_s1_stacks, roll_v, chance_v);
            skill_overlay("[喷气机] SP1 燃烧 PASS! +%d层! (Roll: %.1f%% < %.1f%%)",
                          s_ramjet_s1_stacks, roll_v * 100.0f, chance_v * 100.0f);
        } else {
            s_ramjet_s1_stacks = 0;
        }
    }
}

#define RAMJET_STUN_SLOTS 4

typedef struct {
    int active;
    int player_index;
    uint64_t clear_ms;
    char mod_id[64];
} RamjetStunSlot;

static int s_momentum[2] = {0, 0};
static int s_sp3_resist_applied[2] = {0, 0};
static RamjetStunSlot s_stun_slots[RAMJET_STUN_SLOTS];

static int ramjet_match_bot(const char* bot_id) {
    return bot_id && strstr(bot_id, "ramjet") != NULL;
}

static void ramjet_full_fight_reset(int player_index) {
    ramjet_on_fight_reset(player_index);
    if (player_index >= 0 && player_index < 2) {
        s_momentum[player_index] = 0;
        s_sp3_resist_applied[player_index] = 0;
        for (int i = 0; i < RAMJET_STUN_SLOTS; i++) {
            if (s_stun_slots[i].player_index == player_index) {
                s_stun_slots[i].active = 0;
            }
        }
    }
}

static void ramjet_on_hit_connected(SkillHitContext* ctx) {
    if (!ctx) return;
    int ap = ctx->attacker_player_index;
    int tp = ctx->target_player_index;

    // 1. 被动「天然护甲」: +10% 永久护甲减伤，无图标，不可被破甲移除
    if (tp >= 0 && tp < 2 && ramjet_match_bot(ctx->target_bot_id)) {
        float pre = ctx->modified_damage;
        ctx->modified_damage *= 0.90f;
        skill_log("RAMJET_NAT_ARMOR: P%d natural -10%% dmg (%.1f -> %.1f)",
                  tp, pre, ctx->modified_damage);
    }

    if (ap >= 0 && ap < 2 && ramjet_match_bot(ctx->attacker_bot_id)) {
        // 2. 觉醒「冲量」: 特殊技按层数每层 +10% 伤害
        if (ctx->special_index >= 1 && s_momentum[ap] > 0) {
            float mult = 1.0f + 0.10f * (float)s_momentum[ap];
            ctx->modified_damage *= mult;
            skill_log("RAMJET_SIG: P%d SP%d momentum dmg x%.2f (%d stacks)",
                      ap, ctx->special_index, mult, s_momentum[ap]);
        }

        // 3. 觉醒「冲量」: 重击命中 50% (+5%/已有层) 获得 1 层永久特殊伤害增益 (上限 10)
        if (ctx->is_heavy && !ctx->is_blocked && s_momentum[ap] < 10) {
            float chance = 0.50f + 0.05f * (float)s_momentum[ap];
            if (chance > 1.0f) chance = 1.0f;
            if (skill_random_float() < chance) {
                s_momentum[ap]++;
                skill_apply_buff_dur(ap, "ramjet_sig_momentum", -1.0f);
                skill_overlay("喷气机 冲量！特殊伤害+%d%% (眩晕时间-%d%%)",
                              s_momentum[ap] * 10, s_momentum[ap] * 10);
                skill_log("RAMJET_SIG: P%d heavy hit -> momentum stacks=%d (chance=%.0f%%)",
                          ap, s_momentum[ap], chance * 100.0f);
            } else {
                skill_log("RAMJET_SIG: P%d heavy hit -> momentum roll missed (chance=%.0f%%, stacks=%d)",
                          ap, chance * 100.0f, s_momentum[ap]);
            }
        }

        // 4. SP2 最后一击 80% 概率造成眩晕 3.5 秒
        if (ctx->special_index == 2 && ctx->is_last_hit && !ctx->is_blocked && tp >= 0 && tp < 2) {
            if (skill_random_float() < 0.80f) {
                skill_apply_buff_dur(tp, "ramjet_s2_stun", 3.5f);
                skill_stun_player(tp, 3.5f);
                skill_overlay("喷气机 SP2 眩晕对手 3.5 秒！");
                skill_log("RAMJET_SP2: P%d last hit -> stunned P%d (3.5s)", ap, tp);
            }
        }
    }

#ifndef __ANDROID__
    if (tp >= 0 && tp < 2) {
        int res_stacks = skill_count_buffs(tp, "ramjet_s3_resist_debuff");
        if (res_stacks > 0) {
            ctx->modified_damage *= (1.0f + 0.25f * (float)res_stacks);
        }
    }
#endif
}

static void ramjet_on_buff_applied(SkillBuffAppliedContext* ctx) {
    if (!ctx || !ctx->modifier_id) return;
    int tp = ctx->target_player_index;
    if (tp < 0 || tp >= 2 || !ramjet_match_bot(ctx->target_bot_id)) return;
    if (s_momentum[tp] <= 0) return;
    if (strstr(ctx->modifier_id, "stun") == NULL) return;

    float orig_dur = ctx->override_duration;
    if (orig_dur <= 0.0f) {
        if (strstr(ctx->modifier_id, "s3_stun_self") != NULL) orig_dur = 1.0f;
        else orig_dur = 3.0f;
    }

    float keep_ratio = 1.0f - 0.10f * (float)s_momentum[tp];
    if (keep_ratio < 0.0f) keep_ratio = 0.0f;
    uint64_t new_dur_ms = (uint64_t)(orig_dur * 1000.0f * keep_ratio);

    for (int i = 0; i < RAMJET_STUN_SLOTS; i++) {
        if (!s_stun_slots[i].active) {
            s_stun_slots[i].active = 1;
            s_stun_slots[i].player_index = tp;
            s_stun_slots[i].clear_ms = ctx->now_ms + new_dur_ms;
            snprintf(s_stun_slots[i].mod_id, sizeof(s_stun_slots[i].mod_id), "%s", ctx->modifier_id);
            skill_log("RAMJET_SIG: P%d momentum (%d stacks) shortening stun '%s' %.2fs -> %llums",
                      tp, s_momentum[tp], ctx->modifier_id, orig_dur, (unsigned long long)new_dur_ms);
            break;
        }
    }
}

static void ramjet_on_simulation_tick(uint64_t now_ms) {
    for (int i = 0; i < RAMJET_STUN_SLOTS; i++) {
        if (s_stun_slots[i].active && now_ms >= s_stun_slots[i].clear_ms) {
            int tp = s_stun_slots[i].player_index;
            if (tp >= 0 && tp < 2 && ramjet_match_bot(skill_get_bot_id(tp))) {
                if (skill_has_buff(tp, s_stun_slots[i].mod_id)) {
                    skill_consume_buff(tp, s_stun_slots[i].mod_id, 1);
                    skill_log("RAMJET_SIG: P%d shortened stun '%s' cleared early",
                              tp, s_stun_slots[i].mod_id);
                }
            }
            s_stun_slots[i].active = 0;
        }
    }
}

static void ramjet_on_special_state(int player_index, int sp_level, int entered) {
    if (player_index < 0 || player_index >= 2) return;
    if (!ramjet_match_bot(skill_get_bot_id(player_index))) return;
    if (sp_level == 3) {
        if (entered) {
            s_sp3_resist_applied[player_index] = 0;
        } else if (!s_sp3_resist_applied[player_index]) {
            int tp = 1 - player_index;
            s_sp3_resist_applied[player_index] = 1;
            skill_apply_buff_dur(tp, "ramjet_s3_resist_debuff", 30.0f);
            skill_overlay("喷气机 SP3 抗性削减 25%% (30秒)！");
            skill_log("RAMJET_SP3: P%d SP3 ended -> applied 25%% resist debuff (30.0s) to P%d",
                      player_index, tp);
        }
    }
}

BotSkillModule g_module_ramjet = {
    .bot_prefix        = "ramjet",
    .display_name_zh   = "喷气机",
    .on_hit_begin      = ramjet_on_hit_begin,
    .on_hit_connected  = ramjet_on_hit_connected,
    .on_buff_applied   = ramjet_on_buff_applied,
    .on_test_roll      = ramjet_on_test_roll,
    .on_test_roll_post = ramjet_on_test_roll_post,
    .on_fight_reset    = ramjet_full_fight_reset,
    .on_simulation_tick = ramjet_on_simulation_tick,
    .on_special_state  = ramjet_on_special_state,
};

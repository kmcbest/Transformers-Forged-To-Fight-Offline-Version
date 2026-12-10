#include "sim_bridge.h"
#include "../nativehook/skills/skill_env.h"
#include "../nativehook/skills/skill_types.h"
#include "../nativehook/skills/skill_dispatcher.h"
#include "../nativehook/bot_info.h"
#include "sim_roster_data.h"
#include "sim_mods_data.h"
#include <stdio.h>
#include <string.h>
#include <stdarg.h>
#include <stdlib.h>

extern int _vsnprintf(char* str, size_t size, const char* format, va_list ap);

int vsnprintf(char* str, size_t size, const char* format, va_list ap) {
    if (!str || size == 0) return 0;
    int r = _vsnprintf(str, size, format, ap);
    str[size - 1] = '\0';
    return r;
}

int snprintf(char* str, size_t size, const char* format, ...) {
    va_list ap;
    va_start(ap, format);
    int r = vsnprintf(str, size, format, ap);
    va_end(ap);
    return r;
}


int __stdcall DllMain(void* hinstDLL, unsigned long fdwReason, void* lpvReserved) {
    (void)hinstDLL; (void)fdwReason; (void)lpvReserved;
    return 1;
}

#define MAX_BUFFS 48
#define MAX_LOG_LINES 128
#define MAX_FLOATERS 64
#define LOG_LINE_LEN 256

char g_p0_bot_id[64] = "";
char g_p1_bot_id[64] = "";


// ---------------------------------------------------------------------------
// 战斗实体模型
// ---------------------------------------------------------------------------
typedef struct {
    char mod_id[64];
    float duration_s;
    int64_t remaining_ms; // -1 表示永久 (Fused/Permanent)
    int stacks;
    uint64_t applied_ms;
    float dot_damage_per_sec;
    uint64_t next_dot_ms;
} SimBuff;

typedef struct {
    char bot_id[64];
    char name[64];
    float max_hp;
    float hp;
    float mana; // 0.0 ~ 3.0 格
    float atk;
    float crit_rate;
    float crit_damage_mult; // 默认 1.5
    float block_reduction;  // 默认 0.50

    int is_blocking;
    uint64_t block_enter_ms;
    uint64_t unstoppable_end_ms;
    uint64_t power_lock_end_ms;
    uint64_t ranged_boost_end_ms;
    float ranged_damage_bonus;
    float ranged_speed_bonus;

    uint64_t power_leak_end_ms;
    float power_leak_step;

    int is_heavy;
    int in_special;
    int current_action;

    int prowl_melee_stacks;
    int prowl_charging;
    uint64_t prowl_charge_start_ms;
    int prowl_charge_stacks;
    uint64_t prowl_melee_buff_end_ms;
    uint64_t next_prowl_tick_ms;

    uint64_t dodge_end_ms;
    uint64_t last_backdash_ms;
    uint64_t last_sidestep_ms;
    uint64_t last_shot_ms;
    uint64_t last_dash_ms;
    float last_ranged_dmg;
    uint64_t last_ranged_hit_ms;

    int buff_count;
    SimBuff buffs[MAX_BUFFS];
    int bot_class;
    uint64_t stun_end_ms;
    uint64_t knockdown_end_ms;
    uint64_t action_busy_end_ms;
    const SimRosterEntry* roster;
} SimCombatant;

typedef struct {
    int player_index;
    int type; // 0=DAMAGE, 1=CRIT, 2=HEAL, 3=MANA, 4=PURIFY, 5=ANNOUNCEMENT
    float value;
    char text[64];
} SimFloater;

static SimCombatant g_players[2];
static uint64_t g_sim_clock_ms = 1000; // 从 1000ms 起算
static int g_p1_buffs_nullified = 0;
static int s_authentic_mode = 0;

static const SimRosterEntry* find_sim_roster(const char* bot_id) {
    if (!bot_id || !bot_id[0]) return NULL;
    for (int i = 0; i < NUM_SIM_ROSTER; i++) {
        if (strcmp(SIM_ROSTER[i].bot_id, bot_id) == 0) {
            return &SIM_ROSTER[i];
        }
    }
    for (int i = 0; i < NUM_SIM_ROSTER; i++) {
        if (strstr(SIM_ROSTER[i].bot_id, bot_id) != NULL ||
            strstr(bot_id, SIM_ROSTER[i].bot_id) != NULL) {
            return &SIM_ROSTER[i];
        }
    }
    return NULL;
}

static char g_logs[MAX_LOG_LINES][LOG_LINE_LEN];
static int g_log_head = 0;
static int g_log_count = 0;

static SimFloater g_floaters[MAX_FLOATERS];
static int g_floater_count = 0;

static char g_last_announcement[128] = "";

// ---------------------------------------------------------------------------
// 辅助日志与浮字记录
// ---------------------------------------------------------------------------
static void push_log(const char* text) {
    int idx = (g_log_head + g_log_count) % MAX_LOG_LINES;
    if (g_log_count < MAX_LOG_LINES) {
        g_log_count++;
    } else {
        g_log_head = (g_log_head + 1) % MAX_LOG_LINES;
    }
    strncpy(g_logs[idx], text, LOG_LINE_LEN - 1);
    g_logs[idx][LOG_LINE_LEN - 1] = '\0';
}

static void push_floater(int player_index, int type, float value, const char* text) {
    if (g_floater_count >= MAX_FLOATERS) return;
    SimFloater* f = &g_floaters[g_floater_count++];
    f->player_index = player_index;
    f->type = type;
    f->value = value;
    strncpy(f->text, text ? text : "", sizeof(f->text) - 1);
    f->text[sizeof(f->text) - 1] = '\0';
}

// ---------------------------------------------------------------------------
// 实现 skill_env.h 契约
// ---------------------------------------------------------------------------
void skill_log(const char* fmt, ...) {
    char buf[LOG_LINE_LEN];
    va_list ap;
    va_start(ap, fmt);
    vsnprintf(buf, sizeof(buf), fmt, ap);
    va_end(ap);
    push_log(buf);
}

void skill_overlay(const char* fmt, ...) {
    char buf[128];
    va_list ap;
    va_start(ap, fmt);
    vsnprintf(buf, sizeof(buf), fmt, ap);
    va_end(ap);
    strncpy(g_last_announcement, buf, sizeof(g_last_announcement) - 1);
    push_log(buf);
    push_floater(0, 5, 0.0f, buf);
}

uint64_t skill_now_ms(void) {
    return g_sim_clock_ms;
}

float skill_random_float(void) {
    return ((float)rand()) / (float)RAND_MAX;
}

int skill_is_p0_bc(void* bc) {
    return (bc == (void*)&g_players[0]);
}

int skill_is_p0_attr(void* attr) {
    return (attr == (void*)&g_players[0]);
}

int skill_obj_ok(void* ptr) {
    return ptr != NULL;
}

int skill_get_p1_buffs_nullified(void) {
    return g_p1_buffs_nullified;
}

void skill_set_p1_buffs_nullified(int val) {
    g_p1_buffs_nullified = val;
}

void skill_set_ranged_boost(int player_index, uint64_t duration_ms, float dmg_bonus, float spd_bonus) {
    if (player_index >= 0 && player_index < 2) {
        g_players[player_index].ranged_boost_end_ms = g_sim_clock_ms + duration_ms;
        g_players[player_index].ranged_damage_bonus = dmg_bonus;
        g_players[player_index].ranged_speed_bonus = spd_bonus;
    }
}

void skill_set_power_leak(int player_index, uint64_t duration_ms, float step) {
    if (player_index >= 0 && player_index < 2) {
        g_players[player_index].power_leak_end_ms = g_sim_clock_ms + duration_ms;
        g_players[player_index].power_leak_step = step;
        skill_log("SIM: Set power leak on P%d for %llu ms (step=%.4f)", player_index, (unsigned long long)duration_ms, step);
    }
}

void skill_set_power_lock(int target_player_index, uint64_t duration_ms) {
    if (target_player_index >= 0 && target_player_index < 2) {
        g_players[target_player_index].power_lock_end_ms = g_sim_clock_ms + duration_ms;
    }
}

static uint64_t g_sim_special_lock_end_ms[2] = {0, 0};

void skill_set_special_lock(int target_player_index, uint64_t duration_ms) {
    if (target_player_index >= 0 && target_player_index < 2) {
        uint64_t end_ms = g_sim_clock_ms + duration_ms;
        if (end_ms > g_sim_special_lock_end_ms[target_player_index]) {
            g_sim_special_lock_end_ms[target_player_index] = end_ms;
        }
    }
}

void skill_interrupt_special(int target_player_index, float stun_duration_s) {
    if (target_player_index >= 0 && target_player_index < 2) {
        g_players[target_player_index].in_special = 0;
        if (g_players[target_player_index].current_action >= 16) {
            g_players[target_player_index].current_action = 0;
        }
        if (stun_duration_s > 0.0f) {
            skill_stun_player(target_player_index, stun_duration_s);
        }
    }
}

static int sim_is_debuff_id(const char* id) {
    if (!id || !id[0]) return 0;
    if (strstr(id, "gp_") != NULL || strstr(id, "stun") != NULL) return 0;
    return (strstr(id, "debuff") != NULL || strstr(id, "bleed") != NULL ||
            strstr(id, "burn") != NULL || strstr(id, "shock") != NULL ||
            strstr(id, "acid") != NULL || strstr(id, "break") != NULL ||
            strstr(id, "leak") != NULL || strstr(id, "lock") != NULL ||
            strstr(id, "weakness") != NULL);
}

int skill_refresh_target_debuffs(int target_player_index) {
    if (target_player_index < 0 || target_player_index >= 2) return 0;
    SimCombatant* c = &g_players[target_player_index];
    int refreshed = 0;
    for (int i = 0; i < c->buff_count; i++) {
        const char* id = c->buffs[i].mod_id;
        if (sim_is_debuff_id(id) && c->buffs[i].remaining_ms > 0 && c->buffs[i].duration_s > 0.0f) {
            c->buffs[i].remaining_ms = (int64_t)(c->buffs[i].duration_s * 1000.0f);
            refreshed++;
        }
    }
    if (refreshed > 0) {
        skill_log("SIM_REFRESH_DEBUFFS: Refreshed %d timed debuff(s) on P%d", refreshed, target_player_index);
    }
    return refreshed;
}

int skill_accelerate_dots(int player_index, float accel_pct) {
    if (player_index < 0 || player_index >= 2 || accel_pct <= 0.0f) return 0;
    SimCombatant* c = &g_players[player_index];
    int count = 0;
    for (int i = 0; i < c->buff_count; i++) {
        const char* id = c->buffs[i].mod_id;
        if ((strstr(id, "bleed") || strstr(id, "burn") || strstr(id, "shock") || strstr(id, "acid")) &&
            c->buffs[i].remaining_ms > 0) {
            int64_t dec = (int64_t)((float)c->buffs[i].remaining_ms * accel_pct);
            if (dec < 1) dec = 1;
            c->buffs[i].remaining_ms -= dec;
            if (c->buffs[i].remaining_ms < 0) c->buffs[i].remaining_ms = 0;
            count++;
        }
    }
    return count;
}

int skill_modify_active_dots(int player_index, float dmg_mult, float rem_dur_mult) {
    if (player_index < 0 || player_index >= 2) return 0;
    if (dmg_mult < 0.0f) dmg_mult = 0.0f;
    if (rem_dur_mult <= 0.0f) rem_dur_mult = 1.0f;
    SimCombatant* c = &g_players[player_index];
    int count = 0;
    for (int i = 0; i < c->buff_count; i++) {
        const char* id = c->buffs[i].mod_id;
        if ((strstr(id, "bleed") || strstr(id, "burn") || strstr(id, "shock") || strstr(id, "acid") ||
             strstr(id, "poison") || strstr(id, "corrode")) &&
            c->buffs[i].remaining_ms > 0) {
            c->buffs[i].dot_damage_per_sec *= dmg_mult;
            c->buffs[i].remaining_ms = (int64_t)((float)c->buffs[i].remaining_ms * rem_dur_mult);
            count++;
        }
    }
    return count;
}

void skill_set_time_scale(float scale) {
    (void)scale;
}

void skill_trigger_knockdown_hit_react(int player_index) {
    if (player_index >= 0 && player_index < 2) {
        g_players[player_index].knockdown_end_ms = g_sim_clock_ms + 1200ULL;
    }
}

static int sim_match_buff_mask(const char* b_id, int mask) {
    if (!b_id || !b_id[0]) return 0;
    if (strstr(b_id, "debuff") != NULL || strstr(b_id, "break") != NULL ||
        strstr(b_id, "pierce") != NULL || strstr(b_id, "evade") != NULL ||
        strstr(b_id, "resist") != NULL || strstr(b_id, "gp_") != NULL) {
        return 0;
    }
    int is_armor = strstr(b_id, "armor_up") != NULL || strstr(b_id, "armor_buff") != NULL ||
                   strstr(b_id, "block_armor") != NULL || strstr(b_id, "_armor") != NULL;
    int is_melee = strstr(b_id, "melee_buff") != NULL || strstr(b_id, "melee_bonus") != NULL ||
                   strstr(b_id, "close_melee") != NULL ||
                   (strstr(b_id, "melee") != NULL && (strstr(b_id, "buff") != NULL || strstr(b_id, "boost") != NULL));
    int is_attack = (strstr(b_id, "attack_buff") != NULL || strstr(b_id, "attack_boost") != NULL ||
                     strstr(b_id, "atk_buff") != NULL || strstr(b_id, "atk_boost") != NULL ||
                     strstr(b_id, "fury") != NULL ||
                     (strstr(b_id, "attack") != NULL && (strstr(b_id, "buff") != NULL || strstr(b_id, "boost") != NULL || strstr(b_id, "up") != NULL))) &&
                    strstr(b_id, "ranged") == NULL && !is_melee;
    return ((mask & 1) && is_melee) || ((mask & 2) && is_armor) || ((mask & 4) && is_attack);
}

float skill_get_cloned_melee_damage_bonus(int player_index) {
    (void)player_index;
    return 0.0f;
}

float skill_get_buff_duration(int player_index, const char* buff_id_substr) {
    if (player_index < 0 || player_index > 1 || !buff_id_substr || !buff_id_substr[0]) return 0.0f;
    SimCombatant* c = &g_players[player_index];
    for (int i = c->buff_count - 1; i >= 0; i--) {
        if (strcmp(c->buffs[i].mod_id, buff_id_substr) == 0 || strstr(c->buffs[i].mod_id, buff_id_substr) != NULL) {
            return (c->buffs[i].remaining_ms < 0) ? -1.0f : c->buffs[i].duration_s;
        }
    }
    return 0.0f;
}

int skill_clone_buff_from_opponent(int dst_player_index, int src_player_index, const char* mod_id) {
    if (dst_player_index < 0 || dst_player_index > 1 || src_player_index < 0 || src_player_index > 1) return 0;
    if (!mod_id || !mod_id[0]) return 0;
    SimCombatant* src = &g_players[src_player_index];
    for (int i = src->buff_count - 1; i >= 0; i--) {
        if (strcmp(src->buffs[i].mod_id, mod_id) == 0) {
            float dur = (src->buffs[i].remaining_ms < 0) ? -1.0f : src->buffs[i].duration_s;
            return sim_inject_buff(dst_player_index, src->buffs[i].mod_id, dur, 1);
        }
    }
    return 0;
}

int skill_dispel_random_buff_by_mask(int target_player_index, int mask, char* out_removed_id, int out_len) {
    if (out_removed_id && out_len > 0) out_removed_id[0] = '\0';
    if (target_player_index < 0 || target_player_index > 1 || mask == 0) return 0;
    SimCombatant* c = &g_players[target_player_index];
    int cands[MAX_BUFFS];
    int n = 0;
    for (int i = 0; i < c->buff_count && n < MAX_BUFFS; i++) {
        if (sim_match_buff_mask(c->buffs[i].mod_id, mask)) {
            cands[n++] = i;
        }
    }
    if (n == 0) return 0;
    int pick_idx = cands[rand() % n];
    if (out_removed_id && out_len > 0) {
        snprintf(out_removed_id, out_len, "%s", c->buffs[pick_idx].mod_id);
    }
    if (c->buffs[pick_idx].stacks > 1) {
        c->buffs[pick_idx].stacks--;
    } else {
        for (int j = pick_idx; j < c->buff_count - 1; j++) {
            c->buffs[j] = c->buffs[j + 1];
        }
        c->buff_count--;
    }
    return 1;
}

int skill_dispel_random_buff_by_category(int target_player_index, int dispel_melee, int dispel_armor, char* out_removed_id, int out_len) {
    return skill_dispel_random_buff_by_mask(target_player_index, (dispel_melee ? 1 : 0) | (dispel_armor ? 2 : 0), out_removed_id, out_len);
}

int skill_dispel_all_armor_buffs(int target_player_index) {
    int removed = 0;
    char dummy[64];
    while (removed < 32 && skill_dispel_random_buff_by_mask(target_player_index, 2, dummy, sizeof(dummy)) > 0) {
        removed++;
    }
    return removed;
}

int skill_copy_self_debuffs_to_opponent(int src_player_index, int dst_player_index) {
    if (src_player_index < 0 || src_player_index > 1 || dst_player_index < 0 || dst_player_index > 1) return 0;
    SimCombatant* src = &g_players[src_player_index];
    static SimBuff snap[MAX_BUFFS];
    int n = 0;
    for (int i = 0; i < src->buff_count && n < MAX_BUFFS; i++) {
        const char* id = src->buffs[i].mod_id;
        if (strstr(id, "gp_") != NULL || strstr(id, "stun") != NULL) continue;
        if (strstr(id, "debuff") || strstr(id, "bleed") || strstr(id, "burn") ||
            strstr(id, "shock") || strstr(id, "acid") || strstr(id, "break") ||
            strstr(id, "leak") || strstr(id, "lock") || strstr(id, "backfire")) {
            snap[n++] = src->buffs[i];
        }
    }
    int copied = 0;
    for (int k = 0; k < n; k++) {
        float dur = (snap[k].remaining_ms < 0) ? -1.0f : snap[k].duration_s;
        if (sim_inject_buff(dst_player_index, snap[k].mod_id, dur, snap[k].stacks)) {
            copied++;
        }
    }
    return copied;
}

int skill_has_fused_debuff(int target_player_index) {
    if (target_player_index < 0 || target_player_index >= 2) return 0;
    SimCombatant* c = &g_players[target_player_index];
    for (int i = 0; i < c->buff_count; i++) {
        if (sim_is_debuff_id(c->buffs[i].mod_id) && c->buffs[i].remaining_ms < 0) {
            return 1;
        }
    }
    return 0;
}

int skill_steal_random_buff(int dst_player_index, int src_player_index, float duration_s, char* out_stolen_id, int out_len) {
    if (out_stolen_id && out_len > 0) out_stolen_id[0] = '\0';
    if (dst_player_index < 0 || dst_player_index > 1 || src_player_index < 0 || src_player_index > 1) return 0;
    SimCombatant* src = &g_players[src_player_index];
    int cands[MAX_BUFFS];
    int n = 0;
    for (int i = 0; i < src->buff_count && n < MAX_BUFFS; i++) {
        const char* id = src->buffs[i].mod_id;
        if (sim_is_debuff_id(id)) continue;
        if (strstr(id, "gp_") != NULL || strstr(id, "stun") != NULL ||
            strstr(id, "nullify") != NULL || strstr(id, "_vfx") != NULL ||
            strstr(id, "_cd") != NULL || strstr(id, "callout") != NULL) {
            continue;
        }
        cands[n++] = i;
    }
    if (n == 0) return 0;
    int pick = cands[rand() % n];
    char stolen_id[80];
    snprintf(stolen_id, sizeof(stolen_id), "%s", src->buffs[pick].mod_id);
    float dur = (duration_s > 0.0f) ? duration_s : 5.0f;
    if (!sim_inject_buff(dst_player_index, stolen_id, dur, 1)) return 0;
    if (src->buffs[pick].stacks > 1) {
        src->buffs[pick].stacks--;
    } else {
        for (int j = pick; j < src->buff_count - 1; j++) {
            src->buffs[j] = src->buffs[j + 1];
        }
        src->buff_count--;
    }
    if (out_stolen_id && out_len > 0) {
        snprintf(out_stolen_id, out_len, "%s", stolen_id);
    }
    skill_log("SIM_STEAL_BUFF: P%d <- P%d stole '%s' for %.2fs", dst_player_index, src_player_index, stolen_id, dur);
    return 1;
}

static float s_sim_opponent_distance = 25.0f;
static int s_sim_in_melee = 0;
static int s_sim_in_combo = 0;
float skill_get_opponent_distance(int player_index) { (void)player_index; return s_sim_opponent_distance; }
int skill_is_in_melee_range(int player_index) { (void)player_index; return s_sim_in_melee; }
int skill_is_in_combo(int player_index) { (void)player_index; return s_sim_in_combo; }
SIM_API void sim_set_distance(float dist) { s_sim_opponent_distance = dist; }
SIM_API void sim_set_in_melee(int in_melee) { s_sim_in_melee = in_melee; }
SIM_API void sim_set_in_combo(int in_combo) { s_sim_in_combo = in_combo; }
static uint64_t s_mm_dash_end_ms[2] = {0, 0};
void skill_set_motormaster_dash_unstoppable(int player_index, uint64_t duration_ms) {
    if (player_index >= 0 && player_index < 2) s_mm_dash_end_ms[player_index] = g_sim_clock_ms + duration_ms;
}
void skill_clear_motormaster_dash_unstoppable(int player_index) {
    if (player_index >= 0 && player_index < 2) s_mm_dash_end_ms[player_index] = 0;
}
int skill_is_motormaster_dashing_unstoppable(int player_index) {
    if (player_index >= 0 && player_index < 2) return (g_sim_clock_ms < s_mm_dash_end_ms[player_index]);
    return 0;
}
void skill_play_bot_move(int player_index, const char* move_name) { (void)player_index; (void)move_name; }
void skill_stop_bot_move(int player_index, const char* move_name) { (void)player_index; (void)move_name; }

void skill_set_unstoppable(int player_index, uint64_t duration_ms) {
    if (player_index >= 0 && player_index < 2) {
        g_players[player_index].unstoppable_end_ms = g_sim_clock_ms + duration_ms;
        push_floater(player_index, 5, 0.0f, "不可阻挡");
    }
}

int skill_is_unstoppable(int player_index) {
    if (player_index >= 0 && player_index < 2) {
        return (g_sim_clock_ms < g_players[player_index].unstoppable_end_ms);
    }
    return 0;
}

float skill_get_hp_ratio(int player_index) {
    if (player_index >= 0 && player_index < 2 && g_players[player_index].max_hp > 0.0f) {
        return g_players[player_index].hp / g_players[player_index].max_hp;
    }
    return 1.0f;
}

float skill_get_hp(int player_index) {
    if (player_index >= 0 && player_index < 2) {
        return g_players[player_index].hp;
    }
    return 0.0f;
}

float skill_get_max_hp(int player_index) {
    if (player_index >= 0 && player_index < 2) {
        return g_players[player_index].max_hp;
    }
    return 0.0f;
}

void skill_heal(int player_index, float amount) {
    if (player_index >= 0 && player_index < 2 && amount > 0.0f) {
        g_players[player_index].hp += amount;
        if (g_players[player_index].hp > g_players[player_index].max_hp) {
            g_players[player_index].hp = g_players[player_index].max_hp;
        }
        push_floater(player_index, 2, amount, "吸血/回血");
    }
}

float skill_get_attack(int player_index) {
    if (player_index >= 0 && player_index < 2) {
        return g_players[player_index].atk;
    }
    return 2000.0f;
}

static const SimModMeta* find_sim_mod_meta(const char* mod_id) {
    if (!mod_id || !mod_id[0]) return NULL;
    for (int i = 0; i < NUM_SIM_MODS; i++) {
        if (strcmp(SIM_MODS[i].mod_id, mod_id) == 0) {
            return &SIM_MODS[i];
        }
    }
    return NULL;
}

static float sim_get_crit_rate_from_buffs(int attacker_idx, int target_idx) {
    if (attacker_idx < 0 || attacker_idx >= 2 || target_idx < 0 || target_idx >= 2) return 0.0f;
    float bonus = 0.0f;
    SimCombatant* self = &g_players[attacker_idx];
    for (int i = 0; i < self->buff_count; i++) {
        const char* id = self->buffs[i].mod_id;
        int st = self->buffs[i].stacks;
        // Skip modifiers already returned by skill_*.c on_crit_chance_mod
        if (strcmp(id, "blitzwing_jet_crit") == 0 || strcmp(id, "ironhide_missile_crit") == 0) {
            continue;
        }
        const SimModMeta* meta = find_sim_mod_meta(id);
        if (meta && (meta->kind == SMOD_CRIT_RATE ||
                     (meta->kind == SMOD_CRIT_RATE_DEBUFF && meta->magnitude < 0.0f && strstr(id, "crit_resist") == NULL))) {
            bonus += meta->magnitude * (float)st;
        }
    }
    SimCombatant* opp = &g_players[target_idx];
    for (int i = 0; i < opp->buff_count; i++) {
        const char* id = opp->buffs[i].mod_id;
        const SimModMeta* meta = find_sim_mod_meta(id);
        if (meta && meta->kind == SMOD_CRIT_RATE_DEBUFF &&
            (meta->magnitude > 0.0f || strstr(id, "crit_resist") != NULL)) {
            float mag = (meta->magnitude >= 0.0f) ? meta->magnitude : -meta->magnitude;
            bonus += mag * (float)opp->buffs[i].stacks;
        }
    }
    return bonus;
}

static float sim_get_crit_damage_bonus_from_buffs(int attacker_idx, float raw_total_crit_rate) {
    if (attacker_idx < 0 || attacker_idx >= 2) return 0.0f;
    float bonus = 0.0f;
    SimCombatant* self = &g_players[attacker_idx];
    for (int i = 0; i < self->buff_count; i++) {
        const char* id = self->buffs[i].mod_id;
        int st = self->buffs[i].stacks;
        if (strcmp(id, "blackout_infinite_fury_crit_dmg") == 0) {
            if (raw_total_crit_rate > 1.0f) {
                bonus += (raw_total_crit_rate - 1.0f) * 1.5f;
            }
            continue;
        }
        const SimModMeta* meta = find_sim_mod_meta(id);
        if (meta && meta->kind == SMOD_CRIT_DAMAGE) {
            bonus += meta->magnitude * (float)st;
        }
    }
    return bonus;
}

static void sim_dispatch_python_triggers(int attacker_idx, uint32_t trig_mask, uint32_t cur_lvl_mask) {
    if (!s_authentic_mode || attacker_idx < 0 || attacker_idx >= 2) return;
    SimCombatant* atker = &g_players[attacker_idx];
    for (int i = 0; i < NUM_SIM_MODS; i++) {
        const SimModMeta* meta = &SIM_MODS[i];
        if (meta->is_state_only) continue;
        if ((meta->tr_mask & trig_mask) == 0) continue;
        if ((meta->lvl_mask & cur_lvl_mask) == 0) continue;
        if (strcmp(meta->owner_bot_id, atker->bot_id) != 0) continue;
        if (meta->kind == SMOD_OTHER && strstr(meta->mod_id, "callout") != NULL) continue;
        if (meta->chance >= 1.0f || skill_random_float() < meta->chance) {
            int tgt = meta->target_opp ? (1 - attacker_idx) : attacker_idx;
            sim_inject_buff(tgt, meta->mod_id, meta->duration_s, 1);
        }
    }
}

float skill_get_total_crit_chance(int player_index) {
    if (player_index < 0 || player_index >= 2) return 0.25f;
    if (s_authentic_mode) {
        return g_players[player_index].crit_rate + sim_get_crit_rate_from_buffs(player_index, 1 - player_index);
    }
    float total = 0.25f; // 默认基础暴击率 25%
    SimCombatant* self = &g_players[player_index];
    for (int i = 0; i < self->buff_count; i++) {
        const char* id = self->buffs[i].mod_id;
        int st = self->buffs[i].stacks;
        if (strstr(id, "blackout_combo_crit_rate") != NULL) {
            total += 0.14f * st;
        } else if (strstr(id, "crit_rate") != NULL && strstr(id, "crit_resist") == NULL) {
            total += 0.30f * st;
        }
    }
    SimCombatant* opp = &g_players[1 - player_index];
    for (int i = 0; i < opp->buff_count; i++) {
        const char* id = opp->buffs[i].mod_id;
        int st = opp->buffs[i].stacks;
        if (strstr(id, "blackout_sp3_crit_resist_debuff") != NULL) {
            total += 0.20f * st;
        }
    }
    return total;
}

int skill_is_burning(int player_index) {
    return skill_has_buff(player_index, "burn");
}

void skill_deal_damage(int target_player_index, float damage) {
    if (target_player_index >= 0 && target_player_index < 2 && damage > 0.0f) {
        g_players[target_player_index].hp -= damage;
        if (g_players[target_player_index].hp < 0.0f) {
            g_players[target_player_index].hp = 0.0f;
        }
        push_floater(target_player_index, 0, damage, "额外伤害");
    }
}

void skill_add_mana(int player_index, float norm_mana) {
    if (player_index >= 0 && player_index < 2) {
        // 黄豹能量守护：免疫一切扣能量效果 (流失/燃烧)
        if (norm_mana < 0.0f && strstr(g_players[player_index].bot_id, "cheetor") != NULL) {
            skill_overlay("[%s] 能量守护！免疫能量流失与燃烧！", player_index == 0 ? "黄豹" : "敌方黄豹");
            skill_log("SIM: Blocked direct mana drain (%.2f) on Cheetor P%d", norm_mana, player_index);
            return;
        }
        g_players[player_index].mana += norm_mana;
        if (g_players[player_index].mana > 3.0f) g_players[player_index].mana = 3.0f;
        if (g_players[player_index].mana < 0.0f) g_players[player_index].mana = 0.0f;
        push_floater(player_index, 3, norm_mana * 100.0f, norm_mana >= 0 ? "+能量" : "-能量");
    }
}

const char* skill_get_bot_id(int player_index) {
    if (player_index == 0) return g_p0_bot_id;
    if (player_index == 1) return g_p1_bot_id;
    return "";
}

int skill_get_bot_class(int player_index) {
    const char* bid = skill_get_bot_id(player_index);
    if (bid && bid[0]) {
        for (int i = 0; i < NUM_ENEMY_STATS; i++) {
            if (strcmp(ENEMY_STATS[i].id, bid) == 0 && ENEMY_STATS[i].klass) {
                const char* k = ENEMY_STATS[i].klass;
                if (strcmp(k, "braw") == 0) return BOT_CLASS_BRAW;
                if (strcmp(k, "tact") == 0) return BOT_CLASS_TACT;
                if (strcmp(k, "scou") == 0) return BOT_CLASS_SCOU;
                if (strcmp(k, "demo") == 0) return BOT_CLASS_DEMO;
                if (strcmp(k, "warr") == 0) return BOT_CLASS_WARR;
                if (strcmp(k, "tech") == 0) return BOT_CLASS_TECH;
            }
        }
    }
    return 0;
}

const char* skill_get_bot_faction(int player_index) {
    const char* bid = skill_get_bot_id(player_index);
    if (bid && bid[0]) {
        for (int i = 0; i < NUM_ENEMY_STATS; i++) {
            if (strcmp(ENEMY_STATS[i].id, bid) == 0 && ENEMY_STATS[i].faction) {
                return ENEMY_STATS[i].faction;
            }
        }
    }
    return "";
}

float skill_get_mana(int player_index) {
    if (player_index >= 0 && player_index < 2) {
        return g_players[player_index].mana;
    }
    return 0.0f;
}

void skill_set_mana(int player_index, float norm_mana) {
    if (player_index >= 0 && player_index < 2) {
        if (norm_mana < 0.0f) norm_mana = 0.0f;
        if (norm_mana > 3.0f) norm_mana = 3.0f;
        g_players[player_index].mana = norm_mana;
    }
}

SIM_API int sim_set_mana(int player_index, float mana) {
    if (player_index < 0 || player_index >= 2) return 0;
    if (mana < 0.0f) mana = 0.0f;
    if (mana > 3.0f) mana = 3.0f;
    g_players[player_index].mana = mana;
    skill_log("SIM: P%d mana set to %.2f / 3.00", player_index, mana);
    return 1;
}

SIM_API int sim_set_hp(int player_index, float hp) {
    if (player_index < 0 || player_index >= 2) return 0;
    if (hp < 0.0f) hp = 0.0f;
    if (hp > g_players[player_index].max_hp) hp = g_players[player_index].max_hp;
    g_players[player_index].hp = hp;
    skill_log("SIM: P%d hp set to %.1f / %.1f", player_index, hp, g_players[player_index].max_hp);
    return 1;
}

uint64_t skill_get_block_enter_ms(int player_index) {
    if (player_index >= 0 && player_index < 2 && g_players[player_index].is_blocking) {
        return g_players[player_index].block_enter_ms;
    }
    return 0;
}

void skill_stun_player(int target_player_index, float duration_s) {
    if (target_player_index >= 0 && target_player_index < 2) {
        SimCombatant* c = &g_players[target_player_index];
        c->is_blocking = 0;
        uint64_t new_end = g_sim_clock_ms + (uint64_t)(duration_s > 0.0f ? duration_s * 1000.0f : 0.0f);
        if (new_end > c->stun_end_ms) {
            c->stun_end_ms = new_end;
        }
        // 若受击方尚未持有任何眩晕类 Buff (如 windblade_bleed_remote_stun)，才挂载通用 "stun" 占位
        if (!skill_has_buff(target_player_index, "stun")) {
            skill_apply_buff_dur(target_player_index, "stun", duration_s);
        }
        push_floater(target_player_index, 5, duration_s, "眩晕");
    }
}

SIM_API void sim_set_authentic_mode(int enabled) {
    s_authentic_mode = enabled ? 1 : 0;
}

SIM_API int sim_get_authentic_mode(void) {
    return s_authentic_mode;
}

SIM_API int sim_is_stunned(int player_idx) {
    if (player_idx < 0 || player_idx >= 2) return 0;
    if (g_sim_clock_ms < g_players[player_idx].stun_end_ms) return 1;
    if (skill_has_buff(player_idx, "stun")) return 1;
    return 0;
}

SIM_API int sim_is_knocked_down(int player_idx) {
    if (player_idx < 0 || player_idx >= 2) return 0;
    return (g_sim_clock_ms < g_players[player_idx].knockdown_end_ms) ? 1 : 0;
}

SIM_API int sim_can_act(int player_idx) {
    if (player_idx < 0 || player_idx >= 2) return 0;
    SimCombatant* c = &g_players[player_idx];
    if (c->hp <= 0.0f) return 0;
    if (sim_is_stunned(player_idx)) return 0;
    if (sim_is_knocked_down(player_idx)) return 0;
    if (g_sim_clock_ms < c->action_busy_end_ms) return 0;
    return 1;
}

SIM_API float sim_get_hp(int player_idx) {
    if (player_idx < 0 || player_idx >= 2) return 0.0f;
    return g_players[player_idx].hp;
}

int skill_has_buff(int player_index, const char* buff_id_substr) {
    return skill_count_buffs(player_index, buff_id_substr) > 0;
}

int skill_count_buffs(int player_index, const char* buff_id_substr) {
    if (player_index < 0 || player_index >= 2 || !buff_id_substr || !buff_id_substr[0]) return 0;
    SimCombatant* c = &g_players[player_index];
    int count = 0;
    for (int i = 0; i < c->buff_count; i++) {
        if (strstr(c->buffs[i].mod_id, buff_id_substr) != NULL) {
            count += c->buffs[i].stacks;
        }
    }
    return count;
}

void skill_apply_buff(int player_index, const char* mod_id) {
    skill_apply_buff_dur(player_index, mod_id, -1.0f);
}

void skill_apply_buff_dur(int player_index, const char* mod_id, float override_dur) {
    if (player_index < 0 || player_index >= 2 || !mod_id || !mod_id[0]) return;
    sim_inject_buff(player_index, mod_id, override_dur, 1);
}

void skill_consume_buff(int player_index, const char* mod_id, int count) {
    sim_remove_buff(player_index, mod_id, count);
}

int skill_fuse_target_debuffs(int target_player_index) {
    if (target_player_index < 0 || target_player_index >= 2) return 0;
    SimCombatant* c = &g_players[target_player_index];
    int fused = 0;
    for (int i = 0; i < c->buff_count; i++) {
        if (sim_is_debuff_id(c->buffs[i].mod_id) && c->buffs[i].remaining_ms > 0) { // 带倒计时的减益
            c->buffs[i].remaining_ms = -1; // 转化为永久！
            fused++;
            skill_log("SIM: Debuff '%s' on P%d FUSED to PERMANENT!", c->buffs[i].mod_id, target_player_index);
        }
    }
    return fused;
}

static void prowl_finish_charge_sim(int player_idx, const char* reason) {
    if (player_idx < 0 || player_idx >= 2) return;
    SimCombatant* c = &g_players[player_idx];
    if (!c->prowl_charging) return;
    int st = c->prowl_charge_stacks;
    if (st < 1) st = 1;
    if (st > 10) st = 10;
    c->prowl_charging = 0;
    sim_remove_buff(player_idx, "prowl_melee_charge", 99);
    sim_inject_buff(player_idx, "prowl_melee_buff", 6.0f, st);
    c->prowl_melee_stacks = st;
    skill_overlay("[P%d] 警车充能打断 (%s)！%d层充能转化为近战增益(+%d%%, 6秒)", player_idx, reason, st, st * 11);
    push_floater(player_idx, 5, 0.0f, "⚡ 近战增益激活");
    float gain = 0.04f * (float)st;
    c->mana += gain;
    if (c->mana > 3.0f) c->mana = 3.0f;
}

int skill_get_prowl_melee_stacks(int player_index) {
    if (player_index >= 0 && player_index < 2) {
        int b_stacks = skill_count_buffs(player_index, "prowl_melee_buff");
        if (b_stacks > 0) return b_stacks;
        return g_players[player_index].prowl_melee_stacks;
    }
    return 0;
}

int skill_prowl_is_charging(int player_index) {
    if (player_index >= 0 && player_index < 2) {
        return g_players[player_index].prowl_charging;
    }
    return 0;
}

void skill_prowl_finish_charge(int player_index, const char* reason) {
    prowl_finish_charge_sim(player_index, reason);
}

static int s_sim_current_hit_is_last = 0;
static int s_sim_current_hit_index = -1;

int skill_is_heavy_attacking(int player_index) {
    if (player_index < 0 || player_index >= 2) return 0;
    return (g_players[player_index].is_heavy || g_players[player_index].current_action == 4);
}

int skill_is_hitreacting(int player_index) {
    (void)player_index;
    return 0;
}

int skill_is_current_hit_last(void) {
    return s_sim_current_hit_is_last ? 1 : 0;
}

int skill_get_current_hit_index(void) {
    return s_sim_current_hit_index;
}

int skill_is_special_attacking(int player_index) {
    if (player_index < 0 || player_index >= 2) return 0;
    return (g_players[player_index].in_special || g_players[player_index].current_action >= 16);
}

int skill_is_attacking(int player_index) {
    if (player_index < 0 || player_index >= 2) return 0;
    return g_players[player_index].current_action > 0;
}

int skill_is_melee_attacking(int player_index) {
    if (player_index < 0 || player_index >= 2) return 0;
    int a = g_players[player_index].current_action;
    return (a == 1 || a == 2 || a == 4 || a == 32 || a == 0x100);
}

uint64_t skill_get_last_dash_ms(int player_index) {
    if (player_index >= 0 && player_index < 2) {
        return g_players[player_index].last_dash_ms;
    }
    return 0;
}

uint64_t skill_get_last_melee_ms(int player_index) {
    (void)player_index;
    return 0;
}

uint64_t skill_get_last_backdash_ms(int player_index) {
    if (player_index >= 0 && player_index < 2) {
        return g_players[player_index].last_backdash_ms;
    }
    return 0;
}

uint64_t skill_get_last_sidestep_ms(int player_index) {
    if (player_index >= 0 && player_index < 2) {
        return g_players[player_index].last_sidestep_ms;
    }
    return 0;
}

int skill_is_dashing(int player_index) {
    if (player_index < 0 || player_index >= 2) return 0;
    uint64_t dms = g_players[player_index].last_dash_ms;
    return (dms > 0 && g_sim_clock_ms >= dms && (g_sim_clock_ms - dms <= 500)) ? 1 : 0;
}

int skill_is_dash_attacking(int player_index) {
    return skill_is_dashing(player_index);
}

int skill_get_current_action(int player_index) {
    if (player_index >= 0 && player_index < 2) {
        return g_players[player_index].current_action;
    }
    return 0;
}

int skill_get_combo_light_index(int player_index) {
    if (player_index < 0 || player_index >= 2) return 0;
    if (g_players[player_index].current_action != 1) return 0;
    return s_sim_current_hit_is_last ? 4 : 1;
}

int skill_get_combo_medium_index(int player_index) {
    if (player_index < 0 || player_index >= 2) return 0;
    if (g_players[player_index].current_action != 2) return 0;
    return s_sim_current_hit_is_last ? 2 : 1;
}

uint64_t skill_get_last_shot_ms(int player_index) {
    if (player_index >= 0 && player_index < 2) {
        return g_players[player_index].last_shot_ms;
    }
    return 0;
}

int skill_bot_has_ranged_heavy(const char* bot_id) {
    if (!bot_id || !bot_id[0]) return 0;
    static const char* s_ranged_heavy_bots[] = {
        "barricade", "blaster", "bludgeon", "cliffjumper", "galvatron",
        "grimlock", "hound", "ironhide", "jazz", "jetfire",
        "megatron", "megatronus", "mixmaster", "necrotronus", "plane",
        "rodimus", "scorponok", "sharkticon", "shockwave", "starscream",
        "slipstream", "soundwave", "soundblast", "thundercracker",
        "ultramagnus", "waspinator", "primal", "swoop", NULL
    };
    for (int i = 0; s_ranged_heavy_bots[i]; i++) {
        if (strstr(bot_id, s_ranged_heavy_bots[i]) != NULL) return 1;
    }
    return 0;
}

int skill_bot_is_physical_ranged(const char* bot_id) {
    if (!bot_id || !bot_id[0]) return 0;
    return (strstr(bot_id, "drift") != NULL ||
            strstr(bot_id, "kickback") != NULL ||
            strstr(bot_id, "bludgeon") != NULL);
}

SIM_API int sim_set_crit_rate(int player_index, float crit_rate) {
    if (player_index < 0 || player_index >= 2) return 0;
    g_players[player_index].crit_rate = crit_rate;
    return 1;
}

SIM_API int sim_set_special_attacking(int player_index, int in_special) {
    if (player_index < 0 || player_index >= 2) return 0;
    g_players[player_index].in_special = in_special ? 1 : 0;
    if (in_special && g_players[player_index].current_action < 16) {
        g_players[player_index].current_action = 16;
    } else if (!in_special && g_players[player_index].current_action >= 16) {
        g_players[player_index].current_action = 0;
    }
    return 1;
}

static int g_player_invincible = 0;

SIM_API int sim_set_player_invincible(int enabled) {
    g_player_invincible = enabled ? 1 : 0;
    return g_player_invincible;
}

SIM_API int sim_get_player_invincible(void) {
    return g_player_invincible;
}

SIM_API int sim_set_heavy_attacking(int player_index, int is_heavy) {
    if (player_index < 0 || player_index >= 2) return 0;
    g_players[player_index].is_heavy = is_heavy ? 1 : 0;
    if (is_heavy) {
        g_players[player_index].current_action = 4;
    } else if (g_players[player_index].current_action == 4) {
        g_players[player_index].current_action = 0;
    }
    return 1;
}

// ---------------------------------------------------------------------------
// 模拟器核心控制 API
// ---------------------------------------------------------------------------
SIM_API int sim_init(const char* p0_bot_id, const char* p1_bot_id,
                     float p0_max_hp, float p1_max_hp,
                     float p0_atk, float p1_atk) {
    memset(g_players, 0, sizeof(g_players));
    g_players[0].power_leak_end_ms = 0;
    g_players[0].power_leak_step = 0.0f;
    g_players[1].power_leak_end_ms = 0;
    g_players[1].power_leak_step = 0.0f;
    g_players[0].dodge_end_ms = 0;
    g_players[1].dodge_end_ms = 0;
    g_players[0].last_shot_ms = 0;
    g_players[1].last_shot_ms = 0;
    g_players[0].last_dash_ms = 0;
    g_players[1].last_dash_ms = 0;
    g_players[0].last_ranged_dmg = 0.0f;
    g_players[1].last_ranged_dmg = 0.0f;
    g_players[0].last_ranged_hit_ms = 0;
    g_players[1].last_ranged_hit_ms = 0;
    g_players[0].ranged_boost_end_ms = 0;
    g_players[0].ranged_damage_bonus = 0.0f;
    g_players[0].ranged_speed_bonus = 0.0f;
    g_players[1].ranged_boost_end_ms = 0;
    g_players[1].ranged_damage_bonus = 0.0f;
    g_players[1].ranged_speed_bonus = 0.0f;

    g_sim_clock_ms = 1000;
    g_floater_count = 0;
    g_player_invincible = 0;
    g_log_head = 0;
    g_log_count = 0;
    g_last_announcement[0] = '\0';

    strncpy(g_players[0].bot_id, p0_bot_id ? p0_bot_id : "optimusprime_cin_tf", sizeof(g_players[0].bot_id) - 1);
    strncpy(g_players[1].bot_id, p1_bot_id ? p1_bot_id : "bonecrusher_cin_rotf", sizeof(g_players[1].bot_id) - 1);
    strncpy(g_p0_bot_id, g_players[0].bot_id, sizeof(g_p0_bot_id) - 1);
    strncpy(g_p1_bot_id, g_players[1].bot_id, sizeof(g_p1_bot_id) - 1);

    const SimRosterEntry* r0 = find_sim_roster(g_players[0].bot_id);
    const SimRosterEntry* r1 = find_sim_roster(g_players[1].bot_id);
    g_players[0].roster = r0;
    g_players[1].roster = r1;
    g_players[0].bot_class = r0 ? r0->bot_class : 0;
    g_players[1].bot_class = r1 ? r1->bot_class : 0;

    g_players[0].max_hp = p0_max_hp > 0.0f ? p0_max_hp : (r0 ? (float)r0->hp : 15000.0f);
    g_players[0].hp = g_players[0].max_hp;
    g_players[0].atk = p0_atk > 0.0f ? p0_atk : (r0 ? (float)r0->atk : 1000.0f);
    g_players[0].crit_rate = (r0 && (s_authentic_mode || p0_max_hp <= 0.0f)) ? r0->crit_chance : 0.20f;
    g_players[0].crit_damage_mult = (r0 && (s_authentic_mode || p0_max_hp <= 0.0f)) ? r0->crit_damage : 1.50f;
    g_players[0].block_reduction = 0.50f;

    g_players[1].max_hp = p1_max_hp > 0.0f ? p1_max_hp : (r1 ? (float)r1->hp : 15000.0f);
    g_players[1].hp = g_players[1].max_hp;
    g_players[1].atk = p1_atk > 0.0f ? p1_atk : (r1 ? (float)r1->atk : 1000.0f);
    g_players[1].crit_rate = (r1 && (s_authentic_mode || p1_max_hp <= 0.0f)) ? r1->crit_chance : 0.16f;
    g_players[1].crit_damage_mult = (r1 && (s_authentic_mode || p1_max_hp <= 0.0f)) ? r1->crit_damage : 1.50f;
    g_players[1].block_reduction = 0.50f;

    g_players[0].power_leak_end_ms = 0;
    g_players[0].power_leak_step = 0.0f;
    g_players[1].power_leak_end_ms = 0;
    g_players[1].power_leak_step = 0.0f;

    skill_dispatcher_init(0x100000);
    skill_dispatch_fight_reset();

    skill_log("SIM_INIT: P0=%s (HP=%.0f, ATK=%.0f) vs P1=%s (HP=%.0f, ATK=%.0f)",
              g_players[0].bot_id, g_players[0].max_hp, g_players[0].atk,
              g_players[1].bot_id, g_players[1].max_hp, g_players[1].atk);
    return 1;
}

SIM_API void sim_reset(void) {
    g_players[0].hp = g_players[0].max_hp;
    g_players[0].mana = 0.0f;
    g_players[0].buff_count = 0;
    g_players[0].is_blocking = 0;
    g_players[0].is_heavy = 0;
    g_players[0].in_special = 0;
    g_players[0].current_action = 0;
    g_players[0].prowl_charging = 0;
    g_players[0].prowl_charge_stacks = 0;
    g_players[0].prowl_melee_stacks = 0;

    g_players[1].hp = g_players[1].max_hp;
    g_players[1].mana = 0.0f;
    g_players[1].buff_count = 0;
    g_players[1].is_blocking = 0;
    g_players[1].is_heavy = 0;
    g_players[1].in_special = 0;
    g_players[1].current_action = 0;
    g_players[1].prowl_charging = 0;
    g_players[1].prowl_charge_stacks = 0;
    g_players[1].prowl_melee_stacks = 0;

    g_players[0].power_leak_end_ms = 0;
    g_players[0].power_leak_step = 0.0f;
    g_players[1].power_leak_end_ms = 0;
    g_players[1].power_leak_step = 0.0f;
    g_players[0].dodge_end_ms = 0;
    g_players[1].dodge_end_ms = 0;
    g_players[0].last_shot_ms = 0;
    g_players[1].last_shot_ms = 0;
    g_players[0].last_dash_ms = 0;
    g_players[1].last_dash_ms = 0;
    g_players[0].last_ranged_dmg = 0.0f;
    g_players[1].last_ranged_dmg = 0.0f;
    g_players[0].last_ranged_hit_ms = 0;
    g_players[1].last_ranged_hit_ms = 0;
    g_players[0].stun_end_ms = 0;
    g_players[1].stun_end_ms = 0;
    g_players[0].knockdown_end_ms = 0;
    g_players[1].knockdown_end_ms = 0;
    g_players[0].action_busy_end_ms = 0;
    g_players[1].action_busy_end_ms = 0;

    g_sim_clock_ms = 1000;
    g_floater_count = 0;
    skill_dispatch_fight_reset();
    skill_dispatch_simulation_tick(g_sim_clock_ms);
    skill_log("SIM_RESET: Fight reset for both combatants.");
}

SIM_API int sim_inject_buff(int target_idx, const char* mod_id, float duration_s, int stacks) {
    if (target_idx < 0 || target_idx >= 2 || !mod_id || !mod_id[0]) return 0;
    SimCombatant* c = &g_players[target_idx];

    // 0. Buff 闸门过滤检定 (Buff Gate Check: on_buff_gated，如黄豹免疫能量流失/燃烧)
    int out_allowed = 1;
    SkillBuffGateContext gate_ctx = {
        .buffs_controller = (void*)c,
        .applicant = (void*)&g_players[1 - target_idx],
        .stat_modifier = NULL,
        .modifier_id = mod_id,
        .target_bot_id = c->bot_id,
        .target_player_index = target_idx,
        .attacker_player_index = 1 - target_idx,
        .current_special_index = g_players[1 - target_idx].current_action >= 16 ? 1 : 0,
        .last_hit_index = 0,
        .current_hit_is_last = true,
        .is_heavy = g_players[1 - target_idx].is_heavy != 0,
        .last_hit_flags = 0x80,
        .allow_application = true
    };
    if (skill_dispatch_buff_gate(&gate_ctx, &out_allowed) && !out_allowed) {
        skill_log("SIM: Buff '%s' on P%d REJECTED by on_buff_gated!", mod_id, target_idx);
        return 0;
    }

    // 若即将施加具体角色专属的官方眩晕 Buff (例如 windblade_bleed_remote_stun 或 windblade_sp3_stun)，自动清理通用的 "stun" 占位 Buff，避免双重图标
    if (strstr(mod_id, "stun") != NULL && strcmp(mod_id, "stun") != 0) {
        for (int i = 0; i < c->buff_count; i++) {
            if (strcmp(c->buffs[i].mod_id, "stun") == 0) {
                for (int j = i; j < c->buff_count - 1; j++) {
                    c->buffs[j] = c->buffs[j + 1];
                }
                c->buff_count--;
                break;
            }
        }
    }

    // 检查是否已有相同 mod_id (非多层减益严格保持为1层，严禁溢出堆叠)
    const SimModMeta* meta_existing = s_authentic_mode ? find_sim_mod_meta(mod_id) : NULL;
    for (int i = 0; i < c->buff_count; i++) {
        if (strcmp(c->buffs[i].mod_id, mod_id) == 0) {
            int is_multi_stack = (strstr(mod_id, "bleed") != NULL ||
                                  strstr(mod_id, "shock") != NULL ||
                                  strstr(mod_id, "power_leak") != NULL ||
                                  strstr(mod_id, "crit_rate_stack") != NULL ||
                                  strstr(mod_id, "prowl_melee_buff") != NULL ||
                                  strstr(mod_id, "prowl_melee_charge") != NULL ||
                                  strstr(mod_id, "bumblebee_crit_buff") != NULL ||
                                  strstr(mod_id, "tantrum_dash_melee_buff") != NULL ||
                                  strstr(mod_id, "sideswipe_evade_counter") != NULL ||
                                  strstr(mod_id, "dirge_fear_shadow") != NULL ||
                                  strstr(mod_id, "venom_charge") != NULL ||
                                  strstr(mod_id, "blitzwing_clamp") != NULL ||
                                  strstr(mod_id, "nemesisprime_dark_energy") != NULL ||
                                  strstr(mod_id, "nemesisprime_sp2_") != NULL ||
                                  strstr(mod_id, "strongarm_citation") != NULL ||
                                  strstr(mod_id, "strongarm_passive_armor") != NULL ||
                                  strstr(mod_id, "strongarm_righteous") != NULL ||
                                  strstr(mod_id, "strongarm_heavy_armor_break") != NULL ||
                                  strstr(mod_id, "strongarm_sp2_armor_break") != NULL ||
                                  strstr(mod_id, "dragstrip_ranged_oh_counter") != NULL ||
                                  strstr(mod_id, "dragstrip_melee_oh_counter") != NULL);
            if (meta_existing && meta_existing->max_stacks > 1) {
                is_multi_stack = 1;
            }
            // 滑流专属减益与风刃震击严格限制为单层 (严禁多重叠加，刷新仅重置持续时间)
            if (strstr(mod_id, "slipstream_") != NULL || strstr(mod_id, "windblade_") != NULL) {
                is_multi_stack = 0;
            }
            // 亡灵天尊：泰坦充能多层堆叠 (上限40)，其余能力严格单层
            if (strstr(mod_id, "necrotronus_") != NULL) {
                is_multi_stack = (strcmp(mod_id, "necrotronus_titan_charge") == 0);
            }
            if (is_multi_stack) {
                c->buffs[i].stacks += stacks;
                if (meta_existing && meta_existing->max_stacks > 1 && c->buffs[i].stacks > meta_existing->max_stacks) {
                    c->buffs[i].stacks = meta_existing->max_stacks;
                }
            } else {
                c->buffs[i].stacks = 1; // 单层减益严格限制为 1 层！
            }
            if (duration_s > 0.0f) {
                c->buffs[i].duration_s = duration_s;
                c->buffs[i].remaining_ms = (int64_t)(duration_s * 1000.0f);
            }
            skill_log("SIM: Buff '%s' on P%d refreshed -> x%d", mod_id, target_idx, c->buffs[i].stacks);
            goto notify;
        }
    }

    if (c->buff_count < MAX_BUFFS) {
        SimBuff* b = &c->buffs[c->buff_count++];
        strncpy(b->mod_id, mod_id, sizeof(b->mod_id) - 1);
        b->duration_s = duration_s;
        b->remaining_ms = (duration_s > 0.0f) ? (int64_t)(duration_s * 1000.0f) : -1;
        b->stacks = (stacks > 0) ? stacks : 1;
        b->applied_ms = g_sim_clock_ms;
        b->dot_damage_per_sec = 0.0f;

        // 如果是流血、震击、灼烧、酸化等 DOT，优先从 StatMod 规范提取精确总伤倍率；
        // 若已知为官方注册的 non-DOT StatMod (如 drift_focus_bleed_boost / bleed_immune / remote_stun)，严禁误触名称子串兜底！
        if (meta_existing) {
            if (meta_existing->kind >= SMOD_DOT_BLEED && meta_existing->kind <= SMOD_DOT_ACID && meta_existing->magnitude > 0.0f) {
                float dur = (duration_s > 0.0f) ? duration_s : (meta_existing->duration_s > 0.0f ? meta_existing->duration_s : 4.0f);
                b->dot_damage_per_sec = g_players[1 - target_idx].atk * meta_existing->magnitude / dur;
                b->next_dot_ms = g_sim_clock_ms + 500;
            }
        } else if (strstr(mod_id, "bleed") != NULL) {
            b->dot_damage_per_sec = g_players[1 - target_idx].atk * 0.40f;
            b->next_dot_ms = g_sim_clock_ms + 1000;
        } else if (strstr(mod_id, "shock") != NULL) {
            b->dot_damage_per_sec = g_players[1 - target_idx].atk * 0.50f;
            b->next_dot_ms = g_sim_clock_ms + 500;
        } else if (strstr(mod_id, "burn") != NULL || strstr(mod_id, "acid") != NULL || strstr(mod_id, "incinerat") != NULL) {
            b->dot_damage_per_sec = g_players[1 - target_idx].atk * 0.40f;
            b->next_dot_ms = g_sim_clock_ms + 500;
        }
        skill_log("SIM: Buff '%s' applied to P%d (dur=%.1fs, stacks=%d)", mod_id, target_idx, duration_s, b->stacks);
    }

notify:
    // 通知技能模块
    {
        SkillBuffAppliedContext app_ctx = {
            .buffs_controller = (void*)c,
            .applicant = (void*)&g_players[1 - target_idx],
            .stat_modifier = NULL,
            .modifier_id = mod_id,
            .target_bot_id = c->bot_id,
            .target_player_index = target_idx,
            .attacker_player_index = 1 - target_idx,
            .override_duration = duration_s,
            .now_ms = g_sim_clock_ms
        };
        skill_dispatch_buff_applied(&app_ctx);
    }
    return 1;
}

SIM_API float sim_get_projectile_speed(int player_idx, float base_speed, int is_heavy) {
    if (player_idx < 0 || player_idx >= 2) return base_speed;
    float mult = 1.0f;

    // 1. Bot-specific projectile speed (e.g. Megatron fusion cannon heavy attack)
    float bot_mult = skill_dispatch_projectile_speed(player_idx, is_heavy);
    if (bot_mult > 0.0f) {
        mult *= bot_mult;
    }

    // 2. Generic timed ranged speed boost (Prowl SP2, Arcee SP1, etc.)
    if (g_sim_clock_ms < g_players[player_idx].ranged_boost_end_ms && g_players[player_idx].ranged_speed_bonus > 0.0f) {
        mult *= (1.0f + g_players[player_idx].ranged_speed_bonus);
    }

    return base_speed * mult;
}

SIM_API int sim_remove_buff(int target_idx, const char* mod_id, int count) {
    if (target_idx < 0 || target_idx >= 2 || !mod_id || !mod_id[0]) return 0;
    SimCombatant* c = &g_players[target_idx];
    for (int i = 0; i < c->buff_count; i++) {
        if (strstr(c->buffs[i].mod_id, mod_id) != NULL) {
            if (count > 0 && c->buffs[i].stacks > count) {
                c->buffs[i].stacks -= count;
                skill_log("SIM: Consumed %d stack(s) of '%s' on P%d, left %d", count, mod_id, target_idx, c->buffs[i].stacks);
            } else {
                skill_log("SIM: Removed '%s' from P%d", c->buffs[i].mod_id, target_idx);
                if (strstr(c->buffs[i].mod_id, "stun") != NULL) {
                    c->stun_end_ms = 0;
                }
                for (int j = i; j < c->buff_count - 1; j++) {
                    c->buffs[j] = c->buffs[j + 1];
                }
                c->buff_count--;
            }
            return 1;
        }
    }
    return 0;
}

SIM_API void sim_set_block(int player_idx, int is_blocking) {
    if (player_idx < 0 || player_idx >= 2) return;
    if (s_authentic_mode && is_blocking && !sim_can_act(player_idx)) {
        skill_log("SIM: P%d block ignored (stunned/knocked down/busy)", player_idx);
        return;
    }
    g_players[player_idx].is_blocking = is_blocking;
    if (is_blocking) {
        g_players[player_idx].block_enter_ms = g_sim_clock_ms;
        skill_dispatch_block_state(player_idx, 1);
        skill_log("SIM: P%d ENTERED block stance", player_idx);
    } else {
        skill_dispatch_block_state(player_idx, 0);
        skill_log("SIM: P%d EXITED block stance", player_idx);
    }
}

SIM_API int sim_dodge(int player_idx, int dodge_type) {
    if (player_idx < 0 || player_idx >= 2) return 0;
    if (s_authentic_mode && !sim_can_act(player_idx)) return 0;
    SimCombatant* c = &g_players[player_idx];
    int opp_idx = 1 - player_idx;
    SimCombatant* opp = &g_players[opp_idx];

    // 激活闪避无敌帧窗口 (持续 600ms)
    c->dodge_end_ms = g_sim_clock_ms + 600;

    // 响应式规避最近射出的远程子弹 (对方在 600ms 内开枪，或子弹刚命中):
    if ((g_sim_clock_ms - opp->last_shot_ms <= 600) || (g_sim_clock_ms - c->last_ranged_hit_ms <= 600 && c->last_ranged_dmg > 0.0f)) {
        if (c->last_ranged_dmg > 0.0f) {
            c->hp += c->last_ranged_dmg; // 伤害回退/闪避化解
            if (c->hp > c->max_hp) c->hp = c->max_hp;
            c->last_ranged_dmg = 0.0f;
            c->last_ranged_hit_ms = 0;
        }
        push_floater(player_idx, 4, 0.0f, "闪避");
        skill_log("SIM: P%d reactively EVADED incoming ranged shot from P%d!", player_idx, opp_idx);
        if (strstr(c->bot_id, "sideswipe_gs") != NULL) {
            skill_add_mana(player_idx, 0.39f); // 13% 能量
            sim_inject_buff(player_idx, "sideswipe_evade_ranged_power", 1.0f, 1);
            skill_overlay("[横炮] 极速闪避远程！获得+13%%能量！");
            push_floater(player_idx, 3, 0.39f, "+13% 能量");
            skill_log("SIDESWIPE_EVADE_RANGED: P%d evaded remote shot, gained +13%% power", player_idx);
        }
    }

    // 响应式规避对方刚刚发起的冲锋攻击 (500ms 内):
    if (g_sim_clock_ms - opp->last_dash_ms <= 500) {
        if (strstr(c->bot_id, "sideswipe_gs") != NULL) {
            sim_inject_buff(player_idx, "sideswipe_evade_dash_crit_damage", 6.0f, 1);
            skill_overlay("[横炮] 闪避冲锋！暴击伤害提升108%！");
            push_floater(player_idx, 1, 0.0f, "+108% 暴击伤害");
            skill_log("SIDESWIPE_EVADE_DASH: P%d evaded dash, gained +108%% crit dmg", player_idx);
        }
    }

    if (dodge_type == 0) { // 0 = 后闪 (Dash Back)
        c->last_backdash_ms = g_sim_clock_ms;
        if (strstr(c->bot_id, "prowl") != NULL) {
            c->prowl_charging = 1;
            c->prowl_charge_start_ms = g_sim_clock_ms;
            c->prowl_charge_stacks = 1;
            c->next_prowl_tick_ms = g_sim_clock_ms + 500;
            sim_remove_buff(player_idx, "prowl_melee_charge", 99);
            sim_inject_buff(player_idx, "prowl_melee_charge", 6.0f, 1);
            skill_overlay("[P%d] 立即投降！(近战充能: 1/10层, 规避率: 54%%)", player_idx);
            push_floater(player_idx, 5, 0.0f, "💨 警车后闪充能 (1/10)");
        } else if (strstr(c->bot_id, "bumblebee") != NULL && strstr(c->bot_id, "bumblebee_cin_dotm") == NULL) {
            sim_inject_buff(player_idx, "bumblebee_dodge_evade_melee", -1.0f, 1);
            push_floater(player_idx, 5, 0.0f, "🛡️ 近战规避 (32%)");
            skill_overlay("[P%d] 小黄蜂后闪！获得常驻近战规避 (32%%)", player_idx);
        } else {
            push_floater(player_idx, 5, 0.0f, "💨 后闪 (Dash Back)");
        }

        skill_dispatch_dodge_enter(player_idx);
        skill_log("SIM: P%d performed Dash Back (后闪)", player_idx);
        return 1;
    } else if (dodge_type == 1) { // 1 = 侧闪 (Sidestep)
        c->last_sidestep_ms = g_sim_clock_ms;
        if (strstr(c->bot_id, "bumblebee") != NULL && strstr(c->bot_id, "bumblebee_cin_dotm") == NULL) {
            int stacks = skill_count_buffs(player_idx, "bumblebee_crit_buff");
            if (stacks < 3) {
                sim_inject_buff(player_idx, "bumblebee_crit_buff", 8.0f, 1);
                stacks++;
            }
            c->crit_rate = 0.20f + 0.28f * (float)stacks;
            push_floater(player_idx, 1, 0.0f, "✨ 暴击率+28%");
            skill_overlay("[P%d] 小黄蜂侧闪！暴击增益 (层数:%d, 暴击率:%.0f%%)", player_idx, stacks, c->crit_rate * 100.0f);
        } else {
            push_floater(player_idx, 5, 0.0f, "💨 侧闪 (Sidestep)");
        }

        skill_dispatch_dodge_enter(player_idx);
        skill_log("SIM: P%d performed Sidestep (侧闪)", player_idx);
        return 1;
    }
    return 0;
}

SIM_API void sim_tick(uint32_t dt_ms) {
    g_sim_clock_ms += dt_ms;

    // 1. 先检查两方 Buff 倒计时与 DOT 扣血，再派发模拟时钟 (确保到期移除立即反映给各模块)
    for (int p = 0; p < 2; p++) {
        SimCombatant* c = &g_players[p];
        for (int i = 0; i < c->buff_count; ) {
            // DOT 跳伤害
            if (c->buffs[i].dot_damage_per_sec > 0.0f && g_sim_clock_ms >= c->buffs[i].next_dot_ms) {
                float tick_dmg = c->buffs[i].dot_damage_per_sec * 0.5f; // 0.5s 一跳
                if (s_authentic_mode && c->buffs[i].stacks > 1) {
                    tick_dmg *= (float)c->buffs[i].stacks;
                }
                c->hp -= tick_dmg;
                if (c->hp < 0.0f) c->hp = 0.0f;
                c->buffs[i].next_dot_ms = g_sim_clock_ms + 500;
                push_floater(p, 0, tick_dmg, "DOT伤害");
            }

            // 倒计时递减
            if (c->buffs[i].remaining_ms > 0) {
                c->buffs[i].remaining_ms -= (int64_t)dt_ms;
                if (c->buffs[i].remaining_ms <= 0) {
                    skill_log("SIM: Buff '%s' on P%d EXPIRED", c->buffs[i].mod_id, p);
                    if (strstr(c->buffs[i].mod_id, "stun") != NULL) {
                        c->stun_end_ms = 0;
                    }
                    for (int j = i; j < c->buff_count - 1; j++) {
                        c->buffs[j] = c->buffs[j + 1];
                    }
                    c->buff_count--;
                    continue;
                }
            }
            i++;
        }
        if (c->is_blocking && (sim_is_stunned(p) || sim_is_knocked_down(p))) {
            c->is_blocking = 0;
            skill_dispatch_block_state(p, 0);
        }
    }

    // 2. 驱动时钟到所有技能模块 (如电影擎天柱的 1s 净化定时器，漂移/横炮流血联动等)
    skill_dispatch_simulation_tick(g_sim_clock_ms);

    // 3. 警车充能递增与小黄蜂暴击 Buff 检查
    for (int p = 0; p < 2; p++) {
        SimCombatant* c = &g_players[p];
        if (c->prowl_charging) {
            if (g_sim_clock_ms >= c->next_prowl_tick_ms) {
                c->prowl_charge_stacks++;
                c->next_prowl_tick_ms = g_sim_clock_ms + 500;
                sim_remove_buff(p, "prowl_melee_charge", 99);
                sim_inject_buff(p, "prowl_melee_charge", 6.0f, c->prowl_charge_stacks);
                push_floater(p, 5, 0.0f, "充能+1");
                if (c->prowl_charge_stacks >= 10) {
                    c->prowl_charging = 0;
                    sim_remove_buff(p, "prowl_melee_charge", 99);
                    sim_inject_buff(p, "prowl_melee_buff", 6.0f, 10);
                    c->prowl_melee_stacks = 10;
                    skill_overlay("[P%d] 警车充能满10层！近战伤害+110%% (持续6秒)", p);
                    push_floater(p, 5, 0.0f, "✨ 满层近战增益 (+110%)");
                }
            }
        }
        if (strstr(c->bot_id, "bumblebee") != NULL && strstr(c->bot_id, "bumblebee_cin_dotm") == NULL) {
            int c_stacks = skill_count_buffs(p, "bumblebee_crit_buff");
            c->crit_rate = 0.20f + 0.28f * (float)c_stacks;
        }
    }

    // 4. 能量流失扣减 (Power Leak / Drain)
    for (int p = 0; p < 2; p++) {
        SimCombatant* c = &g_players[p];
        if (strstr(c->bot_id, "cheetor") != NULL) continue; // 黄豹能量守护免疫

        int leak_stacks = skill_count_buffs(p, "power_leak") + skill_count_buffs(p, "power_drain");
        float drain_step = 0.0f;
        if (g_sim_clock_ms < c->power_leak_end_ms && c->power_leak_step > 0.0f) {
            drain_step = c->power_leak_step * ((float)dt_ms / 16.0f);
        } else if (leak_stacks > 0) {
            drain_step = 0.05f * (float)leak_stacks * ((float)dt_ms / 1000.0f);
        }
        if (drain_step > 0.0f && c->mana > 0.0f) {
            c->mana -= drain_step;
            if (c->mana < 0.0f) c->mana = 0.0f;
        }
    }
}


SIM_API int sim_dash(int player_idx) {
    if (player_idx < 0 || player_idx >= 2) return 0;
    SimCombatant* c = &g_players[player_idx];
    c->last_dash_ms = g_sim_clock_ms;
    // 主动前冲，打断充能
    if (c->prowl_charging) {
        prowl_finish_charge_sim(player_idx, "dash forward");
    }
    push_floater(player_idx, 5, 0.0f, "⏩ 前冲 (Dash)");
    skill_log("SIM: P%d performed Dash (前冲)", player_idx);
    skill_dispatch_attack_start(player_idx, 2);
    return 1;
}

static float sim_accumulate_power_rate_mod(int player_idx) {
    if (player_idx < 0 || player_idx >= 2) return 1.0f;
    SimCombatant* c = &g_players[player_idx];
    float delta = 0.0f;
    for (int i = 0; i < c->buff_count; i++) {
        const SimModMeta* meta = find_sim_mod_meta(c->buffs[i].mod_id);
        if (meta && meta->kind == SMOD_POWER_RATE) {
            delta += meta->magnitude * (float)c->buffs[i].stacks;
        }
    }
    float mult = 1.0f + delta;
    if (mult < 0.0f) mult = 0.0f;
    return mult;
}

static int sim_is_special_tier_locked(int player_idx, int sp_idx) {
    if (player_idx < 0 || player_idx >= 2 || sp_idx < 1 || sp_idx > 3) return 0;
    if (g_sim_special_lock_end_ms[player_idx] > 0 && g_sim_clock_ms < g_sim_special_lock_end_ms[player_idx]) {
        return 1;
    }
    if (sp_idx == 1) return skill_has_buff(player_idx, "disable_sp1");
    if (sp_idx == 2) return skill_has_buff(player_idx, "disable_sp2");
    return skill_has_buff(player_idx, "disable_sp3");
}

SIM_API int sim_attack_start(int attacker_idx, int action_type) {
    if (attacker_idx < 0 || attacker_idx >= 2) return 0;
    int start_sp_idx = (action_type == 16) ? 1 : ((action_type == 32) ? 2 : ((action_type == 64 || action_type == 0x203) ? 3 : ((action_type == 0x201) ? 1 : ((action_type == 0x202) ? 2 : 0))));
    if (start_sp_idx > 0 && sim_is_special_tier_locked(attacker_idx, start_sp_idx)) {
        skill_log("SPECIAL_LOCK: P%d suppressed SP%d attack_start", attacker_idx, start_sp_idx);
        return 0;
    }
    SimCombatant* atker = &g_players[attacker_idx];
    atker->current_action = action_type;
    int is_special = (action_type == 16 || action_type == 32 || action_type == 64 || action_type == 0x200);
    atker->is_heavy = (action_type == 4 || action_type == 0x100);
    atker->in_special = (is_special && action_type != 4 && action_type != 0x100);
    // 放S技，无论打没打中，都打断
    if (atker->in_special && atker->prowl_charging) {
        prowl_finish_charge_sim(attacker_idx, "special attack start");
    }
    if (s_authentic_mode) {
        if (action_type == 16) sim_dispatch_python_triggers(attacker_idx, STRIG_ON_SP1_ACTIVATE, SLVL_ALL);
        else if (action_type == 32) sim_dispatch_python_triggers(attacker_idx, STRIG_ON_SP2_ACTIVATE, SLVL_ALL);
        else if (action_type == 64) sim_dispatch_python_triggers(attacker_idx, STRIG_ON_SP3_ACTIVATE, SLVL_ALL);
    }
    skill_dispatch_attack_start(attacker_idx, action_type);
    skill_log("SIM_ATTACK_START: P%d started action %d (%s)", attacker_idx, action_type, atker->bot_id);
    return 1;
}

SIM_API int sim_attack(int attacker_idx, int action_type, int hit_index,
                       int is_last_hit, int is_blocked) {
    if (attacker_idx < 0 || attacker_idx >= 2) return 0;
    int target_idx = 1 - attacker_idx;
    SimCombatant* atker = &g_players[attacker_idx];
    SimCombatant* victim = &g_players[target_idx];

    int sp_idx = 0;
    if (action_type == 16) sp_idx = 1;
    else if (action_type == 32) sp_idx = 2;
    else if (action_type == 64) sp_idx = 3;
    if (sp_idx > 0 && hit_index == 0 && sim_is_special_tier_locked(attacker_idx, sp_idx)) {
        skill_log("SPECIAL_LOCK: P%d suppressed SP%d attack", attacker_idx, sp_idx);
        return 0;
    }

    int target_check_idx = target_idx;
    int auto_block_mode = (is_blocked < 0) || s_authentic_mode;
    if (is_blocked < 0) {
        is_blocked = victim->is_blocking ? 1 : 0;
    }

    // 放S技：触发 attack_start (含充能打断与逆火反噬)
    if (sp_idx > 0) {
        if (hit_index == 0) {
            skill_dispatch_attack_start(attacker_idx, action_type);
        }
    }

    int is_heavy = (action_type == 4);
    int is_ranged = (action_type == 8);
    if (s_authentic_mode && atker->roster) {
        if (is_heavy && hit_index >= 0 && hit_index < atker->roster->heavy_hits) {
            is_ranged = atker->roster->heavy_ranged[hit_index];
        } else if (sp_idx == 1 && hit_index >= 0 && hit_index < atker->roster->sp1_hits) {
            is_ranged = atker->roster->sp1_ranged[hit_index];
        } else if (sp_idx == 2 && hit_index >= 0 && hit_index < atker->roster->sp2_hits) {
            is_ranged = atker->roster->sp2_ranged[hit_index];
        }
    }
    s_sim_current_hit_is_last = is_last_hit ? 1 : 0;
    s_sim_current_hit_index = hit_index;

    atker->current_action = action_type;
    atker->in_special = (sp_idx > 0);
    int was_heavy = atker->is_heavy;
    atker->is_heavy = is_heavy;

    if (auto_block_mode && is_blocked) {
        if (is_heavy || sp_idx == 3 || skill_has_buff(attacker_idx, "unblockable") || skill_dispatch_unblockable_check(attacker_idx)) {
            is_blocked = 0;
            victim->is_blocking = 0;
            skill_dispatch_block_state(target_check_idx, 0);
            skill_log("SIM_ATTACK: P%d broke P%d block (heavy=%d sp=%d unblockable=%d)",
                      attacker_idx, target_check_idx, is_heavy, sp_idx, skill_has_buff(attacker_idx, "unblockable") || skill_dispatch_unblockable_check(attacker_idx));
        }
    }

    if (is_heavy && !was_heavy) {
        skill_dispatch_attack_start(attacker_idx, 4);
    }

    // 远程攻击闪避/穿透判定 (Evade / Penetration Check)
    int out_evade = 0;
    SkillEvadeContext evade_ctx = {
        .entity_attr = (void*)victim,
        .bot_id = victim->bot_id,
        .player_index = target_idx,
        .is_ranged = (bool)is_ranged,
        .original_evade_result = 0,
        .base_chance = 0.0f,
        .modified_chance = 0.0f,
        .force_guaranteed = false
    };

    int penetrated = 0;
    if (is_ranged && (skill_is_heavy_attacking(target_idx) || skill_has_buff(target_idx, "windblade_heavy_range_immune") || skill_has_buff(target_idx, "slipstream_heavy_range_immune") || skill_dispatch_ranged_pierce_check(target_idx, action_type))) {
        penetrated = 1;
    }

    if (is_ranged) {
        atker->last_shot_ms = g_sim_clock_ms;
        // 防守方处于闪避无敌帧窗口中，必定规避远程射击
        if (g_sim_clock_ms < victim->dodge_end_ms) {
            out_evade = 1;
            skill_log("SIM_ATTACK: P%d ranged shot was EVADED by P%d (active dodge window)!", attacker_idx, target_idx);
            if (strstr(victim->bot_id, "sideswipe_gs") != NULL) {
                skill_add_mana(target_idx, 0.39f);
                sim_inject_buff(target_idx, "sideswipe_evade_ranged_power", 1.0f, 1);
                skill_overlay("[横炮] 极速闪避远程！获得+13%%能量！");
                push_floater(target_idx, 3, 0.39f, "+13% 能量");
                skill_log("SIDESWIPE_EVADE_RANGED: P%d evaded shot, gained +13%% power", target_idx);
            }
        }
    }

    if (action_type == 32) { // 冲锋攻击
        atker->last_dash_ms = g_sim_clock_ms;
        if (g_sim_clock_ms < victim->dodge_end_ms) {
            out_evade = 1;
            if (strstr(victim->bot_id, "sideswipe_gs") != NULL) {
                sim_inject_buff(target_idx, "sideswipe_evade_dash_crit_damage", 6.0f, 1);
                skill_overlay("[横炮] 闪避冲锋！暴击伤害提升108%！");
                push_floater(target_idx, 1, 0.0f, "+108% 暴击伤害");
            }
        }
    }

    // 亡灵天尊规避克制：近战攻击削减对手 20% 规避几率
    if (!is_ranged && strstr(atker->bot_id, "necrotronus") != NULL && out_evade) {
        if (skill_random_float() < 0.20f) {
            out_evade = 0;
            skill_log("SIM: Defender P%d evade suppressed by Necrotronus anti-evade (20%%)!", target_idx);
        }
    }

    if (penetrated || out_evade || (skill_dispatch_evade_check(&evade_ctx, &out_evade) && out_evade)) {
        skill_log("SIM_ATTACK: P%d attack was EVADED/PENETRATED by P%d (%s)!", attacker_idx, target_idx, victim->bot_id);
        if ((penetrated || strstr(victim->bot_id, "windblade") != NULL || strstr(victim->bot_id, "slipstream") != NULL) && is_ranged) {
            push_floater(target_idx, 4, 0.0f, "💨 穿透规避");
        } else {
            push_floater(target_idx, 4, 0.0f, "规避");
        }
        if (is_last_hit) {
            atker->current_action = 0;
            atker->is_heavy = 0;
            atker->in_special = 0;
        }
        return 0;
    }

    // 基础伤害计算
    float base_dmg = atker->atk;
    // 亡灵天尊：每层泰坦充能增加 1.5% 攻击力
    if (strstr(atker->bot_id, "necrotronus") != NULL) {
        int charges = skill_count_buffs(attacker_idx, "necrotronus_titan_charge");
        base_dmg *= (1.0f + 0.015f * (float)charges);
    }
    if (s_authentic_mode) {
        float split = 1.0f;
        const SimRosterEntry* r = atker->roster;
        if (action_type == 1) base_dmg *= 0.20f;
        else if (action_type == 2) base_dmg *= 0.40f;
        else if (action_type == 4) {
            if (r && hit_index >= 0 && hit_index < r->heavy_hits && r->heavy_splits[hit_index] > 0.0f) {
                split = r->heavy_splits[hit_index];
            }
            base_dmg *= 0.80f * split;
        } else if (action_type == 8) base_dmg *= 0.20f;
        else if (sp_idx == 1) {
            if (r && hit_index >= 0 && hit_index < r->sp1_hits && r->sp1_splits[hit_index] > 0.0f) {
                split = r->sp1_splits[hit_index];
            }
            base_dmg *= 1.50f * split;
        } else if (sp_idx == 2) {
            if (r && hit_index >= 0 && hit_index < r->sp2_hits && r->sp2_splits[hit_index] > 0.0f) {
                split = r->sp2_splits[hit_index];
            }
            base_dmg *= 3.00f * split;
        } else if (sp_idx == 3) {
            if (r && hit_index >= 0 && hit_index < r->sp3_hits && r->sp3_splits[hit_index] > 0.0f) {
                split = r->sp3_splits[hit_index];
            }
            base_dmg *= 3.00f * split;
        }
    } else {
        if (action_type == 1) base_dmg *= 0.25f;       // 轻击
        else if (action_type == 2) base_dmg *= 0.40f;  // 中击
        else if (action_type == 4) base_dmg *= 1.00f;  // 重击
        else if (action_type == 8) base_dmg *= 0.35f;  // 远程射击 (Ranged)
        else if (sp_idx == 1) base_dmg *= 1.80f;       // SP1
        else if (sp_idx == 2) base_dmg *= 2.80f;       // SP2
        else if (sp_idx == 3) base_dmg *= 4.50f;       // SP3
    }

    // 暴击率构成计算 (Crit Rate Breakdown & Roll Dice)
    float base_crit = atker->crit_rate;
    float resolution_crit = 0.0f;
    float blade_crit = 0.0f;
    bool is_thundercracker = (strstr(atker->bot_id, "thundercracker") != NULL);

    // 亡灵天尊重击暴击率：每层泰坦充能 +1%
    float necro_heavy_crit = 0.0f;
    if (strstr(atker->bot_id, "necrotronus") != NULL && is_heavy) {
        int charges = skill_count_buffs(attacker_idx, "necrotronus_titan_charge");
        necro_heavy_crit = 0.01f * (float)charges;
    }

    float module_crit = skill_dispatch_crit_chance_mod(attacker_idx, action_type);
    float buff_crit = s_authentic_mode ? sim_get_crit_rate_from_buffs(attacker_idx, target_idx) : 0.0f;
    float raw_total_crit_rate = base_crit + blade_crit + resolution_crit + necro_heavy_crit + module_crit + buff_crit;
    if (is_thundercracker && !is_ranged && sp_idx == 0) {
        raw_total_crit_rate = 0.0f; // 惊天雷近战 0 暴击
    }
    float total_crit_rate = raw_total_crit_rate;
    if (total_crit_rate < 0.0f) total_crit_rate = 0.0f;
    if (total_crit_rate > 1.0f) total_crit_rate = 1.0f;

    // 暴击检定 (Roll Dice)
    float roll = skill_random_float();
    float roll_pct = roll * 100.0f;
    float crit_rate_pct = total_crit_rate * 100.0f;
    int is_crit = (roll < total_crit_rate);

    skill_dispatch_crit_rolled(attacker_idx, action_type, is_last_hit ? 1 : 0, is_crit);

    if (is_crit) {
        float crit_mult = atker->crit_damage_mult;
        if (s_authentic_mode) {
            crit_mult += sim_get_crit_damage_bonus_from_buffs(attacker_idx, raw_total_crit_rate);
        }
        crit_mult += skill_dispatch_crit_damage_mod(attacker_idx, action_type);
        if (strstr(atker->bot_id, "necrotronus") != NULL && skill_has_buff(attacker_idx, "necrotronus_overwhelming_power")) {
            if (!s_authentic_mode || find_sim_mod_meta("necrotronus_overwhelming_power") == NULL ||
                find_sim_mod_meta("necrotronus_overwhelming_power")->kind != SMOD_CRIT_DAMAGE) {
                crit_mult += 0.803f; // 觉醒愤怒：势不可挡激活时暴伤增加 80.3%
            }
        }
        base_dmg *= crit_mult;
        if (blade_crit > 0.0f || resolution_crit > 0.0f) {
            skill_log("ROLL_DICE_PASS: [%s] 暴击检定 PASS! (Roll: %.1f%% < %.1f%% [基础%.1f%% + 剑刃%.1f%% + 决心%.1f%%])",
                      atker->bot_id, roll_pct, crit_rate_pct,
                      base_crit * 100.0f, blade_crit * 100.0f, resolution_crit * 100.0f);
        } else {
            skill_log("ROLL_DICE_PASS: [%s] 暴击检定 PASS! (Roll: %.1f%% < %.1f%% [基础%.1f%%])",
                      atker->bot_id, roll_pct, crit_rate_pct, base_crit * 100.0f);
        }
    } else {
        if (blade_crit > 0.0f || resolution_crit > 0.0f) {
            skill_log("ROLL_DICE_FAIL: [%s] 暴击检定 FAIL (Roll: %.1f%% >= %.1f%% [基础%.1f%% + 剑刃%.1f%% + 决心%.1f%%])",
                      atker->bot_id, roll_pct, crit_rate_pct,
                      base_crit * 100.0f, blade_crit * 100.0f, resolution_crit * 100.0f);
        } else {
            skill_log("ROLL_DICE_FAIL: [%s] 暴击检定 FAIL (Roll: %.1f%% >= %.1f%% [基础%.1f%%])",
                      atker->bot_id, roll_pct, crit_rate_pct, base_crit * 100.0f);
        }
    }

    // 命中上下文构建并派发给解耦技能系统 (skill_optimus_mv, skill_megatron, etc.)
    SkillHitContext hit_ctx = {
        .attacker_entity = (void*)atker,
        .target_entity = (void*)victim,
        .attacker_bot_id = atker->bot_id,
        .target_bot_id = victim->bot_id,
        .attacker_player_index = attacker_idx,
        .target_player_index = target_idx,
        .special_index = sp_idx,
        .hit_index = hit_index,
        .is_last_hit = (bool)is_last_hit,
        .is_ranged = (bool)is_ranged,
        .is_melee = (!is_ranged && sp_idx == 0),
        .is_heavy = (bool)is_heavy,
        .is_crit = (bool)is_crit,
        .is_blocked = (bool)is_blocked,
        .base_damage = base_dmg,
        .modified_damage = base_dmg,
        .armor_penetration = 0.0f,
        .hit_flags = 0x2180 | (is_last_hit ? 0x80 : 0) | (is_crit ? 32 : 0) | (is_blocked ? 4 : 1),
        .action_type = action_type
    };

    skill_dispatch_hit_connected(&hit_ctx);

    if (s_authentic_mode && !is_blocked) {
        uint32_t cur_lvl = SLVL_MEDIUM;
        if (sp_idx == 1) cur_lvl = SLVL_SP1;
        else if (sp_idx == 2) cur_lvl = SLVL_SP2;
        else if (sp_idx == 3) cur_lvl = SLVL_SP3;
        else if (is_heavy) cur_lvl = SLVL_HEAVY;
        else if (is_ranged) cur_lvl = SLVL_RANGED;
        else if (action_type == 1) cur_lvl = SLVL_LIGHT;

        uint32_t trig = STRIG_ON_HIT;
        if (is_heavy) trig |= STRIG_ON_HEAVY_HIT;
        if (sp_idx == 1) trig |= STRIG_ON_SP1_HIT;
        else if (sp_idx == 2) trig |= STRIG_ON_SP2_HIT;
        else if (sp_idx == 3) trig |= STRIG_ON_SP3_HIT;
        if (is_crit) trig |= STRIG_ON_CRIT;
        sim_dispatch_python_triggers(attacker_idx, trig, cur_lvl);
    }

    float final_dmg = hit_ctx.modified_damage;
    // 亡灵天尊势不可挡模式：受到近战伤害放大 30%
    if (!is_ranged && sp_idx == 0 && strstr(victim->bot_id, "necrotronus") != NULL) {
        if (skill_has_buff(target_idx, "necrotronus_overwhelming_power")) {
            final_dmg *= 1.30f;
        }
    }
    // 通用被动护甲减伤托底 (对未在独立 bot 模块中减免的角色生效，支持 armor_penetration 穿透)
    if (final_dmg == base_dmg) {
        if (skill_has_buff(target_idx, "block_armor") || skill_has_buff(target_idx, "armor_up")) {
            float dr = 0.165f * (1.0f - (hit_ctx.armor_penetration > 1.0f ? 1.0f : (hit_ctx.armor_penetration < 0.0f ? 0.0f : hit_ctx.armor_penetration)));
            final_dmg *= (1.0f - dr);
        }
    }
    if (is_blocked && !is_heavy) {
        float eff_block_red = victim->block_reduction;
        if (skill_has_buff(target_idx, "strongarm_sig_protocol")) {
            eff_block_red += 0.20f;
        }
        if (eff_block_red > 0.90f) eff_block_red = 0.90f;
        final_dmg *= (1.0f - eff_block_red);
    }

    if (target_idx == 0 && g_player_invincible) {
        final_dmg = 0.0f;
    }

    extern float skill_megatronus_filter_damage(int target_player_index, float final_damage);
    final_dmg = skill_megatronus_filter_damage(target_idx, final_dmg);

    victim->hp -= final_dmg;
    if (victim->hp < 0.0f) victim->hp = 0.0f;
    if (s_authentic_mode && !is_blocked && final_dmg > 0.0f) {
        skill_dispatch_hitreact_enter(target_idx);
    }
    if (is_ranged) {
        victim->last_ranged_dmg = final_dmg;
        victim->last_ranged_hit_ms = g_sim_clock_ms;
    }

    // 近战打中对手，打断充能 (排除远程射击 is_ranged 与特殊技 sp_idx > 0)
    if (!is_ranged && sp_idx == 0 && atker->prowl_charging) {
        prowl_finish_charge_sim(attacker_idx, "melee attack hit opponent");
    }
    // 被对方击中打断充能
    if (victim->prowl_charging && final_dmg > 0.0f && !is_blocked) {
        prowl_finish_charge_sim(target_idx, "struck by opponent");
    }

    // 攻击方回气结算 (对齐 hook_197 官方原版基准: 1格=300点)
    if (sp_idx == 0) {
        float atk_gain = 0.05f; // 轻击 15点 = 0.05格
        if (action_type == 1) atk_gain = 0.05f;        // 轻击 15点 = 0.05格
        else if (action_type == 2) atk_gain = 0.10f;   // 中击 30点 = 0.10格
        else if (action_type == 4) atk_gain = 0.20f;   // 重击 60点 = 0.20格
        else if (action_type == 8) atk_gain = 0.05f;   // 远程 15点 = 0.05格

        if (is_blocked) {
            atk_gain *= 0.5f; // 攻击被格挡时获取减半
        }
        if (skill_has_buff(attacker_idx, "power_lock")) {
            atk_gain = 0.0f; // 能量锁定禁止回气
        }
        if (skill_has_buff(attacker_idx, "power_gain") || skill_has_buff(attacker_idx, "buff_power")) {
            atk_gain *= 1.5f; // 能量获取增益
        }
        float rate_atk = skill_dispatch_power_gain_rate_mod(attacker_idx) * sim_accumulate_power_rate_mod(attacker_idx);
        if (rate_atk >= 0.0f) {
            atk_gain *= rate_atk;
        }
        atker->mana += atk_gain;
        if (atker->mana > 3.0f) atker->mana = 3.0f;
    } else {
        // 扣除释放 SP 消耗的能量
        if (!s_authentic_mode || hit_index == 0) {
            atker->mana -= (float)sp_idx;
            if (atker->mana < 0.0f) atker->mana = 0.0f;
        }
    }

    // 受击方防守加气结算 (对齐 hook_198 官方原版基准: 基础比进攻方多 20%，即 1.2 倍速)
    float def_gain = 0.06f;
    if (sp_idx > 0) {
        float sp_total_def = (sp_idx == 1) ? 0.20f : (sp_idx == 2 ? 0.40f : 0.50f);
        if (s_authentic_mode && atker->roster) {
            const SimRosterEntry* r = atker->roster;
            float sp_split = 1.0f;
            if (sp_idx == 1 && r->sp1_hits > 0 && hit_index >= 0 && hit_index < r->sp1_hits && r->sp1_splits[hit_index] > 0.0f) {
                sp_split = r->sp1_splits[hit_index];
            } else if (sp_idx == 2 && r->sp2_hits > 0 && hit_index >= 0 && hit_index < r->sp2_hits && r->sp2_splits[hit_index] > 0.0f) {
                sp_split = r->sp2_splits[hit_index];
            } else if (sp_idx == 3 && r->sp3_hits > 0 && hit_index >= 0 && hit_index < r->sp3_hits && r->sp3_splits[hit_index] > 0.0f) {
                sp_split = r->sp3_splits[hit_index];
            }
            def_gain = sp_total_def * sp_split;
        } else {
            def_gain = sp_total_def;
        }
    } else {
        if (action_type == 1) def_gain = 0.06f;        // 轻击受击 18点 = 0.06格 (15 * 1.2)
        else if (action_type == 2) def_gain = 0.12f;   // 中击受击 36点 = 0.12格 (30 * 1.2)
        else if (action_type == 4) def_gain = 0.24f;   // 重击受击 72点 = 0.24格 (60 * 1.2)
        else if (action_type == 8) def_gain = 0.06f;   // 远程受击 18点 = 0.06格 (15 * 1.2)
    }
    // 受击方若被格挡不扣减回气
    if (skill_has_buff(target_idx, "power_lock") || skill_has_buff(target_idx, "power_steal")) {
        def_gain = 0.0f;
    }
    if (skill_has_buff(target_idx, "power_gain") || skill_has_buff(target_idx, "buff_power")) {
        def_gain *= 1.5f;
    }
    float rate_def = skill_dispatch_power_gain_rate_mod(target_idx) * sim_accumulate_power_rate_mod(target_idx);
    if (rate_def >= 0.0f) {
        def_gain *= rate_def;
    }
    victim->mana += def_gain;
    if (victim->mana > 3.0f) victim->mana = 3.0f;

    // 推送战斗浮字
    bool effective_crit = hit_ctx.is_crit;
    push_floater(target_idx, effective_crit ? 1 : 0, final_dmg, effective_crit ? "暴击" : (is_blocked ? "格挡" : "命中"));

    skill_log("SIM_ATTACK: P%d [act=%d sp=%d heavy=%d last=%d] -> P%d: dmg=%.1f (crit=%d, crit_rate=%.1f%%, blk=%d, hp_left=%.0f)",
              attacker_idx, action_type, sp_idx, is_heavy, is_last_hit,
              target_idx, final_dmg, effective_crit, crit_rate_pct, is_blocked, victim->hp);

    if ((is_heavy || sp_idx == 3) && is_last_hit && !is_blocked) {
        uint64_t kd_end = g_sim_clock_ms + 1400;
        if (kd_end > victim->knockdown_end_ms) {
            victim->knockdown_end_ms = kd_end;
        }
        victim->is_blocking = 0;
    }

    if (is_last_hit) {
        atker->current_action = 0;
        atker->is_heavy = 0;
        atker->in_special = 0;
    }

    return (int)final_dmg;
}

SIM_API int sim_exec_special(int attacker_idx, int sp_tier) {
    if (attacker_idx < 0 || attacker_idx >= 2 || sp_tier < 1 || sp_tier > 3) return 0;
    SimCombatant* atker = &g_players[attacker_idx];
    if (atker->hp <= 0.0f) return 0;
    const SimRosterEntry* r = atker->roster ? atker->roster : find_sim_roster(atker->bot_id);
    atker->roster = r;

    int action_type = (sp_tier == 1) ? 16 : (sp_tier == 2) ? 32 : 64;
    int hits = (sp_tier == 3) ? 1 : 2;
    int dur_ms = (sp_tier == 1) ? 1800 : (sp_tier == 2) ? 2400 : 4500;
    if (r) {
        if (sp_tier == 1 && r->sp1_hits > 0) {
            hits = r->sp1_hits;
            dur_ms = (r->sp1_dur_ms > 0) ? r->sp1_dur_ms : 1800;
        } else if (sp_tier == 2 && r->sp2_hits > 0) {
            hits = r->sp2_hits;
            dur_ms = (r->sp2_dur_ms > 0) ? r->sp2_dur_ms : 2400;
        } else if (sp_tier == 3 && r->sp3_hits > 0) {
            hits = r->sp3_hits;
            dur_ms = (r->sp3_dur_ms > 0) ? r->sp3_dur_ms : 4500;
        }
    }
    if (hits > 8) hits = 8;

    sim_attack_start(attacker_idx, action_type);
    skill_dispatch_special_state(attacker_idx, sp_tier, 1);
    if (g_sim_clock_ms + (uint64_t)dur_ms > atker->action_busy_end_ms) {
        atker->action_busy_end_ms = g_sim_clock_ms + (uint64_t)dur_ms;
    }

    int total_dmg = 0;
    for (int h = 0; h < hits; h++) {
        int is_last = (h == hits - 1) ? 1 : 0;
        total_dmg += sim_attack(attacker_idx, action_type, h, is_last, -1);
    }

    skill_dispatch_special_state(attacker_idx, sp_tier, 0);
    return total_dmg;
}

SIM_API void sim_fire_attack_ended(int attacker_idx, int attack_level, int hit_index, uint32_t flags, float damage) {
    if (attacker_idx < 0 || attacker_idx >= 2) return;
    int target_idx = 1 - attacker_idx;
    SkillAttackEndContext ctx;
    memset(&ctx, 0, sizeof(ctx));
    ctx.attacker_player_index = attacker_idx;
    ctx.target_player_index   = target_idx;
    ctx.attacker_bot_id       = g_players[attacker_idx].bot_id;
    ctx.target_bot_id         = g_players[target_idx].bot_id;
    ctx.event_id              = 1;
    ctx.attack_level          = attack_level;
    ctx.hit_index             = hit_index;
    ctx.attack_count          = 1;
    ctx.flags                 = flags;
    ctx.damage                = damage;
    skill_dispatch_attack_ended(&ctx);
}

SIM_API void sim_fire_special_state(int player_idx, int sp_level, int entered) {
    if (player_idx < 0 || player_idx >= 2) return;
    skill_dispatch_special_state(player_idx, sp_level, entered);
}

// ---------------------------------------------------------------------------
// 状态导出为 JSON
// ---------------------------------------------------------------------------
SIM_API int sim_get_state_json(char* out_buf, int max_len) {
    if (!out_buf || max_len <= 0) return 0;

    int offset = 0;
    offset += snprintf(out_buf + offset, max_len - offset,
                       "{\"clock_ms\":%llu,\"announcement\":\"%s\",\"p0\":{\"bot_id\":\"%s\",\"hp\":%.1f,\"max_hp\":%.1f,\"mana\":%.2f,\"is_blocking\":%d,\"buffs\":[",
                       (unsigned long long)g_sim_clock_ms, g_last_announcement,
                       g_players[0].bot_id, g_players[0].hp, g_players[0].max_hp, g_players[0].mana, g_players[0].is_blocking);

    for (int i = 0; i < g_players[0].buff_count && offset < max_len - 128; i++) {
        SimBuff* b = &g_players[0].buffs[i];
        offset += snprintf(out_buf + offset, max_len - offset,
                           "%s{\"id\":\"%s\",\"rem_ms\":%lld,\"stacks\":%d}",
                           (i > 0 ? "," : ""), b->mod_id, (long long)b->remaining_ms, b->stacks);
    }

    offset += snprintf(out_buf + offset, max_len - offset,
                       "]},\"p1\":{\"bot_id\":\"%s\",\"hp\":%.1f,\"max_hp\":%.1f,\"mana\":%.2f,\"is_blocking\":%d,\"buffs\":[",
                       g_players[1].bot_id, g_players[1].hp, g_players[1].max_hp, g_players[1].mana, g_players[1].is_blocking);

    for (int i = 0; i < g_players[1].buff_count && offset < max_len - 128; i++) {
        SimBuff* b = &g_players[1].buffs[i];
        offset += snprintf(out_buf + offset, max_len - offset,
                           "%s{\"id\":\"%s\",\"rem_ms\":%lld,\"stacks\":%d}",
                           (i > 0 ? "," : ""), b->mod_id, (long long)b->remaining_ms, b->stacks);
    }

    offset += snprintf(out_buf + offset, max_len - offset, "]}}");
    return offset;
}

SIM_API int sim_pop_logs(char* out_buf, int max_len) {
    if (!out_buf || max_len <= 0) return 0;
    out_buf[0] = '[';
    int offset = 1;

    for (int i = 0; i < g_log_count && offset < max_len - 100; i++) {
        int idx = (g_log_head + i) % MAX_LOG_LINES;
        offset += snprintf(out_buf + offset, max_len - offset,
                           "%s\"%s\"", (i > 0 ? "," : ""), g_logs[idx]);
    }
    offset += snprintf(out_buf + offset, max_len - offset, "]");
    g_log_count = 0; // 清空已读取日志
    return offset;
}

SIM_API int sim_pop_floaters(char* out_buf, int max_len) {
    if (!out_buf || max_len <= 0) return 0;
    out_buf[0] = '[';
    int offset = 1;

    for (int i = 0; i < g_floater_count && offset < max_len - 100; i++) {
        SimFloater* f = &g_floaters[i];
        offset += snprintf(out_buf + offset, max_len - offset,
                           "%s{\"pidx\":%d,\"type\":%d,\"val\":%.1f,\"text\":\"%s\"}",
                           (i > 0 ? "," : ""), f->player_index, f->type, f->value, f->text);
    }
    offset += snprintf(out_buf + offset, max_len - offset, "]");
    g_floater_count = 0; // 清空浮字
    return offset;
}

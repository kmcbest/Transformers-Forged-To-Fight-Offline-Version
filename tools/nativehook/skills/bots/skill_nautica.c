#include "../skill_types.h"
#include "../skill_env.h"
#include <string.h>

// ===========================================================================
// 小淘气 (Nautica) 双模式重击切换技能模块
// Bot ID: nautica_gs
// ===========================================================================
// 1. 开局默认进入【炮击模式】，显示白色 E902 图标。
//    在此模式下重击为潜艇背部冰蓝炮击 (move_heavy_nautica_shoot)。
// 2. 按住防御满 1.0 秒 (1000ms)，切换至【冲撞模式】。
//    图标切换为白色 E184 图标。
//    在此模式下重击为潜艇近战冲撞 (move_heavy_chromia_donut)。
// 3. 再次按住防御 1.0 秒可无缝切换回【炮击模式】。
// ===========================================================================

static int      s_nautica_active[2]        = {0, 0};
static int      s_nautica_mode[2]          = {0, 0}; // 0 = CANNON (E902), 1 = RAM (E184)
static uint64_t s_nautica_block_start[2]   = {0, 0};
static int      s_nautica_switched_blk[2]  = {0, 0};

int skill_nautica_get_mode(int player_index) {
    if (player_index >= 0 && player_index < 2) {
        return s_nautica_mode[player_index];
    }
    return 0;
}

static void nautica_on_fight_reset(int player_index) {
    if (player_index < 0 || player_index >= 2) return;
    const char* bot_id = skill_get_bot_id(player_index);
    if (bot_id && strstr(bot_id, "nautica") != NULL) {
        s_nautica_active[player_index] = 1;
        s_nautica_mode[player_index] = 0; // 开局默认炮击模式
        s_nautica_block_start[player_index] = 0;
        s_nautica_switched_blk[player_index] = 0;

        skill_consume_buff(player_index, "nautica_ram_mode", 99);
        skill_consume_buff(player_index, "nautica_cannon_mode", 99);
        skill_apply_buff_dur(player_index, "nautica_cannon_mode", -1.0f);

        skill_overlay("[%s] 登场！默认【炮击模式】(E902)",
                      player_index == 0 ? "小淘气" : "敌方小淘气");
        skill_log("NAUTICA: P%d initialized in CANNON MODE (E902)", player_index);
    } else {
        s_nautica_active[player_index] = 0;
        s_nautica_mode[player_index] = 0;
        s_nautica_block_start[player_index] = 0;
        s_nautica_switched_blk[player_index] = 0;
    }
}

static void nautica_on_block_state(int player_index, int entered) {
    if (player_index < 0 || player_index >= 2) return;
    if (!s_nautica_active[player_index]) return;

    if (entered) {
        s_nautica_block_start[player_index] = skill_now_ms();
        s_nautica_switched_blk[player_index] = 0;
        skill_log("NAUTICA: P%d started holding block at %lu ms",
                  player_index, (unsigned long)s_nautica_block_start[player_index]);
    } else {
        s_nautica_block_start[player_index] = 0;
        s_nautica_switched_blk[player_index] = 0;
    }
}

static void nautica_on_hitreact_enter(int player_index) {
    if (player_index >= 0 && player_index < 2) {
        s_nautica_block_start[player_index] = 0;
        s_nautica_switched_blk[player_index] = 0;
    }
}

static void nautica_on_simulation_tick(uint64_t now_ms) {
    for (int p = 0; p < 2; p++) {
        if (!s_nautica_active[p]) continue;

        if (s_nautica_block_start[p] > 0 && !s_nautica_switched_blk[p]) {
            if (now_ms - s_nautica_block_start[p] >= 1000) {
                s_nautica_switched_blk[p] = 1;

                if (s_nautica_mode[p] == 0) {
                    // 炮击模式 -> 冲撞模式
                    s_nautica_mode[p] = 1;
                    skill_consume_buff(p, "nautica_cannon_mode", 99);
                    skill_apply_buff_dur(p, "nautica_ram_mode", -1.0f);
                    skill_overlay("[%s] 切换至【冲撞模式】(E184)！",
                                  p == 0 ? "小淘气" : "敌方小淘气");
                    skill_log("NAUTICA: P%d switched to RAM MODE (E184)", p);
                } else {
                    // 冲撞模式 -> 炮击模式
                    s_nautica_mode[p] = 0;
                    skill_consume_buff(p, "nautica_ram_mode", 99);
                    skill_apply_buff_dur(p, "nautica_cannon_mode", -1.0f);
                    skill_overlay("[%s] 切换至【炮击模式】(E902)！",
                                  p == 0 ? "小淘气" : "敌方小淘气");
                    skill_log("NAUTICA: P%d switched to CANNON MODE (E902)", p);
                }
            }
        }
    }
}

BotSkillModule g_module_nautica = {
    .bot_prefix = "nautica",
    .on_hit_connected = NULL,
    .on_buff_gated = NULL,
    .on_buff_applied = NULL,
    .on_evade_check = NULL,
    .on_test_roll = NULL,
    .on_power_gain_rate = NULL,
    .on_reflect_proj = NULL,
    .on_projectile_speed = NULL,
    .on_fight_reset = nautica_on_fight_reset,
    .on_simulation_tick = nautica_on_simulation_tick,
    .on_block_state = nautica_on_block_state,
    .on_dodge_enter = NULL,
    .on_opponent_block_state = NULL,
    .on_opponent_dodge_enter = NULL,
    .on_hitreact_enter = nautica_on_hitreact_enter,
    .on_attack_start = NULL
};

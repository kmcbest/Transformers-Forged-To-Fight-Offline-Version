#include "../skill_types.h"
#include "../skill_env.h"
#include <string.h>

// ===========================================================================
// 巨蝎勇士 (Scorponok BW) 技能模块
// Bot ID: scorponok_bw_kabam
// ===========================================================================
// 1. [被动] 毒液充能: 充满一格能量时获得 1 层 (无倒计时，+20% ATK/层)
// 2. [觉醒] 再生毒素: 受到非特殊攻击时修复 65% 所造成伤害 (无图标，跳绿字)
// 3. [SP1/SP3] 目眩: 技能命中时施加目眩 (SP1 9.5s / SP3 26s)
// 4. [重击/SP2] 毒液逆火: 重击/SP2最后一击命中将所有毒液充能转化为对应层数逆火 (12s)
//    - 对手释放SP: 每层造成巨蝎 153% ATK 瞬间震击并消耗全部逆火
//    - >=3层逆火在对方用SP前自然倒计时结束: 施加 500% ATK 4秒震击 DOT
// ===========================================================================

static int      s_prev_mana_bars[2]    = {0, 0};
static int      s_bars_inited[2]       = {0, 0};
static int      s_sp_daze_done[2]      = {0, 0};
static int      s_bf_pending_expire[2] = {0, 0};
static int      s_bf_peak_stacks[2]    = {0, 0};
static uint64_t s_bf_expire_ms[2]      = {0, 0};

static int scorponok_is_self(const char* bid) {
    return (bid && strstr(bid, "scorponok") != NULL);
}

static void scorponok_convert_charges_to_backfire(int scorp_p, int opp, int is_sp2) {
    int charges = skill_count_buffs(scorp_p, "scorponok_venom_charge");
    if (charges <= 0) return;

    skill_consume_buff(scorp_p, "scorponok_venom_charge", charges);
    const char* mod_id = is_sp2 ? "scorponok_venom_backfire_sp2" : "scorponok_venom_backfire_passive";
    for (int i = 0; i < charges; i++) {
        skill_apply_buff_dur(opp, mod_id, 12.0f);
    }

    uint64_t now_ms = skill_now_ms();
    int total_bf = skill_count_buffs(opp, "scorponok_venom_backfire");
    if (total_bf < charges) total_bf = charges;

    s_bf_pending_expire[opp] = 1;
    s_bf_expire_ms[opp] = now_ms + 12000;
    if (total_bf > s_bf_peak_stacks[opp]) {
        s_bf_peak_stacks[opp] = total_bf;
    }

    skill_overlay("[%s] 转化 %d 层毒液充能 -> P%d %d 层逆火 (12s)",
                  scorp_p == 0 ? "我方" : "敌方", charges, opp, total_bf);
    skill_log("SCORPONOK: P%d %s converted %d venom charge(s) -> %d backfire stack(s) on P%d (12.0s)",
              scorp_p, is_sp2 ? "SP2" : "Heavy", charges, total_bf, opp);
}

static void scorponok_on_simulation_tick(uint64_t now_ms) {
    for (int p = 0; p < 2; p++) {
        if (!scorponok_is_self(skill_get_bot_id(p))) continue;

        // 1. 满格能量获取毒液充能 (首帧对齐初始能量条，防止切场预载 3.0 误触虚高充能)
        float cur_mana = skill_get_mana(p);
        int cur_bars = (cur_mana >= -0.005f) ? (int)(cur_mana + 0.005f) : 0;
        if (cur_bars < 0) cur_bars = 0;
        if (cur_bars > 3) cur_bars = 3;
        if (!s_bars_inited[p]) {
            s_prev_mana_bars[p] = cur_bars;
            s_bars_inited[p] = 1;
        } else if (cur_bars > s_prev_mana_bars[p]) {
            int gained = cur_bars - s_prev_mana_bars[p];
            for (int i = 0; i < gained; i++) {
                skill_apply_buff_dur(p, "scorponok_venom_charge", -1.0f);
            }
            skill_overlay("[%s] 充满能量 -> 毒液充能 +%d (当前 %d 层)",
                          p == 0 ? "我方" : "敌方", gained, skill_count_buffs(p, "scorponok_venom_charge"));
            skill_log("SCORPONOK: P%d filled bar(s) (%d -> %d) -> +%d venom charge",
                      p, s_prev_mana_bars[p], cur_bars, gained);
        }
        s_prev_mana_bars[p] = cur_bars;

        // 2. 检测逆火自然到期 (>=3层施加500% 4秒震击)
        int opp = 1 - p;
        if (s_bf_pending_expire[opp]) {
            int live_stacks = skill_count_buffs(opp, "scorponok_venom_backfire");
            if (live_stacks > s_bf_peak_stacks[opp]) {
                s_bf_peak_stacks[opp] = live_stacks;
            }
            if ((now_ms >= s_bf_expire_ms[opp] + 150) || (live_stacks == 0 && now_ms + 300 >= s_bf_expire_ms[opp])) {
                int peak = s_bf_peak_stacks[opp];
                s_bf_pending_expire[opp] = 0;
                s_bf_expire_ms[opp] = 0;
                s_bf_peak_stacks[opp] = 0;
                if (peak >= 3) {
                    skill_apply_buff_dur(opp, "scorponok_backfire_expire_shock", 4.0f);
                    skill_overlay("逆火 %d 层到期 -> 触发 500%% 震击 (4s)!", peak);
                    skill_log("SCORPONOK: P%d expired %d backfire stacks -> scorponok_backfire_expire_shock (4.0s)", opp, peak);
                }
            }
        }
    }
}

static void scorponok_on_hit_connected(SkillHitContext* ctx) {
    if (!ctx) return;

    // 1. [觉醒] 再生毒素: 巨蝎作为受击方，受到非特殊攻击时修复 65% 所造成伤害
    if (scorponok_is_self(ctx->target_bot_id) && ctx->special_index == 0 && ctx->modified_damage > 0.0f) {
        float heal_amt = ctx->modified_damage * 0.65f;
        skill_heal(ctx->target_player_index, heal_amt);
        skill_log("SCORPONOK: Regenerative Toxin P%d healed %.1f (65%% of %.1f dmg)",
                  ctx->target_player_index, heal_amt, ctx->modified_damage);
    }

    // 2. 巨蝎作为攻击方: SP1/SP3 命中目眩 + 重击/SP2末击转化毒液充能
    if (scorponok_is_self(ctx->attacker_bot_id) && !ctx->is_blocked) {
        int ap = ctx->attacker_player_index;
        int tp = ctx->target_player_index;

        if (ctx->special_index == 1 && !s_sp_daze_done[ap]) {
            s_sp_daze_done[ap] = 1;
            skill_apply_buff_dur(tp, "scorponok_sp1_daze", 9.5f);
            skill_log("SCORPONOK: P%d SP1 hit -> applied scorponok_sp1_daze (9.5s) to P%d", ap, tp);
        } else if (ctx->special_index == 3 && !s_sp_daze_done[ap]) {
            s_sp_daze_done[ap] = 1;
            skill_apply_buff_dur(tp, "scorponok_sp3_daze", 26.0f);
            skill_log("SCORPONOK: P%d SP3 hit -> applied scorponok_sp3_daze (26.0s) to P%d", ap, tp);
        }

        if (ctx->special_index == 0 && ctx->is_heavy) {
            scorponok_convert_charges_to_backfire(ap, tp, 0);
        } else if (ctx->special_index == 2 && ctx->is_last_hit) {
            scorponok_convert_charges_to_backfire(ap, tp, 1);
        }
    }
}

static void scorponok_on_special_state(int player_index, int sp_level, int entered) {
    if (player_index < 0 || player_index >= 2) return;
    if (!scorponok_is_self(skill_get_bot_id(player_index))) return;

    if (entered) {
        s_sp_daze_done[player_index] = 0;
    } else if (sp_level == 3 && !s_sp_daze_done[player_index]) {
        // SP3 兜底保证命中后必然挂上 26s 目眩
        int opp = 1 - player_index;
        s_sp_daze_done[player_index] = 1;
        skill_apply_buff_dur(opp, "scorponok_sp3_daze", 26.0f);
        skill_log("SCORPONOK: P%d SP3 end fallback -> applied scorponok_sp3_daze (26.0s) to P%d", player_index, opp);
    }
}

static void scorponok_on_opponent_special_state(int opponent_index, int sp_level, int entered) {
    if (opponent_index < 0 || opponent_index >= 2 || !entered || sp_level <= 0) return;
    int scorp_p = 1 - opponent_index;
    if (!scorponok_is_self(skill_get_bot_id(scorp_p))) return;

    int stacks = skill_count_buffs(opponent_index, "scorponok_venom_backfire");
    if (stacks <= 0) return;

    float atk = skill_get_attack(scorp_p);
    float dmg = atk * 1.53f * (float)stacks;
    skill_deal_damage(opponent_index, dmg);
    skill_consume_buff(opponent_index, "scorponok_venom_backfire", 99);

    s_bf_pending_expire[opponent_index] = 0;
    s_bf_expire_ms[opponent_index] = 0;
    s_bf_peak_stacks[opponent_index] = 0;

    skill_overlay("逆火触发 (%d层) -> 瞬间震击 %.0f 伤害!", stacks, dmg);
    skill_log("SCORPONOK: Opponent P%d used SP%d -> Backfire %d stacks dealt %.1f instant shock (atk=%.1f) and consumed",
              opponent_index, sp_level, stacks, dmg, atk);
}

static void scorponok_on_fight_reset(int player_index) {
    if (player_index >= 0 && player_index < 2) {
        s_prev_mana_bars[player_index]    = 0;
        s_bars_inited[player_index]       = 0;
        s_sp_daze_done[player_index]      = 0;
        s_bf_pending_expire[player_index] = 0;
        s_bf_peak_stacks[player_index]    = 0;
        s_bf_expire_ms[player_index]      = 0;
    }
}

BotSkillModule g_module_scorponok = {
    .bot_prefix                = "scorponok",
    .display_name_zh           = "巨蝎勇士",
    .on_simulation_tick        = scorponok_on_simulation_tick,
    .on_hit_connected          = scorponok_on_hit_connected,
    .on_special_state          = scorponok_on_special_state,
    .on_opponent_special_state = scorponok_on_opponent_special_state,
    .on_fight_reset            = scorponok_on_fight_reset,
};

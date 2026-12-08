#pragma once
#include <stdint.h>
#include <stddef.h>

// 距离与汽车大师专属前冲霸体控制
float skill_get_opponent_distance(int player_index);
int skill_is_in_melee_range(int player_index);
int skill_is_in_combo(int player_index);
void skill_set_motormaster_dash_unstoppable(int player_index, uint64_t duration_ms);
void skill_clear_motormaster_dash_unstoppable(int player_index);
int skill_is_motormaster_dashing_unstoppable(int player_index);
void skill_play_bot_move(int player_index, const char* move_name);
void skill_stop_bot_move(int player_index, const char* move_name);

#ifdef __cplusplus
extern "C" {
#endif

// 日志与 HUD Overlay 提示
void skill_log(const char* fmt, ...);
void skill_overlay(const char* fmt, ...);
void skill_hud_banner(const char* text);

// 时间与随机数
uint64_t skill_now_ms(void);
float skill_random_float(void); // 0.0f .. 1.0f

// 角色与队伍判定
int skill_is_p0_bc(void* bc);
int skill_is_p0_attr(void* attr);
int skill_obj_ok(void* ptr);
const char* skill_get_bot_id(int player_index);
int skill_get_bot_class(int player_index);
const char* skill_get_bot_faction(int player_index);

// 全局战斗状态访问器 (读/写)
int skill_get_p1_buffs_nullified(void);
void skill_set_p1_buffs_nullified(int val);

// 远程加成与能量流失状态设置
void skill_set_ranged_boost(int player_index, uint64_t duration_ms, float dmg_bonus, float spd_bonus);
void skill_set_power_leak(int player_index, uint64_t duration_ms, float step);
void skill_set_power_lock(int target_player_index, uint64_t duration_ms);
void skill_set_special_lock(int target_player_index, uint64_t duration_ms);

// 不可阻挡霸体状态设置与查询
void skill_set_unstoppable(int player_index, uint64_t duration_ms);
int skill_is_unstoppable(int player_index);

// 生命值与能量操作
float skill_get_hp_ratio(int player_index);
float skill_get_hp(int player_index);
float skill_get_max_hp(int player_index);
float skill_get_attack(int player_index);
void skill_heal(int player_index, float amount);
void skill_deal_damage(int target_player_index, float damage);
void skill_add_mana(int player_index, float norm_mana);
void skill_set_mana(int player_index, float norm_mana);
void skill_set_hp_ratio(int player_index, float ratio);
float skill_get_mana(int player_index);
int skill_is_special_attacking(int player_index);

// 格挡与控制
uint64_t skill_get_block_enter_ms(int player_index);
void skill_stun_player(int target_player_index, float duration_s);
void skill_interrupt_special(int target_player_index, float stun_duration_s);

// Buff / Debuff 活性与层数查询
int skill_has_buff(int player_index, const char* buff_id_substr);
int skill_count_buffs(int player_index, const char* buff_id_substr);
int skill_is_burning(int player_index);
float skill_get_total_crit_chance(int player_index);

// Buff 与修饰器主动施加与消耗
void skill_apply_buff(int player_index, const char* mod_id);
void skill_apply_buff_dur(int player_index, const char* mod_id, float override_dur);
void skill_consume_buff(int player_index, const char* mod_id, int count);
int skill_fuse_target_debuffs(int target_player_index);
int skill_refresh_target_debuffs(int target_player_index);
int skill_accelerate_dots(int player_index, float accel_pct);
int skill_modify_active_dots(int player_index, float dmg_mult, float rem_dur_mult);
int skill_clone_buff_from_opponent(int dst_player_index, int src_player_index, const char* mod_id);
float skill_get_buff_duration(int player_index, const char* buff_id_substr);
float skill_get_cloned_melee_damage_bonus(int player_index);
int skill_dispel_random_buff_by_category(int target_player_index, int dispel_melee, int dispel_armor, char* out_removed_id, int out_len);
int skill_dispel_random_buff_by_mask(int target_player_index, int mask, char* out_removed_id, int out_len);
int skill_dispel_all_armor_buffs(int target_player_index);
int skill_copy_self_debuffs_to_opponent(int src_player_index, int dst_player_index);
int skill_has_fused_debuff(int target_player_index);
int skill_steal_random_buff(int dst_player_index, int src_player_index, float duration_s, char* out_stolen_id, int out_len);

// 警车近战增益层数与充能状态查询/打断
int skill_get_prowl_melee_stacks(int player_index);
int skill_prowl_is_charging(int player_index);
void skill_prowl_finish_charge(int player_index, const char* reason);

// 重击状态实时查询 (包括蓄力与飞行/动作全程)
int skill_is_heavy_attacking(int player_index);
int skill_is_hitreacting(int player_index);
int skill_is_current_hit_last(void);
int skill_get_current_hit_index(void);

// 特殊技状态实时查询 (0=未放, 1=正在释放 S1/S2/S3)
int skill_is_special_attacking(int player_index);

// 普攻/近战/前冲实时动作状态查询
int skill_is_attacking(int player_index);
int skill_is_melee_attacking(int player_index);
int skill_is_dashing(int player_index);
int skill_is_dash_attacking(int player_index);
int skill_get_current_action(int player_index);
int skill_get_combo_light_index(int player_index);
int skill_get_combo_medium_index(int player_index);
uint64_t skill_get_last_dash_ms(int player_index);
uint64_t skill_get_last_melee_ms(int player_index);
uint64_t skill_get_last_backdash_ms(int player_index);
uint64_t skill_get_last_sidestep_ms(int player_index);
uint64_t skill_get_last_shot_ms(int player_index);
int skill_bot_has_ranged_heavy(const char* bot_id);
int skill_bot_is_physical_ranged(const char* bot_id);

// 全局时间流速与倒地受击状态控制 (如慢动作复活演出)
void skill_set_time_scale(float scale);
void skill_trigger_knockdown_hit_react(int player_index);

#ifdef __cplusplus
}
#endif

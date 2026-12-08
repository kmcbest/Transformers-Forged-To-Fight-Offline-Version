/* off_t must be 64-bit on 32-bit ARM: bionic's LP32 struct stat already carries a
   64-bit st_size, so without this the APK offsets below truncate silently.  This
   also redirects pread/mmap to pread64/mmap64.  No effect on 64-bit builds. */
#define _FILE_OFFSET_BITS 64

#define _POSIX_C_SOURCE 200809L
#include "inapk_server.h"
#include "inapk_pvp.h"
#include "bot_info.h"
#include "autotest.h"

#include <arpa/inet.h>
#include <ctype.h>
#include <errno.h>
#include <fcntl.h>
#include <netinet/in.h>
#include <pthread.h>
#include <stdarg.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <strings.h>
#include <sys/mman.h>
#include <sys/socket.h>
#include <sys/stat.h>
#include <sys/time.h>
#include <sys/types.h>
#include <sys/system_properties.h>
#include <time.h>
#include <unistd.h>

#define HDR 64u
#define REC 16u
#define MAX_HEAD 32768u
#define MAX_BODY (1024u * 1024u)
#define MAX_CONN 64

__attribute__((used)) const char g_payload_asset_tag[] = "assets/tftf_offline_payload.bin";

typedef struct { uint32_t ko, kl, bo, bl; } Rec;
typedef struct { const unsigned char *p; size_t n; uint32_t count, eo, pc, po, dfo, dfl, port; } Blob;
typedef struct {
    char qid[64];
    int x, y;
    char e_bid[6][64];
} Position;
typedef struct { unsigned char *p; size_t n, cap; } Out;
/* Team is defined in inapk_server.h */
typedef struct { const char *token; const unsigned char *p; size_t n; } TemplateArg;

static const char * const g_enemy_pool[] = {
    "acidstorm_gs_leader2015", "arcee_gs_deluxe2014", "barricade_cin_dotm", "bitstream_gs_leader2015",
    "blitzwing_gs",
    "blaster_gs_leader2016", "bludgeon_gs_rd20", "bonecrusher_cin_rotf", "breakdown_gs", "bugbite_gs_kabam",
    "bumblebee_cin_dotm", "bumblebee_gs_kabam", "cheetor_bw_transmetal", "chromia_gs_kabam",
    "cliffjumper_gs_kabam", "cyclonus_gs_uw06", "deadend_gs_deluxe2015", "dinobot_bw_kabam",
    "dirge_gs_deluxe2008", "dragstrip_gs_deluxe2016", "drift_cin_aoe", "elita_one_gs",
    "fte_optimus_gs_t3", "fte_stars_gs_t3", "galvatron_gs_voyager2016", "grimlock_gs_mp08",
    "grindor_cin_rotf", "hotlink_gs_leader2015", "hotrod_cin_tlk", "hound_cin_tlk",
    "ionstorm_gs_leader2015", "ironhide_cin_rotf", "ironhide_gs_kabam", "jazz_gs_twm05",
    "jetfire_gs_leader2014", "kickback_gs_kabam", "lifeline_gs_deluxe2014", "megatron_cin_rotf",
    "megatron_gs_leader2015", "megatronus_gs_kabam", "mirage_gs_deluxe2016", "mixmaster_cin_rotf",
    "motormaster_gs_voyager2015", "necrotronus_gs_kabam", "nemesisprime_gs_voyager2015", "novastorm_gs_leader2015",
    "onslaught_gs", "optimusprimal_bw_mp32", "optimusprime_cin_tf", "optimusprime_sg_voyager2015", "prowl_gs_deluxe2016",
    "ramjet_gs_deluxe2008", "ratchet_gs_kabam", "rhinox_gs_voyager2014", "rodimusprime_gs_mp09",
    "scorponok_bw_kabam", "sharkticon_gs_brawler", "sharkticon_gs_demolition", "sharkticon_gs_kabam",
    "sharkticon_gs_scout", "sharkticon_gs_tactician", "sharkticon_gs_tech", "sharkticon_gs_warrior",
    "shockwave_gs", "sideswipe_gs", "skywarp_gs_leader2015", "slipstream_gs",
    "soundblaster_gs_mp13b", "soundwave_gs", "starsaber_gs_leader2014", "starscream_ghost_gs",
    "strongarm_gs", "sunstorm_gs_leader2015", "sunstreaker_gs_deluxe2008", "tantrum_gs_kabam", "thrust_gs_deluxe2008",
    "thundercracker_gs_leader2015", "ultramagnus_gs_leader", "ultramagnus_sg_leader", "vortex_gs", "waspinator_gs_deluxe",
    "wheeljack_gs_mp20", "wildrider_gs_deluxe2016", "windblade_gs"
};
#define ENEMY_POOL_SIZE (sizeof(g_enemy_pool) / sizeof(g_enemy_pool[0]))

static const char * const g_arena_pool[] = {
    "chicago", "hongkong", "karnak", "mine", "rust"
};
#define ARENA_POOL_SIZE (sizeof(g_arena_pool) / sizeof(g_arena_pool[0]))

int g_selected_raid_opponent = 1;

static unsigned int g_rand_seed = 123456789;
static unsigned int q_rand(void) {
    if (g_rand_seed == 123456789) {
        g_rand_seed ^= (unsigned int)time(NULL) ^ (unsigned int)getpid();
    }
    g_rand_seed = g_rand_seed * 1103515245 + 12345;
    return (g_rand_seed >> 16) & 0x7fff;
}

static Blob g_blob;
static tftf_log_fn g_log;
static pthread_mutex_t g_start_lock = PTHREAD_MUTEX_INITIALIZER;
static pthread_mutex_t g_pos_lock = PTHREAD_RECURSIVE_MUTEX_INITIALIZER_NP;
static pthread_mutex_t g_conn_lock = PTHREAD_MUTEX_INITIALIZER;
static Position g_pos[16];
static char g_saved_team[5][64];
static int g_saved_team_count;
static int g_connections;
static int g_started;
int g_current_is_10x_challenge = 0;
static char g_active_quest_id[64] = "";
static volatile int g_matrix_war_active = 0;
static volatile int g_matrix_war_empty_team = 1;
static volatile int g_matrix_war_team_set = 0;
static char g_matrix_war_hero_bid[64] = "rodimusprime_gs_mp09";

int tftf_matrix_war_should_empty_team(void) {
    if (!tftf_is_matrix_war_active()) return 0;
    return !g_matrix_war_team_set;
}

void tftf_matrix_war_set_empty_team(int empty) {
    g_matrix_war_empty_team = empty;
}

static volatile int g_picnic_quest_active = 0;

static void logmsg(const char *fmt, ...);
static int resolve_team(Team *team);

extern char g_p0_bot_id[80];
extern volatile float g_p0_max_hp;
extern volatile float g_p1_max_hp;
extern volatile float g_p0_last_hp;
extern volatile float g_p1_last_hp;
extern void native_reset_quest_music(void);
extern void native_on_quest_complete_music(void);

typedef struct {
    char qid[64];
    int is_leisure;
    int pending_battle_active;
    int pending_battle_x, pending_battle_y;
    int is_final_boss;
    float hero_hp[5];
    char hero_bid[5][64];
    float pending_enemy_hp_ratio;
} QuestRunState;

static QuestRunState g_quest_state = {
    .is_leisure = 1,
    .is_final_boss = 0,
    .hero_hp = {1.0f, 1.0f, 1.0f, 1.0f, 1.0f},
    .pending_enemy_hp_ratio = 1.0f
};

typedef struct {
    char bid[64];
    int level;
    int rank;
} HeroLevelEntry;

static HeroLevelEntry g_hero_levels[128];
static int g_hero_level_count = 0;

static int get_hero_level(const char *bid, int default_lvl) {
    for (int i = 0; i < g_hero_level_count; i++) {
        if (strcmp(g_hero_levels[i].bid, bid) == 0) {
            return g_hero_levels[i].level;
        }
    }
    return default_lvl;
}

static int set_hero_level(const char *bid, int new_lvl, int rank) {
    for (int i = 0; i < g_hero_level_count; i++) {
        if (strcmp(g_hero_levels[i].bid, bid) == 0) {
            g_hero_levels[i].level = new_lvl;
            return new_lvl;
        }
    }
    if (g_hero_level_count < 128) {
        snprintf(g_hero_levels[g_hero_level_count].bid, sizeof(g_hero_levels[0].bid), "%s", bid);
        g_hero_levels[g_hero_level_count].level = new_lvl;
        g_hero_levels[g_hero_level_count].rank = rank;
        g_hero_level_count++;
    }
    return new_lvl;
}

static inline int is_quest_non_leisure(const char* qid) {
    if (!qid || !qid[0]) return 0;
    return (strcmp(qid, "1.1.3") == 0 ||
            strcmp(qid, "1.1.4") == 0 ||
            strcmp(qid, "1.1.5") == 0 ||
            strcmp(qid, "1.1.6") == 0 ||
            strcmp(qid, "1.1.7") == 0 ||
            strcmp(qid, "raid_base") == 0);
}

int tftf_is_matrix_war_active(void) {
    if (!g_matrix_war_active) return 0;
    if (g_active_quest_id[0] && strcmp(g_active_quest_id, "1.1.5") == 0) return 1;
    if (g_quest_state.qid[0] && strcmp(g_quest_state.qid, "1.1.5") == 0) return 1;
    return 0;
}

void tftf_set_matrix_war_active(int active) {
    g_matrix_war_active = active;
    if (!active) {
        if (strcmp(g_active_quest_id, "1.1.5") == 0) g_active_quest_id[0] = 0;
        g_current_is_10x_challenge = 0;
        if (strcmp(g_quest_state.qid, "1.1.5") == 0) g_quest_state.qid[0] = 0;
        g_matrix_war_empty_team = 0;
        g_matrix_war_team_set = 0;
    }
}

int tftf_is_picnic_quest_active(void) {
    return is_quest_non_leisure(g_quest_state.qid) && g_picnic_quest_active && (strcmp(g_quest_state.qid, "1.1.7") == 0);
}

void tftf_set_picnic_quest_active(int active) {
    g_picnic_quest_active = active && is_quest_non_leisure(g_quest_state.qid) && (strcmp(g_quest_state.qid, "1.1.7") == 0);
}

void tftf_quest_on_combat_ended(const char* hero_bid, int player_won, float p0_remaining_hp_ratio, float p1_remaining_hp_ratio) {
    int idx = -1;
    if (hero_bid && hero_bid[0]) {
        for (int i = 0; i < 5; i++) {
            if (!strcmp(g_quest_state.hero_bid[i], hero_bid)) {
                idx = i;
                break;
            }
        }
    }
    if (idx < 0) {
        Team team;
        if (resolve_team(&team) && hero_bid && hero_bid[0]) {
            for (int i = 0; i < team.count && i < 5; i++) {
                if (!strcmp(team.bid[i], hero_bid)) {
                    idx = i;
                    break;
                }
            }
        }
    }
    if (idx < 0 || idx >= 5) idx = -1;

    pthread_mutex_lock(&g_pos_lock);
    if (g_quest_state.is_leisure) {
        pthread_mutex_unlock(&g_pos_lock);
        return;
    }

    if (player_won) {
        g_quest_state.pending_battle_active = 0;
        g_quest_state.pending_enemy_hp_ratio = 1.0f;
        if (idx >= 0 && idx < 5) {
            if (p0_remaining_hp_ratio <= 0.0f) p0_remaining_hp_ratio = 0.05f;
            if (p0_remaining_hp_ratio > 1.0f) p0_remaining_hp_ratio = 1.0f;
            g_quest_state.hero_hp[idx] = p0_remaining_hp_ratio;
            logmsg("QUEST_COMBAT: Player WON! Cleared battle at (%d,%d), hero[%d] '%s' HP=%.2f",
                   g_quest_state.pending_battle_x, g_quest_state.pending_battle_y, idx,
                   hero_bid ? hero_bid : "unknown", p0_remaining_hp_ratio);
        }
    } else {
        g_quest_state.pending_battle_active = 1;
        if (p1_remaining_hp_ratio <= 0.0f) p1_remaining_hp_ratio = 0.05f;
        if (p1_remaining_hp_ratio > 1.0f) p1_remaining_hp_ratio = 1.0f;
        g_quest_state.pending_enemy_hp_ratio = p1_remaining_hp_ratio;
        if (idx >= 0 && idx < 5) {
            g_quest_state.hero_hp[idx] = 0.0f;
            logmsg("QUEST_COMBAT: Player LOST! Battle remains locked at (%d,%d), hero[%d] '%s' KO (HP=0.0). Enemy remaining HP ratio=%.2f",
                   g_quest_state.pending_battle_x, g_quest_state.pending_battle_y, idx,
                   hero_bid ? hero_bid : "unknown", p1_remaining_hp_ratio);
        }
    }
    pthread_mutex_unlock(&g_pos_lock);
}

int tftf_quest_is_leisure(void) {
    if (is_quest_non_leisure(g_quest_state.qid)) {
        return 0;
    }
    return g_quest_state.is_leisure;
}

const char* tftf_quest_get_current_qid(void) {
    return g_quest_state.qid;
}

float tftf_quest_get_hero_hp_ratio(int pos) {
    if (g_quest_state.is_leisure) return 1.0f;
    if (pos >= 0 && pos < 5) {
        return g_quest_state.hero_hp[pos];
    }
    return 1.0f;
}

float tftf_quest_get_hero_hp_ratio_by_bid(const char* bid) {
    if (g_quest_state.is_leisure) return 1.0f;
    if (!bid || !bid[0]) return 1.0f;
    for (int i = 0; i < 5; i++) {
        if (!strcmp(g_quest_state.hero_bid[i], bid)) {
            return g_quest_state.hero_hp[i];
        }
    }
    Team team;
    if (resolve_team(&team)) {
        for (int i = 0; i < team.count && i < 5; i++) {
            if (!strcmp(team.bid[i], bid)) {
                return g_quest_state.hero_hp[i];
            }
        }
    }
    return 1.0f;
}

float tftf_quest_get_pending_enemy_hp_ratio(void) {
    if (g_quest_state.is_leisure) return 1.0f;
    return g_quest_state.pending_enemy_hp_ratio > 0.0f ? g_quest_state.pending_enemy_hp_ratio : 0.05f;
}

int tftf_quest_has_pending_enemy(void) {
    if (g_quest_state.is_leisure) return 0;
    return g_quest_state.pending_battle_active && (g_quest_state.pending_enemy_hp_ratio < 0.999f);
}

typedef struct {
    char commander_name[64];
    float challenge_hp_multiplier;
    float enemy_mana_gain;
    int enable_custom_bots;
    int arena_randomization;
    int skip_launcher_next_time;
    int target_fps;
    int enable_swipe_specials;
    int freeze_enemy_ai;
    int start_full_power;
    int enable_combat_debug_overlay;
    int ai_difficulty;
    int player_invincible;
    int enable_custom_music;
    int log_level;
    int graphics_render_scale;
    int graphics_msaa;
    int graphics_shadows;
    int graphics_reflections;
    int graphics_effects;
    int graphics_postfx;
    int graphics_filtering;
    int graphics_reflection_resolution;
    int graphics_bloom_resolution;
    int graphics_fx_resolution;
    int graphics_glow;
    int fx_spark_tier;
    int graphics_lighting;
    int graphics_added_lights;
    int enable_graphics_presets;
} UserSettings;

static UserSettings g_user_settings = {
    .commander_name = "Commander",
    .challenge_hp_multiplier = 10.0f,
    .enemy_mana_gain = 0.5f,
    .enable_custom_bots = 1,
    .arena_randomization = 1,
    .skip_launcher_next_time = 0,
    .target_fps = 60,
    .enable_swipe_specials = 1,
    .freeze_enemy_ai = 0,
    .start_full_power = 0,
    .enable_combat_debug_overlay = 0,
    .ai_difficulty = 0,
    .player_invincible = 0,
    .enable_custom_music = 1,
    .log_level = 0,
    .graphics_render_scale = 0,
    .graphics_msaa = 0,
    .graphics_shadows = 0,
    .graphics_reflections = 0,
    .graphics_effects = 0,
    .graphics_postfx = 0,
    .graphics_filtering = 0,
    .graphics_reflection_resolution = 0,
    .graphics_bloom_resolution = 0,
    .graphics_fx_resolution = 0,
    .graphics_glow = 0,
    .fx_spark_tier = 0,
    .graphics_lighting = 0,
    .graphics_added_lights = 0,
    .enable_graphics_presets = 1
};
static int g_settings_loaded = 0;

static void parse_json_int_range(const char *buf, const char *key, int *out, int min_v, int max_v) {
    char *p = strstr(buf, key);
    if (!p) return;
    char *c = strchr(p, ':');
    if (!c) return;
    int v = (int)strtol(c + 1, NULL, 10);
    if (v >= min_v && v <= max_v) *out = v;
}

static void load_user_settings(void) {
    const char *paths[] = {
        "/data/data/com.kabam.bigrobot/files/user_settings.json",
        "/data/user/0/com.kabam.bigrobot/files/user_settings.json",
        "/sdcard/Android/data/com.kabam.bigrobot/files/user_settings.json",
        "/storage/emulated/0/Android/data/com.kabam.bigrobot/files/user_settings.json",
        NULL
    };
    g_settings_loaded = 1;
    for (int i = 0; paths[i]; i++) {
        FILE *f = fopen(paths[i], "rb");
        if (f) {
            char buf[4096];
            size_t n = fread(buf, 1, sizeof(buf)-1, f);
            fclose(f);
            if (n > 0) {
                buf[n] = 0;
                char *cn = strstr(buf, "\"commander_name\"");
                if (cn) {
                    char *c = strchr(cn, ':');
                    if (c) {
                        char *q1 = strchr(c, '"');
                        if (q1) {
                            char *q2 = strchr(q1 + 1, '"');
                            if (q2 && (size_t)(q2 - q1 - 1) < sizeof(g_user_settings.commander_name)) {
                                size_t len = (size_t)(q2 - q1 - 1);
                                memcpy(g_user_settings.commander_name, q1 + 1, len);
                                g_user_settings.commander_name[len] = 0;
                            }
                        }
                    }
                }
                char *hp = strstr(buf, "\"challenge_hp_multiplier\"");
                if (hp) {
                    char *c = strchr(hp, ':');
                    if (c) {
                        float v = (float)strtod(c + 1, NULL);
                        if (v > 0.0f) g_user_settings.challenge_hp_multiplier = v;
                    }
                }
                char *mg = strstr(buf, "\"enemy_mana_gain\"");
                if (mg) {
                    char *c = strchr(mg, ':');
                    if (c) {
                        float v = (float)strtod(c + 1, NULL);
                        if (v > 0.0f) g_user_settings.enemy_mana_gain = v;
                    }
                }
                char *cb = strstr(buf, "\"enable_custom_bots\"");
                if (cb) {
                    char *c = strchr(cb, ':');
                    if (c) {
                        while (*c && (*c == ':' || isspace((unsigned char)*c))) c++;
                        g_user_settings.enable_custom_bots = !strncmp(c, "true", 4);
                    }
                }
                char *ar = strstr(buf, "\"arena_randomization\"");
                if (ar) {
                    char *c = strchr(ar, ':');
                    if (c) {
                        while (*c && (*c == ':' || isspace((unsigned char)*c))) c++;
                        g_user_settings.arena_randomization = !strncmp(c, "true", 4);
                    }
                }
                char *fps = strstr(buf, "\"target_fps\"");
                if (fps) {
                    char *c = strchr(fps, ':');
                    if (c) {
                        int v = (int)strtol(c + 1, NULL, 10);
                        if (v == 30 || v == 60 || v == 120 || v == 144) g_user_settings.target_fps = v;
                    }
                }
                char *ss = strstr(buf, "\"enable_swipe_specials\"");
                if (ss) {
                    char *c = strchr(ss, ':');
                    if (c) {
                        while (*c && (*c == ':' || isspace((unsigned char)*c))) c++;
                        g_user_settings.enable_swipe_specials = !strncmp(c, "true", 4);
                    }
                }
                char *fai = strstr(buf, "\"freeze_enemy_ai\"");
                if (fai) {
                    char *c = strchr(fai, ':');
                    if (c) {
                        while (*c && (*c == ':' || isspace((unsigned char)*c))) c++;
                        g_user_settings.freeze_enemy_ai = !strncmp(c, "true", 4);
                    }
                }
                char *sfp = strstr(buf, "\"start_full_power\"");
                if (sfp) {
                    char *c = strchr(sfp, ':');
                    if (c) {
                        while (*c && (*c == ':' || isspace((unsigned char)*c))) c++;
                        g_user_settings.start_full_power = !strncmp(c, "true", 4);
                    }
                }
                char *cdo = strstr(buf, "\"enable_combat_debug_overlay\"");
                if (cdo) {
                    char *c = strchr(cdo, ':');
                    if (c) {
                        while (*c && (*c == ':' || isspace((unsigned char)*c))) c++;
                        g_user_settings.enable_combat_debug_overlay = !strncmp(c, "true", 4);
                    }
                }
                char *aid = strstr(buf, "\"ai_difficulty\"");
                if (aid) {
                    char *c = strchr(aid, ':');
                    if (c) {
                        int v = (int)strtol(c + 1, NULL, 10);
                        if (v >= 0 && v <= 3) g_user_settings.ai_difficulty = v;
                    }
                }
                char *pinv = strstr(buf, "\"player_invincible\"");
                if (pinv) {
                    char *c = strchr(pinv, ':');
                    if (c) {
                        while (*c && (*c == ':' || isspace((unsigned char)*c))) c++;
                        g_user_settings.player_invincible = !strncmp(c, "true", 4);
                    }
                }
                char *msc = strstr(buf, "\"enable_custom_music\"");
                if (msc) {
                    char *c = strchr(msc, ':');
                    if (c) {
                        while (*c && (*c == ':' || isspace((unsigned char)*c))) c++;
                        g_user_settings.enable_custom_music = !strncmp(c, "true", 4);
                    }
                }
                char *ll = strstr(buf, "\"log_level\"");
                if (ll) {
                    char *c = strchr(ll, ':');
                    if (c) {
                        int v = (int)strtol(c + 1, NULL, 10);
                        if (v >= 0 && v <= 2) g_user_settings.log_level = v;
                    }
                }
                parse_json_int_range(buf, "\"graphics_render_scale\"", &g_user_settings.graphics_render_scale, 0, 100);
                parse_json_int_range(buf, "\"graphics_msaa\"", &g_user_settings.graphics_msaa, 0, 8);
                parse_json_int_range(buf, "\"graphics_shadows\"", &g_user_settings.graphics_shadows, 0, 4);
                parse_json_int_range(buf, "\"graphics_reflections\"", &g_user_settings.graphics_reflections, 0, 3);
                parse_json_int_range(buf, "\"graphics_effects\"", &g_user_settings.graphics_effects, 0, 3);
                parse_json_int_range(buf, "\"graphics_postfx\"", &g_user_settings.graphics_postfx, 0, 2);
                parse_json_int_range(buf, "\"graphics_filtering\"", &g_user_settings.graphics_filtering, 0, 2);
                parse_json_int_range(buf, "\"graphics_reflection_resolution\"", &g_user_settings.graphics_reflection_resolution, 0, 512);
                parse_json_int_range(buf, "\"graphics_bloom_resolution\"", &g_user_settings.graphics_bloom_resolution, 0, 1);
                parse_json_int_range(buf, "\"graphics_fx_resolution\"", &g_user_settings.graphics_fx_resolution, 0, 1);
                parse_json_int_range(buf, "\"graphics_glow\"", &g_user_settings.graphics_glow, 0, 3);
                parse_json_int_range(buf, "\"fx_spark_tier\"", &g_user_settings.fx_spark_tier, 0, 2);
                parse_json_int_range(buf, "\"graphics_lighting\"", &g_user_settings.graphics_lighting, 0, 2);
                parse_json_int_range(buf, "\"graphics_added_lights\"", &g_user_settings.graphics_added_lights, 0, 3);
                char *egp = strstr(buf, "\"enable_graphics_presets\"");
                if (egp) {
                    char *c = strchr(egp, ':');
                    if (c) {
                        while (*c && (*c == ':' || isspace((unsigned char)*c))) c++;
                        g_user_settings.enable_graphics_presets = (!strncmp(c, "true", 4) || *c == '1') ? 1 : 0;
                    }
                }
                g_settings_loaded = 1;
                return;
            }
        }
    }
}

float tftf_get_challenge_hp_multiplier(void) {
    if (!g_settings_loaded) load_user_settings();
    return g_user_settings.challenge_hp_multiplier;
}
float tftf_get_enemy_mana_gain(void) {
    if (!g_settings_loaded) load_user_settings();
    return g_user_settings.enemy_mana_gain;
}
const char* tftf_get_commander_name(void) {
    if (!g_settings_loaded) load_user_settings();
    return g_user_settings.commander_name;
}
int tftf_get_target_fps(void) {
    if (!g_settings_loaded) load_user_settings();
    return g_user_settings.target_fps > 0 ? g_user_settings.target_fps : 60;
}
int tftf_get_enable_swipe_specials(void) {
    if (!g_settings_loaded) load_user_settings();
    return g_user_settings.enable_swipe_specials;
}
int tftf_get_start_full_power(void) {
    if (!g_settings_loaded) load_user_settings();
    return g_user_settings.start_full_power;
}
int tftf_get_combat_debug_overlay(void) {
    if (!g_settings_loaded) load_user_settings();
    return g_user_settings.enable_combat_debug_overlay;
}
int tftf_get_ai_difficulty(void) {
#ifdef TFTF_AUTOTEST
    int at_diff = autotest_override_ai_difficulty();
    if (at_diff >= 0) return at_diff;
#endif
    if (!g_settings_loaded) load_user_settings();
    return g_user_settings.ai_difficulty;
}

/* TEST AID (combo quality-gate testing): when this marker file exists or user setting is enabled,
   hook_146 skips the enemy AI's entire tick, so the opponent never attacks and never moves. */
int tftf_get_enable_custom_music(void) {
    if (!g_settings_loaded) load_user_settings();
    return g_user_settings.enable_custom_music;
}

int tftf_get_log_level(void) {
    if (!g_settings_loaded) load_user_settings();
    return g_user_settings.log_level;
}

int tftf_get_graphics_render_scale(void) {
    if (!g_settings_loaded) load_user_settings();
    return g_user_settings.graphics_render_scale;
}
int tftf_get_graphics_msaa(void) {
    if (!g_settings_loaded) load_user_settings();
    return g_user_settings.graphics_msaa;
}
int tftf_get_graphics_shadows(void) {
    if (!g_settings_loaded) load_user_settings();
    return g_user_settings.graphics_shadows;
}
int tftf_get_graphics_reflections(void) {
    if (!g_settings_loaded) load_user_settings();
    return g_user_settings.graphics_reflections;
}
int tftf_get_graphics_effects(void) {
    if (!g_settings_loaded) load_user_settings();
    return g_user_settings.graphics_effects;
}
int tftf_get_graphics_postfx(void) {
    if (!g_settings_loaded) load_user_settings();
    return g_user_settings.graphics_postfx;
}
int tftf_get_graphics_filtering(void) {
    if (!g_settings_loaded) load_user_settings();
    return g_user_settings.graphics_filtering;
}
int tftf_get_graphics_reflection_resolution(void) {
    if (!g_settings_loaded) load_user_settings();
    return g_user_settings.graphics_reflection_resolution;
}
int tftf_get_graphics_bloom_resolution(void) {
    if (!g_settings_loaded) load_user_settings();
    return g_user_settings.graphics_bloom_resolution;
}
int tftf_get_graphics_fx_resolution(void) {
    if (!g_settings_loaded) load_user_settings();
    return g_user_settings.graphics_fx_resolution;
}
int tftf_get_graphics_glow(void) {
    if (!g_settings_loaded) load_user_settings();
    return g_user_settings.graphics_glow;
}
int tftf_get_fx_spark_tier(void) {
    if (!g_settings_loaded) load_user_settings();
    return g_user_settings.fx_spark_tier;
}
int tftf_get_graphics_lighting(void) {
    if (!g_settings_loaded) load_user_settings();
    return g_user_settings.graphics_lighting;
}
int tftf_get_graphics_added_lights(void) {
    if (!g_settings_loaded) load_user_settings();
    return g_user_settings.graphics_added_lights;
}
int tftf_get_enable_graphics_presets(void) {
    if (!g_settings_loaded) load_user_settings();
    return g_user_settings.enable_graphics_presets;
}

int tftf_get_player_invincible(void) {
#ifdef TFTF_AUTOTEST
    int at_inv = autotest_override_player_invincible();
    if (at_inv >= 0) return at_inv;
#endif
    if (!g_settings_loaded) load_user_settings();
    if (g_user_settings.player_invincible) return 1;
    static const char *paths[] = {
        "/sdcard/Android/media/com.kabam.bigrobot/player_invincible",
        "/storage/emulated/0/Android/media/com.kabam.bigrobot/player_invincible",
        "/sdcard/Android/data/com.kabam.bigrobot/files/player_invincible",
        "/storage/emulated/0/Android/data/com.kabam.bigrobot/files/player_invincible",
        NULL
    };
    for (int i = 0; paths[i]; i++) {
        if (access(paths[i], F_OK) == 0) return 1;
    }
    return 0;
}

int tftf_get_freeze_enemy_ai(void) {
#ifdef TFTF_AUTOTEST
    int at_freeze = autotest_override_freeze_enemy_ai();
    if (at_freeze >= 0) return at_freeze;
#endif
    if (!g_settings_loaded) load_user_settings();
    if (g_user_settings.freeze_enemy_ai) return 1;
    static const char *paths[] = {
        "/sdcard/Android/media/com.kabam.bigrobot/freeze_enemy_ai",
        "/storage/emulated/0/Android/media/com.kabam.bigrobot/freeze_enemy_ai",
        "/sdcard/Android/data/com.kabam.bigrobot/files/freeze_enemy_ai",
        "/storage/emulated/0/Android/data/com.kabam.bigrobot/files/freeze_enemy_ai",
        NULL
    };
    for (int i = 0; paths[i]; i++) {
        if (access(paths[i], F_OK) == 0) return 1;
    }
    return 0;
}
void tftf_reload_user_settings(void) {
    g_settings_loaded = 0;
    load_user_settings();
}

static void logmsg(const char *fmt, ...) {
    va_list ap;
    if (!g_log) return;
    va_start(ap, fmt);
    /* A varargs callback cannot receive a va_list.  Format once, then forward it. */
    char text[512];
    vsnprintf(text, sizeof text, fmt, ap);
    va_end(ap);
    g_log("%s", text);
}
void tftf_server_set_logger(tftf_log_fn fn) { g_log = fn; }

static uint32_t le32(const unsigned char *p) {
    return (uint32_t)p[0] | ((uint32_t)p[1] << 8) | ((uint32_t)p[2] << 16) | ((uint32_t)p[3] << 24);
}
static uint32_t crc32_bytes(const unsigned char *p, size_t n) {
    uint32_t c = 0xffffffffu;
    size_t i; int b;
    for (i = 0; i < n; i++) { c ^= p[i]; for (b = 0; b < 8; b++) c = (c >> 1) ^ (0xedb88320u & (uint32_t)-(int)(c & 1)); }
    return ~c;
}
static int range_ok(size_t off, size_t len, size_t total) { return off <= total && len <= total - off; }
static int value_ok(const Blob *b, uint32_t off, uint32_t len) {
    size_t end, pad, i;
    if ((off & 3u) || off < HDR || !range_ok(off, len, b->n) || (size_t)off + len >= b->n) return 0;
    end = (size_t)off + len;
    if (b->p[end] != 0) return 0;
    pad = (end + 4u) & ~(size_t)3u;
    if (pad > b->n) return 0;
    for (i = end + 1; i < pad; i++) if (b->p[i]) return 0;
    return 1;
}
static Rec rec_at(const Blob *b, uint32_t off, uint32_t i) {
    const unsigned char *p = b->p + (size_t)off + (size_t)i * REC;
    Rec r = { le32(p), le32(p+4), le32(p+8), le32(p+12) }; return r;
}
static int keycmp(const unsigned char *a, size_t an, const char *b, size_t bn) {
    size_t n = an < bn ? an : bn; int c = memcmp(a, b, n);
    if (c) return c;
    return an < bn ? -1 : an > bn;
}
static int blob_validate(const void *data, size_t len, Blob *out) {
    const unsigned char *p = data; Blob b; uint32_t i; Rec prev = {0,0,0,0};
    if (!p || len < HDR || memcmp(p, "TFTFPAY\0", 8) || le32(p+8) != 1 || le32(p+12) != len) return -1;
    if (le32(p+48) || le32(p+52) || le32(p+56) || le32(p+60) || crc32_bytes(p+HDR, len-HDR) != le32(p+44)) return -2;
    memset(&b, 0, sizeof b); b.p=p; b.n=len; b.port=le32(p+16); b.count=le32(p+20); b.eo=le32(p+24); b.pc=le32(p+28); b.po=le32(p+32); b.dfo=le32(p+36); b.dfl=le32(p+40);
    if (!b.port || !range_ok(b.eo, (size_t)b.count*REC, len) || !range_ok(b.po, (size_t)b.pc*REC, len) || (b.eo&3) || (b.po&3) || b.eo < HDR || b.po < HDR || !value_ok(&b,b.dfo,b.dfl)) return -3;
    for (i=0; i<b.count+b.pc; i++) {
        Rec r = i < b.count ? rec_at(&b,b.eo,i) : rec_at(&b,b.po,i-b.count);
        if (!value_ok(&b,r.ko,r.kl) || !value_ok(&b,r.bo,r.bl)) return -4;
        if (i < b.count && i && keycmp(b.p+prev.ko,prev.kl,(const char*)b.p+r.ko,r.kl) >= 0) return -5;
        if (i < b.count) prev=r;
    }
    *out=b; return 0;
}
static const Rec *find_key(const char *key) {
    static __thread Rec got; uint32_t lo=0, hi=g_blob.count; size_t n=strlen(key);
    while (lo < hi) { uint32_t m=lo+(hi-lo)/2; Rec r=rec_at(&g_blob,g_blob.eo,m); int c=keycmp(g_blob.p+r.ko,r.kl,key,n); if (!c) { got=r; return &got; } if(c<0) lo=m+1; else hi=m; }
    return NULL;
}
static const unsigned char *body_for(const Rec *r, size_t *n) { if (!r) return NULL; *n=r->bl; return g_blob.p+r->bo; }
static const unsigned char *lookup(const char *key, size_t *n) { return body_for(find_key(key),n); }
const unsigned char *tftf_payload_lookup(const char *key, size_t *n) { return lookup(key, n); }
static int out_reserve(Out *o, size_t add) { size_t cap; unsigned char *p; if (add <= o->cap-o->n) return 1; cap=o->cap?o->cap:256; while(cap-o->n<add) { if(cap>MAX_BODY*8) return 0; cap*=2; } p=realloc(o->p,cap); if(!p)return 0; o->p=p;o->cap=cap;return 1; }
static int out_add(Out *o, const void *p, size_t n) { if(!out_reserve(o,n))return 0; memcpy(o->p+o->n,p,n);o->n+=n;return 1; }
#define OUT_ADD_STR(o, s) out_add((o), (s), sizeof(s) - 1)
static int out_template_args(Out *o, const unsigned char *s, size_t n, const TemplateArg *args, size_t count) {
    size_t i=0;
    while(i<n) { size_t j; int found=0;
        for(j=0;j<count;j++) { size_t l=strlen(args[j].token); if(l&&i+l<=n&&!memcmp(s+i,args[j].token,l)) { if(!out_add(o,args[j].p,args[j].n))return 0;i+=l;found=1;break; } }
        if(!found) { if(!out_add(o,s+i,1))return 0;i++; }
    }
    return 1;
}
static int out_template(Out *o, const unsigned char *s, size_t n, const char *a, const char *av, const char *b, const char *bv) {
    TemplateArg args[2]={{a,(const unsigned char*)av,strlen(av)},{b,(const unsigned char*)bv,strlen(bv)}};
    return out_template_args(o,s,n,args,2);
}
static int out_hero_detail(Out *o, const unsigned char *s, size_t n, const char *sig, int is_10x) {
    if (!is_10x) {
        return out_template(o, s, n, "%SIG%", sig, "", "");
    }
    float mult = tftf_get_challenge_hp_multiplier();
    if (mult <= 0.05f) mult = 1.0f;
    float atk_mult = (mult <= 1.5f) ? 0.8f : ((mult >= 9.0f) ? 1.25f : 1.0f);

    Out tmp = {0};
    if (!out_template(&tmp, s, n, "%SIG%", sig, "", "")) {
        free(tmp.p);
        return 0;
    }

    char bid[64] = "";
    const char *bpos = strstr((const char*)tmp.p, "\"bid\":\"");
    if (bpos) {
        bpos += 7;
        const char *bend = strchr(bpos, '"');
        if (bend && (bend - bpos < (int)sizeof(bid))) {
            memcpy(bid, bpos, bend - bpos);
            bid[bend - bpos] = 0;
        }
    }

    int base_hp = 42000, base_atk = 2300, base_rating = 5370;
    int found_stat = 0;
    if (bid[0]) {
        for (int k = 0; k < NUM_ENEMY_STATS; k++) {
            if (strcmp(ENEMY_STATS[k].id, bid) == 0) {
                base_hp = ENEMY_STATS[k].hp;
                base_atk = ENEMY_STATS[k].atk;
                base_rating = ENEMY_STATS[k].rating;
                found_stat = 1;
                break;
            }
        }
    }
    if (!found_stat) {
        const char *hpp = strstr((const char*)tmp.p, "\"max_hp\":");
        if (hpp) base_hp = atoi(hpp + 9);
        const char *atp = strstr((const char*)tmp.p, "\"attack\":");
        if (atp) base_atk = atoi(atp + 9);
    }

    long long new_hp = (long long)(base_hp * mult);
    long long new_atk = (long long)(base_atk * atk_mult);
    long long new_pi = (new_hp + new_atk) / 20;
    long long new_r_hp = new_hp / 20;
    long long new_r_atk = new_pi - new_r_hp;

    size_t i = 0;
    while (i < tmp.n) {
        static const char * const hp_keys[] = {
            "\"max_hp\":",
            "\"health\":"
        };
        static const char * const r_hp_keys[] = {
            "\"rating_hp\":",
            "\"rating_hp_base\":"
        };
        static const char * const atk_keys[] = {
            "\"attack\":"
        };
        static const char * const r_atk_keys[] = {
            "\"rating_attack\":",
            "\"rating_attack_base\":"
        };
        static const char * const pi_keys[] = {
            "\"rating\":"
        };

        int matched = 0;
        for (int k = 0; k < 2; k++) {
            size_t kl = strlen(hp_keys[k]);
            if (i + kl <= tmp.n && !memcmp(tmp.p + i, hp_keys[k], kl)) {
                if (!out_add(o, tmp.p + i, kl)) { free(tmp.p); return 0; }
                i += kl;
                while (i < tmp.n && isdigit(tmp.p[i])) i++;
                char new_val[32];
                int nlen = snprintf(new_val, sizeof(new_val), "%lld", new_hp);
                if (!out_add(o, new_val, (size_t)nlen)) { free(tmp.p); return 0; }
                matched = 1;
                break;
            }
        }
        if (!matched) {
            for (int k = 0; k < 2; k++) {
                size_t kl = strlen(r_hp_keys[k]);
                if (i + kl <= tmp.n && !memcmp(tmp.p + i, r_hp_keys[k], kl)) {
                    if (!out_add(o, tmp.p + i, kl)) { free(tmp.p); return 0; }
                    i += kl;
                    while (i < tmp.n && isdigit(tmp.p[i])) i++;
                    char new_val[32];
                    int nlen = snprintf(new_val, sizeof(new_val), "%lld", new_r_hp);
                    if (!out_add(o, new_val, (size_t)nlen)) { free(tmp.p); return 0; }
                    matched = 1;
                    break;
                }
            }
        }
        if (!matched) {
            for (int k = 0; k < 1; k++) {
                size_t kl = strlen(atk_keys[k]);
                if (i + kl <= tmp.n && !memcmp(tmp.p + i, atk_keys[k], kl)) {
                    if (!out_add(o, tmp.p + i, kl)) { free(tmp.p); return 0; }
                    i += kl;
                    while (i < tmp.n && isdigit(tmp.p[i])) i++;
                    char new_val[32];
                    int nlen = snprintf(new_val, sizeof(new_val), "%lld", new_atk);
                    if (!out_add(o, new_val, (size_t)nlen)) { free(tmp.p); return 0; }
                    matched = 1;
                    break;
                }
            }
        }
        if (!matched) {
            for (int k = 0; k < 2; k++) {
                size_t kl = strlen(r_atk_keys[k]);
                if (i + kl <= tmp.n && !memcmp(tmp.p + i, r_atk_keys[k], kl)) {
                    if (!out_add(o, tmp.p + i, kl)) { free(tmp.p); return 0; }
                    i += kl;
                    while (i < tmp.n && isdigit(tmp.p[i])) i++;
                    char new_val[32];
                    int nlen = snprintf(new_val, sizeof(new_val), "%lld", new_r_atk);
                    if (!out_add(o, new_val, (size_t)nlen)) { free(tmp.p); return 0; }
                    matched = 1;
                    break;
                }
            }
        }
        if (!matched) {
            for (int k = 0; k < 1; k++) {
                size_t kl = strlen(pi_keys[k]);
                if (i + kl <= tmp.n && !memcmp(tmp.p + i, pi_keys[k], kl)) {
                    if (!out_add(o, tmp.p + i, kl)) { free(tmp.p); return 0; }
                    i += kl;
                    while (i < tmp.n && isdigit(tmp.p[i])) i++;
                    char new_val[32];
                    int nlen = snprintf(new_val, sizeof(new_val), "%lld", new_pi);
                    if (!out_add(o, new_val, (size_t)nlen)) { free(tmp.p); return 0; }
                    matched = 1;
                    break;
                }
            }
        }
        if (!matched) {
            if (!out_add(o, &tmp.p[i], 1)) { free(tmp.p); return 0; }
            i++;
        }
    }
    free(tmp.p);
    return 1;
}

int tftf_format_hero_detail(const char *bid, int rank, int level, int sig_lvl, char *out, size_t max_out) {
    if (!bid || !bid[0] || !out || max_out < 64) return 0;
    if (rank <= 0) rank = 6;
    if (level <= 0) level = 60;
    if (sig_lvl <= 0) sig_lvl = 100;

    char hk[128];
    size_t n = 0;
    snprintf(hk, sizeof hk, "@hero:%s:%d:%d", bid, rank, level);
    const unsigned char *tpl = lookup(hk, &n);
    if (!tpl) {
        snprintf(hk, sizeof hk, "@hero:%s:6:60", bid);
        tpl = lookup(hk, &n);
    }
    if (!tpl) {
        snprintf(hk, sizeof hk, "@hero:%s:5:50", bid);
        tpl = lookup(hk, &n);
    }
    if (!tpl) {
        snprintf(hk, sizeof hk, "@hero:%s:1:1", bid);
        tpl = lookup(hk, &n);
    }
    if (!tpl) {
        tpl = lookup("@hero:*:1:1", &n);
    }

    if (tpl && n > 0) {
        char sig_str[32];
        snprintf(sig_str, sizeof sig_str, "%d", sig_lvl);
        Out o = {0};
        if (out_hero_detail(&o, tpl, n, sig_str, 0)) {
            if (o.n < max_out) {
                memcpy(out, o.p, o.n);
                out[o.n] = '\0';
                int ret = (int)o.n;
                free(o.p);
                return ret;
            }
            free(o.p);
        }
    }

    return snprintf(out, max_out,
        "{\"bid\":\"%s\",\"rank\":%d,\"level\":%d,\"sig_lvl\":%d,\"health\":30000,\"max_hp\":30000,\"attack\":1500,"
        "\"rating_hp\":3000,\"rating_attack\":1500,\"special_attacks\":3,\"stat_mods\":[],\"sig_mods\":[],\"buff_mods\":[],\"pvpb\":{}}",
        bid, rank, level, sig_lvl);
}

static const unsigned char *replace_commander_name(const unsigned char *s, size_t n, Out *o, size_t *outn) {
    if (g_user_settings.commander_name[0] && strcmp(g_user_settings.commander_name, "Commander") != 0) {
        const char *orig = (const char*)s;
        const char *target = "\"name\":\"Commander\"";
        const char *pos = strstr(orig, target);
        size_t tlen = strlen(target);
        if (!pos) {
            target = "\"name\": \"Commander\"";
            pos = strstr(orig, target);
            tlen = strlen(target);
        }
        if (pos) {
            size_t pre = (size_t)(pos - orig);
            char rep[128];
            snprintf(rep, sizeof rep, "\"name\":\"%s\"", g_user_settings.commander_name);
            size_t replen = strlen(rep);
            size_t post = n - pre - tlen;
            if (out_add(o, orig, pre) &&
                out_add(o, rep, replen) &&
                out_add(o, pos + tlen, post)) {
                *outn = o->n;
                return o->p;
            }
        }
    }
    *outn = n;
    return s;
}

/* The authored dynamic bodies are compact; fakeserver's json.dumps uses its default spaces. */
static const unsigned char *json_default_spaces(const unsigned char *s, size_t n, Out *o, size_t *outn) {
    size_t i; int quoted=0, escaped=0;
    for(i=0;i<n;i++) {
        if (g_user_settings.arena_randomization && !quoted && i + 13 <= n && !memcmp(s + i, "\"mapOverride\"", 13)) {
            size_t j = i + 13;
            while (j < n && isspace((unsigned char)s[j])) j++;
            if (j < n && s[j] == ':') {
                j++;
                while (j < n && isspace((unsigned char)s[j])) j++;
                if (j < n && s[j] == '\"') {
                    j++;
                    while (j < n && s[j] != '\"') {
                        if (s[j] == '\\') j++;
                        if (j < n) j++;
                    }
                    if (j < n && s[j] == '\"') j++;
                    const char *arena = g_arena_pool[q_rand() % ARENA_POOL_SIZE];
                    char buf[64];
                    int blen = snprintf(buf, sizeof(buf), "\"mapOverride\": \"%s\"", arena);
                    if (!out_add(o, (const unsigned char*)buf, (size_t)blen)) return NULL;
                    i = j - 1;
                    continue;
                }
            }
        }

        unsigned char c=s[i];
        if(!out_add(o,&c,1)) return NULL;
        if(quoted) { if(escaped) escaped=0; else if(c=='\\') escaped=1; else if(c=='\"') quoted=0; }
        else if(c=='\"') quoted=1;
        else if(c==':' || c==',') { c=' '; if(!out_add(o,&c,1)) return NULL; }
    }
    *outn=o->n;
    return o->p;
}
static const unsigned char *template_spaced(Out *o, const unsigned char *s, size_t n, const TemplateArg *args, size_t count, size_t *outn) {
    Out compact={0}; const unsigned char *result;
    if(!out_template_args(&compact,s,n,args,count)){free(compact.p);return NULL;}
    result=json_default_spaces(compact.p,compact.n,o,outn);free(compact.p);return result;
}
static int safe_id(const char *s) { size_t i,n=strlen(s); if(!n||n>63)return 0; for(i=0;i<n;i++)if(!isalnum((unsigned char)s[i])&&s[i]!='_'&&s[i]!='.'&&s[i]!=':'&&s[i]!='-')return 0; return 1; }
/* Narrow JSON scanner: quoted scalar values and integer scalars only. */
static int json_string(const char *s, const char *end, const char *want, char *out, size_t cap) {
    const char *p=s; size_t wl=strlen(want);
    while (p < end) { const char *q=strstr(p,"\""); if(!q||q>=end)return 0; q++; if((size_t)(end-q)<wl+1||memcmp(q,want,wl)||q[wl]!='\"'){p=q;continue;} q+=wl+1; while(q<end&&isspace((unsigned char)*q))q++; if(q>=end||*q!=':') {p=q;continue;} q++;while(q<end&&isspace((unsigned char)*q))q++; if(q>=end||*q!='\"')return 0; q++; size_t n=0; while(q<end&&*q!='\"'){if(*q=='\\'||n+1>=cap)return 0;out[n++]=*q++;} if(q>=end)return 0;out[n]=0;return 1; }
    return 0;
}
static int json_int(const char *s, const char *end, const char *want, int def) {
    const char *p=s; size_t wl=strlen(want);
    while(p<end){const char*q=strstr(p,"\"");char *stop; long v;if(!q||q>=end)break;q++;if((size_t)(end-q)<wl+1||memcmp(q,want,wl)||q[wl]!='\"'){p=q;continue;}q+=wl+1;while(q<end&&isspace((unsigned char)*q))q++;if(q>=end||*q!=':'){p=q;continue;}q++;while(q<end&&isspace((unsigned char)*q))q++;errno=0;v=strtol(q,&stop,10);if(stop==q||errno)return def;return (int)v;}return def;
}
static int list_has(const unsigned char *s, size_t n, const char *id) { size_t l=strlen(id), i=0; while(i<n){size_t j=i;while(j<n&&s[j]!='\n')j++;if(j-i==l&&!memcmp(s+i,id,l))return 1;i=j+1;}return 0; }
#include "base_relic_handler.h"
/* Team capacity expanded to 5 members */
static int team_from_lines(const unsigned char *s, size_t n, Team *team) {
    size_t i=0;
    team->count=0;
    while(i<n) { size_t j=i,l; while(j<n&&s[j]!='\n')j++;l=j-i;
        if(!l||l>=sizeof team->bid[0]||team->count>=5)return 0;
        memcpy(team->bid[team->count],s+i,l);team->bid[team->count][l]=0;team->count++;i=j+1;
    }
    return team->count>0;
}

/* Forward declarations */
static const char *json_value(const char *s, const char *end, const char *want);
static int resolve_team(Team *team);

static const char * const g_squad_config_paths[] = {
    "/sdcard/Android/data/com.kabam.bigrobot/files/squad_config.json",
    "/storage/emulated/0/Android/data/com.kabam.bigrobot/files/squad_config.json",
    "/data/data/com.kabam.bigrobot/files/squad_config.json",
    "/data/user/0/com.kabam.bigrobot/files/squad_config.json",
    NULL
};

static const char * const g_raid_squad_config_paths[] = {
    "/sdcard/Android/data/com.kabam.bigrobot/files/raid_squad_config.json",
    "/storage/emulated/0/Android/data/com.kabam.bigrobot/files/raid_squad_config.json",
    "/data/data/com.kabam.bigrobot/files/raid_squad_config.json",
    "/data/user/0/com.kabam.bigrobot/files/raid_squad_config.json",
    NULL
};

void tftf_save_squad_config(const Team *team) {
    if (!team || team->count <= 0) return;
    char buf[1024];
    int len = snprintf(buf, sizeof(buf), "{\n  \"team\": [\n");
    for (int i = 0; i < team->count; i++) {
        len += snprintf(buf + len, sizeof(buf) - len, "    \"%s\"%s\n",
                        team->bid[i], (i + 1 < team->count) ? "," : "");
    }
    len += snprintf(buf + len, sizeof(buf) - len, "  ]\n}\n");

    for (int p = 0; g_squad_config_paths[p]; p++) {
        FILE *fp = fopen(g_squad_config_paths[p], "wb");
        if (fp) {
            fwrite(buf, 1, (size_t)len, fp);
            fclose(fp);
            logmsg("squad_config saved to %s (%d bots)", g_squad_config_paths[p], team->count);
        }
    }
}

int tftf_load_squad_config(Team *team) {
    if (!team) return 0;
    char buf[2048];
    for (int p = 0; g_squad_config_paths[p]; p++) {
        FILE *fp = fopen(g_squad_config_paths[p], "rb");
        if (fp) {
            size_t rd = fread(buf, 1, sizeof(buf) - 1, fp);
            fclose(fp);
            if (rd > 0) {
                buf[rd] = 0;
                char bids[5][64];
                int count = 0, invalid = 0;
                /* Scan JSON array "team": ["bot1", "bot2", ...] */
                const char *q = json_value(buf, buf + rd, "team");
                if (q && *q == '[') {
                    q++;
                    for (;;) {
                        while (q < buf + rd && isspace((unsigned char)*q)) q++;
                        if (q >= buf + rd || *q == ']') break;
                        if (*q != '\"') break;
                        q++;
                        const char *e = q;
                        while (e < buf + rd && *e != '\"') {
                            if (*e == '\\') { invalid = 1; break; }
                            e++;
                        }
                        if (invalid || e >= buf + rd) break;
                        size_t l = (size_t)(e - q);
                        if (count < 5 && l < sizeof(bids[0])) {
                            memcpy(bids[count], q, l);
                            bids[count][l] = 0;
                            if (safe_id(bids[count])) count++;
                            else invalid = 1;
                        }
                        q = e + 1;
                        while (q < buf + rd && isspace((unsigned char)*q)) q++;
                        if (q < buf + rd && *q == ',') q++;
                    }
                }
                if (!invalid && count > 0) {
                    team->count = count;
                    for (int i = 0; i < count; i++) {
                        snprintf(team->bid[i], sizeof(team->bid[i]), "%s", bids[i]);
                    }
                    logmsg("squad_config loaded from %s (%d bots, leader: %s)",
                           g_squad_config_paths[p], count, team->bid[0]);
                    return 1;
                }
            }
        }
    }
    return 0;
}

void tftf_save_raid_squad_config(const Team *team) {
    if (!team || team->count <= 0) return;
    char buf[1024];
    int len = snprintf(buf, sizeof(buf), "{\n  \"team\": [\n");
    for (int i = 0; i < team->count && i < 3; i++) {
        len += snprintf(buf + len, sizeof(buf) - len, "    \"%s\"%s\n",
                        team->bid[i], (i + 1 < team->count && i + 1 < 3) ? "," : "");
    }
    len += snprintf(buf + len, sizeof(buf) - len, "  ]\n}\n");

    for (int p = 0; g_raid_squad_config_paths[p]; p++) {
        FILE *fp = fopen(g_raid_squad_config_paths[p], "wb");
        if (fp) {
            fwrite(buf, 1, (size_t)len, fp);
            fclose(fp);
            logmsg("raid_squad_config saved to %s (%d bots)", g_raid_squad_config_paths[p], team->count > 3 ? 3 : team->count);
        }
    }
}

int tftf_load_raid_squad_config(Team *team) {
    if (!team) return 0;
    char buf[2048];
    for (int p = 0; g_raid_squad_config_paths[p]; p++) {
        FILE *fp = fopen(g_raid_squad_config_paths[p], "rb");
        if (fp) {
            size_t rd = fread(buf, 1, sizeof(buf) - 1, fp);
            fclose(fp);
            if (rd > 0) {
                buf[rd] = 0;
                char bids[3][64];
                int count = 0, invalid = 0;
                const char *q = json_value(buf, buf + rd, "team");
                if (q && *q == '[') {
                    q++;
                    for (;;) {
                        while (q < buf + rd && isspace((unsigned char)*q)) q++;
                        if (q >= buf + rd || *q == ']') break;
                        if (*q != '\"') break;
                        q++;
                        const char *e = q;
                        while (e < buf + rd && *e != '\"') {
                            if (*e == '\\') { invalid = 1; break; }
                            e++;
                        }
                        if (invalid || e >= buf + rd) break;
                        size_t l = (size_t)(e - q);
                        if (count < 3 && l < sizeof(bids[0])) {
                            memcpy(bids[count], q, l);
                            bids[count][l] = 0;
                            if (safe_id(bids[count])) count++;
                            else invalid = 1;
                        }
                        q = e + 1;
                        while (q < buf + rd && isspace((unsigned char)*q)) q++;
                        if (q < buf + rd && *q == ',') q++;
                    }
                }
                if (!invalid && count > 0) {
                    team->count = count;
                    for (int i = 0; i < count; i++) {
                        snprintf(team->bid[i], sizeof(team->bid[i]), "%s", bids[i]);
                    }
                    logmsg("raid_squad_config loaded from %s (%d bots, leader: %s)",
                           g_raid_squad_config_paths[p], count, team->bid[0]);
                    return 1;
                }
            }
        }
    }
    return 0;
}

static char g_raid_team[3][64];
static int g_raid_team_count = 0;
static int g_raid_config_loaded = 0;

static void store_raid_team(const char bids[][64], int count, int invalid) {
    int i;
    pthread_mutex_lock(&g_pos_lock);
    g_raid_team_count = invalid || count < 0 || count > 3 ? -1 : count;
    if (g_raid_team_count > 0) {
        for (i = 0; i < g_raid_team_count; i++) {
            snprintf(g_raid_team[i], sizeof g_raid_team[i], "%s", bids[i]);
        }
        Team tm;
        memset(&tm, 0, sizeof tm);
        tm.count = g_raid_team_count;
        for (i = 0; i < tm.count; i++) snprintf(tm.bid[i], sizeof(tm.bid[i]), "%s", g_raid_team[i]);
        tftf_save_raid_squad_config(&tm);
    }
    pthread_mutex_unlock(&g_pos_lock);
}

static int resolve_raid_team(Team *team) {
    const unsigned char *roster;
    size_t rn;
    int i, valid = 1;
    roster = lookup("@roster", &rn);
    if (!roster) return 0;

    pthread_mutex_lock(&g_pos_lock);
    if (!g_raid_config_loaded) {
        g_raid_config_loaded = 1;
        Team file_team;
        memset(&file_team, 0, sizeof file_team);
        if (tftf_load_raid_squad_config(&file_team)) {
            int file_valid = 1;
            for (i = 0; i < file_team.count; i++) {
                if (!safe_id(file_team.bid[i]) || !list_has(roster, rn, file_team.bid[i])) {
                    file_valid = 0;
                    break;
                }
            }
            if (file_valid && file_team.count > 0) {
                g_raid_team_count = file_team.count > 3 ? 3 : file_team.count;
                for (i = 0; i < g_raid_team_count; i++) {
                    snprintf(g_raid_team[i], sizeof(g_raid_team[i]), "%s", file_team.bid[i]);
                }
            }
        } else {
            /* Seed raid team with first 3 of saved team if available, else default bots */
            if (g_saved_team_count > 0) {
                g_raid_team_count = g_saved_team_count > 3 ? 3 : g_saved_team_count;
                for (i = 0; i < g_raid_team_count; i++) {
                    snprintf(g_raid_team[i], sizeof(g_raid_team[i]), "%s", g_saved_team[i]);
                }
            } else {
                g_raid_team_count = 3;
                snprintf(g_raid_team[0], sizeof g_raid_team[0], "optimus_cin_t3");
                snprintf(g_raid_team[1], sizeof g_raid_team[1], "bumblebee_cin_t3");
                snprintf(g_raid_team[2], sizeof g_raid_team[2], "windblade_cin_t3");
            }
            Team tm;
            memset(&tm, 0, sizeof tm);
            tm.count = g_raid_team_count;
            for (i = 0; i < tm.count; i++) snprintf(tm.bid[i], sizeof(tm.bid[i]), "%s", g_raid_team[i]);
            tftf_save_raid_squad_config(&tm);
        }
    }

    if (g_raid_team_count <= 0) valid = 0;
    else {
        Team saved;
        memset(&saved, 0, sizeof saved);
        saved.count = g_raid_team_count;
        for (i = 0; i < saved.count; i++) snprintf(saved.bid[i], sizeof saved.bid[i], "%s", g_raid_team[i]);
        for (i = 0; i < saved.count; i++) if (!safe_id(saved.bid[i]) || !list_has(roster, rn, saved.bid[i])) valid = 0;
        if (valid) *team = saved;
    }
    pthread_mutex_unlock(&g_pos_lock);
    return valid;
}

int tftf_get_raid_team(Team *team) {
    if (!team) return 0;
    return resolve_raid_team(team);
}

static void store_saved_team(const char bids[][64], int count, int invalid) {
    int i;
    pthread_mutex_lock(&g_pos_lock);
    g_saved_team_count = invalid || count < 0 || count > 5 ? -1 : count;
    if (g_saved_team_count > 0) {
        for (i = 0; i < g_saved_team_count; i++) {
            snprintf(g_saved_team[i], sizeof g_saved_team[i], "%s", bids[i]);
        }
        Team tm;
        tm.count = g_saved_team_count;
        for (i = 0; i < tm.count; i++) snprintf(tm.bid[i], sizeof(tm.bid[i]), "%s", g_saved_team[i]);
        tftf_save_squad_config(&tm);
    }
    pthread_mutex_unlock(&g_pos_lock);
}

static int g_config_loaded = 0;

int tftf_get_current_team(Team *team) {
    if (!team) return 0;
    return resolve_team(team);
}

static int resolve_team(Team *team) {
    const unsigned char *roster, *defaults;
    size_t rn, dn;
    int i, valid = 1;
    defaults = lookup("@team:default", &dn);
    roster = lookup("@roster", &rn);
    if (!defaults || !roster || !team_from_lines(defaults, dn, team)) return 0;

#ifdef TFTF_AUTOTEST
    {
        const char *at_p0 = autotest_get_p0_bid();
        if (at_p0 && safe_id(at_p0) && list_has(roster, rn, at_p0)) {
            team->count = 1;
            snprintf(team->bid[0], sizeof team->bid[0], "%s", at_p0);
            return 1;
        }
    }
#endif

    pthread_mutex_lock(&g_pos_lock);
    if (!g_config_loaded) {
        g_config_loaded = 1;
        Team file_team;
        if (tftf_load_squad_config(&file_team)) {
            int file_valid = 1;
            for (i = 0; i < file_team.count; i++) {
                if (!safe_id(file_team.bid[i]) || !list_has(roster, rn, file_team.bid[i])) {
                    file_valid = 0;
                    break;
                }
            }
            if (file_valid) {
                g_saved_team_count = file_team.count;
                for (i = 0; i < file_team.count; i++) {
                    snprintf(g_saved_team[i], sizeof(g_saved_team[i]), "%s", file_team.bid[i]);
                }
            }
        } else {
            /* If squad_config.json doesn't exist yet, seed it with default team */
            tftf_save_squad_config(team);
        }
    }

    if (g_saved_team_count <= 0) valid = 0;
    else {
        Team saved;
        saved.count = g_saved_team_count;
        for (i = 0; i < saved.count; i++) snprintf(saved.bid[i], sizeof saved.bid[i], "%s", g_saved_team[i]);
        for (i = 0; i < saved.count; i++) if (!safe_id(saved.bid[i]) || !list_has(roster, rn, saved.bid[i])) valid = 0;
        if (valid) *team = saved;
    }
    pthread_mutex_unlock(&g_pos_lock);
    return 1;
}
static int render_qteam(Out *o, const Team *team) {
    int i; char key[96]; const unsigned char *v; size_t n;
    if(!out_add(o,"{",1))return 0;
    for(i=0;i<team->count;i++) {
        snprintf(key,sizeof key,"@questmember:%s",team->bid[i]);
        v=lookup(key,&n);
        if(!v)return 0;
        if(i&&!out_add(o,",",1))return 0;
        if(!g_quest_state.is_leisure && i < 5 && g_quest_state.hero_hp[i] < 0.999f) {
            char *copy = malloc(n + 1);
            if (copy) {
                memcpy(copy, v, n);
                copy[n] = 0;
                char *hp_str = strstr(copy, "\"hp\":1.0");
                if (hp_str) {
                    char rep[32];
                    snprintf(rep, sizeof rep, "\"hp\":%.2f", g_quest_state.hero_hp[i]);
                    out_add(o, copy, (size_t)(hp_str - copy));
                    out_add(o, rep, strlen(rep));
                    out_add(o, hp_str + 8, strlen(hp_str + 8));
                } else {
                    out_add(o, v, n);
                }
                free(copy);
            } else {
                if(!out_add(o,v,n))return 0;
            }
        } else {
            if(!out_add(o,v,n))return 0;
        }
    }
    return out_add(o,"}",1);
}
static int render_ateam(Out *o, const Team *team) {
    int i; char key[96]; const unsigned char *v; size_t n;
    if(!out_add(o,"{",1))return 0;
    for(i=0;i<team->count;i++) { snprintf(key,sizeof key,"@savedteam:hero:%s",team->bid[i]);v=lookup(key,&n);if(!v)return 0;if(i&&!out_add(o,",",1))return 0;if(!out_add(o,"\"",1)||!out_add(o,team->bid[i],strlen(team->bid[i]))||!out_add(o,"\":",2)||!out_add(o,v,n))return 0; }
    return out_add(o,"}",1);
}
static int render_steam(Out *o, const Team *team) {
    int i; char key[96]; const unsigned char *v; size_t n;
    if(!out_add(o,"[",1))return 0;
    for(i=0;i<team->count;i++) { snprintf(key,sizeof key,"@savedteam:hero:%s",team->bid[i]);v=lookup(key,&n);if(!v)return 0;if(i&&!out_add(o,",",1))return 0;if(!out_add(o,v,n))return 0; }
    return out_add(o,"]",1);
}

static int render_steam_user_data(Out *o, const Team *team, const Team *raid_team) {
    int i; char key[96]; const unsigned char *v; size_t n;
    if(!out_add(o,"[",1)) return 0;
    for(i=0; i<team->count; i++) {
        snprintf(key, sizeof key, "@savedteam:hero:%s", team->bid[i]);
        v=lookup(key, &n);
        if(!v) return 0;
        if(i && !out_add(o, ",", 1)) return 0;
        if(!out_add(o, v, n)) return 0;
    }
    if (raid_team && raid_team->count > 0) {
        if(!OUT_ADD_STR(o, "]},{\"sid\":\"raid\",\"heroes\":[")) return 0;
        for(i=0; i<raid_team->count; i++) {
            snprintf(key, sizeof key, "@savedteam:hero:%s", raid_team->bid[i]);
            v=lookup(key, &n);
            if(!v) return 0;
            if(i && !out_add(o, ",", 1)) return 0;
            if(!out_add(o, v, n)) return 0;
        }
    }
    return out_add(o, "]", 1);
}
static const char *json_value(const char *s, const char *end, const char *want) {
    const char *p=s; size_t wl=strlen(want);
    while(p<end) { const char *q=strstr(p,"\""); if(!q||q>=end)return NULL;q++;if((size_t)(end-q)<wl+1||memcmp(q,want,wl)||q[wl]!='\"'){p=q;continue;}q+=wl+1;while(q<end&&isspace((unsigned char)*q))q++;if(q>=end||*q!=':'){p=q;continue;}q++;while(q<end&&isspace((unsigned char)*q))q++;return q; }
    return NULL;
}
static const char *json_object_end(const char *p, const char *end) {
    int depth=0, quoted=0, escaped=0;
    if(!p || p>=end || *p!='{') return NULL;
    for(;p<end;p++) { char c=*p;
        if(quoted) { if(escaped) escaped=0; else if(c=='\\') escaped=1; else if(c=='"') quoted=0; }
        else if(c=='"') quoted=1;
        else if(c=='{') depth++;
        else if(c=='}' && --depth==0) return p+1;
    }
    return NULL;
}
static float json_float(const char *s, const char *end, const char *want, float def) {
    const char *p=s; size_t wl=strlen(want);
    while(p<end){const char*q=strstr(p,"\"");char *stop;float v;if(!q||q>=end)break;q++;if((size_t)(end-q)<wl+1||memcmp(q,want,wl)||q[wl]!='\"'){p=q;continue;}q+=wl+1;while(q<end&&isspace((unsigned char)*q))q++;if(q>=end||*q!=':'){p=q;continue;}q++;while(q<end&&isspace((unsigned char)*q))q++;errno=0;v=strtof(q,&stop);if(stop==q||errno)return def;return v;}return def;
}
/* QuestsMatchResults posts the player's active fighter as player_0_stats,
   identified by char; player_1_stats is the enemy. Only the player slot may
   update team health: an enemy that shares a blueprint with a team bot
   would otherwise report its own 0 health for that bot (upstream cd36bcbda0c58d9fd2a0074edc4191979707599e). */
static float hero_health_in_report(const char *body, const char *end, const char *bid) {
    const char *hero=json_value(body,end,bid), *hero_end=json_object_end(hero,end);
    if(hero_end){float hp=json_float(hero,hero_end,"hp",json_float(hero,hero_end,"health",json_float(hero,hero_end,"currentHealth",-1.0f)));if(hp>1.0f&&hp<=100.0f)hp/=100.0f;if(hp>=0.0f&&hp<=1.0f)return hp;}
    {
        char id[64]="";const char *stats,*stats_end;float hp;
        stats=json_value(body,end,"player_0_stats");stats_end=json_object_end(stats,end);
        if(!stats_end||!json_string(stats,stats_end,"char",id,sizeof id)||strcmp(id,bid))return -1.0f;
        hp=json_float(stats,stats_end,"hp_percent",-1.0f);
        if(hp<0.0f){float remaining=json_float(stats,stats_end,"hp_remaining",-1.0f);float start=json_float(stats,stats_end,"hp_start",0.0f);if(remaining>=0.0f&&start>0.0f)hp=remaining/start;}
        if(hp>1.0f&&hp<=100.0f)hp/=100.0f;
        if(hp>=0.0f&&hp<=1.0f)return hp;
    }
    return -1.0f;
}
static int json_heroes(const char *s, const char *end, char bids[][64], int *count, int *invalid) {
    const char *q=json_value(s,end,"heroes");
    *count=0;*invalid=0;if(!q||q>=end||*q!='[')return 1;q++;
    for(;;) { const char *e; size_t l;while(q<end&&isspace((unsigned char)*q))q++;if(q>=end){*invalid=1;return 0;}if(*q==']')return 1;if(*q!='\"'){*invalid=1;return 0;}q++;e=q;while(e<end&&*e!='\"'){if(*e=='\\'){*invalid=1;return 0;}e++;}if(e>=end){*invalid=1;return 0;}l=(size_t)(e-q);if(*count>=5||l>=sizeof bids[0]){*invalid=1;}else{memcpy(bids[*count],q,l);bids[*count][l]=0;if(!safe_id(bids[*count]))*invalid=1;(*count)++;}q=e+1;while(q<end&&isspace((unsigned char)*q))q++;if(q>=end){*invalid=1;return 0;}if(*q==']')return 1;if(*q!=','){*invalid=1;return 0;}q++; }
}
static void store_quest_team(const char *s, const char *end) {
    char bids[5][64]; int count=0,invalid=0,i,present=0;
    for(i=0;i<5;i++) { char key[4],value[64];snprintf(key,sizeof key,"tm%d",i);if(json_value(s,end,key)){present=1;if(!json_string(s,end,key,value,sizeof value)){invalid=1;continue;}if(value[0]){if(!safe_id(value))invalid=1;else snprintf(bids[count++],sizeof bids[0],"%s",value);}} }
    if(present)store_saved_team(bids,count,invalid);
}

static void store_raid_quest_team(const char *s, const char *end) {
    char bids[3][64]; int count=0,invalid=0,i,present=0;
    for(i=0;i<3;i++) {
        char key[4],value[64];
        snprintf(key,sizeof key,"tm%d",i);
        if(json_value(s,end,key)){
            present=1;
            if(!json_string(s,end,key,value,sizeof value)){invalid=1;continue;}
            if(value[0]){
                if(!safe_id(value)) invalid=1;
                else snprintf(bids[count++],sizeof bids[0],"%s",value);
            }
        }
    }
    if(present && count > 0) store_raid_team(bids,count,invalid);
}
static const char *path_last(const char *p) { const char *x=strrchr(p,'/'); return x?x+1:p; }
static int has_suffix(const char *p, const char *s) { size_t a=strlen(p),b=strlen(s);return a>=b&&!memcmp(p+a-b,s,b); }
static int ci_equal(const char *a, const char *b);
static const char *ci_find_header(const char *h, const char *name);

static int header_contains(const char *h, const char *name, const char *token) {
    const char *v; size_t tl;
    if (!h || !name || !token) return 0;
    v = ci_find_header(h, name);
    if (!v) return 0;
    tl = strlen(token);
    while (*v && *v != '\r' && *v != '\n') {
        if (!strncasecmp(v, token, tl)) return 1;
        v++;
    }
    return 0;
}

static int detect_chinese_language(const char *headers, const char *query) {
    /* 1. Explicit query param (e.g. ?lang=zh) */
    if (query && (strstr(query, "zh") || strstr(query, "chinese") || strstr(query, "Chinese"))) {
        return 1;
    }
    /* 2. HTTP headers from client */
    if (headers) {
        if (header_contains(headers, "Accept-Language", "zh") ||
            header_contains(headers, "X-Kabam-Locale", "zh") ||
            header_contains(headers, "X-Client-Language", "zh") ||
            header_contains(headers, "Accept-Language", "chinese")) {
            return 1;
        }
    }
    /* 3. Check Android PlayerPrefs in /data/data/com.kabam.bigrobot/shared_prefs/ */
    const char *prefs_paths[] = {
        "/data/data/com.kabam.bigrobot/shared_prefs/com.kabam.bigrobot.v2.playerprefs.xml",
        "/data/user/0/com.kabam.bigrobot/shared_prefs/com.kabam.bigrobot.v2.playerprefs.xml",
        "/data/data/com.kabam.bigrobot/shared_prefs/com.kabam.bigrobot_preferences.xml",
        NULL
    };
    for (int i = 0; prefs_paths[i]; i++) {
        FILE *fp = fopen(prefs_paths[i], "rb");
        if (fp) {
            char pbuf[4096];
            size_t rd = fread(pbuf, 1, sizeof(pbuf) - 1, fp);
            fclose(fp);
            if (rd > 0) {
                pbuf[rd] = 0;
                /* If playerprefs specifies english */
                if (strstr(pbuf, "English") || strstr(pbuf, "en-US") || strstr(pbuf, ">en<")) {
                    return 0;
                }
                /* If playerprefs specifies chinese */
                if (strstr(pbuf, "zh-Hans") || strstr(pbuf, "zh-CN") || strstr(pbuf, "zh_CN") ||
                    strstr(pbuf, "Chinese") || strstr(pbuf, "chinese") || strstr(pbuf, ">zh<") ||
                    strstr(pbuf, "chinesesimplified")) {
                    return 1;
                }
            }
        }
    }
    /* 4. Android System Locale (e.g. zh-Hans-CN, zh-CN) */
    char prop[PROP_VALUE_MAX] = {0};
    if (__system_property_get("persist.sys.locale", prop) > 0) {
        if (!strncasecmp(prop, "zh", 2)) return 1;
    }
    if (__system_property_get("ro.product.locale", prop) > 0) {
        if (!strncasecmp(prop, "zh", 2)) return 1;
    }
    if (__system_property_get("persist.sys.language", prop) > 0) {
        if (!strncasecmp(prop, "zh", 2)) return 1;
    }
    /* 5. Environment variables */
    const char *lang_env = getenv("LANG");
    if (lang_env && !strncasecmp(lang_env, "zh", 2)) return 1;

    return 0;
}

int g_is_chinese_lang = 1;

static int detect_and_store_lang(const char *headers, const char *query) {
    g_is_chinese_lang = detect_chinese_language(headers, query);
    return g_is_chinese_lang;
}

static const unsigned char *dynamic(const char *headers, const char *method, const char *p, const char *query, const char *body, size_t bn, Out *o, size_t *outn) {
#ifdef TFTF_AUTOTEST
    if (strstr(p, "/__autotest/ping")) {
        char buf[128];
        snprintf(buf, sizeof(buf), "{\"ok\":true,\"ready\":%s}", autotest_is_ready() ? "true" : "false");
        if (out_add(o, buf, strlen(buf))) {
            *outn = o->n;
            return o->p;
        }
    }
    if (strstr(p, "/__autotest/run")) {
        int rc = autotest_run_scenario_json(body, bn);
        const char *resp = (rc == 0) ? "{\"ok\":true}" : "{\"ok\":false}";
        *outn = strlen(resp);
        return (const unsigned char*)resp;
    }
    if (strstr(p, "/__autotest/scenario")) {
        if (!ci_equal(method, "GET")) {
            int rc = autotest_set_scenario_json(body, bn);
            const char *resp = (rc == 0) ? "{\"ok\":true}" : "{\"ok\":false}";
            *outn = strlen(resp);
            return (const unsigned char*)resp;
        }
        if (out_reserve(o, 8192)) {
            size_t len = autotest_get_scenario_json((char*)o->p, 8192);
            o->n = len;
            *outn = len;
            return o->p;
        }
    }
    if (strstr(p, "/__autotest/log")) {
        if (out_reserve(o, 128 * 1024)) {
            size_t len = autotest_get_logs((char*)o->p, 128 * 1024);
            o->n = len;
            *outn = len;
            return o->p;
        }
    }
    if (strstr(p, "/__autotest/reset")) {
        autotest_log_clear();
        const char *resp = "{\"ok\":true}";
        *outn = strlen(resp);
        return (const unsigned char*)resp;
    }
#endif
    /* PVP Arena endpoints */
    const unsigned char *pvp_resp = handle_pvp_request(method, p, body, bn, outn);
    if (pvp_resp) {
        if (out_add(o, pvp_resp, *outn)) {
            *outn = o->n;
            return o->p;
        }
        return pvp_resp;
    }

    char key[256], tid[64]="", bid[64]="", mid[64], qid[64]; const unsigned char *v; size_t n; const char *end=body+bn;
    if(strstr(p,"/quests/quest-list")) {
        g_current_is_10x_challenge = 0;
        g_matrix_war_active = 0;
        g_matrix_war_team_set = 0;
        g_active_quest_id[0] = 0;
        g_picnic_quest_active = 0;
        g_quest_state.is_leisure = 1;
        g_quest_state.qid[0] = 0;
        g_quest_state.pending_battle_active = 0;
        int is_zh = detect_and_store_lang(headers, query);
        v = lookup(is_zh ? "@questlist:zh" : "@questlist:en", outn);
        if(v) return v;
        v = lookup("GET /quests/quest-list", outn);
        if(v) return v;
    }
    if(strstr(p, "/quests/quest-progression")) {
        static const unsigned char prog_resp[] =
            "{\"error\":null,\"result\":{"
              "\"Story\":{"
                "\"1.1.1\":{\"unlocked\":true,\"completed\":true,\"mastered\":true,\"visibleClearedCount\":5}"
              "},"
              "\"Event\":{"
                "\"1.1.2\":{\"unlocked\":true,\"completed\":true,\"mastered\":true,\"visibleClearedCount\":5},"
                "\"1.1.3\":{\"unlocked\":true,\"completed\":true,\"mastered\":true,\"visibleClearedCount\":5},"
                "\"1.1.4\":{\"unlocked\":true,\"completed\":true,\"mastered\":true,\"visibleClearedCount\":5},"
                "\"1.1.5\":{\"unlocked\":true,\"completed\":true,\"mastered\":true,\"visibleClearedCount\":5},"
                "\"1.1.6\":{\"unlocked\":true,\"completed\":true,\"mastered\":true,\"visibleClearedCount\":5},"
                "\"1.1.7\":{\"unlocked\":true,\"completed\":true,\"mastered\":true,\"visibleClearedCount\":5},"
                "\"1.1.8\":{\"unlocked\":true,\"completed\":true,\"mastered\":true,\"visibleClearedCount\":5}"
              "}"
            "}}";
        *outn = sizeof(prog_resp) - 1;
        logmsg("HTTP: handled /quests/quest-progression (%zu bytes)", *outn);
        return prog_resp;
    }

    /* 0. Launcher Menu API & Web UI */
    if(strstr(p, "/launcher/save") && !ci_equal(method, "GET")) {
        const char *save_paths[] = {
            "/data/data/com.kabam.bigrobot/files/user_settings.json",
            "/sdcard/Android/data/com.kabam.bigrobot/files/user_settings.json",
            NULL
        };
        for (int sp = 0; save_paths[sp]; sp++) {
            FILE *sf = fopen(save_paths[sp], "wb");
            if (sf) {
                fwrite(body, 1, bn, sf);
                fclose(sf);
            }
        }
        load_user_settings();
        const char *resp = "{\"ok\":true}";
        *outn = strlen(resp);
        return (const unsigned char*)resp;
    }
    if(strstr(p, "/launcher")) {
        const char *lpaths[] = {
            "/sdcard/Android/data/com.kabam.bigrobot/files/launcher_menu.html",
            "/data/data/com.kabam.bigrobot/files/launcher_menu.html",
            NULL
        };
        for (int lp = 0; lpaths[lp]; lp++) {
            FILE *lf = fopen(lpaths[lp], "rb");
            if (lf) {
                fseek(lf, 0, SEEK_END);
                long fsz = ftell(lf);
                fseek(lf, 0, SEEK_SET);
                if (fsz > 0 && fsz < 2 * 1024 * 1024) {
                    if (out_reserve(o, (size_t)fsz)) {
                        fread(o->p, 1, (size_t)fsz, lf);
                        fclose(lf);
                        o->n = (size_t)fsz;
                        *outn = o->n;
                        return o->p;
                    }
                }
                fclose(lf);
            }
        }
    }

    /* 1. /auth/login with custom commander name */
    if(has_suffix(p,"/auth/login")) {
        load_user_settings();
        v = lookup("POST /auth/login", &n);
        if (v) return replace_commander_name(v, n, o, outn);
    }
    /* Language-adaptive getLoginData */
    if(has_suffix(p,"/bcg/getLoginData")) {
        int is_zh = detect_chinese_language(headers, query);
        v = lookup(is_zh ? "@logindata:zh" : "@logindata:en", outn);
        if(v) return v;
        v = lookup("GET /bcg/getLoginData", outn);
        if(v) return v;
    }
    /* This ordering deliberately mirrors fakeserver.H._dynamic. */
    if(has_suffix(p,"/bcg/getUserData")) { Team team, raid_team; Out saved={0},active={0}; TemplateArg args[2];
        int have_raid = resolve_raid_team(&raid_team);
        v=lookup("@userdata:template",&n);if(!v||!resolve_team(&team)||!(have_raid ? render_steam_user_data(&saved,&team,&raid_team) : render_steam(&saved,&team))||!render_ateam(&active,&team)){free(saved.p);free(active.p);return NULL;}
        args[0]=(TemplateArg){"%STEAM%",saved.p,saved.n};args[1]=(TemplateArg){"%ATEAM%",active.p,active.n};
        if(!out_template_args(o,v,n,args,2)){free(saved.p);free(active.p);return NULL;}free(saved.p);free(active.p);*outn=o->n;return o->p;
    }
    if(has_suffix(p,"/autorefresh/grouprefresh")) { int mission=0; const char *x=query; while(x&&*x){const char*e=strchr(x,'&');const char*eq=strchr(x,'=');size_t nl;if(!e)e=x+strlen(x);if(eq&&eq<e){nl=(size_t)(eq-x);if(nl>=12&&!memcmp(x,"groups.",7)&&nl>=5&&!memcmp(eq-5,".name",5)&&(size_t)(e-eq-1)==14&&!memcmp(eq+1,"missionsconfig",14))mission=1;}x=*e?e+1:NULL;} return lookup(mission?"@grouprefresh:missionsconfig":"@grouprefresh:",outn); }
    if(strstr(p, "/matches/resolve-match")) {
        const char *body_str = (const char*)body;
        size_t body_len_actual = (size_t)(end - body);
        logmsg("HTTP_RESOLVE_MATCH: path='%s' body_len=%zu body='%.500s'", p, body_len_actual, body_str ? body_str : "");

        float p0 = g_p0_last_hp;
        float p1 = g_p1_last_hp;
        float max0 = g_p0_max_hp;
        float max1 = g_p1_max_hp;

        int player_won = 0;
        if (body_str) {
            if (strstr(body_str, "\"WON\"") || strstr(body_str, "\"winner\":0") || strstr(body_str, "\"isWin\":true") || strstr(body_str, "\"win\"")) {
                player_won = 1;
            } else if (strstr(body_str, "\"LOST\"") || strstr(body_str, "\"winner\":1") || strstr(body_str, "\"isWin\":false") || strstr(body_str, "\"lose\"")) {
                player_won = 0;
            } else {
                if (p0 > 0.0f && p1 <= 0.0f) player_won = 1;
                else if (p0 <= 0.0f) player_won = 0;
                else {
                    float r0 = (max0 > 0.0f) ? (p0 / max0) : 0.0f;
                    float r1 = (max1 > 0.0f) ? (p1 / max1) : 0.0f;
                    player_won = (r0 >= r1);
                }
            }
        } else {
            if (p0 > 0.0f && p1 <= 0.0f) player_won = 1;
            else if (p0 <= 0.0f) player_won = 0;
            else {
                float r0 = (max0 > 0.0f) ? (p0 / max0) : 0.0f;
                float r1 = (max1 > 0.0f) ? (p1 / max1) : 0.0f;
                player_won = (r0 >= r1);
            }
        }

        float p0_ratio = -1.0f;
        if (body_str) {
            const char *p0_sec = strstr(body_str, "player_0_stats");
            if (p0_sec) {
                const char *hp_rem = strstr(p0_sec, "\"hp_remaining\":");
                const char *hp_max = strstr(p0_sec, "\"hp_max\":");
                const char *hp_pct = strstr(p0_sec, "\"hp_percent\":");
                if (hp_rem && hp_max) {
                    float rem = (float)atof(hp_rem + 15);
                    float mval = (float)atof(hp_max + 9);
                    if (mval > 0.0f) p0_ratio = rem / mval;
                } else if (hp_pct) {
                    float pct = (float)atof(hp_pct + 13);
                    if (pct > 1.0f) pct /= 100.0f;
                    if (pct >= 0.0f) p0_ratio = pct;
                }
            }
        }
        if (p0_ratio < 0.0f) {
            if (max0 > 0.0f && p0 > 0.0f) p0_ratio = (p0 / max0);
            else p0_ratio = player_won ? 0.75f : 0.0f;
        }
        float p1_ratio = -1.0f;
        if (body_str) {
            const char *p1_sec = strstr(body_str, "player_1_stats");
            if (p1_sec) {
                const char *hp_rem = strstr(p1_sec, "\"hp_remaining\":");
                const char *hp_max = strstr(p1_sec, "\"hp_max\":");
                const char *hp_pct = strstr(p1_sec, "\"hp_percent\":");
                if (hp_rem && hp_max) {
                    float rem = (float)atof(hp_rem + 15);
                    float mval = (float)atof(hp_max + 9);
                    if (mval > 0.0f) p1_ratio = rem / mval;
                } else if (hp_pct) {
                    float pct = (float)atof(hp_pct + 13);
                    if (pct > 1.0f) pct /= 100.0f;
                    if (pct >= 0.0f) p1_ratio = pct;
                }
            }
        }
        if (p1_ratio < 0.0f) {
            if (max1 > 0.0f && p1 > 0.0f) p1_ratio = (p1 / max1);
            else p1_ratio = player_won ? 0.0f : 1.0f;
        }
        if (!player_won && p1_ratio <= 0.0f) p1_ratio = 0.05f;
        if (p1_ratio > 1.0f) p1_ratio = 1.0f;

        char active_hero[64] = {0};
        const char *p0_stats = json_value(body_str, end, "player_0_stats");
        const char *p0_stats_end = json_object_end(p0_stats, end);
        if (p0_stats && p0_stats_end) {
            json_string(p0_stats, p0_stats_end, "char", active_hero, sizeof(active_hero));
        }
        const char *fighter_bid = (active_hero[0] && strcmp(active_hero, "<null>") != 0) ? active_hero : g_p0_bot_id;

        logmsg("RESOLVE_MATCH: hero='%s' (from_p0='%s', p0_bot='%s') p0=%.1f/%.1f (ratio=%.2f), p1=%.1f/%.1f (ratio=%.2f) -> player_won=%d",
               fighter_bid, active_hero, g_p0_bot_id, p0, max0, p0_ratio, p1, max1, p1_ratio, player_won);

        tftf_quest_on_combat_ended(fighter_bid, player_won, p0_ratio, p1_ratio);

        Team team;
        Out qteam = {0};
        if (resolve_team(&team)) {
            // Only let the player's fighter update team bot health (upstream cd36bcbda0c58d9fd2a0074edc4191979707599e).
            // Never check player_1_stats: prevents an enemy sharing a team bot's blueprint from zeroing that bot's health!
            if (!g_quest_state.is_leisure) {
                for (int h = 0; h < team.count && h < 5; h++) {
                    float hp = hero_health_in_report(body_str, end, team.bid[h]);
                    if (hp >= 0.0f) {
                        if (player_won && hp <= 0.0f) hp = 0.05f;
                        g_quest_state.hero_hp[h] = hp;
                        logmsg("QUEST_HEALTH: Updated hero[%d] '%s' HP=%.2f strictly from player_0_stats",
                               h, team.bid[h], hp);
                    }
                }
            }
            if (strcmp(g_quest_state.qid, "1.1.5") == 0) {
                team.count = 1;
                snprintf(team.bid[0], sizeof team.bid[0], "rodimusprime_gs_mp09");
            } else if (strcmp(g_quest_state.qid, "1.1.6") == 0) {
                if (team.count > 1) team.count = 1;
            } else if (strcmp(g_quest_state.qid, "raid_base") == 0) {
                if (team.count > 3) team.count = 3;
            }
            if (render_qteam(&qteam, &team)) {
            int cx = g_quest_state.pending_battle_x;
            int cy = g_quest_state.pending_battle_y;
            if (!g_quest_state.pending_battle_active && !cx && !cy) {
                pthread_mutex_lock(&g_pos_lock);
                for (int i = 0; i < 16; i++) {
                    if (!strcmp(g_pos[i].qid, g_quest_state.qid)) {
                        cx = g_pos[i].x;
                        cy = g_pos[i].y;
                        break;
                    }
                }
                pthread_mutex_unlock(&g_pos_lock);
            }
            char results_buf[4096];
            int rlen = 0;
            if (player_won) {
                g_quest_state.pending_battle_active = 0;
                if (g_quest_state.is_final_boss) {
                    char kvictory[64];
                    snprintf(kvictory, sizeof kvictory, "@quest:victory:%s", g_quest_state.qid[0] ? g_quest_state.qid : "1.1.1");
                    size_t nvic = 0;
                    const void *vvic = lookup(kvictory, &nvic);
                    if (vvic && nvic > 0) {
                        rlen = snprintf(results_buf, sizeof results_buf,
                            "[{\"action\":{\"battlecomplete\":{\"x\":%d,\"y\":%d}},\"redeems\":[]},%.*s]",
                            cx, cy, (int)nvic, (const char*)vvic);
                    } else {
                        rlen = snprintf(results_buf, sizeof results_buf,
                            "[{\"action\":{\"battlecomplete\":{\"x\":%d,\"y\":%d}},\"redeems\":[]},"
                            "{\"action\":{\"questcomplete\":{\"x\":%d,\"y\":%d,\"isFinalBoss\":true}},"
                            "\"newlyCompleted\":true,\"newlyMastered\":true,\"previouslyMastered\":false,"
                            "\"visibleClearedCount\":5,\"visibleWalkableCount\":5,"
                            "\"firstResults\":[{\"type\":\"hevl\",\"data\":\"catalyst_brawler_t3\",\"quantity\":1},"
                            "{\"type\":\"hevl\",\"data\":\"catalyst_scout_t3\",\"quantity\":1},"
                            "{\"type\":\"hevl\",\"data\":\"catalyst_tactician_t3\",\"quantity\":1},"
                            "{\"type\":\"hevl\",\"data\":\"catalyst_demolition_t3\",\"quantity\":1},"
                            "{\"type\":\"hevl\",\"data\":\"catalyst_tech_t3\",\"quantity\":1},"
                            "{\"type\":\"hevl\",\"data\":\"catalyst_warrior_t3\",\"quantity\":1}],"
                            "\"replayResults\":[{\"type\":\"hevl\",\"data\":\"catalyst_brawler_t3\",\"quantity\":1},"
                            "{\"type\":\"hevl\",\"data\":\"catalyst_scout_t3\",\"quantity\":1},"
                            "{\"type\":\"hevl\",\"data\":\"catalyst_tactician_t3\",\"quantity\":1},"
                            "{\"type\":\"hevl\",\"data\":\"catalyst_demolition_t3\",\"quantity\":1},"
                            "{\"type\":\"hevl\",\"data\":\"catalyst_tech_t3\",\"quantity\":1},"
                            "{\"type\":\"hevl\",\"data\":\"catalyst_warrior_t3\",\"quantity\":1}],"
                            "\"masteryResults\":[{\"type\":\"res\",\"data\":\"hc\",\"quantity\":50}]}]",
                            cx, cy, cx, cy);
                    }
                } else {
                    rlen = snprintf(results_buf, sizeof results_buf,
                        "[{\"action\":{\"battlecomplete\":{\"x\":%d,\"y\":%d}},\"redeems\":[]}]",
                        cx, cy);
                }
            } else {
                rlen = snprintf(results_buf, sizeof results_buf, "[]");
            }
            if (rlen >= (int)sizeof(results_buf)) {
                rlen = (int)sizeof(results_buf) - 1;
                results_buf[rlen] = 0;
            }

            int is_completed = (player_won && g_quest_state.is_final_boss);
            if (is_completed) {
                logmsg("QUEST_COMBAT: Quest completed! Triggering quest completion music handler.");
                native_on_quest_complete_music();
            }
            const char *comp_str = is_completed ? "true" : "false";
            char aid[64];
            if (strchr(g_quest_state.qid, '-')) {
                snprintf(aid, sizeof aid, "%s", g_quest_state.qid);
            } else {
                snprintf(aid, sizeof aid, "%s-0", g_quest_state.qid[0] ? g_quest_state.qid : "1.1.1");
            }
            const char *cur_qid = g_quest_state.qid[0] ? g_quest_state.qid : "1.1.1";

            o->n = 0;
            char sbuf[512];
            int slen;

            // 1. Result start & results
            OUT_ADD_STR(o, "{\"error\":null,\"result\":{\"results\":");
            out_add(o, results_buf, (size_t)rlen);

            // 2. Progression
            slen = snprintf(sbuf, sizeof sbuf,
                ",\"progression\":{\"currentPos\":{\"x\":%d,\"y\":%d},"
                "\"completed\":%s,\"mastered\":%s,"
                "\"users\":{\"1000000000001\":{\"currentPos\":{\"x\":%d,\"y\":%d},"
                "\"name\":\"Commander\",\"points\":0,\"strongestHero\":\"%s\",\"tag\":\"\",\"team\":",
                cx, cy, comp_str, comp_str, cx, cy, team.bid[0]);
            out_add(o, sbuf, (size_t)slen);
            out_add(o, qteam.p, qteam.n);

            // 3. TeamData
            slen = snprintf(sbuf, sizeof sbuf,
                "}}},\"teamData\":{\"aid\":\"%s\",\"type\":\"PvE\",\"modes\":[\"PvE\"],\"heroes\":", aid);
            out_add(o, sbuf, (size_t)slen);
            out_add(o, qteam.p, qteam.n);

            // 4. Async push event
            OUT_ADD_STR(o, ",\"expire\":0}},\"async\":[{\"component\":\"QuestsManager\",\"message\":\"match-resolved\",\"payload\":{");
            slen = snprintf(sbuf, sizeof sbuf,
                "\"qid\":\"%s\",\"battleId\":\"\",\"results\":", aid);
            out_add(o, sbuf, (size_t)slen);
            out_add(o, results_buf, (size_t)rlen);

            slen = snprintf(sbuf, sizeof sbuf,
                ",\"progression\":{\"currentPos\":{\"x\":%d,\"y\":%d},"
                "\"completed\":%s,\"mastered\":%s,"
                "\"users\":{\"1000000000001\":{\"currentPos\":{\"x\":%d,\"y\":%d},"
                "\"name\":\"Commander\",\"points\":0,\"strongestHero\":\"%s\",\"tag\":\"\",\"team\":",
                cx, cy, comp_str, comp_str, cx, cy, team.bid[0]);
            out_add(o, sbuf, (size_t)slen);
            out_add(o, qteam.p, qteam.n);

            slen = snprintf(sbuf, sizeof sbuf,
                "}}},\"teamData\":{\"aid\":\"%s\",\"type\":\"PvE\",\"modes\":[\"PvE\"],\"heroes\":", aid);
            out_add(o, sbuf, (size_t)slen);
            out_add(o, qteam.p, qteam.n);

            OUT_ADD_STR(o, ",\"expire\":0}}}");
            if (is_completed && strcmp(cur_qid, "raid_base") == 0) {
                OUT_ADD_STR(o, ",{\"component\":\"RaidManager\",\"message\":\"raid-end\",\"payload\":{"
                               "\"raidResult\":{\"_id\":\"raid_res_win\",\"qid\":\"raid_base-0\","
                               "\"category\":\"raid\",\"s\":\"c\",\"attacker\":\"1000000000001\","
                               "\"defender\":\"10002\",\"attackerWon\":true,"
                               "\"attackerRewards\":["
                               "{\"type\":\"res\",\"data\":\"mdl\",\"quantity\":15},"
                               "{\"type\":\"res\",\"data\":\"rc\",\"quantity\":150},"
                               "{\"type\":\"res\",\"data\":\"gold\",\"quantity\":10000}],"
                               "\"defenderRewards\":[{\"type\":\"res\",\"data\":\"mdl\",\"quantity\":0}],\"rewardsClaimed\":true,\"claimableRewards\":[],"
                               "\"startTime\":0,\"endTime\":0}}}");
            }
            OUT_ADD_STR(o, "]}");

            free(qteam.p);
            *outn = o->n;
            logmsg("HTTP_RESOLVE_MATCH: Emitted results (is_boss=%d, aid='%s', qid='%s'), progression & teamData with async push (%zu bytes)",
                   g_quest_state.is_final_boss, aid, g_quest_state.qid, *outn);
            logmsg("HTTP_RESOLVE_MATCH_TAIL: %.150s", (const char*)(o->p + (*outn > 150 ? *outn - 150 : 0)));
            return o->p;
            }
        }

        static const unsigned char match_ok[] = "{\"error\":null,\"result\":{}}";
        *outn = strlen((const char*)match_ok);
        return match_ok;
    }
    if(strstr(p, "/matches/find-match")) {
        load_base_defenders();
        generate_random_raid_opponents();
        const char *top_b = g_base_defender_slots[0].boss_id[0] ? g_base_defender_slots[0].boss_id : "megatron_gs_leader2015";
        const char *top_t = g_base_defender_slots[0].tower_id[0] ? g_base_defender_slots[0].tower_id : "mods_primemodule_01";
        const char *longxin_mod = s_longxin_mods[0][0] ? s_longxin_mods[0] : "mods_primemodule_01";
        const char *thirteen_b = s_thirteen_bots[0][0] ? s_thirteen_bots[0] : "megatronus_gs_kabam";
        const char *thirteen_t = s_thirteen_mods[0][0] ? s_thirteen_mods[0] : "mods_harmaccelerator_01";
        static char find_match_buf[4096];
        long now = (long)time(NULL);
        long expiry = now + 1800;
        int len = snprintf(find_match_buf, sizeof(find_match_buf),
            "{\"error\":null,\"result\":{"
                "\"matchID\":\"raid_match_%ld\","
                "\"expiry\":%ld,"
                "\"matches\":["
                    "{"
                        "\"uid\":10001,"
                        "\"n\":\"龙欣\","
                        "\"t\":\"塞伯坦之魂\","
                        "\"s\":1200,"
                        "\"sd\":35,"
                        "\"rc\":1200,"
                        "\"bs\":6500,"
                        "\"td\":\"sharkticon_gs_kabam\","
                        "\"tt\":\"%s\","
                        "\"pi\":3200,"
                        "\"layout\":{\"type\":\"userBase\",\"category\":\"base\",\"id\":\"base_10001\",\"hash\":\"bm_10001\"}"
                    "},"
                    "{"
                        "\"uid\":10002,"
                        "\"n\":\"我的基地\","
                        "\"t\":\"重生\","
                        "\"s\":1500,"
                        "\"sd\":45,"
                        "\"rc\":1600,"
                        "\"bs\":8500,"
                        "\"td\":\"%s\","
                        "\"tt\":\"%s\","
                        "\"pi\":4200,"
                        "\"layout\":{\"type\":\"userBase\",\"category\":\"base\",\"id\":\"base_10002\",\"hash\":\"bm_10002\"}"
                    "},"
                    "{"
                        "\"uid\":10003,"
                        "\"n\":\"十三元祖随机\","
                        "\"t\":\"塞伯坦联盟\","
                        "\"s\":1800,"
                        "\"sd\":55,"
                        "\"rc\":2000,"
                        "\"bs\":10500,"
                        "\"td\":\"%s\","
                        "\"tt\":\"%s\","
                        "\"pi\":5200,"
                        "\"layout\":{\"type\":\"userBase\",\"category\":\"base\",\"id\":\"base_10003\",\"hash\":\"bm_10003\"}"
                    "}"
                "]"
            "}}",
            now, expiry, longxin_mod, top_b, top_t, thirteen_b, thirteen_t
        );
        *outn = (size_t)len;
        logmsg("FIND_MATCH: handled %s -> expiry=%ld top_b=%s", p, expiry, top_b);
        return (const unsigned char*)find_match_buf;
    }
    if(strstr(p, "/matches/activate-match")) {
        if (body && bn > 0) {
            int midx = json_int(body, end, "midx", -1);
            if (midx == 0) {
                g_selected_raid_opponent = 0;
            } else if (midx == 1) {
                g_selected_raid_opponent = 1;
            } else if (midx == 2) {
                g_selected_raid_opponent = 2;
            }
            logmsg("ACTIVATE_MATCH: parsed midx=%d -> g_selected_raid_opponent=%d", midx, g_selected_raid_opponent);
        }
        if(strstr(p, "fight")) {
            static const unsigned char fight_match_ok[] = "{\"error\":null,\"result\":{\"matchID\":\"quests_fight_match_1\",\"matchId\":\"quests_fight_match_1\",\"status\":\"active\",\"timeout\":180,\"matchTimeout\":180,\"matchAttributes\":{}}}";
            *outn = strlen((const char*)fight_match_ok);
            logmsg("ACTIVATE_MATCH: fight match ok -> %s (with matchID/matchTimeout)", p);
            return fight_match_ok;
        }
        Team team;
        int have_team = resolve_raid_team(&team);
        pthread_mutex_lock(&g_pos_lock);
        snprintf(g_active_quest_id, sizeof g_active_quest_id, "raid_base");
        snprintf(g_quest_state.qid, sizeof g_quest_state.qid, "raid_base");
        g_quest_state.is_leisure = 0;
        g_quest_state.is_final_boss = 0;
        g_quest_state.pending_battle_active = 0;
        g_quest_state.pending_battle_x = 0;
        g_quest_state.pending_battle_y = 0;
        g_quest_state.pending_enemy_hp_ratio = 1.0f;
        for (int i = 0; i < 5; i++) {
            g_quest_state.hero_hp[i] = 1.0f;
            g_quest_state.hero_bid[i][0] = 0;
        }
        if (have_team) {
            for (int h = 0; h < team.count && h < 5; h++) {
                snprintf(g_quest_state.hero_bid[h], sizeof(g_quest_state.hero_bid[h]), "%s", team.bid[h]);
            }
        }
        int slot = -1;
        for (int i = 0; i < 16; i++) {
            if (!strcmp(g_pos[i].qid, "raid_base") || !g_pos[i].qid[0]) {
                slot = i;
                break;
            }
        }
        if (slot >= 0) {
            snprintf(g_pos[slot].qid, sizeof g_pos[slot].qid, "raid_base");
            g_pos[slot].x = 25;
            g_pos[slot].y = 44;
        }
        pthread_mutex_unlock(&g_pos_lock);

        const void *v = lookup("@matches:activate_raid", outn);
        if (v) {
            TemplateArg rargs[32];
            int rc = get_raid_template_args(rargs, 32);
            v = template_spaced(o, (const unsigned char*)v, *outn, rargs, rc, outn);
            logmsg("ACTIVATE_MATCH: returned dynamic @matches:activate_raid (%zu bytes)", *outn);
            return (const unsigned char*)v;
        }
        static const unsigned char match_ok[] = "{\"error\":null,\"result\":{}}";
        *outn = strlen((const char*)match_ok);
        return match_ok;
    }
    if(strstr(p, "/matches/match-loaded") || strstr(p, "/pvp/match-loaded")) {
        static const unsigned char match_loaded_ok[] = "{\"error\":null,\"result\":{}}";
        *outn = strlen((const char*)match_loaded_ok);
        logmsg("MATCH_LOADED: ok -> %s", p);
        return match_loaded_ok;
    }
    if(strstr(p, "/quests/quest-reset-battle-timeout")) {
        static const unsigned char reset_timeout_ok[] = "{\"error\":null,\"result\":{\"battleLockExpiry\":2000000000,\"timeout\":180}}";
        *outn = strlen((const char*)reset_timeout_ok);
        logmsg("RESET_BATTLE_TIMEOUT: ok -> %s", p);
        return reset_timeout_ok;
    }
    if(strstr(p, "/quests/quest-unlock-battle")) {
        static const unsigned char unlock_battle_ok[] = "{\"error\":null,\"result\":{}}";
        *outn = strlen((const char*)unlock_battle_ok);
        logmsg("UNLOCK_BATTLE: ok -> %s", p);
        return unlock_battle_ok;
    }
    if(strstr(p,"/base/active")) {
        g_quest_state.is_leisure = 1;
        g_quest_state.is_final_boss = 0;
        g_matrix_war_active = 0;
        g_matrix_war_team_set = 0;
        g_active_quest_id[0] = 0;
        g_picnic_quest_active = 0;
        g_quest_state.qid[0] = 0;
        g_current_is_10x_challenge = 0;
        snprintf(key,sizeof key,"%s /base/active",method);
        v=lookup(key,outn);
        if(!v) v=lookup("GET /base/active",outn);
        if(v && *outn > 0) {
            return inject_slots_into_base_active(v, *outn, o, outn);
        }
        return v;
    }
    if(strstr(p, "/base/claim")) {
        static const unsigned char claim_resp[] = "{\"error\":null,\"result\":{\"redeemers\":[]},\"redeemers\":[]}";
        *outn = strlen((const char*)claim_resp);
        logmsg("BASE_CLAIM: intercepted -> skip claim, open edit popup");
        return claim_resp;
    }
    if(strstr(p,"/base/place") || strstr(p,"/base/swap") || strstr(p,"/base/remove")) {
        return handle_base_action(p, o, outn);
    }
    if(strstr(p,"/base/sell")) {
        static const unsigned char base_action_ok[] = "{\"error\":null,\"result\":{\"success\":true}}";
        *outn = strlen((const char*)base_action_ok);
        return base_action_ok;
    }
    if(has_suffix(p,"/tutorial/start-tutorial")||has_suffix(p,"/tutorial/start-branch")||has_suffix(p,"/tutorial/early-start-branch")||has_suffix(p,"/tutorial/complete-tutorial")) {
        if(!json_string(body,end,"tid",tid,sizeof tid))if(!json_string(body,end,"tutorialId",tid,sizeof tid))json_string(body,end,"id",tid,sizeof tid);
        if(!safe_id(tid)) return NULL;
        if(!json_string(body,end,"bid",bid,sizeof bid)) json_string(body,end,"branchId",bid,sizeof bid);
        if(!safe_id(bid)) bid[0]=0;
        v=lookup("@tutorial:blocked",&n);if(v&&list_has(v,n,tid))return lookup("@tutorial:error",outn);
        v=lookup("@tutorial:live",&n); if(v&&list_has(v,n,tid)&&!has_suffix(p,"/tutorial/complete-tutorial")) v=lookup(bid[0]?"@tutorial:started":"@tutorial:started-nobid",&n); else v=lookup(bid[0]?"@tutorial:completed":"@tutorial:completed-nobid",&n);
        if(!v||!out_template(o,v,n,"%TID%",tid,"%BID%",bid)) return NULL;
        *outn=o->n;
        return o->p;
    }
    if(strstr(p,"/bcg/getBaseHeroData")) {
        logmsg("getBaseHeroData req: %.300s", body);
        const char *a=strstr(body,"\"heroes\""); const char *arr=a?strchr(a,'['):NULL; const char *q=arr?arr+1:NULL; v=lookup("@herodata:open",&n);if(!v||!out_add(o,v,n))return NULL;
        int first=1; while(q&&q<end){const char *open=strchr(q,'{'),*close;int depth=0;if(!open||open>=end)break;close=open;do{if(*close=='{')depth++;else if(*close=='}')depth--;close++;}while(close<end&&depth);if(depth)break;char hb[64]="", hk[200], sig[32];int rank=json_int(open,close,"rank",1),level=json_int(open,close,"level",1),sl=json_int(open,close,"sig_lvl",0);if(!rank)rank=1;if(!level)level=1;if(!json_string(open,close,"bid",hb,sizeof hb))if(!json_string(open,close,"character",hb,sizeof hb))json_string(open,close,"id",hb,sizeof hb);
            if(!strcmp(hb,"starscream_gs")) strcpy(hb,"starscream_ghost_gs");
            snprintf(hk,sizeof hk,"@hero:%s:%d:%d",hb,rank,level);v=lookup(hk,&n);
            if(!v){snprintf(hk,sizeof hk,"@hero:%s:1:1",hb);v=lookup(hk,&n);}
            int is_wildcard=0;
            if(!v){v=lookup("@hero:*:1:1",&n);is_wildcard=1;}
            logmsg("getBaseHeroData: hero=%s rank=%d lvl=%d lookup=%s%s", hb, rank, level, v ? "OK" : "NULL", is_wildcard ? " (wildcard)" : "");
            if(v){
                snprintf(sig,sizeof sig,"%d",sl);
                if(!first&&!out_add(o,",",1))return NULL;
                if(is_wildcard) {
                    if(!out_template(o,v,n,"%SIG%",sig,"__unknown_bid__",hb))return NULL;
                } else {
                    if(!out_hero_detail(o,v,n,sig,g_current_is_10x_challenge))return NULL;
                }
                first=0;
                if(!is_wildcard){
                    const char *alt_sig = (sl == 0) ? "100" : "0";
                    if(!out_add(o,",",1))return NULL;
                    if(!out_hero_detail(o,v,n,alt_sig,g_current_is_10x_challenge))return NULL;

                    if(!(rank==5 && level==50)){
                        char hk50[200];size_t n50=0;snprintf(hk50,sizeof hk50,"@hero:%s:5:50",hb);
                        const unsigned char *v50=lookup(hk50,&n50);
                        if(v50){
                            if(!out_add(o,",",1))return NULL;
                            if(!out_hero_detail(o,v50,n50,"100",g_current_is_10x_challenge))return NULL;
                            if(!out_add(o,",",1))return NULL;
                            if(!out_hero_detail(o,v50,n50,"0",g_current_is_10x_challenge))return NULL;
                            logmsg("getBaseHeroData: also emitted 5:50 (sig 100 & 0) for %s", hb);
                        }
                    }
                    if(!(rank==6 && level==60)){
                        char hk60[200];size_t n60=0;snprintf(hk60,sizeof hk60,"@hero:%s:6:60",hb);
                        const unsigned char *v60=lookup(hk60,&n60);
                        if(v60){
                            if(!out_add(o,",",1))return NULL;
                            if(!out_hero_detail(o,v60,n60,"100",g_current_is_10x_challenge))return NULL;
                            if(!out_add(o,",",1))return NULL;
                            if(!out_hero_detail(o,v60,n60,"0",g_current_is_10x_challenge))return NULL;
                            logmsg("getBaseHeroData: also emitted 6:60 (sig 100 & 0) for %s", hb);
                        }
                    }
                    if(!(rank==4 && level==40)){
                        char hk40[200];size_t n40=0;snprintf(hk40,sizeof hk40,"@hero:%s:4:40",hb);
                        const unsigned char *v40=lookup(hk40,&n40);
                        if(v40){
                            if(!out_add(o,",",1))return NULL;
                            if(!out_hero_detail(o,v40,n40,"100",g_current_is_10x_challenge))return NULL;
                            if(!out_add(o,",",1))return NULL;
                            if(!out_hero_detail(o,v40,n40,"0",g_current_is_10x_challenge))return NULL;
                            logmsg("getBaseHeroData: also emitted 4:40 (sig 100 & 0) for %s", hb);
                        }
                    }
                }
            }q=close;}
        v=lookup("@herodata:close",&n);if(!v||!out_add(o,v,n))return NULL; Out compact=*o; o->p=NULL;o->n=o->cap=0; v=json_default_spaces(compact.p,compact.n,o,outn);free(compact.p);logmsg("getBaseHeroData reply (%zu bytes): %.300s", *outn, (const char*)v);return v;
    }
    if(strstr(p, "/bcg/getHeroXPCurve")) {
        static const unsigned char xp_resp[] =
            "{\"error\":null,\"result\":["
            "0,100,120,140,160,180,200,220,240,260,300,"
            "350,400,450,500,550,600,650,700,750,800,"
            "900,1000,1100,1200,1300,1400,1500,1600,1700,1800,"
            "2000,2200,2400,2600,2800,3000,3200,3400,3600,3800,"
            "4000,4300,4600,4900,5200,5500,5800,6100,6500,7000"
            "]}";
        *outn = strlen((const char*)xp_resp);
        logmsg("BCG: handled /bcg/getHeroXPCurve (51 levels)");
        return xp_resp;
    }
    if(strstr(p, "/bcg/upgrade-hero") || strstr(p, "/bcg/upgradeHero")) {
        char hero_bid[64] = "shockwave_gs";
        if (body && end > body) {
            json_string(body, end, "hero", hero_bid, sizeof(hero_bid));
        }
        int ore_count = 0;
        const char *scan = body;
        while (scan && scan < end) {
            const char *found = strstr(scan, "ore_");
            if (!found || found >= end) break;
            ore_count++;
            scan = found + 4;
        }
        if (ore_count <= 0) ore_count = 1;

        int cur_lvl = get_hero_level(hero_bid, 10);
        int new_lvl = cur_lvl + ore_count;
        if (new_lvl > 60) new_lvl = 60;
        set_hero_level(hero_bid, new_lvl, 6);

        int hp = 30000 + new_lvl * 500;
        int atk = 1500 + new_lvl * 30;
        int base_hp_rat = (int)(hp * 0.075f + 0.999f);
        int base_atk_rat = atk;
        int r_hp = base_hp_rat + (int)(base_hp_rat * 0.16118f + 0.999f);
        int r_atk = base_atk_rat + (int)(base_atk_rat * 0.16118f + 0.999f);
        int rating = r_hp + r_atk;

        logmsg("BCG: upgrade-hero hero=%s old_lvl=%d new_lvl=%d (ores=%d)",
               hero_bid, cur_lvl, new_lvl, ore_count);

        char resp_buf[2048];
        int rlen = snprintf(resp_buf, sizeof(resp_buf),
            "{\"error\":null,\"result\":{"
              "\"userData\":{\"blueprintsMax\":500},"
              "\"updates\":{"
                "\"heroes\":[{"
                  "\"entity_type\":\"bot\",\"bid\":\"%s\","
                  "\"rank\":6,\"level\":%d,\"sig_lvl\":100,"
                  "\"s\":5,\"rarity\":5,\"star\":5,\"faction\":\"decepticon\","
                  "\"required_xp\":0,\"max_xp\":100,"
                  "\"stamina\":100,\"stamina_ts\":0,\"stamina_full_ts\":0,\"stt\":\"\","
                  "\"max_hp\":%d,\"attack\":%d,\"rating\":%d,"
                  "\"rating_attack\":%d,\"rating_hp\":%d,"
                  "\"rating_attack_base\":%d,\"rating_hp_base\":%d,"
                  "\"special_attacks\":3,\"pvpb\":{},\"exc\":{},"
                  "\"mana_gain\":1.0,\"mana_start\":0,"
                  "\"flvl\":100,\"req_fxp\":0,\"max_fxp\":100,\"mfl\":100"
                "}],"
                "\"inventory\":{"
                  "\"bp\":{\"ore_generic_t5\":99,\"ore_brawler_t5\":99,\"ore_scout_t5\":99,\"ore_tactician_t5\":99,\"ore_demolition_t5\":99,\"ore_tech_t5\":99,\"ore_warrior_t5\":99},"
                  "\"max\":{\"ore_generic_t5\":500,\"ore_brawler_t5\":500,\"ore_scout_t5\":500,\"ore_tactician_t5\":500,\"ore_demolition_t5\":500,\"ore_tech_t5\":500,\"ore_warrior_t5\":500}"
                "},"
                "\"inventory.bp\":{"
                  "\"ore_generic_t5\":99,\"ore_brawler_t5\":99,\"ore_scout_t5\":99,\"ore_tactician_t5\":99,\"ore_demolition_t5\":99,\"ore_tech_t5\":99,\"ore_warrior_t5\":99"
                "},"
                "\"inventory.max\":{"
                  "\"ore_generic_t5\":500,\"ore_brawler_t5\":500,\"ore_scout_t5\":500,\"ore_tactician_t5\":500,\"ore_demolition_t5\":500,\"ore_tech_t5\":500,\"ore_warrior_t5\":500"
                "}"
              "},"
              "\"deletes\":{}"
            "}}",
            hero_bid, new_lvl,
            hp, atk, rating,
            r_atk, r_hp,
            base_atk_rat, base_hp_rat
        );
        if (rlen > 0 && out_add(o, resp_buf, (size_t)rlen)) {
            *outn = o->n;
            return o->p;
        }
        return NULL;
    }
    if (strstr(p, "/bcg/buy-stamina") || strstr(p, "/bcg/use-stamina-item")) {
        char hero_bid[64] = "";
        json_string(body, end, "hero", hero_bid, sizeof hero_bid);
        logmsg("BCG: buy-stamina hero=%s", hero_bid);
        size_t vn = 0;
        char hkey[96];
        snprintf(hkey, sizeof(hkey), "@savedteam:hero:%s", hero_bid);
        const unsigned char *hv = lookup(hkey, &vn);
        char resp_buf[2048];
        int rlen = 0;
        if (hv && vn > 0) {
            rlen = snprintf(resp_buf, sizeof(resp_buf),
                "{\"error\":null,\"result\":{\"updates\":{\"heroes\":[%.*s]}}}",
                (int)vn, hv);
        } else {
            rlen = snprintf(resp_buf, sizeof(resp_buf),
                "{\"error\":null,\"result\":{\"updates\":{\"heroes\":[{"
                "\"entity_type\":\"bot\",\"bid\":\"%s\",\"rank\":6,\"level\":60,\"sig_lvl\":100,"
                "\"stamina\":100,\"stamina_ts\":0,\"stamina_full_ts\":0,\"stt\":\"\","
                "\"max_hp\":2000,\"attack\":500,\"rating\":2000,\"rating_hp\":2000,\"rating_attack\":500,"
                "\"special_attacks\":3,\"pvpb\":{},\"exc\":{}"
                "}]}}}", hero_bid);
        }
        if (rlen > 0 && out_add(o, resp_buf, (size_t)rlen)) {
            *outn = o->n;
            return o->p;
        }
        return NULL;
    }
    if(strstr(p,"/quests/quest-detail/")) {
        snprintf(mid,sizeof mid,"%.63s",path_last(p));
        snprintf(g_active_quest_id, sizeof g_active_quest_id, "%s", mid);
        g_matrix_war_active = (strcmp(mid, "1.1.5") == 0);
        if (g_matrix_war_active) {
            g_matrix_war_team_set = 0;
            g_matrix_war_empty_team = 1;
            logmsg("MATRIX_WAR: quest-detail 1.1.5 -> armed empty_team flag!");
        } else {
            g_matrix_war_empty_team = 0;
        }
        g_picnic_quest_active = (strcmp(mid, "1.1.7") == 0);
        if (g_picnic_quest_active) {
            logmsg("PICNIC: quest-detail 1.1.7 -> activated Starscream's Picnic!");
        }
        g_current_is_10x_challenge=(strcmp(mid,"1.1.2")==0);
        int is_zh = detect_chinese_language(headers, query);
        char lkey[128];
        snprintf(lkey, sizeof lkey, "@questdetail:%s:%s", mid, is_zh ? "zh" : "en");
        v = lookup(lkey, &n);
        if(!v) { snprintf(key,sizeof key,"%s /quests/quest-detail/%s",method,mid); v=lookup(key,&n); }
        if(!v) { snprintf(key,sizeof key,"POST /quests/quest-detail/%s",mid); v=lookup(key,&n); }
        if (strcmp(mid, "raid_base") == 0 && v) {
            TemplateArg rargs[24];
            int rc = get_raid_template_args(rargs, 24);
            return template_spaced(o, (const unsigned char*)v, n, rargs, rc, outn);
        }
        return v?json_default_spaces(v,n,o,outn):NULL;
    }
    if(strstr(p, "/quests/quest-join/")) {
        store_raid_quest_team(body, end);
        Team team;
        Out qteam = {0}, ateam = {0};
        if (!resolve_raid_team(&team)) return NULL;
        if (team.count > 3) team.count = 3;
        for (int h = 0; h < 5; h++) {
            g_quest_state.hero_hp[h] = 1.0f;
        }
        for (int h = 0; h < team.count && h < 5; h++) {
            snprintf(g_quest_state.hero_bid[h], sizeof(g_quest_state.hero_bid[h]), "%s", team.bid[h]);
        }
        if (!render_qteam(&qteam, &team)) { free(qteam.p); return NULL; }
        if (!render_ateam(&ateam, &team)) { free(qteam.p); return NULL; }

        char aid[64];
        snprintf(aid, sizeof aid, "%.63s", path_last(p));

        o->n = 0;
        char sbuf[512];
        int slen;
        OUT_ADD_STR(o, "{\"error\":null,\"result\":{\"results\":[],");
        slen = snprintf(sbuf, sizeof sbuf,
            "\"progression\":{\"currentPos\":{\"x\":25,\"y\":44},"
            "\"completed\":false,\"mastered\":false,"
            "\"users\":{\"1000000000001\":{\"currentPos\":{\"x\":25,\"y\":44},"
            "\"name\":\"Commander\",\"points\":0,\"strongestHero\":\"%s\",\"tag\":\"\",\"team\":",
            team.bid[0]);
        out_add(o, sbuf, (size_t)slen);
        out_add(o, qteam.p, qteam.n);
        const char *ttype = (strstr(aid, "raid") || strstr(p, "raid")) ? "raid" : "pve";
        slen = snprintf(sbuf, sizeof sbuf,
            "}}},\"updates\":{\"activeTeams\":[{\"aid\":\"%s\",\"type\":\"%s\",\"modes\":[\"%s\"],\"heroes\":", aid, ttype, ttype);
        out_add(o, sbuf, (size_t)slen);
        out_add(o, ateam.p, ateam.n);
        slen = snprintf(sbuf, sizeof sbuf,
            ",\"expire\":0},{\"aid\":\"raid_base\",\"type\":\"raid\",\"modes\":[\"raid\"],\"heroes\":");
        out_add(o, sbuf, (size_t)slen);
        out_add(o, ateam.p, ateam.n);
        slen = snprintf(sbuf, sizeof sbuf,
            ",\"expire\":0}]},\"teamData\":{\"aid\":\"%s\",\"type\":\"%s\",\"modes\":[\"%s\"],\"heroes\":", aid, ttype, ttype);
        out_add(o, sbuf, (size_t)slen);
        out_add(o, ateam.p, ateam.n);
        slen = snprintf(sbuf, sizeof sbuf,
            ",\"expire\":0,\"updates\":{\"activeTeams\":[{\"aid\":\"%s\",\"type\":\"%s\",\"modes\":[\"%s\"],\"heroes\":", aid, ttype, ttype);
        out_add(o, sbuf, (size_t)slen);
        out_add(o, ateam.p, ateam.n);
        slen = snprintf(sbuf, sizeof sbuf,
            ",\"expire\":0},{\"aid\":\"raid_base\",\"type\":\"raid\",\"modes\":[\"raid\"],\"heroes\":");
        out_add(o, sbuf, (size_t)slen);
        out_add(o, ateam.p, ateam.n);
        OUT_ADD_STR(o, ",\"expire\":0}]}}}}");
        free(qteam.p);
        free(ateam.p);
        *outn = o->n;
        logmsg("HTTP_QUEST_JOIN: handled %s -> %zu bytes", p, *outn);
        return o->p;
    }
    if(strstr(p, "/quests/quest-quit/")) {
        native_reset_quest_music();
        pthread_mutex_lock(&g_pos_lock);
        g_quest_state.is_leisure = 1;
        g_quest_state.pending_battle_active = 0;
        g_quest_state.pending_battle_x = 0;
        g_quest_state.pending_battle_y = 0;
        g_quest_state.is_final_boss = 0;
        g_quest_state.qid[0] = 0;
        g_active_quest_id[0] = 0;
        g_current_is_10x_challenge = 0;
        for (int i = 0; i < 16; i++) {
            if (strcmp(g_pos[i].qid, "raid_base") == 0) {
                g_pos[i].qid[0] = 0;
                break;
            }
        }
        pthread_mutex_unlock(&g_pos_lock);

        if (strstr(p, "raid_base")) {
            static const unsigned char raid_quit_resp[] =
                "{\"error\":null,\"result\":{\"teamData\":null},"
                "\"async\":[{\"component\":\"RaidManager\",\"message\":\"raid-end\","
                "\"payload\":{\"raidResult\":{\"_id\":\"raid_res_loss\",\"qid\":\"raid_base-0\","
                "\"category\":\"raid\",\"s\":\"q\",\"attacker\":\"1000000000001\",\"defender\":\"10002\","
                "\"attackerWon\":false,"
                "\"attackerRewards\":[{\"type\":\"res\",\"data\":\"mdl\",\"quantity\":0},{\"type\":\"res\",\"data\":\"rc\",\"quantity\":0},{\"type\":\"res\",\"data\":\"gold\",\"quantity\":0}],"
                "\"defenderRewards\":[{\"type\":\"res\",\"data\":\"mdl\",\"quantity\":15}],"
                "\"rewardsClaimed\":true,\"claimableRewards\":[],\"startTime\":0,\"endTime\":0}}}]}";
            *outn = strlen((const char*)raid_quit_resp);
            logmsg("HTTP_QUEST_QUIT: raid quit -> emitted raid-end loss result");
            return raid_quit_resp;
        }

        static const unsigned char default_quit_resp[] = "{\"error\":null,\"result\":{\"teamData\":null}}";
        *outn = strlen((const char*)default_quit_resp);
        logmsg("HTTP_QUEST_QUIT: default quit handled");
        return default_quit_resp;
    }
    if(strstr(p,"/quests/quest-begin/")) { Team team; Out qteam={0}; TemplateArg args[32];snprintf(qid,sizeof qid,"%.63s",path_last(p));
        native_reset_quest_music();
        snprintf(g_active_quest_id, sizeof g_active_quest_id, "%s", qid);
        g_quest_state.is_final_boss = 0;
        g_matrix_war_active = (strcmp(qid, "1.1.5") == 0);
        if (g_matrix_war_active) {
            g_matrix_war_empty_team = 1;
        }
        g_picnic_quest_active = (strcmp(qid, "1.1.7") == 0);
        if (g_picnic_quest_active) {
            logmsg("PICNIC: quest-begin 1.1.7 -> activated Starscream's Picnic!");
        }
        g_current_is_10x_challenge = (strcmp(qid, "1.1.2") == 0);
        int is_leisure = !is_quest_non_leisure(qid);
        int x=0,y=0;if(strcmp(qid,"1.1.5")!=0)store_quest_team(body,end);snprintf(key,sizeof key,"@quest:start:%s",qid);v=lookup(key,&n);if(v)sscanf((const char*)v,"%d %d",&x,&y);
        char e_bid[6][64];
        for(int k=0; k<6; k++) snprintf(e_bid[k], sizeof e_bid[k], "%s", g_enemy_pool[k % ENEMY_POOL_SIZE]);
        pthread_mutex_lock(&g_pos_lock);int slot=-1;for(int i=0;i<16;i++)if(!strcmp(g_pos[i].qid,qid)||!g_pos[i].qid[0]){slot=i;break;}
        if(slot>=0){
            snprintf(g_pos[slot].qid,sizeof g_pos[slot].qid,"%s",qid);
            g_pos[slot].x=x;g_pos[slot].y=y;
            memset(&g_quest_state, 0, sizeof g_quest_state);
            snprintf(g_quest_state.qid, sizeof g_quest_state.qid, "%s", qid);
            g_quest_state.is_leisure = is_leisure;
            g_quest_state.pending_battle_active = 0;
            for (int h = 0; h < 5; h++) g_quest_state.hero_hp[h] = 1.0f;
            g_quest_state.pending_enemy_hp_ratio = 1.0f;
            int picked[6];
            for(int k=0; k<6; k++) {
                int cand;
                for(;;) {
                    cand = q_rand() % ENEMY_POOL_SIZE;
                    int dup = 0;
                    for(int prev=0; prev<k; prev++) {
                        if(picked[prev] == cand) { dup = 1; break; }
                    }
                    if(!dup) break;
                }
                picked[k] = cand;
                snprintf(g_pos[slot].e_bid[k], sizeof g_pos[slot].e_bid[k], "%s", g_enemy_pool[cand]);
                snprintf(e_bid[k], sizeof e_bid[k], "%s", g_enemy_pool[cand]);
            }
#ifdef TFTF_AUTOTEST
            {
                const char *at_p1 = autotest_get_p1_bid();
                if (at_p1 && safe_id(at_p1)) {
                    for (int k = 0; k < 6; k++) {
                        snprintf(g_pos[slot].e_bid[k], sizeof g_pos[slot].e_bid[k], "%s", at_p1);
                        snprintf(e_bid[k], sizeof e_bid[k], "%s", at_p1);
                    }
                    logmsg("AUTOTEST: forced quest-begin %s enemies -> %s", qid, at_p1);
                }
            }
#endif
        }
        pthread_mutex_unlock(&g_pos_lock);
        snprintf(key,sizeof key,"%s /quests/quest-begin/%s",method,qid);v=lookup(key,&n);if(!v){snprintf(key,sizeof key,"POST /quests/quest-begin/%s",qid);v=lookup(key,&n);}
        if(!v||!resolve_team(&team)) return NULL;
        if (strcmp(qid, "1.1.5") == 0) {
            team.count = 1;
            snprintf(team.bid[0], sizeof team.bid[0], "%s", g_matrix_war_team_set ? g_matrix_war_hero_bid : "rodimusprime_gs_mp09");
        } else if (strcmp(qid, "1.1.6") == 0) {
            if (team.count > 1) team.count = 1;
        }
        if(!render_qteam(&qteam,&team)){free(qteam.p);return NULL;}
        for (int h = 0; h < team.count && h < 5; h++) {
            snprintf(g_quest_state.hero_bid[h], sizeof(g_quest_state.hero_bid[h]), "%s", team.bid[h]);
        }
        args[0]=(TemplateArg){"%LEAD%",(const unsigned char*)team.bid[0],strlen(team.bid[0])};
        args[1]=(TemplateArg){"%QTEAM%",qteam.p,qteam.n};
        int arg_count = 2;
        if(strcmp(qid, "raid_base") == 0) {
            int rc = get_raid_template_args(args + 2, 24);
            arg_count += rc;
        } else {
            args[2]=(TemplateArg){"%EB0%",(const unsigned char*)e_bid[0],strlen(e_bid[0])};
            args[3]=(TemplateArg){"%EB1%",(const unsigned char*)e_bid[1],strlen(e_bid[1])};
            args[4]=(TemplateArg){"%EB2%",(const unsigned char*)e_bid[2],strlen(e_bid[2])};
            args[5]=(TemplateArg){"%EB3%",(const unsigned char*)e_bid[3],strlen(e_bid[3])};
            args[6]=(TemplateArg){"%EB4%",(const unsigned char*)e_bid[4],strlen(e_bid[4])};
            args[7]=(TemplateArg){"%EB5%",(const unsigned char*)e_bid[5],strlen(e_bid[5])};
            arg_count = 8;
        }
        v=template_spaced(o,v,n,args,arg_count,outn);free(qteam.p);
        logmsg("quest-begin reply (%zu bytes): %.300s", *outn, (const char*)v);
        return v;
    }
    if(strstr(p,"/quests/quest-movedir/")) { int dx=1,dy=0,sx=0,sy=0,nx=0,ny=0;
        const char *z=strrchr(p,'/'); const char *yseg=z?z+1:""; const char *z2=z?NULL:NULL; if(z){z2=z-1;while(z2>p&&*z2!='/')z2--; if(*z2=='/')z2++;} if(!z||!z2)return NULL; char xs[32], ys[32], seg[96];snprintf(ys,sizeof ys,"%.31s",yseg);snprintf(xs,sizeof xs,"%.*s",(int)(z-z2),z2); const char *z3=z2-2;while(z3>p&&*z3!='/')z3--;if(*z3=='/')z3++;snprintf(seg,sizeof seg,"%.*s",(int)(z2-z3-1),z3);char *dash=strrchr(seg,'-');if(!dash)return NULL;*dash=0;snprintf(qid,sizeof qid,"%.63s",seg);
        g_current_is_10x_challenge = (strcmp(qid, "1.1.2") == 0);
        int non_leisure = is_quest_non_leisure(qid);
        g_quest_state.is_leisure = !non_leisure;
        snprintf(g_quest_state.qid, sizeof g_quest_state.qid, "%s", qid);
        char *ep;long lx=strtol(xs,&ep,10);if(*ep)lx=1;long ly=strtol(ys,&ep,10);if(*ep){lx=1;ly=0;}dx=(int)lx;dy=(int)ly;
        char e_bid[6][64];
        for(int k=0; k<6; k++) snprintf(e_bid[k], sizeof e_bid[k], "%s", g_enemy_pool[k % ENEMY_POOL_SIZE]);
        pthread_mutex_lock(&g_pos_lock);int slot=-1;for(int i=0;i<16;i++)if(!strcmp(g_pos[i].qid,qid)){slot=i;break;}
        if(slot<0)for(int i=0;i<16;i++)if(!g_pos[i].qid[0]){
            slot=i;
            snprintf(g_pos[i].qid,sizeof g_pos[i].qid,"%s",qid);
            int start_x=0, start_y=0;
            char kstart[64]; snprintf(kstart, sizeof kstart, "@quest:start:%s", qid);
            size_t kstart_n = 0; const void *vstart = lookup(kstart, &kstart_n);
            if (vstart) sscanf((const char*)vstart, "%d %d", &start_x, &start_y);
            g_pos[i].x = start_x;
            g_pos[i].y = start_y;
            break;
        }
        if(slot>=0){
            sx=g_pos[slot].x;sy=g_pos[slot].y;
            for(int k=0; k<6; k++) {
                if(g_pos[slot].e_bid[k][0]) snprintf(e_bid[k], sizeof e_bid[k], "%s", g_pos[slot].e_bid[k]);
            }
        }
#ifdef TFTF_AUTOTEST
        {
            const char *at_p1 = autotest_get_p1_bid();
            if (at_p1 && safe_id(at_p1)) {
                for (int k = 0; k < 6; k++) {
                    snprintf(e_bid[k], sizeof e_bid[k], "%s", at_p1);
                }
            }
        }
#endif
        snprintf(key,sizeof key,"@quest:moves:%s",qid);v=lookup(key,&n);int found=0;
        if(v){char *copy=malloc(n+1);if(copy){memcpy(copy,v,n);copy[n]=0;char *line=copy;while(line&&*line){int ax,ay,ad,ae,bx,by;char *next=strchr(line,'\n');if(next)*next++=0;if(sscanf(line,"%d %d %d %d %d %d",&ax,&ay,&ad,&ae,&bx,&by)==6&&ax==sx&&ay==sy&&ad==dx&&ae==dy){nx=bx;ny=by;found=1;break;}line=next;}free(copy);}}
        int blocked_by_battle = 0;
        if (non_leisure && g_quest_state.pending_battle_active) {
            if (dx != 0 || dy != 0) {
                logmsg("QUEST_COMBAT: Blocked attempt to advance past uncleared battle at (%d,%d)!", sx, sy);
                blocked_by_battle = 1;
                dx = 0; dy = 0;
                nx = sx; ny = sy;
                found = 1;
            }
        }
        if(found&&slot>=0){
            g_pos[slot].x=nx;g_pos[slot].y=ny;
            g_quest_state.pending_battle_x = nx;
            g_quest_state.pending_battle_y = ny;
            g_quest_state.is_final_boss = 0;
            if(non_leisure && !blocked_by_battle && (nx != sx || ny != sy)){
                g_quest_state.pending_battle_active = 1;
                g_quest_state.pending_enemy_hp_ratio = 1.0f;
                logmsg("QUEST_COMBAT: Stepped onto encounter tile (%d,%d), armed pending_battle!", nx, ny);
            }
        }
        pthread_mutex_unlock(&g_pos_lock);
        snprintf(key,sizeof key,"@movedir:%s:%d:%d:%d:%d",qid,sx,sy,dx,dy);v=lookup(key,&n);if(!v){snprintf(key,sizeof key,"@movedir:%s:%d:%d:0:0",qid,sx,sy);v=lookup(key,&n);}
        if(v){
            if (strstr((const char*)v, "\"isFinalBoss\":true")) {
                g_quest_state.is_final_boss = 1;
                logmsg("QUEST_COMBAT: Encounter at (%d,%d) is final boss (via template)", nx, ny);
            } else {
                char kboss[64]; snprintf(kboss, sizeof kboss, "@quest:boss:%s", qid);
                size_t kboss_n = 0; const void *vboss = lookup(kboss, &kboss_n);
                if (vboss) {
                    char bcopy[256];
                    snprintf(bcopy, sizeof bcopy, "%.*s", (int)(kboss_n < sizeof(bcopy) ? kboss_n : sizeof(bcopy)-1), (const char*)vboss);
                    char *tok = bcopy;
                    int bx, by;
                    while (sscanf(tok, "%d %d", &bx, &by) == 2) {
                        if (bx == nx && by == ny) {
                            g_quest_state.is_final_boss = 1;
                            logmsg("QUEST_COMBAT: Encounter at (%d,%d) is final boss (via boss list)", nx, ny);
                            break;
                        }
                        char *sp = strchr(tok, ' ');
                        if (!sp) break;
                        sp = strchr(sp + 1, ' ');
                        if (!sp) break;
                        tok = sp + 1;
                    }
                }
            }
            Team team;Out qteam={0},ateam={0};TemplateArg args[32];
            if(!resolve_team(&team)) return NULL;
            if(strcmp(qid, "1.1.5") == 0) {
                team.count = 1;
                snprintf(team.bid[0], sizeof team.bid[0], "rodimusprime_gs_mp09");
            } else if(strcmp(qid, "1.1.6") == 0) {
                if (team.count > 1) team.count = 1;
            } else if(strcmp(qid, "raid_base") == 0) {
                resolve_raid_team(&team);
                if (team.count > 3) team.count = 3;
                for (int h = 0; h < 5; h++) {
                    if (g_quest_state.hero_hp[h] <= 0.0f) g_quest_state.hero_hp[h] = 1.0f;
                }
            }
            if(!render_qteam(&qteam,&team)||!render_ateam(&ateam,&team)){free(qteam.p);free(ateam.p);return NULL;}
            args[0]=(TemplateArg){"%LEAD%",(const unsigned char*)team.bid[0],strlen(team.bid[0])};
            args[1]=(TemplateArg){"%QTEAM%",qteam.p,qteam.n};
            args[2]=(TemplateArg){"%ATEAM%",ateam.p,ateam.n};
            int arg_count = 3;
            if(strcmp(qid, "raid_base") == 0) {
                int rc = get_raid_template_args(args + 3, 24);
                arg_count += rc;
            } else {
                args[3]=(TemplateArg){"%EB0%",(const unsigned char*)e_bid[0],strlen(e_bid[0])};
                args[4]=(TemplateArg){"%EB1%",(const unsigned char*)e_bid[1],strlen(e_bid[1])};
                args[5]=(TemplateArg){"%EB2%",(const unsigned char*)e_bid[2],strlen(e_bid[2])};
                args[6]=(TemplateArg){"%EB3%",(const unsigned char*)e_bid[3],strlen(e_bid[3])};
                args[7]=(TemplateArg){"%EB4%",(const unsigned char*)e_bid[4],strlen(e_bid[4])};
                args[8]=(TemplateArg){"%EB5%",(const unsigned char*)e_bid[5],strlen(e_bid[5])};
                arg_count = 9;
            }
            v=template_spaced(o,v,n,args,arg_count,outn);free(qteam.p);free(ateam.p);
            logmsg("quest-movedir reply (%zu bytes): %.300s", *outn, (const char*)v);
            return v;
        }
        return NULL;
    }
    if(has_suffix(p,"/bcg/setSavedTeam")) {
        char teamid[64]="0",bids[5][64];int count,invalid;Team team;Out steam={0},ateam={0};TemplateArg args[3];
        json_string(body,end,"teamID",teamid,sizeof teamid);
        json_heroes(body,end,bids,&count,&invalid);
        if (tftf_is_matrix_war_active()) {
            if (count > 0 && bids[0][0]) {
                snprintf(g_matrix_war_hero_bid, sizeof(g_matrix_war_hero_bid), "%s", bids[0]);
                g_matrix_war_team_set = 1;
            }
            tftf_matrix_war_set_empty_team(0);
            logmsg("MATRIX_WAR: setSavedTeam handled for Matrix War (bid=%s), normal saved team untouched!", g_matrix_war_hero_bid);
            Team mw_team;
            memset(&mw_team, 0, sizeof(mw_team));
            mw_team.count = 1;
            snprintf(mw_team.bid[0], sizeof(mw_team.bid[0]), "%s", g_matrix_war_hero_bid);
            v=lookup("@savedteam:template",&n);
            if(!v||!render_steam(&steam,&mw_team)||!render_ateam(&ateam,&mw_team)){free(steam.p);free(ateam.p);return NULL;}
            args[0]=(TemplateArg){"%TID%",(const unsigned char*)teamid,strlen(teamid)};
            args[1]=(TemplateArg){"%STEAM%",steam.p,steam.n};
            args[2]=(TemplateArg){"%ATEAM%",ateam.p,ateam.n};
            v=template_spaced(o,v,n,args,3,outn);free(steam.p);free(ateam.p);return v;
        }
        if (strcmp(teamid, "raid") == 0) {
            store_raid_team(bids, count, invalid);
            logmsg("RAID: setSavedTeam handled for Raid (%d bots), normal saved team untouched!", count);
            if (!resolve_raid_team(&team)) {
                memset(&team, 0, sizeof team);
                team.count = count > 3 ? 3 : count;
                for (int i = 0; i < team.count; i++) snprintf(team.bid[i], sizeof team.bid[i], "%s", bids[i]);
            }
            v=lookup("@savedteam:template",&n);
            if(!v||!render_steam(&steam,&team)||!render_ateam(&ateam,&team)){free(steam.p);free(ateam.p);return NULL;}
            args[0]=(TemplateArg){"%TID%",(const unsigned char*)teamid,strlen(teamid)};
            args[1]=(TemplateArg){"%STEAM%",steam.p,steam.n};
            args[2]=(TemplateArg){"%ATEAM%",ateam.p,ateam.n};
            v=template_spaced(o,v,n,args,3,outn);free(steam.p);free(ateam.p);return v;
        }
        if (strcmp(teamid, "0") != 0 && teamid[0] != '\0') {
            /* Temporary / PVP / Arena team - DO NOT save to disk, DO NOT touch g_saved_team or avatar! */
            logmsg("PVP: setSavedTeam handled for temporary/arena team '%s' (%d bots), not saved to disk!", teamid, count);
            memset(&team, 0, sizeof team);
            team.count = count > 5 ? 5 : count;
            for (int i = 0; i < team.count; i++) snprintf(team.bid[i], sizeof team.bid[i], "%s", bids[i]);
            v=lookup("@savedteam:template",&n);
            if(!v||!render_steam(&steam,&team)||!render_ateam(&ateam,&team)){free(steam.p);free(ateam.p);return NULL;}
            args[0]=(TemplateArg){"%TID%",(const unsigned char*)teamid,strlen(teamid)};
            args[1]=(TemplateArg){"%STEAM%",steam.p,steam.n};
            args[2]=(TemplateArg){"%ATEAM%",ateam.p,ateam.n};
            v=template_spaced(o,v,n,args,3,outn);free(steam.p);free(ateam.p);return v;
        }
        /* Default: Story / Special quests (teamID == "0") */
        store_saved_team(bids,count,invalid);
        v=lookup("@savedteam:template",&n);
        if(!v||!resolve_team(&team)||!render_steam(&steam,&team)||!render_ateam(&ateam,&team)){free(steam.p);free(ateam.p);return NULL;}
        args[0]=(TemplateArg){"%TID%",(const unsigned char*)teamid,strlen(teamid)};
        args[1]=(TemplateArg){"%STEAM%",steam.p,steam.n};
        args[2]=(TemplateArg){"%ATEAM%",ateam.p,ateam.n};
        v=template_spaced(o,v,n,args,3,outn);free(steam.p);free(ateam.p);return v;
    }

    /* Gacha endpoints (C# whitebox contract) */
    if(strstr(p, "/gacha/store")) {
        static const unsigned char store_resp[] = "{\"error\":null,\"result\":{}}";
        *outn = strlen((const char*)store_resp);
        logmsg("GACHA: handled /gacha/store");
        return store_resp;
    }
    if(strstr(p, "/gacha/getOdds")) {
        static const unsigned char odds_resp[] = "{\"error\":null,\"result\":{\"odds\":[]}}";
        *outn = strlen((const char*)odds_resp);
        logmsg("GACHA: handled /gacha/getOdds");
        return odds_resp;
    }
    if(strstr(p, "/autorefresh/gacha/refresh")) {
        v = lookup("@gacha:refresh", outn);
        if(v) {
            logmsg("GACHA: handled /autorefresh/gacha/refresh via lookup");
            return v;
        }
    }
    if(strstr(p, "/autorefresh/gamestore/refresh")) {
        int is_zh = detect_chinese_language(headers, query);
        v = lookup(is_zh ? "@gamestore:zh" : "@gamestore:en", outn);
        if(!v) v = lookup("@gamestore:zh", outn);
        if(v) {
            logmsg("GAMESTORE: handled /autorefresh/gamestore/refresh via lookup");
            return v;
        }
    }
    if(has_suffix(p, "/inventory") && !strstr(p, "/inventory/")) {
        v = lookup("@inventory:items", outn);
        if(v) {
            logmsg("INVENTORY: handled /inventory via lookup");
            return v;
        }
    }
    if(has_suffix(p, "/inventory/use") || has_suffix(p, "/inventory/add") || has_suffix(p, "/inventory/purchase")) {
        static const unsigned char ok_resp[] = "{\"error\":null,\"result\":{}}";
        *outn = strlen((const char*)ok_resp);
        logmsg("INVENTORY: handled %s with ok_resp", p);
        return ok_resp;
    }
    if(strstr(p, "/gacha/pick")) {
        static char pick_buf[4096];
        int spins = 1;
        if (body && bn > 0) {
            const char *sp = strstr(body, "\"spins\":");
            if (!sp) sp = strstr(body, "spins=");
            if (sp) {
                while (*sp && *sp != ':' && *sp != '=') sp++;
                if (*sp) {
                    sp++;
                    while (*sp == ' ' || *sp == '\"') sp++;
                    int val = atoi(sp);
                    if (val >= 1 && val <= 10) spins = val;
                }
            }
        }
        int pos = snprintf(pick_buf, sizeof(pick_buf), "{\"error\":null,\"result\":{\"items\":[");
        for (int i = 0; i < spins; i++) {
            int hero_idx = q_rand() % ENEMY_POOL_SIZE;
            const char *hero_bid = g_enemy_pool[hero_idx];
            pos += snprintf(pick_buf + pos, sizeof(pick_buf) - pos,
                "%s{\"type\":\"hero\",\"data\":\"%s\",\"quantity\":1}",
                (i > 0) ? "," : "",
                hero_bid);
            logmsg("GACHA: pick[%d] awarded %s", i, hero_bid);
        }
        snprintf(pick_buf + pos, sizeof(pick_buf) - pos, "],\"spins\":%d,\"softToPay\":0,\"xpToGive\":%d}}", spins, spins * 500);
        *outn = strlen(pick_buf);
        return (const unsigned char*)pick_buf;
    }
    if(strstr(p, "/gacha/claimfree")) {
        static char claim_buf[2048];
        int hero_idx = q_rand() % ENEMY_POOL_SIZE;
        const char *hero_bid = g_enemy_pool[hero_idx];
        snprintf(claim_buf, sizeof(claim_buf),
            "{\"error\":null,\"result\":{"
            "\"items\":[{\"type\":\"hero\",\"data\":\"%s\",\"quantity\":1}],"
            "\"spins\":1"
            "}}",
            hero_bid
        );
        *outn = strlen(claim_buf);
        logmsg("GACHA: handled /gacha/claimfree -> awarded %s", hero_bid);
        return (const unsigned char*)claim_buf;
    }

    /* Player Profile & Masteries endpoints */
    if(strstr(p, "/tuning")) {
        static const unsigned char tuning_resp[] =
            "{\"error\":null,\"result\":[{\"tuning\":{\"masterieskill\":false,\"masteriesminimumlevelforvisibility\":1}}]}";
        *outn = strlen((const char*)tuning_resp);
        logmsg("TUNING: handled /tuning (MasteriesKill=false)");
        return tuning_resp;
    }
    if(strstr(p, "/userprofile")) {
        static char userprofile_buf[8192];
        const char *cmd_name = tftf_get_commander_name();
        if (!cmd_name || !cmd_name[0]) cmd_name = "Commander";

        if (strstr(p, "bulk")) {
            char uids[16][64];
            int uid_count = 0;
            // Always ensure 10002 (raid base defender) is present
            strcpy(uids[0], "10002");
            uid_count = 1;

            const char *bufs[2] = { (const char*)body, query };
            const char *ends[2] = { end, query ? query + strlen(query) : NULL };
            for (int bi = 0; bi < 2; bi++) {
                const char *pos = bufs[bi];
                const char *bend = ends[bi];
                if (!pos || !bend) continue;
                while (pos < bend) {
                    while (pos < bend && !isdigit((unsigned char)*pos)) pos++;
                    if (pos >= bend) break;
                    const char *start_num = pos;
                    while (pos < bend && isdigit((unsigned char)*pos)) pos++;
                    size_t nlen = (size_t)(pos - start_num);
                    if (nlen >= 4 && nlen < 64 && (start_num == bufs[bi] || *(start_num - 1) != '%')) {
                        if (nlen == 13 && memcmp(start_num, "1000000000001", 13) == 0) {
                            // Player UID is always emitted as the primary user
                        } else {
                            int exists = 0;
                            for (int i = 0; i < uid_count; i++) {
                                if (strlen(uids[i]) == nlen && memcmp(uids[i], start_num, nlen) == 0) {
                                    exists = 1;
                                    break;
                                }
                            }
                            if (!exists && uid_count < 16) {
                                memcpy(uids[uid_count], start_num, nlen);
                                uids[uid_count][nlen] = 0;
                                uid_count++;
                            }
                        }
                    }
                }
            }

            int off = snprintf(userprofile_buf, sizeof(userprofile_buf),
                "{\"error\":null,\"result\":{\"users\":["
                "{\"uid\":1000000000001,\"aid\":1000000000001,\"name\":\"%s\",\"tag\":\"CANF\",\"locale\":\"zh-CN\",\"lang\":\"zh\",\"time_last\":1500000000,\"levelrewards\":{\"xp\":{\"level\":60,\"last_awarded_level\":60,\"xp\":0}},\"gamestats\":{\"chp\":102,\"chi\":102,\"ushr\":13430,\"hrt\":277283}}"
                , cmd_name
            );
            for (int i = 0; i < uid_count; i++) {
                const char *uname = "Base Defender";
                const char *utag = "DEF";
                if (strcmp(uids[i], "10001") == 0) {
                    uname = "龙欣";
                    utag = "塞伯坦之魂";
                } else if (strcmp(uids[i], "10002") == 0) {
                    uname = "我的基地";
                    utag = "重生";
                } else if (strcmp(uids[i], "10003") == 0) {
                    uname = "十三元祖随机";
                    utag = "塞伯坦联盟";
                }
                off += snprintf(userprofile_buf + off, sizeof(userprofile_buf) - off,
                    ",{\"uid\":%s,\"aid\":%s,\"name\":\"%s\",\"tag\":\"%s\",\"locale\":\"zh-CN\",\"lang\":\"zh\",\"time_last\":1500000000,\"levelrewards\":{\"xp\":{\"level\":60,\"last_awarded_level\":60,\"xp\":0}},\"gamestats\":{\"chp\":102,\"chi\":102,\"ushr\":13430,\"hrt\":277283}}"
                    , uids[i], uids[i], uname, utag
                );
            }
            off += snprintf(userprofile_buf + off, sizeof(userprofile_buf) - off, "]}}");
            *outn = (size_t)off;
            logmsg("USERPROFILE_BULK: handled %s -> player + %d defenders (first: %s)", p, uid_count, uids[0]);
            return (const unsigned char*)userprofile_buf;
        }

        char req_uid[64] = "1000000000001";
        if (body && bn > 0) {
            if (!json_string(body, end, "uid", req_uid, sizeof(req_uid))) {
                const char *u = strstr(body, "\"uid\":");
                if (u) {
                    u += 6;
                    while (u < end && (*u == ' ' || *u == '\"')) u++;
                    size_t ui = 0;
                    while (u < end && isdigit((unsigned char)*u) && ui + 1 < sizeof(req_uid)) {
                        req_uid[ui++] = *u++;
                    }
                    if (ui > 0) req_uid[ui] = 0;
                }
            }
        }
        if (query && query[0] && strcmp(req_uid, "1000000000001") == 0) {
            const char *uq = strstr(query, "uid=");
            if (uq) {
                uq += 4;
                size_t ui = 0;
                while (*uq && isdigit((unsigned char)*uq) && ui + 1 < sizeof(req_uid)) {
                    req_uid[ui++] = *uq++;
                }
                if (ui > 0) req_uid[ui] = 0;
            }
        }

        int is_self = (strcmp(req_uid, "1000000000001") == 0);
        const char *display_name = is_self ? cmd_name : "Base Defender";
        const char *display_tag = is_self ? "CANF" : "DEF";
        if (strcmp(req_uid, "10001") == 0) {
            display_name = "龙欣";
            display_tag = "塞伯坦之魂";
        } else if (strcmp(req_uid, "10002") == 0) {
            display_name = "我的基地";
            display_tag = "重生";
        } else if (strcmp(req_uid, "10003") == 0) {
            display_name = "十三元祖随机";
            display_tag = "塞伯坦联盟";
        }

        int len = snprintf(userprofile_buf, sizeof(userprofile_buf),
            "{\"error\":null,\"result\":{"
                "\"uid\":%s,"
                "\"aid\":%s,"
                "\"name\":\"%s\","
                "\"tag\":\"%s\","
                "\"locale\":\"zh-CN\","
                "\"lang\":\"zh\","
                "\"time_last\":1500000000,"
                "\"levelrewards\":{\"xp\":{\"level\":60,\"last_awarded_level\":60,\"xp\":0}},"
                "\"gamestats\":{\"chp\":102,\"chi\":102,\"ushr\":13430,\"hrt\":277283}"
            "}}",
            req_uid, req_uid, display_name, display_tag
        );
        *outn = (size_t)len;
        logmsg("USERPROFILE: handled %s -> uid=%s name=%s (level 60)", p, req_uid, display_name);
        return (const unsigned char*)userprofile_buf;
    }
    if(strstr(p, "/skilltrees/skilltrees-list")) {
        v = lookup("GET /skilltrees/skilltrees-list", outn);
        if(v) {
            logmsg("SKILLTREES: handled /skilltrees/skilltrees-list via lookup (%zu bytes)", *outn);
            return v;
        }
        static const unsigned char skilltrees_resp[] =
            "{\"error\":null,\"result\":{\"st_status\":\"Enabled\",\"treeClasses\":[],\"trees\":[],\"nodes\":[],\"progression\":{}}}";
        *outn = strlen((const char*)skilltrees_resp);
        logmsg("SKILLTREES: handled /skilltrees/skilltrees-list (fallback)");
        return skilltrees_resp;
    }
    if(strstr(p, "/skilltrees/")) {
        static const unsigned char skilltrees_ok[] = "{\"error\":null,\"result\":{}}";
        *outn = strlen((const char*)skilltrees_ok);
        logmsg("SKILLTREES: handled %s with empty result", p);
        return skilltrees_ok;
    }

    if(strstr(p, "/payments/payouts") || strstr(p, "/store/payouts")) {
        static const unsigned char payouts_resp[] =
            "{\"error\":null,\"result\":{\"data\":{\"tabs\":[{\"name\":\"default\",\"localized_name\":\"ID_UI_STORE_HARD_CURRENCY_TITLE\",\"selected\":true,\"show_invisible\":false,\"hide_if_empty\":false,\"empty_text\":\"ID_UI_STORE_EMPTY\"}],\"payoutSets\":[{\"payouts\":[]}]}}}";
        *outn = strlen((const char*)payouts_resp);
        logmsg("PAYMENTS: handled %s with empty payouts (%zu bytes)", p, *outn);
        return payouts_resp;
    }
    if(strstr(p, "/payments/")) {
        static const unsigned char payments_ok[] = "{\"error\":null,\"result\":{}}";
        *outn = strlen((const char*)payments_ok);
        logmsg("PAYMENTS: handled %s with empty result", p);
        return payments_ok;
    }

    if(strstr(p, "/gamestore/buy") || strstr(p, "/gamestore/gift")) {
        static const unsigned char gamestore_buy_ok[] = "{\"error\":null,\"result\":{\"redeemers\":[]}}";
        *outn = strlen((const char*)gamestore_buy_ok);
        logmsg("GAMESTORE: handled %s with empty redeemers", p);
        return gamestore_buy_ok;
    }

    if(strstr(p, "/loginrewards2/") || strstr(p, "/loginrewards/")) {
        static const unsigned char loginrewards_resp[] =
            "{\"error\":null,\"result\":{\"boards\":[],\"daysInCurrentMonth\":30,\"currentMonth\":10,\"endOfDayTimestamp\":2000000000}}";
        *outn = strlen((const char*)loginrewards_resp);
        logmsg("LOGINREWARDS: handled %s with empty boards", p);
        return loginrewards_resp;
    }

    return NULL;
}

static int send_all(int fd, const void *p, size_t n) {
    const unsigned char *s=p;
    while(n) { ssize_t r=send(fd,s,n,MSG_NOSIGNAL); if(r<=0) return 0; s+=r;n-=(size_t)r; }
    return 1;
}
static int ci_equal(const char *a, const char *b) { while(*a&&*b){if(tolower((unsigned char)*a)!=tolower((unsigned char)*b))return 0;a++;b++;}return !*a&&!*b; }
static const char *ci_find_header(const char *h, const char *name) {
    size_t nl=strlen(name); const char *p=h;
    while(*p) { const char *e=strstr(p,"\r\n"); if(!e)break; if((size_t)(e-p)>nl&& !strncasecmp(p,name,nl) && p[nl]==':') {p+=nl+1;while(*p==' '||*p=='\t')p++;return p;} p=e+2; } return NULL;
}
static int has_token(const char *v, const char *token) {
    size_t tl;
    if(!v)return 0;
    tl=strlen(token);
    while(*v&&*v!='\r'&&*v!='\n') {
        while(*v==' '||*v=='\t'||*v==',')v++;
        if(!strncasecmp(v,token,tl)&&(v[tl]==','||v[tl]==' '||v[tl]=='\r'||v[tl]=='\n'||!v[tl]))return 1;
        while(*v&&*v!=',')v++;
    }
    return 0;
}
static void *find_end(unsigned char *p, size_t n) { size_t i; for(i=0;i+4<=n;i++)if(!memcmp(p+i,"\r\n\r\n",4))return p+i;return NULL; }
static int respond(int fd, const unsigned char *data, size_t n, int head, const char *path) {
    char hdr[160]; int m;
    if(head) { m=snprintf(hdr,sizeof hdr,"HTTP/1.1 200 OK\r\nContent-Length: 0\r\n\r\n"); return send_all(fd,hdr,(size_t)m); }
    const char *ct = (path && strstr(path, "/launcher") && !strstr(path, "/launcher/save")) ? "text/html; charset=utf-8" : "application/json";
    m=snprintf(hdr,sizeof hdr,"HTTP/1.1 200 OK\r\nContent-Type: %s\r\nContent-Length: %zu\r\n\r\n", ct, n);
    return m>0 && send_all(fd,hdr,(size_t)m) && send_all(fd,data,n);
}
static ssize_t recv_more(int fd, unsigned char *buf, size_t *used, size_t cap) {
    ssize_t r; if(*used>=cap)return -1; r=recv(fd,buf+*used,cap-*used,0);if(r>0)*used+=(size_t)r;return r;
}
static void *connection(void *arg) {
    int fd=(int)(intptr_t)arg; unsigned char *buf=malloc(MAX_HEAD+MAX_BODY+1); size_t used=0;
    if(!buf) {close(fd);goto done;}
    for (;;) {
        char *head_end; size_t hlen, clen=0, body_have, take; char method[24], target[4096], proto[16], path[4096], *query=""; const char *cv,*ev,*conn; int close_after=0;
        while(!(head_end=(char*)find_end(buf,used))) { if(used>=MAX_HEAD || recv_more(fd,buf,&used,MAX_HEAD+MAX_BODY)<1)goto out; }
        hlen=(size_t)((unsigned char*)head_end-buf)+4;
        if(sscanf((char*)buf,"%23s %4095s %15s",method,target,proto)!=3 || strncmp(proto,"HTTP/",5))goto out;
        cv=ci_find_header((char*)buf,"Content-Length"); if(cv) { char *ep; unsigned long long x=strtoull(cv,&ep,10); if(ep==cv||x>64u*1024u*1024u)goto out;clen=(size_t)x; }
        ev=ci_find_header((char*)buf,"Expect"); if(ev&&has_token(ev,"100-continue")&&!send_all(fd,"HTTP/1.1 100 Continue\r\n\r\n",25))goto out;
        while(used < hlen+clen) { if(used>=MAX_HEAD+MAX_BODY) { /* consume a huge body in chunks, retaining no more than its cap */ break; } if(recv_more(fd,buf,&used,MAX_HEAD+MAX_BODY)<1)goto out; }
        body_have=used>hlen?used-hlen:0; take=body_have<clen?body_have:clen;
        /* Bodies beyond MAX_BODY are deliberately discarded before replying. */
        if(clen>MAX_BODY) { size_t consumed=body_have; unsigned char junk[4096]; while(consumed<clen){size_t want=clen-consumed;if(want>sizeof junk)want=sizeof junk;ssize_t r=recv(fd,junk,want,0);if(r<=0)goto out;consumed+=(size_t)r;} take=MAX_BODY; }
        if (hlen + take < MAX_HEAD + MAX_BODY) buf[hlen + take] = 0;
        snprintf(path,sizeof path,"%s",target); char *q=strchr(path,'?');if(q){*q++=0;query=q;}
        logmsg("HTTP: %s %s", method, path);
        if (strstr(path, "/bugs")) {
            FILE* bf = fopen("/sdcard/Android/data/com.kabam.bigrobot/files/last_bug_report.json", "wb");
            if (bf) {
                fwrite((const char*)buf + hlen, 1, take, bf);
                fclose(bf);
                logmsg("BUG_REPORT_SAVED (%d bytes)", (int)take);
            }
            const char* body = (const char*)buf + hlen;
            const char* p_st = strstr(body, "\"stack\"");
            if (p_st) {
                logmsg("BUG_STACK: %.500s", p_st);
            }
            const char* p_err = strstr(body, "\"error\"");
            if (p_err) {
                logmsg("BUG_ERR: %.300s", p_err);
            }
        }
        Out o={0}; size_t n=0; const unsigned char *answer;
        if(ci_equal(method,"HEAD")) answer=(const unsigned char*)"";
        else { answer=dynamic((const char*)buf,method,path,query,(const char*)buf+hlen,take,&o,&n); if(!answer){char key[4200];snprintf(key,sizeof key,"%s %s",method,path);answer=lookup(key,&n);} if(!answer){uint32_t i;for(i=0;i<g_blob.pc;i++){Rec r=rec_at(&g_blob,g_blob.po,i);if(strlen(path)>=r.kl&&!memcmp(path,g_blob.p+r.ko,r.kl)){answer=body_for(&r,&n);break;}}}if(!answer){answer=g_blob.p+g_blob.dfo;n=g_blob.dfl;} }
        if(!respond(fd,answer,n,ci_equal(method,"HEAD"),path)){free(o.p);goto out;} free(o.p);
        conn=ci_find_header((char*)buf,"Connection");if(has_token(conn,"close"))close_after=1; if(!strcmp(proto,"HTTP/1.0")&&!has_token(conn,"keep-alive"))close_after=1;
        if(clen>MAX_BODY) { used=0; } else { size_t consumed=hlen+clen; if(used>consumed)memmove(buf,buf+consumed,used-consumed); used=used>consumed?used-consumed:0; }
        if(close_after)break;
    }
out: free(buf);close(fd);
done: pthread_mutex_lock(&g_conn_lock);g_connections--;pthread_mutex_unlock(&g_conn_lock);return NULL;
}
static void *accept_loop(void *unused) {
    int fd=(int)(intptr_t)unused;
    for(;;) { int c=accept(fd,NULL,NULL); if(c<0){if(errno==EINTR)continue;break;} struct timeval tv={60,0};setsockopt(c,SOL_SOCKET,SO_RCVTIMEO,&tv,sizeof tv);pthread_mutex_lock(&g_conn_lock);if(g_connections>=MAX_CONN){pthread_mutex_unlock(&g_conn_lock);close(c);continue;}g_connections++;pthread_mutex_unlock(&g_conn_lock);pthread_t th;pthread_attr_t at;pthread_attr_init(&at);pthread_attr_setstacksize(&at,128*1024);if(pthread_create(&th,&at,connection,(void*)(intptr_t)c)==0)pthread_detach(th);else{pthread_mutex_lock(&g_conn_lock);g_connections--;pthread_mutex_unlock(&g_conn_lock);close(c);}pthread_attr_destroy(&at); }
    close(fd);return NULL;
}
int tftf_server_start_blob(const void *blob, size_t len) {
    Blob b; int fd,opt=1;struct sockaddr_in sa;pthread_t th;int rc=blob_validate(blob,len,&b);
    if(rc){logmsg("payload validation failed (%d)",rc);return -1;} pthread_mutex_lock(&g_start_lock);if(g_started){pthread_mutex_unlock(&g_start_lock);return -2;}g_blob=b;
    fd=socket(AF_INET,SOCK_STREAM,0);if(fd<0)goto fail;setsockopt(fd,SOL_SOCKET,SO_REUSEADDR,&opt,sizeof opt);memset(&sa,0,sizeof sa);sa.sin_family=AF_INET;sa.sin_addr.s_addr=htonl(INADDR_LOOPBACK);sa.sin_port=htons((uint16_t)b.port);
    for(int i=0;i<5;i++){if(!bind(fd,(struct sockaddr*)&sa,sizeof sa))break;if(i==4)goto failclose;struct timespec ts={0,200000000};nanosleep(&ts,NULL);}if(listen(fd,64))goto failclose;if(pthread_create(&th,NULL,accept_loop,(void*)(intptr_t)fd))goto failclose;pthread_detach(th);g_started=1;pthread_mutex_unlock(&g_start_lock);logmsg("in-apk server listening on 127.0.0.1:%u",b.port);return 0;
failclose: close(fd);
fail: pthread_mutex_unlock(&g_start_lock);logmsg("in-apk server bind failed on %u: %s",b.port,strerror(errno));return -3;
}

static int find_entry(int fd, off_t fsize, off_t *off, size_t *len) {
    unsigned char e[22], h[30], c[46]; off_t start=fsize>(off_t)(65536+22)?fsize-(65536+22):0, pos;
    size_t scan=(size_t)(fsize-start);unsigned char *buf=malloc(scan);if(!buf)return -1;if(pread(fd,buf,scan,start)!=(ssize_t)scan){free(buf);return -1;}pos=-1;for(size_t i=scan-22;;i--){if(!memcmp(buf+i,"PK\005\006",4)){pos=start+(off_t)i;break;}if(!i)break;}free(buf);if(pos<0||pread(fd,e,22,pos)!=22)return -1;uint32_t cdsize=le32(e+12),cdoff=le32(e+16);if(cdoff==0xffffffffu)return -1;if((uint64_t)cdoff+cdsize>(uint64_t)fsize)return -1;off_t at=cdoff,end=cdoff+cdsize;
    while(at+46<=end&&pread(fd,c,46,at)==46&& !memcmp(c,"PK\001\002",4)){uint16_t nl=(uint16_t)(c[28]|c[29]<<8),xl=(uint16_t)(c[30]|c[31]<<8),cl=(uint16_t)(c[32]|c[33]<<8);uint32_t local=le32(c+42);char name[128];if(nl>=sizeof name)return -1;if(pread(fd,name,nl,at+46)!=nl)return -1;name[nl]=0;if(!strcmp(name,"assets/tftf_offline_payload.bin")){if((uint16_t)(c[10]|c[11]<<8)!=0)return -1;if(pread(fd,h,30,local)!=30||memcmp(h,"PK\003\004",4))return -1;uint16_t lnl=(uint16_t)(h[26]|h[27]<<8),lxl=(uint16_t)(h[28]|h[29]<<8);*off=(off_t)local+30+lnl+lxl;*len=le32(c+24);return 0;}at+=46+nl+xl+cl;}return -1;
}
static int map_payload_fd(int fd, off_t off, size_t len) { long pg=sysconf(_SC_PAGESIZE);off_t aligned=off&~((off_t)pg-1);size_t delta=(size_t)(off-aligned),whole=delta+len;void*m=mmap(NULL,whole,PROT_READ,MAP_PRIVATE,fd,aligned);if(m==MAP_FAILED)return -1;int rc=tftf_server_start_blob((unsigned char*)m+delta,len);if(rc)munmap(m,whole);return rc; }
static int fallback_magic(int fd, off_t size) { unsigned char *buf=malloc(1024*1024+16);if(!buf)return -1;for(off_t at=0;at<size;at+=1024*1024){size_t want=(size-at>1024*1024+16)?1024*1024+16:(size_t)(size-at);if(pread(fd,buf,want,at)!=(ssize_t)want)break;for(size_t i=0;i+16<=want;i++)if(!memcmp(buf+i,"TFTFPAY\0",8)){size_t n=le32(buf+i+12);if(n&&at+(off_t)i+(off_t)n<=size&&map_payload_fd(fd,at+(off_t)i,n)==0){free(buf);logmsg("APK payload found by magic fallback");return 0;}}}free(buf);return -1; }

#define MAX_APK_CANDIDATES 32

static void read_package_name(const char *cmdline_path, char package[4096]) {
    FILE *f;
    size_t n;
    char *suffix;
    package[0] = 0;
    if (!cmdline_path || !(f = fopen(cmdline_path, "r"))) return;
    n = fread(package, 1, 4095, f);
    fclose(f);
    if (!n) return;
    package[n] = 0;
    /* /proc/self/cmdline is NUL-separated; its first token is already a C string. */
    suffix = strchr(package, ':');
    if (suffix) *suffix = 0;
}

static int apk_matches_package(const char *path, const char *package) {
    const char *p;
    size_t n;
    if (!package || !package[0]) return 0;
    n = strlen(package);
    for (p = strstr(path, package); p; p = strstr(p + 1, package)) {
        if (p > path && p[-1] == '/' &&
            (p[n] == '-' || p[n] == '/' || !strcmp(p + n, ".apk"))) return 1;
    }
    return 0;
}

static int apk_rank(const char *path, const char *package) {
    if (apk_matches_package(path, package)) return 2;
    return has_suffix(path, "/base.apk") ? 1 : 0;
}

int tftf_apk_candidates(const char *maps_path, const char *cmdline_path,
                        char out[][4096], int max) {
    FILE *f;
    char line[4096], package[4096];
    int count = 0, limit, i;
    if (!maps_path || !out || max <= 0) return 0;
    limit = max < MAX_APK_CANDIDATES ? max : MAX_APK_CANDIDATES;
    read_package_name(cmdline_path, package);
    f = fopen(maps_path, "r");
    if (!f) return 0;
    while (fgets(line, sizeof line, f)) {
        char *path = strchr(line, '/');
        size_t n;
        int rank, insert;
        if (!path) continue;
        n = strcspn(path, "\n");
        if (n >= sizeof out[0]) continue;
        path[n] = 0;
        if (!has_suffix(path, ".apk")) continue;
        for (i = 0; i < count; i++) if (!strcmp(out[i], path)) break;
        if (i != count) continue;
        rank = apk_rank(path, package);
        insert = count;
        for (i = 0; i < count; i++) {
            if (rank > apk_rank(out[i], package)) { insert = i; break; }
        }
        if (count < limit || insert < limit) {
            int end = count < limit ? count : limit - 1;
            for (i = end; i > insert; i--) memcpy(out[i], out[i - 1], sizeof out[0]);
            memcpy(out[insert], path, n + 1);
            if (count < limit) count++;
        }
    }
    fclose(f);
    return count;
}

int tftf_server_start_from_apk(void) {
    /* Hot-reload: check for loose payload in external app data or local paths */
    const char *hot_paths[] = {
        "/sdcard/Android/media/com.kabam.bigrobot/tftf_offline_payload.bin",
        "/storage/emulated/0/Android/media/com.kabam.bigrobot/tftf_offline_payload.bin",
        "/sdcard/Android/media/com.kabam.bigrobot/files/tftf_offline_payload.bin",
        "/data/data/com.kabam.bigrobot/files/tftf_offline_payload.bin",
        "/data/user/0/com.kabam.bigrobot/files/tftf_offline_payload.bin",
        "/sdcard/Android/data/com.kabam.bigrobot/files/tftf_offline_payload.bin",
        "/storage/emulated/0/Android/data/com.kabam.bigrobot/files/tftf_offline_payload.bin",
        "/sdcard/Documents/tftf_offline_payload.bin",
        "/storage/emulated/0/Documents/tftf_offline_payload.bin",
        "/sdcard/Download/tftf_offline_payload.bin",
        "/storage/emulated/0/Download/tftf_offline_payload.bin",
        NULL
    };
    for (size_t h = 0; hot_paths[h]; h++) {
        int hfd = open(hot_paths[h], O_RDONLY);
        if (hfd >= 0) {
            struct stat hst;
            if (!fstat(hfd, &hst) && hst.st_size > 64) {
                int hrc = map_payload_fd(hfd, 0, (size_t)hst.st_size);
                close(hfd);
                if (!hrc) {
                    logmsg("HOT RELOAD payload active: %s (size %zu)", hot_paths[h], (size_t)hst.st_size);
                    return 0;
                }
                logmsg("HOT RELOAD rejected %s: invalid payload (%d)", hot_paths[h], hrc);
            } else {
                logmsg("HOT RELOAD rejected %s: fstat fail or empty", hot_paths[h]);
                close(hfd);
            }
        } else {
            logmsg("HOT RELOAD probe %s: fd=%d (errno=%d: %s)", hot_paths[h], hfd, errno, strerror(errno));
        }
    }

    char paths[MAX_APK_CANDIDATES][4096], package[4096];
    int count, i;
    count = tftf_apk_candidates("/proc/self/maps", "/proc/self/cmdline", paths,
                                MAX_APK_CANDIDATES);
    read_package_name("/proc/self/cmdline", package);
    for (i = 0; i < count; i++) {
        int fd, rc;
        struct stat st;
        off_t off;
        size_t len;
        fd = open(paths[i], O_RDONLY);
        if (fd < 0) {
            logmsg("in-apk candidate rejected %s: open: %s", paths[i], strerror(errno));
            continue;
        }
        if (fstat(fd, &st)) {
            logmsg("in-apk candidate rejected %s: fstat: %s", paths[i], strerror(errno));
            close(fd);
            continue;
        }
        if (!find_entry(fd, st.st_size, &off, &len)) {
            rc = map_payload_fd(fd, off, len);
            close(fd);
            if (!rc) {
                logmsg("APK payload %s offset %lld size %zu", paths[i], (long long)off, len);
                return 0;
            }
            logmsg("in-apk candidate rejected %s: payload could not start (%d)", paths[i], rc);
            continue;
        }
        if (apk_matches_package(paths[i], package)) {
            rc = fallback_magic(fd, st.st_size);
            close(fd);
            if (!rc) return 0;
            logmsg("in-apk candidate rejected %s: payload entry and magic absent", paths[i]);
        } else {
            close(fd);
            logmsg("in-apk candidate rejected %s: payload entry absent (not game APK)", paths[i]);
        }
    }
    logmsg("in-apk payload not found in any of %d mapped APKs", count);
    return -1;
}

package gamedata

import (
	"encoding/json"
	"math"
	"os"
	"path/filepath"
	"testing"
)

func TestCritStatsAndHeroDetailWireKeys(t *testing.T) {
	workDir := filepath.Join("..", "..", "..")
	eng := Load(workDir, "museum")

	// 1. Tactician Bumblebee: cc=0.16, cd=1.50 -> crit_rate=17.76, crit_damage=0.50 (1.50x in 3.1.0)
	cc, cr, cdBonus := eng.CritStats("bumblebee_cin_dotm")
	if math.Abs(cc-0.16) > 1e-4 {
		t.Fatalf("bumblebee_cin_dotm cc=%v, want 0.16", cc)
	}
	if math.Abs(cr-17.76) > 1e-2 {
		t.Fatalf("bumblebee_cin_dotm cr=%v, want 17.76", cr)
	}
	if math.Abs(cdBonus-0.50) > 1e-4 {
		t.Fatalf("bumblebee_cin_dotm cdBonus=%v, want 0.50 (1.50x)", cdBonus)
	}

	// 2. Scout Bumblebee (G1): cc=0.24, cd=1.50 -> crit_rate=26.64, crit_damage=0.50
	cc, cr, cdBonus = eng.CritStats("bumblebee_gs_kabam")
	if math.Abs(cc-0.24) > 1e-4 || math.Abs(cr-26.64) > 1e-2 || math.Abs(cdBonus-0.50) > 1e-4 {
		t.Fatalf("bumblebee_gs_kabam got cc=%v cr=%v cdBonus=%v, want 0.24/26.64/0.50", cc, cr, cdBonus)
	}

	// 3. Brawler Grimlock: cc=0.08, cd=1.30 -> crit_rate=8.88, crit_damage=0.30 (1.30x)
	cc, cr, cdBonus = eng.CritStats("grimlock_gs_mp08_5s")
	if math.Abs(cc-0.08) > 1e-4 || math.Abs(cr-8.88) > 1e-2 || math.Abs(cdBonus-0.30) > 1e-4 {
		t.Fatalf("grimlock_gs_mp08 got cc=%v cr=%v cdBonus=%v, want 0.08/8.88/0.30", cc, cr, cdBonus)
	}

	// 4. Verify buildHeroEntryFullXP emits exact BCGAttributeDataBase + TFBCGAttributeData keys
	hero := eng.buildHeroEntryFullXP("bumblebee_cin_dotm", 5, 6, 60, 0, 0, 100, 100, 100)
	if v, ok := hero["crit_damage"].(float64); !ok || math.Abs(v-0.50) > 1e-4 {
		t.Fatalf("buildHeroEntryFullXP crit_damage=%v, want 0.50", hero["crit_damage"])
	}
	if v, ok := hero["crit_chance"].(float64); !ok || math.Abs(v-0.16) > 1e-4 {
		t.Fatalf("buildHeroEntryFullXP crit_chance=%v, want 0.16", hero["crit_chance"])
	}
	if v, ok := hero["crit_rate"].(float64); !ok || math.Abs(v-17.76) > 1e-2 {
		t.Fatalf("buildHeroEntryFullXP crit_rate=%v, want 17.76", hero["crit_rate"])
	}
	if v, ok := hero["block_proficiency"].(float64); !ok || math.Abs(v-0.50) > 1e-4 {
		t.Fatalf("buildHeroEntryFullXP block_proficiency=%v, want 0.50", hero["block_proficiency"])
	}

	// 5. Verify BuildBaseHeroDetailsScaled emits exact client keys (not just legacy crit_dmg=0)
	details := eng.BuildBaseHeroDetailsScaled([]any{
		map[string]any{"bid": "bumblebee_cin_dotm", "rank": 6, "level": 60},
	}, false)
	if len(details) != 1 {
		t.Fatalf("expected 1 hero detail, got %d", len(details))
	}
	d := details[0].(map[string]any)
	if v, ok := d["crit_damage"].(float64); !ok || math.Abs(v-0.50) > 1e-4 {
		t.Fatalf("BuildBaseHeroDetailsScaled crit_damage=%v, want 0.50", d["crit_damage"])
	}
	if v, ok := d["crit_rate"].(float64); !ok || math.Abs(v-17.76) > 1e-2 {
		t.Fatalf("BuildBaseHeroDetailsScaled crit_rate=%v, want 17.76", d["crit_rate"])
	}
	if v, ok := d["block_proficiency"].(float64); !ok || math.Abs(v-0.50) > 1e-4 {
		t.Fatalf("BuildBaseHeroDetailsScaled block_proficiency=%v, want 0.50", d["block_proficiency"])
	}
}

func TestBotAIPersonalityFullCoverageAndBoards(t *testing.T) {
	workDir := filepath.Join("..", "..", "..")
	raw, err := os.ReadFile(filepath.Join(workDir, "Server", "data", "bot_stats.json"))
	if err != nil {
		t.Fatalf("read bot_stats.json: %v", err)
	}
	var allBots map[string]json.RawMessage
	if err := json.Unmarshal(raw, &allBots); err != nil {
		t.Fatalf("parse bot_stats.json: %v", err)
	}

	counts := map[string]int{}
	for bid := range allBots {
		p, explicit := botAIPersonalityMap[bid]
		if !explicit {
			t.Errorf("bot %q in bot_stats.json is missing from botAIPersonalityMap", bid)
			continue
		}
		counts[p]++
	}
	if counts[AIPersonalityMeleeTank] != 22 ||
		counts[AIPersonalityMelee] != 24 ||
		counts[AIPersonalityBalanced] != 38 ||
		counts[AIPersonalityRanged] != 12 {
		t.Fatalf("unexpected personality distribution: %v (want MeleeTank=22 Melee=24 Balanced=38 Ranged=12)", counts)
	}

	// Spot-check key bots & star-suffix stripping
	cases := map[string]string{
		"motormaster_gs_voyager2015_3s": AIPersonalityMeleeTank,
		"windblade_gs_4s":               AIPersonalityMelee,
		"bumblebee_cin_dotm":            AIPersonalityMelee,
		"prowl_gs_deluxe2016":           AIPersonalityBalanced,
		"arcee_gs_deluxe2014":           AIPersonalityBalanced,
		"cliffjumper_gs_kabam":          AIPersonalityRanged,
		"hound_cin_tlk":                 AIPersonalityRanged,
		"unknown_future_bot":            AIPersonalityBalanced,
	}
	for bid, want := range cases {
		if got := BotAIPersonality(bid); got != want {
			t.Errorf("BotAIPersonality(%q) = %q, want %q", bid, got, want)
		}
	}

	// Verify BuildQuestEnemyFor assigns per-bot aiPer instead of hardcoded "Ranged"
	eng := Load(workDir, "progression")
	mmEnemy := eng.BuildQuestEnemyFor("", -1, "motormaster_gs_voyager2015", false)
	if mmEnemy["aiPer"] != AIPersonalityMeleeTank {
		t.Fatalf("BuildQuestEnemyFor motormaster aiPer=%v, want %q", mmEnemy["aiPer"], AIPersonalityMeleeTank)
	}
	houndEnemy := eng.BuildQuestEnemyFor("", -1, "hound_cin_tlk", false)
	if houndEnemy["aiPer"] != AIPersonalityRanged {
		t.Fatalf("BuildQuestEnemyFor hound aiPer=%v, want %q", houndEnemy["aiPer"], AIPersonalityRanged)
	}

	// Verify story boards loaded via LoadQuests replace hardcoded "Ranged" on melee bots
	eng.LoadQuests()
	checkedMotormaster := false
	for _, cs := range eng.CompiledStories {
		for _, col := range cs.Board.Grid {
			for _, tile := range col {
				ents, _ := tile["entities"].(map[string]any)
				for _, rawEnt := range ents {
					ent, _ := rawEnt.(map[string]any)
					ch, _ := ent["character"].(string)
					if BaseBID(ch) == "motormaster_gs_voyager2015" {
						checkedMotormaster = true
						if ent["aiPer"] != AIPersonalityMeleeTank {
							t.Fatalf("story board motormaster (%s) aiPer=%v, want %q", ch, ent["aiPer"], AIPersonalityMeleeTank)
						}
					}
				}
			}
		}
	}
	if !checkedMotormaster {
		t.Fatalf("expected to find motormaster_gs_voyager2015 in compiled story boards")
	}
}

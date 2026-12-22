package gamedata

import (
	"path/filepath"
	"testing"
)

func TestMuseumArrivalIsOctagonNoDialogueRandom(t *testing.T) {
	workDir := filepath.Join("..", "..", "..")
	eng := Load(workDir, "museum")
	cs, ok := eng.StoryAt("1.1.1")
	if !ok || cs == nil {
		t.Fatalf("expected 1.1.1 in museum mode")
	}
	if cs.Board.Dim != 7 || cs.Board.WalkableCount != 7 {
		t.Fatalf("expected dim=7 walkableCount=7, got dim=%d walkable=%d", cs.Board.Dim, cs.Board.WalkableCount)
	}
	if len(cs.Dialogue) != 0 {
		t.Fatalf("expected empty dialogue in museum 1.1.1, got %d keys", len(cs.Dialogue))
	}
	if len(cs.Meta.Encounters) != 6 {
		t.Fatalf("expected 6 encounters, got %d", len(cs.Meta.Encounters))
	}

	wantPath := [][2]int{{0, 2}, {0, 1}, {1, 0}, {2, 0}, {3, 1}, {3, 2}, {2, 3}}
	if len(cs.Board.Path) != len(wantPath) {
		t.Fatalf("expected path len %d, got %d", len(wantPath), len(cs.Board.Path))
	}
	for i, wp := range wantPath {
		if cs.Board.Path[i]["x"] != wp[0] || cs.Board.Path[i]["y"] != wp[1] {
			t.Fatalf("path[%d] = (%d,%d), want (%d,%d)", i, cs.Board.Path[i]["x"], cs.Board.Path[i]["y"], wp[0], wp[1])
		}
	}

	seen := map[string]bool{}
	finalCount := 0
	for x, col := range cs.Board.Grid {
		for y, tile := range col {
			if _, hasDlg := tile["dialogue"]; hasDlg {
				t.Fatalf("unexpected dialogue on tile (%d,%d)", x, y)
			}
			if _, hasDlgPE := tile["dialoguePE"]; hasDlgPE {
				t.Fatalf("unexpected dialoguePE on tile (%d,%d)", x, y)
			}
			if b, ok := tile["boss"].(string); ok && b != "" {
				if b == "fte_marissa_t1" {
					t.Fatalf("unexpected fte_marissa_t1 enemy")
				}
				if seen[b] {
					t.Fatalf("duplicate enemy %s", b)
				}
				seen[b] = true
				if f, _ := tile["final"].(bool); f {
					finalCount++
					if x != 2 || y != 3 {
						t.Fatalf("final boss at (%d,%d), want (2,3)", x, y)
					}
				}
			}
		}
	}
	if len(seen) != 6 || finalCount != 1 {
		t.Fatalf("expected 6 distinct enemies and 1 final boss, got %d enemies, %d final", len(seen), finalCount)
	}

	team := []string{"optimusprime_cin_tf", "grimlock_gs_mp08", "solus_gs"}
	roll1 := eng.RollMuseumArrivalEnemies(team)
	if len(roll1) != 6 {
		t.Fatalf("expected 6 rolled enemies, got %d", len(roll1))
	}
	for _, b := range roll1 {
		for _, tm := range team {
			if b == tm {
				t.Fatalf("rolled enemy %s collided with team", b)
			}
		}
	}
	diff := false
	for i := 0; i < 10 && !diff; i++ {
		roll2 := eng.RollMuseumArrivalEnemies(team)
		for j := range roll1 {
			if roll1[j] != roll2[j] {
				diff = true
				break
			}
		}
	}
	if !diff {
		t.Fatalf("expected RollMuseumArrivalEnemies to vary across rolls")
	}
}

func TestProgressionArrivalUntouched(t *testing.T) {
	workDir := filepath.Join("..", "..", "..")
	eng := Load(workDir, "progression")
	cs, ok := eng.StoryAt("1.1.1")
	if !ok || cs == nil {
		t.Fatalf("expected 1.1.1 in progression mode")
	}
	if cs.Board.Dim != 11 || cs.Board.WalkableCount != 11 {
		t.Fatalf("progression 1.1.1 should stay dim=11 walkable=11, got dim=%d walkable=%d", cs.Board.Dim, cs.Board.WalkableCount)
	}
	if len(cs.Dialogue) == 0 {
		t.Fatalf("progression 1.1.1 should retain dialogue")
	}
	if len(cs.Meta.Encounters) != 10 {
		t.Fatalf("progression 1.1.1 should retain 10 encounters, got %d", len(cs.Meta.Encounters))
	}
}

func TestSpecialQuestRulesAndTeamEnforcement(t *testing.T) {
	workDir := filepath.Join("..", "..", "..")
	eng := Load(workDir, "museum")

	soloQIDs := []string{"1.1.3", "1.1.4", "1.1.5", "1.1.6"}
	bigTeam := []string{"optimusprime_cin_tf", "grimlock_gs_mp08", "solus_gs"}

	for _, qid := range soloQIDs {
		sum := eng.BuildImportedStorySummary(qid, "special_karmasix")
		if sum["isLeisure"] != false {
			t.Fatalf("%s expected isLeisure=false, got %v", qid, sum["isLeisure"])
		}
		if sum["teamSizeMax"] != 1 || sum["maxTeamSize"] != 1 || sum["minTeamSize"] != 1 {
			t.Fatalf("%s expected solo team size limits, got min=%v max=%v", qid, sum["minTeamSize"], sum["maxTeamSize"])
		}
		got := eng.EnforceQuestTeam(qid, bigTeam)
		if len(got) != 1 {
			t.Fatalf("%s expected EnforceQuestTeam len=1, got %v", qid, got)
		}
		if qid == "1.1.5" {
			if got[0] != "rodimusprime_gs_mp09" {
				t.Fatalf("1.1.5 must force rodimusprime_gs_mp09, got %v", got)
			}
			restr, ok := sum["restrictions"].([]map[string]any)
			if !ok || len(restr) != 1 || restr[0]["type"] != "blueprint" {
				t.Fatalf("1.1.5 missing blueprint restriction: %#v", sum["restrictions"])
			}
		}
	}

	picnic := eng.BuildImportedStorySummary("1.1.7", "special_karmasix")
	if picnic["isLeisure"] != false {
		t.Fatalf("1.1.7 expected isLeisure=false")
	}
	if picnic["teamSizeMax"] != 5 || picnic["maxTeamSize"] != 5 || picnic["minTeamSize"] != 1 {
		t.Fatalf("1.1.7 expected 1..5 team size limits, got min=%v max=%v", picnic["minTeamSize"], picnic["maxTeamSize"])
	}
	if got := eng.EnforceQuestTeam("1.1.7", bigTeam); len(got) != 3 {
		t.Fatalf("1.1.7 expected 3 members kept, got %v", got)
	}
}

package handlers

import (
	"bytes"
	"encoding/json"
	"net/http"
	"net/http/httptest"
	"path/filepath"
	"testing"
	"time"

	"tftf-server/internal/gamedata"
	"tftf-server/internal/store"
)

func newMasteryTestStage(t *testing.T, edition string) (*Stage1, *store.Store) {
	t.Helper()
	workDir := filepath.Join("..", "..", "..")
	st := store.New(t.TempDir(), workDir)
	gd := gamedata.Load(workDir, edition)
	if gd.Masteries == nil || len(gd.Masteries.Nodes) != 39 {
		t.Fatalf("expected 39 masteries loaded, got %v", gd.Masteries)
	}
	return &Stage1{GD: gd, Store: st}, st
}

func doJSONReq(t *testing.T, handler http.HandlerFunc, method, path string, body any) map[string]any {
	t.Helper()
	var buf bytes.Buffer
	if body != nil {
		if err := json.NewEncoder(&buf).Encode(body); err != nil {
			t.Fatalf("encode body: %v", err)
		}
	}
	req := httptest.NewRequest(method, path, &buf)
	rec := httptest.NewRecorder()
	handler(rec, req)
	var out map[string]any
	if err := json.Unmarshal(rec.Body.Bytes(), &out); err != nil {
		t.Fatalf("decode %s: %v (raw=%s)", path, err, rec.Body.String())
	}
	return out
}

func TestMasteryPointsCurveProgressionAndMuseum(t *testing.T) {
	hProg, _ := newMasteryTestStage(t, "progression")
	cases := []struct {
		lvl  int
		want int
	}{
		{1, 0}, {4, 0}, {5, 1}, {6, 2}, {18, 14}, {59, 55}, {60, 56}, {65, 56},
	}
	for _, tc := range cases {
		if got := hProg.GD.MasteryPointsTotal(tc.lvl); got != tc.want {
			t.Errorf("progression lvl=%d: got %d SP, want %d", tc.lvl, got, tc.want)
		}
	}

	hMus, _ := newMasteryTestStage(t, "museum")
	if got := hMus.GD.MasteryPointsTotal(1); got != 56 {
		t.Errorf("museum SP: got %d, want 56", got)
	}
}

func TestMasteryProgressionFlowAndResetPreservesUnlock(t *testing.T) {
	h, st := newMasteryTestStage(t, "progression")
	// Set commander to level 30 (26 SP)
	_, _ = st.AddPlayerXP(false, levelXPThreshold(30))

	// 1. List skilltrees
	listDoc := doJSONReq(t, h.HandleSkillTreesList, http.MethodGet, "/skilltrees/skilltrees-list", nil)
	res, _ := listDoc["result"].(map[string]any)
	if res["st_status"] != "Enabled" {
		t.Fatalf("expected st_status=Enabled, got %v", res["st_status"])
	}
	// Verify STNodeLevelRef wire contract: reqNodes must use "level" (not "nodeLevel")
	if nodes, ok := res["nodes"].([]any); ok {
		checked := 0
		for _, rn := range nodes {
			nm, _ := rn.(map[string]any)
			lvls, _ := nm["levels"].([]any)
			for _, rl := range lvls {
				lm, _ := rl.(map[string]any)
				reqs, _ := lm["reqNodes"].([]any)
				for _, rr := range reqs {
					rm, _ := rr.(map[string]any)
					if lv, ok := rm["level"].(float64); !ok || lv < 1 {
						t.Fatalf("reqNode missing valid 'level' key for STNodeLevelRef: %v", rm)
					}
					checked++
				}
			}
		}
		if checked == 0 {
			t.Fatalf("expected non-zero reqNodes in skilltrees-list")
		}
	}

	// 2. Activate node_off_root L1 (tier 0, free unlock, 50 gold + 1 SP)
	act1 := doJSONReq(t, h.HandleSkillTreesActivate, http.MethodPost, "/skilltrees/activate-node-level/st_offense/node_off_root/1", nil)
	if act1["error"] != nil {
		t.Fatalf("activate node_off_root L1 failed: %v", act1["error"])
	}
	// Activate node_seq L1 (requires node_off_root L1)
	act2 := doJSONReq(t, h.HandleSkillTreesActivate, http.MethodPost, "/skilltrees/activate-node-level/st_offense/node_seq/1", nil)
	if act2["error"] != nil {
		t.Fatalf("activate node_seq L1 failed: %v", act2["error"])
	}

	// 3. node_courage L1 requires T1 core unlock first -> activating while locked must fail
	lockedAct := doJSONReq(t, h.HandleSkillTreesActivate, http.MethodPost, "/skilltrees/activate-node-level/st_offense/node_courage/1", nil)
	if lockedAct["error"] != "node_locked" {
		t.Fatalf("expected node_locked for node_courage L1, got %v", lockedAct["error"])
	}

	// 4. Buy 1x mastery_core_tier1 (75 HC) from store, then unlock & activate node_courage L1
	buyDoc := doJSONReq(t, h.HandleGameStoreBuy, http.MethodPost, "/gamestore/buy", map[string]any{
		"items": []any{map[string]any{"pricing_id": "mastery_core_tier1", "quantity": 1}},
	})
	if buyDoc["error"] != nil {
		t.Fatalf("buy mastery_core_tier1 failed: %v", buyDoc["error"])
	}
	if st.InventoryCount("mastery_core_tier1") != 1 {
		t.Fatalf("expected 1 mastery_core_tier1, got %d", st.InventoryCount("mastery_core_tier1"))
	}
	unlockDoc := doJSONReq(t, h.HandleSkillTreesUnlock, http.MethodPost, "/skilltrees/unlock-node-level/st_offense/node_courage/1", nil)
	if unlockDoc["error"] != nil {
		t.Fatalf("unlock node_courage L1 failed: %v", unlockDoc["error"])
	}
	act3 := doJSONReq(t, h.HandleSkillTreesActivate, http.MethodPost, "/skilltrees/activate-node-level/st_offense/node_courage/1", nil)
	if act3["error"] != nil {
		t.Fatalf("activate node_courage L1 failed: %v", act3["error"])
	}
	if rem := h.GD.MasteryPointsRemaining(st, 30); rem != 23 {
		t.Fatalf("expected 23 SP remaining (26-3), got %d", rem)
	}

	// 5. Reset st_offense: SP refunded to 26, node_courage L1 remains unlocked
	resetDoc := doJSONReq(t, h.HandleSkillTreesReset, http.MethodPost, "/skilltrees/reset-tree-progress/st_offense", nil)
	if resetDoc["error"] != nil {
		t.Fatalf("reset st_offense failed: %v", resetDoc["error"])
	}
	if rem := h.GD.MasteryPointsRemaining(st, 30); rem != 26 {
		t.Fatalf("expected 26 SP after reset, got %d", rem)
	}
	ms := st.LoadMasteries()
	if !ms.Unlocked["node_courage"]["1"] {
		t.Fatalf("expected node_courage L1 to stay unlocked after reset")
	}
}

func TestMasteryMuseumFreeUnlockAndXPBoost(t *testing.T) {
	h, st := newMasteryTestStage(t, "museum")
	// Museum can activate Tier 1/2 nodes directly without buying cores
	for _, path := range []string{
		"/skilltrees/activate-node-level/st_offense/node_off_root/1",
		"/skilltrees/activate-node-level/st_offense/node_seq/1",
		"/skilltrees/activate-node-level/st_offense/node_courage/1",
	} {
		doc := doJSONReq(t, h.HandleSkillTreesActivate, http.MethodPost, path, nil)
		if doc["error"] != nil {
			t.Fatalf("museum activate %s failed: %v", path, doc["error"])
		}
	}
	if rem := h.GD.MasteryPointsRemaining(st, 60); rem != 53 {
		t.Fatalf("expected 53 SP remaining in museum, got %d", rem)
	}

	// XP Boost story distribution + activation multiplier
	if fb, mb := gamedata.StoryXPBoostRewards("1.1.1"); fb != "xp_boost_t1" || mb != "xp_boost_t2" {
		t.Fatalf("Act 1 boost drops mismatch: %s / %s", fb, mb)
	}
	if fb, mb := gamedata.StoryXPBoostRewards("2.1.1"); fb != "xp_boost_t2" || mb != "xp_boost_t3" {
		t.Fatalf("Act 2 boost drops mismatch: %s / %s", fb, mb)
	}
	if fb, mb := gamedata.StoryXPBoostRewards("3.1.1"); fb != "" || mb != "" {
		t.Fatalf("Act 3 non-end quest should not drop boost: %s / %s", fb, mb)
	}
	if fb, mb := gamedata.StoryXPBoostRewards("3.1.6"); fb != "" || mb != "xp_boost_t3" {
		t.Fatalf("Act 3 chapter-end boost drop mismatch: %s / %s", fb, mb)
	}

	_ = st.UpdateInventoryCount("xp_boost_t3", 1)
	useDoc := doJSONReq(t, h.HandleGameStoreUse, http.MethodPost, "/gamestore/use", map[string]any{
		"items": []any{map[string]any{"item_name": "xp_boost_t3"}},
	})
	if useDoc["error"] != nil {
		t.Fatalf("use xp_boost_t3 failed: %v", useDoc["error"])
	}
	if mult := h.GD.ActiveXPBoostMultiplier(st, time.Now().Unix()); mult != 2.0 {
		t.Fatalf("expected 2.0x XP boost multiplier, got %.2f", mult)
	}
}

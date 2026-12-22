package handlers

import (
	"bytes"
	"encoding/json"
	"net/http"
	"net/http/httptest"
	"path/filepath"
	"testing"

	"tftf-server/internal/gamedata"
	"tftf-server/internal/store"
)

func TestForgeMultiFodderCap75AndUnlock100(t *testing.T) {
	workDir := filepath.Join("..", "..", "..")
	gd := gamedata.Load(workDir, "progression")
	st := store.New(t.TempDir(), workDir)
	h := &Stage1{GD: gd, Store: st}

	target := "motormaster_gs_voyager2015_3s"
	fodderSame := "motormaster_gs_voyager2015_2s"
	fodderOther1 := "ironhide_cin_rotf_2s"
	fodderOther2 := "cheetor_bw_transmetal_2s"
	fodderOther3 := "slipstream_gs_2s"
	fodderOther4 := "prowl_gs_deluxe2016_2s"

	// Seed owned bots and set 3-star Motormaster to forge level 74 / 75.
	starters := gd.OwnedBots(st)
	for _, b := range []string{target, fodderSame, fodderOther1, fodderOther2, fodderOther3, fodderOther4} {
		st.GrantOwnedBot(starters, b)
	}
	if err := st.SaveForgeState(target, store.ForgeState{Flvl: 74, Fxp: 0, Mfl: 75, Discount: 0}); err != nil {
		t.Fatalf("seed forge state: %v", err)
	}

	beforeEntry := gd.BuildHeroEntryWithForge(st, target, st.LoadAllHeroProgress())
	beforeRating, _ := beforeEntry["rating"].(int)

	// Step 1: Feed 4 non-matching 2-star bots (total > 561 XP) -> must hit 75 and stay capped at mfl=75.
	req1 := httptest.NewRequest(http.MethodPost, "/bcg/sell-hero",
		bytes.NewBufferString(`{"bids":["ironhide_cin_rotf_2s","cheetor_bw_transmetal_2s","slipstream_gs_2s","prowl_gs_deluxe2016_2s"],"target":"motormaster_gs_voyager2015_3s","type":"forge"}`))
	rec1 := httptest.NewRecorder()
	h.HandleSellHero(rec1, req1)
	if rec1.Code != http.StatusOK {
		t.Fatalf("sell-hero step 1 code=%d body=%s", rec1.Code, rec1.Body.String())
	}
	var resp1 struct {
		Result struct {
			Flvl    int `json:"flvl"`
			Mfl     int `json:"mfl"`
			Updates struct {
				Heroes []struct {
					BID    string `json:"bid"`
					Flvl   int    `json:"flvl"`
					Mfl    int    `json:"mfl"`
					Rating int    `json:"rating"`
				} `json:"heroes"`
			} `json:"updates"`
			Deletes struct {
				Heroes []struct {
					BID string `json:"bid"`
				} `json:"heroes"`
			} `json:"deletes"`
		} `json:"result"`
		Async []struct {
			Component string `json:"component"`
			Message   string `json:"message"`
		} `json:"async"`
	}
	if err := json.Unmarshal(rec1.Body.Bytes(), &resp1); err != nil {
		t.Fatalf("unmarshal step 1: %v", err)
	}
	if resp1.Result.Flvl != 75 || resp1.Result.Mfl != 75 {
		t.Fatalf("step 1 expected flvl=75 mfl=75, got flvl=%d mfl=%d", resp1.Result.Flvl, resp1.Result.Mfl)
	}
	if len(resp1.Result.Updates.Heroes) != 1 || resp1.Result.Updates.Heroes[0].Rating <= beforeRating {
		t.Fatalf("expected updated hero rating > %d, got %+v", beforeRating, resp1.Result.Updates.Heroes)
	}
	if len(resp1.Result.Deletes.Heroes) != 4 {
		t.Fatalf("expected 4 deleted fodder heroes, got %d", len(resp1.Result.Deletes.Heroes))
	}
	if len(resp1.Async) == 0 || resp1.Async[0].Component != "BCGManager" || resp1.Async[0].Message != "heroes-updated" {
		t.Fatalf("expected BCGManager/heroes-updated async message, got %+v", resp1.Async)
	}

	// Step 2: Feed same-character lower-star (2-star Motormaster) -> must unlock mfl=100 and persist across BuildUserData.
	req2 := httptest.NewRequest(http.MethodPost, "/bcg/sell-hero",
		bytes.NewBufferString(`{"bids":["motormaster_gs_voyager2015_2s"],"target":"motormaster_gs_voyager2015_3s","type":"forge"}`))
	rec2 := httptest.NewRecorder()
	h.HandleSellHero(rec2, req2)
	if rec2.Code != http.StatusOK {
		t.Fatalf("sell-hero step 2 code=%d body=%s", rec2.Code, rec2.Body.String())
	}
	var resp2 struct {
		Result struct {
			Flvl int `json:"flvl"`
			Mfl  int `json:"mfl"`
		} `json:"result"`
	}
	if err := json.Unmarshal(rec2.Body.Bytes(), &resp2); err != nil {
		t.Fatalf("unmarshal step 2: %v", err)
	}
	if resp2.Result.Mfl != 100 {
		t.Fatalf("step 2 expected mfl=100 unlock, got mfl=%d flvl=%d", resp2.Result.Mfl, resp2.Result.Flvl)
	}

	// Verify persistence on fresh BuildUserData (simulated restart): target has mfl=100, fodder removed.
	ud := gd.BuildUserData(st)
	updates, _ := ud["updates"].(map[string]any)
	heroes, _ := updates["heroes"].([]map[string]any)
	foundTarget := false
	for _, hero := range heroes {
		bid, _ := hero["bid"].(string)
		if bid == fodderSame || bid == fodderOther1 {
			t.Fatalf("consumed fodder %s still present in BuildUserData", bid)
		}
		if bid == target {
			foundTarget = true
			if hero["mfl"] != 100 || hero["flvl"].(int) < 75 {
				t.Fatalf("persisted target mismatch: flvl=%v mfl=%v", hero["flvl"], hero["mfl"])
			}
		}
	}
	if !foundTarget {
		t.Fatalf("target %s missing from BuildUserData", target)
	}
}

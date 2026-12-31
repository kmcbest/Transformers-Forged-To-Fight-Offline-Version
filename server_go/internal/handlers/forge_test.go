package handlers

import (
	"bytes"
	"encoding/json"
	"net/http"
	"net/http/httptest"
	"path/filepath"
	"strings"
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

func TestForgeShardRefundRules(t *testing.T) {
	workDir := filepath.Join("..", "..", "..")
	gd := gamedata.Load(workDir, "progression")
	st := store.New(t.TempDir(), workDir)
	h := &Stage1{GD: gd, Store: st}

	target5 := "optimusprime_cin_tf"
	target4 := "optimusprime_cin_tf_4s"
	target3 := "optimusprime_cin_tf_3s"
	fodder1 := "bumblebee_cin_dotm_1s"
	fodder2Bot := "ironhide_cin_rotf_2s"
	fodder4Bot := "ironhide_cin_rotf_4s"
	fodder2Shark := "sharkticon_gs_brawler_2s"
	fodder3Shark := "sharkticon_gs_warrior_3s"
	fodder4Shark := "sharkticon_gs_tactician_4s"

	starters := gd.OwnedBots(st)
	for _, b := range []string{target5, target4, target3, fodder1, fodder2Bot, fodder4Bot, fodder2Shark, fodder3Shark, fodder4Shark} {
		st.GrantOwnedBot(starters, b)
	}

	postForge := func(target string, bids ...string) (map[string]int, []map[string]any) {
		body, _ := json.Marshal(map[string]any{
			"bids":   bids,
			"target": target,
			"type":   "forge",
		})
		req := httptest.NewRequest(http.MethodPost, "/bcg/sell-hero", bytes.NewReader(body))
		rec := httptest.NewRecorder()
		h.HandleSellHero(rec, req)
		if rec.Code != http.StatusOK {
			t.Fatalf("sell-hero target=%s bids=%v code=%d body=%s", target, bids, rec.Code, rec.Body.String())
		}
		var resp struct {
			Result struct {
				ShardBreakdown map[string]int   `json:"shardBreakdown"`
				Redeemers      []map[string]any `json:"redeemers"`
			} `json:"result"`
		}
		if err := json.Unmarshal(rec.Body.Bytes(), &resp); err != nil {
			t.Fatalf("unmarshal sell-hero: %v", err)
		}
		return resp.Result.ShardBreakdown, resp.Result.Redeemers
	}

	// 1. 1-star fodder returns zero shards (no crystal_2star_bot).
	bd1, red1 := postForge(target3, fodder1)
	if len(bd1) != 0 {
		t.Fatalf("1-star fodder expected no shards, got %+v", bd1)
	}
	for _, r := range red1 {
		if r["t"] == "gf" {
			t.Fatalf("1-star fodder should not grant gf redeemer, got %+v", r)
		}
	}

	// 2. Regular 2★ -> crystal_3star_bot, regular 4★ -> crystal_5star_bot.
	bdBot, _ := postForge(target5, fodder2Bot, fodder4Bot)
	if bdBot["crystal_3star_bot"] <= 0 || bdBot["crystal_5star_bot"] <= 0 {
		t.Fatalf("expected 3★ and 5★ bot shards for regular 2★/4★ fodder, got %+v", bdBot)
	}
	if gd.FragmentCount(st, "crystal_3star_bot") != bdBot["crystal_3star_bot"] ||
		gd.FragmentCount(st, "crystal_5star_bot") != bdBot["crystal_5star_bot"] {
		t.Fatalf("persisted bot shard counts mismatch: breakdown=%+v", bdBot)
	}

	// 3. Sharkticons: 2★ -> crystal_3star_shark; 3★ -> crystal_4star_shark.
	bdShark23, _ := postForge(target4, fodder2Shark, fodder3Shark)
	if bdShark23["crystal_3star_shark"] <= 0 || bdShark23["crystal_4star_shark"] <= 0 {
		t.Fatalf("expected 3★ and 4★ shark shards for 2★/3★ sharkticon fodder, got %+v", bdShark23)
	}
	before4Shark := gd.FragmentCount(st, "crystal_4star_shark")

	// 4. 4★ Sharkticon fed into 5★ bot must return equal amount of crystal_4star_shark (NOT 5★ shark/bot).
	bdShark4, _ := postForge(target5, fodder4Shark)
	if bdShark4["crystal_4star_shark"] <= 0 {
		t.Fatalf("expected 4★ sharkticon fodder to grant crystal_4star_shark, got %+v", bdShark4)
	}
	if len(bdShark4) != 1 {
		t.Fatalf("4★ sharkticon fodder must ONLY grant crystal_4star_shark, got %+v", bdShark4)
	}
	if got := gd.FragmentCount(st, "crystal_4star_shark"); got != before4Shark+bdShark4["crystal_4star_shark"] {
		t.Fatalf("expected persisted crystal_4star_shark=%d, got %d", before4Shark+bdShark4["crystal_4star_shark"], got)
	}
}

func TestForgeClearsProgressAndRepullResetsToR1L1(t *testing.T) {
	workDir := filepath.Join("..", "..", "..")
	gd := gamedata.Load(workDir, "progression")
	st := store.New(t.TempDir(), workDir)
	h := &Stage1{GD: gd, Store: st}

	target5 := "optimusprime_cin_tf"
	fodder4 := "ironhide_cin_rotf_4s"
	starters := gd.OwnedBots(st)
	st.GrantOwnedBot(starters, target5)
	st.GrantOwnedBot(starters, fodder4)

	// Upgrade and forge the 4-star fodder before feeding it to the 5-star target.
	if err := st.SaveHeroProgress(fodder4, 4, 40, 1234, 35); err != nil {
		t.Fatalf("seed fodder hero progress: %v", err)
	}
	if err := st.SaveForgeState(fodder4, store.ForgeState{Flvl: 42, Fxp: 88, Mfl: 100, Discount: 1}); err != nil {
		t.Fatalf("seed fodder forge state: %v", err)
	}

	body, _ := json.Marshal(map[string]any{
		"bids":   []string{fodder4},
		"target": target5,
		"type":   "forge",
	})
	req := httptest.NewRequest(http.MethodPost, "/bcg/sell-hero", bytes.NewReader(body))
	rec := httptest.NewRecorder()
	h.HandleSellHero(rec, req)
	if rec.Code != http.StatusOK {
		t.Fatalf("sell-hero failed: code=%d body=%s", rec.Code, rec.Body.String())
	}

	// 1. After forging, fodder4 must have no leftover progress or forge state.
	if _, exists := st.LoadAllHeroProgress()[fodder4]; exists {
		t.Fatalf("expected %s to be deleted from .fakeserver-heroes after forge", fodder4)
	}
	if fst := st.ReadForgeState(fodder4); fst.Flvl != 0 || fst.Fxp != 0 || fst.Mfl != 75 || fst.Discount != 0 {
		t.Fatalf("expected %s forge state to reset after forge, got %+v", fodder4, fst)
	}

	// 2. Legacy dirty-save fallback: simulate a save where fodder4 is unowned but still has stale progress/forge rows,
	// then re-pull it from a 4-star crystal and verify the returned hero entry is strictly R1 L1 Sig0 Flvl0.
	if err := st.SaveHeroProgress(fodder4, 3, 30, 500, 20); err != nil {
		t.Fatalf("seed legacy stale hero progress: %v", err)
	}
	if err := st.SaveForgeState(fodder4, store.ForgeState{Flvl: 25, Fxp: 40, Mfl: 100, Discount: 1}); err != nil {
		t.Fatalf("seed legacy stale forge state: %v", err)
	}

	// Find a deterministic roll that picks fodder4 from crystal_4star_bot.
	pool := make([]string, 0, len(gd.RosterList))
	for _, r := range gd.RosterList {
		if r.BID != "fte_marissa_t1" && !strings.HasPrefix(r.BID, "sharkticon_") {
			pool = append(pool, r.BID)
		}
	}
	idx := -1
	for i, base := range pool {
		if gamedata.StarBID(base, 4) == fodder4 {
			idx = i
			break
		}
	}
	if idx < 0 {
		t.Fatalf("%s not found in 4-star pool", fodder4)
	}

	gd.SetTokenCount(st, "crystal_4star_bot", 1)
	pickRes := gd.GachaPick(st, "crystal_4star_bot", "token", 1, []int{(len(pool) + idx) * 100})
	if pickRes["error"] != nil {
		t.Fatalf("GachaPick failed: %v", pickRes["error"])
	}

	allProg := st.LoadAllHeroProgress()
	if _, exists := allProg[fodder4]; exists {
		t.Fatalf("expected stale hero progress for %s to be cleared on fresh crystal pull", fodder4)
	}
	entry := gd.BuildHeroEntryWithForge(st, fodder4, allProg)
	if entry["rank"] != 1 || entry["level"] != 1 || entry["sig_lvl"] != 0 || entry["flvl"] != 0 || entry["mfl"] != 75 {
		t.Fatalf("expected re-pulled %s to be R1 L1 Sig0 Flvl0 Mfl75, got rank=%v level=%v sig=%v flvl=%v mfl=%v",
			fodder4, entry["rank"], entry["level"], entry["sig_lvl"], entry["flvl"], entry["mfl"])
	}
}

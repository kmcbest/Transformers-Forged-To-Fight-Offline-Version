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

func TestRaidThreeSlotLineupAndSelfBaseActivate(t *testing.T) {
	workDir := filepath.Join("..", "..", "..")
	gd := gamedata.Load(workDir, "museum")
	st := store.New(t.TempDir(), workDir)
	h := &Stage1{GD: gd, Store: st}

	// Set a custom base placement with 2 distinct boss defenders and an active base shield.
	customPlacements := map[string]any{
		"self-boss-1": map[string]any{
			"entityType": "boss",
			"key":        "optimusprime_cin_tf",
			"level":      30,
		},
		"self-boss-2": map[string]any{
			"entityType": "boss",
			"key":        "megatron_gs_leader2015",
			"level":      40,
		},
	}
	if err := st.WriteRaidSub("base", map[string]any{"placements": customPlacements}); err != nil {
		t.Fatalf("write base placements: %v", err)
	}
	shieldUntil := time.Now().Unix() + 7200
	if err := st.WriteRaidSub("network", map[string]any{"uid": "10001", "shield": shieldUntil}); err != nil {
		t.Fatalf("write network shield: %v", err)
	}

	// 1. Find raid matches:
	//    Slot 0 = [塞伯坦之魂]龙欣 (7 Sharkticons, top defender sharkticon_gs_kabam)
	//    Slot 1 = [重生]我的基地 (player's 2 custom defenders)
	//    Slot 2 = [塞伯坦联盟]十三元祖随机 (7 random unique bots from roster)
	reqFind := httptest.NewRequest(http.MethodPost, "/matches/find-match/raid", bytes.NewBufferString(`{}`))
	recFind := httptest.NewRecorder()
	h.HandleRaidFindMatch(recFind, reqFind)
	if recFind.Code != http.StatusOK {
		t.Fatalf("find-match code=%d body=%s", recFind.Code, recFind.Body.String())
	}
	var findResp struct {
		Result struct {
			Matches []struct {
				UID   string `json:"uid"`
				Name  string `json:"n"`
				Power int    `json:"pi"`
				Top   string `json:"td"`
			} `json:"matches"`
		} `json:"result"`
	}
	if err := json.Unmarshal(recFind.Body.Bytes(), &findResp); err != nil {
		t.Fatalf("unmarshal find-match: %v", err)
	}
	if len(findResp.Result.Matches) != 3 {
		t.Fatalf("want 3 raid offers, got %d", len(findResp.Result.Matches))
	}

	// Verify Slot 0: Longxin
	slot0 := findResp.Result.Matches[0]
	if slot0.UID != gamedata.LongxinBaseUID || slot0.Name != "[塞伯坦之魂]龙欣" || slot0.Top != "sharkticon_gs_kabam" {
		t.Fatalf("slot 0 (Longxin) mismatch: %+v", slot0)
	}

	// Verify Slot 1: My Base
	slot1 := findResp.Result.Matches[1]
	if slot1.UID != gamedata.SelfBaseUID || slot1.Name != "[重生]我的基地" {
		t.Fatalf("slot 1 (My Base) mismatch: %+v", slot1)
	}
	if slot1.Power <= 0 {
		t.Fatalf("slot 1 power=%d, want > 0", slot1.Power)
	}
	if slot1.Top != "optimusprime_cin_tf" && slot1.Top != "megatron_gs_leader2015" {
		t.Fatalf("slot 1 top defender=%q, want optimusprime_cin_tf or megatron_gs_leader2015", slot1.Top)
	}

	// Verify Slot 2: Thirteen Primes Random
	slot2 := findResp.Result.Matches[2]
	if slot2.UID != gamedata.ThirteenPrimesUID || slot2.Name != "[塞伯坦联盟]十三元祖随机" || slot2.Top == "" || slot2.Power <= 0 {
		t.Fatalf("slot 2 (Thirteen Primes) mismatch: %+v", slot2)
	}

	// 2. Activate match at midx=1 (self base) and verify raid starts without dropping player's shield.
	reqAct := httptest.NewRequest(http.MethodPost, "/matches/activate-match/raid",
		bytes.NewBufferString(`{"midx":1,"team":["optimus_gs_voyager","bumblebee_gs_deluxe"]}`))
	recAct := httptest.NewRecorder()
	h.HandleRaidActivateMatch(recAct, reqAct)
	if recAct.Code != http.StatusOK {
		t.Fatalf("activate-match code=%d body=%s", recAct.Code, recAct.Body.String())
	}
	state := st.LoadRaidState()
	if !gd.RaidHasActive(state) {
		t.Fatalf("expected active raid state after activating self base, body=%s", recAct.Body.String())
	}
	netAfter := st.ReadRaidSub("network")
	gotShield := int64(0)
	switch v := netAfter["shield"].(type) {
	case float64:
		gotShield = int64(v)
	case int64:
		gotShield = v
	case int:
		gotShield = int64(v)
	}
	if gotShield != shieldUntil {
		t.Fatalf("self-raid dropped shield: got %d, want %d", gotShield, shieldUntil)
	}

	// 3. Activate match at midx=0 (Longxin) and verify 4 Golden Hound relics (relic_hound / rlc38d) appear on the map.
	reqAct0 := httptest.NewRequest(http.MethodPost, "/matches/activate-match/raid",
		bytes.NewBufferString(`{"midx":0,"team":["optimus_gs_voyager","bumblebee_gs_deluxe"]}`))
	recAct0 := httptest.NewRecorder()
	h.HandleRaidActivateMatch(recAct0, reqAct0)
	if recAct0.Code != http.StatusOK {
		t.Fatalf("activate-match midx=0 code=%d body=%s", recAct0.Code, recAct0.Body.String())
	}
	if got := bytes.Count(recAct0.Body.Bytes(), []byte(`"modelId":"rlc38d"`)); got < 4 {
		t.Fatalf("expected 4 Golden Hound relics (rlc38d) in Longxin raid map, got %d", got)
	}

	// 4. Activate match at midx=2 (Thirteen Primes Random) and verify it starts cleanly too.
	reqAct2 := httptest.NewRequest(http.MethodPost, "/matches/activate-match/raid",
		bytes.NewBufferString(`{"midx":2,"team":["optimus_gs_voyager","bumblebee_gs_deluxe"]}`))
	recAct2 := httptest.NewRecorder()
	h.HandleRaidActivateMatch(recAct2, reqAct2)
	if recAct2.Code != http.StatusOK {
		t.Fatalf("activate-match midx=2 code=%d body=%s", recAct2.Code, recAct2.Body.String())
	}
	if !gd.RaidHasActive(st.LoadRaidState()) {
		t.Fatalf("expected active raid state after activating Thirteen Primes random base")
	}
}

func TestProgressionRaidDisabledAndMuseumModulesMaxed(t *testing.T) {
	workDir := filepath.Join("..", "..", "..")

	// Progression: raids must be disabled (notavailable) and no free maxed modules granted.
	gdProg := gamedata.Load(workDir, "progression")
	stProg := store.New(t.TempDir(), workDir)
	hProg := &Stage1{GD: gdProg, Store: stProg}
	reqFind := httptest.NewRequest(http.MethodPost, "/matches/find-match/raid", bytes.NewBufferString(`{}`))
	recFind := httptest.NewRecorder()
	hProg.HandleRaidFindMatch(recFind, reqFind)
	if !bytes.Contains(recFind.Body.Bytes(), []byte("notavailable")) {
		t.Fatalf("progression find-match/raid should return notavailable, got: %s", recFind.Body.String())
	}
	progUser := gdProg.BuildUserData(stProg)
	if heroes, ok := progUser["heroes"].([]map[string]any); ok {
		for _, he := range heroes {
			if he["entity_type"] == "tower" {
				t.Fatalf("progression should not grant maxed museum modules, found %v", he["bid"])
			}
		}
	}

	// Museum: all catalog modules granted at rank 5, level 50, sig 100, forge 100.
	gdMus := gamedata.Load(workDir, "museum")
	stMus := store.New(t.TempDir(), workDir)
	musUser := gdMus.BuildUserData(stMus)
	towerCount := 0
	if updates, ok := musUser["updates"].(map[string]any); ok {
		if heroes, ok := updates["heroes"].([]map[string]any); ok {
			for _, he := range heroes {
				if he["entity_type"] == "tower" {
					towerCount++
					if he["rank"] != 5 || he["level"] != 50 || he["sig_lvl"] != 100 || he["flvl"] != 100 || he["mfl"] != 100 {
						t.Fatalf("museum module %v not maxed: rank=%v level=%v sig=%v flvl=%v mfl=%v",
							he["bid"], he["rank"], he["level"], he["sig_lvl"], he["flvl"], he["mfl"])
					}
				}
			}
		}
	}
	if towerCount == 0 || towerCount != len(gdMus.Modules) {
		t.Fatalf("museum expected %d maxed modules, got %d", len(gdMus.Modules), towerCount)
	}
}

func TestSelfBaseRaidSkippedWhenEmpty(t *testing.T) {
	workDir := filepath.Join("..", "..", "..")
	gd := gamedata.Load(workDir, "museum")
	st := store.New(t.TempDir(), workDir)
	h := &Stage1{GD: gd, Store: st}

	// Explicitly store empty placements (no boss defenders).
	if err := st.WriteRaidSub("base", map[string]any{"placements": map[string]any{}}); err != nil {
		t.Fatalf("write empty base: %v", err)
	}

	reqFind := httptest.NewRequest(http.MethodPost, "/matches/find-match/raid", bytes.NewBufferString(`{}`))
	recFind := httptest.NewRecorder()
	h.HandleRaidFindMatch(recFind, reqFind)
	if recFind.Code != http.StatusOK {
		t.Fatalf("find-match code=%d body=%s", recFind.Code, recFind.Body.String())
	}
	var findResp struct {
		Result struct {
			Matches []struct {
				UID  string `json:"uid"`
				Name string `json:"n"`
			} `json:"matches"`
		} `json:"result"`
	}
	if err := json.Unmarshal(recFind.Body.Bytes(), &findResp); err != nil {
		t.Fatalf("unmarshal: %v", err)
	}
	if len(findResp.Result.Matches) != 3 {
		t.Fatalf("want 3 raid offers, got %d", len(findResp.Result.Matches))
	}
	if findResp.Result.Matches[0].UID != gamedata.LongxinBaseUID {
		t.Fatalf("slot 0 should still be Longxin, got %+v", findResp.Result.Matches[0])
	}
	if findResp.Result.Matches[1].UID == gamedata.SelfBaseUID {
		t.Fatalf("slot 1 should fall back when base has 0 defenders, got %+v", findResp.Result.Matches[1])
	}
	if findResp.Result.Matches[2].UID != gamedata.ThirteenPrimesUID {
		t.Fatalf("slot 2 should still be Thirteen Primes, got %+v", findResp.Result.Matches[2])
	}
}

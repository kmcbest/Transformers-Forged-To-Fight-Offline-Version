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

func TestCustomArenaOpponentsAndFindMatch(t *testing.T) {
	workDir := filepath.Join("..", "..", "..")
	gd := gamedata.Load(workDir, "museum")
	st := store.New(t.TempDir(), workDir)
	h := &Stage1{GD: gd, Store: st}

	// Set 3 valid + 1 invalid opponent BID; invalid should be ignored.
	body := bytes.NewBufferString(`{"opponents":["megatron_gs_leader2015","invalid_bot","solus_gs","grimlock_gs_mp08"]}`)
	req := httptest.NewRequest(http.MethodPost, "/pvp/set-custom-opponents", body)
	rec := httptest.NewRecorder()
	h.HandlePvP(rec, req)
	if rec.Code != http.StatusOK {
		t.Fatalf("set-custom-opponents code=%d body=%s", rec.Code, rec.Body.String())
	}

	// Verify persisted via get-custom-opponents.
	reqGet := httptest.NewRequest(http.MethodGet, "/pvp/get-custom-opponents", nil)
	recGet := httptest.NewRecorder()
	h.HandlePvP(recGet, reqGet)
	var gotGet struct {
		Result struct {
			Opponents []string `json:"opponents"`
		} `json:"result"`
	}
	if err := json.Unmarshal(recGet.Body.Bytes(), &gotGet); err != nil {
		t.Fatalf("unmarshal get: %v", err)
	}
	want := []string{"megatron_gs_leader2015", "solus_gs", "grimlock_gs_mp08"}
	if len(gotGet.Result.Opponents) != 3 {
		t.Fatalf("want 3 opponents, got %v", gotGet.Result.Opponents)
	}
	for i := range want {
		if gotGet.Result.Opponents[i] != want[i] {
			t.Fatalf("opponents[%d]=%q, want %q", i, gotGet.Result.Opponents[i], want[i])
		}
	}

	// Verify find-custom-match returns 3 squads and slot 0 is the custom squad.
	reqFind := httptest.NewRequest(http.MethodPost, "/pvp/find-custom-match", bytes.NewBufferString(`{}`))
	recFind := httptest.NewRecorder()
	h.HandlePvP(recFind, reqFind)
	var gotFind struct {
		Result struct {
			Opponents []struct {
				Slot     int      `json:"slot"`
				IsCustom bool     `json:"isCustom"`
				Bids     []string `json:"bids"`
				Heroes   []any    `json:"heroes"`
			} `json:"opponents"`
		} `json:"result"`
	}
	if err := json.Unmarshal(recFind.Body.Bytes(), &gotFind); err != nil {
		t.Fatalf("unmarshal find: %v", err)
	}
	if len(gotFind.Result.Opponents) != 3 {
		t.Fatalf("want 3 squads, got %d", len(gotFind.Result.Opponents))
	}
	slot0 := gotFind.Result.Opponents[0]
	if !slot0.IsCustom || len(slot0.Bids) != 3 || slot0.Bids[0] != "megatron_gs_leader2015" || slot0.Bids[1] != "solus_gs" || slot0.Bids[2] != "grimlock_gs_mp08" {
		t.Fatalf("slot 0 mismatch: %+v", slot0)
	}
	if len(slot0.Heroes) != 3 {
		t.Fatalf("slot 0 expected 3 hero detail objects, got %d", len(slot0.Heroes))
	}
}

func TestCustomArenaFull3v3Lifecycle(t *testing.T) {
	workDir := filepath.Join("..", "..", "..")
	gd := gamedata.Load(workDir, "museum")
	st := store.New(t.TempDir(), workDir)
	h := &Stage1{GD: gd, Store: st}

	// 1. Save custom opponent squad (mirror allowed: solus_gs on both sides).
	reqSet := httptest.NewRequest(http.MethodPost, "/pvp/set-custom-opponents",
		bytes.NewBufferString(`{"opponents":["solus_gs","sharkticon_gs_kabam","megatronus_gs_kabam"]}`))
	recSet := httptest.NewRecorder()
	h.HandlePvP(recSet, reqSet)
	if recSet.Code != http.StatusOK {
		t.Fatalf("set-custom-opponents failed: %d", recSet.Code)
	}

	// 2. FindArenaOpponent -> state=selecting, slot 0 team matches custom opponents.
	reqFind := httptest.NewRequest(http.MethodPost, "/pvp/find-arena-opponent",
		bytes.NewBufferString(`{"arenaID":"custom_arena","heroes":["solus_gs","grimlock_gs_mp08","optimusprime_cin_tf"]}`))
	recFind := httptest.NewRecorder()
	h.HandlePvP(recFind, reqFind)
	if recFind.Code != http.StatusOK {
		t.Fatalf("find-arena-opponent failed: %d %s", recFind.Code, recFind.Body.String())
	}
	var findResp struct {
		Result struct {
			PvPMatchData []struct {
				PID       string `json:"pid"`
				State     string `json:"state"`
				Opponents []struct {
					Team []struct {
						BID string `json:"bid"`
					} `json:"team"`
					Matchups []struct {
						FightId string `json:"fightId"`
					} `json:"matchups"`
				} `json:"opponents"`
			} `json:"pvpMatchData"`
		} `json:"result"`
	}
	if err := json.Unmarshal(recFind.Body.Bytes(), &findResp); err != nil {
		t.Fatalf("unmarshal find-arena-opponent: %v", err)
	}
	if len(findResp.Result.PvPMatchData) != 1 || findResp.Result.PvPMatchData[0].State != "selecting" {
		t.Fatalf("unexpected match data: %+v", findResp.Result.PvPMatchData)
	}
	op0 := findResp.Result.PvPMatchData[0].Opponents[0]
	if len(op0.Team) != 3 || op0.Team[0].BID != "solus_gs" || op0.Team[1].BID != "sharkticon_gs_kabam" || op0.Team[2].BID != "megatronus_gs_kabam" {
		t.Fatalf("slot 0 team mismatch: %+v", op0.Team)
	}

	// 3. SelectOpponent index=0 -> state=locking_in.
	reqSel := httptest.NewRequest(http.MethodPost, "/pvp/select-opponent",
		bytes.NewBufferString(`{"pid":"custom_arena","index":0,"oid":900001}`))
	recSel := httptest.NewRecorder()
	h.HandlePvP(recSel, reqSel)
	if recSel.Code != http.StatusOK || !bytes.Contains(recSel.Body.Bytes(), []byte(`"state":"locking_in"`)) {
		t.Fatalf("select-opponent unexpected: %d %s", recSel.Code, recSel.Body.String())
	}

	// 4. LockIn with reordered heroes -> state=active.
	reqLock := httptest.NewRequest(http.MethodPost, "/pvp/lockin",
		bytes.NewBufferString(`{"pid":"custom_arena","heroes":["grimlock_gs_mp08","solus_gs","optimusprime_cin_tf"]}`))
	recLock := httptest.NewRecorder()
	h.HandlePvP(recLock, reqLock)
	if recLock.Code != http.StatusOK || !bytes.Contains(recLock.Body.Bytes(), []byte(`"state":"active"`)) {
		t.Fatalf("lockin unexpected: %d %s", recLock.Code, recLock.Body.String())
	}

	// 5. Play all 3 fights: activate + resolve -> final state=rewarding.
	for i := 0; i < 3; i++ {
		reqAct := httptest.NewRequest(http.MethodPost, "/matches/activate-match/pvp_fight",
			bytes.NewBufferString(`{"pid":"custom_arena"}`))
		recAct := httptest.NewRecorder()
		h.HandlePvP(recAct, reqAct)
		if recAct.Code != http.StatusOK || !bytes.Contains(recAct.Body.Bytes(), []byte(`"matchAttributes"`)) {
			t.Fatalf("activate fight %d failed: %d %s", i, recAct.Code, recAct.Body.String())
		}
		reqRes := httptest.NewRequest(http.MethodPost, "/matches/resolve-match/pvp_fight",
			bytes.NewBufferString(`{"matchResults":{"result":"WON"}}`))
		recRes := httptest.NewRecorder()
		h.HandlePvP(recRes, reqRes)
		if recRes.Code != http.StatusOK {
			t.Fatalf("resolve fight %d failed: %d", i, recRes.Code)
		}
		if i == 2 && !bytes.Contains(recRes.Body.Bytes(), []byte(`"state":"rewarding"`)) {
			t.Fatalf("expected rewarding after 3rd fight, got: %s", recRes.Body.String())
		}
	}
}

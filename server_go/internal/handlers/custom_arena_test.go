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

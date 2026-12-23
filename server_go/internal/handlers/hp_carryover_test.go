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

func TestStoryHPCarryOverAndKO(t *testing.T) {
	workDir := filepath.Join("..", "..", "..")
	gd := gamedata.Load(workDir, "progression")
	st := store.New(t.TempDir(), workDir)
	h := &Stage1{GD: gd, Store: st}

	team := []string{"ratchet_gs_kabam_2s", "ironhide_cin_rotf_2s", "fte_optimus_gs_t3_2s"}
	st.SetSavedQuestTeam(team)
	s := st.LoadState()
	s.ActiveQID = "2.1.1"
	upsertPosition(&s, store.Position{QID: "2.1.1", X: 1, Y: 1, Pending: true})
	_ = st.SaveState(s)

	// 1. WIN (not WON) with string hp_percent and base BID -> must persist 0.42 under star-suffixed BID.
	reqWin := httptest.NewRequest(http.MethodPost, "/matches/resolve-match/quests_fight",
		bytes.NewBufferString(`{"qid":"2.1.1-0","result":"WIN","game_stats":{"player_0_stats":{"char":"ratchet_gs_kabam","hp_percent":"0.42"},"player_1_stats":{"hp_percent":0}}}`))
	recWin := httptest.NewRecorder()
	h.HandleResolveQuestFight(recWin, reqWin)
	if recWin.Code != http.StatusOK {
		t.Fatalf("win code=%d body=%s", recWin.Code, recWin.Body.String())
	}
	hps := st.LoadQuestHeroHPs()
	if hps["ratchet_gs_kabam_2s"] < 0.41 || hps["ratchet_gs_kabam_2s"] > 0.43 {
		t.Fatalf("expected ratchet hp~0.42, got %+v", hps)
	}

	// 2. DEFEAT inside matchResults -> must persist KO (0.0) and enemy remaining hp (0.35).
	reqLose := httptest.NewRequest(http.MethodPost, "/matches/resolve-match/quests_fight",
		bytes.NewBufferString(`{"qid":"2.1.1-0","matchResults":{"result":"DEFEAT"},"game_stats":{"player_0_stats":{"char":"ironhide_cin_rotf_2s","hp_percent":0.15},"player_1_stats":{"hp_percent":0.35}}}`))
	recLose := httptest.NewRecorder()
	h.HandleResolveQuestFight(recLose, reqLose)
	if recLose.Code != http.StatusOK {
		t.Fatalf("lose code=%d body=%s", recLose.Code, recLose.Body.String())
	}
	hps = st.LoadQuestHeroHPs()
	if hps["ironhide_cin_rotf_2s"] != 0.0 {
		t.Fatalf("expected ironhide KO=0.0, got %+v", hps)
	}
	ehps := st.LoadQuestEnemyHPs()
	if ehps["2.1.1|1,1"] < 0.34 || ehps["2.1.1|1,1"] > 0.36 {
		t.Fatalf("expected enemy hp~0.35, got %+v", ehps)
	}

	// Verify response payload carries persisted teamData HP fractions.
	var env struct {
		Async []struct {
			Message string          `json:"message"`
			Payload json.RawMessage `json:"payload"`
		} `json:"async"`
	}
	if err := json.Unmarshal(recLose.Body.Bytes(), &env); err != nil {
		t.Fatalf("unmarshal: %v", err)
	}
	if len(env.Async) == 0 || env.Async[0].Message != "match-resolved" {
		t.Fatalf("missing match-resolved async: %+v", env.Async)
	}
	var resolved struct {
		TeamData struct {
			Heroes map[string]struct {
				HP float64 `json:"hp"`
			} `json:"heroes"`
		} `json:"teamData"`
	}
	if err := json.Unmarshal(env.Async[0].Payload, &resolved); err != nil {
		t.Fatalf("unmarshal payload: %v", err)
	}
	if resolved.TeamData.Heroes["ironhide_cin_rotf_2s"].HP != 0.0 {
		t.Fatalf("expected teamData KO=0.0, got %+v", resolved.TeamData.Heroes)
	}
	if resolved.TeamData.Heroes["ratchet_gs_kabam_2s"].HP < 0.41 {
		t.Fatalf("expected teamData ratchet~0.42, got %+v", resolved.TeamData.Heroes)
	}
}

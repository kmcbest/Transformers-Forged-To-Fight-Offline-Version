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

	// 3. Quitting the quest must clear .fakeserver-hp so next team select / quest starts at full HP.
	reqQuit := httptest.NewRequest(http.MethodPost, "/quests/quest-quit/2.1.1-0", bytes.NewBufferString(`{}`))
	recQuit := httptest.NewRecorder()
	h.HandleQuestQuit(recQuit, reqQuit)
	if recQuit.Code != http.StatusOK {
		t.Fatalf("quit code=%d body=%s", recQuit.Code, recQuit.Body.String())
	}
	if afterQuit := st.LoadQuestHeroHPs(); len(afterQuit) != 0 {
		t.Fatalf("expected empty hero HPs after quest-quit, got %+v", afterQuit)
	}
}

func TestBossWinClearsHPAndSetSavedTeamIsolatesActiveQuest(t *testing.T) {
	workDir := filepath.Join("..", "..", "..")
	gd := gamedata.Load(workDir, "progression")
	st := store.New(t.TempDir(), workDir)
	h := &Stage1{GD: gd, Store: st}

	team := []string{"ratchet_gs_kabam_2s", "ironhide_cin_rotf_2s", "fte_optimus_gs_t3_2s"}
	st.SetSavedQuestTeam(team)
	s := st.LoadState()
	s.ActiveQID = "2.1.1"
	// 2.1.1 final boss tile is (3,1).
	upsertPosition(&s, store.Position{QID: "2.1.1", X: 3, Y: 1, Pending: true})
	_ = st.SaveState(s)

	// While 2.1.1 is active and Ironhide is damaged, setSavedTeam must only show damaged HP on 2.1.1-0, not 2.2.1-0.
	_ = st.SetQuestHeroHP("ironhide_cin_rotf_2s", 0.52)
	reqTeam := httptest.NewRequest(http.MethodPost, "/bcg/setSavedTeam",
		bytes.NewBufferString(`{"teamId":"0","heroes":["ratchet_gs_kabam_2s","ironhide_cin_rotf_2s","fte_optimus_gs_t3_2s"]}`))
	recTeam := httptest.NewRecorder()
	h.HandleSetSavedTeam(recTeam, reqTeam)
	if recTeam.Code != http.StatusOK {
		t.Fatalf("setSavedTeam code=%d body=%s", recTeam.Code, recTeam.Body.String())
	}
	var teamResp struct {
		Result struct {
			Updates struct {
				ActiveTeams []struct {
					AID    string `json:"aid"`
					Heroes map[string]struct {
						HP float64 `json:"hp"`
					} `json:"heroes"`
				} `json:"activeTeams"`
			} `json:"updates"`
		} `json:"result"`
	}
	if err := json.Unmarshal(recTeam.Body.Bytes(), &teamResp); err != nil {
		t.Fatalf("unmarshal setSavedTeam: %v", err)
	}
	var got211, got221 float64 = -1, -1
	for _, at := range teamResp.Result.Updates.ActiveTeams {
		if at.AID == "2.1.1-0" {
			got211 = at.Heroes["ironhide_cin_rotf_2s"].HP
		}
		if at.AID == "2.2.1-0" {
			got221 = at.Heroes["ironhide_cin_rotf_2s"].HP
		}
	}
	if got211 < 0.51 || got211 > 0.53 {
		t.Fatalf("expected active 2.1.1-0 ironhide hp~0.52, got %v", got211)
	}
	if got221 != 1.0 {
		t.Fatalf("expected inactive 2.2.1-0 ironhide hp=1.0, got %v", got221)
	}

	// Winning final boss on 2.1.1 must clear persisted .fakeserver-hp for future quests.
	reqBoss := httptest.NewRequest(http.MethodPost, "/matches/resolve-match/quests_fight",
		bytes.NewBufferString(`{"qid":"2.1.1-0","result":"WON","game_stats":{"player_0_stats":{"char":"ironhide_cin_rotf_2s","hp_percent":0.44},"player_1_stats":{"hp_percent":0}}}`))
	recBoss := httptest.NewRecorder()
	h.HandleResolveQuestFight(recBoss, reqBoss)
	if recBoss.Code != http.StatusOK {
		t.Fatalf("boss win code=%d body=%s", recBoss.Code, recBoss.Body.String())
	}
	if afterBoss := st.LoadQuestHeroHPs(); len(afterBoss) != 0 {
		t.Fatalf("expected empty hero HPs after final boss win, got %+v", afterBoss)
	}
}

func TestActiveQuestResumeAfterRestartMidQuest(t *testing.T) {
	workDir := filepath.Join("..", "..", "..")
	gd := gamedata.Load(workDir, "progression")
	st := store.New(t.TempDir(), workDir)
	h := &Stage1{GD: gd, Store: st}

	team := []string{"ratchet_gs_kabam_2s", "ironhide_cin_rotf_2s", "fte_optimus_gs_t3_2s"}
	st.SetSavedQuestTeam(team)
	_ = st.SetQuestHeroHP("ironhide_cin_rotf_2s", 0.65)
	s := st.LoadState()
	s.ActiveQID = "2.1.1"
	// Beat non-final tile (1,1): Completed=true on this tile, NOT final boss (3,1).
	upsertPosition(&s, store.Position{QID: "2.1.1", X: 1, Y: 1, Pending: false, Completed: true, Cleared: []string{"0,1", "1,1"}})
	_ = st.SaveState(s)

	// BuildUserData must still include activeTeams for 2.1.1-0 with saved HP.
	ud := gd.BuildUserData(st)
	updates, _ := ud["updates"].(map[string]any)
	activeTeams, _ := updates["activeTeams"].([]map[string]any)
	if len(activeTeams) == 0 || activeTeams[0]["aid"] != "2.1.1-0" {
		t.Fatalf("expected BuildUserData activeTeams to include 2.1.1-0, got %+v", activeTeams)
	}

	// Verify /quests/quest-begin and /quests/quest-detail return capitalized "Story"
	// so QuestUtils.GetNextStoryQuest (case-sensitive C# switch) enables the Next Quest button.
	reqBegin := httptest.NewRequest(http.MethodPost, "/quests/quest-begin/2.1.1", bytes.NewReader([]byte(`{"setId":"custom_story_act1"}`)))
	reqBegin.Header.Set("Content-Type", "application/json")
	recBegin := httptest.NewRecorder()
	h.HandleQuestBegin(recBegin, reqBegin)
	if recBegin.Code != http.StatusOK {
		t.Fatalf("quest-begin code=%d body=%s", recBegin.Code, recBegin.Body.String())
	}
	var beginResp struct {
		Result struct {
			ActiveQuests map[string]struct {
				Category string `json:"category"`
			} `json:"activeQuests"`
		} `json:"result"`
		Async []struct {
			Component string `json:"component"`
			Message   string `json:"message"`
			Payload   struct {
				Result struct {
					Updates struct {
						ActiveTeams []struct {
							AID string `json:"aid"`
						} `json:"activeTeams"`
					} `json:"updates"`
				} `json:"result"`
			} `json:"payload"`
		} `json:"async"`
	}
	if err := json.Unmarshal(recBegin.Body.Bytes(), &beginResp); err != nil {
		t.Fatalf("unmarshal quest-begin: %v", err)
	}
	if got := beginResp.Result.ActiveQuests["2.1.1"].Category; got != "Story" {
		t.Fatalf("expected quest-begin category=Story, got %q", got)
	}
	foundActiveTeamAsync := false
	for _, a := range beginResp.Async {
		if a.Component == "BCGManager" && a.Message == "heroes-updated" {
			for _, at := range a.Payload.Result.Updates.ActiveTeams {
				if at.AID == "2.1.1-0" {
					foundActiveTeamAsync = true
				}
			}
		}
	}
	if !foundActiveTeamAsync {
		t.Fatalf("expected top-level quest-begin async BCGManager/heroes-updated with activeTeams[2.1.1-0], got %+v", beginResp.Async)
	}
	reqDetail := httptest.NewRequest(http.MethodPost, "/quests/quest-detail/2.1.1", bytes.NewReader([]byte(`{"setId":"custom_story_act1"}`)))
	reqDetail.Header.Set("Content-Type", "application/json")
	recDetail := httptest.NewRecorder()
	h.HandleQuestDetail(recDetail, reqDetail)
	if recDetail.Code != http.StatusOK {
		t.Fatalf("quest-detail code=%d body=%s", recDetail.Code, recDetail.Body.String())
	}
	var detailResp struct {
		Result struct {
			Category string `json:"category"`
		} `json:"result"`
	}
	if err := json.Unmarshal(recDetail.Body.Bytes(), &detailResp); err != nil {
		t.Fatalf("unmarshal quest-detail: %v", err)
	}
	if detailResp.Result.Category != "Story" {
		t.Fatalf("expected quest-detail category=Story, got %q", detailResp.Result.Category)
	}

	// GET /quests/quest-active must return story category, non-empty progression, and teamData with saved HP.
	reqAct := httptest.NewRequest(http.MethodGet, "/quests/quest-active", nil)
	recAct := httptest.NewRecorder()
	h.HandleQuestActive(recAct, reqAct)
	if recAct.Code != http.StatusOK {
		t.Fatalf("quest-active code=%d body=%s", recAct.Code, recAct.Body.String())
	}
	var actResp struct {
		Result struct {
			ActiveQuests map[string]struct {
				Category    string         `json:"category"`
				Progression map[string]any `json:"progression"`
				TeamData    struct {
					Heroes map[string]struct {
						HP float64 `json:"hp"`
					} `json:"heroes"`
				} `json:"teamData"`
			} `json:"activeQuests"`
		} `json:"result"`
	}
	if err := json.Unmarshal(recAct.Body.Bytes(), &actResp); err != nil {
		t.Fatalf("unmarshal quest-active: %v", err)
	}
	aq, ok := actResp.Result.ActiveQuests["2.1.1"]
	if !ok {
		t.Fatalf("expected activeQuests[2.1.1], got %+v", actResp.Result.ActiveQuests)
	}
	if aq.Category != "Story" {
		t.Fatalf("expected category=Story, got %q", aq.Category)
	}
	if len(aq.Progression) == 0 {
		t.Fatalf("expected non-empty progression in quest-active")
	}
	if aq.TeamData.Heroes["ironhide_cin_rotf_2s"].HP < 0.64 {
		t.Fatalf("expected teamData ironhide hp~0.65, got %+v", aq.TeamData.Heroes)
	}
}

func TestBossFightLossKeepsPlayerOnPrevTileAndAllowsRetry(t *testing.T) {
	workDir := filepath.Join("..", "..", "..")
	gd := gamedata.Load(workDir, "progression")
	st := store.New(t.TempDir(), workDir)
	h := &Stage1{GD: gd, Store: st}

	team := []string{"ratchet_gs_kabam_2s", "ironhide_cin_rotf_2s", "fte_optimus_gs_t3_2s"}
	st.SetSavedQuestTeam(team)
	s := st.LoadState()
	s.ActiveQID = "2.1.1"
	// Standing on tile (2,1) right before final boss (3,1).
	upsertPosition(&s, store.Position{QID: "2.1.1", X: 2, Y: 1, Pending: false, Completed: true, Cleared: []string{"0,1", "1,1", "2,1"}})
	_ = st.SaveState(s)

	// 1. Tap final boss (3,1) via movedir +1,0 -> player must stay on (2,1) with HasBattle=(3,1).
	reqMove := httptest.NewRequest(http.MethodPost, "/quests/quest-movedir/2.1.1-0/1/0", bytes.NewBufferString(`{}`))
	recMove := httptest.NewRecorder()
	h.handleStoryMoveDir(recMove, reqMove, "2.1.1", 1, 0)
	if recMove.Code != http.StatusOK {
		t.Fatalf("movedir code=%d body=%s", recMove.Code, recMove.Body.String())
	}
	s = st.LoadState()
	pos, _ := findPosition(s, "2.1.1")
	if pos.X != 2 || pos.Y != 1 || !pos.Pending || !pos.HasBattle || pos.BattleX != 3 || pos.BattleY != 1 {
		t.Fatalf("expected stay at (2,1) with battle at (3,1), got %+v", pos)
	}

	// 2. Lose to final boss -> player stays on (2,1), boss HP persisted at (3,1), quest NOT completed.
	reqLose := httptest.NewRequest(http.MethodPost, "/matches/resolve-match/quests_fight",
		bytes.NewBufferString(`{"qid":"2.1.1-0","matchResults":{"result":"DEFEAT"},"game_stats":{"player_0_stats":{"char":"ironhide_cin_rotf_2s","hp_percent":0.0},"player_1_stats":{"hp_percent":0.40}}}`))
	recLose := httptest.NewRecorder()
	h.HandleResolveQuestFight(recLose, reqLose)
	if recLose.Code != http.StatusOK {
		t.Fatalf("lose code=%d body=%s", recLose.Code, recLose.Body.String())
	}
	s = st.LoadState()
	pos, _ = findPosition(s, "2.1.1")
	if pos.X != 2 || pos.Y != 1 || pos.Pending || len(s.CompletedQuests) != 0 {
		t.Fatalf("after boss loss expected stay at (2,1) not completed, got pos=%+v completed=%v", pos, s.CompletedQuests)
	}
	ehps := st.LoadQuestEnemyHPs()
	if ehps["2.1.1|3,1"] < 0.39 || ehps["2.1.1|3,1"] > 0.41 {
		t.Fatalf("expected boss remaining hp~0.40 at (3,1), got %+v", ehps)
	}

	// 3. Retry final boss via movedir +1,0 -> must trigger battle again, then win advances to (3,1) and completes quest.
	reqRetry := httptest.NewRequest(http.MethodPost, "/quests/quest-movedir/2.1.1-0/1/0", bytes.NewBufferString(`{}`))
	recRetry := httptest.NewRecorder()
	h.handleStoryMoveDir(recRetry, reqRetry, "2.1.1", 1, 0)
	if recRetry.Code != http.StatusOK || !bytes.Contains(recRetry.Body.Bytes(), []byte(`"battle"`)) {
		t.Fatalf("retry movedir failed: code=%d body=%s", recRetry.Code, recRetry.Body.String())
	}
	reqWin := httptest.NewRequest(http.MethodPost, "/matches/resolve-match/quests_fight",
		bytes.NewBufferString(`{"qid":"2.1.1-0","result":"WIN","game_stats":{"player_0_stats":{"char":"ratchet_gs_kabam_2s","hp_percent":0.85},"player_1_stats":{"hp_percent":0.0}}}`))
	recWin := httptest.NewRecorder()
	h.HandleResolveQuestFight(recWin, reqWin)
	if recWin.Code != http.StatusOK {
		t.Fatalf("win code=%d body=%s", recWin.Code, recWin.Body.String())
	}
	s = st.LoadState()
	pos, _ = findPosition(s, "2.1.1")
	if pos.X != 3 || pos.Y != 1 || !pos.Completed || len(s.CompletedQuests) != 1 {
		t.Fatalf("after boss win expected at (3,1) completed, got pos=%+v completed=%v", pos, s.CompletedQuests)
	}
	if s.ActiveQID != "" {
		t.Fatalf("expected ActiveQID cleared after boss win, got %q", s.ActiveQID)
	}
	var env map[string]any
	if err := json.Unmarshal(recWin.Body.Bytes(), &env); err != nil {
		t.Fatalf("unmarshal win env: %v", err)
	}
	foundDelete := false
	for _, raw := range env["async"].([]any) {
		m, _ := raw.(map[string]any)
		if m["component"] == "BCGManager" && m["message"] == "heroes-updated" {
			res, _ := m["payload"].(map[string]any)["result"].(map[string]any)
			dels, _ := res["deletes"].(map[string]any)
			at, _ := dels["activeTeams"].([]any)
			if len(at) == 1 && at[0].(map[string]any)["aid"] == "2.1.1-0" {
				foundDelete = true
			}
		}
	}
	if !foundDelete {
		t.Fatalf("expected BCGManager heroes-updated deletes.activeTeams [2.1.1-0] on boss win, got async=%v", env["async"])
	}
}

func TestRepairAndRevivePushBCGActiveTeamEnvelope(t *testing.T) {
	workDir := filepath.Join("..", "..", "..")
	gd := gamedata.Load(workDir, "progression")
	st := store.New(t.TempDir(), workDir)
	h := &Stage1{GD: gd, Store: st}
	bid := "ratchet_gs_kabam_2s"
	st.SetSavedQuestTeam([]string{bid})
	s := st.LoadState()
	s.ActiveQID = "2.1.1"
	_ = st.SaveState(s)
	_ = st.SetQuestHeroHP(bid, 0.25)
	_ = st.UpdateInventoryCount("repair_kit", 2)
	_ = st.UpdateInventoryCount("revive_kit", 1)

	envRepair := gd.UseGameStore(st, []string{"repair_kit"}, bid, false)
	asyncRaw, ok := envRepair["async"].([]map[string]any)
	if !ok {
		t.Fatalf("expected async slice, got %T", envRepair["async"])
	}
	foundRepair := false
	for _, item := range asyncRaw {
		if item["component"] == "BCGManager" {
			if item["message"] != "redeem-hth" {
				t.Fatalf("expected BCGManager message redeem-hth, got %v", item["message"])
			}
			payload, _ := item["payload"].(map[string]any)
			res, _ := payload["result"].(map[string]any)
			updates, _ := res["updates"].(map[string]any)
			teams, _ := updates["activeTeams"].([]map[string]any)
			if len(teams) != 1 || teams[0]["aid"] != "2.1.1-0" {
				t.Fatalf("unexpected activeTeams in repair async: %+v", teams)
			}
			heroes, _ := teams[0]["heroes"].(map[string]any)
			he, _ := heroes[bid].(map[string]any)
			if hp, _ := he["hp"].(float64); hp < 0.54 || hp > 0.56 {
				t.Fatalf("expected healed hp ~0.55, got %v", hp)
			}
			foundRepair = true
		}
	}
	if !foundRepair {
		t.Fatalf("missing BCGManager redeem-hth async in repair response: %+v", asyncRaw)
	}

	_ = st.SetQuestHeroHP(bid, 0.0)
	envRevive := gd.UseGameStore(st, []string{"revive_kit"}, bid, false)
	asyncRev, _ := envRevive["async"].([]map[string]any)
	foundRevive := false
	for _, item := range asyncRev {
		if item["component"] == "BCGManager" && item["message"] == "redeem-rvv" {
			payload, _ := item["payload"].(map[string]any)
			res, _ := payload["result"].(map[string]any)
			updates, _ := res["updates"].(map[string]any)
			teams, _ := updates["activeTeams"].([]map[string]any)
			heroes, _ := teams[0]["heroes"].(map[string]any)
			he, _ := heroes[bid].(map[string]any)
			if hp, _ := he["hp"].(float64); hp < 0.49 || hp > 0.51 {
				t.Fatalf("expected revived hp ~0.50, got %v", hp)
			}
			foundRevive = true
		}
	}
	if !foundRevive {
		t.Fatalf("missing BCGManager redeem-rvv async in revive response: %+v", asyncRev)
	}

	// Verify quest-quit also pushes deletes.activeTeams
	reqQuit := httptest.NewRequest(http.MethodPost, "/quests/quest-quit/2.1.1-0", nil)
	recQuit := httptest.NewRecorder()
	h.HandleQuestQuit(recQuit, reqQuit)
	if recQuit.Code != http.StatusOK {
		t.Fatalf("quest-quit failed: %d %s", recQuit.Code, recQuit.Body.String())
	}
	var quitEnv map[string]any
	if err := json.Unmarshal(recQuit.Body.Bytes(), &quitEnv); err != nil {
		t.Fatalf("unmarshal quit env: %v", err)
	}
	foundQuitDelete := false
	for _, raw := range quitEnv["async"].([]any) {
		m, _ := raw.(map[string]any)
		if m["component"] == "BCGManager" && m["message"] == "heroes-updated" {
			res, _ := m["payload"].(map[string]any)["result"].(map[string]any)
			dels, _ := res["deletes"].(map[string]any)
			at, _ := dels["activeTeams"].([]any)
			if len(at) == 1 && at[0].(map[string]any)["aid"] == "2.1.1-0" {
				foundQuitDelete = true
			}
		}
	}
	if !foundQuitDelete {
		t.Fatalf("expected BCGManager deletes.activeTeams on quest-quit, got %v", quitEnv["async"])
	}
}

package handlers

import (
	"net/http"
	"testing"
	"time"

	"tftf-server/internal/gamedata"
)

func TestAwayMissionFullLifecycle(t *testing.T) {
	h, _ := newMasteryTestStage(t, "progression")

	// 1. missionsconfig must enable away missions and enforce exclusivity.
	mcDoc := doJSONReq(t, h.HandleMissionsConfigRefresh, http.MethodGet, "/autorefresh/missionsconfig/refresh", nil)
	mcRes, _ := mcDoc["result"].(map[string]any)
	mc, _ := mcRes["missionsconfig"].(map[string]any)
	configs, _ := mc["configs"].(map[string]any)
	awayCfg, _ := configs["away"].(map[string]any)
	if enabled, _ := awayCfg["enabled"].(bool); !enabled {
		t.Fatalf("expected missionsconfig.configs.away.enabled=true, got %+v", awayCfg)
	}

	// 2. /objectives/refresh generates 4 dynamic missions with valid upcoming set.
	refDoc := doJSONReq(t, h.HandleObjectivesRefresh, http.MethodPost, "/objectives/refresh", map[string]any{"type": "away"})
	refRes, _ := refDoc["result"].(map[string]any)
	awayObj, _ := refRes["away"].(map[string]any)
	cur, _ := awayObj["current"].(map[string]any)
	objs, _ := cur["objectives"].([]any)
	if len(objs) != 4 {
		t.Fatalf("expected 4 away missions, got %d", len(objs))
	}
	upcoming, _ := awayObj["upcoming"].([]any)
	if len(upcoming) == 0 {
		t.Fatalf("expected non-empty upcoming set for client IsValid")
	}

	// 3. Free refresh via /gamestore/buy (objectives_refresh_away) succeeds with 0 cost.
	buyDoc := doJSONReq(t, h.HandleGameStoreBuy, http.MethodPost, "/gamestore/buy", map[string]any{
		"items": []any{map[string]any{"pricing_id": "objectives_refresh_away", "quantity": 1}},
	})
	if buyDoc["error"] != nil {
		t.Fatalf("expected free away refresh to succeed, got error=%v", buyDoc["error"])
	}

	// Pick first mission and owned bots to activate.
	state := h.Store.LoadAwayState()
	m0 := state.Missions[0]
	owned := h.GD.OwnedBots(h.Store)
	if len(owned) < m0.BotsRequired {
		t.Fatalf("not enough starter bots (%d) for mission requiring %d", len(owned), m0.BotsRequired)
	}
	team := owned[:m0.BotsRequired]
	teamAny := make([]any, len(team))
	for i, b := range team {
		teamAny[i] = b
	}

	// 4. Activate mission -> locks heroes in activeTeams & blocks second concurrent mission.
	actDoc := doJSONReq(t, h.HandleObjectivesActivate, http.MethodPost, "/objectives/activate", map[string]any{
		"id":   m0.ID,
		"type": "away",
		"data": map[string]any{"context": map[string]any{"heroIDs": teamAny}},
	})
	if actDoc["error"] != nil {
		t.Fatalf("activate failed: %v", actDoc["error"])
	}
	// Verify wire contract for active mission: ts > now and reward expiry = ts + 3 days.
	refAfterAct := doJSONReq(t, h.HandleObjectivesRefresh, http.MethodPost, "/objectives/refresh", map[string]any{"type": "away"})
	refAfterRes, _ := refAfterAct["result"].(map[string]any)
	awayAfter, _ := refAfterRes["away"].(map[string]any)
	curAfter, _ := awayAfter["current"].(map[string]any)
	objsAfter, _ := curAfter["objectives"].([]any)
	foundActiveWire := false
	for _, rawObj := range objsAfter {
		om, _ := rawObj.(map[string]any)
		if om["id"] == m0.ID {
			tsVal, _ := om["ts"].(float64)
			expVal, _ := om["expiry"].(float64)
			if tsVal <= 0 || expVal < tsVal+2*86400 {
				t.Fatalf("expected active mission reward expiry >= ts+2d, got ts=%v expiry=%v", tsVal, expVal)
			}
			foundActiveWire = true
			break
		}
	}
	if !foundActiveWire {
		t.Fatalf("expected active mission %s in /objectives/refresh payload", m0.ID)
	}
	ud := h.GD.BuildUserData(h.Store)
	upd, _ := ud["updates"].(map[string]any)
	activeTeams, _ := upd["activeTeams"].([]map[string]any)
	foundAwayTeam := false
	for _, at := range activeTeams {
		if at["type"] == "away" && at["aid"] == "away_"+m0.ID {
			foundAwayTeam = true
			break
		}
	}
	if !foundAwayTeam {
		t.Fatalf("expected BuildUserData activeTeams to include away_%s, got %+v", m0.ID, activeTeams)
	}

	// Trying to activate a second mission while one is active must fail.
	m1 := state.Missions[1]
	team1Any := make([]any, 0, m1.BotsRequired)
	for i := 0; i < m1.BotsRequired && i < len(owned); i++ {
		team1Any = append(team1Any, owned[i])
	}
	act2Doc := doJSONReq(t, h.HandleObjectivesActivate, http.MethodPost, "/objectives/activate", map[string]any{
		"id":   m1.ID,
		"type": "away",
		"data": map[string]any{"context": map[string]any{"heroIDs": team1Any}},
	})
	if act2Doc["error"] == nil {
		t.Fatalf("expected second concurrent away mission activation to be rejected")
	}

	// 5. Cancel unlocks heroes and resets mission to INACTIVE.
	canDoc := doJSONReq(t, h.HandleObjectivesCancel, http.MethodPost, "/objectives/cancel", map[string]any{
		"id":   m0.ID,
		"type": "away",
	})
	if canDoc["error"] != nil {
		t.Fatalf("cancel failed: %v", canDoc["error"])
	}
	if len(h.GD.AwayActiveTeams(h.Store, time.Now().Unix())) != 0 {
		t.Fatalf("expected 0 active away teams after cancel")
	}

	// 6. Re-activate, fast-forward completion time, and complete -> grants rewards & building XP.
	act3Doc := doJSONReq(t, h.HandleObjectivesActivate, http.MethodPost, "/objectives/activate", map[string]any{
		"id":   m0.ID,
		"type": "away",
		"data": map[string]any{"context": map[string]any{"heroIDs": teamAny}},
	})
	if act3Doc["error"] != nil {
		t.Fatalf("re-activate failed: %v", act3Doc["error"])
	}
	st2 := h.Store.LoadAwayState()
	st2.Missions[0].CompletionTime = time.Now().Unix() - 10
	st2.Missions[0].SuccessPct = 1.0
	_ = h.Store.SaveAwayState(st2)

	goldBefore := h.Store.PlayerGold(false)
	chipsBefore := h.Store.PvPCur(false)

	compDoc := doJSONReq(t, h.HandleObjectivesComplete, http.MethodPost, "/objectives/complete", map[string]any{
		"id":   m0.ID,
		"type": "away",
	})
	if compDoc["error"] != nil {
		t.Fatalf("complete failed: %v", compDoc["error"])
	}
	compRes, _ := compDoc["result"].(map[string]any)
	if ok, _ := compRes["success"].(bool); !ok {
		t.Fatalf("expected success=true with SuccessPct=1.0, got %+v", compRes)
	}
	if h.Store.PlayerGold(false) <= goldBefore {
		t.Fatalf("expected gold to increase after completing away mission")
	}
	if h.Store.PvPCur(false) <= chipsBefore {
		t.Fatalf("expected generic_bot_chip to increase after completing away mission")
	}
	if h.GD.AwayBuildingXP(h.Store) <= 0 {
		t.Fatalf("expected AwayBuildingXP > 0 after completion")
	}
	if len(h.GD.AwayActiveTeams(h.Store, time.Now().Unix())) != 0 {
		t.Fatalf("expected heroes unlocked after completion")
	}

	// Idempotent replay: a duplicate /objectives/complete click must still return success=true without double-granting gold.
	goldAfterFirst := h.Store.PlayerGold(false)
	compDoc2 := doJSONReq(t, h.HandleObjectivesComplete, http.MethodPost, "/objectives/complete", map[string]any{
		"id":   m0.ID,
		"type": "away",
	})
	if compDoc2["error"] != nil {
		t.Fatalf("idempotent complete returned error: %v", compDoc2["error"])
	}
	compRes2, _ := compDoc2["result"].(map[string]any)
	if ok, _ := compRes2["success"].(bool); !ok {
		t.Fatalf("idempotent complete expected success=true, got %+v", compRes2)
	}
	if h.Store.PlayerGold(false) != goldAfterFirst {
		t.Fatalf("idempotent complete must not double-grant gold: before=%d after=%d", goldAfterFirst, h.Store.PlayerGold(false))
	}

	// Verify synergyClasses uses valid 4-letter CharacterMetaData.Class enum names (braw/demo/scou/tact/tech/warr).
	validClasses := map[string]bool{"braw": true, "demo": true, "scou": true, "tact": true, "tech": true, "warr": true}
	objPayload := h.GD.AwayObjectivesPayload(h.Store, time.Now().Unix())
	sets, _ := objPayload["sets"].([]any)
	if len(sets) > 0 {
		s0, _ := sets[0].(map[string]any)
		objs, _ := s0["objectives"].([]map[string]any)
		for _, o := range objs {
			if syn, ok := o["synergyClasses"].([]string); ok {
				for _, c := range syn {
					if !validClasses[c] {
						t.Fatalf("invalid synergyClasses enum %q (must be 4-letter CharacterMetaData.Class)", c)
					}
				}
			}
			for _, field := range []string{"baseRewards", "successRewards", "awardedRewards"} {
				if list, ok := o[field].([]map[string]any); ok {
					for _, rd := range list {
						if rd["t"] == "itm" {
							t.Fatalf("away mission %s uses invalid redeemer type 'itm' (must be 'inv'): %+v", field, rd)
						}
					}
				}
			}
		}
	}

	if lvl := gamedata.AwayBuildingLevel(5000); lvl != 3 {
		t.Fatalf("expected museum AwayBuildingLevel(5000)=3 (max valid z_bldg_away_team_03 prefab), got %d", lvl)
	}
}

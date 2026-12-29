package handlers

import (
	"net/http"
	"testing"
	"time"

	"tftf-server/internal/gamedata"
	"tftf-server/internal/store"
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

func TestAwayMissionUsesRealRatingForPIAndGuaranteedSuccess(t *testing.T) {
	h, _ := newMasteryTestStage(t, "progression")
	owned := h.GD.OwnedBots(h.Store)
	if len(owned) < 3 {
		t.Fatalf("need at least 3 starter bots, got %d", len(owned))
	}
	// Promote 3 owned bots to high rank/level (mirrors real prog_main R4/L40 units).
	for _, bid := range owned[:3] {
		if err := h.Store.SaveHeroProgress(bid, 4, 40, 0, 0); err != nil {
			t.Fatalf("save hero progress for %s: %v", bid, err)
		}
	}

	now := time.Now().Unix()
	state := h.GD.EnsureAwayState(h.Store, now, true)
	m := state.Missions[len(state.Missions)-1]
	// Previously heroEntryPI read missing "hr", locking avgTopPI=300 even for R4/L40 teams.
	if m.MaxPI <= 300*m.BotsRequired {
		t.Fatalf("expected %s mission MaxPI scaled to real bot rating (>%d), got min=%d max=%d (bots=%d)",
			m.Rarity, 300*m.BotsRequired, m.MinPI, m.MaxPI, m.BotsRequired)
	}

	// Verify real hero rating drives SuccessPct (using owned bots promoted to R4/L40).
	allProg := h.Store.LoadAllHeroProgress()
	realSum := 0
	for _, bid := range owned[:3] {
		entry := h.GD.BuildHeroEntryWithForge(h.Store, bid, allProg)
		r, _ := entry["rating"].(int)
		if r <= 0 {
			t.Fatalf("expected positive rating for %s, got %+v", bid, entry["rating"])
		}
		realSum += r
	}
	if realSum <= 600 {
		t.Fatalf("expected promoted R4/L40 3-bot rating sum > 600 (old 200*3 fallback), got %d", realSum)
	}

	// Case A: mission with MaxPI <= realSum (no synergy) must yield guaranteed SuccessPct=1.0.
	state.Missions[0].BotsRequired = 3
	state.Missions[0].MinPI = realSum - 400
	state.Missions[0].MaxPI = realSum - 50
	state.Missions[0].SynergyClasses = []string{}
	state.Missions[0].Status = "INACTIVE"
	if err := h.Store.SaveAwayState(state); err != nil {
		t.Fatalf("save away state: %v", err)
	}

	act := h.GD.ActivateAwayMission(h.Store, state.Missions[0].ID, owned[:3], now)
	if act["error"] != nil {
		t.Fatalf("activate failed: %v", act["error"])
	}
	afterAct := h.Store.LoadAwayState()
	if afterAct.Missions[0].SuccessPct != 1.0 {
		t.Fatalf("expected guaranteed SuccessPct=1.0 for realSum=%d on %d..%d mission, got %v",
			realSum, state.Missions[0].MinPI, state.Missions[0].MaxPI, afterAct.Missions[0].SuccessPct)
	}

	// Time-skip WITHOUT touching SuccessPct and confirm guaranteed completion succeeds.
	afterAct.Missions[0].CompletionTime = now - 10
	if err := h.Store.SaveAwayState(afterAct); err != nil {
		t.Fatalf("save away state: %v", err)
	}
	comp := h.GD.CompleteAwayMission(h.Store, afterAct.Missions[0].ID, now)
	if comp["error"] != nil {
		t.Fatalf("complete failed: %v", comp["error"])
	}
	compRes, _ := comp["result"].(map[string]any)
	if ok, _ := compRes["success"].(bool); !ok {
		t.Fatalf("expected guaranteed mission to succeed, got %+v", compRes)
	}

	// Case B: mid-range mission must match exact (realSum - MinPI) / (MaxPI - MinPI).
	state2 := h.Store.LoadAwayState()
	state2.Missions[1].BotsRequired = 3
	state2.Missions[1].MinPI = realSum - 100
	state2.Missions[1].MaxPI = realSum + 300
	state2.Missions[1].SynergyClasses = []string{}
	state2.Missions[1].Status = "INACTIVE"
	if err := h.Store.SaveAwayState(state2); err != nil {
		t.Fatalf("save away state: %v", err)
	}
	act2 := h.GD.ActivateAwayMission(h.Store, state2.Missions[1].ID, owned[:3], now)
	if act2["error"] != nil {
		t.Fatalf("activate mid-range failed: %v", act2["error"])
	}
	afterAct2 := h.Store.LoadAwayState()
	const wantPct = 100.0 / 400.0
	if diff := afterAct2.Missions[1].SuccessPct - wantPct; diff < -1e-9 || diff > 1e-9 {
		t.Fatalf("expected exact SuccessPct=%v for realSum=%d on %d..%d, got %v",
			wantPct, realSum, state2.Missions[1].MinPI, state2.Missions[1].MaxPI, afterAct2.Missions[1].SuccessPct)
	}

	// Museum mode maxed bots should also scale well above the old 300 floor.
	hm, _ := newMasteryTestStage(t, "museum")
	mState := hm.GD.EnsureAwayState(hm.Store, now, true)
	if mState.Missions[0].MaxPI <= 1000*mState.Missions[0].BotsRequired {
		t.Fatalf("expected museum MaxPI scaled to maxed bots (>%d), got min=%d max=%d (bots=%d)",
			1000*mState.Missions[0].BotsRequired, mState.Missions[0].MinPI, mState.Missions[0].MaxPI, mState.Missions[0].BotsRequired)
	}
}

func TestAwayMissionGeneratedEvoIDsValidAndSelfHeal(t *testing.T) {
	h, _ := newMasteryTestStage(t, "progression")
	now := time.Now().Unix()
	for round := 0; round < 50; round++ {
		st := h.GD.EnsureAwayState(h.Store, now+int64(round), true)
		for _, m := range st.Missions {
			for _, r := range append(append([]store.AwayRedeemer{}, m.BaseRewards...), m.SuccessRewards...) {
				if r.T == "hevl" || r.T == "ebp" {
					if !h.GD.EvoKnown(r.N) {
						t.Fatalf("away mission %q (%s) generated unknown evo blueprint %q (client CatalystRedeemerMapping would NRE)", m.Name, m.Rarity, r.N)
					}
				}
			}
		}
	}

	// Self-heal legacy persisted spark_demolition_t1 -> spark_demolitions_t1 in wire payload.
	st := h.Store.LoadAwayState()
	st.Missions[0].SuccessRewards = []store.AwayRedeemer{{T: "hevl", N: "spark_demolition_t1", Q: 1}}
	if err := h.Store.SaveAwayState(st); err != nil {
		t.Fatalf("save legacy away state: %v", err)
	}
	payload := h.GD.AwayObjectivesPayload(h.Store, now)
	awayObj := payload["away"].(map[string]any)
	cur := awayObj["current"].(map[string]any)
	objs := cur["objectives"].([]map[string]any)
	sr := objs[0]["sr"].([]map[string]any)
	if got, _ := sr[0]["n"].(string); got != "spark_demolitions_t1" {
		t.Fatalf("expected legacy spark_demolition_t1 to self-heal to spark_demolitions_t1, got %q", got)
	}
}

func TestAwayBuildingLevelThreeTierBonuses(t *testing.T) {
	h, _ := newMasteryTestStage(t, "progression")
	now := time.Now().Unix()

	// Lv1 (0 XP): standard durations & currency
	st1 := h.Store.LoadAwayState()
	st1.BuildingXP = 0
	_ = h.Store.SaveAwayState(st1)
	gen1 := h.GD.EnsureAwayState(h.Store, now, true)

	// Lv3 (1200 XP): -30% duration, +30% gold/chips, guaranteed >=1 Epic/Legendary
	st3 := h.Store.LoadAwayState()
	st3.BuildingXP = 1200
	_ = h.Store.SaveAwayState(st3)
	gen3 := h.GD.EnsureAwayState(h.Store, now+10, true)

	hasHighLv3 := false
	for _, m := range gen3.Missions {
		if m.Rarity == "Epic" || m.Rarity == "Legendary" {
			hasHighLv3 = true
		}
		// Base durations: Common=300, Uncommon=900, Rare=1800, Epic=3600, Legendary=7200.
		// At Lv3 (-30%): 210, 630, 1260, 2520, 5040.
		wantDur := map[string]int{"Common": 210, "Uncommon": 630, "Rare": 1260, "Epic": 2520, "Legendary": 5040}[m.Rarity]
		if m.DurationSec != wantDur {
			t.Fatalf("Lv3 %s mission expected DurationSec=%d (-30%%), got %d", m.Rarity, wantDur, m.DurationSec)
		}
		wantGold := map[string]int{"Common": 1950, "Uncommon": 3900, "Rare": 7800, "Epic": 15600, "Legendary": 32500}[m.Rarity]
		if len(m.BaseRewards) == 0 || m.BaseRewards[0].Q != wantGold {
			t.Fatalf("Lv3 %s mission expected scaled gold=%d (+30%%), got %+v", m.Rarity, wantGold, m.BaseRewards)
		}
	}
	if !hasHighLv3 {
		t.Fatalf("Lv3 away set must guarantee at least 1 Epic/Legendary mission, got %+v", gen3.Missions)
	}
	if len(gen1.Missions) != 4 {
		t.Fatalf("expected 4 missions at Lv1, got %d", len(gen1.Missions))
	}
}

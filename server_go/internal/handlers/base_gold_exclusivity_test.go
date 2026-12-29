package handlers

import (
	"encoding/json"
	"net/http"
	"net/http/httptest"
	"testing"
	"time"

	"tftf-server/internal/gamedata"
)

func TestPerDefenderIndependentBaseGoldClaim(t *testing.T) {
	h, _ := newMasteryTestStage(t, "progression")
	now := time.Now().Unix()

	// Place a 1-star defender on sock_boss_22_33 (180s cycle) and a 3-star defender on sock_boss_22_39 (2160s cycle).
	pl := map[string]any{
		"sock_boss_22_33": map[string]any{
			"entityType": "boss",
			"key":        "fte_optimus_gs_t3_1s",
			"rank":       1,
		},
		"sock_boss_22_39": map[string]any{
			"entityType": "boss",
			"key":        "ironhide_cin_rotf_3s",
			"rank":       1,
		},
	}
	if err := h.GD.SaveBasePlacements(h.Store, pl, now-200, false); err != nil {
		t.Fatalf("SaveBasePlacements: %v", err)
	}

	// Rewind both slot clocks to now-200s:
	// - 1-star (180s cycle) must be 100% full (35/35)
	// - 3-star (2160s cycle) must be partial (~48/525), NOT full!
	slots := h.GD.ComputeBaseGoldSlots(h.Store, pl, now)
	s1 := slots["gold_22_33"]
	s2 := slots["gold_22_39"]
	if s1.Max <= 0 || s1.Balance != s1.Max {
		t.Fatalf("expected 1-star slot gold_22_33 to be full after 200s, got %d/%d", s1.Balance, s1.Max)
	}
	if s2.Max <= 0 || s2.Balance >= s2.Max {
		t.Fatalf("expected 3-star slot gold_22_39 to still be partial after 200s, got %d/%d", s2.Balance, s2.Max)
	}
	s2Before := s2.Balance

	// Claim ONLY gold_22_33 via HTTP endpoint.
	goldBefore := h.Store.PlayerGold(false)
	req := httptest.NewRequest(http.MethodPost, "/base/claim/users/user_base_1/generator/gold_22_33", nil)
	rec := httptest.NewRecorder()
	h.HandleBaseClaim(rec, req)
	if rec.Code != http.StatusOK {
		t.Fatalf("HandleBaseClaim status=%d body=%s", rec.Code, rec.Body.String())
	}
	var env struct {
		Result struct {
			Redeemers []map[string]any `json:"redeemers"`
		} `json:"result"`
		Async []struct {
			Component string           `json:"component"`
			Message   string           `json:"message"`
			Payload   []map[string]any `json:"payload"`
		} `json:"async"`
	}
	if err := json.Unmarshal(rec.Body.Bytes(), &env); err != nil {
		t.Fatalf("unmarshal claim: %v", err)
	}
	if got := h.Store.PlayerGold(false) - goldBefore; got != s1.Balance {
		t.Fatalf("expected claiming gold_22_33 to grant exactly %d gold (not all slots), got %d", s1.Balance, got)
	}

	// Verify gold_22_33 reset to 0 while gold_22_39 kept its accrued balance untouched.
	afterSlots := h.GD.ComputeBaseGoldSlots(h.Store, pl, now)
	if afterSlots["gold_22_33"].Balance != 0 {
		t.Fatalf("expected gold_22_33 to reset to 0, got %d", afterSlots["gold_22_33"].Balance)
	}
	if afterSlots["gold_22_39"].Balance < s2Before {
		t.Fatalf("claiming gold_22_33 must not reset gold_22_39: before=%d after=%d", s2Before, afterSlots["gold_22_39"].Balance)
	}
}

func TestBaseDefenderExclusivityWithAwayAndRaidNotPVE(t *testing.T) {
	h, _ := newMasteryTestStage(t, "progression")
	now := time.Now().Unix()

	// 1. Verify MissionsConfig exclusivity matrix & 25% minClaimPercentage.
	mc := h.MissionsConfigPayload()
	cfgs := mc["configs"].(map[string]any)
	ubCfg := cfgs["user-base"].(map[string]any)
	if pct, _ := ubCfg["minClaimPercentage"].(float64); pct != 0.25 {
		t.Fatalf("expected user-base minClaimPercentage=0.25, got %v", pct)
	}
	hasStr := func(v any, target string) bool {
		if ss, ok := v.([]string); ok {
			for _, s := range ss {
				if s == target {
					return true
				}
			}
		}
		return false
	}
	if hasStr(cfgs["pve"].(map[string]any)["characterExclusivityTeamTypes"], "user-base") {
		t.Fatalf("pve (Story/Event/Daily) must NOT exclude user-base defenders")
	}
	if !hasStr(cfgs["pvp"].(map[string]any)["characterExclusivityTeamTypes"], "user-base") {
		t.Fatalf("pvp (Raid) must exclude user-base defenders")
	}
	if !hasStr(cfgs["away"].(map[string]any)["characterExclusivityTeamTypes"], "user-base") {
		t.Fatalf("away (Away Missions) must exclude user-base defenders")
	}

	// 2. Place an owned bot on base -> must appear in activeTeams as type="user-base" and be blocked from Away.
	owned := h.GD.OwnedBots(h.Store)
	if len(owned) < 2 {
		t.Fatalf("need >=2 starter bots")
	}
	defender := owned[0]
	before, _ := h.GD.BasePlacements(h.Store)
	after, ok := h.GD.BasePlace(h.Store, before, "boss", defender, gamedata.BaseID, 22, 33, "sock_boss_22_33")
	if !ok {
		t.Fatalf("expected BasePlace(%s) to succeed", defender)
	}
	_ = h.GD.SaveBasePlacements(h.Store, after, now, true)

	if bt := h.GD.BaseDefenderActiveTeam(h.Store); bt == nil || bt["type"] != "user-base" {
		t.Fatalf("expected BaseDefenderActiveTeam type=user-base, got %+v", bt)
	}

	// Trying to send base defender on an Away Mission must be rejected with hero_on_base.
	awayState := h.GD.EnsureAwayState(h.Store, now, true)
	m0 := awayState.Missions[0]
	team := []string{defender}
	for len(team) < m0.BotsRequired && len(team) < len(owned) {
		team = append(team, owned[len(team)])
	}
	actRes := h.GD.ActivateAwayMission(h.Store, m0.ID, team, now)
	if actRes["error"] != "hero_on_base" {
		t.Fatalf("expected ActivateAwayMission with base defender to fail with hero_on_base, got %+v", actRes)
	}

	// Sending a non-defender on Away Mission succeeds, and placing that Away hero onto Base must be rejected.
	awayHero := owned[len(owned)-1]
	if awayHero == defender {
		t.Fatalf("need distinct hero for away test")
	}
	m0.BotsRequired = 1
	awayState.Missions[0] = m0
	_ = h.Store.SaveAwayState(awayState)
	actOK := h.GD.ActivateAwayMission(h.Store, m0.ID, []string{awayHero}, now)
	if actOK["error"] != nil {
		t.Fatalf("expected non-defender away activate to succeed, got %+v", actOK)
	}
	if _, placed := h.GD.BasePlace(h.Store, after, "boss", awayHero, gamedata.BaseID, 22, 39, "sock_boss_22_39"); placed {
		t.Fatalf("expected BasePlace(%s) while hero is on active Away Mission to be rejected", awayHero)
	}
}

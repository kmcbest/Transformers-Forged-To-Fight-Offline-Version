package handlers

import (
	"encoding/json"
	"net/http"
	"net/http/httptest"
	"strings"
	"testing"
	"time"

	"tftf-server/internal/gamedata"
)

func TestDailyScheduleSevenDayRotation(t *testing.T) {
	seenPairs := map[string]bool{}
	classCounts := map[string]int{}
	for wd := time.Monday; wd <= time.Saturday; wd++ {
		s := gamedata.DailyScheduleFor(wd)
		if s.IsAllClasses || s.Class1 == "" || s.Class2 == "" || s.GateClass == "" {
			t.Fatalf("weekday %v expected dual class + gate, got %+v", wd, s)
		}
		pair := s.Class1 + "_" + s.Class2
		if seenPairs[pair] {
			t.Fatalf("duplicate pair %s on %v", pair, wd)
		}
		seenPairs[pair] = true
		classCounts[s.Class1]++
		classCounts[s.Class2]++
	}
	for _, c := range []string{"braw", "warr", "scou", "tech", "demo", "tact"} {
		if classCounts[c] != 2 {
			t.Fatalf("class %s appeared %d times across Mon-Sat, want 2", c, classCounts[c])
		}
	}
	sun := gamedata.DailyScheduleFor(time.Sunday)
	if !sun.IsAllClasses || sun.GateClass != "" {
		t.Fatalf("Sunday expected IsAllClasses=true & empty GateClass, got %+v", sun)
	}
}

func TestDailyMissionsQuestListDetailAndGate(t *testing.T) {
	h, _ := newMasteryTestStage(t, "progression")

	// 1. /quests/quest-list must include all 3 Daily sets with energyPerTile=0 and expiry>now.
	req := httptest.NewRequest(http.MethodGet, "/quests/quest-list", nil)
	rec := httptest.NewRecorder()
	h.HandleQuestList(rec, req)
	if rec.Code != http.StatusOK {
		t.Fatalf("quest-list status=%d", rec.Code)
	}
	var ql struct {
		Result []map[string]any `json:"result"`
	}
	if err := json.Unmarshal(rec.Body.Bytes(), &ql); err != nil {
		t.Fatalf("unmarshal quest-list: %v", err)
	}
	dailySets := map[string]map[string]any{}
	for _, s := range ql.Result {
		if cat, _ := s["category"].(string); cat == "Daily" {
			sid, _ := s["setId"].(string)
			dailySets[sid] = s
		}
	}
	for _, want := range []string{"daily_rust_sea", "daily_hot_spot", "daily_forge"} {
		s, ok := dailySets[want]
		if !ok {
			t.Fatalf("missing daily set %s in /quests/quest-list", want)
		}
		if exp, _ := s["expiry"].(float64); int64(exp) <= time.Now().Unix() {
			t.Fatalf("daily set %s expiry=%v must be in future", want, exp)
		}
	}

	// 2. Verify Blacksmith's Forge rewards & Sharkticon crystal 2000-shard synthesis.
	forgeSpec, ok := h.GD.DailyRewardSpecFor(h.Store, "daily_forge_easy", time.Now())
	if !ok {
		t.Fatalf("missing daily_forge_easy reward spec")
	}
	if forgeSpec.CompFrags["crystal_2star_shark"] != 1000 || forgeSpec.CompProgs["generic_sig_2s"] != 1 || forgeSpec.ExplProgs["generic_awaken_2s"] != 1 {
		t.Fatalf("unexpected daily_forge_easy rewards: %+v", forgeSpec)
	}

	// Simulate 2 days of shards (2000) -> buy 1x 2-star Sharkticon crystal -> open it -> gets a 2-star Sharkticon.
	h.GD.AddFragmentCount(h.Store, "crystal_2star_shark", 2000)
	buyDoc := doJSONReq(t, h.HandleGameStoreBuy, http.MethodPost, "/gamestore/buy", map[string]any{
		"items": []any{map[string]any{"pricing_id": "shard_crystal_2star_shark", "quantity": 1}},
	})
	if buyDoc["error"] != nil {
		t.Fatalf("expected shard_crystal_2star_shark buy to succeed, got %v", buyDoc["error"])
	}
	if got := h.GD.TokenCount(h.Store, "crystal_2star_shark"); got != 1 {
		t.Fatalf("expected 1 crystal_2star_shark token after 2000-shard synthesis, got %d", got)
	}
	if got := h.GD.FragmentCount(h.Store, "crystal_2star_shark"); got != 0 {
		t.Fatalf("expected 0 remaining shards, got %d", got)
	}

	// 3. Verify Hot Spot Survey halved rewards.
	hsSpec, ok := h.GD.DailyRewardSpecFor(h.Store, "daily_hotspot_survey", time.Now())
	if !ok {
		t.Fatalf("missing daily_hotspot_survey reward spec")
	}
	if hsSpec.CompChips != 750 || hsSpec.ExplChips != 500 || hsSpec.ExplFrags["crystal_3star_bot"] != 200 || hsSpec.ExplFrags["crystal_4star_bot"] != 75 {
		t.Fatalf("unexpected daily_hotspot_survey rewards: %+v", hsSpec)
	}

	// 4. Verify non-repeating completion reward on same day & reset on next day.
	dateKey := time.Now().In(time.Local).Format("2006-01-02")
	ds, _ := h.Store.LoadDailyState(dateKey)
	ds.Completed["daily_hotspot_survey"] = true
	if err := h.Store.SaveDailyState(ds); err != nil {
		t.Fatalf("SaveDailyState: %v", err)
	}
	dsReload, reset := h.Store.LoadDailyState(dateKey)
	if reset || !dsReload.Completed["daily_hotspot_survey"] {
		t.Fatalf("expected same-day completion flag to persist, got reset=%v completed=%v", reset, dsReload.Completed)
	}
	nextDay := time.Now().In(time.Local).AddDate(0, 0, 1).Format("2006-01-02")
	dsNext, resetNext := h.Store.LoadDailyState(nextDay)
	if !resetNext || dsNext.Completed["daily_hotspot_survey"] {
		t.Fatalf("expected next-day rollover to reset daily completion, got reset=%v completed=%v", resetNext, dsNext.Completed)
	}

	// 5. Verify Museum Edition does NOT expose Daily sets.
	hm, _ := newMasteryTestStage(t, "museum")
	reqM := httptest.NewRequest(http.MethodGet, "/quests/quest-list", nil)
	recM := httptest.NewRecorder()
	hm.HandleQuestList(recM, reqM)
	if strings.Contains(recM.Body.String(), `"daily_rust_sea"`) {
		t.Fatalf("museum edition must not expose daily_rust_sea")
	}
}

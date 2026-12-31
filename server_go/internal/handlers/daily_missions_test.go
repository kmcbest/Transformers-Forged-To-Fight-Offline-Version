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
	dateKey := time.Now().In(gamedata.DailyLocation()).Format("2006-01-02")
	ds, _ := h.Store.LoadDailyState(dateKey)
	ds.Completed["daily_hotspot_survey"] = true
	if err := h.Store.SaveDailyState(ds); err != nil {
		t.Fatalf("SaveDailyState: %v", err)
	}
	dsReload, reset := h.Store.LoadDailyState(dateKey)
	if reset || !dsReload.Completed["daily_hotspot_survey"] {
		t.Fatalf("expected same-day completion flag to persist, got reset=%v completed=%v", reset, dsReload.Completed)
	}
	nextDay := time.Now().In(gamedata.DailyLocation()).AddDate(0, 0, 1).Format("2006-01-02")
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

	// 6. Verify Daily board tile contract (links == visibleLinks, pathData has 2 full branches,
	// entityType == "boss", valid starBID key, scenery renderTemplates, chests, barrierTable, recommendedPartyPI, rewards preview, and live movement).
	beginDoc := doJSONReq(t, h.HandleQuestBegin, http.MethodPost, "/quests/quest-begin/daily_hotspot_survey", map[string]any{
		"tm0": "optimusprime_cin_tf_2s",
	})
	if beginDoc["error"] != nil {
		t.Fatalf("quest-begin daily_hotspot_survey failed: %v", beginDoc["error"])
	}
	resMap, _ := beginDoc["result"].(map[string]any)
	aqMap, _ := resMap["activeQuests"].(map[string]any)
	aq, _ := aqMap["daily_hotspot_survey"].(map[string]any)
	dataObj, _ := aq["data"].(map[string]any)
	if recPI, _ := dataObj["recommendedPartyPI"].(float64); recPI <= 0 {
		t.Fatalf("expected recommendedPartyPI > 0, got %v", recPI)
	}
	if theme, _ := dataObj["theme"].(string); theme != "ruinedcity" {
		t.Fatalf("expected hotspot theme=ruinedcity, got %q", theme)
	}
	crObj, _ := dataObj["completionRewards"].(map[string]any)
	if pot, _ := crObj["_potentialItemAwards"].([]any); len(pot) == 0 {
		t.Fatalf("expected non-empty _potentialItemAwards for UI preview")
	}
	mObj, _ := aq["map"].(map[string]any)
	pathData, _ := mObj["pathData"].([]any)
	if len(pathData) != 2 {
		t.Fatalf("expected 2 full branch paths in pathData, got %d", len(pathData))
	}
	for pi, pAny := range pathData {
		pm, _ := pAny.(map[string]any)
		pts, _ := pm["path"].([]any)
		if len(pts) < 10 {
			t.Fatalf("pathData[%d] too short (%d pts), expected full start->boss branch", pi, len(pts))
		}
	}
	grid, _ := mObj["grid"].([]any)
	if len(grid) == 0 {
		t.Fatalf("expected non-empty daily board grid")
	}
	bossCount, finalCount, sceneryCount, chestCount := 0, 0, 0, 0
	for x, colAny := range grid {
		col, _ := colAny.([]any)
		for y, tileAny := range col {
			tile, _ := tileAny.(map[string]any)
			w, _ := tile["walkable"].(bool)
			if _, hasRT := tile["renderTemplate"].(map[string]any); hasRT {
				if w {
					t.Fatalf("scenery renderTemplate overlapped walkable tile (%d,%d)", x, y)
				}
				sceneryCount++
			}
			if !w {
				continue
			}
			if itemID, _ := tile["item"].(string); itemID != "" {
				chestCount++
			}
			links, okL := tile["links"].([]any)
			vlinks, okVL := tile["visibleLinks"].([]any)
			if !okL || !okVL || len(links) != len(vlinks) {
				t.Fatalf("tile (%d,%d) links/visibleLinks mismatch: okL=%v(%d) okVL=%v(%d)", x, y, okL, len(links), okVL, len(vlinks))
			}
			if bKey, ok := tile["boss"].(string); ok && bKey != "" {
				bossCount++
				if strings.HasPrefix(bKey, "enc_") {
					t.Fatalf("tile (%d,%d) boss key must be real starBID, got %q", x, y, bKey)
				}
				ents, _ := tile["entities"].(map[string]any)
				ent, _ := ents[bKey].(map[string]any)
				if ent == nil {
					t.Fatalf("tile (%d,%d) missing entity for boss %q", x, y, bKey)
				}
				if et, _ := ent["entityType"].(string); et != "boss" {
					t.Fatalf("tile (%d,%d) entityType=%q, want boss (Quests.Builder.NewEntity)", x, y, et)
				}
				if pet, _ := ent["parentEntityType"].(string); pet != "boss" {
					t.Fatalf("tile (%d,%d) parentEntityType=%q, want boss", x, y, pet)
				}
				if ek, _ := ent["key"].(string); ek != bKey {
					t.Fatalf("tile (%d,%d) entity key=%q != boss=%q", x, y, ek, bKey)
				}
				if fin, _ := tile["final"].(bool); fin {
					finalCount++
				}
			}
		}
	}
	if bossCount != 9 || finalCount != 1 {
		t.Fatalf("daily_hotspot_survey expected 9 encounters & 1 final boss, got bosses=%d final=%d", bossCount, finalCount)
	}
	if sceneryCount < 5 || chestCount != 4 {
		t.Fatalf("daily_hotspot_survey expected >=5 scenery pieces and 4 chests, got scenery=%d chests=%d", sceneryCount, chestCount)
	}

	// 7. Verify live movement on daily_hotspot_survey: Start(6,0) -> Left(5,1) via dx=-1, dy=+1.
	moveDoc := doJSONReq(t, h.HandleQuestMoveDir, http.MethodPost, "/quests/quest-movedir/daily_hotspot_survey-0/-1/1", map[string]any{})
	moveRes, _ := moveDoc["result"].(map[string]any)
	actions, _ := moveRes["results"].([]any)
	if len(actions) == 0 {
		t.Fatalf("expected moveto action on daily_hotspot_survey (-1, +1), got empty results: %v", moveDoc)
	}
	progMap, _ := moveRes["progression"].(map[string]any)
	cpos, _ := progMap["currentPos"].(map[string]any)
	if int(cpos["x"].(float64)) != 5 || int(cpos["y"].(float64)) != 1 {
		t.Fatalf("expected currentPos (5,1) after move, got %v", cpos)
	}

	// 8. Verify Rust Sea barrierTable contract on Mon-Sat.
	sched := gamedata.DailyScheduleFor(time.Now().In(gamedata.DailyLocation()).Weekday())
	if !sched.IsAllClasses {
		rustQID := "daily_rust_" + sched.Class1 + "_" + sched.Class2 + "_easy"
		rustBegin := doJSONReq(t, h.HandleQuestBegin, http.MethodPost, "/quests/quest-begin/"+rustQID, map[string]any{
			"tm0": "optimusprime_cin_tf_2s",
		})
		rAQ := rustBegin["result"].(map[string]any)["activeQuests"].(map[string]any)[rustQID].(map[string]any)
		rData := rAQ["data"].(map[string]any)
		bt, _ := rData["barrierTable"].(map[string]any)
		gateKey := "gate_class_" + sched.GateClass
		gObj, _ := bt[gateKey].(map[string]any)
		if gObj == nil || gObj["barrierType"] != "hasClass" || gObj["class"] != sched.GateClass {
			t.Fatalf("expected barrierTable[%s] with barrierType=hasClass class=%s, got %v", gateKey, sched.GateClass, bt)
		}
		if fn, _ := rData["friendlyName"].(string); fn != "简单" {
			t.Fatalf("expected concise friendlyName '简单', got %q", fn)
		}
	}

	// 9. Verify Rust Sea Hard & Expert exploration grant 1x spark_alpha_t1 on every day of the week (Mon-Sun).
	monday := time.Date(2026, 12, 28, 12, 0, 0, 0, gamedata.DailyLocation())
	for d := 0; d < 7; d++ {
		day := monday.AddDate(0, 0, d)
		ds := gamedata.DailyScheduleFor(day.Weekday())
		tag := ds.Class1 + "_" + ds.Class2
		if ds.IsAllClasses {
			tag = "braw_warr_scou_tech_demo_tact"
		}
		for _, diff := range []struct {
			key      string
			want     int
			wantTok  int
		}{
			{"easy", 0, 0},
			{"hard", 1, 1},
			{"expert", 1, 2},
		} {
			qid := "daily_rust_" + tag + "_" + diff.key
			spec, ok := h.GD.DailyRewardSpecFor(h.Store, qid, day)
			if !ok {
				t.Fatalf("day %v missing reward spec for %s", day.Weekday(), qid)
			}
			if got := spec.ExplEvos["spark_alpha_t1"]; got != diff.want {
				t.Fatalf("day %v %s explEvos[spark_alpha_t1]=%d, want %d (all=%v)", day.Weekday(), qid, got, diff.want, spec.ExplEvos)
			}
			if got := spec.ExplTokens["free_holiday_crystal"]; got != diff.wantTok {
				t.Fatalf("day %v %s explTokens[free_holiday_crystal]=%d, want %d (all=%v)", day.Weekday(), qid, got, diff.wantTok, spec.ExplTokens)
			}
		}
	}
}

package handlers

import (
	"fmt"
	"log"
	"math"
	"net/http"
	"strconv"
	"strings"
	"sync"
	"time"

	"tftf-server/internal/gamedata"
	"tftf-server/internal/store"
)

func (h *Stage1) postedTeamFromReq(req map[string]any) []string {
	var out []string
	for i := 0; i <= 5; i++ {
		if m, ok := req["tm"+strconv.Itoa(i)].(string); ok && m != "" {
			out = append(out, m)
		}
	}
	return out
}

func (h *Stage1) storyTileAt(qid string, x, y int) map[string]any {
	cs, ok := h.GD.StoryAt(qid)
	if !ok || cs == nil || cs.Board.Grid == nil {
		return nil
	}
	if x < 0 || x >= len(cs.Board.Grid) {
		return nil
	}
	row := cs.Board.Grid[x]
	if y < 0 || y >= len(row) {
		return nil
	}
	return row[y]
}

func tileHasEncounter(tile map[string]any) bool {
	if tile == nil {
		return false
	}
	if b, ok := tile["boss"].(string); ok && b != "" {
		return true
	}
	return false
}

func tileIsFinalBoss(tile map[string]any) bool {
	if tile == nil {
		return false
	}
	b, _ := tile["final"].(bool)
	return b
}

func anyToInt(v any) (int, bool) {
	switch n := v.(type) {
	case float64:
		return int(n), true
	case int:
		return n, true
	case int64:
		return int(n), true
	case float32:
		return int(n), true
	default:
		return 0, false
	}
}

func tileHasLink(tile map[string]any, tx, ty int) bool {
	if tile == nil {
		return false
	}
	switch links := tile["links"].(type) {
	case []any:
		for _, raw := range links {
			switch m := raw.(type) {
			case map[string]any:
				lx, okX := anyToInt(m["x"])
				ly, okY := anyToInt(m["y"])
				if okX && okY && lx == tx && ly == ty {
					return true
				}
			case map[string]int:
				if m["x"] == tx && m["y"] == ty {
					return true
				}
			}
		}
	case []map[string]int:
		for _, m := range links {
			if m["x"] == tx && m["y"] == ty {
				return true
			}
		}
	}
	return false
}

func (h *Stage1) storyStartCoords(qid string) (int, int) {
	cs, ok := h.GD.StoryAt(qid)
	if ok && cs != nil {
		for x, row := range cs.Board.Grid {
			for y, tile := range row {
				if st, _ := tile["start"].(bool); st {
					return x, y
				}
			}
		}
	}
	return 0, 1
}

func (h *Stage1) storyEncounterTarget(qid string) int {
	cs, ok := h.GD.StoryAt(qid)
	if !ok || cs == nil {
		return 1
	}
	cnt := 0
	for _, row := range cs.Board.Grid {
		for _, tile := range row {
			if tileHasEncounter(tile) {
				cnt++
			}
		}
	}
	if cnt <= 0 {
		return 1
	}
	return cnt
}

func (h *Stage1) storyExploredEncounterCount(qid string, pts []string) int {
	cnt := 0
	for _, pt := range pts {
		parts := strings.Split(pt, ",")
		if len(parts) < 2 {
			continue
		}
		x, err1 := strconv.Atoi(strings.TrimSpace(parts[0]))
		y, err2 := strconv.Atoi(strings.TrimSpace(parts[1]))
		if err1 != nil || err2 != nil {
			continue
		}
		if tileHasEncounter(h.storyTileAt(qid, x, y)) {
			cnt++
		}
	}
	return cnt
}

func (h *Stage1) storyRevealedTiles(qid string) []any {
	cs, ok := h.GD.StoryAt(qid)
	if !ok || cs == nil {
		return []any{}
	}
	out := []any{}
	for x, row := range cs.Board.Grid {
		for y, tile := range row {
			if w, _ := tile["walkable"].(bool); w {
				out = append(out, map[string]any{"x": x, "y": y})
			}
		}
	}
	return out
}

func containsPoint(list []string, pt string) bool {
	for _, s := range list {
		if s == pt {
			return true
		}
	}
	return false
}

func clearedListToJSON(pts []string) []any {
	out := make([]any, 0, len(pts))
	for _, p := range pts {
		parts := strings.Split(p, ",")
		x, y := 0, 1
		if len(parts) >= 2 {
			x, _ = strconv.Atoi(parts[0])
			y, _ = strconv.Atoi(parts[1])
		}
		out = append(out, map[string]any{"x": x, "y": y})
	}
	return out
}

func findPosition(st store.ServerState, qid string) (store.Position, bool) {
	for _, p := range st.Positions {
		if p.QID == qid {
			return p, true
		}
	}
	return store.Position{QID: qid, X: 0, Y: 1}, false
}

func upsertPosition(st *store.ServerState, pos store.Position) {
	for i := range st.Positions {
		if st.Positions[i].QID == pos.QID {
			st.Positions[i] = pos
			return
		}
	}
	st.Positions = append(st.Positions, pos)
}

func (h *Stage1) buildStoryProgression(qid string, pos store.Position, team []string) map[string]any {
	lead := ""
	if len(team) > 0 {
		lead = team[0]
	}
	heroHPs := h.Store.LoadQuestHeroHPs()
	teamMap := map[string]any{}
	sigLvl := 0
	if h.GD.IsMuseum {
		sigLvl = 100
	}
	for _, bid := range team {
		stats := h.GD.BaseStats(bid, 1, 1)
		pi := gamedata.CalcRatingParts(stats.HP, stats.Atk, sigLvl).Rating
		hpVal := 1.0
		if !h.GD.IsMuseum {
			if v, ok := heroHPs[bid]; ok {
				hpVal = v
			}
		}
		teamMap[bid] = map[string]any{
			"hp":        hpVal,
			"pi":        pi,
			"sig_lvl":   sigLvl,
			"stat_mods": h.GD.BotAbilities(bid),
			"sig_mods":  []any{},
		}
	}
	user := map[string]any{
		"name":          "Commander",
		"tag":           "",
		"strongestHero": lead,
		"currentPos":    map[string]any{"x": pos.X, "y": pos.Y},
		"team":          teamMap,
		"points":        0,
	}
	st := h.Store.LoadState()
	sx, sy := h.storyStartCoords(qid)
	startPt := fmt.Sprintf("%d,%d", sx, sy)
	clearedPts := append([]string(nil), pos.Cleared...)
	if !containsPoint(clearedPts, startPt) {
		clearedPts = append([]string{startPt}, clearedPts...)
	}
	var prevCleared []string
	if gamedata.IsDailyQuestID(qid) && !h.GD.IsMuseum {
		dateKey := time.Now().In(gamedata.DailyLocation()).Format("2006-01-02")
		ds, _ := h.Store.LoadDailyState(dateKey)
		prevCleared = append([]string(nil), ds.Explored[qid]...)
	} else {
		prevCleared = append([]string(nil), st.Explored[qid]...)
	}
	if len(prevCleared) > 0 && !containsPoint(prevCleared, startPt) {
		prevCleared = append([]string{startPt}, prevCleared...)
	}
	prog := map[string]any{
		"version":           1,
		"currentPos":        map[string]any{"x": pos.X, "y": pos.Y},
		"cleared":           clearedListToJSON(clearedPts),
		"previouslyCleared": clearedListToJSON(prevCleared),
		"revealed":          h.storyRevealedTiles(qid),
		"users": map[string]any{
			gamedata.LocalUID: user,
		},
	}

	bx, by := pos.BattleCoords()
	tile := h.storyTileAt(qid, bx, by)
	if pos.Pending && tileHasEncounter(tile) {
		bossKey, _ := tile["boss"].(string)
		enemyHPs := h.Store.LoadQuestEnemyHPs()
		ehp := 1.0
		if !h.GD.IsMuseum {
			if v, ok := enemyHPs[fmt.Sprintf("%s|%d,%d", qid, bx, by)]; ok {
				ehp = v
			}
		}
		battlePos := map[string]any{"x": bx, "y": by}
		user["currentBattleId"] = bossKey
		user["currentBattlePos"] = battlePos
		user["currentBattleState"] = "activated"
		prog["currentBattleId"] = bossKey
		prog["currentBattlePos"] = battlePos
		prog["currentBattleEnemy"] = map[string]any{"id": bossKey}
		prog["currentBattleEnemyHealth"] = ehp
	}
	return prog
}

func (h *Stage1) buildStoryTeamData(qid string, team []string) map[string]any {
	resolved := h.GD.EnforceQuestTeam(qid, team)
	progress := h.Store.LoadAllHeroProgress()
	hps := h.Store.LoadQuestHeroHPs()
	heroes := map[string]any{}
	for _, bid := range resolved {
		ent := h.GD.BuildHeroEntryWithForge(h.Store, bid, progress)
		if !h.GD.IsMuseum {
			if hp, ok := hps[bid]; ok {
				ent["hp"] = hp
			} else {
				ent["hp"] = 1.0
			}
		}
		heroes[bid] = ent
	}
	base := map[string]any{
		"aid":    qid + "-0",
		"type":   "pve",
		"modes":  []any{"PvE"},
		"heroes": heroes,
		"expire": 0,
	}
	cp := map[string]any{
		"aid":    base["aid"],
		"type":   base["type"],
		"modes":  base["modes"],
		"heroes": heroes,
		"expire": 0,
	}
	base["updates"] = map[string]any{"activeTeams": []any{cp}}
	return base
}

// HandleQuestBegin serves POST /quests/quest-begin/<qid>.
func (h *Stage1) HandleQuestBegin(w http.ResponseWriter, r *http.Request) {
	qid := strings.TrimSuffix(lastPathSegment(r.URL.Path), "-0")
	if gamedata.IsDailyQuestID(qid) && !h.GD.IsMuseum {
		h.GD.EnsureDailyQuests(h.Store, time.Now())
	}
	if !h.GD.IsImportedStory(qid) {
		h.HandleCannedFallback(w, r)
		return
	}
	start := time.Now()
	req := readJSONBody(r)
	posted := h.postedTeamFromReq(req)
	rule := h.GD.SpecialQuestRuleFor(qid)
	var team []string
	if len(posted) > 0 {
		cand := h.GD.ResolveTeam(posted)
		if !rule.IsNonLeisure || rule.MaxTeamSize > 1 {
			h.Store.SetSavedQuestTeam(cand)
		}
		team = cand
	} else {
		team = h.Store.GetSavedQuestTeam()
	}
	if len(team) == 0 {
		team = h.GD.DefaultTeam()
	}
	team = h.GD.EnforceQuestTeam(qid, team)

	st := h.Store.LoadState()
	prev, exists := findPosition(st, qid)
	prevTile := h.storyTileAt(qid, prev.X, prev.Y)
	finishedBoss := prev.Completed && tileIsFinalBoss(prevTile)
	walkablePrev := false
	if prevTile != nil {
		walkablePrev, _ = prevTile["walkable"].(bool)
	}
	preserve := exists && walkablePrev && !finishedBoss

	if h.GD.IsMuseum && qid == "1.1.1" {
		if preserve {
			saved := h.Store.LoadMuseumArrivalEnemies()
			if len(saved) == 6 && h.GD.ApplyMuseumArrivalEnemies(saved) {
				// restored saved enemies for this active run
			} else {
				picked := h.GD.EnsureMuseumArrivalStory(saved)
				_ = h.Store.SaveMuseumArrivalEnemies(picked)
			}
		} else {
			picked := h.GD.RollMuseumArrivalEnemies(team)
			_ = h.Store.SaveMuseumArrivalEnemies(picked)
			h.GD.ApplyMuseumArrivalEnemies(picked)
		}
	}

	sx, sy := h.storyStartCoords(qid)
	var begun store.Position
	if preserve && (st.ActiveQID == "" || st.ActiveQID == qid) {
		begun = store.Position{
			QID:       qid,
			X:         prev.X,
			Y:         prev.Y,
			Pending:   prev.Pending,
			Completed: prev.Completed,
			Cleared:   prev.Cleared,
			HasBattle: prev.HasBattle,
			BattleX:   prev.BattleX,
			BattleY:   prev.BattleY,
		}
		// Auto-unbrick legacy saves where player was left standing on an undefeated encounter tile.
		if begun.Pending && !begun.HasBattle && tileHasEncounter(h.storyTileAt(qid, begun.X, begun.Y)) {
			for i := len(begun.Cleared) - 1; i >= 0; i-- {
				parts := strings.Split(begun.Cleared[i], ",")
				if len(parts) < 2 {
					continue
				}
				cx, err1 := strconv.Atoi(strings.TrimSpace(parts[0]))
				cy, err2 := strconv.Atoi(strings.TrimSpace(parts[1]))
				if err1 == nil && err2 == nil && tileHasLink(h.storyTileAt(qid, cx, cy), begun.X, begun.Y) {
					begun.BattleX = begun.X
					begun.BattleY = begun.Y
					begun.HasBattle = true
					begun.X = cx
					begun.Y = cy
					break
				}
			}
		}
	} else {
		h.Store.ResetQuestHP()
		clearActiveQuestHero(qid)
		begun = store.Position{QID: qid, X: sx, Y: sy, Pending: false, Completed: false, Cleared: []string{}}
	}
	upsertPosition(&st, begun)
	st.ActiveQID = qid
	_ = h.Store.SaveState(st)

	setID, _ := req["setId"].(string)
	if setID == "" {
		setID = "custom_story_act1"
	}
	qmap := h.GD.BuildImportedStoryMap(qid, h.Store.LoadQuestEnemyHPs())
	prog := h.buildStoryProgression(qid, begun, team)
	summary := h.GD.BuildImportedStorySummary(qid, setID)
	now := time.Now().Unix()
	inst := map[string]any{
		"id":                qid,
		"qid":               qid,
		"index":             0,
		"instanceIndex":     0,
		"phase":             0,
		"startTime":         now,
		"expiryTime":        0,
		"data":              summary,
		"map":               qmap,
		"progression":       prog,
		"version":           prog["version"],
		"currentPos":        prog["currentPos"],
		"cleared":           prog["cleared"],
		"previouslyCleared": prog["previouslyCleared"],
		"revealed":          prog["revealed"],
		"users":             prog["users"],
	}
	setHash := "h1"
	cat := "Story"
	if gamedata.IsDailyQuestID(qid) && !h.GD.IsMuseum {
		cat = "Daily"
		if spec, ok := h.GD.DailyRewardSpecFor(h.Store, qid, time.Now()); ok {
			setID = spec.SetID
		}
		setHash = "daily-h-" + qid
		if ds, ok := h.GD.DailySummaryFor(h.Store, qid, time.Now()); ok {
			summary = ds
			inst["data"] = summary
		}
	} else if qid == "1.1.2" || qid == "1.1.3" || qid == "1.1.4" || qid == "1.1.5" || qid == "1.1.6" || qid == "1.1.7" {
		setID = "special_karmasix"
		setHash = "h_special_karmasix"
		cat = "Event"
	} else if qid != "1.1.1" && qid != "9.1.1" {
		setHash = "custom-story-h1"
	}
	teamData := h.buildStoryTeamData(qid, team)
	activeTeamUpdates, _ := teamData["updates"].(map[string]any)
	activeQuest := map[string]any{
		"_id":               qid,
		"t":                 now,
		"expiry":            0,
		"uniqueId":          qid,
		"id":                qid,
		"qid":               qid,
		"setId":             setID,
		"hash":              setHash,
		"phase":             0,
		"category":          cat,
		"data":              summary,
		"map":               qmap,
		"progression":       prog,
		"instances":         []any{inst},
		"teamData":          teamData,
		"version":           prog["version"],
		"currentPos":        prog["currentPos"],
		"cleared":           prog["cleared"],
		"previouslyCleared": prog["previouslyCleared"],
		"revealed":          prog["revealed"],
		"users":             prog["users"],
	}
	// Legacy.QuestsManager.BeginQuest calls Dot.Object(qid, activeQuests, null), which splits dotted
	// IDs like "3.4.3" on '.' and always returns null, skipping UpdateActiveTeam and causing QuestFlow
	// to loop quest-begin forever. Emit BCGManager/heroes-updated in async (dispatched synchronously
	// before BeginQuest's callback by HttpEndPoint) so activeTeams["<qid>-0"] is always populated.
	h.writeEnvelopeAsync(w, r, start, map[string]any{
		"activeQuests": map[string]any{
			qid: activeQuest,
		},
	}, []any{
		map[string]any{
			"component": "BCGManager",
			"channel":   "",
			"message":   "heroes-updated",
			"payload": map[string]any{
				"result": map[string]any{
					"updates": activeTeamUpdates,
				},
			},
		},
	})
}

// handleStoryMoveDir handles POST /quests/quest-movedir/<qid>/<dx>/<dy> for compiled PvE stories and daily missions.
func (h *Stage1) handleStoryMoveDir(w http.ResponseWriter, r *http.Request, qid string, dx, dy int) {
	isDaily := gamedata.IsDailyQuestID(qid) && !h.GD.IsMuseum
	if isDaily {
		h.GD.EnsureDailyQuests(h.Store, time.Now())
	}
	if !h.GD.IsImportedStory(qid) {
		h.HandleCannedFallback(w, r)
		return
	}
	start := time.Now()
	st := h.Store.LoadState()
	st.ActiveQID = qid
	pos, exists := findPosition(st, qid)
	if !exists {
		pos.X, pos.Y = h.storyStartCoords(qid)
	}

	team := h.Store.GetSavedQuestTeam()
	if len(team) == 0 {
		team = h.GD.DefaultTeam()
	}
	team = h.GD.EnforceQuestTeam(qid, team)

	curTile := h.storyTileAt(qid, pos.X, pos.Y)
	startPt := fmt.Sprintf("%d,%d", pos.X, pos.Y)
	if !tileHasEncounter(curTile) && !containsPoint(pos.Cleared, startPt) {
		pos.Cleared = append(pos.Cleared, startPt)
	}

	movedNonBattle := false
	barrierBlocked := false
	candX, candY := pos.X+dx, pos.Y+dy
	if tileHasLink(curTile, candX, candY) {
		candTile := h.storyTileAt(qid, candX, candY)
		candPt := fmt.Sprintf("%d,%d", candX, candY)
		if isDaily && candTile != nil {
			if bid, _ := candTile["barrier"].(string); strings.HasPrefix(bid, "gate_class_") {
				wantClass := strings.TrimPrefix(bid, "gate_class_")
				if !h.GD.TeamSatisfiesGate(team, wantClass) {
					barrierBlocked = true
				}
			}
		}
		if !barrierBlocked {
			revisiting := containsPoint(pos.Cleared, candPt)
			hasEnc := tileHasEncounter(candTile)
			if hasEnc && !revisiting {
				// Keep player on previous tile until the encounter is actually won so losing
				// never softlocks the player on a terminal Boss tile with empty visibleLinks.
				pos.Pending = true
				pos.HasBattle = true
				pos.BattleX = candX
				pos.BattleY = candY
			} else {
				pos.X = candX
				pos.Y = candY
				pos.Pending = false
				pos.HasBattle = false
				pos.Completed = true
				if !containsPoint(pos.Cleared, candPt) {
					pos.Cleared = append(pos.Cleared, candPt)
				}
				if !hasEnc {
					if isDaily {
						dateKey := time.Now().In(gamedata.DailyLocation()).Format("2006-01-02")
						ds, _ := h.Store.LoadDailyState(dateKey)
						if !containsPoint(ds.Explored[qid], startPt) {
							ds.Explored[qid] = append(ds.Explored[qid], startPt)
						}
						if !containsPoint(ds.Explored[qid], candPt) {
							ds.Explored[qid] = append(ds.Explored[qid], candPt)
						}
						_ = h.Store.SaveDailyState(ds)
					} else {
						if st.Explored == nil {
							st.Explored = map[string][]string{}
						}
						if !containsPoint(st.Explored[qid], candPt) {
							st.Explored[qid] = append(st.Explored[qid], candPt)
						}
					}
				}
				movedNonBattle = true
			}
		}
	}
	upsertPosition(&st, pos)
	_ = h.Store.SaveState(st)

	actions := []any{}
	if barrierBlocked {
		actions = append(actions, map[string]any{
			"action": map[string]any{
				"barrierBlocked": map[string]any{"x": candX, "y": candY},
			},
		})
	} else if movedNonBattle {
		actions = append(actions, map[string]any{
			"action": map[string]any{
				"moveto": map[string]any{"x": pos.X, "y": pos.Y},
			},
		})
	}
	bx, by := pos.BattleCoords()
	destTile := h.storyTileAt(qid, bx, by)
	if pos.Pending && tileHasEncounter(destTile) {
		bossKey, _ := destTile["boss"].(string)
		var battleEnemy any
		if ents, ok := destTile["entities"].(map[string]any); ok {
			battleEnemy = ents[bossKey]
		}
		if battleEnemy == nil {
			battleEnemy = h.GD.BuildQuestEnemyFor("", -1, bossKey, tileIsFinalBoss(destTile))
		}
		actions = append(actions, map[string]any{
			"action": map[string]any{
				"battle": map[string]any{
					"x":           bx,
					"y":           by,
					"isFinalBoss": tileIsFinalBoss(destTile),
					"battleEnemy": battleEnemy,
				},
			},
		})
	}

	h.writeEnvelope(w, r, start, map[string]any{
		"results":     actions,
		"progression": h.buildStoryProgression(qid, pos, team),
	})
}

func storyOreFeedGold(itemID string) int {
	switch {
	case strings.Contains(itemID, "_t5"):
		return 15000
	case strings.Contains(itemID, "_t4"):
		return 5000
	case strings.Contains(itemID, "_t3"):
		return 1600
	case strings.Contains(itemID, "_t2"):
		return 525
	default:
		return 150
	}
}

func (h *Stage1) storyWinDrops(qid string, isBoss bool, winCount int, wasMastered bool) []string {
	cfg, ok := h.GD.StoryIndex.QuestRewards[qid]
	tier := 2
	count := 3
	if ok {
		if cfg.OreTierMax > 0 {
			tier = cfg.OreTierMax
		}
		if cfg.OreCount > 0 {
			count = cfg.OreCount
		}
	}
	if !isBoss && count > 2 {
		count = count - 1
	}
	if wasMastered {
		count = maxInt(1, (count*2)/5)
	}
	lowTier := maxInt(1, tier-1)
	drops := make([]string, 0, count+1)
	for i := 0; i < count; i++ {
		t := lowTier
		if i == 0 && isBoss {
			t = tier
		}
		drops = append(drops, fmt.Sprintf("ore_generic_t%d", t))
	}
	if isBoss && winCount%2 == 0 {
		spTier := maxInt(1, minInt(4, tier-1))
		if ok && cfg.SparkTier > 0 {
			spTier = maxInt(1, minInt(4, cfg.SparkTier))
		}
		drops = append(drops, fmt.Sprintf("spark_generic_t%d", spTier))
	}
	return drops
}

func maxInt(a, b int) int {
	if a > b {
		return a
	}
	return b
}

func minInt(a, b int) int {
	if a < b {
		return a
	}
	return b
}

var (
	activeQuestHeroMu sync.Mutex
	activeQuestHero   = map[string]string{}
)

func recordActiveQuestHero(battleID, qid, hero string) {
	if hero == "" {
		return
	}
	activeQuestHeroMu.Lock()
	defer activeQuestHeroMu.Unlock()
	if battleID != "" {
		activeQuestHero["b:"+battleID] = hero
	}
	if nq := normalizeQID(qid); nq != "" {
		activeQuestHero["q:"+nq] = hero
	}
}

func lookupActiveQuestHero(battleID, qid string) string {
	activeQuestHeroMu.Lock()
	defer activeQuestHeroMu.Unlock()
	nq := normalizeQID(qid)
	if battleID != "" {
		if h, ok := activeQuestHero["b:"+battleID]; ok && h != "" {
			delete(activeQuestHero, "b:"+battleID)
			if nq != "" {
				delete(activeQuestHero, "q:"+nq)
			}
			return h
		}
	}
	if nq != "" {
		if h, ok := activeQuestHero["q:"+nq]; ok && h != "" {
			delete(activeQuestHero, "q:"+nq)
			return h
		}
	}
	return ""
}

func clearActiveQuestHero(qid string) {
	nq := normalizeQID(qid)
	if nq == "" {
		return
	}
	activeQuestHeroMu.Lock()
	defer activeQuestHeroMu.Unlock()
	delete(activeQuestHero, "q:"+nq)
}

// HandleActivateQuestFight serves POST /matches/activate-match/quests_fight.
// Records the exact star-suffixed hero blueprint ID (e.g. ironhide_cin_rotf_3s) chosen for the fight
// so handleStoryResolveFight credits HP/KO to the exact hero even when a team holds multiple star tiers of the same bot.
func (h *Stage1) HandleActivateQuestFight(w http.ResponseWriter, r *http.Request) {
	start := time.Now()
	req := readJSONBody(r)
	qid, _ := req["qid"].(string)
	battleID, _ := req["battleId"].(string)
	hero, _ := req["hero"].(string)
	recordActiveQuestHero(battleID, qid, hero)
	log.Printf("[TFTF-HP] activate-match qid=%s battleId=%s hero=%s", normalizeQID(qid), battleID, hero)
	resp := map[string]any{}
	if battleID != "" {
		resp["id"] = battleID
	}
	h.writeEnvelope(w, r, start, resp)
}

// handleStoryResolveFight handles POST /matches/resolve-match/quests_fight for PvE story quests.
func (h *Stage1) handleStoryResolveFight(w http.ResponseWriter, r *http.Request, req map[string]any) {
	start := time.Now()
	outcome := strings.ToUpper(resolvedOutcome(req))
	won := outcome == "WON"
	reqQID, _ := req["qid"].(string)
	st := h.Store.LoadState()
	qid := normalizeQID(reqQID)
	if qid == "" {
		qid = st.ActiveQID
	}
	wireQID := reqQID
	if wireQID == "" {
		wireQID = qid + "-0"
	}

	isDaily := gamedata.IsDailyQuestID(qid) && !h.GD.IsMuseum
	dailyDateKey := time.Now().In(gamedata.DailyLocation()).Format("2006-01-02")
	var dailyState store.DailyState
	var dailySpec gamedata.DailyRewardSpec
	if isDaily {
		h.GD.EnsureDailyQuests(h.Store, time.Now())
		dailyState, _ = h.Store.LoadDailyState(dailyDateKey)
		dailySpec, _ = h.GD.DailyRewardSpecFor(h.Store, qid, time.Now())
	}

	pos, _ := findPosition(st, qid)
	bx, by := pos.BattleCoords()
	tile := h.storyTileAt(qid, bx, by)
	isBoss := tileIsFinalBoss(tile)
	wasCompleted := containsPoint(st.CompletedQuests, qid)
	wasMastered := containsPoint(st.MasteredQuests, qid)
	if isDaily {
		wasCompleted = dailyState.Completed[qid]
		wasMastered = dailyState.Mastered[qid]
	}

	team := h.Store.GetSavedQuestTeam()
	if len(team) == 0 {
		team = h.GD.DefaultTeam()
	}
	team = h.GD.EnforceQuestTeam(qid, team)

	// Persist player & enemy remaining HP fractions (progression mode).
	if !h.GD.IsMuseum && qid != "" && (outcome == "WON" || outcome == "LOST") {
		var mine, theirs map[string]any
		if gs, ok := req["game_stats"].(map[string]any); ok {
			mine, _ = gs["player_0_stats"].(map[string]any)
			theirs, _ = gs["player_1_stats"].(map[string]any)
		}
		if mine == nil {
			mine, _ = req["player_0_stats"].(map[string]any)
		}
		if theirs == nil {
			theirs, _ = req["player_1_stats"].(map[string]any)
		}
		battleIDForHero, _ := req["id"].(string)
		if battleIDForHero == "" {
			battleIDForHero, _ = req["battleId"].(string)
		}
		myBID := lookupActiveQuestHero(battleIDForHero, qid)
		if myBID == "" {
			myBID, _ = mine["char"].(string)
		}
		if myBID != "" && !containsPoint(team, myBID) {
			base := gamedata.BaseBID(myBID)
			for _, tb := range team {
				if gamedata.BaseBID(tb) == base {
					myBID = tb
					break
				}
			}
		}
		myHP := 0.0
		if won {
			myHP = statHealth(mine, 1.0)
		}
		if myBID != "" {
			_ = h.Store.SetQuestHeroHP(myBID, myHP)
		}
		enemyHP := 1.0
		if !won {
			enemyHP = math.Max(0.01, statHealth(theirs, 1.0))
		}
		h.Store.SetQuestEnemyHP(qid, bx, by, enemyHP)
		log.Printf("[TFTF-HP] qid=%s outcome=%s bid=%s hp=%.4f enemy=%.4f", qid, outcome, myBID, myHP, enemyHP)
	}

	winCount := h.Store.WinCount()
	drops := []string{}
	xpAward := 40
	totalGold := 0
	if won {
		winCount = h.Store.IncWinCount()
		if isDaily {
			xpAward = 100
			if isBoss {
				xpAward = 220
			}
			if mult := h.GD.ActiveXPBoostMultiplier(h.Store, time.Now().Unix()); mult > 1.0 {
				xpAward = int(math.Round(float64(xpAward) * mult))
			}
			totalGold = 200
		} else {
			drops = h.storyWinDrops(qid, isBoss, winCount, wasMastered)
			if cfg, ok := h.GD.StoryIndex.QuestRewards[qid]; ok {
				if isBoss && cfg.XPBoss > 0 {
					xpAward = cfg.XPBoss
				} else if cfg.XPWin > 0 {
					xpAward = cfg.XPWin
				} else {
					xpAward = 120
				}
			} else {
				xpAward = 120
			}
			if mult := h.GD.ActiveXPBoostMultiplier(h.Store, time.Now().Unix()); mult > 1.0 {
				xpAward = int(math.Round(float64(xpAward) * mult))
			}
			feedGold := 0
			for _, d := range drops {
				feedGold += storyOreFeedGold(d)
			}
			legacyGold := maxInt(300, xpAward*4)
			alignedGold := maxInt(legacyGold, (feedGold*5)/4)
			if wasMastered {
				alignedGold = maxInt(120, (alignedGold*2)/5)
			}
			bonus := 0
			if isBoss && !wasCompleted {
				bonus = maxInt(1000, (feedGold*3)/5)
			}
			totalGold = alignedGold + bonus
		}
	}

	// Update state on win (or museum loss); on progression loss, clear pending battle so player stays on previous tile and can retry.
	nowMastered := wasMastered
	if won || (h.GD.IsMuseum && outcome == "LOST") {
		pt := fmt.Sprintf("%d,%d", bx, by)
		if pos.Pending || pos.HasBattle {
			pos.X = bx
			pos.Y = by
			pos.Pending = false
			pos.HasBattle = false
			pos.Completed = true
			if !containsPoint(pos.Cleared, pt) {
				pos.Cleared = append(pos.Cleared, pt)
			}
			upsertPosition(&st, pos)
			if !isDaily {
				if st.Explored == nil {
					st.Explored = map[string][]string{}
				}
				if !containsPoint(st.Explored[qid], pt) {
					st.Explored[qid] = append(st.Explored[qid], pt)
				}
			}
		}
		if won && isBoss {
			if isDaily {
				if !containsPoint(dailyState.Explored[qid], pt) {
					dailyState.Explored[qid] = append(dailyState.Explored[qid], pt)
				}
				dailyState.Completed[qid] = true
				if h.storyExploredEncounterCount(qid, dailyState.Explored[qid]) >= h.storyEncounterTarget(qid) {
					nowMastered = true
					dailyState.Mastered[qid] = true
				}
				_ = h.Store.SaveDailyState(dailyState)
			} else {
				if !containsPoint(st.CompletedQuests, qid) {
					st.CompletedQuests = append(st.CompletedQuests, qid)
				}
				if h.storyExploredEncounterCount(qid, st.Explored[qid]) >= h.storyEncounterTarget(qid) {
					nowMastered = true
					if !containsPoint(st.MasteredQuests, qid) {
						st.MasteredQuests = append(st.MasteredQuests, qid)
					}
				}
			}
		} else if won && isDaily {
			if !containsPoint(dailyState.Explored[qid], pt) {
				dailyState.Explored[qid] = append(dailyState.Explored[qid], pt)
			}
			_ = h.Store.SaveDailyState(dailyState)
		}
		_ = h.Store.SaveState(st)
	} else {
		// Progression defeat: player remains at (pos.X, pos.Y) before the enemy tile and can tap the enemy tile again to retry.
		if pos.Pending || pos.HasBattle {
			pos.Pending = false
			pos.HasBattle = false
			upsertPosition(&st, pos)
			_ = h.Store.SaveState(st)
		}
	}

	// Build redeemer list & actions.
	redeems := []any{}
	for _, d := range drops {
		rt := "ebp"
		if strings.HasPrefix(d, "spark_") {
			rt = "hevl"
		}
		redeems = append(redeems, map[string]any{"t": rt, "n": d, "q": 1})
	}
	if xpAward > 0 {
		redeems = append(redeems, map[string]any{"t": "res", "n": "xp", "q": xpAward})
	}
	if totalGold > 0 {
		redeems = append(redeems, map[string]any{"t": "res", "n": "sc", "q": totalGold})
	}

	newlyCompleted := won && isBoss && !wasCompleted
	newlyMastered := won && isBoss && nowMastered && !wasMastered
	questCfg, hasQuestCfg := h.GD.StoryIndex.QuestRewards[qid]
	bonusEvos := map[string]int{}
	bonusCrystals := map[string]int{}
	bonusFrags := map[string]int{}
	bonusPrograms := map[string]int{}
	bonusChips := 0
	firstChipAmt, mastChipAmt := questBotChipRewards(qid)
	firstRedeems := []any{}
	replayRedeems := []any{}
	mastRedeems := []any{}
	if isDaily {
		if newlyCompleted {
			if dailySpec.CompGold > 0 {
				totalGold += dailySpec.CompGold
				firstRedeems = append(firstRedeems, map[string]any{"t": "res", "n": "sc", "q": dailySpec.CompGold})
			}
			if dailySpec.CompChips > 0 {
				bonusChips += dailySpec.CompChips
				firstRedeems = append(firstRedeems, map[string]any{"t": "res", "n": "generic_bot_chip", "q": dailySpec.CompChips})
			}
			for k, q := range dailySpec.CompEvos {
				if q > 0 {
					bonusEvos[k] += q
					rt := "ebp"
					if strings.HasPrefix(k, "spark_") {
						rt = "hevl"
					}
					firstRedeems = append(firstRedeems, map[string]any{"t": rt, "n": k, "q": q})
				}
			}
			for k, q := range dailySpec.CompFrags {
				if q > 0 {
					bonusFrags[k] += q
					firstRedeems = append(firstRedeems, map[string]any{"t": "gf", "n": k, "q": q})
				}
			}
			for k, q := range dailySpec.CompProgs {
				if q > 0 {
					bonusPrograms[k] += q
					firstRedeems = append(firstRedeems, map[string]any{"t": "itm", "n": k, "q": q})
				}
			}
		}
		if newlyMastered {
			if dailySpec.ExplGold > 0 {
				totalGold += dailySpec.ExplGold
				mastRedeems = append(mastRedeems, map[string]any{"t": "res", "n": "sc", "q": dailySpec.ExplGold})
			}
			if dailySpec.ExplChips > 0 {
				bonusChips += dailySpec.ExplChips
				mastRedeems = append(mastRedeems, map[string]any{"t": "res", "n": "generic_bot_chip", "q": dailySpec.ExplChips})
			}
			for k, q := range dailySpec.ExplEvos {
				if q > 0 {
					bonusEvos[k] += q
					rt := "ebp"
					if strings.HasPrefix(k, "spark_") {
						rt = "hevl"
					}
					mastRedeems = append(mastRedeems, map[string]any{"t": rt, "n": k, "q": q})
				}
			}
			for k, q := range dailySpec.ExplFrags {
				if q > 0 {
					bonusFrags[k] += q
					mastRedeems = append(mastRedeems, map[string]any{"t": "gf", "n": k, "q": q})
				}
			}
			for k, q := range dailySpec.ExplProgs {
				if q > 0 {
					bonusPrograms[k] += q
					mastRedeems = append(mastRedeems, map[string]any{"t": "itm", "n": k, "q": q})
				}
			}
			for k, q := range dailySpec.ExplTokens {
				if q > 0 {
					bonusCrystals[k] += q
					mastRedeems = append(mastRedeems, map[string]any{"t": "gs", "n": k, "q": q})
				}
			}
		}
	} else {
	if newlyCompleted {
		firstRedeems = append(firstRedeems, redeems...)
		if !h.GD.IsMuseum && firstChipAmt > 0 {
			bonusChips += firstChipAmt
			firstRedeems = append(firstRedeems, map[string]any{"t": "res", "n": "generic_bot_chip", "q": firstChipAmt})
		}
		if hasQuestCfg {
			for k, q := range questCfg.FirstSparks {
				if q > 0 {
					bonusEvos[k] += q
					firstRedeems = append(firstRedeems, map[string]any{"t": "hevl", "n": k, "q": q})
				}
			}
			for k, q := range questCfg.FirstCrystals {
				if q > 0 {
					bonusCrystals[k] += q
					firstRedeems = append(firstRedeems, map[string]any{"t": "gs", "n": k, "q": q})
				}
			}
			for k, q := range questCfg.FirstPrograms {
				if q > 0 {
					bonusPrograms[k] += q
					firstRedeems = append(firstRedeems, map[string]any{"t": "itm", "n": k, "q": q})
				}
			}
			if questCfg.RepairCount > 0 {
				firstRedeems = append(firstRedeems, map[string]any{"t": "itm", "n": "repair_kit", "q": questCfg.RepairCount})
			}
			if questCfg.TeamRepairCount > 0 {
				firstRedeems = append(firstRedeems, map[string]any{"t": "itm", "n": "team_repair_kit", "q": questCfg.TeamRepairCount})
			}
			if questCfg.ReviveCount > 0 {
				firstRedeems = append(firstRedeems, map[string]any{"t": "itm", "n": "revive_kit", "q": questCfg.ReviveCount})
			}
		}
		if len(bonusCrystals) == 0 && !h.GD.IsMuseum {
			bonusCrystals["crystal_premium_bot"] = 1
			firstRedeems = append(firstRedeems, map[string]any{"t": "gs", "n": "crystal_premium_bot", "q": 1})
		}
		if !h.GD.IsMuseum {
			if fb, _ := gamedata.StoryXPBoostRewards(qid); fb != "" {
				bonusPrograms[fb]++
				firstRedeems = append(firstRedeems, map[string]any{"t": "itm", "n": fb, "q": 1})
			}
		}
	} else if won && isBoss {
		replayRedeems = append(replayRedeems, redeems...)
	}
	if newlyMastered && !h.GD.IsMuseum && mastChipAmt > 0 {
		bonusChips += mastChipAmt
		mastRedeems = append(mastRedeems, map[string]any{"t": "res", "n": "generic_bot_chip", "q": mastChipAmt})
	}
	if newlyMastered && hasQuestCfg {
		for k, q := range questCfg.MasterySparks {
			if q > 0 {
				bonusEvos[k] += q
				mastRedeems = append(mastRedeems, map[string]any{"t": "hevl", "n": k, "q": q})
			}
		}
		for k, q := range questCfg.MasteryCrystals {
			if q > 0 {
				bonusCrystals[k] += q
				mastRedeems = append(mastRedeems, map[string]any{"t": "gs", "n": k, "q": q})
			}
		}
		for k, q := range questCfg.MasteryPrograms {
			if q > 0 {
				bonusPrograms[k] += q
				mastRedeems = append(mastRedeems, map[string]any{"t": "itm", "n": k, "q": q})
			}
		}
	}
	if newlyMastered && !h.GD.IsMuseum {
		if _, mb := gamedata.StoryXPBoostRewards(qid); mb != "" {
			bonusPrograms[mb]++
			mastRedeems = append(mastRedeems, map[string]any{"t": "itm", "n": mb, "q": 1})
		}
	}
	} // end !isDaily

	actions := []any{}
	if !won {
		actions = append(actions, map[string]any{
			"action": map[string]any{
				"fightlost": map[string]any{"x": bx, "y": by, "isFinalBoss": isBoss},
			},
		})
	} else {
		actions = append(actions, map[string]any{
			"action":  map[string]any{"battlecomplete": map[string]any{"x": bx, "y": by, "isFinalBoss": isBoss}},
			"redeems": redeems,
		})
		if isBoss {
			walkCnt := h.GD.WalkableCount(qid)
			visCleared := 0
			exploredCount := len(st.Explored[qid])
			if isDaily {
				exploredCount = len(dailyState.Explored[qid])
			}
			if nowMastered {
				visCleared = walkCnt
			} else if exploredCount > 0 {
				visCleared = minInt(walkCnt, exploredCount+1)
			}
			primaryRedeems := replayRedeems
			if newlyCompleted {
				primaryRedeems = firstRedeems
			}
			actions = append(actions, map[string]any{
				"action":               map[string]any{"questcomplete": map[string]any{"x": bx, "y": by, "isFinalBoss": true}},
				"visibleClearedCount":  visCleared,
				"walkableCount":        walkCnt,
				"visibleWalkableCount": walkCnt,
				"newlyCompleted":       newlyCompleted,
				"newlyMastered":        newlyMastered,
				"previouslyMastered":   wasMastered,
				"redeems":              primaryRedeems,
				"firstResults":         firstRedeems,
				"replayResults":        replayRedeems,
				"masteryResults":       mastRedeems,
			})
		}
	}

	battleID, _ := req["id"].(string)
	asyncItems := []any{
		map[string]any{
			"component": "QuestsManager",
			"channel":   "",
			"message":   "match-resolved",
			"payload": map[string]any{
				"qid":         wireQID,
				"battleId":    battleID,
				"results":     actions,
				"progression": h.buildStoryProgression(qid, pos, team),
				"teamData":    h.buildStoryTeamData(qid, team),
			},
		},
	}
	if won && isBoss && !h.GD.IsMuseum {
		h.Store.ResetQuestHP()
		clearActiveQuestHero(qid)
		if st.ActiveQID == qid {
			st.ActiveQID = ""
			_ = h.Store.SaveState(st)
		}
		asyncItems = append(asyncItems, map[string]any{
			"component": "BCGManager",
			"channel":   "",
			"message":   "heroes-updated",
			"payload": map[string]any{
				"result": map[string]any{
					"deletes": map[string]any{
						"activeTeams": []any{
							map[string]any{"aid": qid + "-0"},
						},
					},
				},
			},
		})
	}

	// Credit XP, Gold, Evo drops, consumables, and milestone crystals.
	beforeXP, afterXP := h.Store.AddPlayerXP(h.GD.IsMuseum, xpAward)
	asyncItems = append(asyncItems, map[string]any{
		"component": "ResourcesManager",
		"channel":   "",
		"message":   "update",
		"payload":   []any{map[string]any{"resource": "xp", "balance": afterXP, "max": 999999999}},
	})
	if levelForXP(afterXP) > levelForXP(beforeXP) {
		newLvl := levelForXP(afterXP)
		asyncItems = append(asyncItems,
			map[string]any{
				"component": "LevelRewardsManager",
				"channel":   "",
				"message":   "level-up",
				"payload":   map[string]any{"levelrewards": levelRewardsJSON(afterXP)},
			},
			map[string]any{
				"component": "ResourcesManager",
				"channel":   "",
				"message":   "update",
				"payload":   []any{map[string]any{"resource": "sp", "balance": h.GD.MasteryPointsRemaining(h.Store, newLvl), "max": 999}},
			},
		)
	}
	if totalGold > 0 {
		newSC := h.Store.AddPlayerGold(h.GD.IsMuseum, totalGold)
		asyncItems = append(asyncItems, map[string]any{
			"component": "ResourcesManager",
			"channel":   "",
			"message":   "update",
			"payload":   []any{map[string]any{"resource": "sc", "balance": newSC, "max": 999999999}},
		})
	}
	if bonusChips > 0 && !h.GD.IsMuseum {
		afterChips := h.Store.AddPvPCur(false, bonusChips)
		asyncItems = append(asyncItems, map[string]any{
			"component": "ResourcesManager",
			"channel":   "",
			"message":   "update",
			"payload": []any{
				map[string]any{"resource": "generic_bot_chip", "balance": afterChips, "max": 999999999},
				map[string]any{"resource": "pvp-cur", "balance": afterChips, "max": 999999999},
			},
		}, map[string]any{
			"component": "InventoryManager",
			"channel":   "",
			"message":   "update",
			"payload":   []any{map[string]any{"item": "generic_bot_chip", "quantity": afterChips}},
		})
	}
	if (len(drops) > 0 || len(bonusEvos) > 0) && !h.GD.IsMuseum {
		evos, _ := h.GD.CurrentEvoCounts(h.Store)
		evoUpdates := map[string]any{}
		for _, d := range drops {
			evos[d] = evos[d] + 1
			evoUpdates[d] = evos[d]
		}
		for k, q := range bonusEvos {
			evos[k] = evos[k] + q
			evoUpdates[k] = evos[k]
		}
		_ = h.Store.SaveEvoCounts(h.GD.EvoItemIDs, evos, winCount)
		asyncItems = append(asyncItems, map[string]any{
			"component": "BCGManager",
			"channel":   "",
			"message":   "heroes-updated",
			"payload": map[string]any{
				"result": map[string]any{
					"updates": map[string]any{
						"inventory": map[string]any{
							"bp": evoUpdates,
						},
					},
				},
			},
		})
	}
	if won && !h.GD.IsMuseum {
		invUpdates := []any{}
		if newlyCompleted && hasQuestCfg && !isDaily {
			if questCfg.RepairCount > 0 {
				h.Store.UpdateInventoryCount("repair_kit", questCfg.RepairCount)
				invUpdates = append(invUpdates, map[string]any{"item": "repair_kit", "quantity": h.Store.InventoryCount("repair_kit")})
			}
			if questCfg.TeamRepairCount > 0 {
				h.Store.UpdateInventoryCount("team_repair_kit", questCfg.TeamRepairCount)
				invUpdates = append(invUpdates, map[string]any{"item": "team_repair_kit", "quantity": h.Store.InventoryCount("team_repair_kit")})
			}
			if questCfg.ReviveCount > 0 {
				h.Store.UpdateInventoryCount("revive_kit", questCfg.ReviveCount)
				invUpdates = append(invUpdates, map[string]any{"item": "revive_kit", "quantity": h.Store.InventoryCount("revive_kit")})
			}
		} else if !isDaily {
			if (isBoss && winCount%3 == 0) || (!isBoss && winCount%7 == 0) {
				h.Store.UpdateInventoryCount("repair_kit", 1)
				invUpdates = append(invUpdates, map[string]any{"item": "repair_kit", "quantity": h.Store.InventoryCount("repair_kit")})
			}
			if isBoss && winCount%5 == 0 {
				h.Store.UpdateInventoryCount("revive_kit", 1)
				invUpdates = append(invUpdates, map[string]any{"item": "revive_kit", "quantity": h.Store.InventoryCount("revive_kit")})
			}
		}
		for pk, pq := range bonusPrograms {
			if pq > 0 {
				h.Store.UpdateInventoryCount(pk, pq)
				invUpdates = append(invUpdates, map[string]any{"item": pk, "quantity": h.Store.InventoryCount(pk)})
			}
		}
		if len(invUpdates) > 0 {
			asyncItems = append(asyncItems, map[string]any{
				"component": "InventoryManager",
				"channel":   "",
				"message":   "update",
				"payload":   invUpdates,
			})
		}
		// Milestone crystals (first-clear & mastery bundles, with legacy +1 premium fallback for Story only).
		if !isDaily && len(bonusCrystals) == 0 && newlyCompleted {
			bonusCrystals["crystal_premium_bot"] = 1
		}
		if len(bonusCrystals) > 0 {
			tokChanges := make([]map[string]any, 0, len(bonusCrystals))
			for tok, q := range bonusCrystals {
				cur := h.GD.TokenCount(h.Store, tok)
				h.GD.SetTokenCount(h.Store, tok, cur+q)
				tokChanges = append(tokChanges, map[string]any{"token": tok, "count": cur + q})
			}
			asyncItems = append(asyncItems, map[string]any{
				"component": "GachaManager",
				"channel":   "",
				"message":   "token",
				"payload":   map[string]any{"changes": tokChanges},
			})
		}
		if len(bonusFrags) > 0 {
			fragChanges := make([]map[string]any, 0, len(bonusFrags))
			for tok, q := range bonusFrags {
				after := h.GD.AddFragmentCount(h.Store, tok, q)
				fragChanges = append(fragChanges, map[string]any{"token": tok, "count": after})
			}
			asyncItems = append(asyncItems, map[string]any{
				"component": "GachaManager",
				"channel":   "",
				"message":   "fragment",
				"payload":   map[string]any{"changes": fragChanges},
			})
		}
	}

	h.writeEnvelopeAsync(w, r, start, map[string]any{}, asyncItems)
}

func questBotChipRewards(qid string) (firstChips, masteryChips int) {
	switch {
	case strings.HasPrefix(qid, "2."):
		return 200, 300
	case strings.HasPrefix(qid, "3."):
		return 400, 600
	case strings.HasPrefix(qid, "4."):
		return 600, 900
	default:
		return 0, 0
	}
}

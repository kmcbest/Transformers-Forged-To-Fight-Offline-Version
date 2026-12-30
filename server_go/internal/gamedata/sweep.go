package gamedata

import (
	"fmt"
	"math"
	"strconv"
	"time"

	"tftf-server/internal/store"
)

// SweepBranch describes a candidate unexplored branch path on a quest board.
type SweepBranch struct {
	Points          []string
	UnexploredCount int
	EnemyCount      int
	BossKey         string
}

// SweepInfo summarizes sweep eligibility and cost for quest-detail / UI display.
type SweepInfo struct {
	Visible            bool   `json:"visible"`
	Eligible           bool   `json:"eligible"`
	Reason             string `json:"reason"`
	EnergyCost         int    `json:"energyCost"`
	EnergyBalance      int    `json:"energyBalance"`
	EnergyMax          int    `json:"energyMax"`
	RecommendedPartyPI int    `json:"recommendedPartyPI"`
	MinTeamPI          int    `json:"minTeamPI"`
	ExplorationPct     int    `json:"explorationPct"`
	Completed          bool   `json:"completed"`
	Mastered           bool   `json:"mastered"`
}

func sweepContains(list []string, target string) bool {
	for _, s := range list {
		if s == target {
			return true
		}
	}
	return false
}

// FindNextSweepBranch inspects buildStoryPathData(cs) and picks the path covering the most unexplored tiles.
func (e *Engine) FindNextSweepBranch(cs *CompiledStory, explored []string) *SweepBranch {
	if cs == nil || len(cs.Board.Grid) == 0 {
		return nil
	}
	paths := buildStoryPathData(cs)
	exploredSet := make(map[string]bool, len(explored))
	for _, p := range explored {
		exploredSet[p] = true
	}
	var best *SweepBranch
	for _, entry := range paths {
		rawPts, ok := entry["path"].([]map[string]int)
		if !ok || len(rawPts) == 0 {
			continue
		}
		pts := make([]string, 0, len(rawPts))
		unexp := 0
		enemies := 0
		bossKey := ""
		for _, pt := range rawPts {
			x, y := pt["x"], pt["y"]
			key := strconv.Itoa(x) + "," + strconv.Itoa(y)
			pts = append(pts, key)
			if !exploredSet[key] {
				unexp++
			}
			if x >= 0 && x < len(cs.Board.Grid) && y >= 0 && y < len(cs.Board.Grid[x]) {
				tile := cs.Board.Grid[x][y]
				if tile == nil {
					continue
				}
				if ents, ok := tile["entities"].(map[string]any); ok {
					for _, re := range ents {
						if ent, ok := re.(map[string]any); ok {
							if ek, _ := ent["key"].(string); ek != "" {
								enemies++
								if fb, _ := ent["isFinalBoss"].(bool); fb {
									bossKey = ek
								}
								break
							}
						}
					}
				}
			}
		}
		if enemies < 1 {
			enemies = 1
		}
		if unexp == 0 {
			continue
		}
		if best == nil || unexp > best.UnexploredCount || (unexp == best.UnexploredCount && enemies < best.EnemyCount) {
			best = &SweepBranch{
				Points:          pts,
				UnexploredCount: unexp,
				EnemyCount:      enemies,
				BossKey:         bossKey,
			}
		}
	}
	return best
}

// TeamPIFromIDs computes total team rating from hero BIDs.
func (e *Engine) TeamPIFromIDs(st *store.Store, team []string) int {
	if len(team) == 0 {
		return 0
	}
	allProg := st.LoadAllHeroProgress()
	total := 0
	for _, bid := range team {
		h := e.BuildHeroEntryWithForge(st, bid, allProg)
		total += heroEntryPI(h)
	}
	return total
}

// BuildSweepInfo calculates sweep availability for a Story/Event/Daily quest.
func (e *Engine) BuildSweepInfo(st *store.Store, qid, setID string, now time.Time) SweepInfo {
	es := e.ComputePvEEnergy(st, now.Unix())
	info := SweepInfo{
		EnergyBalance: es.Balance,
		EnergyMax:     es.Max,
	}
	isDaily := IsDailyQuestID(qid) && !e.IsMuseum

	var (
		cs        *CompiledStory
		completed bool
		mastered  bool
		explored  []string
		recPI     int
	)
	if isDaily {
		dc := e.EnsureDailyQuests(st, now)
		if dc == nil {
			return info
		}
		var ok bool
		cs, ok = dc.Stories[qid]
		if !ok {
			return info
		}
		ds, _ := st.LoadDailyState(dc.DateKey)
		completed = ds.Completed[qid]
		mastered = ds.Mastered[qid]
		explored = ds.Explored[qid]
		recPI = dc.Rewards[qid].RecommendedPI
		if recPI <= 0 {
			recPI = 2000
		}
	} else {
		var ok bool
		cs, ok = e.StoryAt(qid)
		if !ok {
			return info
		}
		pState := st.LoadState()
		completed = sweepContains(pState.CompletedQuests, qid)
		mastered = sweepContains(pState.MasteredQuests, qid)
		explored = pState.Explored[qid]
		recPI, _ = e.computeStoryRecommendedPI(cs)
	}

	wc := 1
	if cs != nil && cs.Board.WalkableCount > 0 {
		wc = cs.Board.WalkableCount
	}
	pct := 0
	if mastered {
		pct = 100
	} else if len(explored) > 0 {
		pct = int(math.Round(float64(len(explored)) * 100.0 / float64(wc)))
		if pct > 99 {
			pct = 99
		}
	}

	info.Completed = completed
	info.Mastered = mastered
	info.ExplorationPct = pct
	info.RecommendedPartyPI = recPI
	info.MinTeamPI = int(math.Ceil(float64(recPI) * 0.5))

	// Hide sweep completely on 100% explored maps.
	if mastered || pct >= 100 {
		info.Visible = false
		info.Eligible = false
		info.Reason = "already_mastered"
		return info
	}
	branch := e.FindNextSweepBranch(cs, explored)
	if branch == nil {
		info.Visible = false
		info.Eligible = false
		info.Reason = "no_unexplored_branch"
		return info
	}

	info.EnergyCost = branch.EnemyCount
	info.Visible = completed
	if !completed {
		info.Eligible = false
		info.Reason = "not_completed"
		return info
	}
	if es.Balance < branch.EnemyCount {
		info.Eligible = false
		info.Reason = "insufficient_energy"
		return info
	}
	info.Eligible = true
	return info
}

// ExecuteSweep performs one sweep of the next unexplored branch, consuming enemy-count PvE energy.
func (e *Engine) ExecuteSweep(st *store.Store, qid, setID string, team []string, clientTeamPI int, now time.Time) map[string]any {
	nowUnix := now.Unix()
	isDaily := IsDailyQuestID(qid) && !e.IsMuseum

	info := e.BuildSweepInfo(st, qid, setID, now)
	if !info.Completed {
		return map[string]any{"error": "sweep_not_completed", "result": nil}
	}
	if info.Mastered || info.ExplorationPct >= 100 {
		return map[string]any{"error": "sweep_already_mastered", "result": nil}
	}

	teamPI := clientTeamPI
	if len(team) > 0 {
		if serverPI := e.TeamPIFromIDs(st, team); serverPI > 0 {
			teamPI = serverPI
		}
	}
	if info.MinTeamPI > 0 && teamPI < info.MinTeamPI {
		return map[string]any{
			"error": fmt.Sprintf("sweep_team_pi_too_low:%d<%d", teamPI, info.MinTeamPI),
			"result": map[string]any{
				"teamPI":    teamPI,
				"minTeamPI": info.MinTeamPI,
			},
		}
	}

	var (
		cs     *CompiledStory
		dc     *dailyCache
		ds     store.DailyState
		pState store.ServerState
	)
	if isDaily {
		dc = e.EnsureDailyQuests(st, now)
		if dc == nil {
			return map[string]any{"error": "sweep_daily_unavailable", "result": nil}
		}
		var ok bool
		cs, ok = dc.Stories[qid]
		if !ok {
			return map[string]any{"error": "sweep_quest_not_found", "result": nil}
		}
		ds, _ = st.LoadDailyState(dc.DateKey)
	} else {
		var ok bool
		cs, ok = e.StoryAt(qid)
		if !ok {
			return map[string]any{"error": "sweep_quest_not_found", "result": nil}
		}
		pState = st.LoadState()
	}

	var explored []string
	if isDaily {
		explored = ds.Explored[qid]
	} else {
		explored = pState.Explored[qid]
	}
	branch := e.FindNextSweepBranch(cs, explored)
	if branch == nil {
		return map[string]any{"error": "sweep_already_mastered", "result": nil}
	}

	esAfter, ok := e.ConsumePvEEnergy(st, branch.EnemyCount, nowUnix)
	if !ok {
		return map[string]any{
			"error": "sweep_insufficient_energy",
			"result": map[string]any{
				"energyCost":    branch.EnemyCount,
				"energyBalance": esAfter.Balance,
			},
		}
	}

	// Mark every tile in the swept branch as explored.
	for _, pt := range branch.Points {
		if !sweepContains(explored, pt) {
			explored = append(explored, pt)
		}
	}

	wc := 1
	if cs.Board.WalkableCount > 0 {
		wc = cs.Board.WalkableCount
	}
	newlyMastered := len(explored) >= wc || e.FindNextSweepBranch(cs, explored) == nil

	// Persist exploration and calculate rewards.
	xpGain := 0
	goldGain := 0
	compChipsGain := 0
	mastChipsGain := 0
	compEvoGain := map[string]int{}
	mastEvoGain := map[string]int{}
	evoGain := map[string]int{}
	fragGain := map[string]int{}
	rewards := make([]map[string]any, 0, 8)
	replayResults := make([]map[string]any, 0, 8)
	masteryResults := make([]map[string]any, 0, 8)

	if isDaily {
		if ds.Explored == nil {
			ds.Explored = map[string][]string{}
		}
		ds.Explored[qid] = explored
		ds.Completed[qid] = true
		spec := dc.Rewards[qid]
		goldGain += spec.CompGold
		compChipsGain += spec.CompChips
		xpGain += branch.EnemyCount * 60
		for k, q := range spec.CompEvos {
			compEvoGain[k] += q
			evoGain[k] += q
		}
		if newlyMastered {
			ds.Mastered[qid] = true
			mastChipsGain += spec.ExplChips
			for k, q := range spec.ExplEvos {
				mastEvoGain[k] += q
				evoGain[k] += q
			}
			for k, q := range spec.ExplFrags {
				fragGain[k] += q
			}
		}
		_ = st.SaveDailyState(ds)
	} else {
		if pState.Explored == nil {
			pState.Explored = map[string][]string{}
		}
		pState.Explored[qid] = explored
		if !sweepContains(pState.CompletedQuests, qid) {
			pState.CompletedQuests = append(pState.CompletedQuests, qid)
		}
		rw := e.StoryIndex.QuestRewards[qid]
		xpGain += rw.XPWin*max(branch.EnemyCount-1, 0) + rw.XPBoss
		if xpGain <= 0 {
			xpGain = branch.EnemyCount * 50
		}
		goldGain += branch.EnemyCount * 200
		if newlyMastered {
			if !sweepContains(pState.MasteredQuests, qid) {
				pState.MasteredQuests = append(pState.MasteredQuests, qid)
			}
			for k, q := range rw.MasterySparks {
				mastEvoGain[k] += q
				evoGain[k] += q
			}
		}
		_ = st.SaveState(pState)
	}

	async := make([]map[string]any, 0, 6)
	resPayload := []map[string]any{PvEEnergyResourceUpdate(esAfter)}

	if xpGain > 0 {
		_, newXP := st.AddPlayerXP(e.IsMuseum, xpGain)
		resPayload = append(resPayload, map[string]any{"resource": "xp", "balance": newXP, "max": 999999999})
		item := map[string]any{"t": "res", "n": "xp", "q": xpGain}
		rewards = append(rewards, item)
		replayResults = append(replayResults, item)
	}
	if goldGain > 0 {
		newSC := st.AddPlayerGold(e.IsMuseum, goldGain)
		resPayload = append(resPayload, map[string]any{"resource": "sc", "balance": newSC, "max": 999999999})
		item := map[string]any{"t": "res", "n": "sc", "q": goldGain}
		rewards = append(rewards, item)
		replayResults = append(replayResults, item)
	}
	chipsGain := compChipsGain + mastChipsGain
	if chipsGain > 0 {
		newChips := st.AddPvPCur(e.IsMuseum, chipsGain)
		resPayload = append(resPayload,
			map[string]any{"resource": "generic_bot_chip", "balance": newChips, "max": 999999999},
			map[string]any{"resource": "pvp-cur", "balance": newChips, "max": 999999999},
		)
		rewards = append(rewards, map[string]any{"t": "res", "n": "generic_bot_chip", "q": chipsGain})
		if compChipsGain > 0 {
			replayResults = append(replayResults, map[string]any{"t": "res", "n": "generic_bot_chip", "q": compChipsGain})
		}
		if mastChipsGain > 0 {
			masteryResults = append(masteryResults, map[string]any{"t": "res", "n": "generic_bot_chip", "q": mastChipsGain})
		}
	}
	async = append(async, map[string]any{
		"component": "ResourcesManager",
		"channel":   "",
		"message":   "update",
		"payload":   resPayload,
	})

	if len(evoGain) > 0 {
		evos, wins := e.CurrentEvoCounts(st)
		evoUpdates := map[string]int{}
		for id, q := range evoGain {
			if q <= 0 {
				continue
			}
			evos[id] += q
			evoUpdates[id] = evos[id]
			rewards = append(rewards, map[string]any{"t": "hevl", "n": id, "q": q})
		}
		for id, q := range compEvoGain {
			if q > 0 {
				replayResults = append(replayResults, map[string]any{"t": "hevl", "n": id, "q": q})
			}
		}
		for id, q := range mastEvoGain {
			if q > 0 {
				masteryResults = append(masteryResults, map[string]any{"t": "hevl", "n": id, "q": q})
			}
		}
		_ = st.SaveEvoCounts(e.EvoItemIDs, evos, wins)
		async = append(async, map[string]any{
			"component": "BCGManager",
			"channel":   "",
			"message":   "heroes-updated",
			"payload": map[string]any{
				"result": map[string]any{
					"updates": map[string]any{"inventory": map[string]any{"bp": evoUpdates}},
				},
			},
		})
	}

	if len(fragGain) > 0 {
		fragChanges := make([]map[string]any, 0, len(fragGain))
		for tok, q := range fragGain {
			if q <= 0 {
				continue
			}
			next := e.AddFragmentCount(st, tok, q)
			fragChanges = append(fragChanges, map[string]any{"token": tok, "count": next})
			item := map[string]any{"t": "gf", "n": tok, "q": q}
			rewards = append(rewards, item)
			masteryResults = append(masteryResults, item)
		}
		async = append(async, gachaAsync("fragment", fragChanges))
	}

	pct := 100
	if !newlyMastered {
		pct = int(math.Round(float64(len(explored)) * 100.0 / float64(wc)))
		if pct > 99 {
			pct = 99
		}
	}

	return map[string]any{
		"error": nil,
		"result": map[string]any{
			"qid":            qid,
			"energyCost":     branch.EnemyCount,
			"energyBalance":  esAfter.Balance,
			"energyMax":      esAfter.Max,
			"explorationPct": pct,
			"clearedCount":   len(explored),
			"walkableCount":  wc,
			"newlyMastered":  newlyMastered,
			"rewards":        rewards,
			"replayResults":  replayResults,
			"masteryResults": masteryResults,
			"sweep":          e.BuildSweepInfo(st, qid, setID, now),
		},
		"async": async,
	}
}

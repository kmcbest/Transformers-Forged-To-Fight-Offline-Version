package handlers

import (
	"fmt"
	"net/http"
	"strings"
	"time"
)

type pvpMatchupState struct {
	UserHero     string
	OpponentHero string
	AIDifficulty string
	State        string // "none", "inprogress", "resolved"
	Outcome      string // "NONE", "WON", "LOST"
	FightId      string
}

type pvpOpponentSquad struct {
	Uid      int
	Name     string
	Tag      string
	Level    int
	Portrait string
	Faction  string
	Bids     []string
	Matchups []*pvpMatchupState
}

type pvpSeriesState struct {
	PID           string
	State         string // "selecting", "locking_in", "active", "rewarding", "completed", "quit"
	UserHeroes    []string
	Opponents     []*pvpOpponentSquad
	OpponentIndex int
}

func (h *Stage1) ensurePvPMapLocked() {
	if h.pvpMatches == nil {
		h.pvpMatches = make(map[string]*pvpSeriesState)
	}
}

func (h *Stage1) buildPvPUserDataList() []any {
	return []any{
		map[string]any{"pid": "arena_versus", "winStreak": 0, "wins": 0, "losses": 0, "longestStreak": 0, "findAttempts": 0},
		map[string]any{"pid": "custom_arena", "winStreak": 0, "wins": 0, "losses": 0, "longestStreak": 0, "findAttempts": 0},
	}
}

func (h *Stage1) pickFallbackTeam(n int) []string {
	team := h.Store.GetSavedQuestTeam()
	if len(team) == 0 {
		team = h.GD.DefaultTeam()
	}
	out := make([]string, 0, n)
	for _, b := range team {
		if _, ok := h.GD.RosterMap[b]; ok {
			out = append(out, b)
			if len(out) >= n {
				return out
			}
		}
	}
	rolled := h.GD.RollMuseumArrivalEnemies(out)
	for _, b := range rolled {
		out = append(out, b)
		if len(out) >= n {
			break
		}
	}
	return out
}

func (h *Stage1) buildArenaOpponents(pid string, userHeroes []string) []*pvpOpponentSquad {
	rand3 := func(exclude []string) []string {
		p := h.GD.RollMuseumArrivalEnemies(exclude)
		if len(p) > 3 {
			return p[:3]
		}
		if len(p) == 0 {
			return []string{"megatron_gs_leader2015", "starscream_gs_leader2015", "soundwave_gs"}
		}
		for len(p) < 3 {
			p = append(p, p[len(p)-1])
		}
		return p
	}

	var squad0Bids []string
	squad0Name := "随机对手 A"
	squad0Tag := "BOT"
	if pid == "custom_arena" {
		custom := h.Store.LoadCustomArenaOpponents()
		if len(custom) > 0 {
			squad0Bids = append([]string{}, custom...)
			for len(squad0Bids) < 3 {
				squad0Bids = append(squad0Bids, squad0Bids[len(squad0Bids)-1])
			}
			if len(squad0Bids) > 3 {
				squad0Bids = squad0Bids[:3]
			}
			squad0Name = "自定义阵容"
			squad0Tag = "CUST"
		}
	}
	if len(squad0Bids) == 0 {
		squad0Bids = rand3(userHeroes)
	}
	squad1Bids := rand3(squad0Bids)
	squad2Bids := rand3(append(append([]string{}, squad0Bids...), squad1Bids...))

	makeSquad := func(uid int, name, tag string, bids []string) *pvpOpponentSquad {
		n := len(userHeroes)
		if len(bids) < n {
			n = len(bids)
		}
		if n == 0 {
			n = 3
		}
		mus := make([]*pvpMatchupState, 0, n)
		for i := 0; i < n; i++ {
			uh := userHeroes[i%len(userHeroes)]
			oh := bids[i%len(bids)]
			mus = append(mus, &pvpMatchupState{
				UserHero:     uh,
				OpponentHero: oh,
				AIDifficulty: "ai_easy",
				State:        "none",
				Outcome:      "NONE",
				FightId:      fmt.Sprintf("%s_%d_%d", pid, uid, i),
			})
		}
		return &pvpOpponentSquad{
			Uid:      uid,
			Name:     name,
			Tag:      tag,
			Level:    60,
			Portrait: bids[0],
			Faction:  "decepticon",
			Bids:     bids,
			Matchups: mus,
		}
	}

	return []*pvpOpponentSquad{
		makeSquad(900001, squad0Name, squad0Tag, squad0Bids),
		makeSquad(900002, "赛博随机队 B", "BOTB", squad1Bids),
		makeSquad(900003, "赛博随机队 C", "BOTC", squad2Bids),
	}
}

func (h *Stage1) serializeSeries(s *pvpSeriesState) map[string]any {
	progress := h.Store.LoadAllHeroProgress()
	opps := make([]any, 0, len(s.Opponents))
	for _, sq := range s.Opponents {
		teamArr := make([]any, 0, len(sq.Bids))
		for _, bid := range sq.Bids {
			teamArr = append(teamArr, h.GD.BuildHeroEntryWithForge(h.Store, bid, progress))
		}
		muArr := make([]any, 0, len(sq.Matchups))
		for _, mu := range sq.Matchups {
			muArr = append(muArr, map[string]any{
				"userHero":     map[string]any{"bid": mu.UserHero},
				"opponentHero": map[string]any{"bid": mu.OpponentHero},
				"aip":          mu.AIDifficulty,
				"state":        mu.State,
				"outcome":      mu.Outcome,
				"basePoints":   100,
				"actualPoints": 100,
				"fightId":      mu.FightId,
			})
		}
		opps = append(opps, map[string]any{
			"uid":      sq.Uid,
			"team":     teamArr,
			"matchups": muArr,
			"userData": map[string]any{
				"name":      sq.Name,
				"tag":       sq.Tag,
				"level":     sq.Level,
				"portrait":  sq.Portrait,
				"factionId": sq.Faction,
				"pvpStats": map[string]any{
					"pid":           s.PID,
					"winStreak":     0,
					"wins":          0,
					"losses":        0,
					"longestStreak": 0,
					"findAttempts":  0,
				},
			},
		})
	}
	return map[string]any{
		"pid":           s.PID,
		"state":         s.State,
		"opponents":     opps,
		"opponentIndex": s.OpponentIndex,
		"fightRewards":  []any{},
		"seriesRewards": map[string]any{},
		"milestones":    []any{},
	}
}

func (h *Stage1) heroSpecFromProgress(bid string) map[string]any {
	progress := h.Store.LoadAllHeroProgress()
	ent := h.GD.BuildHeroEntryWithForge(h.Store, bid, progress)
	rank := 5
	level := 50
	if r, ok := ent["rank"].(int); ok && r > 0 {
		rank = r
	} else if rf, ok := ent["rank"].(float64); ok && rf > 0 {
		rank = int(rf)
	}
	if lv, ok := ent["level"].(int); ok && lv > 0 {
		level = lv
	} else if lvf, ok := ent["level"].(float64); ok && lvf > 0 {
		level = int(lvf)
	}
	return map[string]any{"bid": bid, "rank": rank, "level": level}
}

func (h *Stage1) handleFindArenaOpponent(w http.ResponseWriter, r *http.Request, start time.Time) {
	req := readJSONBody(r)
	pid, _ := req["arenaID"].(string)
	if pid == "" {
		pid, _ = req["pid"].(string)
	}
	if pid == "" {
		pid = "custom_arena"
	}
	userHeroes := h.parseValidCustomOpponents(req["heroes"])
	if len(userHeroes) == 0 {
		userHeroes = h.pickFallbackTeam(3)
	}
	for len(userHeroes) < 3 {
		userHeroes = append(userHeroes, userHeroes[len(userHeroes)-1])
	}

	h.pvpMu.Lock()
	h.ensurePvPMapLocked()
	s := &pvpSeriesState{
		PID:           pid,
		State:         "selecting",
		UserHeroes:    userHeroes,
		Opponents:     h.buildArenaOpponents(pid, userHeroes),
		OpponentIndex: 0,
	}
	h.pvpMatches[pid] = s
	md := h.serializeSeries(s)
	h.pvpMu.Unlock()

	h.writeEnvelope(w, r, start, map[string]any{
		"pvpMatchData": []any{md},
		"pvpUserData":  h.buildPvPUserDataList(),
	})
}

func (h *Stage1) handleGetNewArenaOpponent(w http.ResponseWriter, r *http.Request, start time.Time) {
	req := readJSONBody(r)
	pid, _ := req["pid"].(string)
	if pid == "" {
		pid = "custom_arena"
	}

	h.pvpMu.Lock()
	h.ensurePvPMapLocked()
	s, ok := h.pvpMatches[pid]
	if !ok {
		s = &pvpSeriesState{
			PID:        pid,
			State:      "selecting",
			UserHeroes: h.pickFallbackTeam(3),
		}
		h.pvpMatches[pid] = s
	}
	s.Opponents = h.buildArenaOpponents(pid, s.UserHeroes)
	s.OpponentIndex = 0
	s.State = "selecting"
	md := h.serializeSeries(s)
	h.pvpMu.Unlock()

	h.writeEnvelope(w, r, start, map[string]any{
		"pvpMatchData": []any{md},
		"pvpUserData":  h.buildPvPUserDataList(),
	})
}

func (h *Stage1) handleSelectArenaOpponent(w http.ResponseWriter, r *http.Request, start time.Time) {
	req := readJSONBody(r)
	pid, _ := req["pid"].(string)
	if pid == "" {
		pid = "custom_arena"
	}
	idx := 0
	if v, ok := req["index"].(float64); ok && int(v) >= 0 {
		idx = int(v)
	}

	h.pvpMu.Lock()
	h.ensurePvPMapLocked()
	s, ok := h.pvpMatches[pid]
	if !ok {
		s = &pvpSeriesState{
			PID:        pid,
			UserHeroes: h.pickFallbackTeam(3),
		}
		s.Opponents = h.buildArenaOpponents(pid, s.UserHeroes)
		h.pvpMatches[pid] = s
	}
	if idx >= len(s.Opponents) {
		idx = 0
	}
	s.OpponentIndex = idx
	s.State = "locking_in"
	md := h.serializeSeries(s)
	h.pvpMu.Unlock()

	h.writeEnvelope(w, r, start, map[string]any{
		"pvpMatchData": []any{md},
		"pvpUserData":  h.buildPvPUserDataList(),
	})
}

func (h *Stage1) handleArenaLockIn(w http.ResponseWriter, r *http.Request, start time.Time) {
	req := readJSONBody(r)
	pid, _ := req["pid"].(string)
	if pid == "" {
		pid = "custom_arena"
	}
	ordered := h.parseValidCustomOpponents(req["heroes"])

	h.pvpMu.Lock()
	h.ensurePvPMapLocked()
	s, ok := h.pvpMatches[pid]
	if !ok {
		s = &pvpSeriesState{
			PID:        pid,
			UserHeroes: h.pickFallbackTeam(3),
		}
		s.Opponents = h.buildArenaOpponents(pid, s.UserHeroes)
		h.pvpMatches[pid] = s
	}
	if len(ordered) > 0 {
		s.UserHeroes = ordered
		if s.OpponentIndex >= 0 && s.OpponentIndex < len(s.Opponents) {
			sq := s.Opponents[s.OpponentIndex]
			for i := 0; i < len(sq.Matchups) && i < len(ordered); i++ {
				sq.Matchups[i].UserHero = ordered[i]
			}
		}
	}
	s.State = "active"
	md := h.serializeSeries(s)
	h.pvpMu.Unlock()

	h.writeEnvelope(w, r, start, map[string]any{
		"pvpMatchData": []any{md},
		"pvpUserData":  h.buildPvPUserDataList(),
	})
}

func (h *Stage1) handleArenaQuit(w http.ResponseWriter, r *http.Request, start time.Time) {
	req := readJSONBody(r)
	pid, _ := req["pid"].(string)
	if pid == "" {
		pid = "custom_arena"
	}

	h.pvpMu.Lock()
	h.ensurePvPMapLocked()
	s, ok := h.pvpMatches[pid]
	if ok {
		s.State = "quit"
		md := h.serializeSeries(s)
		delete(h.pvpMatches, pid)
		h.pvpMu.Unlock()
		h.writeEnvelope(w, r, start, map[string]any{
			"pvpMatchData": []any{md},
			"pvpUserData":  h.buildPvPUserDataList(),
		})
		return
	}
	h.pvpMu.Unlock()
	h.writeEnvelope(w, r, start, map[string]any{
		"pvpMatchData": []any{map[string]any{"pid": pid, "state": "quit", "opponents": []any{}, "opponentIndex": 0}},
		"pvpUserData":  h.buildPvPUserDataList(),
	})
}

func (h *Stage1) handleArenaClaimRewards(w http.ResponseWriter, r *http.Request, start time.Time) {
	req := readJSONBody(r)
	pid, _ := req["pid"].(string)
	if pid == "" {
		pid = "custom_arena"
	}
	h.pvpMu.Lock()
	h.ensurePvPMapLocked()
	if s, ok := h.pvpMatches[pid]; ok {
		s.State = "completed"
		md := h.serializeSeries(s)
		delete(h.pvpMatches, pid)
		h.pvpMu.Unlock()
		h.writeEnvelope(w, r, start, map[string]any{
			"pvpMatchData": []any{md},
			"pvpUserData":  h.buildPvPUserDataList(),
		})
		return
	}
	h.pvpMu.Unlock()
	h.writeEnvelope(w, r, start, map[string]any{
		"pvpMatchData": []any{map[string]any{"pid": pid, "state": "completed", "opponents": []any{}, "opponentIndex": 0}},
		"pvpUserData":  h.buildPvPUserDataList(),
	})
}

func (h *Stage1) handleArenaRetryMatch(w http.ResponseWriter, r *http.Request, start time.Time) {
	req := readJSONBody(r)
	mid, _ := req["mid"].(string)
	h.pvpMu.Lock()
	h.ensurePvPMapLocked()
	var md map[string]any
	for _, s := range h.pvpMatches {
		if s.OpponentIndex >= 0 && s.OpponentIndex < len(s.Opponents) {
			for _, mu := range s.Opponents[s.OpponentIndex].Matchups {
				if mu.FightId == mid || mu.State == "inprogress" {
					md = h.serializeSeries(s)
					break
				}
			}
		}
	}
	h.pvpMu.Unlock()
	arr := []any{}
	if md != nil {
		arr = append(arr, md)
	}
	h.writeEnvelope(w, r, start, map[string]any{
		"pvpMatchData": arr,
		"pvpUserData":  h.buildPvPUserDataList(),
	})
}

func (h *Stage1) handleGetActivePvPData(w http.ResponseWriter, r *http.Request, start time.Time) {
	h.pvpMu.Lock()
	h.ensurePvPMapLocked()
	out := make([]any, 0, len(h.pvpMatches))
	for _, s := range h.pvpMatches {
		out = append(out, h.serializeSeries(s))
	}
	h.pvpMu.Unlock()
	h.writeEnvelope(w, r, start, out)
}

func (h *Stage1) handleGetPvPUserData(w http.ResponseWriter, r *http.Request, start time.Time) {
	h.writeEnvelope(w, r, start, h.buildPvPUserDataList())
}

func (h *Stage1) handleActivatePvPFight(w http.ResponseWriter, r *http.Request, start time.Time) {
	req := readJSONBody(r)
	pid, _ := req["pid"].(string)
	if pid == "" {
		pid, _ = req["eventId"].(string)
	}

	var userBID, oppBID string
	var md map[string]any

	h.pvpMu.Lock()
	h.ensurePvPMapLocked()
	if s, ok := h.pvpMatches[pid]; ok && s.OpponentIndex >= 0 && s.OpponentIndex < len(s.Opponents) {
		sq := s.Opponents[s.OpponentIndex]
		var next *pvpMatchupState
		for _, mu := range sq.Matchups {
			if mu.State != "resolved" {
				next = mu
				break
			}
		}
		if next != nil {
			next.State = "inprogress"
			userBID = next.UserHero
			oppBID = next.OpponentHero
			s.State = "active"
		}
		md = h.serializeSeries(s)
	}
	h.pvpMu.Unlock()

	if userBID == "" {
		team := h.pickFallbackTeam(1)
		userBID = team[0]
	}
	if oppBID == "" {
		oppBID = "megatron_gs_leader2015"
		customOpps := h.Store.LoadCustomArenaOpponents()
		if pid == "custom_arena" && len(customOpps) > 0 {
			slot := 0
			if v, ok := req["matchIndex"].(float64); ok && int(v) >= 0 {
				slot = int(v)
			} else if v, ok := req["slot"].(float64); ok && int(v) >= 0 {
				slot = int(v)
			}
			oppBID = customOpps[slot%len(customOpps)]
		}
	}

	details := h.GD.BuildBaseHeroDetailsScaled([]any{
		h.heroSpecFromProgress(userBID),
		h.heroSpecFromProgress(oppBID),
	}, false)

	matchArr := []any{}
	if md != nil {
		matchArr = append(matchArr, md)
	}
	data := map[string]any{
		"pvpMatchData": matchArr,
		"pvpUserData":  h.buildPvPUserDataList(),
		"matchAttributes": map[string]any{
			"userHero":     details[0],
			"opponentHero": details[1],
		},
	}
	asyncMsg := map[string]any{
		"component": "PVPManager",
		"channel":   "",
		"message":   "match-activated",
		"payload":   data,
	}
	h.writeEnvelopeAsync(w, r, start, data, []any{asyncMsg})
}

func (h *Stage1) handleResolvePvPFight(w http.ResponseWriter, r *http.Request, start time.Time) {
	req := readJSONBody(r)
	mid, _ := req["matchId"].(string)
	if mid == "" {
		mid, _ = req["mid"].(string)
	}
	outcome := "WON"
	if mr, ok := req["matchResults"].(map[string]any); ok {
		if res, ok := mr["result"].(string); ok && strings.EqualFold(res, "LOST") {
			outcome = "LOST"
		}
	} else if res, ok := req["result"].(string); ok && strings.EqualFold(res, "LOST") {
		outcome = "LOST"
	}

	var md map[string]any
	h.pvpMu.Lock()
	h.ensurePvPMapLocked()
	var targetSeries *pvpSeriesState
	var targetMu *pvpMatchupState
	for _, s := range h.pvpMatches {
		if s.OpponentIndex < 0 || s.OpponentIndex >= len(s.Opponents) {
			continue
		}
		for _, mu := range s.Opponents[s.OpponentIndex].Matchups {
			if (mid != "" && mu.FightId == mid) || (mid == "" && mu.State == "inprogress") {
				targetSeries = s
				targetMu = mu
				break
			}
		}
		if targetMu != nil {
			break
		}
	}
	if targetSeries != nil && targetMu != nil {
		targetMu.State = "resolved"
		targetMu.Outcome = outcome
		allDone := true
		for _, mu := range targetSeries.Opponents[targetSeries.OpponentIndex].Matchups {
			if mu.State != "resolved" {
				allDone = false
				break
			}
		}
		if allDone {
			targetSeries.State = "rewarding"
		}
		md = h.serializeSeries(targetSeries)
	}
	h.pvpMu.Unlock()

	matchArr := []any{}
	if md != nil {
		matchArr = append(matchArr, md)
	}
	data := map[string]any{
		"pvpMatchData": matchArr,
		"pvpUserData":  h.buildPvPUserDataList(),
	}
	asyncMsg := map[string]any{
		"component": "PVPManager",
		"channel":   "",
		"message":   "match-resolved",
		"payload":   data,
	}
	h.writeEnvelopeAsync(w, r, start, data, []any{asyncMsg})
}

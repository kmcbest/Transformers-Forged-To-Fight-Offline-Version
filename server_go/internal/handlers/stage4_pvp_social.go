package handlers

import (
	"net/http"
	"strings"
	"time"
)

func (h *Stage1) buildOfflineAlliance(uid, name string) map[string]any {
	now := time.Now().Unix()
	member := map[string]any{
		"uid":             uid,
		"name":            name,
		"tag":             "",
		"rank":            "leader",
		"joinTime":        1,
		"login_time_last": now,
		"time_join":       1,
		"stats":           map[string]any{},
	}
	return map[string]any{
		"aid":              offlineAllianceID,
		"uid":              offlineAllianceID,
		"name":             "Offline Alliance",
		"tag":              "OFF",
		"msg":              "A local alliance for offline missions.",
		"privMsg":          "",
		"privmsg":          "",
		"language":         "en",
		"lang":             "en",
		"locale":           "en",
		"localizedCountry": "",
		"geo":              "",
		"pubType":          "open",
		"data":             map[string]any{},
		"joinReqs":         []any{},
		"creationTime":     1,
		"time_join":        1,
		"stats":            map[string]any{},
		"gamestats":        map[string]any{},
		"res":              map[string]any{},
		"resourcesStatus":  map[string]any{},
		"mjr":              []any{},
		"numMembers":       1,
		"count":            1,
		"members":          []any{member},
		"kickedMembers":    map[string]any{},
		"config":           map[string]any{},
		"set":              map[string]any{},
	}
}

// HandleAllianceBridgeSync serves POST /tftf/alliance/sync.
func (h *Stage1) HandleAllianceBridgeSync(w http.ResponseWriter, r *http.Request) {
	if r.Method != http.MethodPost {
		w.Header().Set("Allow", "POST")
		w.Header().Set("Content-Type", "application/json")
		w.WriteHeader(http.StatusMethodNotAllowed)
		_, _ = w.Write([]byte(`{"err":"Alliance sync requires POST.","error":"Alliance sync requires POST.","retry":false,"fatal":false,"result":{}}`))
		return
	}
	start := time.Now()
	if h.GD.IsMuseum {
		h.writeEnvelope(w, r, start, map[string]any{"ok": false, "err": "museum_offline"})
		return
	}
	req := readJSONBody(r)
	uid, _ := req["uid"].(string)
	if uid == "" {
		h.writeErrorEnvelope(w, r, start, "Mesh identity is unavailable.")
		return
	}
	state := h.Store.LoadAlliance()
	state["mesh_uid"] = uid
	state["last_sync"] = time.Now().Unix()
	_ = h.Store.SaveAlliance(state)
	h.writeEnvelope(w, r, start, map[string]any{
		"ok":      true,
		"records": []any{},
		"joins":   []any{},
		"leaves":  []any{},
	})
}

// HandleAlliances serves /alliances/*.
func (h *Stage1) HandleAlliances(w http.ResponseWriter, r *http.Request) {
	start := time.Now()
	if h.GD.IsMuseum {
		h.writeEnvelope(w, r, start, map[string]any{})
		return
	}
	action := lastPathSegment(r.URL.Path)
	sess := h.Store.SessionForToken(r.URL.Query().Get("stoken"))
	aid := h.currentAllianceID()

	switch action {
	case "refresh", "details":
		if aid == "" {
			h.writeEnvelope(w, r, start, map[string]any{"amri": 30})
			return
		}
		al := h.buildOfflineAlliance(sess.UID, sess.Name)
		members := al["members"]
		delete(al, "members")
		res := map[string]any{
			"alliance": al,
			"members":  members,
		}
		if action == "refresh" {
			res["amri"] = 30
		}
		h.writeEnvelope(w, r, start, res)
	case "find", "find-recommended":
		al := h.buildOfflineAlliance(sess.UID, sess.Name)
		res := map[string]any{"alliances": []any{al}}
		if action == "find-recommended" {
			res["expiry"] = time.Now().Unix() + 60
		}
		h.writeEnvelope(w, r, start, res)
	case "join", "request-join":
		state := h.Store.LoadAlliance()
		state["selected_aid"] = offlineAllianceID
		_ = h.Store.SaveAlliance(state)
		al := h.buildOfflineAlliance(sess.UID, sess.Name)
		members := al["members"]
		delete(al, "members")
		h.writeEnvelope(w, r, start, map[string]any{"alliance": al, "members": members})
	case "leave":
		state := h.Store.LoadAlliance()
		state["selected_aid"] = ""
		_ = h.Store.SaveAlliance(state)
		h.writeEnvelope(w, r, start, map[string]any{"success": true})
	default:
		h.writeEnvelope(w, r, start, map[string]any{})
	}
}

// HandleAvESync serves POST /tftf/ave/sync.
func (h *Stage1) HandleAvESync(w http.ResponseWriter, r *http.Request) {
	if r.Method != http.MethodPost {
		w.Header().Set("Allow", "POST")
		w.Header().Set("Content-Type", "application/json")
		w.WriteHeader(http.StatusMethodNotAllowed)
		_, _ = w.Write([]byte(`{"err":"AvE sync requires POST.","error":"AvE sync requires POST.","retry":false,"fatal":false,"result":{}}`))
		return
	}
	start := time.Now()
	req := readJSONBody(r)
	state := h.Store.LoadAvE()
	if uid, ok := req["uid"].(string); ok && uid != "" {
		state["mesh_uid"] = uid
	}
	state["last_sync"] = time.Now().Unix()
	_ = h.Store.SaveAvE(state)
	h.writeEnvelope(w, r, start, map[string]any{"ok": true, "records": []any{}})
}

// HandlePvP serves /pvp/* and /matches/activate-match/pvp_fight.
func (h *Stage1) HandlePvP(w http.ResponseWriter, r *http.Request) {
	start := time.Now()
	p := r.URL.Path
	if strings.HasSuffix(p, "/pvp/set-custom-opponents") {
		h.handleSetCustomOpponents(w, r, start)
		return
	}
	if strings.HasSuffix(p, "/pvp/get-custom-opponents") {
		h.handleGetCustomOpponents(w, r, start)
		return
	}
	if strings.HasSuffix(p, "/pvp/find-custom-match") {
		h.handleFindCustomMatch(w, r, start)
		return
	}
	if strings.HasSuffix(p, "/pvp/find-arena-opponent") {
		h.handleFindArenaOpponent(w, r, start)
		return
	}
	if strings.HasSuffix(p, "/pvp/get-new-opponent") {
		h.handleGetNewArenaOpponent(w, r, start)
		return
	}
	if strings.HasSuffix(p, "/pvp/select-opponent") {
		h.handleSelectArenaOpponent(w, r, start)
		return
	}
	if strings.HasSuffix(p, "/pvp/lockin") {
		h.handleArenaLockIn(w, r, start)
		return
	}
	if strings.HasSuffix(p, "/pvp/quit") {
		h.handleArenaQuit(w, r, start)
		return
	}
	if strings.HasSuffix(p, "/pvp/match-loaded") {
		h.writeEnvelope(w, r, start, map[string]any{"ok": true})
		return
	}
	if strings.HasSuffix(p, "/pvp/retry-match") {
		h.handleArenaRetryMatch(w, r, start)
		return
	}
	if strings.HasSuffix(p, "/pvp/claim-rewards") {
		h.handleArenaClaimRewards(w, r, start)
		return
	}
	if strings.HasSuffix(p, "/pvp/get-pvp-match-data") {
		h.handleGetActivePvPData(w, r, start)
		return
	}
	if strings.HasSuffix(p, "/pvp/get-user-data") {
		h.handleGetPvPUserData(w, r, start)
		return
	}
	if strings.HasSuffix(p, "/pvp/clear-invalid-teams") {
		h.writeEnvelope(w, r, start, map[string]any{"pvpMatchData": []any{}, "pvpUserData": h.buildPvPUserDataList()})
		return
	}
	if h.GD.IsMuseum && (strings.HasSuffix(p, "/pvp/heartbeat") ||
		strings.HasSuffix(p, "/pvp/lobby") ||
		strings.HasSuffix(p, "/pvp/leave-match") ||
		strings.HasSuffix(p, "/pvp/fight-post") ||
		strings.HasSuffix(p, "/pvp/fight-poll") ||
		strings.HasSuffix(p, "/pvp/report-result") ||
		strings.HasSuffix(p, "/pvp/match-result")) {
		h.writeEnvelope(w, r, start, map[string]any{"disabled": true, "mode": "museum_offline"})
		return
	}
	if strings.HasSuffix(p, "/matches/activate-match/pvp_fight") {
		h.handleActivatePvPFight(w, r, start)
		return
	}
	if strings.HasSuffix(p, "/matches/resolve-match/pvp_fight") {
		h.handleResolvePvPFight(w, r, start)
		return
	}
	h.HandleCannedFallback(w, r)
}

func (h *Stage1) parseValidCustomOpponents(raw any) []string {
	arr, ok := raw.([]any)
	if !ok {
		return nil
	}
	out := make([]string, 0, 3)
	for _, it := range arr {
		bid, _ := it.(string)
		bid = strings.TrimSpace(bid)
		if bid == "" {
			continue
		}
		if _, exists := h.GD.RosterMap[bid]; !exists {
			continue
		}
		out = append(out, bid)
		if len(out) >= 3 {
			break
		}
	}
	return out
}

func (h *Stage1) handleSetCustomOpponents(w http.ResponseWriter, r *http.Request, start time.Time) {
	req := readJSONBody(r)
	picked := h.parseValidCustomOpponents(req["opponents"])
	if len(picked) == 0 {
		picked = h.parseValidCustomOpponents(req["heroes"])
	}
	if err := h.Store.SaveCustomArenaOpponents(picked); err != nil {
		http.Error(w, `{"error":"save_failed","result":null}`, http.StatusInternalServerError)
		return
	}
	h.writeEnvelope(w, r, start, map[string]any{
		"ok":        true,
		"pid":       "custom_arena",
		"opponents": picked,
	})
}

func (h *Stage1) handleGetCustomOpponents(w http.ResponseWriter, r *http.Request, start time.Time) {
	opps := h.Store.LoadCustomArenaOpponents()
	if opps == nil {
		opps = []string{}
	}
	h.writeEnvelope(w, r, start, map[string]any{
		"pid":       "custom_arena",
		"opponents": opps,
	})
}

// handleFindCustomMatch returns 3 opponent squads where slot 0 is the player-configured custom_arena squad.
func (h *Stage1) handleFindCustomMatch(w http.ResponseWriter, r *http.Request, start time.Time) {
	custom := h.Store.LoadCustomArenaOpponents()
	if len(custom) == 0 {
		picked := h.GD.RollMuseumArrivalEnemies(nil)
		if len(picked) > 3 {
			picked = picked[:3]
		}
		custom = picked
	}
	buildSquad := func(idx int, name string, bids []string) map[string]any {
		specs := make([]any, 0, len(bids))
		for _, b := range bids {
			specs = append(specs, map[string]any{"bid": b, "rank": 1, "level": 1})
		}
		heroes := h.GD.BuildBaseHeroDetailsScaled(specs, false)
		return map[string]any{
			"slot":     idx,
			"name":     name,
			"isCustom": idx == 0,
			"bids":     bids,
			"heroes":   heroes,
		}
	}
	randSquad := func(exclude []string) []string {
		p := h.GD.RollMuseumArrivalEnemies(exclude)
		if len(p) > 3 {
			return p[:3]
		}
		return p
	}
	squads := []any{
		buildSquad(0, "Custom Squad", custom),
		buildSquad(1, "Random Squad A", randSquad(custom)),
		buildSquad(2, "Random Squad B", randSquad(custom)),
	}
	h.writeEnvelope(w, r, start, map[string]any{
		"pid":       "custom_arena",
		"opponents": squads,
	})
}

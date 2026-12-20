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
		team := h.Store.GetSavedRaidTeam(h.GD.DefaultTeam())
		if len(team) == 0 {
			team = h.Store.GetSavedQuestTeam()
		}
		if len(team) == 0 {
			team = h.GD.DefaultTeam()
		}
		userBID := team[0]
		oppBID := "megatron_gs_leader2015"
		details := h.GD.BuildBaseHeroDetailsScaled([]any{
			map[string]any{"bid": userBID, "rank": 1, "level": 1},
			map[string]any{"bid": oppBID, "rank": 1, "level": 1},
		}, false)
		data := map[string]any{
			"pvpMatchData": []any{},
			"pvpUserData":  []any{},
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
		return
	}
	h.HandleCannedFallback(w, r)
}

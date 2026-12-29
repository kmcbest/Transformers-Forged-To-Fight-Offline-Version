package handlers

import (
	"net/http"
	"strings"
	"time"
)

// MissionsConfigPayload builds the missionsconfig group payload with Away Missions enabled
// and mutual hero exclusivity between away missions and combat modes.
func (h *Stage1) MissionsConfigPayload() map[string]any {
	return map[string]any{
		"configsHash": "offline-away-v2",
		"configs": map[string]any{
			"user-base": map[string]any{
				"minClaimInterval":              60,
				"minClaimPercentage":            0.25,
				"characterExclusivityTeamTypes": []string{"away", "pvp", "raid"},
			},
			"alliance-base": map[string]any{
				"minClaimInterval":              60,
				"minClaimPercentage":            0.25,
				"characterExclusivityTeamTypes": []string{},
			},
			"pve": map[string]any{
				"characterExclusivityTeamTypes": []string{"away"},
			},
			"pvp": map[string]any{
				"characterExclusivityTeamTypes": []string{"away", "user-base"},
				"enabled":                       true,
				"attackTeamSizeMin":             1,
				"attackTeamSizeMax":             3,
				"maxConsumablesPerPlayer":       0,
				"leaderboardId":                 "",
				"revengeValidTime":              86400,
				"maxRevengeChain":               3,
				"bucketSettings": []map[string]any{
					{
						"id":               "raid-tier-1",
						"attackWinBonus":   []any{},
						"findMatchCost":    []any{},
						"refreshMatchCost": []any{},
						"minRating":        0,
						"maxRating":        -1,
					},
				},
				"DisabledLevels": "karnak,hongkong,rust,mine",
			},
			"ava": map[string]any{
				"characterExclusivityTeamTypes": []string{"away"},
			},
			"ave": map[string]any{
				"characterExclusivityTeamTypes": []string{"away"},
			},
			"away": map[string]any{
				"enabled":                       true,
				"characterExclusivityTeamTypes": []string{"pve", "pvp", "ava-attack", "ava-defend", "ave", "away", "user-base"},
			},
			"bcg-combat": map[string]any{},
		},
	}
}

func (h *Stage1) patchAccountMissionsConfig(result map[string]any) {
	result["missionsconfig"] = map[string]any{
		"check":          "offline-away-v2",
		"refresh":        3600,
		"cache":          false,
		"missionsconfig": h.MissionsConfigPayload(),
	}
}

// HandleMissionsConfigRefresh serves GET/POST /autorefresh/missionsconfig/refresh.
func (h *Stage1) HandleMissionsConfigRefresh(w http.ResponseWriter, r *http.Request) {
	start := time.Now()
	now := time.Now().Unix()
	h.writeEnvelope(w, r, start, map[string]any{
		"name":           "missionsconfig",
		"err":            "",
		"check":          "offline-away-v2",
		"refresh":        now + 3600,
		"cache":          false,
		"missionsconfig": h.MissionsConfigPayload(),
	})
}

// HandleObjectivesAutoRefresh serves GET/POST /autorefresh/objectives/refresh.
func (h *Stage1) HandleObjectivesAutoRefresh(w http.ResponseWriter, r *http.Request) {
	start := time.Now()
	now := time.Now().Unix()
	h.writeEnvelope(w, r, start, map[string]any{
		"name":       "objectives",
		"err":        "",
		"check":      "offline-obj-" + time.Now().Format("150405"),
		"refresh":    now + 300,
		"cache":      false,
		"objectives": h.GD.AwayObjectivesPayload(h.Store, now),
	})
}

// HandleObjectivesRefresh serves POST /objectives/refresh.
func (h *Stage1) HandleObjectivesRefresh(w http.ResponseWriter, r *http.Request) {
	start := time.Now()
	now := time.Now().Unix()
	h.writeEnvelope(w, r, start, h.GD.AwayObjectivesPayload(h.Store, now))
}

// HandleObjectivesActivate serves POST /objectives/activate.
func (h *Stage1) HandleObjectivesActivate(w http.ResponseWriter, r *http.Request) {
	start := time.Now()
	req := readJSONBody(r)
	missionID := jsonString(req, "id", "")
	heroIDs := extractAwayHeroIDs(req)
	env := h.GD.ActivateAwayMission(h.Store, missionID, heroIDs, time.Now().Unix())
	h.writeLoggedEnvelope(w, r, start, env)
}

// HandleObjectivesComplete serves POST /objectives/complete.
func (h *Stage1) HandleObjectivesComplete(w http.ResponseWriter, r *http.Request) {
	start := time.Now()
	req := readJSONBody(r)
	missionID := jsonString(req, "id", "")
	env := h.GD.CompleteAwayMission(h.Store, missionID, time.Now().Unix())
	h.writeLoggedEnvelope(w, r, start, env)
}

// HandleObjectivesCancel serves POST /objectives/cancel.
func (h *Stage1) HandleObjectivesCancel(w http.ResponseWriter, r *http.Request) {
	start := time.Now()
	req := readJSONBody(r)
	missionID := jsonString(req, "id", "")
	env := h.GD.CancelAwayMission(h.Store, missionID, time.Now().Unix())
	h.writeLoggedEnvelope(w, r, start, env)
}

func extractAwayHeroIDs(req map[string]any) []string {
	var rawList []any
	if dataObj, ok := req["data"].(map[string]any); ok {
		if ctxObj, ok := dataObj["context"].(map[string]any); ok {
			if list, ok := ctxObj["heroIDs"].([]any); ok {
				rawList = list
			}
		}
		if rawList == nil {
			if list, ok := dataObj["heroIDs"].([]any); ok {
				rawList = list
			}
		}
	}
	if rawList == nil {
		if list, ok := req["heroIDs"].([]any); ok {
			rawList = list
		}
	}
	out := make([]string, 0, len(rawList))
	for _, v := range rawList {
		if s, ok := v.(string); ok {
			s = strings.TrimSpace(s)
			if s != "" {
				out = append(out, s)
			}
		}
	}
	return out
}

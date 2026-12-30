package handlers

import (
	"encoding/json"
	"net/http"
	"time"
)

// HandleQuestSweepInfo serves GET /quests/sweep-info/<qid> returning sweep eligibility, energy cost, and min PI.
func (h *Stage1) HandleQuestSweepInfo(w http.ResponseWriter, r *http.Request) {
	start := time.Now()
	qid := lastPathSegment(r.URL.Path)
	setID := r.URL.Query().Get("setId")
	info := h.GD.BuildSweepInfo(h.Store, qid, setID, time.Now())
	h.writeEnvelope(w, r, start, info)
}

// HandleQuestSweep serves POST /quests/sweep/<qid> to sweep the next unexplored branch using PvE energy.
func (h *Stage1) HandleQuestSweep(w http.ResponseWriter, r *http.Request) {
	start := time.Now()
	qid := lastPathSegment(r.URL.Path)
	var body struct {
		SetID  string   `json:"setId"`
		Team   []string `json:"team"`
		TeamPI int      `json:"teamPI"`
	}
	if r.Body != nil {
		_ = json.NewDecoder(r.Body).Decode(&body)
	}
	res := h.GD.ExecuteSweep(h.Store, qid, body.SetID, body.Team, body.TeamPI, time.Now())
	w.Header().Set("Content-Type", "application/json")
	if errVal, _ := res["error"]; errVal != nil {
		w.WriteHeader(http.StatusOK)
		_ = json.NewEncoder(w).Encode(res)
		return
	}
	var asyncItems []any
	if rawList, ok := res["async"].([]map[string]any); ok {
		asyncItems = make([]any, 0, len(rawList))
		for _, item := range rawList {
			asyncItems = append(asyncItems, item)
		}
	}
	h.writeEnvelopeAsync(w, r, start, res["result"], asyncItems)
}

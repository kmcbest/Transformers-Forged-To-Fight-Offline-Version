package handlers

import (
	"encoding/json"
	"io"
	"log"
	"net/http"
	"strconv"
	"strings"
	"time"

	"tftf-server/internal/gamedata"
	"tftf-server/internal/store"
)

func (h *Stage1) writeEnvelope(w http.ResponseWriter, r *http.Request, start time.Time, result any) {
	raw, err := json.Marshal(map[string]any{
		"error":  nil,
		"result": result,
	})
	if err != nil {
		log.Printf("[TFTF-GO][err] marshal %s: %v", r.URL.Path, err)
		http.Error(w, `{"error":"marshal_error","result":null}`, http.StatusInternalServerError)
		return
	}
	w.Header().Set("Content-Type", "application/json")
	w.Header().Set("Content-Length", strconv.Itoa(len(raw)))
	w.WriteHeader(http.StatusOK)
	_, _ = w.Write(raw)
	log.Printf("[TFTF-GO][go] %s %s -> 200 (%dB, %dms)", r.Method, r.URL.Path, len(raw), time.Since(start).Milliseconds())
}

// HandleQuestList serves /quests/quest-list with live Progression Edition daily mission sets.
func (h *Stage1) HandleQuestList(w http.ResponseWriter, r *http.Request) {
	raw := h.GD.BuildQuestListBytes(h.Store, time.Now())
	if len(raw) == 0 {
		if h.Fallback != nil {
			h.Fallback.ServeHTTP(w, r)
			return
		}
		http.Error(w, `{"error":"quest_list_missing","result":null}`, http.StatusNotFound)
		return
	}
	start := time.Now()
	w.Header().Set("Content-Type", "application/json")
	w.Header().Set("Content-Length", strconv.Itoa(len(raw)))
	w.WriteHeader(http.StatusOK)
	_, _ = w.Write(raw)
	log.Printf("[TFTF-GO][go] %s %s -> 200 (cached, %dB, %dms)", r.Method, r.URL.Path, len(raw), time.Since(start).Milliseconds())
}

// HandleQuestProgression serves /quests/quest-progression directly from .fakeserver-state in <1ms.
func (h *Stage1) HandleQuestProgression(w http.ResponseWriter, r *http.Request) {
	start := time.Now()
	res := h.GD.BuildQuestProgression(h.Store)
	h.writeEnvelope(w, r, start, res)
}

// HandleQuestActive serves /quests/quest-active, restoring in-progress PvE quest resume in <2ms.
func (h *Stage1) HandleQuestActive(w http.ResponseWriter, r *http.Request) {
	start := time.Now()
	res, handled := h.GD.BuildActivePvEQuestReply(h.Store)
	if !handled {
		if h.Fallback != nil {
			h.Fallback.ServeHTTP(w, r)
			return
		}
		res = map[string]any{}
	}
	h.writeEnvelope(w, r, start, res)
}

// HandleQuestDetail serves /quests/quest-detail/<qid> for raid NPCs and compiled stories in <1ms; others proxy to Legible.
func (h *Stage1) HandleQuestDetail(w http.ResponseWriter, r *http.Request) {
	qid := lastPathSegment(r.URL.Path)
	if strings.HasPrefix(qid, "raid-npc-") {
		start := time.Now()
		h.writeEnvelope(w, r, start, h.GD.RaidDetailResult(qid))
		return
	}
	if gamedata.IsDailyQuestID(qid) && !h.GD.IsMuseum {
		start := time.Now()
		now := time.Now()
		if summary, ok := h.GD.DailySummaryFor(h.Store, qid, now); ok {
			dailyProg := h.GD.BuildDailyQuestProgression(h.Store, now)
			qProg, _ := dailyProg[qid].(map[string]any)
			if qProg == nil {
				qProg = map[string]any{}
			}
			h.writeEnvelope(w, r, start, map[string]any{
				"category":    "Daily",
				"data":        summary,
				"progression": qProg,
				"sweep":       h.GD.BuildSweepInfo(h.Store, qid, "", now),
			})
			return
		}
	}
	if !h.GD.IsImportedStory(qid) {
		if h.Fallback != nil {
			h.Fallback.ServeHTTP(w, r)
			return
		}
		h.HandleCannedFallback(w, r)
		return
	}
	start := time.Now()
	setID := "custom_story_act1"
	if r.Body != nil {
		if raw, err := io.ReadAll(io.LimitReader(r.Body, 16*1024)); err == nil && len(raw) > 0 {
			var req map[string]any
			if json.Unmarshal(raw, &req) == nil {
				if s, ok := req["setId"].(string); ok && s != "" {
					setID = s
				}
			}
		}
	}
	cat := "Story"
	if setID == "special_karmasix" {
		cat = "Event"
	}
	storyProg := h.GD.BuildQuestProgression(h.Store)
	var qProg map[string]any
	if catMap, ok := storyProg[cat].(map[string]any); ok {
		if m, ok := catMap[qid].(map[string]any); ok {
			qProg = m
		}
	}
	res := map[string]any{
		"category": cat,
		"data":     h.GD.BuildImportedStorySummary(qid, setID),
		"sweep":    h.GD.BuildSweepInfo(h.Store, qid, setID, time.Now()),
	}
	if qProg != nil {
		res["progression"] = qProg
	}
	if qid == "1.1.5" {
		res["updates"] = map[string]any{
			"activeTeams": []any{
				h.GD.BuildActiveTeamMap("1.1.5-0", []string{"rodimusprime_gs_mp09"}, h.Store),
			},
		}
	}
	h.writeEnvelope(w, r, start, res)
}

// HandleQuestMap serves /quests/quest-map/<qid> for compiled stories and daily missions.
func (h *Stage1) HandleQuestMap(w http.ResponseWriter, r *http.Request) {
	qid := lastPathSegment(r.URL.Path)
	if gamedata.IsDailyQuestID(qid) && !h.GD.IsMuseum {
		h.GD.EnsureDailyQuests(h.Store, time.Now())
	}
	if !h.GD.IsImportedStory(qid) {
		if h.Fallback != nil {
			h.Fallback.ServeHTTP(w, r)
			return
		}
		h.HandleCannedFallback(w, r)
		return
	}
	start := time.Now()
	// Mirror fakeserver.lbl:2470 activate_quest(qid)
	st := h.Store.LoadState()
	if st.ActiveQID != qid {
		st.ActiveQID = qid
		_ = h.Store.SaveState(st)
	}
	if h.GD.IsMuseum && qid == "1.1.1" {
		if saved := h.Store.LoadMuseumArrivalEnemies(); len(saved) == 6 {
			h.GD.ApplyMuseumArrivalEnemies(saved)
		}
	}
	qmap := h.GD.BuildImportedStoryMap(qid, h.Store.LoadQuestEnemyHPs())
	res := map[string]any{
		qid: map[string]any{
			"map": qmap,
		},
	}
	h.writeEnvelope(w, r, start, res)
}

// HandleQuestQuit serves /quests/quest-quit/<qid> for raids and PvE story quests in <1ms; AvE proxies to Legible.
func (h *Stage1) HandleQuestQuit(w http.ResponseWriter, r *http.Request) {
	if h.tryHandleRaidQuit(w, r) {
		return
	}
	rawQID := lastPathSegment(r.URL.Path)
	qid := strings.TrimSuffix(rawQID, "-0")
	if strings.HasPrefix(qid, "raid") || strings.HasPrefix(qid, "ave") || !h.GD.IsImportedStory(qid) {
		if h.Fallback != nil {
			h.Fallback.ServeHTTP(w, r)
			return
		}
		h.HandleCannedFallback(w, r)
		return
	}
	start := time.Now()
	st := h.Store.LoadState()
	filtered := make([]store.Position, 0, len(st.Positions))
	for _, pos := range st.Positions {
		if pos.QID != qid {
			filtered = append(filtered, pos)
		}
	}
	st.Positions = filtered
	if st.ActiveQID == qid {
		st.ActiveQID = ""
	}
	if h.GD.IsMuseum && qid == "1.1.1" {
		_ = h.Store.SaveMuseumArrivalEnemies(nil)
	}
	if !h.GD.IsMuseum {
		h.Store.ResetQuestHP()
	}
	clearActiveQuestHero(qid)
	_ = h.Store.SaveState(st)
	h.writeEnvelopeAsync(w, r, start, map[string]any{}, []any{
		map[string]any{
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
		},
	})
}

func lastPathSegment(p string) string {
	p = strings.TrimRight(p, "/")
	idx := strings.LastIndex(p, "/")
	if idx < 0 {
		return p
	}
	return p[idx+1:]
}

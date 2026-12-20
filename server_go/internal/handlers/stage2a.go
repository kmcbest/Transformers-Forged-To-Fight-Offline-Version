package handlers

import (
	"encoding/json"
	"io"
	"net/http"
	"strconv"
	"time"

	"tftf-server/internal/gamedata"
)

func readJSONBody(r *http.Request) map[string]any {
	out := map[string]any{}
	if r.Body == nil {
		return out
	}
	raw, err := io.ReadAll(io.LimitReader(r.Body, 256*1024))
	if err != nil || len(raw) == 0 {
		return out
	}
	_ = json.Unmarshal(raw, &out)
	return out
}

func jsonString(m map[string]any, key, fallback string) string {
	if v, ok := m[key].(string); ok {
		return v
	}
	return fallback
}

func jsonInt(m map[string]any, key string, fallback int) int {
	switch v := m[key].(type) {
	case float64:
		return int(v)
	case int:
		return v
	case string:
		if n, err := strconv.Atoi(v); err == nil {
			return n
		}
	}
	return fallback
}

func jsonStringList(m map[string]any, key string) []string {
	raw, ok := m[key].([]any)
	if !ok {
		return nil
	}
	out := make([]string, 0, len(raw))
	for _, it := range raw {
		if s, ok := it.(string); ok {
			out = append(out, s)
		}
	}
	return out
}

func (h *Stage1) writeRawEnvelope(w http.ResponseWriter, r *http.Request, start time.Time, env map[string]any) {
	raw, err := json.Marshal(env)
	if err != nil {
		http.Error(w, `{"error":"marshal_error","result":null}`, http.StatusInternalServerError)
		return
	}
	w.Header().Set("Content-Type", "application/json")
	w.Header().Set("Content-Length", strconv.Itoa(len(raw)))
	w.WriteHeader(http.StatusOK)
	_, _ = w.Write(raw)
}

// HandleGetHeroXPCurve serves /bcg/getHeroXPCurve in <1ms.
func (h *Stage1) HandleGetHeroXPCurve(w http.ResponseWriter, r *http.Request) {
	start := time.Now()
	req := readJSONBody(r)
	bid := r.URL.Query().Get("bid")
	if bid == "" {
		bid = jsonString(req, "bid", "")
	}
	rank := 0
	if qRank := r.URL.Query().Get("rank"); qRank != "" {
		rank, _ = strconv.Atoi(qRank)
	}
	if rank <= 0 {
		rank = jsonInt(req, "rank", 0)
	}
	if rank <= 0 {
		allProg := h.Store.LoadAllHeroProgress()
		if p, ok := allProg[bid]; ok && p.Rank > 0 {
			rank = p.Rank
		} else {
			rank = 1
		}
	}
	h.writeEnvelope(w, r, start, h.GD.XPCurve(bid, rank))
}

// HandleUpgradeHero serves /bcg/upgrade-hero in <2ms.
func (h *Stage1) HandleUpgradeHero(w http.ResponseWriter, r *http.Request) {
	start := time.Now()
	req := readJSONBody(r)
	bid := jsonString(req, "hero", "")
	evos := jsonStringList(req, "evos")
	env, ok := h.GD.UpgradeHero(h.Store, bid, evos)
	if !ok {
		h.writeRawEnvelope(w, r, start, map[string]any{"error": "invalid", "result": nil})
		return
	}
	h.writeRawEnvelope(w, r, start, env)
}

// HandleEvolveHero serves /bcg/evolve-hero in <2ms.
func (h *Stage1) HandleEvolveHero(w http.ResponseWriter, r *http.Request) {
	start := time.Now()
	req := readJSONBody(r)
	bid := jsonString(req, "hero", "")
	env, ok := h.GD.EvolveHero(h.Store, bid)
	if !ok {
		h.writeRawEnvelope(w, r, start, map[string]any{"error": "invalid", "result": nil})
		return
	}
	h.writeRawEnvelope(w, r, start, env)
}

// HandleSellHero serves /bcg/sell-hero in <2ms.
func (h *Stage1) HandleSellHero(w http.ResponseWriter, r *http.Request) {
	start := time.Now()
	req := readJSONBody(r)
	target := jsonString(req, "target", jsonString(req, "bid", ""))
	targetStar := jsonInt(req, "targetStar", 5)
	defaultFodderStar := targetStar - 1
	if defaultFodderStar < 1 {
		defaultFodderStar = 1
	}
	res := h.GD.SellHero(h.Store, gamedata.SellHeroRequest{
		Target:      target,
		Fodder:      jsonString(req, "fodder", ""),
		TargetStar:  targetStar,
		FodderStar:  jsonInt(req, "fodderStar", defaultFodderStar),
		FodderRank:  jsonInt(req, "fodderRank", 1),
		FodderLevel: jsonInt(req, "fodderLevel", 1),
		FodderSig:   jsonInt(req, "fodderSig", 0),
		FodderFlvl:  jsonInt(req, "fodderFlvl", 0),
		FodderRem:   jsonInt(req, "fodderRemain", 0),
	})
	h.writeEnvelope(w, r, start, res)
}

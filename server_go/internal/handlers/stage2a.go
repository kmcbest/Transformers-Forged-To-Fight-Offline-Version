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

// HandleSellHero serves /bcg/sell-hero (forging multiple fodder bots into target or selling bots).
func (h *Stage1) HandleSellHero(w http.ResponseWriter, r *http.Request) {
	start := time.Now()
	req := readJSONBody(r)
	target := jsonString(req, "target", jsonString(req, "bid", ""))
	bids := jsonStringList(req, "bids")
	if len(bids) == 0 {
		if single := jsonString(req, "fodder", ""); single != "" {
			bids = []string{single}
		}
	}

	allProg := h.Store.LoadAllHeroProgress()
	targetEntry := h.GD.LookupRoster(target)
	targetStar := jsonInt(req, "targetStar", targetEntry.Star)
	if targetStar <= 0 {
		targetStar = 3
	}

	var lastRes map[string]any
	totalGained := 0
	totalShards := 0
	totalRefundGold := 0
	refundOreCounts := map[string]int{}
	shardByTok := map[string]int{}
	consumedBids := make([]string, 0, len(bids))
	deletedHeroes := make([]any, 0, len(bids))

	for _, fodderBid := range bids {
		if fodderBid == "" || fodderBid == target {
			continue
		}
		fEntry := h.GD.LookupRoster(fodderBid)
		fProg := allProg[fodderBid]
		fRank := fProg.Rank
		if fRank <= 0 {
			fRank = 1
		}
		fLevel := fProg.Level
		if fLevel <= 0 {
			fLevel = 1
		}
		fForge := h.Store.ReadForgeState(fodderBid)
		fStar := fEntry.Star
		if fStar <= 0 {
			fStar = 1
		}
		if target != "" {
			res := h.GD.SellHero(h.Store, gamedata.SellHeroRequest{
				Target:      target,
				Fodder:      fodderBid,
				TargetStar:  targetStar,
				FodderStar:  fStar,
				FodderRank:  fRank,
				FodderLevel: fLevel,
				FodderSig:   fProg.SigLvl,
				FodderFlvl:  fForge.Flvl,
				FodderRem:   fForge.Fxp,
			})
			lastRes = res
			if g, ok := res["gainedExp"].(int); ok {
				totalGained += g
			}
			if sh, ok := res["shards"].(int); ok && sh > 0 {
				isShark := res["shardType"] == "sharkticon"
				tok := gamedata.ForgeShardToken(fStar, isShark)
				if tok != "" {
					totalShards += sh
					shardByTok[tok] += sh
				}
			}
		}
		rg, rores := h.GD.ForgeRefund(fodderBid, fStar, fRank, fLevel, fProg.XP)
		totalRefundGold += rg
		for _, oid := range rores {
			refundOreCounts[oid]++
		}
		consumedBids = append(consumedBids, fodderBid)
		deletedHeroes = append(deletedHeroes, map[string]any{"bid": fodderBid})
	}

	if len(consumedBids) > 0 && !h.GD.IsMuseum {
		h.Store.RemoveOwnedBots(h.GD.OwnedBots(h.Store), consumedBids)
		_ = h.Store.DeleteHeroProgress(consumedBids)
		_ = h.Store.DeleteForgeState(consumedBids)
	}

	redeemers := make([]any, 0, len(shardByTok)+len(refundOreCounts)+1)
	asyncExtras := []any{}
	if !h.GD.IsMuseum {
		if totalRefundGold > 0 {
			newGold := h.Store.AddPlayerGold(false, totalRefundGold)
			redeemers = append(redeemers, map[string]any{"t": "res", "n": "sc", "q": totalRefundGold})
			asyncExtras = append(asyncExtras, map[string]any{
				"component": "ResourcesManager",
				"channel":   "",
				"message":   "update",
				"payload":   []any{map[string]any{"resource": "sc", "balance": newGold, "max": 999999999}},
			})
		}
		if len(refundOreCounts) > 0 {
			evos, wins := h.GD.CurrentEvoCounts(h.Store)
			evoUpdates := map[string]any{}
			for oid, q := range refundOreCounts {
				evos[oid] += q
				evoUpdates[oid] = evos[oid]
				redeemers = append(redeemers, map[string]any{"t": "ebp", "n": oid, "q": q})
			}
			_ = h.Store.SaveEvoCounts(h.GD.EvoItemIDs, evos, wins)
			asyncExtras = append(asyncExtras, map[string]any{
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
		if len(shardByTok) > 0 {
			fragUpdates := []any{}
			for tok, q := range shardByTok {
				after := h.GD.AddFragmentCount(h.Store, tok, q)
				redeemers = append(redeemers, map[string]any{"t": "gf", "n": tok, "q": q})
				fragUpdates = append(fragUpdates, map[string]any{"token": tok, "count": after})
			}
			asyncExtras = append(asyncExtras, map[string]any{
				"component": "GachaManager",
				"channel":   "",
				"message":   "fragment",
				"payload":   map[string]any{"changes": fragUpdates},
			})
		}
	}

	updatedHeroes := []any{}
	if target != "" {
		uh := h.GD.BuildHeroEntryWithForge(h.Store, target, allProg)
		h.GD.AttachUIProfile(uh)
		updatedHeroes = append(updatedHeroes, uh)
	}

	updatePayload := map[string]any{
		"result": map[string]any{
			"updates": map[string]any{
				"heroes": updatedHeroes,
			},
			"deletes": map[string]any{
				"heroes": deletedHeroes,
			},
		},
	}
	asyncMsgs := []any{
		map[string]any{
			"component": "BCGManager",
			"channel":   "",
			"message":   "heroes-updated",
			"payload":   updatePayload,
		},
	}
	asyncMsgs = append(asyncMsgs, asyncExtras...)

	result := map[string]any{
		"redeemers":      redeemers,
		"gained":         totalGained,
		"shards":         totalShards,
		"shardBreakdown": shardByTok,
		"refundGold":     totalRefundGold,
		"refundOres":     refundOreCounts,
		"updates": map[string]any{
			"heroes": updatedHeroes,
		},
		"deletes": map[string]any{
			"heroes": deletedHeroes,
		},
	}
	if lastRes != nil {
		for k, v := range lastRes {
			if _, exists := result[k]; !exists {
				result[k] = v
			}
		}
	}
	h.writeEnvelopeAsync(w, r, start, result, asyncMsgs)
}

package gamedata

import (
	"encoding/json"
	"math"
	"os"
	"path/filepath"
	"sort"
	"strings"

	"tftf-server/internal/store"
)

const (
	BaseID   = "user_base_1"
	LocalUID = "1000000000001"
)

type BaseSocket struct {
	EntityType string `json:"entityType"`
	X          int    `json:"x"`
	Y          int    `json:"y"`
}

type BaseRelicInfo struct {
	ModelID string `json:"modelId"`
	Name    string `json:"name"`
	Img     string `json:"img"`
}

// 10x accelerated base gold generation table (docs/GROWTH_ECONOMY_DESIGN.md §三).
// Original cycles: 30m, 4h, 6h, 8h, 8h -> 10x faster: 3m, 24m, 36m, 48m, 48m.
var baseGoldCycleSec = [6]int{0, 180, 1440, 2160, 2880, 2880}

var baseGoldPerCycle = map[int][]int{
	1: {0, 35, 45},
	2: {0, 300, 350, 430},
	3: {0, 525, 586, 656, 744},
	4: {0, 900, 1013, 1163, 1313, 1500},
	5: {0, 1815, 2043, 2640, 3851, 6418, 11859},
}

// BaseGoldState represents the computed live state of the base gold generator.
type BaseGoldState struct {
	Balance            int
	Max                int
	GrowthInterval     int
	NextGrowthAmount   int
	NextGrowthTime     int64
	NextFullGrowthTime int64
	Now                int64
	RatePerSec         float64
}

func (e *Engine) loadBaseData() {
	respDir := filepath.Join(e.WorkDir, "Server", "responses")
	dataDir := filepath.Join(e.WorkDir, "Server", "data")

	if raw, err := os.ReadFile(filepath.Join(respDir, "_base_active.json")); err == nil {
		e.BaseActiveDefault = raw
	}
	if raw, err := os.ReadFile(filepath.Join(dataDir, "base_active_template.json")); err == nil {
		e.BaseActiveTemplate = string(raw)
	}
	e.BaseDefaultPlacements = map[string]any{}
	_ = readJSONFile(filepath.Join(dataDir, "base_placements.json"), &e.BaseDefaultPlacements)

	e.BaseSockets = map[string]BaseSocket{}
	_ = readJSONFile(filepath.Join(dataDir, "base_sockets.json"), &e.BaseSockets)

	e.BaseRelics = map[string]BaseRelicInfo{}
	_ = readJSONFile(filepath.Join(dataDir, "base_relics.json"), &e.BaseRelics)
}

func cloneAnyMap(src map[string]any) map[string]any {
	if src == nil {
		return map[string]any{}
	}
	raw, err := json.Marshal(src)
	if err != nil {
		return map[string]any{}
	}
	var dst map[string]any
	if json.Unmarshal(raw, &dst) != nil || dst == nil {
		return map[string]any{}
	}
	return dst
}

// BasePlacements loads persisted placements from .fakeserver-raid-base.json or default base_placements.json.
func (e *Engine) BasePlacements(st *store.Store) (map[string]any, bool) {
	stored := st.ReadRaidSub("base")
	if p, ok := stored["placements"].(map[string]any); ok {
		return cloneAnyMap(p), true
	}
	return cloneAnyMap(e.BaseDefaultPlacements), false
}

// BaseActiveBytes returns the raw compact JSON envelope for /base/active, matching raid_network.base_text().
func (e *Engine) BaseActiveBytes(st *store.Store) []byte {
	placements, hasSaved := e.BasePlacements(st)
	if !hasSaved && len(e.BaseActiveDefault) > 0 {
		return e.BaseActiveDefault
	}
	if e.BaseActiveTemplate == "" {
		return e.BaseActiveDefault
	}
	pBytes, err := json.Marshal(placements)
	if err != nil {
		return e.BaseActiveDefault
	}
	out := strings.ReplaceAll(e.BaseActiveTemplate, `"__TFTF_RAID_PLACEMENTS__"`, string(pBytes))
	return []byte(out)
}

func (e *Engine) relicEntry(key string, x, y int) map[string]any {
	info, ok := e.BaseRelics[key]
	model := "rlc1"
	name := key
	img := ""
	if ok {
		if info.ModelID != "" {
			model = info.ModelID
		}
		if info.Name != "" {
			name = info.Name
		}
		img = info.Img
	}
	return map[string]any{
		"entityType":       "building",
		"parentEntityType": "building",
		"id":               key,
		"key":              key,
		"modelId":          model,
		"name":             name,
		"img":              img,
		"rank":             5,
		"level":            50,
		"position":         map[string]any{"x": x, "y": y},
	}
}

func (e *Engine) placedEntity(sockKind, key string, x, y int) map[string]any {
	pos := map[string]any{"x": x, "y": y}
	switch sockKind {
	case "tower":
		return map[string]any{
			"entityType":       "tower",
			"parentEntityType": "bcg",
			"key":              key,
			"character":        key,
			"rank":             4,
			"level":            50,
			"position":         pos,
		}
	case "relic":
		return e.relicEntry(key, x, y)
	default:
		return map[string]any{
			"entityType":       "boss",
			"parentEntityType": "bcg",
			"key":              key,
			"character":        key,
			"rank":             5,
			"level":            50,
			"sig_lvl":          100,
			"position":         pos,
		}
	}
}

func (e *Engine) hasOwnedBot(st *store.Store, bid string) bool {
	for _, b := range e.OwnedBots(st) {
		if b == bid {
			return true
		}
	}
	return false
}

// BasePlace validates and places a boss, tower, or relic onto a socket (mirrors raid_base_place).
func (e *Engine) BasePlace(st *store.Store, before map[string]any, kind, key, baseID string, x, y int, socket string) (map[string]any, bool) {
	target, exists := e.BaseSockets[socket]
	if !exists {
		return before, false
	}
	sockKind := target.EntityType
	typeOK := (kind == "boss" && sockKind == "boss" && e.hasOwnedBot(st, key)) ||
		(kind == "tower" && sockKind == "tower" && key != "") ||
		((kind == "relic" || kind == "building") && sockKind == "relic" && key != "")
	if !typeOK || baseID != BaseID || x != target.X || y != target.Y {
		return before, false
	}
	next := map[string]any{}
	for id, raw := range before {
		if id == socket {
			continue
		}
		if ent, ok := raw.(map[string]any); ok {
			if ek, _ := ent["key"].(string); ek == key {
				continue
			}
		}
		next[id] = raw
	}
	next[socket] = e.placedEntity(sockKind, key, target.X, target.Y)
	return next, true
}

// BaseRemove validates and removes an entity from a socket (mirrors raid_base_remove).
func (e *Engine) BaseRemove(before map[string]any, baseID, socket, key string) (map[string]any, bool) {
	if baseID != BaseID {
		return before, false
	}
	raw, exists := before[socket]
	if !exists {
		return before, false
	}
	ent, ok := raw.(map[string]any)
	if !ok {
		return before, false
	}
	if ek, _ := ent["key"].(string); ek != key {
		return before, false
	}
	next := cloneAnyMap(before)
	delete(next, socket)
	return next, true
}

// BaseSwap validates and swaps two compatible sockets (mirrors raid_base_swap).
func (e *Engine) BaseSwap(before map[string]any, baseID, first, second string) (map[string]any, bool) {
	if baseID != BaseID {
		return before, false
	}
	a, okA := e.BaseSockets[first]
	b, okB := e.BaseSockets[second]
	if !okA || !okB || a.EntityType != b.EntityType {
		return before, false
	}
	t := a.EntityType
	if t != "boss" && t != "tower" && t != "relic" {
		return before, false
	}
	if first == second {
		return before, true
	}
	next := cloneAnyMap(before)
	entA, hasA := next[first]
	entB, hasB := next[second]
	delete(next, first)
	delete(next, second)
	if hasA {
		m := cloneAnyMap(entA.(map[string]any))
		m["position"] = map[string]any{"x": b.X, "y": b.Y}
		next[second] = m
	}
	if hasB {
		m := cloneAnyMap(entB.(map[string]any))
		m["position"] = map[string]any{"x": a.X, "y": a.Y}
		next[first] = m
	}
	return next, true
}

// BaseDefenders extracts at most 8 distinct known boss blueprints from placements (mirrors raid_network.defenders).
func (e *Engine) BaseDefenders(placements map[string]any) []map[string]any {
	keys := make([]string, 0, len(placements))
	for k := range placements {
		keys = append(keys, k)
	}
	sort.Strings(keys)

	out := make([]map[string]any, 0, 8)
	seen := map[string]bool{}
	for _, id := range keys {
		if len(out) >= 8 {
			break
		}
		ent, ok := placements[id].(map[string]any)
		if !ok {
			continue
		}
		if et, _ := ent["entityType"].(string); et != "boss" {
			continue
		}
		key, _ := ent["key"].(string)
		if key == "" || seen[key] || !e.RosterHasBID(key) {
			continue
		}
		lvl := jsonInt(ent["level"], 1)
		seen[key] = true
		out = append(out, map[string]any{"key": key, "level": lvl})
	}
	return out
}

// BasePower computes total base power from defender ratings (mirrors raid_network.base_power).
func (e *Engine) BasePower(defenders []map[string]any) int {
	power := 0
	for _, d := range defenders {
		key, _ := d["key"].(string)
		lvl := jsonInt(d["level"], 1)
		power += e.BotRating(key, lvl)
	}
	return power
}

func goldForBoss(star, rank int) (gold int, cycleSec int) {
	if star < 1 {
		star = 1
	}
	if star > 5 {
		star = 5
	}
	cycleSec = baseGoldCycleSec[star]
	row := baseGoldPerCycle[star]
	if rank < 1 {
		rank = 1
	}
	if rank >= len(row) {
		rank = len(row) - 1
	}
	return row[rank], cycleSec
}

// ComputeBaseGold calculates live 10x-accelerated base gold accumulation for all placed boss defenders.
func (e *Engine) ComputeBaseGold(st *store.Store, placements map[string]any, now int64) BaseGoldState {
	stored := st.ReadRaidSub("base")
	lastClaim := int64(jsonInt(stored["goldLastClaim"], 0))
	accrued := jsonInt(stored["goldAccrued"], 0)
	if lastClaim <= 0 {
		// First visit: initialize clock 1 hour ago so the generator starts full (amount == max)
		// and can be tapped to claim immediately; afterwards it refills over the 10x cycle.
		lastClaim = now - 3600
	}

	progress := st.LoadAllHeroProgress()
	totalMax := 0
	totalRate := 0.0
	for _, raw := range placements {
		ent, ok := raw.(map[string]any)
		if !ok {
			continue
		}
		if et, _ := ent["entityType"].(string); et != "boss" {
			continue
		}
		key, _ := ent["key"].(string)
		if key == "" {
			continue
		}
		star := BIDStar(key)
		rank := jsonInt(ent["rank"], 1)
		if !e.IsMuseum {
			if hp, ok := progress[key]; ok && hp.Rank > 0 {
				rank = hp.Rank
			} else {
				rank = 1
			}
		}
		g, cyc := goldForBoss(star, rank)
		totalMax += g
		if cyc > 0 {
			totalRate += float64(g) / float64(cyc)
		}
	}

	if totalMax == 0 {
		return BaseGoldState{Now: now}
	}

	elapsed := now - lastClaim
	if elapsed < 0 {
		elapsed = 0
	}
	generated := accrued + int(math.Floor(float64(elapsed)*totalRate))
	if generated > totalMax {
		generated = totalMax
	}
	if generated < 0 {
		generated = 0
	}

	// Choose a clean tick interval (10s) so the client ResourcesManager ticks smoothly.
	interval := 10
	nextAmt := int(math.Max(1, math.Round(totalRate*float64(interval))))
	if nextAmt > totalMax {
		nextAmt = totalMax
	}
	remaining := totalMax - generated
	var nextGrowthTime, nextFullTime int64
	if remaining > 0 && totalRate > 0 {
		nextGrowthTime = now + int64(interval)
		secToFull := int64(math.Ceil(float64(remaining) / totalRate))
		nextFullTime = now + secToFull
	} else {
		nextGrowthTime = now
		nextFullTime = now
	}

	return BaseGoldState{
		Balance:            generated,
		Max:                totalMax,
		GrowthInterval:     interval,
		NextGrowthAmount:   nextAmt,
		NextGrowthTime:     nextGrowthTime,
		NextFullGrowthTime: nextFullTime,
		Now:                now,
		RatePerSec:         totalRate,
	}
}

// BaseGoldResourceUpdate builds the ResourcesManager update payload for the "gold" generator resource.
func BaseGoldResourceUpdate(gs BaseGoldState) map[string]any {
	return map[string]any{
		"resource":           "gold",
		"balance":            gs.Balance,
		"max":                gs.Max,
		"ts":                 gs.Now,
		"nextGrowthAmount":   gs.NextGrowthAmount,
		"nextGrowthTime":     gs.NextGrowthTime,
		"nextFullGrowthTime": gs.NextFullGrowthTime,
		"growthInterval":     gs.GrowthInterval,
		"version":            gs.Now,
	}
}

// SaveBasePlacements persists placements while preserving any accrued gold snapshot.
func (e *Engine) SaveBasePlacements(st *store.Store, placements map[string]any, now int64, preserveGold bool) error {
	stored := st.ReadRaidSub("base")
	if preserveGold {
		prev, _ := e.BasePlacements(st)
		gs := e.ComputeBaseGold(st, prev, now)
		stored["goldAccrued"] = gs.Balance
		stored["goldLastClaim"] = now
	}
	stored["placements"] = placements
	return st.WriteRaidSub("base", stored)
}

// ClaimBaseGold collects accrued base gold into player sc and resets the generator clock.
func (e *Engine) ClaimBaseGold(st *store.Store, now int64) (claimed int, newSC int, gsAfter BaseGoldState) {
	placements, _ := e.BasePlacements(st)
	gs := e.ComputeBaseGold(st, placements, now)
	claimed = gs.Balance
	newSC = st.PlayerGold(e.IsMuseum)
	if claimed > 0 {
		newSC = st.AddPlayerGold(e.IsMuseum, claimed)
	}
	stored := st.ReadRaidSub("base")
	stored["goldAccrued"] = 0
	stored["goldLastClaim"] = now
	_ = st.WriteRaidSub("base", stored)
	gsAfter = e.ComputeBaseGold(st, placements, now)
	return claimed, newSC, gsAfter
}

func jsonInt(v any, fallback int) int {
	switch n := v.(type) {
	case int:
		return n
	case int64:
		return int(n)
	case float64:
		return int(n)
	default:
		return fallback
	}
}

func jsonFloat(v any, fallback float64) float64 {
	switch n := v.(type) {
	case float64:
		return n
	case int:
		return float64(n)
	case int64:
		return float64(n)
	default:
		return fallback
	}
}

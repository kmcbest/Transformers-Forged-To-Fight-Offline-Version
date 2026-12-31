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

// BaseGoldSlotKeys lists the 7 independent per-defender gold generator resource keys on the user base.
var BaseGoldSlotKeys = []string{
	"gold_22_33",
	"gold_22_39",
	"gold_25_30",
	"gold_25_36",
	"gold_25_42",
	"gold_28_33",
	"gold_28_39",
}

func baseSocketForGoldKey(goldKey string) string {
	if !strings.HasPrefix(goldKey, "gold_") {
		return ""
	}
	return "sock_boss_" + strings.TrimPrefix(goldKey, "gold_")
}

func baseGoldKeyForSocket(sockID string) string {
	if !strings.HasPrefix(sockID, "sock_boss_") {
		return ""
	}
	return "gold_" + strings.TrimPrefix(sockID, "sock_boss_")
}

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
// Each slot keeps generating at this exact rate past one cycle, capped at 7 days (1 week).
const baseGoldCapSec = 7 * 24 * 3600 // 604800s (divisible by 180, 1440, 2160, 2880)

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
	CycleMax           int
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

// BaseDefenderBIDs returns the set of hero BIDs currently stationed on the user's base.
func (e *Engine) BaseDefenderBIDs(st *store.Store) map[string]bool {
	placements, _ := e.BasePlacements(st)
	out := make(map[string]bool, 7)
	for _, raw := range placements {
		ent, ok := raw.(map[string]any)
		if !ok {
			continue
		}
		if et, _ := ent["entityType"].(string); et != "boss" {
			continue
		}
		if key, _ := ent["key"].(string); key != "" {
			out[key] = true
		}
	}
	return out
}

// BaseDefenderActiveTeam builds the "user-base" activeTeams entry so client exclusivity locks
// base defenders from Raid (pvp) and Away Missions (away) while leaving Story/Event/Daily (pve) free.
func (e *Engine) BaseDefenderActiveTeam(st *store.Store) map[string]any {
	if e.IsMuseum || st == nil {
		return nil
	}
	defs := e.BaseDefenderBIDs(st)
	if len(defs) == 0 {
		return nil
	}
	allProg := st.LoadAllHeroProgress()
	hMap := make(map[string]any, len(defs))
	for bid := range defs {
		hMap[bid] = e.BuildHeroEntryWithForge(st, bid, allProg)
	}
	return map[string]any{
		"aid":    BaseID,
		"type":   "user-base",
		"modes":  []string{"Base"},
		"heroes": hMap,
		"expire": 0,
	}
}

func (e *Engine) isHeroOnActiveAway(st *store.Store, bid string) bool {
	if e.IsMuseum || st == nil || bid == "" {
		return false
	}
	cur := st.LoadAwayState()
	for _, m := range cur.Missions {
		if m.Status != "ACTIVE" {
			continue
		}
		for _, h := range m.HeroIDs {
			if h == bid {
				return true
			}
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
	if kind == "boss" && e.isHeroOnActiveAway(st, key) {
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

func readGoldSlotTimers(stored map[string]any, legacyLast int64) map[string]struct {
	LastClaim int64
	Accrued   int
} {
	out := make(map[string]struct {
		LastClaim int64
		Accrued   int
	}, len(BaseGoldSlotKeys))
	if rawSlots, ok := stored["goldSlots"].(map[string]any); ok {
		for k, rv := range rawSlots {
			if m, ok := rv.(map[string]any); ok {
				out[k] = struct {
					LastClaim int64
					Accrued   int
				}{
					LastClaim: int64(jsonInt(m["lastClaim"], 0)),
					Accrued:   jsonInt(m["accrued"], 0),
				}
			}
		}
	}
	// Migrate legacy shared goldLastClaim to slots that don't have an individual clock yet.
	for _, k := range BaseGoldSlotKeys {
		if _, exists := out[k]; !exists {
			out[k] = struct {
				LastClaim int64
				Accrued   int
			}{LastClaim: legacyLast, Accrued: 0}
		}
	}
	return out
}

func writeGoldSlotTimers(stored map[string]any, slots map[string]struct {
	LastClaim int64
	Accrued   int
}) {
	m := make(map[string]any, len(slots))
	for k, v := range slots {
		m[k] = map[string]any{
			"lastClaim": v.LastClaim,
			"accrued":   v.Accrued,
		}
	}
	stored["goldSlots"] = m
}

func (e *Engine) computeSingleSlotGold(ent map[string]any, progress map[string]store.HeroProgress, lastClaim int64, accrued int, now int64) BaseGoldState {
	if ent == nil {
		return BaseGoldState{Now: now}
	}
	if et, _ := ent["entityType"].(string); et != "boss" {
		return BaseGoldState{Now: now}
	}
	key, _ := ent["key"].(string)
	if key == "" {
		return BaseGoldState{Now: now}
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
	cycleGold, cyc := goldForBoss(star, rank)
	if cycleGold <= 0 || cyc <= 0 {
		return BaseGoldState{Now: now}
	}
	rate := float64(cycleGold) / float64(cyc)
	maxGold := cycleGold
	if !e.IsMuseum {
		// Progression edition keeps generating past one cycle at the same rate, capped at 7 days (1 week).
		maxGold = cycleGold * (baseGoldCapSec / cyc)
		if maxGold < cycleGold {
			maxGold = cycleGold
		}
	}
	if lastClaim <= 0 {
		// New slot: start ticking from now (don't light up all slots at once on login).
		lastClaim = now
	}
	elapsed := now - lastClaim
	if elapsed < 0 {
		elapsed = 0
	}
	generated := accrued + int(math.Floor(float64(elapsed)*rate))
	if generated > maxGold {
		generated = maxGold
	}
	if generated < 0 {
		generated = 0
	}
	interval := cyc
	nextAmt := cycleGold
	var nextGrowthTime, nextFullTime int64
	if generated < cycleGold && rate > 0 {
		secToCycle := int64(math.Ceil(float64(cycleGold-generated) / rate))
		if secToCycle < 1 {
			secToCycle = 1
		}
		nextGrowthTime = now + secToCycle
		nextFullTime = now + secToCycle
	} else {
		nextGrowthTime = now
		nextFullTime = now
	}
	return BaseGoldState{
		Balance:            generated,
		Max:                maxGold,
		CycleMax:           cycleGold,
		GrowthInterval:     interval,
		NextGrowthAmount:   nextAmt,
		NextGrowthTime:     nextGrowthTime,
		NextFullGrowthTime: nextFullTime,
		Now:                now,
		RatePerSec:         rate,
	}
}

// ComputeBaseGoldSlots computes independent live 10x gold accumulation for each of the 7 boss slots.
func (e *Engine) ComputeBaseGoldSlots(st *store.Store, placements map[string]any, now int64) map[string]BaseGoldState {
	stored := st.ReadRaidSub("base")
	legacyLast := int64(jsonInt(stored["goldLastClaim"], 0))
	timers := readGoldSlotTimers(stored, legacyLast)
	progress := st.LoadAllHeroProgress()

	out := make(map[string]BaseGoldState, len(BaseGoldSlotKeys))
	for _, gKey := range BaseGoldSlotKeys {
		sockID := baseSocketForGoldKey(gKey)
		var ent map[string]any
		if raw, ok := placements[sockID]; ok {
			ent, _ = raw.(map[string]any)
		}
		tm := timers[gKey]
		out[gKey] = e.computeSingleSlotGold(ent, progress, tm.LastClaim, tm.Accrued, now)
	}
	return out
}

// BaseGoldSlotResourceUpdate builds a ResourcesManager update payload for one generator key (e.g. "gold_22_33").
// Client lights up the base gold bubble when balance >= max, so we report CycleMax as client max
// while the server keeps accruing Balance up to the 7-day cap (gs.Max) and pays the full Balance on claim.
func BaseGoldSlotResourceUpdate(resourceKey string, gs BaseGoldState) map[string]any {
	maxVal := gs.CycleMax
	if maxVal <= 0 {
		maxVal = gs.Max
	}
	bal := gs.Balance
	if maxVal <= 0 {
		maxVal = 1
		bal = 0
	} else if bal > maxVal {
		bal = maxVal
	}
	return map[string]any{
		"resource":           resourceKey,
		"balance":            bal,
		"max":                maxVal,
		"ts":                 gs.Now,
		"nextGrowthAmount":   gs.NextGrowthAmount,
		"nextGrowthTime":     gs.NextGrowthTime,
		"nextFullGrowthTime": gs.NextFullGrowthTime,
		"growthInterval":     gs.GrowthInterval,
		"version":            gs.Now,
	}
}

// BaseGoldSlotAccountObj builds a /account/data resource object for one generator key.
func BaseGoldSlotAccountObj(gs BaseGoldState) map[string]any {
	maxVal := gs.CycleMax
	if maxVal <= 0 {
		maxVal = gs.Max
	}
	bal := gs.Balance
	if maxVal <= 0 {
		maxVal = 1
		bal = 0
	} else if bal > maxVal {
		bal = maxVal
	}
	interval := gs.GrowthInterval
	if interval <= 0 {
		interval = 10
	}
	return map[string]any{
		"v":                  bal,
		"max":                maxVal,
		"growthInterval":     interval,
		"nextGrowthAmount":   gs.NextGrowthAmount,
		"nextGrowthTime":     gs.NextGrowthTime,
		"nextFullGrowthTime": gs.NextFullGrowthTime,
	}
}

// BaseGoldAllSlotUpdates returns ResourcesManager updates for all 7 independent generator slots.
func BaseGoldAllSlotUpdates(slots map[string]BaseGoldState) []map[string]any {
	updates := make([]map[string]any, 0, len(BaseGoldSlotKeys))
	for _, k := range BaseGoldSlotKeys {
		updates = append(updates, BaseGoldSlotResourceUpdate(k, slots[k]))
	}
	return updates
}

// ComputeBaseGold calculates aggregate 10x base gold state (sum across all 7 slots, kept for legacy compatibility).
func (e *Engine) ComputeBaseGold(st *store.Store, placements map[string]any, now int64) BaseGoldState {
	slots := e.ComputeBaseGoldSlots(st, placements, now)
	totalBal, totalMax := 0, 0
	totalRate := 0.0
	for _, gs := range slots {
		totalBal += gs.Balance
		totalMax += gs.Max
		totalRate += gs.RatePerSec
	}
	if totalMax == 0 {
		return BaseGoldState{Now: now}
	}
	interval := 10
	nextAmt := int(math.Max(1, math.Round(totalRate*float64(interval))))
	if nextAmt > totalMax {
		nextAmt = totalMax
	}
	remaining := totalMax - totalBal
	var nextGrowthTime, nextFullTime int64
	if remaining > 0 && totalRate > 0 {
		nextGrowthTime = now + int64(interval)
		nextFullTime = now + int64(math.Ceil(float64(remaining)/totalRate))
	} else {
		nextGrowthTime = now
		nextFullTime = now
	}
	return BaseGoldState{
		Balance:            totalBal,
		Max:                totalMax,
		GrowthInterval:     interval,
		NextGrowthAmount:   nextAmt,
		NextGrowthTime:     nextGrowthTime,
		NextFullGrowthTime: nextFullTime,
		Now:                now,
		RatePerSec:         totalRate,
	}
}

// BaseGoldResourceUpdate builds the ResourcesManager update payload for the legacy "gold" resource.
func BaseGoldResourceUpdate(gs BaseGoldState) map[string]any {
	return BaseGoldSlotResourceUpdate("gold", gs)
}

// SaveBasePlacements persists placements while keeping unaffected slots' independent gold timers intact.
func (e *Engine) SaveBasePlacements(st *store.Store, placements map[string]any, now int64, preserveGold bool) error {
	stored := st.ReadRaidSub("base")
	legacyLast := int64(jsonInt(stored["goldLastClaim"], 0))
	timers := readGoldSlotTimers(stored, legacyLast)
	prev, _ := e.BasePlacements(st)
	prevSlots := e.ComputeBaseGoldSlots(st, prev, now)

	bossKeyAt := func(pl map[string]any, sockID string) string {
		if raw, ok := pl[sockID]; ok {
			if ent, ok := raw.(map[string]any); ok {
				if et, _ := ent["entityType"].(string); et == "boss" {
					k, _ := ent["key"].(string)
					return k
				}
			}
		}
		return ""
	}

	for _, gKey := range BaseGoldSlotKeys {
		sockID := baseSocketForGoldKey(gKey)
		oldBoss := bossKeyAt(prev, sockID)
		newBoss := bossKeyAt(placements, sockID)
		if oldBoss == newBoss {
			if newBoss != "" && timers[gKey].LastClaim <= 0 {
				timers[gKey] = struct {
					LastClaim int64
					Accrued   int
				}{LastClaim: now, Accrued: 0}
			}
			continue
		}
		if newBoss == "" {
			// Removed defender: reset empty slot.
			timers[gKey] = struct {
				LastClaim int64
				Accrued   int
			}{LastClaim: now, Accrued: 0}
		} else if preserveGold && oldBoss != "" {
			// Replaced defender on same slot: keep accrued gold snapshot, restart clock from now for new defender.
			timers[gKey] = struct {
				LastClaim int64
				Accrued   int
			}{LastClaim: now, Accrued: prevSlots[gKey].Balance}
		} else {
			// Freshly placed defender: start a fresh cycle from now.
			timers[gKey] = struct {
				LastClaim int64
				Accrued   int
			}{LastClaim: now, Accrued: 0}
		}
	}
	writeGoldSlotTimers(stored, timers)
	stored["placements"] = placements
	return st.WriteRaidSub("base", stored)
}

// ClaimBaseGoldSlots collects accrued gold ONLY from the requested generator slot key(s),
// leaving all other defenders' timers completely untouched.
func (e *Engine) ClaimBaseGoldSlots(st *store.Store, requestedKeys []string, now int64) (claimed int, newSC int, updatedSlots map[string]BaseGoldState) {
	placements, _ := e.BasePlacements(st)
	stored := st.ReadRaidSub("base")
	legacyLast := int64(jsonInt(stored["goldLastClaim"], 0))
	timers := readGoldSlotTimers(stored, legacyLast)
	liveSlots := e.ComputeBaseGoldSlots(st, placements, now)

	targets := make([]string, 0, len(BaseGoldSlotKeys))
	if len(requestedKeys) == 0 {
		targets = append(targets, BaseGoldSlotKeys...)
	} else {
		seen := map[string]bool{}
		for _, k := range requestedKeys {
			if k == "gold" {
				targets = append([]string(nil), BaseGoldSlotKeys...)
				break
			}
			if _, ok := liveSlots[k]; ok && !seen[k] {
				seen[k] = true
				targets = append(targets, k)
			}
		}
	}

	updatedSlots = make(map[string]BaseGoldState, len(targets))
	for _, k := range targets {
		gs := liveSlots[k]
		if gs.Max > 0 && gs.Balance > 0 {
			claimed += gs.Balance
		}
		timers[k] = struct {
			LastClaim int64
			Accrued   int
		}{LastClaim: now, Accrued: 0}
	}

	newSC = st.PlayerGold(e.IsMuseum)
	if claimed > 0 {
		newSC = st.AddPlayerGold(e.IsMuseum, claimed)
	}
	writeGoldSlotTimers(stored, timers)
	_ = st.WriteRaidSub("base", stored)

	afterSlots := e.ComputeBaseGoldSlots(st, placements, now)
	for _, k := range targets {
		updatedSlots[k] = afterSlots[k]
	}
	return claimed, newSC, updatedSlots
}

// ClaimBaseGold collects accrued gold across all slots (legacy helper).
func (e *Engine) ClaimBaseGold(st *store.Store, now int64) (claimed int, newSC int, gsAfter BaseGoldState) {
	claimed, newSC, _ = e.ClaimBaseGoldSlots(st, nil, now)
	placements, _ := e.BasePlacements(st)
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

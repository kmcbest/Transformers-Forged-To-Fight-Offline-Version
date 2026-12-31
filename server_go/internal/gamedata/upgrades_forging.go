package gamedata

import (
	"math"
	"path/filepath"
	"strconv"
	"strings"

	"tftf-server/internal/store"
)

func (e *Engine) loadForgeData(dataDir string) {
	e.ForgeTables = make(map[string][]int)
	_ = readJSONFile(filepath.Join(dataDir, "forge_tables.json"), &e.ForgeTables)
}

func (e *Engine) EvoClassName(klass string) string {
	switch klass {
	case "braw":
		return "brawler"
	case "tact":
		return "tactician"
	case "scou":
		return "scout"
	case "demo":
		return "demolitions"
	case "warr":
		return "warrior"
	case "tech":
		return "tech"
	default:
		return "generic"
	}
}

func (e *Engine) EvoKnown(id string) bool {
	for _, known := range e.EvoItemIDs {
		if known == id {
			return true
		}
	}
	return false
}

func (e *Engine) CurrentEvoCounts(st *store.Store) (map[string]int, int) {
	saved, ok := st.LoadEvoCounts()
	out := make(map[string]int, len(e.EvoItemIDs))
	wins := 0
	if ok {
		for _, id := range e.EvoItemIDs {
			out[id] = saved[id]
		}
		wins = saved["_wins"]
	} else {
		for _, id := range e.EvoItemIDs {
			out[id] = startingEvoCount(id)
		}
	}
	return out, wins
}

func (e *Engine) EvoInventoryJSON(st *store.Store) map[string]any {
	counts, _ := e.CurrentEvoCounts(st)
	return map[string]any{"bp": counts}
}

func (e *Engine) XPCurve(bid string, rank int) []int {
	capLvl := 10 * maxInt(1, rank)
	entry := e.LookupRoster(bid)
	stKey := strconv.Itoa(clampInt(entry.Star, 1, 5))
	rkKey := strconv.Itoa(clampInt(rank, 1, MaxRankForStar(entry.Star)))
	xpList := e.Curves.XP[stKey][rkKey]
	levels := make([]int, capLvl)
	for lvl := 0; lvl < capLvl; lvl++ {
		if lvl == 0 {
			levels[lvl] = 0
		} else if lvl < len(xpList) {
			levels[lvl] = xpList[lvl]
		}
	}
	return levels
}

func (e *Engine) LevelledFor(star, rank, level, xp int) (int, int) {
	capLvl := 10 * maxInt(1, rank)
	stKey := strconv.Itoa(clampInt(star, 1, 5))
	rkKey := strconv.Itoa(clampInt(rank, 1, MaxRankForStar(star)))
	xpList := e.Curves.XP[stKey][rkKey]
	newLevel := level
	newXP := xp
	for newLevel < capLvl {
		need := 999999999
		if newLevel >= 0 && newLevel < len(xpList) && xpList[newLevel] > 0 {
			need = xpList[newLevel]
		}
		if newXP < need {
			break
		}
		newXP -= need
		newLevel++
	}
	if newLevel >= capLvl {
		newXP = 0
	}
	return newLevel, newXP
}

func oreISOValue(klass string, tier int) int {
	var tbl []int
	if klass == "generic" {
		tbl = []int{75, 225, 925, 4525, 19225}
	} else {
		tbl = []int{200, 800, 3000, 12000, 50000}
	}
	idx := tier - 1
	if idx < 0 || idx >= len(tbl) {
		return 0
	}
	return tbl[idx]
}

func parseOreID(id string) (klass string, tier int, ok bool) {
	if !strings.HasPrefix(id, "ore_") || len(id) < 7 {
		return "", 0, false
	}
	idx := strings.LastIndex(id, "_t")
	if idx < 4 || idx+2 >= len(id) {
		return "", 0, false
	}
	t, err := strconv.Atoi(id[idx+2:])
	if err != nil || t < 1 || t > 5 {
		return "", 0, false
	}
	name := id[4:idx]
	switch name {
	case "generic":
		return "generic", t, true
	case "brawler":
		return "braw", t, true
	case "tactician":
		return "tact", t, true
	case "scout":
		return "scou", t, true
	case "demolitions":
		return "demo", t, true
	case "warrior":
		return "warr", t, true
	case "tech":
		return "tech", t, true
	default:
		return "", 0, false
	}
}

func (e *Engine) OreISOForBot(id, bid string) int {
	klass, tier, ok := parseOreID(id)
	if !ok {
		return 0
	}
	iso := oreISOValue(klass, tier)
	if klass == e.LookupRoster(bid).Klass {
		return int(math.Round(float64(iso) * 1.25))
	}
	return iso
}

func (e *Engine) OreFeedGoldByID(id string) int {
	klass, tier, ok := parseOreID(id)
	if !ok {
		return 0
	}
	if klass == "generic" {
		return oreFeedGold("generic", tier)
	}
	return oreFeedGold("class", tier)
}

func (e *Engine) RankUpGold(star, rank int) int {
	var tbl []int
	switch {
	case star >= 5:
		tbl = []int{0, 109375, 196875, 354375, 637875, 1148175}
	case star == 4:
		tbl = []int{0, 31250, 56250, 101250, 182250}
	case star == 3:
		tbl = []int{0, 12500, 22500, 40500}
	case star == 2:
		tbl = []int{0, 5000, 9000}
	default:
		tbl = []int{0, 2000}
	}
	if rank < 0 || rank >= len(tbl) {
		return 0
	}
	return tbl[rank]
}

func (e *Engine) RankUpRecipe(bid string, rank int) []string {
	entry := e.LookupRoster(bid)
	items := e.Curves.RankupSparks[strconv.Itoa(entry.Star)][strconv.Itoa(rank)]
	out := make([]string, 0, 8)
	for _, it := range items {
		var sid string
		ts := strconv.Itoa(it.T)
		switch it.K {
		case "B":
			sid = "spark_generic_t" + ts
		case "A":
			sid = "spark_alpha_t" + ts
		default:
			sid = "spark_" + e.EvoClassName(entry.Klass) + "_t" + ts
		}
		for i := 0; i < it.N; i++ {
			out = append(out, sid)
		}
	}
	return out
}

func (e *Engine) ownsAll(counts map[string]int, ids []string) bool {
	need := make(map[string]int, len(ids))
	for _, id := range ids {
		if !e.EvoKnown(id) {
			return false
		}
		need[id]++
	}
	for id, n := range need {
		if counts[id] < n {
			return false
		}
	}
	return true
}

func (e *Engine) heroUpdateEnvelopeWithGold(st *store.Store, bid string, afterGold int) map[string]any {
	allProg := st.LoadAllHeroProgress()
	hero := e.BuildHeroEntryWithForge(st, bid, allProg)
	result := map[string]any{
		"updates": map[string]any{
			"heroes":    []map[string]any{hero},
			"inventory": e.EvoInventoryJSON(st),
		},
		"deletes": map[string]any{},
	}
	async := []map[string]any{
		{
			"component": "ResourcesManager",
			"channel":   "",
			"message":   "update",
			"payload": []map[string]any{
				{
					"resource": "sc",
					"balance":  afterGold,
					"max":      999999999,
				},
			},
		},
	}
	return map[string]any{
		"error":  nil,
		"result": result,
		"async":  async,
	}
}

// UpgradeHero handles /bcg/upgrade-hero. Returns (responseEnvelope, ok).
func (e *Engine) UpgradeHero(st *store.Store, bid string, evos []string) (map[string]any, bool) {
	if bid == "" || !containsStr(e.OwnedBots(st), bid) || len(evos) == 0 {
		return nil, false
	}
	for _, id := range evos {
		if !strings.HasPrefix(id, "ore_") {
			return nil, false
		}
	}
	counts, wins := e.CurrentEvoCounts(st)
	if !e.ownsAll(counts, evos) {
		return nil, false
	}
	allProg := st.LoadAllHeroProgress()
	prog, ok := allProg[bid]
	if !ok {
		prog = store.HeroProgress{Rank: 1, Level: 1, XP: 0, SigLvl: 0}
	}
	if prog.Level >= 10*maxInt(1, prog.Rank) {
		return nil, false
	}

	gain, goldCost := 0, 0
	for _, id := range evos {
		gain += e.OreISOForBot(id, bid)
		goldCost += e.OreFeedGoldByID(id)
	}
	if st.PlayerGold(e.IsMuseum) < goldCost {
		return nil, false
	}
	afterGold := st.AddPlayerGold(e.IsMuseum, -goldCost)
	newLevel, newXP := e.LevelledFor(e.LookupRoster(bid).Star, prog.Rank, prog.Level, prog.XP+gain)
	for _, id := range evos {
		if counts[id] > 0 {
			counts[id]--
		}
	}
	_ = st.SaveEvoCounts(e.EvoItemIDs, counts, wins)
	_ = st.SaveHeroProgress(bid, prog.Rank, newLevel, newXP, prog.SigLvl)
	return e.heroUpdateEnvelopeWithGold(st, bid, afterGold), true
}

// EvolveHero handles /bcg/evolve-hero. Returns (responseEnvelope, ok).
func (e *Engine) EvolveHero(st *store.Store, bid string) (map[string]any, bool) {
	if bid == "" || !containsStr(e.OwnedBots(st), bid) {
		return nil, false
	}
	allProg := st.LoadAllHeroProgress()
	prog, ok := allProg[bid]
	if !ok {
		prog = store.HeroProgress{Rank: 1, Level: 1, XP: 0, SigLvl: 0}
	}
	star := e.LookupRoster(bid).Star
	if prog.Level < 10*maxInt(1, prog.Rank) || prog.Rank >= MaxRankForStar(star) {
		return nil, false
	}
	recipe := e.RankUpRecipe(bid, prog.Rank)
	goldCost := e.RankUpGold(star, prog.Rank)
	counts, wins := e.CurrentEvoCounts(st)
	if len(recipe) == 0 || !e.ownsAll(counts, recipe) || st.PlayerGold(e.IsMuseum) < goldCost {
		return nil, false
	}
	for _, id := range recipe {
		if counts[id] > 0 {
			counts[id]--
		}
	}
	_ = st.SaveEvoCounts(e.EvoItemIDs, counts, wins)
	afterGold := st.AddPlayerGold(e.IsMuseum, -goldCost)
	st.MarkRankupDiscount(bid)
	_ = st.SaveHeroProgress(bid, prog.Rank+1, 1, 0, prog.SigLvl)
	return e.heroUpdateEnvelopeWithGold(st, bid, afterGold), true
}

// --- Forging (/bcg/sell-hero) ---

func (e *Engine) forgeTableVal(key string, idx int) int {
	tbl := e.ForgeTables[key]
	if len(tbl) == 0 {
		return 0
	}
	return tbl[clampInt(idx, 0, len(tbl)-1)]
}

func (e *Engine) forgePtsAt(star, flvl int) int {
	return e.forgeTableVal("arrPts_"+strconv.Itoa(clampInt(star, 2, 5)), flvl)
}

func (e *Engine) forgeCumulAt(star, flvl int) int {
	return e.forgeTableVal("arrCumul_"+strconv.Itoa(clampInt(star, 2, 5)), flvl)
}

func forgeLevelExp(isShark bool, star, rank, level, sig int, fBonus float64) int {
	lv := float64(maxInt(1, level) - 1)
	var baseTbl, slopeTbl []float64
	if isShark {
		switch {
		case star == 2:
			baseTbl = []float64{168.0, 283.0, 739.0}
			slopeTbl = []float64{18.0, 42.0, 76.0}
		case star == 3:
			baseTbl = []float64{1144.0, 1350.0, 2415.0, 4683.0}
			slopeTbl = []float64{24.0, 100.0, 140.0, 240.0}
		default:
			baseTbl = []float64{6880.0, 7834.0, 10144.0, 15884.0, 29768.0}
			slopeTbl = []float64{160.0, 200.0, 340.0, 580.0, 1504.0}
		}
	} else {
		switch {
		case star <= 1:
			baseTbl = []float64{15.0, 67.0}
			slopeTbl = []float64{5.0, 7.5}
		case star == 2:
			baseTbl = []float64{159.0, 262.0, 699.0}
			slopeTbl = []float64{9.0, 21.0, 38.0}
		case star == 3:
			baseTbl = []float64{1132.0, 1300.0, 2343.0, 4563.0}
			slopeTbl = []float64{12.0, 50.0, 70.0, 120.0}
		default:
			baseTbl = []float64{6800.0, 7734.0, 9974.0, 15594.0, 29016.0}
			slopeTbl = []float64{80.0, 100.0, 170.0, 290.0, 752.0}
		}
	}
	base := baseTbl[clampInt(rank-1, 0, len(baseTbl)-1)]
	slope := slopeTbl[clampInt(rank-1, 0, len(slopeTbl)-1)]

	sigPer := 0
	switch {
	case star == 2:
		sigPer = 31
	case star == 3:
		sigPer = 220
	case star >= 4:
		sigPer = 1100
	}
	if isShark {
		sigPer *= 2
	}
	sigPart := float64(sigPer * maxInt(0, sig))
	return ceilPos(sigPart + (base+slope*lv)*fBonus)
}

func forgeShards(isShark bool, star, rank, level, sig int) int {
	if star <= 1 {
		return 0
	}
	if isShark {
		base := 500
		if rank < 4 {
			base = 300
		} else if rank == 4 {
			base = 600
		}
		return base + rank*100 + level + sig*80
	}
	tierMult := 2*star*star - 10*star + 13
	r := float64(rank)
	inner := 7.5*r*r - 12.5*r + 25.0 + float64(level+11*sig)
	return int(float64(tierMult)*inner + 0.5)
}

// ForgeInvestedTotals computes the total XP and Gold invested to bring a fodder bot
// from R1 Lv1 up to (star, rank, level, xp) using the authoritative upgrade curves.
func (e *Engine) ForgeInvestedTotals(star, rank, level, xp int) (totalXP int, totalGold int) {
	s := clampInt(star, 1, 5)
	rMax := clampInt(rank, 1, MaxRankForStar(s))
	stKey := strconv.Itoa(s)
	for r := 1; r <= rMax; r++ {
		if r < rMax {
			totalGold += e.RankUpGold(s, r)
		}
		arr := e.Curves.XP[stKey][strconv.Itoa(r)]
		lim := 10 * r
		if r == rMax {
			lim = clampInt(level, 1, lim)
		}
		for lv := 1; lv < lim && lv < len(arr); lv++ {
			totalXP += arr[lv]
		}
	}
	totalXP += maxInt(0, xp)
	// Generic ore feeding cost is ~1.053 gold per ISO.
	totalGold += int(math.Round(float64(totalXP) * (20243.0 / 19225.0)))
	return totalXP, totalGold
}

// ForgeRefund returns 1/3 of invested Gold and 1/3 of invested XP converted into
// the fodder bot's class Ore-13 (minimum 1× T1 class ore). Sparks are never refunded.
func (e *Engine) ForgeRefund(bid string, star, rank, level, xp int) (refundGold int, refundOres []string) {
	totalXP, totalGold := e.ForgeInvestedTotals(star, rank, level, xp)
	refundGold = maxInt(100, totalGold/3)
	refundISO := totalXP / 3
	klass := e.LookupRoster(bid).Klass
	clsName := e.EvoClassName(klass)
	for tier := 5; tier >= 1; tier-- {
		val := oreISOValue(klass, tier)
		if val <= 0 {
			continue
		}
		for refundISO >= val && len(refundOres) < 20 {
			refundOres = append(refundOres, "ore_"+clsName+"_t"+strconv.Itoa(tier))
			refundISO -= val
		}
	}
	if len(refundOres) == 0 {
		refundOres = append(refundOres, "ore_"+clsName+"_t1")
	}
	return refundGold, refundOres
}

func (e *Engine) fodderInheritedExp(star, flvl, remain int) int {
	if flvl <= 0 {
		return maxInt(0, remain)
	}
	p0 := e.forgePtsAt(star, 0)
	if flvl <= 75 {
		return maxInt(0, e.forgeCumulAt(star, flvl-1)+remain-p0)
	}
	base75 := maxInt(0, e.forgeCumulAt(star, 74)-p0)
	overflow := maxInt(0, e.forgeCumulAt(star, flvl-1)-e.forgeCumulAt(star, 74)+remain)
	return base75 + overflow/2
}

type SellHeroRequest struct {
	Target      string
	Fodder      string
	TargetStar  int
	FodderStar  int
	FodderRank  int
	FodderLevel int
	FodderSig   int
	FodderFlvl  int
	FodderRem   int
}

func (e *Engine) SellHero(st *store.Store, req SellHeroRequest) map[string]any {
	isShark := strings.HasPrefix(req.Fodder, "sharkticon_")
	sameBot := req.Fodder != "" && stripStarSuffix(req.Fodder) == stripStarSuffix(req.Target)
	fBonus := 1.0
	if req.Fodder != "" {
		if sameBot {
			fBonus = 1.2
		} else if e.LookupRoster(req.Fodder).Klass == e.LookupRoster(req.Target).Klass {
			fBonus = 1.1
		}
	}
	gained := forgeLevelExp(isShark, req.FodderStar, req.FodderRank, req.FodderLevel, req.FodderSig, fBonus) +
		e.fodderInheritedExp(req.FodderStar, req.FodderFlvl, req.FodderRem)

	unlock100 := sameBot && req.FodderStar == req.TargetStar-1
	fst := st.ReadForgeState(req.Target)
	fst.Fxp += maxInt(0, gained)
	if unlock100 {
		fst.Mfl = 100
	}
	starCap := 100
	if req.TargetStar <= 2 {
		starCap = 49
	}
	capLvl := fst.Mfl
	if starCap < capLvl {
		capLvl = starCap
	}
	for fst.Flvl < capLvl {
		need := e.forgePtsAt(req.TargetStar, fst.Flvl)
		if fst.Discount == 1 && fst.Flvl > 0 {
			need = e.forgePtsAt(req.TargetStar, 0)
		}
		if need > 0 && fst.Fxp >= need {
			fst.Fxp -= need
			fst.Flvl++
			fst.Discount = 0
		} else {
			break
		}
	}
	if fst.Flvl >= capLvl {
		fst.Fxp = 0
	}
	_ = st.SaveForgeState(req.Target, fst)

	shards := forgeShards(isShark, req.FodderStar, req.FodderRank, req.FodderLevel, req.FodderSig)
	stype := "bot"
	if isShark {
		stype = "sharkticon"
	}
	return map[string]any{
		"ok":        true,
		"bid":       req.Target,
		"gainedExp": gained,
		"flvl":      fst.Flvl,
		"fxp":       fst.Fxp,
		"mfl":       fst.Mfl,
		"shards":    shards,
		"shardType": stype,
	}
}

package gamedata

import (
	"math/rand"
	"strconv"
	"strings"
	"time"

	"tftf-server/internal/store"
)

type CrystalBox struct {
	Token  string
	Label  string
	Desc   string
	Period int
	Prizes string
}

func (e *Engine) CrystalBoxes() []CrystalBox {
	base := []CrystalBox{
		{Token: "free_4hour", Label: "Ore-13 Crystal", Desc: "Holds Ore-13 to level up your bots. A free one forms every 4 hours.", Period: 14400, Prizes: "ore"},
		{Token: "free_24hour", Label: "Bot Crystal", Desc: "Holds a random bot. Duplicates awaken bots and drop Ore-13, Gold, Bot Chips and Shards.", Period: 86400, Prizes: "bot"},
		{Token: "free_holiday_crystal", Label: "Spark Crystal", Desc: "Holds class Sparks to rank up your bots. A free one forms every 12 hours.", Period: 43200, Prizes: "spark"},
	}
	if e.IsMuseum {
		return base
	}
	return append(base,
		CrystalBox{Token: "crystal_3star_bot", Label: "3星机器人水晶", Desc: "必定开出随机 3 星机器人。", Period: 0, Prizes: "bot_3star"},
		CrystalBox{Token: "crystal_4star_bot", Label: "4星机器人水晶", Desc: "必定开出随机 4 星机器人。", Period: 0, Prizes: "bot_4star"},
		CrystalBox{Token: "crystal_5star_bot", Label: "5星机器人水晶", Desc: "必定开出随机 5 星机器人。", Period: 0, Prizes: "bot_5star"},
		CrystalBox{Token: "crystal_premium_bot", Label: "高等机器人水晶", Desc: "可开出 2 星 (73%)、3 星 (26%) 或 4 星 (1%) 机器人。", Period: 0, Prizes: "bot_premium"},
		CrystalBox{Token: "crystal_class_brawler", Label: "斗士机器人水晶", Desc: "可开出 3 星 (80%) 或 4 星 (20%) 斗士职业机器人。", Period: 0, Prizes: "class_braw"},
		CrystalBox{Token: "crystal_class_demolition", Label: "爆破机器人水晶", Desc: "可开出 3 星 (80%) 或 4 星 (20%) 爆破职业机器人。", Period: 0, Prizes: "class_demo"},
		CrystalBox{Token: "crystal_class_scout", Label: "侦查机器人水晶", Desc: "可开出 3 星 (80%) 或 4 星 (20%) 侦查职业机器人。", Period: 0, Prizes: "class_scou"},
		CrystalBox{Token: "crystal_class_tactician", Label: "战术机器人水晶", Desc: "可开出 3 星 (80%) 或 4 星 (20%) 战术职业机器人。", Period: 0, Prizes: "class_tact"},
		CrystalBox{Token: "crystal_class_tech", Label: "科技机器人水晶", Desc: "可开出 3 星 (80%) 或 4 星 (20%) 科技职业机器人。", Period: 0, Prizes: "class_tech"},
		CrystalBox{Token: "crystal_class_warrior", Label: "战士机器人水晶", Desc: "可开出 3 星 (80%) 或 4 星 (20%) 战士职业机器人。", Period: 0, Prizes: "class_warr"},
		CrystalBox{Token: "crystal_era_beast_wars", Label: "猛兽侠水晶", Desc: "可开出 3 星 (80%) 或 4 星 (20%) 猛兽侠系列机器人。", Period: 0, Prizes: "era_bw"},
		CrystalBox{Token: "crystal_era_generation", Label: "G1 世代水晶", Desc: "可开出 3 星 (80%) 或 4 星 (20%) G1 经典世代机器人。", Period: 0, Prizes: "era_gs"},
		CrystalBox{Token: "crystal_era_cinematic", Label: "电影水晶", Desc: "可开出 3 星 (80%) 或 4 星 (20%) 电影系列机器人。", Period: 0, Prizes: "era_cin"},
		CrystalBox{Token: "crystal_2star_shark", Label: "2星饿鲨水晶", Desc: "必定开出随机职业的 2 星饿鲨（锻造专用）。", Period: 0, Prizes: "shark_2star"},
		CrystalBox{Token: "crystal_3star_shark", Label: "3星饿鲨水晶", Desc: "必定开出随机职业的 3 星饿鲨（锻造专用）。", Period: 0, Prizes: "shark_3star"},
		CrystalBox{Token: "crystal_4star_shark", Label: "4星饿鲨水晶", Desc: "必定开出随机职业的 4 星饿鲨（锻造专用）。", Period: 0, Prizes: "shark_4star"},
	)
}

func (e *Engine) findBox(token string) (CrystalBox, bool) {
	for _, b := range e.CrystalBoxes() {
		if b.Token == token {
			return b, true
		}
	}
	return CrystalBox{}, false
}

func (e *Engine) defaultTokenCount(token string) int {
	if e.IsMuseum {
		return 0
	}
	switch token {
	case "crystal_3star_bot":
		return 1
	case "crystal_premium_bot":
		return 10
	default:
		return 0
	}
}

func (e *Engine) TokenCount(st *store.Store, token string) int {
	return st.GachaStateValue("T", token, e.defaultTokenCount(token))
}

func (e *Engine) SetTokenCount(st *store.Store, token string, count int) {
	if count < 0 {
		count = 0
	}
	_ = st.SaveGachaValue("T", token, count)
}

func (e *Engine) FragmentCount(st *store.Store, token string) int {
	return st.GachaStateValue("S", token, 0)
}

func (e *Engine) AddFragmentCount(st *store.Store, token string, delta int) int {
	next := e.FragmentCount(st, token) + delta
	if next < 0 {
		next = 0
	}
	_ = st.SaveGachaValue("S", token, next)
	return next
}

func (e *Engine) FreeTime(st *store.Store, token string) int {
	b, ok := e.findBox(token)
	period := 86400
	if ok {
		period = b.Period
	}
	if period <= 0 {
		return -1
	}
	return st.GachaStateValue("F", token, 0)
}

func StarBID(base string, star int) string {
	if star >= 1 && star <= 4 {
		return base + "_" + strconv.Itoa(star) + "s"
	}
	return base
}

func (e *Engine) CrystalBots() []string {
	if e.IsMuseum {
		return nil
	}
	starters := []string{"optimusprime_cin_tf", "bumblebee_cin_dotm", "ironhide_cin_rotf", "ratchet_gs_kabam", "megatron_gs_leader2015"}
	out := make([]string, 0, len(e.RosterList))
	for _, r := range e.RosterList {
		if r.BID != "fte_marissa_t1" && !containsStr(starters, r.BID) {
			out = append(out, r.BID)
		}
	}
	return out
}

func (e *Engine) LockedBots(st *store.Store) []string {
	unlocked := st.UnlockedBots()
	out := make([]string, 0)
	for _, bid := range e.CrystalBots() {
		if !containsStr(unlocked, bid) {
			out = append(out, bid)
		}
	}
	return out
}

func (e *Engine) gachaBotPool() []string {
	out := make([]string, 0, len(e.RosterList))
	for _, r := range e.RosterList {
		if r.BID != "fte_marissa_t1" && !strings.HasPrefix(r.BID, "sharkticon_") {
			out = append(out, r.BID)
		}
	}
	return out
}

func isBeastWarsBot(bid string) bool {
	return strings.Contains(bid, "_bw_") || bid == "rhinox_gs_voyager2014" || bid == "waspinator_gs_deluxe"
}

func isCinematicBot(bid string) bool {
	return strings.Contains(bid, "_cin_")
}

func (e *Engine) botPoolForKind(kind string) []string {
	if strings.HasPrefix(kind, "shark_") {
		return []string{
			"sharkticon_gs_brawler",
			"sharkticon_gs_demolition",
			"sharkticon_gs_scout",
			"sharkticon_gs_tactician",
			"sharkticon_gs_tech",
			"sharkticon_gs_warrior",
		}
	}
	if strings.HasPrefix(kind, "class_") {
		wantClass := strings.TrimPrefix(kind, "class_")
		out := make([]string, 0, 12)
		for _, r := range e.RosterList {
			if r.BID != "fte_marissa_t1" && !strings.HasPrefix(r.BID, "sharkticon_") && r.Klass == wantClass {
				out = append(out, r.BID)
			}
		}
		if len(out) > 0 {
			return out
		}
	}
	if strings.HasPrefix(kind, "era_") {
		era := strings.TrimPrefix(kind, "era_")
		out := make([]string, 0, 16)
		for _, bid := range e.gachaBotPool() {
			switch era {
			case "bw":
				if isBeastWarsBot(bid) {
					out = append(out, bid)
				}
			case "cin":
				if isCinematicBot(bid) {
					out = append(out, bid)
				}
			case "gs":
				if !isBeastWarsBot(bid) && !isCinematicBot(bid) {
					out = append(out, bid)
				}
			}
		}
		if len(out) > 0 {
			return out
		}
	}
	return e.gachaBotPool()
}

func (e *Engine) duplicateBots(st *store.Store) []string {
	out := make([]string, 0)
	for _, bid := range e.OwnedBots(st) {
		if bid != "fte_marissa_t1" && !strings.HasPrefix(bid, "sharkticon_") {
			out = append(out, bid)
		}
	}
	return out
}

func prizeObj(kind, data string, qty int) map[string]any {
	return map[string]any{"t": kind, "n": data, "q": qty}
}

func classWord(idx int) string {
	words := []string{"brawler", "tactician", "scout", "demolitions", "warrior", "tech"}
	return words[((idx%6)+6)%6]
}

func orePrize(roll int) map[string]any {
	r := ((roll % 100) + 100) % 100
	switch {
	case r < 30:
		return prizeObj("ebp", "ore_generic_t2", 5)
	case r < 60:
		return prizeObj("ebp", "ore_"+classWord(roll)+"_t2", 3)
	case r < 85:
		return prizeObj("ebp", "ore_generic_t3", 3)
	default:
		return prizeObj("ebp", "ore_"+classWord(roll)+"_t3", 2)
	}
}

func sparkPrizes(roll int) []map[string]any {
	r := ((roll % 100) + 100) % 100
	switch {
	case r < 10:
		// 10%: 1x T2 Alpha
		return []map[string]any{prizeObj("hevl", "spark_alpha_t2", 1)}
	case r < 30:
		// 20%: 1x T1 Alpha
		return []map[string]any{prizeObj("hevl", "spark_alpha_t1", 1)}
	case r < 60:
		// 30%: 1x T2 Basic + 1x T2 Class
		return []map[string]any{
			prizeObj("hevl", "spark_generic_t2", 1),
			prizeObj("hevl", "spark_"+classWord(roll)+"_t2", 1),
		}
	default:
		// 40%: 1x T1 Basic + 1x T1 Class
		return []map[string]any{
			prizeObj("hevl", "spark_generic_t1", 1),
			prizeObj("hevl", "spark_"+classWord(roll)+"_t1", 1),
		}
	}
}

func sparkPrize(roll int) map[string]any {
	return sparkPrizes(roll)[0]
}

func isTieredBotKind(kind string) bool {
	return kind == "bot_3star" || kind == "bot_4star" || kind == "bot_5star" || kind == "bot_premium" ||
		strings.HasPrefix(kind, "shark_") ||
		strings.HasPrefix(kind, "class_") || strings.HasPrefix(kind, "era_")
}

func premiumStarForRoll(roll int) int {
	r := ((roll % 100) + 100) % 100
	if r == 0 {
		return 4
	}
	if r <= 26 {
		return 3
	}
	return 2
}

func superiorStarForRoll(roll int) int {
	r := ((roll % 100) + 100) % 100
	if r < 20 {
		return 4
	}
	return 3
}

func (e *Engine) tieredBotPick(kind string, roll int) string {
	pool := e.botPoolForKind(kind)
	base := "optimusprime_cin_tf"
	if len(pool) > 0 {
		botSeed := roll / 100
		var idx int
		if botSeed > 0 {
			idx = ((botSeed % len(pool)) + len(pool)) % len(pool)
		} else {
			idx = ((roll*7+13)%len(pool) + len(pool)) % len(pool)
		}
		base = pool[idx]
	}
	star := 2
	switch {
	case kind == "bot_3star" || kind == "shark_3star":
		star = 3
	case kind == "bot_4star" || kind == "shark_4star":
		star = 4
	case kind == "bot_5star":
		star = 5
	case kind == "shark_2star":
		star = 2
	case strings.HasPrefix(kind, "class_") || strings.HasPrefix(kind, "era_"):
		star = superiorStarForRoll(roll)
	default:
		star = premiumStarForRoll(roll)
	}
	return StarBID(base, star)
}

func (e *Engine) botPick(st *store.Store, roll int) string {
	locked := e.LockedBots(st)
	bots := e.duplicateBots(st)
	bid := "optimusprime_cin_tf"
	if len(bots) > 0 {
		bid = bots[roll%len(bots)]
	}
	if roll < 20 && len(locked) > 0 {
		bid = locked[roll%len(locked)]
	}
	return bid
}

func (e *Engine) boxTokenImage(prizes string) string {
	switch prizes {
	case "bot_3star":
		return "gacha/crystals/crystal_spec_bot_standard"
	case "bot_4star":
		return "gacha/crystals/crystal_spec_loevent_bot"
	case "bot_5star":
		return "gacha/crystals/crystal_uber_bot_4star"
	case "bot_premium":
		return "gacha/crystals/crystal_spec_bot_premium"
	case "class_braw":
		return "gacha/crystals/crystal_spec_class_brawler"
	case "class_demo":
		return "gacha/crystals/crystal_spec_class_demolition"
	case "class_scou":
		return "gacha/crystals/crystal_spec_class_scout"
	case "class_tact":
		return "gacha/crystals/crystal_spec_class_tactician"
	case "class_tech":
		return "gacha/crystals/crystal_spec_class_tech"
	case "class_warr":
		return "gacha/crystals/crystal_spec_class_warrior"
	case "era_bw":
		return "gacha/crystals/crystal_beast_wars"
	case "era_gs":
		return "gacha/crystals/crystal_generation"
	case "era_cin":
		return "gacha/crystals/crystal_cinematic"
	case "shark_2star":
		return "gacha/crystals/crystal_spec_bot_premium"
	case "shark_3star":
		return "gacha/crystals/crystal_spec_bot_standard"
	case "shark_4star":
		return "gacha/crystals/crystal_spec_loevent_bot"
	case "bot":
		return "gacha/crystals/crystal_reg_daily"
	case "spark":
		return "gacha/crystals/crystal_reg_spark"
	default:
		return "gacha/crystals/crystal_reg_4hr"
	}
}

func (e *Engine) boxBgImage(prizes string) string {
	if prizes == "bot" {
		return "gacha/banners/motdl_24hrcrystal"
	}
	return "gacha/banners/crystalgen_placeholder"
}

func (e *Engine) featuredPrize(st *store.Store, kind string) map[string]any {
	if strings.HasPrefix(kind, "class_") || strings.HasPrefix(kind, "era_") {
		pool := e.botPoolForKind(kind)
		bid := "optimusprime_cin_tf"
		if len(pool) > 0 {
			bid = pool[0]
		}
		return prizeObj("hero", StarBID(bid, 4), 1)
	}
	switch kind {
	case "bot_3star":
		return prizeObj("hero", StarBID("optimusprime_cin_tf", 3), 1)
	case "bot_4star":
		return prizeObj("hero", StarBID("optimusprime_cin_tf", 4), 1)
	case "bot_5star":
		return prizeObj("hero", StarBID("optimusprime_cin_tf", 5), 1)
	case "bot_premium":
		return prizeObj("hero", StarBID("optimusprime_cin_tf", 4), 1)
	case "shark_2star":
		return prizeObj("hero", StarBID("sharkticon_gs_brawler", 2), 1)
	case "shark_3star":
		return prizeObj("hero", StarBID("sharkticon_gs_warrior", 3), 1)
	case "shark_4star":
		return prizeObj("hero", StarBID("sharkticon_gs_tactician", 4), 1)
	case "bot":
		locked := e.LockedBots(st)
		bid := "optimusprime_cin_tf"
		if len(locked) > 0 {
			bid = locked[0]
		}
		return prizeObj("hero", bid, 1)
	case "spark":
		return sparkPrize(0)
	default:
		return orePrize(0)
	}
}

func (e *Engine) categoryItems(st *store.Store, kind string) []map[string]any {
	tieredPool := func(pool []string, star int) []map[string]any {
		out := make([]map[string]any, 0, len(pool))
		for _, base := range pool {
			out = append(out, prizeObj("hero", StarBID(base, star), 1))
		}
		return out
	}
	if strings.HasPrefix(kind, "class_") || strings.HasPrefix(kind, "era_") {
		pool := e.botPoolForKind(kind)
		out := tieredPool(pool, 4)
		out = append(out, tieredPool(pool, 3)...)
		return out
	}
	tiered := func(star int) []map[string]any {
		return tieredPool(e.gachaBotPool(), star)
	}
	switch kind {
	case "bot_3star":
		return tiered(3)
	case "bot_4star":
		return tiered(4)
	case "bot_5star":
		return tiered(5)
	case "shark_2star":
		return tieredPool(e.botPoolForKind("shark_2star"), 2)
	case "shark_3star":
		return tieredPool(e.botPoolForKind("shark_3star"), 3)
	case "shark_4star":
		return tieredPool(e.botPoolForKind("shark_4star"), 4)
	case "bot_premium":
		out := tiered(4)
		out = append(out, tiered(3)...)
		out = append(out, tiered(2)...)
		return out
	case "bot":
		locked := e.LockedBots(st)
		dupes := e.duplicateBots(st)
		out := make([]map[string]any, 0, len(locked)+len(dupes))
		for _, b := range locked {
			out = append(out, prizeObj("hero", b, 1))
		}
		for _, b := range dupes {
			out = append(out, prizeObj("hero", b, 1))
		}
		return out
	case "spark":
		out := []map[string]any{
			prizeObj("hevl", "spark_alpha_t2", 1),
			prizeObj("hevl", "spark_alpha_t1", 1),
			prizeObj("hevl", "spark_generic_t2", 1),
			prizeObj("hevl", "spark_generic_t1", 1),
		}
		for i := 0; i < 6; i++ {
			out = append(out, prizeObj("hevl", "spark_"+classWord(i)+"_t2", 1))
			out = append(out, prizeObj("hevl", "spark_"+classWord(i)+"_t1", 1))
		}
		return out
	default:
		rolls := []int{0, 40, 70, 71, 72, 73, 74, 75, 90}
		out := make([]map[string]any, 0, len(rolls))
		for _, r := range rolls {
			out = append(out, orePrize(r))
		}
		return out
	}
}

func (e *Engine) GachaRefreshResult(st *store.Store, nowS int64) map[string]any {
	boxes := e.CrystalBoxes()
	boxList := make([]map[string]any, 0, len(boxes))
	tokens := make([]map[string]any, 0, len(boxes))
	for i, box := range boxes {
		img := e.boxTokenImage(box.Prizes)
		gs := map[string]any{}
		if box.Token == "crystal_3star_bot" || box.Token == "crystal_4star_bot" || box.Token == "crystal_5star_bot" || strings.HasPrefix(box.Prizes, "shark_") {
			gs["tab"] = "Shards"
		} else if strings.HasPrefix(box.Prizes, "class_") || strings.HasPrefix(box.Prizes, "era_") {
			gs["tab"] = "Special"
		}
		feat := e.featuredPrize(st, box.Prizes)
		boxList = append(boxList, map[string]any{
			"sort":         i,
			"name":         box.Token,
			"group":        "base",
			"set":          "base",
			"version":      "1",
			"desc":         box.Desc,
			"token":        box.Token,
			"displayname":  box.Label,
			"fragmentname": box.Label + " Shard",
			"fragmentimg":  img,
			"tokenimg":     img,
			"closedimg":    img,
			"bg":           e.boxBgImage(box.Prizes),
			"free":         e.FreeTime(st, box.Token),
			"end":          -1,
			"tokenc":       map[string]any{"cost": 1, "sale": 0, "xp": 0},
			"ppl":          []string{"cat_" + box.Prizes},
			"boxfitems":    []map[string]any{feat},
			"featured":     []map[string]any{feat},
			"gamespecific": gs,
			"criticaltime": 600,
			"minitems":     1,
			"maxitems":     1,
		})
		tokens = append(tokens, map[string]any{
			"token": box.Token,
			"count": e.TokenCount(st, box.Token),
		})
	}

	kinds := []string{"ore", "bot", "spark"}
	if !e.IsMuseum {
		kinds = append(kinds,
			"bot_3star", "bot_4star", "bot_5star", "bot_premium",
			"class_braw", "class_demo", "class_scou", "class_tact", "class_tech", "class_warr",
			"era_bw", "era_gs", "era_cin",
			"shark_2star", "shark_3star", "shark_4star",
		)
	}
	cats := make(map[string]any, len(kinds))
	for _, k := range kinds {
		cats["cat_"+k] = map[string]any{
			"name":  "cat_" + k,
			"items": e.categoryItems(st, k),
		}
	}

	frags := []map[string]any{}
	if !e.IsMuseum {
		for _, tok := range []string{
			"crystal_3star_bot", "crystal_4star_bot", "crystal_5star_bot",
			"crystal_2star_shark", "crystal_3star_shark", "crystal_4star_shark",
		} {
			frags = append(frags, map[string]any{
				"token": tok,
				"count": e.FragmentCount(st, tok),
			})
		}
	}

	gachaData := map[string]any{
		"groups": []map[string]any{
			{
				"group": "base",
				"set": map[string]any{
					"name":    "base",
					"version": "1",
					"boxes":   boxList,
				},
			},
		},
		"categories": cats,
		"tokens":     tokens,
		"fragments":  frags,
		"maxspins":   10,
	}
	return map[string]any{
		"check":   "gacha-" + strings.Join(st.GachaStateLines(), ","),
		"refresh": int(nowS) + 60,
		"cache":   false,
		"gacha":   gachaData,
	}
}

func gachaAsync(msg string, changes []map[string]any) map[string]any {
	return map[string]any{
		"component": "GachaManager",
		"channel":   "",
		"message":   msg,
		"payload":   map[string]any{"changes": changes},
	}
}

func (e *Engine) GachaClaimFree(st *store.Store, token string, nowS int64) map[string]any {
	box, ok := e.findBox(token)
	if !ok {
		return map[string]any{"error": "ID_ERROR_GACHA_UNKNOWN_BOX", "result": nil}
	}
	ft := e.FreeTime(st, token)
	if box.Period <= 0 || !(ft == 0 || int(nowS) > ft) {
		return map[string]any{"error": "ID_ERROR_GACHA_NOT_FREE", "result": nil}
	}
	nextCount := e.TokenCount(st, token) + 1
	e.SetTokenCount(st, token, nextCount)
	nextFree := int(nowS) + box.Period
	_ = st.SaveGachaValue("F", token, nextFree)

	return map[string]any{
		"error": nil,
		"result": map[string]any{
			"token": token,
			"count": nextCount,
			"free":  nextFree,
		},
		"async": []map[string]any{
			gachaAsync("token", []map[string]any{{"token": token, "count": nextCount}}),
			gachaAsync("free", []map[string]any{{"group": "base", "box": token, "free": nextFree}}),
		},
	}
}

func (e *Engine) awakenOrLevelSig(st *store.Store, bid string) (int, int) {
	if e.LookupRoster(bid).Star <= 1 {
		return 0, 0
	}
	allProg := st.LoadAllHeroProgress()
	prog, ok := allProg[bid]
	if !ok {
		prog = store.HeroProgress{Rank: 1, Level: 1, XP: 0, SigLvl: 0}
	}
	prev := prog.SigLvl
	next := prev + 5
	if next > 100 {
		next = 100
	}
	if next != prev {
		_ = st.SaveHeroProgress(bid, prog.Rank, prog.Level, prog.XP, next)
	}
	return prev, next
}

func dupeGold(star int) int {
	switch {
	case star == 2:
		return 1057
	case star == 3:
		return 1510
	case star == 4:
		return 6764
	case star >= 5:
		return 13528
	default:
		return 0
	}
}

func dupeChips(star int) int {
	switch {
	case star == 2:
		return 100
	case star == 3:
		return 1000
	case star == 4:
		return 10000
	case star >= 5:
		return 50000
	default:
		return 0
	}
}

// ForgeShardToken returns the crystal fragment token granted when forging a fodder bot.
// 1-star fodder returns no shards.
// Regular fodder bots return next-star bot crystal shards (2★->3★, 3★->4★, 4★->5★).
// Sharkticon fodder returns sharkticon crystal shards (2★->3★, 3★->4★), and 4★ sharkticons
// fed into 5★ bots cap at 4★ sharkticon shards (since 5★ sharkticons cannot be forged).
func ForgeShardToken(star int, isShark bool) string {
	if star <= 1 {
		return ""
	}
	if isShark {
		if star == 2 {
			return "crystal_3star_shark"
		}
		return "crystal_4star_shark"
	}
	return dupeShardToken(star)
}

func dupeShardToken(star int) string {
	switch {
	case star == 2:
		return "crystal_3star_bot"
	case star == 3:
		return "crystal_4star_bot"
	case star >= 4:
		return "crystal_5star_bot"
	default:
		return ""
	}
}

func dupeShardCount(star int) int {
	switch {
	case star == 2:
		return 100
	case star == 3:
		return 100
	case star >= 4:
		return 500
	default:
		return 0
	}
}

func (e *Engine) dupeOreItemsAndShown(bid string) ([]string, []map[string]any) {
	cls := e.EvoClassName(e.LookupRoster(bid).Klass)
	star := e.LookupRoster(bid).Star
	var items []string
	var shown []map[string]any
	add := func(tier, count int) {
		id := "ore_" + cls + "_t" + strconv.Itoa(tier)
		shown = append(shown, prizeObj("ebp", id, count))
		for i := 0; i < count; i++ {
			items = append(items, id)
		}
	}
	switch {
	case star == 2:
		add(2, 3)
		add(1, 3)
	case star == 3:
		add(4, 1)
		add(3, 2)
		add(2, 1)
	case star == 4:
		add(5, 1)
		add(4, 4)
	case star >= 5:
		add(5, 2)
		add(4, 3)
		add(3, 3)
	default:
		add(1, 1)
	}
	return items, shown
}

func (e *Engine) GachaPick(st *store.Store, token, payment string, spins int, rolls []int) map[string]any {
	box, ok := e.findBox(token)
	if !ok || payment != "token" {
		return map[string]any{"error": "ID_ERROR_GACHA_UNKNOWN_BOX", "result": nil}
	}
	if spins < 1 || spins > 10 || e.TokenCount(st, token) < spins {
		return map[string]any{"error": "ID_ERROR_GACHA_CANT_AFFORD", "result": nil}
	}
	if len(rolls) < spins {
		rng := rand.New(rand.NewSource(time.Now().UnixNano()))
		rolls = make([]int, spins)
		for i := range rolls {
			// Lower two digits (0..99) roll star tier; upper digits independently roll bot index.
			rolls[i] = (rng.Intn(10000)+1)*100 + rng.Intn(100)
		}
	}

	shown := make([]map[string]any, 0, spins*4)
	gained := make([]string, 0, spins*4)
	unlocked := make([]string, 0)
	duped := make([]string, 0)
	goldGain, chipsGain, s3, s4, s5 := 0, 0, 0, 0, 0

	for i := 0; i < spins; i++ {
		roll := rolls[i]
		kind := box.Prizes
		if kind == "bot" || isTieredBotKind(kind) {
			effKind := kind
			if kind == "bot" && !e.IsMuseum {
				effKind = "bot_premium"
			}
			var bid string
			if effKind == "bot" {
				bid = e.botPick(st, roll)
			} else {
				bid = e.tieredBotPick(effKind, roll)
			}

			isNew := false
			if isTieredBotKind(effKind) {
				isNew = st.GrantOwnedBot(ProgressionStarterBots(), bid)
			} else if effKind == "bot" && containsStr(e.LockedBots(st), bid) {
				_ = st.UnlockBot(bid)
				if !e.IsMuseum {
					st.GrantOwnedBot(ProgressionStarterBots(), bid)
				}
				isNew = true
			}

			if isNew {
				if !e.IsMuseum {
					_ = st.DeleteHeroProgress([]string{bid})
					_ = st.DeleteForgeState([]string{bid})
				}
				shown = append(shown, prizeObj("hero", bid, 1))
				unlocked = append(unlocked, bid)
			} else if e.IsMuseum {
				spk := "spark_" + e.EvoClassName(e.LookupRoster(bid).Klass) + "_t1"
				shown = append(shown, prizeObj("skl", bid, 1))
				gained = append(gained, spk)
			} else {
				prevSig, currSig := e.awakenOrLevelSig(st, bid)
				star := e.LookupRoster(bid).Star
				skl := prizeObj("skl", bid, 1)
				if currSig > 0 {
					skl["extraData"] = map[string]any{"prev": prevSig, "curr": currSig}
					if !containsStr(duped, bid) {
						duped = append(duped, bid)
					}
				}
				shown = append(shown, skl)
				ores, oreShown := e.dupeOreItemsAndShown(bid)
				gained = append(gained, ores...)
				shown = append(shown, oreShown...)
				if dg := dupeGold(star); dg > 0 {
					goldGain += dg
					shown = append(shown, prizeObj("res", "sc", dg))
				}
				if dc := dupeChips(star); dc > 0 {
					chipsGain += dc
					shown = append(shown, prizeObj("res", "generic_bot_chip", dc))
				}
				if sq := dupeShardCount(star); sq > 0 {
					shown = append(shown, prizeObj("gf", dupeShardToken(star), sq))
					switch {
					case star == 2:
						s3 += sq
					case star == 3:
						s4 += sq
					default:
						s5 += sq
					}
				}
			}
		} else {
			var ps []map[string]any
			if kind == "spark" {
				ps = sparkPrizes(roll)
			} else {
				ps = []map[string]any{orePrize(roll)}
			}
			for _, p := range ps {
				shown = append(shown, p)
				id, _ := p["n"].(string)
				q, _ := p["q"].(int)
				for k := 0; k < q; k++ {
					gained = append(gained, id)
				}
			}
		}
	}

	nextTok := e.TokenCount(st, token) - spins
	e.SetTokenCount(st, token, nextTok)

	// Persist gained evo items
	counts, wins := e.CurrentEvoCounts(st)
	for _, id := range gained {
		counts[id]++
	}
	_ = st.SaveEvoCounts(e.EvoItemIDs, counts, wins)

	async := make([]map[string]any, 0, 8)
	async = append(async, gachaAsync("token", []map[string]any{{"token": token, "count": nextTok}}))

	allProg := st.LoadAllHeroProgress()
	if len(unlocked) > 0 {
		hs := make([]map[string]any, 0, len(unlocked))
		for _, bid := range unlocked {
			hs = append(hs, e.BuildHeroEntryWithForge(st, bid, allProg))
		}
		async = append(async, map[string]any{
			"component": "BCGManager",
			"channel":   "",
			"message":   "heroes-updated",
			"payload": map[string]any{
				"result": map[string]any{
					"updates": map[string]any{"heroes": hs},
					"deletes": map[string]any{},
				},
			},
		})
	}
	if len(duped) > 0 {
		hs := make([]map[string]any, 0, len(duped))
		for _, bid := range duped {
			hs = append(hs, e.BuildHeroEntryWithForge(st, bid, allProg))
		}
		async = append(async, map[string]any{
			"component": "BCGManager",
			"channel":   "",
			"message":   "redeem-skl",
			"payload": map[string]any{
				"result": map[string]any{
					"updates": map[string]any{"heroes": hs},
					"deletes": map[string]any{},
				},
			},
		})
	}
	async = append(async, map[string]any{
		"component": "BCGManager",
		"channel":   "",
		"message":   "redeem-ebp",
		"payload": map[string]any{
			"result": map[string]any{
				"updates": map[string]any{"inventory": e.EvoInventoryJSON(st)},
				"deletes": map[string]any{},
			},
		},
	})

	resPayload := make([]map[string]any, 0, 2)
	if goldGain > 0 {
		afterG := st.AddPlayerGold(e.IsMuseum, goldGain)
		resPayload = append(resPayload, map[string]any{"resource": "sc", "balance": afterG, "max": 999999999})
	}
	if chipsGain > 0 {
		afterC := st.AddPvPCur(e.IsMuseum, chipsGain)
		resPayload = append(resPayload,
			map[string]any{"resource": "generic_bot_chip", "balance": afterC, "max": 999999999},
			map[string]any{"resource": "pvp-cur", "balance": afterC, "max": 999999999},
		)
		async = append(async, map[string]any{
			"component": "InventoryManager",
			"channel":   "",
			"message":   "update",
			"payload":   []map[string]any{{"item": "generic_bot_chip", "quantity": afterC}},
		})
	}
	if len(resPayload) > 0 {
		async = append(async, map[string]any{
			"component": "ResourcesManager",
			"channel":   "",
			"message":   "update",
			"payload":   resPayload,
		})
	}

	fragChanges := make([]map[string]any, 0, 3)
	if s3 > 0 {
		fragChanges = append(fragChanges, map[string]any{"token": "crystal_3star_bot", "count": e.AddFragmentCount(st, "crystal_3star_bot", s3)})
	}
	if s4 > 0 {
		fragChanges = append(fragChanges, map[string]any{"token": "crystal_4star_bot", "count": e.AddFragmentCount(st, "crystal_4star_bot", s4)})
	}
	if s5 > 0 {
		fragChanges = append(fragChanges, map[string]any{"token": "crystal_5star_bot", "count": e.AddFragmentCount(st, "crystal_5star_bot", s5)})
	}
	if len(fragChanges) > 0 {
		async = append(async, gachaAsync("fragment", fragChanges))
	}

	return map[string]any{
		"error": nil,
		"result": map[string]any{
			"items":     shown,
			"spins":     spins,
			"softToPay": 0,
			"xpToGive":  0,
		},
		"async": async,
	}
}

// --- GameStore & Inventory ---

func shardCostForToken(tok string) int {
	if tok == "crystal_5star_bot" {
		return 10000
	}
	return 2000
}

func gachaShardStoreItem(tok, label string) map[string]any {
	cost := shardCostForToken(tok)
	return map[string]any{
		"n": tok,
		"t": label,
		"d": "集齐 " + strconv.Itoa(cost) + " 碎片兑换 1 颗水晶。",
		"r": []map[string]any{{"t": "gs", "n": tok, "q": 1}},
		"p": []map[string]any{
			{
				"version_id": "offline-1",
				"si":         "gacha",
				"pi":         "shard_" + tok,
				"b":          []map[string]any{{"t": "gf", "n": tok, "q": cost}},
			},
		},
	}
}

type botShopOffering struct {
	Token string
	Price int
}

var allBotShopOfferings = []botShopOffering{
	{Token: "crystal_class_brawler", Price: 3000},
	{Token: "crystal_class_demolition", Price: 3000},
	{Token: "crystal_class_scout", Price: 3000},
	{Token: "crystal_class_tactician", Price: 3000},
	{Token: "crystal_class_tech", Price: 3000},
	{Token: "crystal_class_warrior", Price: 3000},
	{Token: "crystal_era_beast_wars", Price: 3500},
	{Token: "crystal_era_generation", Price: 2500},
	{Token: "crystal_era_cinematic", Price: 3500},
}

func botShopPrice(tok string) (int, bool) {
	for _, o := range allBotShopOfferings {
		if o.Token == tok {
			return o.Price, true
		}
	}
	return 0, false
}

func rotatingBotShopOfferings(wd time.Weekday) []botShopOffering {
	switch wd {
	case time.Monday:
		return []botShopOffering{{Token: "crystal_class_brawler", Price: 3000}, {Token: "crystal_era_beast_wars", Price: 3500}}
	case time.Tuesday:
		return []botShopOffering{{Token: "crystal_class_demolition", Price: 3000}, {Token: "crystal_era_generation", Price: 2500}}
	case time.Wednesday:
		return []botShopOffering{{Token: "crystal_class_scout", Price: 3000}, {Token: "crystal_era_cinematic", Price: 3500}}
	case time.Thursday:
		return []botShopOffering{{Token: "crystal_class_tactician", Price: 3000}, {Token: "crystal_era_beast_wars", Price: 3500}}
	case time.Friday:
		return []botShopOffering{{Token: "crystal_class_tech", Price: 3000}, {Token: "crystal_era_generation", Price: 2500}}
	case time.Saturday:
		return []botShopOffering{{Token: "crystal_class_warrior", Price: 3000}, {Token: "crystal_era_cinematic", Price: 3500}}
	default: // Sunday: all 6 classes + all 3 eras open
		return allBotShopOfferings
	}
}

func (e *Engine) botShopStoreItems() []map[string]any {
	offerings := rotatingBotShopOfferings(time.Now().Weekday())
	out := make([]map[string]any, 0, len(offerings))
	for _, off := range offerings {
		box, ok := e.findBox(off.Token)
		if !ok {
			continue
		}
		img := e.boxTokenImage(box.Prizes)
		out = append(out, map[string]any{
			"n": box.Token,
			"t": box.Label,
			"d": box.Desc,
			"i": img,
			"r": []map[string]any{{"t": "gs", "n": box.Token, "q": 1}},
			"p": []map[string]any{
				{
					"version_id": "offline-1",
					"si":         "bot_shop",
					"pi":         "botchip_" + box.Token,
					"t":          []string{"shld"},
					"b":          []map[string]any{{"t": "res", "n": "generic_bot_chip", "q": off.Price}},
				},
			},
		})
	}
	return out
}

func (e *Engine) GameStoreData() map[string]any {
	cons := []map[string]any{
		{"n": "repair_kit", "t": "修复套件", "d": "为一名机器人恢复 30% 生命值。", "i": "redeemers/icon_Repair_T2", "r": []map[string]any{{"t": "hth", "q": 30}}, "use_pve": true},
		{"n": "team_repair_kit", "t": "小队修复套件", "d": "为全队机器人恢复 20% 生命值。", "i": "redeemers/icon_RepairGroup_T2", "r": []map[string]any{{"t": "hth", "q": 20}}, "use_pve": true},
		{"n": "revive_kit", "t": "复活套件", "d": "以 50% 生命值复活一名被击倒的机器人。", "i": "redeemers/icon_Revive_T2", "r": []map[string]any{{"t": "rvv", "q": 50}}, "use_pve": true},
		{"n": "generic_awaken_2s", "t": "2星通用觉醒程序", "d": "使一名未觉醒的 2 星机器人觉醒并开启 1 级招牌能力。", "i": "redeemers/icon_awaken_generic", "use_inv_scr": true, "use_on_hero": true, "use_single": true, "sig_state": "d", "h_tags": "2", "r": []map[string]any{{"t": "awk", "q": 1}}},
		{"n": "generic_awaken_3s", "t": "3星通用觉醒程序", "d": "使一名未觉醒的 3 星机器人觉醒并开启 1 级招牌能力。", "i": "redeemers/icon_awaken_generic", "use_inv_scr": true, "use_on_hero": true, "use_single": true, "sig_state": "d", "h_tags": "3", "r": []map[string]any{{"t": "awk", "q": 1}}},
		{"n": "generic_awaken_4s", "t": "4星通用觉醒程序", "d": "使一名未觉醒的 4 星机器人觉醒并开启 1 级招牌能力。", "i": "redeemers/icon_awaken_generic", "use_inv_scr": true, "use_on_hero": true, "use_single": true, "sig_state": "d", "h_tags": "4", "r": []map[string]any{{"t": "awk", "q": 1}}},
		{"n": "generic_sig_2s", "t": "2星通用招牌升级程序", "d": "使一名已觉醒的 2 星机器人招牌等级 +1。", "i": "redeemers/icon_signature_generic", "use_inv_scr": true, "use_on_hero": true, "sig_state": "a", "h_tags": "2", "r": []map[string]any{{"t": "skl", "q": 1}}},
		{"n": "generic_sig_3s", "t": "3星通用招牌升级程序", "d": "使一名已觉醒的 3 星机器人招牌等级 +1。", "i": "redeemers/icon_signature_generic", "use_inv_scr": true, "use_on_hero": true, "sig_state": "a", "h_tags": "3", "r": []map[string]any{{"t": "skl", "q": 1}}},
		{"n": "generic_sig_4s", "t": "4星通用招牌升级程序", "d": "使一名已觉醒的 4 星机器人招牌等级 +1。", "i": "redeemers/icon_signature_generic", "use_inv_scr": true, "use_on_hero": true, "sig_state": "a", "h_tags": "4", "r": []map[string]any{{"t": "skl", "q": 1}}},
		{"n": "generic_bot_chip", "t": "机器人货币", "d": "开启重复机器人水晶或完成故事任务获得，可在商店“机器人”分页兑换每日轮换的 3~4 星定向水晶。", "i": "redeemers/generic_bot_chip", "r": []map[string]any{{"t": "res", "n": "generic_bot_chip", "q": 1}}},
		{"n": "xp_boost_t1", "t": "1阶经验值强化", "d": "60 分钟内战斗获得的指挥官经验 +40%。", "i": "redeemers/icon_xpb1", "r": []map[string]any{{"t": "buff", "n": "buff_xp_boost_t1", "q": 1}}, "use_pve": true},
		{"n": "xp_boost_t2", "t": "2阶经验值强化", "d": "60 分钟内战斗获得的指挥官经验 +50%。", "i": "redeemers/icon_xpb2", "r": []map[string]any{{"t": "buff", "n": "buff_xp_boost_t2", "q": 1}}, "use_pve": true},
		{"n": "xp_boost_t3", "t": "3阶经验值强化", "d": "60 分钟内战斗获得的指挥官经验 +100%。", "i": "redeemers/icon_xpb3", "r": []map[string]any{{"t": "buff", "n": "buff_xp_boost_t3", "q": 1}}, "use_pve": true},
		{
			"n": "mastery_core_tier1", "t": "1阶精通核心", "d": "用于解锁或升级 1 阶精通天赋技能。", "i": "redeemers/mastery_core_tier1",
			"r": []map[string]any{{"t": "itm", "n": "mastery_core_tier1", "q": 1}},
			"p": []map[string]any{{"version_id": "offline-1", "si": "mastery", "pi": "mastery_core_tier1", "b": []map[string]any{{"t": "res", "n": "hc", "q": 75}}}},
		},
		{
			"n": "mastery_core_tier2", "t": "2阶精通核心", "d": "用于解锁或升级 2 阶精通天赋技能。", "i": "redeemers/mastery_core_tier2",
			"r": []map[string]any{{"t": "itm", "n": "mastery_core_tier2", "q": 1}},
			"p": []map[string]any{{"version_id": "offline-1", "si": "mastery", "pi": "mastery_core_tier2", "b": []map[string]any{{"t": "res", "n": "hc", "q": 350}}}},
		},
		{
			"n": "objectives_refresh_away", "t": "刷新外派任务", "d": "免费刷新当前未开始的外派任务列表。", "i": "redeemers/icon_hc",
			"r": []map[string]any{{"t": "itm", "n": "objectives_refresh_away", "q": 1}},
			"p": []map[string]any{{"version_id": "offline-1", "si": "away_refresh", "pi": "objectives_refresh_away", "b": []map[string]any{{"t": "res", "n": "hc", "q": 0}}}},
		},
	}
	items := map[string]any{"consumable": cons}
	tags := []any{}
	if !e.IsMuseum {
		gachaItems := []map[string]any{
			gachaShardStoreItem("crystal_3star_bot", "3星机器人水晶"),
			gachaShardStoreItem("crystal_4star_bot", "4星机器人水晶"),
			gachaShardStoreItem("crystal_5star_bot", "5星机器人水晶"),
			gachaShardStoreItem("crystal_2star_shark", "2星饿鲨水晶"),
			gachaShardStoreItem("crystal_3star_shark", "3星饿鲨水晶"),
			gachaShardStoreItem("crystal_4star_shark", "4星饿鲨水晶"),
		}
		gachaItems = append(gachaItems, e.botShopStoreItems()...)
		items["gacha"] = gachaItems
		tags = append(tags, map[string]any{"name": "shld", "desc": "机器人"})
	}
	return map[string]any{
		"version_id": "offline-1",
		"cdn":        "",
		"tags":       tags,
		"curves":     []any{},
		"items":      items,
		"setIdMap": map[string]any{
			"away_refresh": "away_refresh",
			"mastery":      "mastery",
			"bot_shop":     "bot_shop",
			"gacha":        "gacha",
		},
	}
}

func levelForXP(xp int) int {
	lvl := 1
	for lvl < 60 && xp >= 50*(lvl+1)*lvl {
		lvl++
	}
	return lvl
}

func (e *Engine) InventoryJSON(st *store.Store) map[string]any {
	unlocked := 0
	if !e.IsMuseum && levelForXP(st.PlayerXP(false)) >= 2 {
		unlocked = 1
	}
	return map[string]any{
		"repair_kit":                    st.InventoryCount("repair_kit"),
		"team_repair_kit":               st.InventoryCount("team_repair_kit"),
		"revive_kit":                    st.InventoryCount("revive_kit"),
		"generic_awaken_2s":             st.InventoryCount("generic_awaken_2s"),
		"generic_awaken_3s":             st.InventoryCount("generic_awaken_3s"),
		"generic_awaken_4s":             st.InventoryCount("generic_awaken_4s"),
		"generic_sig_2s":                st.InventoryCount("generic_sig_2s"),
		"generic_sig_3s":                st.InventoryCount("generic_sig_3s"),
		"generic_sig_4s":                st.InventoryCount("generic_sig_4s"),
		"mastery_core_tier1":            st.InventoryCount("mastery_core_tier1"),
		"mastery_core_tier2":            st.InventoryCount("mastery_core_tier2"),
		"xp_boost_t1":                   st.InventoryCount("xp_boost_t1"),
		"xp_boost_t2":                   st.InventoryCount("xp_boost_t2"),
		"xp_boost_t3":                   st.InventoryCount("xp_boost_t3"),
		"generic_bot_chip":              st.PvPCur(e.IsMuseum),
		"alliance_join_entitlement":     unlocked,
		"alliance_creation_entitlement": unlocked,
	}
}

func (e *Engine) BuyGameStore(st *store.Store, pricingID string, qty int) map[string]any {
	if qty < 1 {
		qty = 1
	}
	if pricingID == "objectives_refresh_away" {
		_ = e.EnsureAwayState(st, time.Now().Unix(), true)
		return map[string]any{
			"error": nil,
			"result": map[string]any{
				"redeemers": []map[string]any{{"t": "itm", "n": "objectives_refresh_away", "q": 1}},
			},
			"async": []map[string]any{
				objectivesRefreshAsync(),
			},
		}
	}
	if pricingID == "mastery_core_tier1" || pricingID == "mastery_core_tier2" {
		unitHC := 75
		if pricingID == "mastery_core_tier2" {
			unitHC = 350
		}
		totalHC := unitHC * qty
		if !e.IsMuseum && st.PlayerHC(false) < totalHC {
			return map[string]any{"error": "nsf", "result": nil}
		}
		afterHC := st.AddPlayerHC(e.IsMuseum, -totalHC)
		_ = st.UpdateInventoryCount(pricingID, qty)
		return map[string]any{
			"error": nil,
			"result": map[string]any{
				"redeemers": []map[string]any{{"t": "itm", "n": pricingID, "q": qty}},
			},
			"async": []map[string]any{
				{
					"component": "ResourcesManager",
					"channel":   "",
					"message":   "update",
					"payload":   []map[string]any{{"resource": "hc", "balance": afterHC, "max": 999999999}},
				},
				{
					"component": "InventoryManager",
					"channel":   "",
					"message":   "update",
					"payload":   []map[string]any{{"item": pricingID, "quantity": st.InventoryCount(pricingID)}},
				},
			},
		}
	}
	if strings.HasPrefix(pricingID, "botchip_") {
		tok := strings.TrimPrefix(pricingID, "botchip_")
		unitPrice, ok := botShopPrice(tok)
		if !ok {
			return map[string]any{"error": "invalid", "result": nil}
		}
		totalCost := unitPrice * qty
		if st.PvPCur(e.IsMuseum) < totalCost {
			return map[string]any{"error": "nsf", "result": nil}
		}
		afterChips := st.AddPvPCur(e.IsMuseum, -totalCost)
		nextTok := e.TokenCount(st, tok) + qty
		e.SetTokenCount(st, tok, nextTok)
		return map[string]any{
			"error": nil,
			"result": map[string]any{
				"redeemers": []map[string]any{{"t": "gs", "n": tok, "q": qty}},
			},
			"async": []map[string]any{
				gachaAsync("token", []map[string]any{{"token": tok, "count": nextTok}}),
				{
					"component": "ResourcesManager",
					"channel":   "",
					"message":   "update",
					"payload": []map[string]any{
						{"resource": "generic_bot_chip", "balance": afterChips, "max": 999999999},
						{"resource": "pvp-cur", "balance": afterChips, "max": 999999999},
					},
				},
				{
					"component": "InventoryManager",
					"channel":   "",
					"message":   "update",
					"payload":   []map[string]any{{"item": "generic_bot_chip", "quantity": afterChips}},
				},
			},
		}
	}
	var tok string
	switch pricingID {
	case "shard_crystal_3star_bot":
		tok = "crystal_3star_bot"
	case "shard_crystal_4star_bot":
		tok = "crystal_4star_bot"
	case "shard_crystal_5star_bot":
		tok = "crystal_5star_bot"
	case "shard_crystal_2star_shark":
		tok = "crystal_2star_shark"
	case "shard_crystal_3star_shark":
		tok = "crystal_3star_shark"
	case "shard_crystal_4star_shark":
		tok = "crystal_4star_shark"
	default:
		return map[string]any{"error": "invalid", "result": nil}
	}
	cost := shardCostForToken(tok) * qty
	if e.FragmentCount(st, tok) < cost {
		return map[string]any{"error": "nsf", "result": nil}
	}
	nextFrag := e.AddFragmentCount(st, tok, -cost)
	nextTok := e.TokenCount(st, tok) + qty
	e.SetTokenCount(st, tok, nextTok)
	return map[string]any{
		"error": nil,
		"result": map[string]any{
			"redeemers": []map[string]any{{"t": "gs", "n": tok, "q": qty}},
		},
		"async": []map[string]any{
			gachaAsync("token", []map[string]any{{"token": tok, "count": nextTok}}),
			gachaAsync("fragment", []map[string]any{{"token": tok, "count": nextFrag}}),
		},
	}
}

func normalizeConsumableName(name string) string {
	switch name {
	case "Repair Kit", "repair_kit":
		return "repair_kit"
	case "Team Repair Kit", "team_repair_kit":
		return "team_repair_kit"
	case "Revive", "revive_kit":
		return "revive_kit"
	default:
		return ""
	}
}

func (e *Engine) QuestTeamDataEnvelope(st *store.Store, qid string) map[string]any {
	allProg := st.LoadAllHeroProgress()
	heroHPs := st.LoadQuestHeroHPs()
	bids := e.ResolveTeam(st.GetSavedQuestTeam())
	hMap := make(map[string]any, len(bids))
	for _, bid := range bids {
		h := e.BuildHeroEntryWithForge(st, bid, allProg)
		hp := 1.0
		if !e.IsMuseum {
			if saved, ok := heroHPs[bid]; ok {
				hp = saved
			}
		}
		h["hp"] = hp
		hMap[bid] = h
	}
	healed := map[string]any{
		"aid":    qid + "-0",
		"type":   "pve",
		"modes":  []string{"PvE"},
		"heroes": hMap,
		"expire": 0,
	}
	out := make(map[string]any, len(healed)+1)
	for k, v := range healed {
		out[k] = v
	}
	out["updates"] = map[string]any{"activeTeams": []map[string]any{healed}}
	return out
}

func isProgramItem(name string) bool {
	switch name {
	case "generic_awaken_2s", "generic_awaken_3s", "generic_awaken_4s", "generic_sig_2s", "generic_sig_3s", "generic_sig_4s":
		return true
	default:
		return false
	}
}

func (e *Engine) useHeroProgram(st *store.Store, item, bid string, qty int) map[string]any {
	if bid == "" || qty <= 0 || !containsStr(e.OwnedBots(st), bid) {
		return map[string]any{"error": "invalid", "result": nil}
	}
	if st.InventoryCount(item) < qty {
		return map[string]any{"error": "nsf", "result": nil}
	}
	entry := e.LookupRoster(bid)
	wantStar := 3
	if strings.HasSuffix(item, "_2s") {
		wantStar = 2
	} else if strings.HasSuffix(item, "_4s") {
		wantStar = 4
	}
	if entry.Star != wantStar {
		return map[string]any{"error": "wrong_star", "result": nil}
	}
	allProg := st.LoadAllHeroProgress()
	prog, ok := allProg[bid]
	if !ok {
		prog = store.HeroProgress{Rank: 1, Level: 1, XP: 0, SigLvl: 0}
	}
	eff := "awk"
	used := qty
	if strings.HasPrefix(item, "generic_awaken_") {
		if prog.SigLvl > 0 || qty != 1 {
			return map[string]any{"error": "already_awakened", "result": nil}
		}
		prog.SigLvl = 1
		used = 1
	} else {
		eff = "skl"
		if prog.SigLvl <= 0 || prog.SigLvl >= 100 {
			return map[string]any{"error": "not_awakened_or_max", "result": nil}
		}
		room := 100 - prog.SigLvl
		if used > room {
			used = room
		}
		prog.SigLvl += used
	}
	_ = st.UpdateInventoryCount(item, -used)
	_ = st.SaveHeroProgress(bid, prog.Rank, prog.Level, prog.XP, prog.SigLvl)
	allProg = st.LoadAllHeroProgress()
	uh := e.BuildHeroEntryWithForge(st, bid, allProg)
	e.AttachUIProfile(uh)
	return map[string]any{
		"error": nil,
		"result": map[string]any{
			"redeemers": []map[string]any{{"t": eff, "q": used}},
			"sig_lvl":   prog.SigLvl,
			"updates":   map[string]any{"heroes": []map[string]any{uh}},
		},
		"async": []map[string]any{
			{
				"component": "InventoryManager",
				"channel":   "",
				"message":   "update",
				"payload":   []map[string]any{{"item": item, "quantity": st.InventoryCount(item)}},
			},
			{
				"component": "BCGManager",
				"channel":   "",
				"message":   "heroes-updated",
				"payload":   map[string]any{"result": map[string]any{"updates": map[string]any{"heroes": []map[string]any{uh}}, "deletes": map[string]any{}}},
			},
		},
	}
}

func (e *Engine) UseGameStore(st *store.Store, itemNames []string, bid string, questUse bool) map[string]any {
	qty := len(itemNames)
	if qty <= 0 || qty > 999 {
		return map[string]any{"error": "invalid", "result": nil}
	}
	rawItem := strings.TrimSpace(itemNames[0])
	if _, ok := XPBoostSpecs[rawItem]; ok {
		return e.UseXPBoost(st, rawItem)
	}
	if isProgramItem(rawItem) {
		return e.useHeroProgram(st, rawItem, bid, qty)
	}
	item := normalizeConsumableName(itemNames[0])
	if item == "" {
		return map[string]any{"error": "invalid", "result": nil}
	}
	for _, n := range itemNames {
		if normalizeConsumableName(n) != item {
			return map[string]any{"error": "invalid", "result": nil}
		}
	}
	if (bid == "" && item != "team_repair_kit") || (item == "revive_kit" && qty != 1) {
		return map[string]any{"error": "invalid", "result": nil}
	}
	if st.InventoryCount(item) < qty {
		return map[string]any{"error": "nsf", "result": nil}
	}

	_ = st.UpdateInventoryCount(item, -qty)
	if !e.IsMuseum {
		heroHPs := st.LoadQuestHeroHPs()
		getHP := func(b string) float64 {
			if v, ok := heroHPs[b]; ok {
				return v
			}
			return 1.0
		}
		switch item {
		case "revive_kit":
			_ = st.SetQuestHeroHP(bid, 0.50)
		case "repair_kit":
			if cur := getHP(bid); cur > 0.0 {
				next := cur + 0.30*float64(qty)
				if next > 1.0 {
					next = 1.0
				}
				_ = st.SetQuestHeroHP(bid, next)
			}
		case "team_repair_kit":
			for _, m := range e.ResolveTeam(st.GetSavedQuestTeam()) {
				if cur := getHP(m); cur > 0.0 {
					next := cur + 0.20*float64(qty)
					if next > 1.0 {
						next = 1.0
					}
					_ = st.SetQuestHeroHP(m, next)
				}
			}
		}
	}

	eff, amt := "hth", 30
	if item == "team_repair_kit" {
		amt = 20
	} else if item == "revive_kit" {
		eff, amt = "rvv", 50
	}
	res := map[string]any{
		"redeemers": []map[string]any{{"t": eff, "q": amt * qty}},
	}
	if questUse {
		res["success"] = true
		res["usedConsumableCount"] = qty
	}

	invUpdate := map[string]any{
		"component": "InventoryManager",
		"channel":   "",
		"message":   "update",
		"payload":   []map[string]any{{"item": item, "quantity": st.InventoryCount(item)}},
	}
	async := []map[string]any{invUpdate}
	if activeQID := st.LoadState().ActiveQID; activeQID != "" {
		bcgMsg := "redeem-hth"
		if item == "revive_kit" {
			bcgMsg = "redeem-rvv"
		}
		async = append(async, map[string]any{
			"component": "BCGManager",
			"channel":   "",
			"message":   bcgMsg,
			"payload": map[string]any{
				"result": e.QuestTeamDataEnvelope(st, activeQID),
			},
		})
	}
	return map[string]any{
		"error":  nil,
		"result": res,
		"async":  async,
	}
}

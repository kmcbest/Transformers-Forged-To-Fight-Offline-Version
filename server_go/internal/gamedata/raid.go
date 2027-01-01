package gamedata

import (
	"fmt"
	"math/rand"
	"os"
	"sort"
	"strconv"
	"strings"
	"time"

	"tftf-server/internal/store"
)

const RaidSeconds = 1800

type RaidDefender struct {
	Key   string
	Level int
}

type RaidRelic struct {
	Key     string
	ModelID string
}

type RaidNPC struct {
	UID       int
	Name      string
	Power     int
	Defenders []RaidDefender
	Relics    []RaidRelic
}

func RaidNPCs() []RaidNPC {
	return []RaidNPC{
		{
			UID:   -1,
			Name:  "Scrap Yard Crew",
			Power: 1800,
			Defenders: []RaidDefender{
				{Key: "kickback_gs_kabam", Level: 8},
				{Key: "nemesisprime_gs_voyager2015", Level: 9},
			},
		},
		{
			UID:   -2,
			Name:  "Iron Foundry",
			Power: 2600,
			Defenders: []RaidDefender{
				{Key: "sharkticon_gs_demolition", Level: 11},
				{Key: "soundwave_gs", Level: 12},
				{Key: "cyclonus_gs_uw06", Level: 13},
			},
		},
		{
			UID:   -3,
			Name:  "Nexus Outpost",
			Power: 3400,
			Defenders: []RaidDefender{
				{Key: "bludgeon_gs_rd20", Level: 14},
				{Key: "necrotronus_gs_kabam", Level: 16},
			},
		},
	}
}

func RaidValidNPC(index int) bool {
	return index >= 0 && index < len(RaidNPCs())
}

func RaidNPCAt(index int) RaidNPC {
	npcs := RaidNPCs()
	if index >= 0 && index < len(npcs) {
		return npcs[index]
	}
	return RaidNPC{UID: -1, Name: "", Power: 0, Defenders: []RaidDefender{}}
}

func (e *Engine) BotRating(bid string, level int) int {
	entry := e.LookupRoster(bid)
	var stats Stats
	if e.IsMuseum {
		stats = e.StatAt(bid, entry.Star, 6, 60, 100)
	} else if bid == "nemesisprime_gs_voyager2015" {
		if level >= 61 {
			stats = Stats{HP: 10500, Atk: 800}
		} else {
			l := level
			if l < 1 {
				l = 1
			}
			factor := 1.0 + float64(l-1)*0.025
			stats = Stats{HP: int(10500.0 * factor), Atk: int(800.0 * factor)}
		}
	} else {
		stats = e.StatAt(bid, entry.Star, 1, level, 0)
	}
	return CalcRatingParts(stats.HP, stats.Atk, 100).Rating
}

func DisplayName(bid string) string {
	canonical := BaseBID(bid)
	if canonical == "deadend_gs_deluxe2015" {
		return "Dead End"
	}
	parts := strings.Split(canonical, "_")
	token := ""
	if len(parts) > 0 {
		token = parts[0]
	}
	if token == "fte" && len(parts) > 1 {
		token = parts[1]
	}
	if len(token) == 0 {
		return ""
	}
	return strings.ToUpper(token[:1]) + token[1:]
}

var allowedArenaLevels = []string{"chicago", "hongkong", "karnak", "mine", "rust"}

// PickRandomArena selects one arena uniformly at random from allowedArenaLevels (1-of-N).
func PickRandomArena() string {
	return allowedArenaLevels[rand.Intn(len(allowedArenaLevels))]
}

// SanitizeArenaMap validates arena map names and deterministically assigns a valid
// arena from the N-map pool when empty or unknown.
func SanitizeArenaMap(name string, seed int) string {
	n := strings.ToLower(strings.TrimSpace(name))
	switch n {
	case "chicago", "hongkong", "karnak", "mine", "rust":
		return n
	default:
		if seed < 0 {
			seed = -seed
		}
		return allowedArenaLevels[seed%len(allowedArenaLevels)]
	}
}

func arenaLevel() string {
	lvl := strings.ToLower(strings.TrimSpace(os.Getenv("TFTF_ARENA_LEVEL")))
	switch lvl {
	case "chicago", "hongkong", "karnak", "mine", "rust":
		return lvl
	default:
		return "chicago"
	}
}

func arenaTodIndex() int {
	raw := os.Getenv("TFTF_ARENA_TOD")
	if v, err := strconv.Atoi(raw); err == nil && v >= 0 && v <= 2 {
		return v
	}
	return 0
}

func (e *Engine) BuildQuestEnemyFor(mapOverride string, todIndex int, key string, isFinalBoss bool) map[string]any {
	selectedMap := mapOverride
	if selectedMap == "" {
		selectedMap = strings.ToLower(strings.TrimSpace(os.Getenv("TFTF_ARENA_LEVEL")))
	}
	if selectedMap == "" {
		selectedMap = PickRandomArena()
	} else {
		selectedMap = SanitizeArenaMap(selectedMap, len(key))
	}
	selectedTod := todIndex
	if selectedTod < 0 {
		selectedTod = arenaTodIndex()
	}
	lvl := 36
	ai := "Hardish"
	if isFinalBoss {
		lvl = 61
		ai = "Hard"
	}
	return map[string]any{
		"key":              key,
		"character":        key,
		"entityType":       "boss",
		"parentEntityType": "boss",
		"isFinalBoss":      isFinalBoss,
		"characters":       []any{key},
		"rank":             1,
		"level":            lvl,
		"sig_lvl":          0,
		"flvl":             0,
		"aiType":           0,
		"aiString":         ai,
		"aiPer":            BotAIPersonality(key),
		"mapOverride":      selectedMap,
		"todIndex":         selectedTod,
	}
}

func rvec(x, y int) map[string]any {
	return map[string]any{"x": x, "y": y}
}

func rtext(m map[string]any, key, fallback string) string {
	if m == nil {
		return fallback
	}
	if s, ok := m[key].(string); ok {
		return s
	}
	return fallback
}

func rint(m map[string]any, key string, fallback int) int {
	if m == nil {
		return fallback
	}
	return jsonInt(m[key], fallback)
}

func rint64(m map[string]any, key string, fallback int64) int64 {
	if m == nil {
		return fallback
	}
	switch n := m[key].(type) {
	case int:
		return int64(n)
	case int64:
		return n
	case float64:
		return int64(n)
	default:
		return fallback
	}
}

func rfloat(m map[string]any, key string, fallback float64) float64 {
	if m == nil {
		return fallback
	}
	return jsonFloat(m[key], fallback)
}

func rbool(m map[string]any, key string, fallback bool) bool {
	if m == nil {
		return fallback
	}
	if b, ok := m[key].(bool); ok {
		return b
	}
	return fallback
}

func robj(m map[string]any, key string) map[string]any {
	if m == nil {
		return map[string]any{}
	}
	if o, ok := m[key].(map[string]any); ok && o != nil {
		return o
	}
	return map[string]any{}
}

func rlist(m map[string]any, key string) []any {
	if m == nil {
		return []any{}
	}
	if l, ok := m[key].([]any); ok && l != nil {
		return l
	}
	return []any{}
}

func rtexts(m map[string]any, key string) []string {
	items := rlist(m, key)
	out := make([]string, 0, len(items))
	for _, it := range items {
		if s, ok := it.(string); ok {
			out = append(out, s)
		}
	}
	return out
}

func toAnyStrings(items []string) []any {
	out := make([]any, len(items))
	for i, s := range items {
		out[i] = s
	}
	return out
}

func defenderAt(npc RaidNPC, index int) RaidDefender {
	if index >= 0 && index < len(npc.Defenders) {
		return npc.Defenders[index]
	}
	return RaidDefender{Key: "", Level: 1}
}

func (e *Engine) RaidSnapshotOpponent(snapshot map[string]any) RaidNPC {
	items := rlist(snapshot, "defenders")
	defenders := make([]RaidDefender, 0, len(items))
	power := 0
	for _, raw := range items {
		m, ok := raw.(map[string]any)
		if !ok {
			continue
		}
		key := rtext(m, "key", "")
		lvl := rint(m, "level", 1)
		defenders = append(defenders, RaidDefender{Key: key, Level: lvl})
		power += e.BotRating(key, lvl)
	}
	uid, _ := strconv.Atoi(rtext(snapshot, "uid", "0"))
	relicItems := rlist(snapshot, "relics")
	relics := make([]RaidRelic, 0, len(relicItems))
	for _, raw := range relicItems {
		m, ok := raw.(map[string]any)
		if !ok {
			continue
		}
		rk := rtext(m, "key", "")
		rm := rtext(m, "modelId", "")
		if rk != "" {
			if rm == "" {
				rm = rk
			}
			relics = append(relics, RaidRelic{Key: rk, ModelID: rm})
		}
	}
	return RaidNPC{
		UID:       uid,
		Name:      rtext(snapshot, "name", "Commander"),
		Power:     power,
		Defenders: defenders,
		Relics:    relics,
	}
}

func (e *Engine) activeRaid(state map[string]any) (map[string]any, bool) {
	if state == nil {
		return nil, false
	}
	if a, ok := state["active"].(map[string]any); ok && a != nil {
		return a, true
	}
	return nil, false
}

func (e *Engine) RaidHasActive(state map[string]any) bool {
	_, ok := e.activeRaid(state)
	return ok
}

func (e *Engine) RaidIsActive(state map[string]any, qid string) bool {
	a, ok := e.activeRaid(state)
	return ok && rtext(a, "qid", "") == qid
}

func (e *Engine) activeOpponent(active map[string]any) RaidNPC {
	if active != nil {
		if snap, ok := active["snapshot"].(map[string]any); ok && snap != nil {
			return e.RaidSnapshotOpponent(snap)
		}
	}
	return RaidNPCAt(rint(active, "npc", 0))
}

func raidLinks(row, count int) []any {
	links := []any{}
	if row-1 >= 0 {
		links = append(links, rvec(row-1, 1))
	}
	if row+1 <= count {
		links = append(links, rvec(row+1, 1))
	}
	return links
}

func (e *Engine) raidDefenderTile(npc RaidNPC, row int) map[string]any {
	count := len(npc.Defenders)
	def := defenderAt(npc, row-1)
	ent := e.BuildQuestEnemyFor("", 0, def.Key, row == count)
	ent["level"] = def.Level
	links := raidLinks(row, count)
	return map[string]any{
		"walkable":     true,
		"hidden":       false,
		"final":        row == count,
		"lab":          DisplayName(def.Key),
		"links":        links,
		"visibleLinks": links,
		"boss":         def.Key,
		"entities": map[string]any{
			def.Key: ent,
		},
	}
}

func raidRelicTile(rel RaidRelic, row, col int) map[string]any {
	sockID := fmt.Sprintf("sock_relic_%d_%d", row, col)
	return map[string]any{
		"walkable": false,
		"hidden":   false,
		"lab":      "Relic",
		"sockets": map[string]any{
			sockID: map[string]any{"entityType": "relic", "locked": false},
		},
		"entities": map[string]any{
			rel.Key: map[string]any{
				"entityType":       "relic",
				"parentEntityType": "building",
				"id":               rel.Key,
				"key":              rel.Key,
				"modelId":          rel.ModelID,
				"name":             "Relic",
				"rank":             5,
				"level":            50,
			},
		},
	}
}

func (e *Engine) raidGrid(npc RaidNPC) []any {
	count := len(npc.Defenders)
	dim := count + 1
	if len(npc.Relics) > 0 && dim < 4 {
		dim = 4
	}
	// Place up to 4 base relics flanking the main corridor (col 0 and col 2).
	relicSlots := [][2]int{{1, 0}, {3, 0}, {1, 2}, {3, 2}}
	relicAt := map[[2]int]RaidRelic{}
	for i, rel := range npc.Relics {
		if i >= len(relicSlots) {
			break
		}
		pt := relicSlots[i]
		if pt[0] < dim && pt[1] < dim {
			relicAt[pt] = rel
		}
	}
	grid := make([]any, dim)
	for row := 0; row < dim; row++ {
		tiles := make([]any, dim)
		for col := 0; col < dim; col++ {
			if rel, ok := relicAt[[2]int{row, col}]; ok {
				tiles[col] = raidRelicTile(rel, row, col)
			} else if col != 1 {
				tiles[col] = map[string]any{"walkable": false, "hidden": true}
			} else if row == 0 {
				links := raidLinks(row, count)
				tiles[col] = map[string]any{
					"walkable":     true,
					"hidden":       false,
					"start":        true,
					"lab":          "Start",
					"links":        links,
					"visibleLinks": links,
				}
			} else if row <= count {
				tiles[col] = e.raidDefenderTile(npc, row)
			} else {
				tiles[col] = map[string]any{"walkable": false, "hidden": true}
			}
		}
		grid[row] = tiles
	}
	return grid
}

func raidPath(npc RaidNPC) []any {
	pts := make([]any, 0, len(npc.Defenders)+1)
	for row := 0; row <= len(npc.Defenders); row++ {
		pts = append(pts, rvec(row, 1))
	}
	return pts
}

func (e *Engine) RaidMap(npc RaidNPC) map[string]any {
	count := len(npc.Defenders)
	hash := fmt.Sprintf("qm_raid_%d", npc.UID)
	return map[string]any{
		"hash":                 hash,
		"v":                    1,
		"mapHash":              hash,
		"gridDimension":        count + 1,
		"grid":                 e.raidGrid(npc),
		"walkableCount":        count + 1,
		"visibleWalkableCount": count + 1,
		"pathData": []any{
			map[string]any{"path": raidPath(npc)},
		},
	}
}

func raidSummary(npc RaidNPC, qid string) map[string]any {
	return map[string]any{
		"id":               qid,
		"sid":              qid,
		"setId":            "raid",
		"hash":             "",
		"act":              0,
		"chapter":          0,
		"mission":          0,
		"missionIndex":     0,
		"index":            0,
		"teamSizeMax":      5,
		"friendlyName":     npc.Name,
		"description":      "Raid against " + npc.Name,
		"category":         "raid",
		"difficulty":       "normal",
		"energyPerTile":    0,
		"minXpPerTile":     0,
		"maxXpPerTile":     0,
		"minHealthPerTile": 100,
		"maxHealthPerTile": 100,
		"image":            "",
		"theme":            "primordial",
		"todIndex":         0,
		"dialogueTable":    map[string]any{},
	}
}

func raidNPCSetID(npc RaidNPC) string {
	return fmt.Sprintf("raid-npc-%d", -npc.UID)
}

func raidLayout(npc RaidNPC) map[string]any {
	return map[string]any{
		"type":     "quests",
		"hash":     "",
		"setId":    "",
		"setName":  "",
		"category": "raid",
		"id":       raidNPCSetID(npc),
	}
}

func raidNPCMatch(npc RaidNPC) map[string]any {
	return map[string]any{
		"uid":    strconv.Itoa(npc.UID),
		"s":      "",
		"n":      npc.Name,
		"t":      "raid",
		"pr":     npc.Power,
		"sd":     0,
		"rc":     0,
		"bs":     npc.Power,
		"td":     defenderAt(npc, 0).Key,
		"tt":     "",
		"pi":     npc.Power,
		"layout": raidLayout(npc),
	}
}

func (e *Engine) RaidNPCMatchAt(index int) map[string]any {
	return raidNPCMatch(RaidNPCAt(index))
}

func (e *Engine) RaidSnapshotMatch(snapshot map[string]any) map[string]any {
	return raidNPCMatch(e.RaidSnapshotOpponent(snapshot))
}

func (e *Engine) RaidDetailResult(id string) map[string]any {
	idx := 0
	parts := strings.Split(id, "-")
	if len(parts) > 2 {
		if n, err := strconv.Atoi(parts[2]); err == nil {
			idx = n - 1
		}
	} else {
		idx = -1
	}
	npc := RaidNPCAt(idx)
	return map[string]any{
		"category":    "raid",
		"data":        raidSummary(npc, id),
		"progression": map[string]any{},
		"map":         e.RaidMap(npc),
	}
}

func (e *Engine) RaidFindResult(state map[string]any, nowS int64) map[string]any {
	npcs := RaidNPCs()
	matches := make([]any, 0, len(npcs))
	for _, npc := range npcs {
		matches = append(matches, raidNPCMatch(npc))
	}
	return map[string]any{
		"matches": matches,
		"matchID": fmt.Sprintf("raid-find-%d", rint(state, "seq", 0)),
		"expiry":  nowS + 3600,
	}
}

// Dedicated synthetic opponent UIDs for the 3-slot offline raid lineup:
//   Slot 0 (midx=0): [塞伯坦之魂]龙欣 (7 Sharkticons led by Sharkticon S-1000)
//   Slot 1 (midx=1): [重生]我的基地 (player's own placed base defenders)
//   Slot 2 (midx=2): [塞伯坦联盟]十三元祖随机 (7 random unique bots from roster)
const (
	LongxinBaseUID    = "-101"
	SelfBaseUID       = "-102"
	ThirteenPrimesUID = "-103"
)

var longxinSharkticonLineup = []string{
	"sharkticon_gs_kabam",      // 饿鲨1000守底
	"sharkticon_gs_tactician",  // 战术饿鲨
	"sharkticon_gs_tech",       // 科技饿鲨
	"sharkticon_gs_demolition", // 爆破饿鲨
	"sharkticon_gs_brawler",    // 斗士饿鲨
	"sharkticon_gs_scout",      // 侦查饿鲨
	"sharkticon_gs_warrior",    // 战士饿鲨
}

// BuildLongxinBaseSnapshot builds slot 0 ([塞伯坦之魂]龙欣) with the 7-Sharkticon lineup
// and 4 Golden Hound relics (relic_hound / rlc38d — classic community meme).
func (e *Engine) BuildLongxinBaseSnapshot(now int64) map[string]any {
	defsAny := make([]any, 0, len(longxinSharkticonLineup))
	for _, bid := range longxinSharkticonLineup {
		if e.RosterHasBID(bid) {
			defsAny = append(defsAny, map[string]any{"key": bid, "level": 50})
		}
	}
	if len(defsAny) == 0 {
		return nil
	}
	relicsAny := []any{
		map[string]any{"key": "relic_hound", "modelId": "rlc38d"},
		map[string]any{"key": "relic_hound", "modelId": "rlc38d"},
		map[string]any{"key": "relic_hound", "modelId": "rlc38d"},
		map[string]any{"key": "relic_hound", "modelId": "rlc38d"},
	}
	return map[string]any{
		"uid":         LongxinBaseUID,
		"name":        "[塞伯坦之魂]龙欣",
		"content":     "tftf-310-raid-v1",
		"version":     now,
		"shield":      int64(0),
		"defenders":   defsAny,
		"relics":      relicsAny,
		"preset_base": true,
	}
}

// BuildSelfBaseSnapshot builds slot 1 ([重生]我的基地) from the player's current base placements.
// Returns nil if the player has no valid boss defenders placed.
func (e *Engine) BuildSelfBaseSnapshot(st *store.Store, now int64) map[string]any {
	if st == nil {
		return nil
	}
	placements, _ := e.BasePlacements(st)
	defenders := e.BaseDefenders(placements)
	if len(defenders) == 0 {
		return nil
	}
	defsAny := make([]any, len(defenders))
	for i, d := range defenders {
		defsAny[i] = d
	}
	// Also carry over any relics placed on the player's own base.
	pKeys := make([]string, 0, len(placements))
	for k := range placements {
		pKeys = append(pKeys, k)
	}
	sort.Strings(pKeys)
	relicsAny := make([]any, 0, 4)
	for _, id := range pKeys {
		if len(relicsAny) >= 4 {
			break
		}
		ent, ok := placements[id].(map[string]any)
		if !ok {
			continue
		}
		et, _ := ent["entityType"].(string)
		if et != "relic" && et != "building" {
			continue
		}
		rk, _ := ent["key"].(string)
		if rk == "" {
			continue
		}
		rm, _ := ent["modelId"].(string)
		if rm == "" {
			if info, ok := e.BaseRelics[rk]; ok && info.ModelID != "" {
				rm = info.ModelID
			} else {
				rm = rk
			}
		}
		relicsAny = append(relicsAny, map[string]any{"key": rk, "modelId": rm})
	}
	return map[string]any{
		"uid":         SelfBaseUID,
		"name":        "[重生]我的基地",
		"content":     "tftf-310-raid-v1",
		"version":     now,
		"shield":      int64(0),
		"defenders":   defsAny,
		"relics":      relicsAny,
		"preset_base": true,
		"self_base":   true,
	}
}

// BuildThirteenPrimesSnapshot builds slot 2 ([塞伯坦联盟]十三元祖随机) with 7 random unique bots
// and 4 random relics.
func (e *Engine) BuildThirteenPrimesSnapshot(now int64) map[string]any {
	pool := make([]string, 0, len(e.RosterMap))
	for bid := range e.RosterMap {
		if bid == "" || strings.HasPrefix(bid, "fte_") {
			continue
		}
		pool = append(pool, bid)
	}
	if len(pool) == 0 {
		return nil
	}
	sort.Strings(pool)
	rng := rand.New(rand.NewSource(time.Now().UnixNano() ^ now))
	rng.Shuffle(len(pool), func(i, j int) { pool[i], pool[j] = pool[j], pool[i] })
	limit := 7
	if len(pool) < limit {
		limit = len(pool)
	}
	defsAny := make([]any, limit)
	for i := 0; i < limit; i++ {
		defsAny[i] = map[string]any{"key": pool[i], "level": 50}
	}
	relicsAny := make([]any, 0, 4)
	if len(e.BaseRelics) > 0 {
		rKeys := make([]string, 0, len(e.BaseRelics))
		for k := range e.BaseRelics {
			rKeys = append(rKeys, k)
		}
		sort.Strings(rKeys)
		for i := 0; i < 4; i++ {
			rk := rKeys[rng.Intn(len(rKeys))]
			rm := e.BaseRelics[rk].ModelID
			if rm == "" {
				rm = rk
			}
			relicsAny = append(relicsAny, map[string]any{"key": rk, "modelId": rm})
		}
	}
	return map[string]any{
		"uid":         ThirteenPrimesUID,
		"name":        "[塞伯坦联盟]十三元祖随机",
		"content":     "tftf-310-raid-v1",
		"version":     now,
		"shield":      int64(0),
		"defenders":   defsAny,
		"relics":      relicsAny,
		"preset_base": true,
	}
}

// RaidIsPresetSnapshot reports whether a match offer is one of the 3 local preset raid bases
// (Longxin, Self Base, or Thirteen Primes Random).
func (e *Engine) RaidIsPresetSnapshot(snapshot map[string]any) bool {
	if snapshot == nil || len(rlist(snapshot, "defenders")) == 0 {
		return false
	}
	if b, ok := snapshot["preset_base"].(bool); ok && b {
		return true
	}
	uid := rtext(snapshot, "uid", "")
	return uid == LongxinBaseUID || uid == SelfBaseUID || uid == ThirteenPrimesUID
}

// RaidIsSelfBaseSnapshot reports whether a match offer represents the player's own base.
func (e *Engine) RaidIsSelfBaseSnapshot(snapshot map[string]any) bool {
	if snapshot == nil || len(rlist(snapshot, "defenders")) == 0 {
		return false
	}
	if b, ok := snapshot["self_base"].(bool); ok && b {
		return true
	}
	return rtext(snapshot, "uid", "") == SelfBaseUID
}

func (e *Engine) RaidValidSnapshot(snapshot map[string]any, own string, now int64) bool {
	if snapshot == nil {
		return false
	}
	uid := rtext(snapshot, "uid", "")
	uidInt, _ := strconv.Atoi(uid)
	ver := rint64(snapshot, "version", 0)
	shield := rint64(snapshot, "shield", 0)
	defs := rlist(snapshot, "defenders")
	if uid == "" || uid == own || uid == LocalUID || uidInt <= 0 ||
		rtext(snapshot, "content", "") != "tftf-310-raid-v1" ||
		ver > now+300 || ver <= now-604800 || shield > now ||
		len(defs) == 0 || len(defs) > 8 {
		return false
	}
	seen := map[string]bool{}
	for _, raw := range defs {
		d, ok := raw.(map[string]any)
		if !ok {
			return false
		}
		key := rtext(d, "key", "")
		lvl := rint(d, "level", 0)
		if !e.RosterHasBID(key) || seen[key] || lvl < 1 || lvl > 100 {
			return false
		}
		seen[key] = true
	}
	return true
}

func (e *Engine) RaidNetworkOffers(network map[string]any, now int64) []map[string]any {
	selected := make([]map[string]any, 0, 3)
	ownUID := rtext(network, "uid", "")
	for _, raw := range rlist(network, "snapshots") {
		if len(selected) >= 3 {
			break
		}
		snap, ok := raw.(map[string]any)
		if ok && e.RaidValidSnapshot(snap, ownUID, now) {
			selected = append(selected, snap)
		}
	}
	idx := 0
	for len(selected) < 3 {
		selected = append(selected, map[string]any{"npc": idx})
		idx++
	}
	return selected
}

func (e *Engine) RaidTeamEntity(key string, level int, hp float64) map[string]any {
	return map[string]any{
		"key":        key,
		"entityType": "boss",
		"rank":       1,
		"level":      level,
		"sig_lvl":    0,
		"rating":     e.BotRating(key, level),
		"hp":         hp,
	}
}

func (e *Engine) raidDefenseTeam(npc RaidNPC) map[string]any {
	ents := make([]any, 0, len(npc.Defenders))
	for _, d := range npc.Defenders {
		ents = append(ents, e.RaidTeamEntity(d.Key, d.Level, 1.0))
	}
	return map[string]any{"rating": npc.Power, "entities": ents}
}

func (e *Engine) raidAttackTeam(team []string) map[string]any {
	ents := make([]any, 0, len(team))
	rating := 0
	for _, bid := range team {
		ents = append(ents, e.RaidTeamEntity(bid, 1, 1.0))
		rating += e.BotRating(bid, 1)
	}
	return map[string]any{"rating": rating, "entities": ents}
}

func (e *Engine) raidStartEntry(npc RaidNPC, nowS int64) map[string]any {
	return map[string]any{
		"action":      "start",
		"time":        nowS,
		"position":    rvec(0, 1),
		"defenseTeam": e.raidDefenseTeam(npc),
	}
}

func (e *Engine) raidJoinEntry(team []string, nowS int64) map[string]any {
	return map[string]any{
		"action":     "join",
		"time":       nowS,
		"position":   rvec(0, 1),
		"attackTeam": e.raidAttackTeam(team),
	}
}

func raidFightEntry(pos int, hero string, heroHP float64, defender string, defHP float64, nowS int64) map[string]any {
	return map[string]any{
		"action":   "fight",
		"time":     nowS,
		"position": rvec(pos, 1),
		"updates": map[string]any{
			"attackers": []any{map[string]any{"key": hero, "hp": heroHP}},
			"defenders": []any{map[string]any{"key": defender, "hp": defHP}},
		},
	}
}

func raidHeroHP(active map[string]any, bid string) float64 {
	return rfloat(robj(active, "hp"), bid, 1.0)
}

func raidTeamStanding(active map[string]any) bool {
	for _, bid := range rtexts(active, "team") {
		if raidHeroHP(active, bid) > 0.0 {
			return true
		}
	}
	return false
}

func raidFirstStanding(active map[string]any) string {
	team := rtexts(active, "team")
	for _, bid := range team {
		if raidHeroHP(active, bid) > 0.0 {
			return bid
		}
	}
	if len(team) > 0 {
		return team[0]
	}
	return ""
}

func raidFighter(active map[string]any, hero string) string {
	for _, bid := range rtexts(active, "team") {
		if bid == hero {
			return hero
		}
	}
	return raidFirstStanding(active)
}

func raidHealthFraction(reported float64) float64 {
	if reported > 1.0 {
		reported = 1.0
	}
	if reported < 0.01 {
		reported = 0.01
	}
	return reported
}

func raidFightPending(active map[string]any) bool {
	pos := rint(active, "pos", 0)
	return pos >= 1 && rint(active, "beaten", 0) == pos-1
}

func (e *Engine) raidCanAdvance(active map[string]any) bool {
	npc := e.activeOpponent(active)
	pos := rint(active, "pos", 0)
	return pos < len(npc.Defenders) && rint(active, "beaten", 0) == pos
}

func (e *Engine) raidClearedJSON(beaten int) []any {
	out := make([]any, 0, beaten+1)
	for row := 0; row <= beaten; row++ {
		out = append(out, rvec(row, 1))
	}
	return out
}

func (e *Engine) raidQuestTeamEntries(st *store.Store, active map[string]any) map[string]any {
	team := rtexts(active, "team")
	entries := e.buildQuestTeamMap(team, st.LoadQuestHeroHPs())
	for _, bid := range team {
		if ent, ok := entries[bid].(map[string]any); ok {
			ent["hp"] = raidHeroHP(active, bid)
		}
	}
	return entries
}

func (e *Engine) raidUserJSON(st *store.Store, active map[string]any) map[string]any {
	team := rtexts(active, "team")
	lead := ""
	if len(team) > 0 {
		lead = team[0]
	}
	return map[string]any{
		"name":          "Commander",
		"tag":           "",
		"strongestHero": lead,
		"currentPos":    rvec(rint(active, "pos", 0), 1),
		"team":          e.raidQuestTeamEntries(st, active),
		"points":        0,
	}
}

func (e *Engine) raidProgressionJSON(st *store.Store, npc RaidNPC, active map[string]any) map[string]any {
	pos := rint(active, "pos", 0)
	beaten := rint(active, "beaten", 0)
	user := e.raidUserJSON(st, active)
	prog := map[string]any{
		"version":           1,
		"currentPos":        rvec(pos, 1),
		"cleared":           e.raidClearedJSON(beaten),
		"previouslyCleared": []any{},
		"revealed":          raidPath(npc),
		"users": map[string]any{
			LocalUID: user,
		},
	}
	if raidFightPending(active) {
		def := defenderAt(npc, pos-1)
		user["currentBattleId"] = def.Key
		user["currentBattlePos"] = rvec(pos, 1)
		user["currentBattleState"] = "activated"
		prog["currentBattleId"] = def.Key
		prog["currentBattlePos"] = rvec(pos, 1)
		prog["currentBattleEnemy"] = map[string]any{"id": def.Key}
		prog["currentBattleEnemyHealth"] = rfloat(active, "dhp", 1.0)
	}
	return prog
}

func (e *Engine) raidProgressionFor(st *store.Store, state map[string]any) map[string]any {
	a, ok := e.activeRaid(state)
	if !ok {
		return map[string]any{}
	}
	return e.raidProgressionJSON(st, e.activeOpponent(a), a)
}

func (e *Engine) raidBattleAction(state map[string]any) map[string]any {
	a, _ := e.activeRaid(state)
	npc := e.activeOpponent(a)
	pos := rint(a, "pos", 0)
	def := defenderAt(npc, pos-1)
	enemy := e.BuildQuestEnemyFor("", -1, def.Key, pos == len(npc.Defenders))
	enemy["level"] = def.Level
	return map[string]any{
		"action": map[string]any{
			"battle": map[string]any{
				"x":           pos,
				"y":           1,
				"isFinalBoss": pos == len(npc.Defenders),
				"battleEnemy": enemy,
			},
		},
	}
}

func (e *Engine) RaidTeamData(st *store.Store, active map[string]any) map[string]any {
	qid := rtext(active, "qid", "") + "-0"
	team := e.ResolveTeam(rtexts(active, "team"))
	progress := st.LoadAllHeroProgress()
	heroes := map[string]any{}
	for _, bid := range team {
		entry := e.BuildHeroEntryWithForge(st, bid, progress)
		entry["hp"] = raidHeroHP(active, bid)
		heroes[bid] = entry
	}
	base := map[string]any{
		"aid":    qid,
		"type":   "pve",
		"modes":  []any{"PvE"},
		"heroes": heroes,
		"expire": 0,
	}
	copyBase := cloneAnyMap(base)
	base["updates"] = map[string]any{
		"activeTeams": []any{copyBase},
	}
	return base
}

func (e *Engine) raidInstanceJSON(st *store.Store, npc RaidNPC, qid string, active map[string]any, nowS int64) map[string]any {
	prog := e.raidProgressionJSON(st, npc, active)
	startTime := rint64(active, "start", nowS)
	data := raidSummary(npc, qid)
	data["id"] = raidNPCSetID(npc)
	return map[string]any{
		"id":                qid,
		"qid":               qid,
		"index":             0,
		"instanceIndex":     0,
		"phase":             0,
		"startTime":         startTime,
		"expiryTime":        startTime + RaidSeconds,
		"data":              data,
		"map":               e.RaidMap(npc),
		"progression":       prog,
		"version":           prog["version"],
		"currentPos":        prog["currentPos"],
		"cleared":           prog["cleared"],
		"previouslyCleared": prog["previouslyCleared"],
		"revealed":          prog["revealed"],
		"users":             prog["users"],
	}
}

func (e *Engine) RaidActivationResult(st *store.Store, state map[string]any, nowS int64) map[string]any {
	a, _ := e.activeRaid(state)
	qid := rtext(a, "qid", "")
	npc := e.activeOpponent(a)
	startTime := rint64(a, "start", nowS)
	data := raidSummary(npc, qid)
	data["id"] = raidNPCSetID(npc)
	quest := map[string]any{
		"_id":         qid,
		"t":           startTime,
		"expiry":      startTime + RaidSeconds,
		"uniqueId":    qid,
		"qid":         qid,
		"id":          qid,
		"category":    "raid",
		"opponent":    strconv.Itoa(npc.UID),
		"setId":       "",
		"hash":        "",
		"phase":       0,
		"data":        data,
		"map":         e.RaidMap(npc),
		"progression": map[string]any{},
		"instances":   []any{e.raidInstanceJSON(st, npc, qid, a, nowS)},
	}
	return map[string]any{
		"activeQuests": map[string]any{
			qid: quest,
		},
	}
}

func (e *Engine) raidAttackerProfile(team []string) map[string]any {
	lead := ""
	if len(team) > 0 {
		lead = team[0]
	}
	return map[string]any{
		"name": "Commander",
		"tag":  "",
		"mdl":  0,
		"bid":  lead,
		"pi":   e.BotRating(lead, 1),
	}
}

func raidDefenderProfile(npc RaidNPC) map[string]any {
	return map[string]any{
		"name": npc.Name,
		"tag":  "",
		"mdl":  0,
		"bid":  defenderAt(npc, 0).Key,
		"pi":   npc.Power,
	}
}

func (e *Engine) raidResultJSON(active map[string]any, won bool, s string, nowS int64) map[string]any {
	npc := e.activeOpponent(active)
	snap := robj(active, "snapshot")
	return map[string]any{
		"_id":              rtext(active, "rid", ""),
		"qid":              rtext(active, "qid", "") + "-0",
		"category":         "raid",
		"networkDefender":  rtext(snap, "uid", ""),
		"snapshotVersion":  rint(snap, "version", 0),
		"s":                s,
		"layout":           raidLayout(npc),
		"attacker":         LocalUID,
		"defender":         strconv.Itoa(npc.UID),
		"attackerProfile":  e.raidAttackerProfile(rtexts(active, "team")),
		"defenderProfile":  raidDefenderProfile(npc),
		"attackerWon":      won,
		"attackerRewards":  []any{},
		"defenderRewards":  []any{},
		"rewardsClaimed":   false,
		"claimableRewards": []any{},
		"startTime":        rint64(active, "start", 0),
		"endTime":          nowS,
		"targeted":         rbool(active, "targeted", false),
		"journal":          rlist(active, "journal"),
	}
}

func RaidAddResult(state map[string]any, result map[string]any) map[string]any {
	out := cloneAnyMap(state)
	newID := rtext(result, "_id", "")
	reports := []any{result}
	for _, raw := range rlist(state, "results") {
		if len(reports) >= 50 {
			break
		}
		if prev, ok := raw.(map[string]any); ok && rtext(prev, "_id", "") != newID {
			reports = append(reports, prev)
		}
	}
	out["results"] = reports
	return out
}

func (e *Engine) raidEndState(state map[string]any, won bool, s string, nowS int64) map[string]any {
	a, _ := e.activeRaid(state)
	res := e.raidResultJSON(a, won, s, nowS)
	withRes := RaidAddResult(state, res)
	return map[string]any{
		"seq":     rint(state, "seq", 0),
		"active":  nil,
		"results": rlist(withRes, "results"),
	}
}

func (e *Engine) RaidExpire(state map[string]any, nowS int64) map[string]any {
	a, ok := e.activeRaid(state)
	if ok && nowS >= rint64(a, "start", 0)+RaidSeconds {
		return e.raidEndState(state, false, "e", nowS)
	}
	return state
}

func (e *Engine) RaidStart(state map[string]any, npcIndex int, team []string, nowS int64) map[string]any {
	before := state
	if e.RaidHasActive(before) {
		before = e.raidEndState(before, false, "q", nowS)
	}
	seq := rint(before, "seq", 0) + 1
	qid := fmt.Sprintf("raid.%d", seq)
	active := map[string]any{
		"qid":     qid,
		"npc":     npcIndex,
		"team":    toAnyStrings(team),
		"pos":     0,
		"beaten":  0,
		"start":   nowS,
		"rid":     fmt.Sprintf("raid-result-%d", seq),
		"hp":      map[string]any{},
		"dhp":     1.0,
		"journal": []any{e.raidStartEntry(RaidNPCAt(npcIndex), nowS)},
	}
	return map[string]any{
		"seq":     seq,
		"active":  active,
		"results": rlist(before, "results"),
	}
}

func (e *Engine) RaidStartSnapshot(state map[string]any, snapshot map[string]any, team []string, nowS int64) map[string]any {
	started := e.RaidStart(state, 0, team, nowS)
	a, _ := e.activeRaid(started)
	a["snapshot"] = cloneAnyMap(snapshot)
	a["targeted"] = rbool(snapshot, "targeted", false)
	a["journal"] = []any{e.raidStartEntry(e.RaidSnapshotOpponent(snapshot), nowS)}
	return started
}

func (e *Engine) RaidJoin(state map[string]any, team []string, nowS int64) map[string]any {
	if !e.RaidHasActive(state) {
		return state
	}
	out := cloneAnyMap(state)
	a, _ := e.activeRaid(out)
	a["team"] = toAnyStrings(team)
	journal := append(rlist(a, "journal"), e.raidJoinEntry(team, nowS))
	a["journal"] = journal
	return out
}

func (e *Engine) RaidProgressReply(st *store.Store, state map[string]any) map[string]any {
	a, ok := e.activeRaid(state)
	pending := []any{}
	if ok && raidFightPending(a) {
		pending = append(pending, e.raidBattleAction(state))
	}
	return map[string]any{
		"results":     pending,
		"progression": e.raidProgressionFor(st, state),
		"teamData":    e.RaidTeamData(st, a),
	}
}

func (e *Engine) RaidTakeStep(state map[string]any, qid string, dx, dy int) map[string]any {
	a, ok := e.activeRaid(state)
	if !ok || rtext(a, "qid", "") != qid || dx != 1 || dy != 0 || !e.raidCanAdvance(a) {
		return state
	}
	out := cloneAnyMap(state)
	na, _ := e.activeRaid(out)
	na["pos"] = rint(na, "pos", 0) + 1
	return out
}

func (e *Engine) RaidMoveReply(st *store.Store, before, after map[string]any) map[string]any {
	ab, _ := e.activeRaid(before)
	aa, _ := e.activeRaid(after)
	fromPos := rint(ab, "pos", -1)
	toPos := rint(aa, "pos", -1)
	actions := []any{}
	if fromPos != toPos {
		actions = append(actions, map[string]any{
			"action": map[string]any{
				"moveto": rvec(toPos, 1),
			},
		})
		if raidFightPending(aa) {
			actions = append(actions, e.raidBattleAction(after))
		}
	}
	return map[string]any{
		"results":     actions,
		"progression": e.raidProgressionFor(st, after),
	}
}

func (e *Engine) RaidAbandon(state map[string]any, qid string, nowS int64) map[string]any {
	if e.RaidIsActive(state, qid) {
		return e.raidEndState(state, false, "q", nowS)
	}
	return state
}

func RaidFirstResult(state map[string]any) any {
	res := rlist(state, "results")
	if len(res) > 0 {
		return res[0]
	}
	return nil
}

func RaidHasResult(state map[string]any, id string) bool {
	for _, raw := range rlist(state, "results") {
		if m, ok := raw.(map[string]any); ok && rtext(m, "_id", "") == id {
			return true
		}
	}
	return false
}

func RaidClaim(state map[string]any, id string) map[string]any {
	out := cloneAnyMap(state)
	results := rlist(out, "results")
	for i, raw := range results {
		if m, ok := raw.(map[string]any); ok && rtext(m, "_id", "") == id {
			m["rewardsClaimed"] = true
			results[i] = m
		}
	}
	out["results"] = results
	return out
}

func RaidClaimReply(id string, state map[string]any) map[string]any {
	claimed := []any{}
	if id != "" && RaidHasResult(state, id) {
		claimed = append(claimed, id)
	}
	return map[string]any{
		"redeemers":  []any{},
		"claimedIds": claimed,
	}
}

func (e *Engine) RaidRefreshResult(st *store.Store, state map[string]any, nowS int64) map[string]any {
	activeQuests := map[string]any{}
	if e.RaidHasActive(state) {
		act := e.RaidActivationResult(st, state, nowS)
		if aq, ok := act["activeQuests"].(map[string]any); ok {
			activeQuests = aq
		}
	}
	return map[string]any{
		"check":   "hash_raid_310",
		"refresh": 3600,
		"cache":   false,
		"raid": map[string]any{
			"raid":              map[string]any{},
			"historicalResults": rlist(state, "results"),
			"activeQuests":      activeQuests,
		},
	}
}

func (e *Engine) raidFightAction(kind string, active map[string]any) map[string]any {
	npc := e.activeOpponent(active)
	pos := rint(active, "pos", 0)
	return map[string]any{
		"action": map[string]any{
			kind: map[string]any{
				"x":           pos,
				"y":           1,
				"isFinalBoss": pos == len(npc.Defenders),
			},
		},
	}
}

func (e *Engine) RaidFightOutcome(st *store.Store, state map[string]any, qid string, won bool, hero string, myHP, theirHP float64, nowS int64) (nextState map[string]any, actions []any, ended bool, prog map[string]any, teamData map[string]any) {
	a, ok := e.activeRaid(state)
	if !ok || rtext(a, "qid", "") != qid || !raidFightPending(a) {
		return state, []any{}, false, e.raidProgressionFor(st, state), map[string]any{}
	}
	afterActive := cloneAnyMap(a)
	pos := rint(afterActive, "pos", 0)
	npc := e.activeOpponent(afterActive)
	fighter := raidFighter(afterActive, hero)

	heroAfter := 0.0
	defAfter := raidHealthFraction(theirHP)
	if won {
		heroAfter = raidHealthFraction(myHP)
		defAfter = 0.0
	}
	hpMap := cloneAnyMap(robj(afterActive, "hp"))
	hpMap[fighter] = heroAfter
	afterActive["hp"] = hpMap
	if won {
		afterActive["dhp"] = 1.0
		afterActive["beaten"] = pos
	} else {
		afterActive["dhp"] = defAfter
	}
	afterActive["journal"] = append(rlist(afterActive, "journal"), raidFightEntry(pos, fighter, heroAfter, defenderAt(npc, pos-1).Key, defAfter, nowS))

	final := pos == len(npc.Defenders)
	standing := raidTeamStanding(afterActive)
	ended = (won && final) || !standing

	midState := map[string]any{
		"seq":     rint(state, "seq", 0),
		"active":  afterActive,
		"results": rlist(state, "results"),
	}
	if ended {
		nextState = e.raidEndState(midState, won && final, "", nowS)
	} else {
		nextState = midState
	}

	if won && final {
		actions = []any{e.raidFightAction("battlecomplete", afterActive), e.raidFightAction("questcomplete", afterActive)}
	} else if won {
		actions = []any{e.raidFightAction("battlecomplete", afterActive)}
	} else if standing {
		actions = []any{e.raidFightAction("fightlost", afterActive), e.raidBattleAction(midState)}
	} else {
		actions = []any{e.raidFightAction("fightlost", afterActive)}
	}

	prog = e.raidProgressionJSON(st, npc, afterActive)
	teamData = e.RaidTeamData(st, afterActive)
	return nextState, actions, ended, prog, teamData
}

func (e *Engine) RaidDefenseResult(own map[string]any, incoming map[string]any, nowS int64) map[string]any {
	npc := e.RaidSnapshotOpponent(own)
	team := rtexts(incoming, "team")
	id := rtext(incoming, "id", "")
	finishedS := rint64(incoming, "end", nowS)

	updates := []any{}
	for _, raw := range rlist(incoming, "defenders") {
		m, ok := raw.(map[string]any)
		if !ok {
			continue
		}
		idx := rint(m, "index", -1)
		if idx >= 0 && idx < len(npc.Defenders) {
			updates = append(updates, map[string]any{
				"key": defenderAt(npc, idx).Key,
				"hp":  rfloat(m, "hp", 1.0),
			})
		}
	}
	fight := map[string]any{
		"action":   "fight",
		"time":     finishedS,
		"position": rvec(0, 1),
		"updates": map[string]any{
			"attackers": rlist(incoming, "attackers"),
			"defenders": updates,
		},
	}
	journal := []any{e.raidStartEntry(npc, finishedS), e.raidJoinEntry(team, finishedS), fight}
	active := map[string]any{
		"qid":      id,
		"npc":      0,
		"team":     toAnyStrings(team),
		"pos":      0,
		"beaten":   0,
		"start":    finishedS,
		"rid":      id,
		"hp":       map[string]any{},
		"dhp":      1.0,
		"snapshot": own,
		"journal":  journal,
	}
	res := e.raidResultJSON(active, rbool(incoming, "won", false), "", finishedS)
	atkProf := e.raidAttackerProfile(team)
	atkProf["name"] = rtext(incoming, "name", "Commander")
	res["attackerProfile"] = atkProf
	res["attacker"] = rtext(incoming, "attacker", "")
	res["defender"] = LocalUID
	res["networkDefender"] = ""
	return res
}

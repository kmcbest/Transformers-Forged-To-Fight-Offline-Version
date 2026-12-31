package gamedata

import (
	"encoding/json"
	"math"
	"math/rand"
	"os"
	"path/filepath"
	"strconv"
	"strings"
	"time"

	"tftf-server/internal/store"
)

type StoryEncounterMeta struct {
	Key       string `json:"key"`
	FinalBoss bool   `json:"final_boss"`
	Label     string `json:"label"`
}

type StoryMeta struct {
	QID           string                        `json:"qid"`
	Act           int                           `json:"act"`
	Chapter       int                           `json:"chapter"`
	ChapterSlot   int                           `json:"chapterSlot"`
	Mission       int                           `json:"mission"`
	FriendlyName  string                        `json:"friendlyName"`
	Description   string                        `json:"description"`
	PortraitImage string                        `json:"portraitImage"`
	Dim           int                           `json:"dim"`
	StartX        int                           `json:"startX"`
	StartY        int                           `json:"startY"`
	WalkableCount int                           `json:"walkableCount"`
	Revealed      []map[string]int              `json:"revealed"`
	Encounters    map[string]StoryEncounterMeta `json:"encounters"`
}

type StoryBoard struct {
	Dim           int                `json:"dim"`
	WalkableCount int                `json:"walkableCount"`
	Grid          [][]map[string]any `json:"grid"`
	Path          []map[string]int   `json:"path"`
}

type CompiledStory struct {
	Meta     StoryMeta
	Board    StoryBoard
	Dialogue map[string]any
}

type BoardTerrain struct {
	Theme string `json:"theme"`
	TOD   int    `json:"todIndex"`
}

type QuestTerrainTable struct {
	Default BoardTerrain            `json:"_default"`
	Quests  map[string]BoardTerrain `json:"quests"`
}

type SceneryPiece struct {
	ID  string `json:"id"`
	X   int    `json:"x"`
	Y   int    `json:"y"`
	W   int    `json:"w"`
	L   int    `json:"l"`
	Rot int    `json:"rot"`
}

func (e *Engine) loadQuestData(serverDir, dataDir string) {
	e.CompiledStories = make(map[string]*CompiledStory)

	// Load quest_terrain.json
	e.QuestTerrain = QuestTerrainTable{
		Default: BoardTerrain{Theme: "primordial", TOD: 0},
		Quests:  make(map[string]BoardTerrain),
	}
	_ = readJSONFile(filepath.Join(dataDir, "quest_terrain.json"), &e.QuestTerrain)
	if e.QuestTerrain.Default.Theme == "" {
		e.QuestTerrain.Default.Theme = "primordial"
	}

	// Load story_scenery.json
	e.StoryScenery = make(map[string][]SceneryPiece)
	var sceneryDoc struct {
		Quests map[string][]SceneryPiece `json:"quests"`
	}
	if err := readJSONFile(filepath.Join(dataDir, "story_scenery.json"), &sceneryDoc); err == nil && sceneryDoc.Quests != nil {
		e.StoryScenery = sceneryDoc.Quests
	}

	// Preload compiled stories from Server/data/stories_compiled/
	compDir := filepath.Join(dataDir, "stories_compiled")
	if entries, err := os.ReadDir(compDir); err == nil {
		for _, ent := range entries {
			if ent.IsDir() || !strings.HasSuffix(ent.Name(), ".meta.json") {
				continue
			}
			qid := strings.TrimSuffix(ent.Name(), ".meta.json")
			cs := &CompiledStory{Dialogue: map[string]any{}}
			if err := readJSONFile(filepath.Join(compDir, qid+".meta.json"), &cs.Meta); err != nil {
				continue
			}
			_ = readJSONFile(filepath.Join(compDir, qid+".board.json"), &cs.Board)
			_ = readJSONFile(filepath.Join(compDir, qid+".dialogue.json"), &cs.Dialogue)
			if cs.Dialogue == nil {
				cs.Dialogue = map[string]any{}
			}
			if e.IsMuseum {
				normalizeMuseumBoard(&cs.Board)
			}
			applyBoardAIPersonalities(&cs.Board)
			sanitizeBoardArenas(&cs.Board, qid)
			e.CompiledStories[qid] = cs
		}
	}

	// Preload canned Event progression from GET__quests_quest-progression.json
	e.EventProgression = map[string]any{}
	var progDoc struct {
		Result map[string]any `json:"result"`
	}
	if err := readJSONFile(filepath.Join(serverDir, "responses", "GET__quests_quest-progression.json"), &progDoc); err == nil {
		if ev, ok := progDoc.Result["Event"]; ok && ev != nil {
			e.EventProgression = ev
		}
	}

	// Preload quest-list JSON
	if e.IsMuseum {
		e.EnsureMuseumArrivalStory(nil)
	}
	listFile := "GET__quests_quest-list.json"
	if e.IsMuseum {
		listFile = "GET__quests_quest-list_museum.json"
	}
	if raw, err := os.ReadFile(filepath.Join(serverDir, "responses", listFile)); err == nil && len(raw) > 0 {
		e.QuestListBytes = raw
	}
}

func stripStarSuffix(bid string) string {
	for _, suf := range []string{"_1s", "_2s", "_3s", "_4s", "_5s"} {
		if strings.HasSuffix(bid, suf) {
			return strings.TrimSuffix(bid, suf)
		}
	}
	return bid
}

// normalizeMuseumBoard strips progression star suffixes (_1s.._5s) from baked board entities
// so every enemy hero ID matches GET__bcg_getLoginData_museum.json (which only defines bare IDs).
func normalizeMuseumBoard(board *StoryBoard) {
	if board == nil {
		return
	}
	for _, col := range board.Grid {
		for _, tile := range col {
			if tile == nil {
				continue
			}
			ents, ok := tile["entities"].(map[string]any)
			if !ok {
				continue
			}
			for _, rawEnt := range ents {
				ent, ok := rawEnt.(map[string]any)
				if !ok {
					continue
				}
				if k, ok := ent["key"].(string); ok && k != "" {
					ent["key"] = stripStarSuffix(k)
				}
				if ch, ok := ent["character"].(string); ok && ch != "" {
					ent["character"] = stripStarSuffix(ch)
				}
				if chs, ok := ent["characters"].([]any); ok {
					for i, rawC := range chs {
						if s, ok := rawC.(string); ok && s != "" {
							chs[i] = stripStarSuffix(s)
						}
					}
				}
				ent["rank"] = 1
				ent["sig_lvl"] = 100
			}
		}
	}
}

// sanitizeBoardArenas remaps temporarily blocked arena mapOverrides (karnak, mine)
// to the verified-good arena pool (chicago, hongkong, rust) deterministically.
func sanitizeBoardArenas(board *StoryBoard, qid string) {
	if board == nil {
		return
	}
	baseSeed := 0
	for i := 0; i < len(qid); i++ {
		baseSeed = baseSeed*31 + int(qid[i])
	}
	for x, col := range board.Grid {
		for y, tile := range col {
			if tile == nil {
				continue
			}
			ents, ok := tile["entities"].(map[string]any)
			if !ok {
				continue
			}
			for _, rawEnt := range ents {
				ent, ok := rawEnt.(map[string]any)
				if !ok {
					continue
				}
				if m, ok := ent["mapOverride"].(string); ok {
					ent["mapOverride"] = SanitizeArenaMap(m, baseSeed+x*13+y*7)
				} else if _, hasChar := ent["character"]; hasChar {
					ent["mapOverride"] = SanitizeArenaMap("", baseSeed+x*13+y*7)
				}
			}
		}
	}
}

// museumArrivalNodes mirrors reverse-eng QUEST_OCTAGON_NODES[:7] for 1.1.1 (宿命降临).
var museumArrivalNodes = [][2]int{
	{0, 2}, // 0: Start
	{0, 1}, // 1: Encounter 1
	{1, 0}, // 2: Encounter 2
	{2, 0}, // 3: Encounter 3
	{3, 1}, // 4: Encounter 4
	{3, 2}, // 5: Encounter 5
	{2, 3}, // 6: Final Boss
}

func (e *Engine) StoryAt(qid string) (*CompiledStory, bool) {
	e.arrivalMu.RLock()
	if IsDailyQuestID(qid) && e.daily != nil {
		if cs, ok := e.daily.Stories[qid]; ok {
			e.arrivalMu.RUnlock()
			return cs, true
		}
	}
	cs, ok := e.CompiledStories[qid]
	e.arrivalMu.RUnlock()
	return cs, ok
}

func (e *Engine) museumArrivalPool() []string {
	seen := make(map[string]bool, len(e.RosterList))
	pool := make([]string, 0, len(e.RosterList))
	for _, r := range e.RosterList {
		if r.BID == "" || r.BID == "fte_marissa_t1" || seen[r.BID] {
			continue
		}
		seen[r.BID] = true
		pool = append(pool, r.BID)
	}
	return pool
}

func (e *Engine) isValidMuseumArrivalEnemy(bid string) bool {
	if bid == "" || bid == "fte_marissa_t1" {
		return false
	}
	_, ok := e.RosterMap[bid]
	return ok
}

// RollMuseumArrivalEnemies picks 6 distinct bots from the museum roster, excluding team members when possible.
func (e *Engine) RollMuseumArrivalEnemies(exclude []string) []string {
	const count = 6
	pool := e.museumArrivalPool()
	if len(pool) == 0 {
		return nil
	}
	excl := make(map[string]bool, len(exclude))
	for _, b := range exclude {
		if b != "" {
			excl[b] = true
		}
	}
	cands := make([]string, 0, len(pool))
	for _, b := range pool {
		if !excl[b] {
			cands = append(cands, b)
		}
	}
	if len(cands) < count {
		cands = append([]string(nil), pool...)
	}

	e.arrivalMu.Lock()
	if e.arrivalRand == nil {
		e.arrivalRand = rand.New(rand.NewSource(time.Now().UnixNano()))
	}
	e.arrivalRand.Shuffle(len(cands), func(i, j int) {
		cands[i], cands[j] = cands[j], cands[i]
	})
	e.arrivalMu.Unlock()

	if len(cands) > count {
		cands = cands[:count]
	}
	return cands
}

func (e *Engine) buildMuseumArrivalStory(enemies []string, baseMeta *StoryMeta) *CompiledStory {
	const dim = 7
	n := len(museumArrivalNodes)
	idxByPos := make(map[[2]int]int, n)
	for i, p := range museumArrivalNodes {
		idxByPos[p] = i
	}

	grid := make([][]map[string]any, dim)
	for x := 0; x < dim; x++ {
		col := make([]map[string]any, dim)
		for y := 0; y < dim; y++ {
			idx, ok := idxByPos[[2]int{x, y}]
			if !ok {
				col[y] = map[string]any{"walkable": false, "hidden": true}
				continue
			}
			links := make([]any, 0, 1)
			if idx < n-1 {
				links = append(links, map[string]any{"x": museumArrivalNodes[idx+1][0], "y": museumArrivalNodes[idx+1][1]})
			}
			if idx == 0 {
				col[y] = map[string]any{
					"start":        true,
					"walkable":     true,
					"hidden":       false,
					"lab":          "起点 (Start)",
					"links":        links,
					"visibleLinks": links,
				}
				continue
			}
			eKey := enemies[idx-1]
			isFinal := idx == n-1
			label := "Encounter " + strconv.Itoa(idx)
			if isFinal {
				label = "Boss"
			}
			col[y] = map[string]any{
				"final":        isFinal,
				"walkable":     true,
				"hidden":       false,
				"lab":          label,
				"links":        links,
				"visibleLinks": links,
				"boss":         eKey,
				"entities": map[string]any{
					eKey: map[string]any{
						"key":              eKey,
						"character":        eKey,
						"entityType":       "boss",
						"parentEntityType": "boss",
						"isFinalBoss":      isFinal,
						"characters":       []any{eKey},
						"rank":             1,
						"level":            50,
						"sig_lvl":          100,
						"flvl":             0,
						"aiType":           0,
						"aiString":         "default",
						"aiPer":            BotAIPersonality(eKey),
						"mapOverride":      SanitizeArenaMap("", 111+x*13+y*7),
						"todIndex":         0,
					},
				},
			}
		}
		grid[x] = col
	}

	revealed := make([]map[string]int, n)
	path := make([]map[string]int, n)
	for i, p := range museumArrivalNodes {
		revealed[i] = map[string]int{"x": p[0], "y": p[1]}
		path[i] = map[string]int{"x": p[0], "y": p[1]}
	}
	encounters := make(map[string]StoryEncounterMeta, n-1)
	for i := 1; i < n; i++ {
		p := museumArrivalNodes[i]
		isFinal := i == n-1
		label := "Encounter " + strconv.Itoa(i)
		if isFinal {
			label = "Boss"
		}
		encounters[strconv.Itoa(p[0])+","+strconv.Itoa(p[1])] = StoryEncounterMeta{
			Key:       enemies[i-1],
			FinalBoss: isFinal,
			Label:     label,
		}
	}

	meta := StoryMeta{
		QID:           "1.1.1",
		Act:           1,
		Chapter:       1,
		ChapterSlot:   1,
		Mission:       1,
		FriendlyName:  "宿命降临",
		Description:   "宿命的初战。",
		Dim:           dim,
		StartX:        museumArrivalNodes[0][0],
		StartY:        museumArrivalNodes[0][1],
		WalkableCount: n,
		Revealed:      revealed,
		Encounters:    encounters,
	}
	if baseMeta != nil {
		if baseMeta.Act != 0 {
			meta.Act = baseMeta.Act
		}
		if baseMeta.Chapter != 0 {
			meta.Chapter = baseMeta.Chapter
		}
		if baseMeta.ChapterSlot != 0 {
			meta.ChapterSlot = baseMeta.ChapterSlot
		}
		if baseMeta.Mission != 0 {
			meta.Mission = baseMeta.Mission
		}
		meta.PortraitImage = baseMeta.PortraitImage
	}

	return &CompiledStory{
		Meta: meta,
		Board: StoryBoard{
			Dim:           dim,
			WalkableCount: n,
			Grid:          grid,
			Path:          path,
		},
		Dialogue: map[string]any{},
	}
}

// ApplyMuseumArrivalEnemies swaps the in-memory 1.1.1 board to the given 6 enemies (Museum only).
func (e *Engine) ApplyMuseumArrivalEnemies(enemies []string) bool {
	if !e.IsMuseum || len(enemies) != 6 {
		return false
	}
	for _, b := range enemies {
		if !e.isValidMuseumArrivalEnemy(b) {
			return false
		}
	}
	e.arrivalMu.Lock()
	var baseMeta *StoryMeta
	if cur, ok := e.CompiledStories["1.1.1"]; ok && cur != nil {
		m := cur.Meta
		baseMeta = &m
	}
	e.CompiledStories["1.1.1"] = e.buildMuseumArrivalStory(enemies, baseMeta)
	e.arrivalMu.Unlock()
	return true
}

// EnsureMuseumArrivalStory guarantees Museum 1.1.1 uses the 7-tile dialogue-free octagon board.
func (e *Engine) EnsureMuseumArrivalStory(enemies []string) []string {
	if !e.IsMuseum {
		return nil
	}
	if e.ApplyMuseumArrivalEnemies(enemies) {
		return enemies
	}
	picked := e.RollMuseumArrivalEnemies(nil)
	if len(picked) == 6 {
		e.ApplyMuseumArrivalEnemies(picked)
	}
	return picked
}

func (e *Engine) IsImportedStory(qid string) bool {
	if qid == "" {
		return false
	}
	_, ok := e.StoryAt(qid)
	return ok
}

func isBuiltinQuest(qid string) bool {
	switch qid {
	case "1.1.1", "1.1.2", "2.1.1", "2.2.1", "2.3.1", "2.3.2", "2.4.1":
		return true
	}
	return false
}

func (e *Engine) WalkableCount(qid string) int {
	if cs, ok := e.StoryAt(qid); ok {
		if cs.Meta.WalkableCount > 0 {
			return cs.Meta.WalkableCount
		}
		return 1
	}
	switch qid {
	case "2.2.1", "2.3.1", "2.3.2", "2.4.1":
		return 6
	default:
		return 5
	}
}

func (e *Engine) StoryProgressionOrder() []string {
	if len(e.StoryIndex.ProgressionOrder) > 0 {
		return e.StoryIndex.ProgressionOrder
	}
	return []string{"2.1.1", "2.2.1", "2.3.1", "2.3.2", "2.4.1"}
}

func (e *Engine) StoryUnlockAll() bool {
	if os.Getenv("TFTF_DEBUG_UNLOCK_ALL_STORIES") == "1" {
		return true
	}
	return e.StoryIndex.UnlockAll
}

func clearedPointsJSON(points []string) []map[string]int {
	out := make([]map[string]int, 0, len(points))
	for _, pt := range points {
		parts := strings.Split(pt, ",")
		x, y := 0, 1
		if len(parts) > 0 {
			if v, err := strconv.Atoi(strings.TrimSpace(parts[0])); err == nil {
				x = v
			}
		}
		if len(parts) > 1 {
			if v, err := strconv.Atoi(strings.TrimSpace(parts[1])); err == nil {
				y = v
			}
		}
		out = append(out, map[string]int{"x": x, "y": y})
	}
	return out
}

func containsStr(slice []string, target string) bool {
	for _, s := range slice {
		if s == target {
			return true
		}
	}
	return false
}

func (e *Engine) BuildQuestProgression(st *store.Store) map[string]any {
	state := st.LoadState()
	story := make(map[string]any, 32)

	makeEntry := func(qid string, unlocked, completed bool) map[string]any {
		expPts := state.Explored[qid]
		mastered := containsStr(state.MasteredQuests, qid)
		walkCnt := e.WalkableCount(qid)
		visCleared := 0
		if mastered {
			visCleared = walkCnt
		} else if len(expPts) > 0 {
			visCleared = len(expPts) + 1
			if visCleared > walkCnt {
				visCleared = walkCnt
			}
		}
		return map[string]any{
			"unlocked":            unlocked,
			"completed":           completed,
			"mastered":            mastered,
			"cleared":             clearedPointsJSON(expPts),
			"visibleClearedCount": visCleared,
		}
	}

	story["1.1.1"] = makeEntry("1.1.1", true, containsStr(state.CompletedQuests, "1.1.1"))
	prevCompleted := true
	unlockAll := e.StoryUnlockAll()
	for idx, qid := range e.StoryProgressionOrder() {
		unlocked := unlockAll || idx == 0 || prevCompleted
		completed := containsStr(state.CompletedQuests, qid)
		story[qid] = makeEntry(qid, unlocked, completed)
		prevCompleted = completed
	}

	out := map[string]any{
		"Story": story,
		"Event": e.EventProgression,
	}
	if !e.IsMuseum {
		out["Daily"] = e.BuildDailyQuestProgression(st, time.Now())
	}
	return out
}

// BuildQuestListBytes returns the full /quests/quest-list response bytes, dynamically appending
// today's Progression Edition Daily mission sets.
func (e *Engine) BuildQuestListBytes(st *store.Store, now time.Time) []byte {
	if len(e.QuestListBytes) == 0 {
		return nil
	}
	if e.IsMuseum || st == nil {
		return e.QuestListBytes
	}
	dc := e.EnsureDailyQuests(st, now)
	if dc == nil || len(dc.Sets) == 0 {
		return e.QuestListBytes
	}
	var doc map[string]any
	if err := json.Unmarshal(e.QuestListBytes, &doc); err != nil {
		return e.QuestListBytes
	}
	resList, ok := doc["result"].([]any)
	if !ok {
		return e.QuestListBytes
	}
	filtered := make([]any, 0, len(resList)+len(dc.Sets))
	for _, it := range resList {
		if m, ok := it.(map[string]any); ok {
			if cat, _ := m["category"].(string); cat == "Daily" {
				continue
			}
		}
		filtered = append(filtered, it)
	}
	for _, ds := range dc.Sets {
		filtered = append(filtered, ds)
	}
	doc["result"] = filtered
	raw, err := json.Marshal(doc)
	if err != nil {
		return e.QuestListBytes
	}
	return raw
}

func (e *Engine) QuestTerrainFor(qid string) BoardTerrain {
	if t, ok := e.QuestTerrain.Quests[qid]; ok && t.Theme != "" {
		return t
	}
	return e.QuestTerrain.Default
}

func oreFeedGold(klass string, tier int) int {
	var tbl []int
	if klass == "generic" {
		tbl = []int{78, 236, 974, 4764, 20243}
	} else {
		tbl = []int{221, 904, 3380, 13777, 58245}
	}
	idx := tier - 1
	if idx < 0 || idx >= len(tbl) {
		return 0
	}
	return tbl[idx]
}

func rewardAwardBucket(ore string, oreQ int, spk string, spkQ int) []map[string]any {
	return []map[string]any{
		{
			"redeems": []map[string]any{
				{"t": "ebp", "n": ore, "q": oreQ},
				{"t": "ebp", "n": spk, "q": spkQ},
			},
		},
	}
}

func (e *Engine) buildCompletionRewards(qid string) map[string]any {
	cfg, ok := e.StoryIndex.QuestRewards[qid]
	oreT, oreC, spkT, spkC, xpB := 2, 4, 1, 1, 200
	if ok {
		if cfg.OreTierMax > 0 {
			oreT = cfg.OreTierMax
		}
		if cfg.OreCount > 0 {
			oreC = cfg.OreCount
		}
		if cfg.SparkTier > 0 {
			spkT = cfg.SparkTier
		}
		if cfg.SparkCount > 0 {
			spkC = cfg.SparkCount
		}
		if cfg.XPBoss > 0 {
			xpB = cfg.XPBoss
		}
	}
	lowT := maxInt(1, oreT-1)
	estFeed := (oreC*oreFeedGold("generic", lowT) + oreC*oreFeedGold("generic", oreT)) * 3
	// Match gamedata.lbl:2182 exactly: (ore_c * ore_feed_gold("generic", low_t) + ore_feed_gold("generic", ore_t)) * 3
	estFeed = (oreC*oreFeedGold("generic", lowT) + oreFeedGold("generic", oreT)) * 3
	firstG := maxInt(1000, estFeed/5)
	mastSpkT := spkT + 1
	if mastSpkT > 4 {
		mastSpkT = 4
	}
	return map[string]any{
		"firstXP":              xpB,
		"firstGold":            firstG,
		"masteryXP":            xpB,
		"masteryGold":          firstG,
		"_firstItemAwards":     rewardAwardBucket("ore_generic_t"+strconv.Itoa(oreT), oreC, "spark_brawler_t"+strconv.Itoa(spkT), spkC),
		"_masteryItemAwards":   rewardAwardBucket("ore_brawler_t"+strconv.Itoa(oreT), oreC, "spark_brawler_t"+strconv.Itoa(mastSpkT), spkC),
		"_potentialItemAwards": rewardAwardBucket("ore_generic_t"+strconv.Itoa(lowT), maxInt(2, oreC/2), "spark_brawler_t"+strconv.Itoa(spkT), 1),
	}
}

// SpecialQuestRule defines team and combat constraints for Museum special quests (1.1.3-1.1.7).
type SpecialQuestRule struct {
	IsNonLeisure    bool
	MinTeamSize     int
	MaxTeamSize     int
	AllowedHeroBIDs []string
}

func (e *Engine) SpecialQuestRuleFor(qid string) SpecialQuestRule {
	switch qid {
	case "1.1.3", "1.1.4", "1.1.6":
		return SpecialQuestRule{IsNonLeisure: true, MinTeamSize: 1, MaxTeamSize: 1}
	case "1.1.5":
		return SpecialQuestRule{
			IsNonLeisure:    true,
			MinTeamSize:     1,
			MaxTeamSize:     1,
			AllowedHeroBIDs: []string{"rodimusprime_gs_mp09"},
		}
	case "1.1.7":
		return SpecialQuestRule{IsNonLeisure: true, MinTeamSize: 1, MaxTeamSize: 5}
	default:
		return SpecialQuestRule{IsNonLeisure: false, MinTeamSize: 1, MaxTeamSize: 5}
	}
}

// EnforceQuestTeam clamps/filters a team according to special quest rules (e.g. 1.1.5 Rodimus-only, 1.1.3/4/6 solo).
func (e *Engine) EnforceQuestTeam(qid string, team []string) []string {
	rule := e.SpecialQuestRuleFor(qid)
	if len(rule.AllowedHeroBIDs) > 0 {
		allowed := make(map[string]bool, len(rule.AllowedHeroBIDs))
		for _, b := range rule.AllowedHeroBIDs {
			allowed[b] = true
		}
		out := make([]string, 0, rule.MaxTeamSize)
		for _, b := range team {
			if allowed[b] {
				out = append(out, b)
			}
		}
		if len(out) == 0 {
			out = append(out, rule.AllowedHeroBIDs[0])
		}
		if rule.MaxTeamSize > 0 && len(out) > rule.MaxTeamSize {
			out = out[:rule.MaxTeamSize]
		}
		return out
	}
	res := e.ResolveTeam(team)
	if rule.MaxTeamSize > 0 && len(res) > rule.MaxTeamSize {
		return res[:rule.MaxTeamSize]
	}
	return res
}

// BuildActiveTeamMap builds a single activeTeams entry for quest-detail / updates payloads.
func (e *Engine) BuildActiveTeamMap(aid string, bids []string, st *store.Store) map[string]any {
	progress := st.LoadAllHeroProgress()
	heroMap := make(map[string]any, len(bids))
	for _, bid := range bids {
		heroMap[bid] = e.BuildHeroEntryWithForge(st, bid, progress)
	}
	return map[string]any{
		"aid":    aid,
		"type":   "pve",
		"modes":  []string{"PvE"},
		"heroes": heroMap,
		"expire": 0,
	}
}

func (e *Engine) computeStoryRecommendedPI(cs *CompiledStory) (recPartyPI, recMasteryPI int) {
	if cs == nil {
		return 0, 0
	}
	var sumPI, maxPI, bossPI, count int
	for _, col := range cs.Board.Grid {
		for _, tile := range col {
			if tile == nil {
				continue
			}
			ents, ok := tile["entities"].(map[string]any)
			if !ok {
				continue
			}
			for _, rawEnt := range ents {
				ent, ok := rawEnt.(map[string]any)
				if !ok {
					continue
				}
				key, _ := ent["key"].(string)
				if key == "" {
					continue
				}
				lvl := jsonInt(ent["level"], 1)
				if lvl < 1 {
					lvl = 1
				}
				var pi int
				if e.IsMuseum {
					pi = e.BotRating(key, lvl)
				} else {
					entry := e.LookupRoster(key)
					star := entry.Star
					if star <= 0 {
						star = BIDStar(key)
					}
					if star < 1 {
						star = 1
					}
					rank := jsonInt(ent["rank"], 1)
					if rank < 1 {
						rank = 1
					}
					flvl := jsonInt(ent["flvl"], 0)
					stats := e.StatAt(key, star, rank, lvl, flvl)
					pi = CalcRatingParts(stats.HP, stats.Atk, 100).Rating
				}
				if pi <= 0 {
					continue
				}
				sumPI += pi
				count++
				if pi > maxPI {
					maxPI = pi
				}
				if fb, _ := ent["isFinalBoss"].(bool); fb && pi > bossPI {
					bossPI = pi
				}
			}
		}
	}
	if count == 0 {
		return 0, 0
	}
	avgPI := float64(sumPI) / float64(count)
	anchor := float64(bossPI)
	if anchor <= 0 {
		anchor = float64(maxPI)
	}
	if avgPI > anchor {
		anchor = avgPI
	}
	recPartyPI = int(math.Round(anchor*2.5/10.0)) * 10
	if recPartyPI < maxPI {
		recPartyPI = maxPI
	}
	if recPartyPI < 100 {
		recPartyPI = 100
	}
	recMasteryPI = int(math.Round(float64(recPartyPI)*1.15/10.0)) * 10
	return recPartyPI, recMasteryPI
}

func (e *Engine) BuildImportedStorySummary(qid, setID string) map[string]any {
	cs, _ := e.StoryAt(qid)
	if cs == nil {
		cs = &CompiledStory{Dialogue: map[string]any{}}
	}
	if setID == "" {
		setID = "custom_story_act1"
	}
	act := cs.Meta.Act
	if act == 0 {
		act = 1
	}
	chapter := cs.Meta.ChapterSlot
	if chapter == 0 {
		chapter = cs.Meta.Chapter
	}
	if chapter == 0 {
		chapter = 1
	}
	mission := cs.Meta.Mission
	if mission == 0 {
		mission = 1
	}
	name := cs.Meta.FriendlyName
	if name == "" {
		name = qid
	}
	cat := "Story"
	if setID == "special_karmasix" {
		cat = "Event"
	}
	terrain := e.QuestTerrainFor(qid)
	rule := e.SpecialQuestRuleFor(qid)
	bossTable := map[string]any{}
	for _, col := range cs.Board.Grid {
		for _, tile := range col {
			if tile == nil {
				continue
			}
			if ents, ok := tile["entities"].(map[string]any); ok {
				for ek, rawEnt := range ents {
					if ent, ok := rawEnt.(map[string]any); ok {
						if fb, _ := ent["isFinalBoss"].(bool); fb {
							bossTable[ek] = ent
							break
						}
					}
				}
			}
			if len(bossTable) > 0 {
				break
			}
		}
		if len(bossTable) > 0 {
			break
		}
	}
	recPartyPI, recMasteryPI := e.computeStoryRecommendedPI(cs)
	summary := map[string]any{
		"id":                   qid,
		"setId":                setID,
		"hash":                 "custom-story-h1",
		"act":                  act,
		"chapter":              chapter,
		"mission":              mission,
		"missionIndex":         mission,
		"index":                mission,
		"teamSizeMax":          rule.MaxTeamSize,
		"friendlyName":         name,
		"description":          cs.Meta.Description,
		"category":             cat,
		"difficulty":           "normal",
		"energyPerTile":        0,
		"minXpPerTile":         1,
		"maxXpPerTile":         2,
		"minHealthPerTile":     100,
		"maxHealthPerTile":     100,
		"image":                cs.Meta.PortraitImage,
		"theme":                terrain.Theme,
		"todIndex":             terrain.TOD,
		"isLeisure":            !rule.IsNonLeisure,
		"recommendedPartyPI":   recPartyPI,
		"recommendedMasteryPI": recMasteryPI,
		"bossTable":            bossTable,
		"completionRewards":    e.buildCompletionRewards(qid),
		"dialogueTable":        cs.Dialogue,
	}
	if rule.IsNonLeisure {
		summary["minTeamSize"] = rule.MinTeamSize
		summary["maxTeamSize"] = rule.MaxTeamSize
		summary["teamSizeMin"] = rule.MinTeamSize
		summary["teamSettings"] = map[string]any{
			"v":           1,
			"minTeamSize": rule.MinTeamSize,
			"maxTeamSize": rule.MaxTeamSize,
			"teamSizeMin": rule.MinTeamSize,
			"teamSizeMax": rule.MaxTeamSize,
			"presetTeam":  false,
		}
		if len(rule.AllowedHeroBIDs) > 0 {
			summary["restrictions"] = []map[string]any{
				{"type": "blueprint", "allowed": rule.AllowedHeroBIDs},
			}
		}
	}
	return summary
}

func (e *Engine) BuildImportedStoryMap(qid string, enemyHPs map[string]float64) map[string]any {
	cs, _ := e.StoryAt(qid)
	if cs == nil {
		cs = &CompiledStory{Dialogue: map[string]any{}}
	}
	dim := cs.Board.Dim
	if dim == 0 {
		dim = 5
	}
	wcount := cs.Board.WalkableCount
	if wcount == 0 {
		wcount = 1
	}

	// Deep-copy grid only where needed and inject damaged enemy HP.
	grid := make([][]map[string]any, len(cs.Board.Grid))
	for x, col := range cs.Board.Grid {
		rowCopy := make([]map[string]any, len(col))
		for y, tile := range col {
			if !e.IsMuseum && len(enemyHPs) > 0 {
				if eHP, ok := enemyHPs[qid+"|"+strconv.Itoa(x)+","+strconv.Itoa(y)]; ok && eHP < 0.999 {
					rowCopy[y] = cloneTileWithEnemyHP(tile, eHP)
					continue
				}
			}
			rowCopy[y] = tile
		}
		grid[x] = rowCopy
	}

	// Match gamedata.lbl map_with_scenery padding + scenery_anchors for dim < 8 (scenery_pad = 6).
	outDim := dim
	if dim < 8 {
		const pad = 6
		outDim = dim + pad
		padded := make([][]map[string]any, outDim)
		for r := 0; r < outDim; r++ {
			row := make([]map[string]any, outDim)
			if r < len(grid) {
				copy(row, grid[r])
				for c := len(grid[r]); c < outDim; c++ {
					row[c] = map[string]any{"walkable": false, "hidden": true}
				}
			} else {
				for c := 0; c < outDim; c++ {
					row[c] = map[string]any{"walkable": false, "hidden": true}
				}
			}
			padded[r] = row
		}
		e.applyScenery(qid, padded, outDim)
		grid = padded
	}

	return map[string]any{
		"hash":                 "qm_" + qid,
		"v":                    1,
		"mapHash":              "qm_" + qid,
		"gridDimension":        outDim,
		"grid":                 grid,
		"walkableCount":        wcount,
		"visibleWalkableCount": wcount,
		"pathData":             buildStoryPathData(cs),
		"overrideZoom":         0,
	}
}

func buildStoryPathData(cs *CompiledStory) []map[string]any {
	if cs != nil && len(cs.Board.Grid) > 0 {
		grid := cs.Board.Grid
		sx, sy := cs.Meta.StartX, cs.Meta.StartY
		foundStart := false
		for x, row := range grid {
			for y, tile := range row {
				if st, _ := tile["start"].(bool); st {
					sx, sy = x, y
					foundStart = true
					break
				}
			}
			if foundStart {
				break
			}
		}
		if foundStart {
			var allPaths []map[string]any
			const maxPaths = 32
			visited := map[string]bool{}
			var dfs func(x, y int, cur []map[string]int)
			dfs = func(x, y int, cur []map[string]int) {
				if len(allPaths) >= maxPaths {
					return
				}
				if x < 0 || x >= len(grid) || y < 0 || y >= len(grid[x]) {
					return
				}
				key := strconv.Itoa(x) + "," + strconv.Itoa(y)
				if visited[key] {
					return
				}
				tile := grid[x][y]
				if tile == nil {
					return
				}
				nextCur := append(append([]map[string]int(nil), cur...), map[string]int{"x": x, "y": y})
				var fwd [][2]int
				switch rawLinks := tile["links"].(type) {
				case []any:
					for _, raw := range rawLinks {
						switch m := raw.(type) {
						case map[string]any:
							lx, _ := m["x"].(float64)
							ly, _ := m["y"].(float64)
							lkKey := strconv.Itoa(int(lx)) + "," + strconv.Itoa(int(ly))
							if !visited[lkKey] {
								fwd = append(fwd, [2]int{int(lx), int(ly)})
							}
						case map[string]int:
							lkKey := strconv.Itoa(m["x"]) + "," + strconv.Itoa(m["y"])
							if !visited[lkKey] {
								fwd = append(fwd, [2]int{m["x"], m["y"]})
							}
						}
					}
				case []map[string]int:
					for _, m := range rawLinks {
						lkKey := strconv.Itoa(m["x"]) + "," + strconv.Itoa(m["y"])
						if !visited[lkKey] {
							fwd = append(fwd, [2]int{m["x"], m["y"]})
						}
					}
				}
				isFinal, _ := tile["final"].(bool)
				if isFinal || len(fwd) == 0 {
					allPaths = append(allPaths, map[string]any{"path": nextCur})
					return
				}
				visited[key] = true
				for _, nb := range fwd {
					dfs(nb[0], nb[1], nextCur)
				}
				delete(visited, key)
			}
			dfs(sx, sy, nil)
			if len(allPaths) > 0 {
				return allPaths
			}
		}
	}
	path := []map[string]int{}
	if cs != nil && cs.Board.Path != nil {
		path = cs.Board.Path
	}
	return []map[string]any{{"path": path}}
}

func (e *Engine) applyScenery(qid string, grid [][]map[string]any, n int) {
	pieces := e.StoryScenery[qid]
	if len(pieces) == 0 {
		return
	}
	taken := make(map[string]bool)
	for r := 0; r < n; r++ {
		for c := 0; c < n; c++ {
			if w, _ := grid[r][c]["walkable"].(bool); w {
				taken[strconv.Itoa(r)+","+strconv.Itoa(c)] = true
			}
		}
	}
	anchors := make(map[string]SceneryPiece)
	for _, p := range pieces {
		if p.X < 0 || p.Y < 0 || p.X >= n || p.Y >= n {
			continue
		}
		if p.Rot != 180 && !(p.Rot == 0 && p.X+p.W <= n && p.Y+p.L <= n) {
			continue
		}
		step := 1
		if p.Rot == 180 {
			step = -1
		}
		fits := true
		cells := make([]string, 0, p.W*p.L)
		for i := 0; i < p.W && fits; i++ {
			for j := 0; j < p.L; j++ {
				cx := p.X + i*step
				cy := p.Y + j*step
				if cx >= 0 && cy >= 0 {
					key := strconv.Itoa(cx) + "," + strconv.Itoa(cy)
					if taken[key] {
						fits = false
						break
					}
					cells = append(cells, key)
				}
			}
		}
		if !fits {
			continue
		}
		for _, cell := range cells {
			taken[cell] = true
		}
		anchors[strconv.Itoa(p.X)+","+strconv.Itoa(p.Y)] = p
	}
	for r := 0; r < n; r++ {
		for c := 0; c < n; c++ {
			if p, ok := anchors[strconv.Itoa(r)+","+strconv.Itoa(c)]; ok {
				tc := make(map[string]any, len(grid[r][c])+1)
				for k, v := range grid[r][c] {
					tc[k] = v
				}
				tc["renderTemplate"] = map[string]any{"id": p.ID, "rot": p.Rot}
				grid[r][c] = tc
			}
		}
	}
}

func cloneTileWithEnemyHP(tile map[string]any, eHP float64) map[string]any {
	entsRaw, ok := tile["entities"].(map[string]any)
	if !ok {
		return tile
	}
	tc := make(map[string]any, len(tile))
	for k, v := range tile {
		tc[k] = v
	}
	newEnts := make(map[string]any, len(entsRaw))
	for ek, ev := range entsRaw {
		if em, ok := ev.(map[string]any); ok {
			emc := make(map[string]any, len(em)+2)
			for k, v := range em {
				emc[k] = v
			}
			emc["hp"] = eHP
			emc["health"] = eHP
			newEnts[ek] = emc
		} else {
			newEnts[ek] = ev
		}
	}
	tc["entities"] = newEnts
	return tc
}

func (e *Engine) buildQuestTeamMap(bids []string, heroHPs map[string]float64) map[string]any {
	sigLvl := 0
	if e.IsMuseum {
		sigLvl = 100
	}
	out := make(map[string]any, len(bids))
	for _, bid := range bids {
		var stats Stats
		if e.IsMuseum {
			stats = e.StatAt(bid, e.LookupRoster(bid).Star, 6, 60, 100)
		} else {
			stats = e.StatAt(bid, e.LookupRoster(bid).Star, 1, 1, 0)
		}
		pi := CalcRatingParts(stats.HP, stats.Atk, sigLvl).Rating
		hpVal := 1.0
		if !e.IsMuseum {
			if saved, ok := heroHPs[bid]; ok {
				hpVal = saved
			}
		}
		out[bid] = map[string]any{
			"hp":        hpVal,
			"pi":        pi,
			"sig_lvl":   sigLvl,
			"stat_mods": e.BotAbilities(bid),
			"sig_mods":  []string{},
		}
	}
	return out
}

// IsQuestFinalBossCompleted reports whether pos is already on a completed final-boss tile.
func (e *Engine) IsQuestFinalBossCompleted(pos store.Position) bool {
	if !pos.Completed {
		return false
	}
	cs, ok := e.StoryAt(pos.QID)
	if !ok || cs == nil {
		return false
	}
	if enc, exists := cs.Meta.Encounters[strconv.Itoa(pos.X)+","+strconv.Itoa(pos.Y)]; exists && enc.FinalBoss {
		return true
	}
	return false
}

// BuildActivePvEQuestReply restores millisecond-fast in-progress PvE quest resume for compiled stories.
// Returns (payload, handled). When handled is false, caller should fall back to Legible.
func (e *Engine) BuildActivePvEQuestReply(st *store.Store) (map[string]any, bool) {
	// If an AvE operation is currently active, let Legible handle AvE merging.
	if rawAve, err := os.ReadFile(filepath.Join(st.Dir, ".fakeserver-ave.json")); err == nil {
		var aveDoc map[string]any
		if json.Unmarshal(rawAve, &aveDoc) == nil {
			if joined, _ := aveDoc["joined"].(bool); joined {
				return nil, false
			}
		}
	}

	state := st.LoadState()
	qid := state.ActiveQID
	if qid == "" {
		return map[string]any{}, true
	}
	var pos *store.Position
	for i := range state.Positions {
		if state.Positions[i].QID == qid {
			pos = &state.Positions[i]
			break
		}
	}
	if pos == nil {
		return map[string]any{}, true
	}
	if e.IsMuseum && qid == "1.1.1" {
		if saved := st.LoadMuseumArrivalEnemies(); len(saved) == 6 {
			e.ApplyMuseumArrivalEnemies(saved)
		}
	}
	if IsDailyQuestID(qid) && !e.IsMuseum {
		e.EnsureDailyQuests(st, time.Now())
	}
	cs, ok := e.StoryAt(qid)
	if !ok {
		// Non-compiled legacy quest: return empty quickly or fallback.
		return map[string]any{}, true
	}
	// If already completed on the final boss tile, quest is no longer active.
	if e.IsQuestFinalBossCompleted(*pos) {
		return map[string]any{}, true
	}

	team := e.EnforceQuestTeam(qid, e.ResolveTeam(st.GetSavedQuestTeam()))
	heroHPs := st.LoadQuestHeroHPs()
	enemyHPs := st.LoadQuestEnemyHPs()

	qmap := e.BuildImportedStoryMap(qid, enemyHPs)
	setID := "custom_story_act1"
	setHash := "custom-story-h1"
	cat := "Story"
	var summary map[string]any
	if IsDailyQuestID(qid) && !e.IsMuseum {
		cat = "Daily"
		if spec, ok := e.DailyRewardSpecFor(st, qid, time.Now()); ok {
			setID = spec.SetID
			setHash = "daily-h-" + qid
		}
		summary, _ = e.DailySummaryFor(st, qid, time.Now())
	} else if qid == "1.1.2" || qid == "1.1.3" || qid == "1.1.4" || qid == "1.1.5" || qid == "1.1.6" || qid == "1.1.7" {
		setID = "special_karmasix"
		setHash = "h_special_karmasix"
		cat = "Event"
	} else if qid == "1.1.1" || qid == "9.1.1" {
		setHash = "h1"
	}
	if summary == nil {
		summary = e.BuildImportedStorySummary(qid, setID)
	}
	startPt := strconv.Itoa(cs.Meta.StartX) + "," + strconv.Itoa(cs.Meta.StartY)
	clearedPts := append([]string(nil), pos.Cleared...)
	hasStart := false
	for _, p := range clearedPts {
		if p == startPt {
			hasStart = true
			break
		}
	}
	if !hasStart {
		clearedPts = append([]string{startPt}, clearedPts...)
	}
	cleared := clearedPointsJSON(clearedPts)
	prevPts := append([]string(nil), state.Explored[qid]...)
	if len(prevPts) > 0 {
		hasPrevStart := false
		for _, p := range prevPts {
			if p == startPt {
				hasPrevStart = true
				break
			}
		}
		if !hasPrevStart {
			prevPts = append([]string{startPt}, prevPts...)
		}
	}
	prevCleared := clearedPointsJSON(prevPts)
	revealed := cs.Meta.Revealed
	if revealed == nil {
		revealed = []map[string]int{}
	}
	strongest := ""
	if len(team) > 0 {
		strongest = team[0]
	}
	curPos := map[string]int{"x": pos.X, "y": pos.Y}
	user := map[string]any{
		"name":          "Commander",
		"tag":           "",
		"strongestHero": strongest,
		"currentPos":    curPos,
		"team":          e.buildQuestTeamMap(team, heroHPs),
		"points":        0,
	}
	progression := map[string]any{
		"version":           1,
		"currentPos":        curPos,
		"cleared":           cleared,
		"previouslyCleared": prevCleared,
		"revealed":          revealed,
		"users": map[string]any{
			LocalUID: user,
		},
	}
	if pos.Pending {
		bx, by := pos.BattleCoords()
		if enc, exists := cs.Meta.Encounters[strconv.Itoa(bx)+","+strconv.Itoa(by)]; exists && enc.Key != "" {
			ehp := 1.0
			if !e.IsMuseum {
				if v, ok := enemyHPs[qid+"|"+strconv.Itoa(bx)+","+strconv.Itoa(by)]; ok {
					ehp = v
				}
			}
			battlePos := map[string]int{"x": bx, "y": by}
			user["currentBattleId"] = enc.Key
			user["currentBattlePos"] = battlePos
			user["currentBattleState"] = "activated"
			progression["currentBattleId"] = enc.Key
			progression["currentBattlePos"] = battlePos
			progression["currentBattleEnemy"] = map[string]any{"id": enc.Key}
			progression["currentBattleEnemyHealth"] = ehp
		}
	}

	progress := st.LoadAllHeroProgress()
	heroes := make(map[string]any, len(team))
	for _, bid := range team {
		ent := e.BuildHeroEntryWithForge(st, bid, progress)
		if !e.IsMuseum {
			if hp, ok := heroHPs[bid]; ok {
				ent["hp"] = hp
			} else {
				ent["hp"] = 1.0
			}
		}
		heroes[bid] = ent
	}
	teamDataEntry := map[string]any{
		"aid":    qid + "-0",
		"type":   "pve",
		"modes":  []any{"PvE"},
		"heroes": heroes,
		"expire": 0,
	}
	teamData := map[string]any{
		"aid":     qid + "-0",
		"type":    "pve",
		"modes":   []any{"PvE"},
		"heroes":  heroes,
		"expire":  0,
		"updates": map[string]any{"activeTeams": []any{teamDataEntry}},
	}

	now := time.Now().Unix()
	instance := map[string]any{
		"id":                qid,
		"qid":               qid,
		"index":             0,
		"instanceIndex":     0,
		"phase":             0,
		"startTime":         now,
		"expiryTime":        0,
		"data":              summary,
		"map":               qmap,
		"progression":       progression,
		"version":           1,
		"currentPos":        curPos,
		"cleared":           cleared,
		"previouslyCleared": prevCleared,
		"revealed":          revealed,
		"users":             progression["users"],
	}
	activeQuest := map[string]any{
		"_id":               qid,
		"t":                 now,
		"expiry":            0,
		"uniqueId":          qid,
		"id":                qid,
		"qid":               qid,
		"setId":             setID,
		"hash":              setHash,
		"phase":             0,
		"category":          cat,
		"data":              summary,
		"map":               qmap,
		"progression":       progression,
		"instances":         []map[string]any{instance},
		"teamData":          teamData,
		"version":           1,
		"currentPos":        curPos,
		"cleared":           cleared,
		"previouslyCleared": prevCleared,
		"revealed":          revealed,
		"users":             progression["users"],
	}
	return map[string]any{
		"activeQuests": map[string]any{
			qid: activeQuest,
		},
	}, true
}

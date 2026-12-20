package gamedata

import (
	"encoding/json"
	"os"
	"path/filepath"
	"strconv"
	"strings"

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

func (e *Engine) IsImportedStory(qid string) bool {
	if qid == "" {
		return false
	}
	_, ok := e.CompiledStories[qid]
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
	if cs, ok := e.CompiledStories[qid]; ok {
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
		visCleared := len(expPts)
		if mastered || visCleared > walkCnt {
			visCleared = walkCnt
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

	return map[string]any{
		"Story": story,
		"Event": e.EventProgression,
	}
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

func (e *Engine) BuildImportedStorySummary(qid, setID string) map[string]any {
	cs := e.CompiledStories[qid]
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
	return map[string]any{
		"id":                qid,
		"setId":             setID,
		"hash":              "custom-story-h1",
		"act":               act,
		"chapter":           chapter,
		"mission":           mission,
		"missionIndex":      mission,
		"index":             mission,
		"teamSizeMax":       5,
		"friendlyName":      name,
		"description":       cs.Meta.Description,
		"category":          cat,
		"difficulty":        "normal",
		"energyPerTile":     0,
		"minXpPerTile":      1,
		"maxXpPerTile":      2,
		"minHealthPerTile":  100,
		"maxHealthPerTile":  100,
		"image":             cs.Meta.PortraitImage,
		"theme":             terrain.Theme,
		"todIndex":          terrain.TOD,
		"completionRewards": e.buildCompletionRewards(qid),
		"dialogueTable":     cs.Dialogue,
	}
}

func (e *Engine) BuildImportedStoryMap(qid string, enemyHPs map[string]float64) map[string]any {
	cs := e.CompiledStories[qid]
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

	path := cs.Board.Path
	if path == nil {
		path = []map[string]int{}
	}
	return map[string]any{
		"hash":                 "qm_" + qid,
		"v":                    1,
		"mapHash":              "qm_" + qid,
		"gridDimension":        outDim,
		"grid":                 grid,
		"walkableCount":        wcount,
		"visibleWalkableCount": wcount,
		"pathData":             []map[string]any{{"path": path}},
		"overrideZoom":         0,
	}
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
	cs, ok := e.CompiledStories[qid]
	if !ok {
		// Non-compiled legacy quest: return empty quickly or fallback.
		return map[string]any{}, true
	}
	// If already completed on the final boss tile, quest is no longer active.
	if pos.Completed {
		if enc, exists := cs.Meta.Encounters[strconv.Itoa(pos.X)+","+strconv.Itoa(pos.Y)]; exists && enc.FinalBoss {
			return map[string]any{}, true
		}
	}

	team := e.ResolveTeam(st.GetSavedQuestTeam())
	heroHPs := st.LoadQuestHeroHPs()
	enemyHPs := st.LoadQuestEnemyHPs()

	qmap := e.BuildImportedStoryMap(qid, enemyHPs)
	summary := e.BuildImportedStorySummary(qid, "custom_story_act1")
	cleared := clearedPointsJSON(pos.Cleared)
	revealed := cs.Meta.Revealed
	if revealed == nil {
		revealed = []map[string]int{}
	}
	strongest := ""
	if len(team) > 0 {
		strongest = team[0]
	}
	curPos := map[string]int{"x": pos.X, "y": pos.Y}
	users := map[string]any{
		"1000000000001": map[string]any{
			"name":          "Commander",
			"tag":           "",
			"strongestHero": strongest,
			"currentPos":    curPos,
			"team":          e.buildQuestTeamMap(team, heroHPs),
			"points":        0,
		},
	}
	progression := map[string]any{
		"version":           1,
		"currentPos":        curPos,
		"cleared":           cleared,
		"previouslyCleared": []map[string]int{},
		"revealed":          revealed,
		"users":             users,
	}
	instance := map[string]any{
		"id":                qid,
		"qid":               qid,
		"index":             0,
		"instanceIndex":     0,
		"phase":             0,
		"startTime":         0,
		"expiryTime":        0,
		"data":              summary,
		"map":               qmap,
		"progression":       progression,
		"version":           1,
		"currentPos":        curPos,
		"cleared":           cleared,
		"previouslyCleared": []map[string]int{},
		"revealed":          revealed,
		"users":             users,
	}
	activeQuest := map[string]any{
		"uniqueId":    qid,
		"qid":         qid,
		"id":          qid,
		"category":    "PvE",
		"mode":        "PvE",
		"setId":       "custom_story_act1",
		"hash":        "custom-story-h1",
		"phase":       0,
		"data":        summary,
		"map":         qmap,
		"progression": map[string]any{},
		"instances":   []map[string]any{instance},
	}
	return map[string]any{
		"activeQuests": map[string]any{
			qid: activeQuest,
		},
	}, true
}

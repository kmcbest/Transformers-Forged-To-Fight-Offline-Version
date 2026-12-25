package gamedata

import (
	"fmt"
	"path/filepath"
	"strconv"
	"strings"
	"time"

	"tftf-server/internal/store"
)

// MasteryCatalog is loaded from Server/data/masteries_catalog.json.
type MasteryCatalog struct {
	Version     int                       `json:"version"`
	UnlockLevel int                       `json:"unlockLevel"`
	MaxPoints   int                       `json:"maxPoints"`
	TreeClasses []map[string]any          `json:"treeClasses"`
	Trees       []MasteryTreeDef          `json:"trees"`
	Nodes       []MasteryNodeDef          `json:"nodes"`
	BuffDefs    map[string]map[string]any `json:"buffDefs"`

	nodeByID    map[string]*MasteryNodeDef
	treeByID    map[string]*MasteryTreeDef
	treeByNode  map[string]string
}

type MasteryTreeDef struct {
	ID          string         `json:"id"`
	ClassID     string         `json:"classId"`
	Name        string         `json:"name"`
	Description string         `json:"description"`
	LayoutData  map[string]any `json:"layoutData"`
	Nodes       []string       `json:"nodes"`
}

type MasteryRedeemer struct {
	Type     string `json:"type"`
	Data     string `json:"data"`
	Quantity int    `json:"quantity"`
}

type MasteryNodeReq struct {
	NodeID    string `json:"nodeId"`
	NodeLevel int    `json:"nodeLevel"`
}

type MasteryClassSpend struct {
	ClassID string `json:"classId"`
	Value   int    `json:"value"`
}

type MasteryLevelDef struct {
	NodeID        string              `json:"nodeId"`
	Level         int                 `json:"level"`
	ReqLvl        int                 `json:"reqLvl"`
	Description   string              `json:"description"`
	Cost          []MasteryRedeemer   `json:"cost"`
	UnlockCost    []MasteryRedeemer   `json:"unlockCost"`
	ReqNodes      []MasteryNodeReq    `json:"reqNodes"`
	ReqClassSpend []MasteryClassSpend `json:"reqClassSpend"`
	Grants        []MasteryRedeemer   `json:"grants"`
	Ungrants      []MasteryRedeemer   `json:"ungrants"`
	Params        map[string]float64  `json:"params"`
}

type MasteryNodeDef struct {
	ID          string            `json:"id"`
	Type        string            `json:"type"`
	Status      string            `json:"status"`
	Name        string            `json:"name"`
	Description string            `json:"description"`
	Frame       string            `json:"frame"`
	Icon        string            `json:"icon"`
	Tier        int               `json:"tier"`
	Levels      []MasteryLevelDef `json:"levels"`
}

func (e *Engine) loadMasteryData(dataDir string) {
	var cat MasteryCatalog
	if err := readJSONFile(filepath.Join(dataDir, "masteries_catalog.json"), &cat); err != nil {
		return
	}
	if cat.UnlockLevel <= 0 {
		cat.UnlockLevel = 5
	}
	if cat.MaxPoints <= 0 {
		cat.MaxPoints = 56
	}
	cat.nodeByID = make(map[string]*MasteryNodeDef, len(cat.Nodes))
	for i := range cat.Nodes {
		cat.nodeByID[cat.Nodes[i].ID] = &cat.Nodes[i]
	}
	cat.treeByID = make(map[string]*MasteryTreeDef, len(cat.Trees))
	cat.treeByNode = make(map[string]string, len(cat.Nodes))
	for i := range cat.Trees {
		t := &cat.Trees[i]
		cat.treeByID[t.ID] = t
		for _, nid := range t.Nodes {
			cat.treeByNode[nid] = t.ID
		}
	}
	e.Masteries = &cat
}

// MasteryPointsTotal returns total SP earned at cmdrLevel (Lv5..60 => 1..56; Museum => 56).
func (e *Engine) MasteryPointsTotal(cmdrLevel int) int {
	maxPts := 56
	unlockLvl := 5
	if e.Masteries != nil {
		if e.Masteries.MaxPoints > 0 {
			maxPts = e.Masteries.MaxPoints
		}
		if e.Masteries.UnlockLevel > 0 {
			unlockLvl = e.Masteries.UnlockLevel
		}
	}
	if e.IsMuseum {
		return maxPts
	}
	if cmdrLevel < unlockLvl {
		return 0
	}
	pts := cmdrLevel - unlockLvl + 1
	if pts > maxPts {
		pts = maxPts
	}
	return pts
}

func MasteryPointsSpent(ms store.MasteriesState) int {
	total := 0
	for _, nodes := range ms.Active {
		for _, lvls := range nodes {
			for _, on := range lvls {
				if on {
					total++
				}
			}
		}
	}
	return total
}

func MasteryPointsSpentInTree(ms store.MasteriesState, treeID string) int {
	total := 0
	for _, lvls := range ms.Active[treeID] {
		for _, on := range lvls {
			if on {
				total++
			}
		}
	}
	return total
}

func (e *Engine) MasteryPointsRemaining(st *store.Store, cmdrLevel int) int {
	ms := st.LoadMasteries()
	rem := e.MasteryPointsTotal(cmdrLevel) - MasteryPointsSpent(ms)
	if rem < 0 {
		return 0
	}
	return rem
}

func (e *Engine) masteryClassSpend(ms store.MasteriesState, classID string) int {
	if e.Masteries == nil {
		return 0
	}
	total := 0
	for _, t := range e.Masteries.Trees {
		if t.ClassID == classID {
			total += MasteryPointsSpentInTree(ms, t.ID)
		}
	}
	return total
}

func (e *Engine) isNodeLevelUnlocked(ms store.MasteriesState, node *MasteryNodeDef, lvlDef *MasteryLevelDef) bool {
	if e.IsMuseum {
		return true
	}
	if len(lvlDef.UnlockCost) == 0 {
		return true
	}
	lvls := ms.Unlocked[node.ID]
	return lvls != nil && lvls[strconv.Itoa(lvlDef.Level)]
}

func isNodeLevelActive(ms store.MasteriesState, treeID, nodeID string, lvl int) bool {
	nodes := ms.Active[treeID]
	if nodes == nil {
		return false
	}
	lvls := nodes[nodeID]
	return lvls != nil && lvls[strconv.Itoa(lvl)]
}

func (e *Engine) isNodeLevelActiveAnyTree(ms store.MasteriesState, nodeID string, lvl int) bool {
	if e.Masteries != nil {
		if tid, ok := e.Masteries.treeByNode[nodeID]; ok {
			return isNodeLevelActive(ms, tid, nodeID, lvl)
		}
	}
	for tid := range ms.Active {
		if isNodeLevelActive(ms, tid, nodeID, lvl) {
			return true
		}
	}
	return false
}

func (e *Engine) BuildMasteryProgression(ms store.MasteriesState) map[string]any {
	treeStates := map[string]any{}
	unlocked := map[string]any{}
	if e.Masteries == nil {
		return map[string]any{"treeStates": treeStates, "unlocked": unlocked}
	}
	for _, t := range e.Masteries.Trees {
		nodeStates := map[string]any{}
		spSpent := 0
		for _, nid := range t.Nodes {
			n := e.Masteries.nodeByID[nid]
			if n == nil {
				continue
			}
			lvlMap := map[string]any{}
			for i := range n.Levels {
				ld := &n.Levels[i]
				k := strconv.Itoa(ld.Level)
				act := isNodeLevelActive(ms, t.ID, nid, ld.Level)
				if act {
					spSpent++
				}
				lvlMap[k] = map[string]any{"a": act}
			}
			nodeStates[nid] = lvlMap
		}
		treeStates[t.ID] = map[string]any{
			"investment": map[string]any{
				"res": map[string]any{"sp": spSpent},
			},
			"nodes": nodeStates,
		}
	}
	for i := range e.Masteries.Nodes {
		n := &e.Masteries.Nodes[i]
		ul := map[string]any{}
		for j := range n.Levels {
			ld := &n.Levels[j]
			ul[strconv.Itoa(ld.Level)] = e.isNodeLevelUnlocked(ms, n, ld)
		}
		unlocked[n.ID] = map[string]any{"levels": ul}
	}
	return map[string]any{
		"treeStates": treeStates,
		"unlocked":   unlocked,
	}
}

func (e *Engine) buildRespecCosts() map[string]any {
	out := map[string]any{}
	if e.Masteries == nil {
		return out
	}
	for _, t := range e.Masteries.Trees {
		out[t.ID] = []any{}
	}
	return out
}

func (e *Engine) formatNodeForWire(n *MasteryNodeDef) map[string]any {
	levels := make([]any, 0, len(n.Levels))
	for i := range n.Levels {
		ld := &n.Levels[i]
		cost := make([]any, 0, len(ld.Cost))
		for _, c := range ld.Cost {
			if e.IsMuseum && c.Data != "sp" {
				continue
			}
			cost = append(cost, map[string]any{"type": c.Type, "data": c.Data, "quantity": c.Quantity})
		}
		ucost := make([]any, 0, len(ld.UnlockCost))
		if !e.IsMuseum {
			for _, u := range ld.UnlockCost {
				ucost = append(ucost, map[string]any{"type": u.Type, "data": u.Data, "quantity": u.Quantity})
			}
		}
		reqNodes := make([]any, 0, len(ld.ReqNodes))
		for _, r := range ld.ReqNodes {
			reqNodes = append(reqNodes, map[string]any{"nodeId": r.NodeID, "nodeLevel": r.NodeLevel})
		}
		reqClass := make([]any, 0, len(ld.ReqClassSpend))
		for _, r := range ld.ReqClassSpend {
			reqClass = append(reqClass, map[string]any{"classId": r.ClassID, "value": r.Value})
		}
		grants := make([]any, 0, len(ld.Grants))
		for _, g := range ld.Grants {
			grants = append(grants, map[string]any{"type": g.Type, "data": g.Data, "quantity": g.Quantity})
		}
		ungrants := make([]any, 0, len(ld.Ungrants))
		for _, g := range ld.Ungrants {
			ungrants = append(ungrants, map[string]any{"type": g.Type, "data": g.Data, "quantity": g.Quantity})
		}
		reqLvl := ld.ReqLvl
		if e.IsMuseum {
			reqLvl = 1
		}
		levels = append(levels, map[string]any{
			"nodeId":        ld.NodeID,
			"level":         ld.Level,
			"reqLvl":        reqLvl,
			"description":   ld.Description,
			"cost":          cost,
			"unlockCost":    ucost,
			"reqNodes":      reqNodes,
			"reqClassSpend": reqClass,
			"grants":        grants,
			"ungrants":      ungrants,
		})
	}
	return map[string]any{
		"id":          n.ID,
		"type":        n.Type,
		"status":      n.Status,
		"name":        n.Name,
		"description": n.Description,
		"frame":       n.Frame,
		"icon":        n.Icon,
		"levels":      levels,
	}
}

func (e *Engine) SkillTreesListPayload(st *store.Store) map[string]any {
	if e.Masteries == nil {
		return map[string]any{"st_status": "Disabled"}
	}
	trees := make([]any, 0, len(e.Masteries.Trees))
	for i := range e.Masteries.Trees {
		t := &e.Masteries.Trees[i]
		trees = append(trees, map[string]any{
			"id":          t.ID,
			"classId":     t.ClassID,
			"name":        t.Name,
			"description": t.Description,
			"layoutData":  t.LayoutData,
			"nodes":       t.Nodes,
		})
	}
	nodes := make([]any, 0, len(e.Masteries.Nodes))
	for i := range e.Masteries.Nodes {
		nodes = append(nodes, e.formatNodeForWire(&e.Masteries.Nodes[i]))
	}
	ms := st.LoadMasteries()
	return map[string]any{
		"st_status":   "Enabled",
		"treeClasses": e.Masteries.TreeClasses,
		"trees":       trees,
		"nodes":       nodes,
		"progression": e.BuildMasteryProgression(ms),
		"respecCosts": e.buildRespecCosts(),
	}
}

func (e *Engine) resolveTreeAndLevel(treeID, nodeID string, lvl int) (string, *MasteryNodeDef, *MasteryLevelDef, string) {
	if e.Masteries == nil {
		return "", nil, nil, "skilltrees_disabled"
	}
	n := e.Masteries.nodeByID[nodeID]
	if n == nil {
		return "", nil, nil, "invalid_node"
	}
	if treeID == "" || e.Masteries.treeByID[treeID] == nil {
		treeID = e.Masteries.treeByNode[nodeID]
	}
	if treeID == "" {
		return "", nil, nil, "invalid_tree"
	}
	for i := range n.Levels {
		if n.Levels[i].Level == lvl {
			return treeID, n, &n.Levels[i], ""
		}
	}
	return "", nil, nil, "invalid_level"
}

func (e *Engine) checkMasteryPrereqs(ms store.MasteriesState, cmdrLevel int, ld *MasteryLevelDef) string {
	if !e.IsMuseum && cmdrLevel < ld.ReqLvl {
		return "req_level_not_met"
	}
	for _, r := range ld.ReqNodes {
		if !e.isNodeLevelActiveAnyTree(ms, r.NodeID, r.NodeLevel) {
			return "req_node_not_met"
		}
	}
	for _, rc := range ld.ReqClassSpend {
		if e.masteryClassSpend(ms, rc.ClassID) < rc.Value {
			return "req_class_spend_not_met"
		}
	}
	return ""
}

func (e *Engine) UnlockMasteryNode(st *store.Store, cmdrLevel int, treeID, nodeID string, lvl int) (map[string]any, []map[string]any, string) {
	_, n, ld, errCode := e.resolveTreeAndLevel(treeID, nodeID, lvl)
	if errCode != "" {
		return nil, nil, errCode
	}
	ms := st.LoadMasteries()
	if e.isNodeLevelUnlocked(ms, n, ld) {
		return map[string]any{
			"progression": e.BuildMasteryProgression(ms),
			"respecCosts": e.buildRespecCosts(),
		}, nil, ""
	}
	var invUpdates []map[string]any
	if !e.IsMuseum {
		for _, u := range ld.UnlockCost {
			if u.Type == "itm" && st.InventoryCount(u.Data) < u.Quantity {
				return nil, nil, "nsf"
			}
		}
		for _, u := range ld.UnlockCost {
			if u.Type == "itm" {
				_ = st.UpdateInventoryCount(u.Data, -u.Quantity)
				invUpdates = append(invUpdates, map[string]any{"item": u.Data, "quantity": st.InventoryCount(u.Data)})
			}
		}
	}
	if ms.Unlocked[n.ID] == nil {
		ms.Unlocked[n.ID] = map[string]bool{}
	}
	ms.Unlocked[n.ID][strconv.Itoa(lvl)] = true
	_ = st.SaveMasteries(ms)

	var async []map[string]any
	if len(invUpdates) > 0 {
		async = append(async, map[string]any{
			"component": "InventoryManager",
			"channel":   "",
			"message":   "update",
			"payload":   invUpdates,
		})
	}
	return map[string]any{
		"progression": e.BuildMasteryProgression(ms),
		"respecCosts": e.buildRespecCosts(),
	}, async, ""
}

func (e *Engine) ActivateMasteryNode(st *store.Store, cmdrLevel int, treeID, nodeID string, lvl int) (map[string]any, []map[string]any, string) {
	tid, n, ld, errCode := e.resolveTreeAndLevel(treeID, nodeID, lvl)
	if errCode != "" {
		return nil, nil, errCode
	}
	ms := st.LoadMasteries()
	if isNodeLevelActive(ms, tid, n.ID, lvl) {
		return map[string]any{
			"progression": e.BuildMasteryProgression(ms),
			"respecCosts": e.buildRespecCosts(),
		}, nil, ""
	}
	if !e.isNodeLevelUnlocked(ms, n, ld) {
		return nil, nil, "node_locked"
	}
	if prereqErr := e.checkMasteryPrereqs(ms, cmdrLevel, ld); prereqErr != "" {
		return nil, nil, prereqErr
	}
	spRem := e.MasteryPointsTotal(cmdrLevel) - MasteryPointsSpent(ms)
	needSP, needSC, needHC := 0, 0, 0
	for _, c := range ld.Cost {
		switch c.Data {
		case "sp":
			needSP += c.Quantity
		case "sc":
			if !e.IsMuseum {
				needSC += c.Quantity
			}
		case "hc":
			if !e.IsMuseum {
				needHC += c.Quantity
			}
		}
	}
	if spRem < needSP {
		return nil, nil, "nsf_sp"
	}
	if !e.IsMuseum {
		if needSC > 0 && st.PlayerGold(false) < needSC {
			return nil, nil, "nsf_sc"
		}
		if needHC > 0 && st.PlayerHC(false) < needHC {
			return nil, nil, "nsf_hc"
		}
	}
	if needSC > 0 {
		st.AddPlayerGold(false, -needSC)
	}
	if needHC > 0 {
		st.AddPlayerHC(false, -needHC)
	}
	if ms.Active[tid] == nil {
		ms.Active[tid] = map[string]map[string]bool{}
	}
	if ms.Active[tid][n.ID] == nil {
		ms.Active[tid][n.ID] = map[string]bool{}
	}
	ms.Active[tid][n.ID][strconv.Itoa(lvl)] = true
	_ = st.SaveMasteries(ms)

	newSPRem := e.MasteryPointsTotal(cmdrLevel) - MasteryPointsSpent(ms)
	if newSPRem < 0 {
		newSPRem = 0
	}
	resPayload := []map[string]any{
		{"resource": "sp", "balance": newSPRem, "max": 999},
	}
	if needSC > 0 {
		resPayload = append(resPayload, map[string]any{"resource": "sc", "balance": st.PlayerGold(e.IsMuseum), "max": 999999999})
	}
	if needHC > 0 {
		resPayload = append(resPayload, map[string]any{"resource": "hc", "balance": st.PlayerHC(e.IsMuseum), "max": 999999999})
	}
	async := []map[string]any{
		{
			"component": "ResourcesManager",
			"channel":   "",
			"message":   "update",
			"payload":   resPayload,
		},
	}
	// Sync BuffsManager with newly granted / ungranted mastery buffs.
	if len(ld.Ungrants) > 0 {
		rem := make([]map[string]any, 0, len(ld.Ungrants))
		for _, g := range ld.Ungrants {
			rem = append(rem, map[string]any{"id": g.Data, "c": 1, "e": 0})
		}
		async = append(async, map[string]any{
			"component": "BuffsManager",
			"channel":   "",
			"message":   "remove-buffs",
			"payload":   rem,
		})
	}
	if len(ld.Grants) > 0 {
		add := make([]map[string]any, 0, len(ld.Grants))
		for _, g := range ld.Grants {
			add = append(add, map[string]any{"id": g.Data, "c": 1, "e": 0})
		}
		async = append(async, map[string]any{
			"component": "BuffsManager",
			"channel":   "",
			"message":   "add-buffs",
			"payload":   add,
		})
	}
	return map[string]any{
		"progression": e.BuildMasteryProgression(ms),
		"respecCosts": e.buildRespecCosts(),
	}, async, ""
}

func (e *Engine) ResetMasteryTree(st *store.Store, cmdrLevel int, treeID string) (map[string]any, []map[string]any, string) {
	if e.Masteries == nil {
		return nil, nil, "skilltrees_disabled"
	}
	if e.Masteries.treeByID[treeID] == nil {
		return nil, nil, "invalid_tree"
	}
	ms := st.LoadMasteries()
	var removedBuffs []map[string]any
	for nid, lvls := range ms.Active[treeID] {
		highest := 0
		for k, on := range lvls {
			if on {
				if v, err := strconv.Atoi(k); err == nil && v > highest {
					highest = v
				}
			}
		}
		if highest > 0 {
			removedBuffs = append(removedBuffs, map[string]any{
				"id": fmt.Sprintf("mastery_%s_r%d", nid, highest),
				"c":  1,
				"e":  0,
			})
		}
	}
	// Clear active ranks in this tree ONLY; preserve Unlocked permanently.
	delete(ms.Active, treeID)
	_ = st.SaveMasteries(ms)

	newSPRem := e.MasteryPointsTotal(cmdrLevel) - MasteryPointsSpent(ms)
	if newSPRem < 0 {
		newSPRem = 0
	}
	async := []map[string]any{
		{
			"component": "ResourcesManager",
			"channel":   "",
			"message":   "update",
			"payload": []map[string]any{
				{"resource": "sp", "balance": newSPRem, "max": 999},
			},
		},
	}
	if len(removedBuffs) > 0 {
		async = append(async, map[string]any{
			"component": "BuffsManager",
			"channel":   "",
			"message":   "remove-buffs",
			"payload":   removedBuffs,
		})
	}
	return map[string]any{
		"progression": e.BuildMasteryProgression(ms),
		"respecCosts": e.buildRespecCosts(),
	}, async, ""
}

// --- BuffsManager & XP Boost integration ---

type XPBoostSpec struct {
	ItemName    string
	BuffID      string
	Title       string
	Desc        string
	Icon        string
	Mult        float64
	Pct         float64
	DurationSec int64
}

var XPBoostSpecs = map[string]XPBoostSpec{
	"xp_boost_t1": {
		ItemName: "xp_boost_t1", BuffID: "buff_xp_boost_t1",
		Title: "1阶经验值强化", Desc: "60 分钟内战斗获得的指挥官经验 +40%。",
		Icon: "redeemers/icon_xpb1", Mult: 1.4, Pct: 40, DurationSec: 3600,
	},
	"xp_boost_t2": {
		ItemName: "xp_boost_t2", BuffID: "buff_xp_boost_t2",
		Title: "2阶经验值强化", Desc: "60 分钟内战斗获得的指挥官经验 +50%。",
		Icon: "redeemers/icon_xpb2", Mult: 1.5, Pct: 50, DurationSec: 3600,
	},
	"xp_boost_t3": {
		ItemName: "xp_boost_t3", BuffID: "buff_xp_boost_t3",
		Title: "3阶经验值强化", Desc: "60 分钟内战斗获得的指挥官经验 +100%。",
		Icon: "redeemers/icon_xpb3", Mult: 2.0, Pct: 100, DurationSec: 3600,
	},
}

func (e *Engine) BuffsConfigPayload() map[string]any {
	return map[string]any{
		"groups": map[string]any{
			"xp_boost": map[string]any{"active_display": true},
			"mastery":  map[string]any{"active_display": false},
		},
	}
}

func (e *Engine) BuffsSetPayload() map[string]any {
	out := map[string]any{}
	if e.Masteries != nil {
		for id, def := range e.Masteries.BuffDefs {
			out[id] = def
		}
	}
	for _, sp := range XPBoostSpecs {
		out[sp.BuffID] = map[string]any{
			"id":          sp.BuffID,
			"loc_name":    sp.Title,
			"loc_desc":    sp.Desc,
			"image":       sp.Icon,
			"scope":       "user",
			"buffType":    "xp",
			"group":       "xp_boost",
			"valueType":   "pct",
			"value":       sp.Pct,
			"hasDuration": true,
			"time":        map[string]any{"amount": sp.DurationSec},
		}
	}
	return out
}

func (e *Engine) ActiveBuffsPayload(st *store.Store, nowUnix int64) []any {
	out := []any{}
	ms := st.LoadMasteries()
	for _, nodes := range ms.Active {
		for nid, lvls := range nodes {
			highest := 0
			for k, on := range lvls {
				if on {
					if v, err := strconv.Atoi(k); err == nil && v > highest {
						highest = v
					}
				}
			}
			if highest > 0 {
				out = append(out, map[string]any{
					"id": fmt.Sprintf("mastery_%s_r%d", nid, highest),
					"c":  1,
					"e":  0,
				})
			}
		}
	}
	for _, b := range st.LoadActiveBoosts(nowUnix) {
		out = append(out, map[string]any{
			"id": b.ID,
			"c":  1,
			"e":  int(b.Expiry),
		})
	}
	return out
}

func (e *Engine) ActiveXPBoostMultiplier(st *store.Store, nowUnix int64) float64 {
	best := 1.0
	for _, b := range st.LoadActiveBoosts(nowUnix) {
		if b.Group == "xp_boost" && b.Mult > best {
			best = b.Mult
		}
	}
	return best
}

// StoryXPBoostRewards returns first-clear and mastery XP boost drops per quest:
// Act 1: first -> xp_boost_t1 (x1), mastery -> xp_boost_t2 (x1)
// Act 2: first -> xp_boost_t2 (x1), mastery -> xp_boost_t3 (x1)
// Act 3: chapter end quests (3.1.6, 3.2.6, 3.3.6) mastery -> xp_boost_t3 (x1)
func StoryXPBoostRewards(qid string) (firstBoost string, masteryBoost string) {
	if strings.HasPrefix(qid, "1.") {
		return "xp_boost_t1", "xp_boost_t2"
	}
	if strings.HasPrefix(qid, "2.") {
		return "xp_boost_t2", "xp_boost_t3"
	}
	if qid == "3.1.6" || qid == "3.2.6" || qid == "3.3.6" {
		return "", "xp_boost_t3"
	}
	return "", ""
}

func (e *Engine) UseXPBoost(st *store.Store, itemName string) map[string]any {
	spec, ok := XPBoostSpecs[itemName]
	if !ok {
		return map[string]any{"error": "invalid", "result": nil}
	}
	if st.InventoryCount(itemName) < 1 {
		return map[string]any{"error": "nsf", "result": nil}
	}
	_ = st.UpdateInventoryCount(itemName, -1)
	nowUnix := time.Now().Unix()
	expiry := nowUnix + spec.DurationSec
	_, _ = st.SetActiveBoost(store.ActiveBoost{
		ID:     spec.BuffID,
		Group:  "xp_boost",
		Mult:   spec.Mult,
		Expiry: expiry,
	}, nowUnix)
	return map[string]any{
		"error": nil,
		"result": map[string]any{
			"redeemers": []map[string]any{{"t": "buff", "n": spec.BuffID, "q": 1}},
		},
		"async": []map[string]any{
			{
				"component": "InventoryManager",
				"channel":   "",
				"message":   "update",
				"payload":   []map[string]any{{"item": itemName, "quantity": st.InventoryCount(itemName)}},
			},
			{
				"component": "BuffsManager",
				"channel":   "",
				"message":   "add-buffs",
				"payload":   []map[string]any{{"id": spec.BuffID, "c": 1, "e": int(expiry)}},
			},
		},
	}
}

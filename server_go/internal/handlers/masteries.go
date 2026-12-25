package handlers

import (
	"net/http"
	"strconv"
	"strings"
	"time"
)

// HandleSkillTreesList serves GET/POST /skilltrees/skilltrees-list.
func (h *Stage1) HandleSkillTreesList(w http.ResponseWriter, r *http.Request) {
	start := time.Now()
	payload := h.GD.SkillTreesListPayload(h.Store)
	h.writeEnvelope(w, r, start, payload)
}

// HandleSkillTreesUnlock serves POST /skilltrees/unlock-node-level/{treeId}/{nodeId}/{level}.
func (h *Stage1) HandleSkillTreesUnlock(w http.ResponseWriter, r *http.Request) {
	start := time.Now()
	treeID, nodeID, lvl, ok := parseSkillTreeNodePath(r.URL.Path, "/skilltrees/unlock-node-level/")
	if !ok {
		h.writeLoggedEnvelope(w, r, start, map[string]any{"error": "invalid_path", "result": nil})
		return
	}
	res, async, errCode := h.GD.UnlockMasteryNode(h.Store, h.accountLevel(), treeID, nodeID, lvl)
	if errCode != "" {
		h.writeLoggedEnvelope(w, r, start, map[string]any{"error": errCode, "result": nil})
		return
	}
	env := map[string]any{"error": nil, "result": res}
	if len(async) > 0 {
		env["async"] = async
	}
	h.writeLoggedEnvelope(w, r, start, env)
}

// HandleSkillTreesActivate serves POST /skilltrees/activate-node-level/{treeId}/{nodeId}/{level}.
func (h *Stage1) HandleSkillTreesActivate(w http.ResponseWriter, r *http.Request) {
	start := time.Now()
	treeID, nodeID, lvl, ok := parseSkillTreeNodePath(r.URL.Path, "/skilltrees/activate-node-level/")
	if !ok {
		h.writeLoggedEnvelope(w, r, start, map[string]any{"error": "invalid_path", "result": nil})
		return
	}
	res, async, errCode := h.GD.ActivateMasteryNode(h.Store, h.accountLevel(), treeID, nodeID, lvl)
	if errCode != "" {
		h.writeLoggedEnvelope(w, r, start, map[string]any{"error": errCode, "result": nil})
		return
	}
	env := map[string]any{"error": nil, "result": res}
	if len(async) > 0 {
		env["async"] = async
	}
	h.writeLoggedEnvelope(w, r, start, env)
}

// HandleSkillTreesActivateMultiple serves POST /skilltrees/activate-multiple-nodes.
func (h *Stage1) HandleSkillTreesActivateMultiple(w http.ResponseWriter, r *http.Request) {
	start := time.Now()
	req := readJSONBody(r)
	actData, _ := req["activateData"].(map[string]any)
	var lastRes map[string]any
	var allAsync []map[string]any
	cmdrLvl := h.accountLevel()

	for treeID, rawNodes := range actData {
		nodesMap, ok := rawNodes.(map[string]any)
		if !ok {
			continue
		}
		for nodeID, rawLvls := range nodesMap {
			switch v := rawLvls.(type) {
			case []any:
				for _, lv := range v {
					lvlInt := toInt(lv)
					if lvlInt <= 0 {
						continue
					}
					res, async, errCode := h.GD.ActivateMasteryNode(h.Store, cmdrLvl, treeID, nodeID, lvlInt)
					if errCode != "" {
						h.writeLoggedEnvelope(w, r, start, map[string]any{"error": errCode, "result": nil})
						return
					}
					lastRes = res
					allAsync = append(allAsync, async...)
				}
			case float64:
				lvlInt := int(v)
				if lvlInt > 0 {
					res, async, errCode := h.GD.ActivateMasteryNode(h.Store, cmdrLvl, treeID, nodeID, lvlInt)
					if errCode != "" {
						h.writeLoggedEnvelope(w, r, start, map[string]any{"error": errCode, "result": nil})
						return
					}
					lastRes = res
					allAsync = append(allAsync, async...)
				}
			}
		}
	}
	if lastRes == nil {
		lastRes = map[string]any{
			"progression": h.GD.BuildMasteryProgression(h.Store.LoadMasteries()),
		}
	}
	env := map[string]any{"error": nil, "result": lastRes}
	if len(allAsync) > 0 {
		env["async"] = allAsync
	}
	h.writeLoggedEnvelope(w, r, start, env)
}

// HandleSkillTreesReset serves POST /skilltrees/reset-tree-progress/{treeId}.
func (h *Stage1) HandleSkillTreesReset(w http.ResponseWriter, r *http.Request) {
	start := time.Now()
	treeID := strings.TrimPrefix(r.URL.Path, "/skilltrees/reset-tree-progress/")
	treeID = strings.Trim(treeID, "/")
	if treeID == "" {
		h.writeLoggedEnvelope(w, r, start, map[string]any{"error": "invalid_tree", "result": nil})
		return
	}
	res, async, errCode := h.GD.ResetMasteryTree(h.Store, h.accountLevel(), treeID)
	if errCode != "" {
		h.writeLoggedEnvelope(w, r, start, map[string]any{"error": errCode, "result": nil})
		return
	}
	env := map[string]any{"error": nil, "result": res}
	if len(async) > 0 {
		env["async"] = async
	}
	h.writeLoggedEnvelope(w, r, start, env)
}

func parseSkillTreeNodePath(path, prefix string) (treeID, nodeID string, lvl int, ok bool) {
	rest := strings.TrimPrefix(path, prefix)
	parts := strings.Split(strings.Trim(rest, "/"), "/")
	if len(parts) < 3 {
		return "", "", 0, false
	}
	v, err := strconv.Atoi(parts[2])
	if err != nil || v <= 0 {
		return "", "", 0, false
	}
	return parts[0], parts[1], v, true
}

func toInt(v any) int {
	switch x := v.(type) {
	case float64:
		return int(x)
	case int:
		return x
	case string:
		n, _ := strconv.Atoi(x)
		return n
	default:
		return 0
	}
}

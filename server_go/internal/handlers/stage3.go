package handlers

import (
	"bytes"
	"encoding/json"
	"io"
	"log"
	"net/http"
	"strconv"
	"strings"
	"time"

	"tftf-server/internal/gamedata"
)

func readRawAndJSONBody(r *http.Request) ([]byte, map[string]any) {
	if r.Body == nil {
		return nil, map[string]any{}
	}
	raw, err := io.ReadAll(io.LimitReader(r.Body, 256*1024))
	if err != nil || len(raw) == 0 {
		return raw, map[string]any{}
	}
	var req map[string]any
	if json.Unmarshal(raw, &req) != nil || req == nil {
		return raw, map[string]any{}
	}
	return raw, req
}

func newReadCloser(b []byte) io.ReadCloser {
	return io.NopCloser(bytes.NewReader(b))
}

func (h *Stage1) loadRaidNow() map[string]any {
	stored := h.Store.LoadRaidState()
	now := time.Now().Unix()
	current := h.GD.RaidExpire(stored, now)
	if h.GD.RaidHasActive(stored) && !h.GD.RaidHasActive(current) {
		_ = h.Store.SaveRaidState(current)
	}
	return current
}

func (h *Stage1) writeEnvelopeAsync(w http.ResponseWriter, r *http.Request, start time.Time, result any, asyncItems []any) {
	raw, err := json.Marshal(map[string]any{
		"error":  nil,
		"result": result,
		"async":  asyncItems,
	})
	if err != nil {
		log.Printf("[TFTF-GO][err] marshal %s: %v", r.URL.Path, err)
		http.Error(w, `{"error":"marshal_error","result":null}`, http.StatusInternalServerError)
		return
	}
	w.Header().Set("Content-Type", "application/json")
	w.Header().Set("Content-Length", strconv.Itoa(len(raw)))
	w.WriteHeader(http.StatusOK)
	_, _ = w.Write(raw)
	log.Printf("[TFTF-GO][go] %s %s -> 200 (%dB, %dms)", r.Method, r.URL.Path, len(raw), time.Since(start).Milliseconds())
}

func (h *Stage1) writeErrorEnvelope(w http.ResponseWriter, r *http.Request, start time.Time, errCode string) {
	raw, _ := json.Marshal(map[string]any{
		"error":  errCode,
		"result": map[string]any{},
	})
	w.Header().Set("Content-Type", "application/json")
	w.Header().Set("Content-Length", strconv.Itoa(len(raw)))
	w.WriteHeader(http.StatusOK)
	_, _ = w.Write(raw)
	log.Printf("[TFTF-GO][go] %s %s -> 200 err=%s (%dB, %dms)", r.Method, r.URL.Path, errCode, len(raw), time.Since(start).Milliseconds())
}

func baseGoldAsyncMessage(updates ...map[string]any) map[string]any {
	payload := make([]any, 0, len(updates))
	for _, u := range updates {
		payload = append(payload, u)
	}
	return map[string]any{
		"component": "ResourcesManager",
		"channel":   "",
		"message":   "update",
		"payload":   payload,
	}
}

// HandleBaseActive serves GET /base/active in <1ms with live 10x base gold generator async sync.
func (h *Stage1) HandleBaseActive(w http.ResponseWriter, r *http.Request) {
	start := time.Now()
	baseBytes := bytes.TrimSpace(h.GD.BaseActiveBytes(h.Store))
	if len(baseBytes) == 0 {
		if h.Fallback != nil {
			h.Fallback.ServeHTTP(w, r)
			return
		}
		http.Error(w, `{"error":"base_active_missing","result":null}`, http.StatusNotFound)
		return
	}

	// Compute live per-defender base gold status and splice "async" before the closing "}" without re-parsing the large map.
	placements, _ := h.GD.BasePlacements(h.Store)
	slots := h.GD.ComputeBaseGoldSlots(h.Store, placements, time.Now().Unix())
	out := baseBytes
	if baseBytes[len(baseBytes)-1] == '}' {
		asyncRaw, err := json.Marshal([]any{baseGoldAsyncMessage(gamedata.BaseGoldAllSlotUpdates(slots)...)})
		if err == nil {
			var buf bytes.Buffer
			buf.Grow(len(baseBytes) + len(asyncRaw) + 12)
			buf.Write(baseBytes[:len(baseBytes)-1])
			buf.WriteString(`,"async":`)
			buf.Write(asyncRaw)
			buf.WriteByte('}')
			out = buf.Bytes()
		}
	}

	w.Header().Set("Content-Type", "application/json")
	w.Header().Set("Content-Length", strconv.Itoa(len(out)))
	w.WriteHeader(http.StatusOK)
	_, _ = w.Write(out)
	log.Printf("[TFTF-GO][go] %s %s -> 200 (%dB, %dms)", r.Method, r.URL.Path, len(out), time.Since(start).Milliseconds())
}

// HandleBaseEdit serves POST /base/place/*, /base/remove/*, /base/swap/*.
func (h *Stage1) HandleBaseEdit(w http.ResponseWriter, r *http.Request) {
	start := time.Now()
	trimmed := strings.Trim(r.URL.Path, "/")
	parts := strings.Split(trimmed, "/")
	action := ""
	if len(parts) > 1 {
		action = parts[1]
	}
	before, _ := h.GD.BasePlacements(h.Store)
	var after map[string]any
	ok := false

	switch {
	case action == "place" && len(parts) == 9:
		x, errX := strconv.Atoi(parts[6])
		y, errY := strconv.Atoi(parts[7])
		if errX == nil && errY == nil {
			after, ok = h.GD.BasePlace(h.Store, before, parts[3], parts[4], parts[5], x, y, parts[8])
		} else {
			after = before
		}
	case action == "remove" && len(parts) == 6:
		after, ok = h.GD.BaseRemove(before, parts[3], parts[4], parts[5])
	case action == "swap" && len(parts) == 6:
		after, ok = h.GD.BaseSwap(before, parts[3], parts[4], parts[5])
	default:
		after = before
	}

	now := time.Now().Unix()
	if ok {
		_ = h.GD.SaveBasePlacements(h.Store, after, now, true)
	}

	res := map[string]any{
		"success":    ok,
		"placements": after,
	}
	if ok {
		slots := h.GD.ComputeBaseGoldSlots(h.Store, after, now)
		asyncItems := []any{baseGoldAsyncMessage(gamedata.BaseGoldAllSlotUpdates(slots)...)}
		if !h.GD.IsMuseum {
			if baseTeam := h.GD.BaseDefenderActiveTeam(h.Store); baseTeam != nil {
				asyncItems = append(asyncItems, map[string]any{
					"component": "BCGManager",
					"channel":   "",
					"message":   "heroes-updated",
					"payload": map[string]any{
						"result": map[string]any{
							"updates": map[string]any{
								"activeTeams": []any{baseTeam},
							},
						},
					},
				})
			} else {
				asyncItems = append(asyncItems, map[string]any{
					"component": "BCGManager",
					"channel":   "",
					"message":   "heroes-updated",
					"payload": map[string]any{
						"result": map[string]any{
							"deletes": map[string]any{
								"activeTeams": []any{map[string]any{"aid": gamedata.BaseID}},
							},
						},
					},
				})
			}
		}
		h.writeEnvelopeAsync(w, r, start, res, asyncItems)
		return
	}
	h.writeEnvelope(w, r, start, res)
}

// HandleBaseClaim serves POST /base/claim/users/user_base_1/generator/<slotKey> and /base/claimMultiple/*
// for independent per-defender 10x base gold collection.
func (h *Stage1) HandleBaseClaim(w http.ResponseWriter, r *http.Request) {
	start := time.Now()
	now := time.Now().Unix()

	var requestedKeys []string
	if strings.Contains(r.URL.Path, "/claimMultiple/") {
		req := readJSONBody(r)
		requestedKeys = jsonStringList(req, "entityKeys")
	} else {
		key := lastPathSegment(r.URL.Path)
		if key != "" && key != "generator" {
			requestedKeys = []string{key}
		}
	}

	claimed, newSC, updatedSlots := h.GD.ClaimBaseGoldSlots(h.Store, requestedKeys, now)

	redeemers := []any{}
	if claimed > 0 {
		redeemers = append(redeemers, map[string]any{
			"t": "res",
			"n": "sc",
			"q": claimed,
			"a": "redeem",
			"b": newSC,
		})
	}
	updates := make([]map[string]any, 0, len(updatedSlots)+1)
	updates = append(updates, map[string]any{
		"resource": "sc",
		"balance":  newSC,
		"max":      999999999,
	})
	for _, gKey := range gamedata.BaseGoldSlotKeys {
		if gs, ok := updatedSlots[gKey]; ok {
			updates = append(updates, gamedata.BaseGoldSlotResourceUpdate(gKey, gs))
		}
	}
	asyncItems := []any{
		baseGoldAsyncMessage(updates...),
	}
	h.writeEnvelopeAsync(w, r, start, map[string]any{
		"redeemers": redeemers,
	}, asyncItems)
}

// HandleRaidBridgeFields serves GET /tftf/raid/fields.
func (h *Stage1) HandleRaidBridgeFields(w http.ResponseWriter, r *http.Request) {
	start := time.Now()
	network := h.Store.ReadRaidSub("network")
	state := h.loadRaidNow()
	outgoing := []any{}
	if results, ok := state["results"].([]any); ok {
		for _, raw := range results {
			if m, ok := raw.(map[string]any); ok {
				if nd, _ := m["networkDefender"].(string); nd != "" {
					outgoing = append(outgoing, m)
				}
			}
		}
	}
	placements, _ := h.GD.BasePlacements(h.Store)
	defenders := h.GD.BaseDefenders(placements)
	defAny := make([]any, len(defenders))
	for i, d := range defenders {
		defAny[i] = d
	}
	shield := 0
	if sv, ok := network["shield"].(float64); ok {
		shield = int(sv)
	}
	h.writeEnvelope(w, r, start, map[string]any{
		"power":     h.GD.BasePower(defenders),
		"name":      "Commander",
		"tag":       "",
		"content":   "tftf-310-raid-v1",
		"shield":    shield,
		"defenders": defAny,
		"outgoing":  outgoing,
	})
}

// HandleRaidBridgeSync serves POST /tftf/raid/sync.
func (h *Stage1) HandleRaidBridgeSync(w http.ResponseWriter, r *http.Request) {
	start := time.Now()
	req := readJSONBody(r)
	uid, _ := req["uid"].(string)
	now := time.Now().Unix()

	network := h.Store.ReadRaidSub("network")
	network["uid"] = uid

	snapshots := []any{}
	if rawSnaps, ok := req["snapshots"].([]any); ok {
		for _, raw := range rawSnaps {
			if len(snapshots) >= 256 {
				break
			}
			if snap, ok := raw.(map[string]any); ok && h.GD.RaidValidSnapshot(snap, uid, now) {
				snapshots = append(snapshots, snap)
			}
		}
	}
	network["snapshots"] = snapshots

	// Prune old applied report markers (14 days, max 2048).
	applied := map[string]any{}
	if prev, ok := network["applied"].(map[string]any); ok {
		for id, v := range prev {
			if len(applied) >= 2048 {
				break
			}
			if ts, ok := v.(float64); ok && int64(ts) > now-1209600 {
				applied[id] = int64(ts)
			}
		}
	}
	network["applied"] = applied

	// Apply incoming defence report if valid and not already applied.
	if incoming, ok := req["incoming"].(map[string]any); ok {
		id, _ := incoming["id"].(string)
		defender, _ := incoming["defender"].(string)
		_, hasWon := incoming["won"].(bool)
		teamRaw, _ := incoming["team"].([]any)
		valid := id != "" && defender == uid && len(teamRaw) > 0 && len(teamRaw) <= 3 && hasWon
		for _, b := range teamRaw {
			bs, isStr := b.(string)
			if !isStr || !h.GD.RosterHasBID(bs) {
				valid = false
				break
			}
		}
		if valid {
			if _, dup := applied[id]; !dup {
				state := h.loadRaidNow()
				received, _ := incoming["snapshot"].(map[string]any)
				own := map[string]any{}
				for k, v := range received {
					own[k] = v
				}
				own["uid"] = gamedata.LocalUID
				repeated := gamedata.RaidHasResult(state, id)
				if !repeated {
					_ = h.Store.SaveRaidState(gamedata.RaidAddResult(state, h.GD.RaidDefenseResult(own, incoming, now)))
				}
				applied[id] = now
				network["applied"] = applied
				won, _ := incoming["won"].(bool)
				curShield := int64(0)
				if sv, ok := network["shield"].(float64); ok {
					curShield = int64(sv)
				}
				if !repeated && won && curShield <= now {
					network["shield"] = now + 86400
				}
			}
		}
	}

	_ = h.Store.WriteRaidSub("network", network)
	h.writeEnvelope(w, r, start, map[string]any{"success": true})
}

// HandleRaidRefresh serves GET /autorefresh/raid/refresh.
func (h *Stage1) HandleRaidRefresh(w http.ResponseWriter, r *http.Request) {
	start := time.Now()
	state := h.loadRaidNow()
	h.writeEnvelope(w, r, start, h.GD.RaidRefreshResult(h.Store, state, time.Now().Unix()))
}

func (h *Stage1) raidPostedTeam(req map[string]any) []string {
	var listed []string
	if arr, ok := req["team"].([]any); ok {
		for _, it := range arr {
			if s, ok := it.(string); ok && s != "" {
				listed = append(listed, s)
			}
		}
	} else {
		for i := 0; i <= 5; i++ {
			if m, ok := req["tm"+strconv.Itoa(i)].(string); ok && m != "" {
				listed = append(listed, m)
			}
		}
	}
	if len(listed) > 0 {
		return h.GD.ResolveTeam(listed)
	}
	saved := h.Store.GetSavedQuestTeam()
	if len(saved) == 0 {
		saved = h.GD.DefaultTeam()
	}
	return h.GD.ResolveTeam(saved)
}

// HandleRaidFindMatch serves POST /matches/find-match/raid.
func (h *Stage1) HandleRaidFindMatch(w http.ResponseWriter, r *http.Request) {
	start := time.Now()
	// Raid is currently Museum-only; Progression Edition keeps raids disabled until PvP is ready.
	if !h.GD.IsMuseum {
		h.writeErrorEnvelope(w, r, start, "notavailable")
		return
	}
	req := readJSONBody(r)
	state := h.loadRaidNow()
	now := time.Now().Unix()

	target := ""
	switch v := req["specificUID"].(type) {
	case string:
		target = v
	case float64:
		target = strconv.FormatInt(int64(v), 10)
	}

	network := h.Store.ReadRaidSub("network")
	var offers []map[string]any
	if target != "" {
		chain := 0
		if results, ok := state["results"].([]any); ok {
			for _, raw := range results {
				if m, ok := raw.(map[string]any); ok {
					def, _ := m["defender"].(string)
					stTime := int64(0)
					if f, ok := m["startTime"].(float64); ok {
						stTime = int64(f)
					}
					if def == target && stTime > now-86400 {
						chain++
					}
				}
			}
		}
		ownUID, _ := network["uid"].(string)
		if snaps, ok := network["snapshots"].([]any); ok && chain < 3 {
			for _, raw := range snaps {
				if snap, ok := raw.(map[string]any); ok {
					suid, _ := snap["uid"].(string)
					if suid == target && h.GD.RaidValidSnapshot(snap, ownUID, now) {
						cp := map[string]any{}
						for k, v := range snap {
							cp[k] = v
						}
						cp["targeted"] = true
						offers = []map[string]any{cp}
						break
					}
				}
			}
		}
	} else {
		fallbackOffers := h.GD.RaidNetworkOffers(network, now)
		fallbackAt := func(slot int) map[string]any {
			if slot < len(fallbackOffers) {
				return fallbackOffers[slot]
			}
			return map[string]any{"npc": slot}
		}
		// 3-slot offline raid lineup mirroring the reverse-engineered edition:
		//   Slot 0: [塞伯坦之魂]龙欣 (7 Sharkticons)
		//   Slot 1: [重生]我的基地 (player's own base defenders)
		//   Slot 2: [塞伯坦联盟]十三元祖随机 (7 random unique bots)
		slot0 := h.GD.BuildLongxinBaseSnapshot(now)
		if slot0 == nil {
			slot0 = fallbackAt(0)
		}
		slot1 := h.GD.BuildSelfBaseSnapshot(h.Store, now)
		if slot1 == nil {
			slot1 = fallbackAt(1)
		}
		slot2 := h.GD.BuildThirteenPrimesSnapshot(now)
		if slot2 == nil {
			slot2 = fallbackAt(2)
		}
		offers = []map[string]any{slot0, slot1, slot2}
	}

	if len(offers) == 0 {
		h.writeErrorEnvelope(w, r, start, "notavailable")
		return
	}

	offersAny := make([]any, len(offers))
	matches := make([]any, 0, len(offers))
	for i, offer := range offers {
		offersAny[i] = offer
		if npcVal, hasNPC := offer["npc"]; hasNPC {
			idx := 0
			if n, ok := npcVal.(int); ok {
				idx = n
			} else if f, ok := npcVal.(float64); ok {
				idx = int(f)
			}
			matches = append(matches, h.GD.RaidNPCMatchAt(idx))
		} else {
			matches = append(matches, h.GD.RaidSnapshotMatch(offer))
		}
	}
	_ = h.Store.WriteRaidSub("offers", map[string]any{"offers": offersAny})

	res := h.GD.RaidFindResult(state, now)
	res["matches"] = matches
	h.writeEnvelope(w, r, start, res)
}

func intFieldFromReq(req map[string]any, key string, fallback int) int {
	switch v := req[key].(type) {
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

// HandleRaidActivateMatch serves POST /matches/activate-match/raid.
func (h *Stage1) HandleRaidActivateMatch(w http.ResponseWriter, r *http.Request) {
	start := time.Now()
	if !h.GD.IsMuseum {
		h.writeErrorEnvelope(w, r, start, "notavailable")
		return
	}
	req := readJSONBody(r)
	index := intFieldFromReq(req, "midx", 0)
	if index < 0 || index >= 3 {
		if h.Fallback != nil {
			h.Fallback.ServeHTTP(w, r)
			return
		}
		h.writeEnvelope(w, r, start, map[string]any{})
		return
	}

	offersDoc := h.Store.ReadRaidSub("offers")
	var offer map[string]any
	if list, ok := offersDoc["offers"].([]any); ok && index < len(list) {
		if m, ok := list[index].(map[string]any); ok {
			offer = m
		}
	}
	if offer == nil {
		offer = map[string]any{"npc": index}
	}

	now := time.Now().Unix()
	team := h.raidPostedTeam(req)
	state := h.loadRaidNow()

	if _, hasNPC := offer["npc"]; !hasNPC {
		isPreset := h.GD.RaidIsPresetSnapshot(offer)
		isSelfBase := h.GD.RaidIsSelfBaseSnapshot(offer)
		network := h.Store.ReadRaidSub("network")
		ownUID, _ := network["uid"].(string)
		if !isPreset && !h.GD.RaidValidSnapshot(offer, ownUID, now) {
			h.writeEnvelope(w, r, start, map[string]any{})
			return
		}
		started := h.GD.RaidStartSnapshot(state, offer, team, now)
		_ = h.Store.SaveRaidState(started)
		// Practicing against one's own base should not drop the player's active base shield.
		if !isSelfBase {
			network["shield"] = 0
			_ = h.Store.WriteRaidSub("network", network)
		}
		h.writeEnvelope(w, r, start, h.GD.RaidActivationResult(h.Store, started, now))
		return
	}

	npcIdx := index
	if n, ok := offer["npc"].(int); ok {
		npcIdx = n
	} else if f, ok := offer["npc"].(float64); ok {
		npcIdx = int(f)
	}
	if !gamedata.RaidValidNPC(npcIdx) {
		h.writeEnvelope(w, r, start, map[string]any{})
		return
	}
	started := h.GD.RaidStart(state, npcIdx, team, now)
	_ = h.Store.SaveRaidState(started)
	network := h.Store.ReadRaidSub("network")
	network["shield"] = 0
	_ = h.Store.WriteRaidSub("network", network)
	h.writeEnvelope(w, r, start, h.GD.RaidActivationResult(h.Store, started, now))
}

func normalizeQID(qid string) string {
	return strings.TrimSuffix(qid, "-0")
}

// HandleQuestJoin intercepts POST /quests/quest-join/<qid> for active raids; falls back to Legible otherwise.
func (h *Stage1) HandleQuestJoin(w http.ResponseWriter, r *http.Request) {
	qid := normalizeQID(lastPathSegment(r.URL.Path))
	state := h.loadRaidNow()
	if !h.GD.RaidIsActive(state, qid) {
		if h.Fallback != nil {
			h.Fallback.ServeHTTP(w, r)
			return
		}
		http.NotFound(w, r)
		return
	}
	start := time.Now()
	req := readJSONBody(r)
	joined := h.GD.RaidJoin(state, h.raidPostedTeam(req), time.Now().Unix())
	_ = h.Store.SaveRaidState(joined)
	h.writeEnvelope(w, r, start, h.GD.RaidProgressReply(h.Store, joined))
}

// HandleQuestMoveDir intercepts POST /quests/quest-movedir/<qid>/<dx>/<dy> for active raids or compiled stories.
func (h *Stage1) HandleQuestMoveDir(w http.ResponseWriter, r *http.Request) {
	trimmed := strings.Trim(r.URL.Path, "/")
	parts := strings.Split(trimmed, "/")
	// /quests/quest-movedir/<qid>/<dx>/<dy> -> parts[2]=qid, parts[3]=dx, parts[4]=dy
	qid := ""
	dx, dy := 0, 0
	if len(parts) >= 5 {
		qid = normalizeQID(parts[2])
		dx, _ = strconv.Atoi(parts[3])
		dy, _ = strconv.Atoi(parts[4])
	}
	state := h.loadRaidNow()
	if qid == "" || !h.GD.RaidIsActive(state, qid) {
		if qid != "" && h.GD.IsImportedStory(qid) {
			h.handleStoryMoveDir(w, r, qid, dx, dy)
			return
		}
		if h.Fallback != nil {
			h.Fallback.ServeHTTP(w, r)
			return
		}
		h.HandleCannedFallback(w, r)
		return
	}
	start := time.Now()
	after := h.GD.RaidTakeStep(state, qid, dx, dy)
	_ = h.Store.SaveRaidState(after)
	h.writeEnvelope(w, r, start, h.GD.RaidMoveReply(h.Store, state, after))
}

func raidEndAsyncItems(state map[string]any) []any {
	return []any{
		map[string]any{
			"component": "RaidManager",
			"channel":   "",
			"message":   "raid-end",
			"payload": map[string]any{
				"raidResult": gamedata.RaidFirstResult(state),
			},
		},
	}
}

// tryHandleRaidQuit handles POST /quests/quest-quit/<raid-qid> if it matches an active or recent raid.
func (h *Stage1) tryHandleRaidQuit(w http.ResponseWriter, r *http.Request) bool {
	qid := normalizeQID(lastPathSegment(r.URL.Path))
	state := h.loadRaidNow()
	if h.GD.RaidIsActive(state, qid) {
		start := time.Now()
		after := h.GD.RaidAbandon(state, qid, time.Now().Unix())
		_ = h.Store.SaveRaidState(after)
		h.writeEnvelopeAsync(w, r, start, map[string]any{}, raidEndAsyncItems(after))
		return true
	}
	if strings.HasPrefix(qid, "raid.") {
		if res, ok := state["results"].([]any); ok && len(res) > 0 {
			start := time.Now()
			h.writeEnvelopeAsync(w, r, start, map[string]any{}, raidEndAsyncItems(state))
			return true
		}
	}
	return false
}

// HandleRaidClaim serves POST /raid/claim/<id>.
func (h *Stage1) HandleRaidClaim(w http.ResponseWriter, r *http.Request) {
	start := time.Now()
	id := lastPathSegment(r.URL.Path)
	state := h.loadRaidNow()
	if id == "defense" {
		h.writeEnvelope(w, r, start, gamedata.RaidClaimReply("", state))
		return
	}
	if gamedata.RaidHasResult(state, id) {
		after := gamedata.RaidClaim(state, id)
		_ = h.Store.SaveRaidState(after)
		h.writeEnvelope(w, r, start, gamedata.RaidClaimReply(id, after))
		return
	}
	if h.Fallback != nil {
		h.Fallback.ServeHTTP(w, r)
		return
	}
	h.writeEnvelope(w, r, start, gamedata.RaidClaimReply("", state))
}

func normalizeOutcome(value string) string {
	switch strings.ToUpper(strings.TrimSpace(value)) {
	case "WIN", "WON", "VICTORY":
		return "WON"
	case "LOSE", "LOST", "LOSS", "DEFEAT":
		return "LOST"
	case "DRAW", "TIE":
		return "DRAW"
	default:
		return "UNKNOWN"
	}
}

func resolvedOutcome(req map[string]any) string {
	if nested, ok := req["results"].(map[string]any); ok {
		if s, ok := nested["result"].(string); ok && s != "" {
			return normalizeOutcome(s)
		}
	}
	if nested, ok := req["matchResults"].(map[string]any); ok {
		if s, ok := nested["result"].(string); ok && s != "" {
			return normalizeOutcome(s)
		}
	}
	if s, ok := req["result"].(string); ok && s != "" {
		return normalizeOutcome(s)
	}
	if s, ok := req["outcome"].(string); ok && s != "" {
		return normalizeOutcome(s)
	}
	return "UNKNOWN"
}

func statHealth(stats map[string]any, fallback float64) float64 {
	if stats == nil {
		return fallback
	}
	switch v := stats["hp_percent"].(type) {
	case float64:
		return v
	case int:
		return float64(v)
	case int64:
		return float64(v)
	case json.Number:
		if f, err := v.Float64(); err == nil {
			return f
		}
	case string:
		if f, err := strconv.ParseFloat(strings.TrimSpace(v), 64); err == nil {
			return f
		}
	}
	return fallback
}

// HandleResolveQuestFight intercepts POST /matches/resolve-match/quests_fight for active raids; falls back to Legible for story fights.
func (h *Stage1) HandleResolveQuestFight(w http.ResponseWriter, r *http.Request) {
	// Read body once so we can inspect qid; if not a raid, forward the exact body to Legible.
	rawBody, req := readRawAndJSONBody(r)
	qidRaw, _ := req["qid"].(string)
	qid := normalizeQID(qidRaw)
	nonce, _ := req["nonce"].(string)
	if nonce == "" {
		nonce, _ = req["id"].(string)
	}
	cacheKey := qid + ":" + nonce
	cache := h.Store.ReadRaidSub("resolved")

	if nonce != "" {
		if cached, ok := cache[cacheKey].(string); ok && cached != "" {
			start := time.Now()
			out := []byte(cached)
			w.Header().Set("Content-Type", "application/json")
			w.Header().Set("Content-Length", strconv.Itoa(len(out)))
			w.WriteHeader(http.StatusOK)
			_, _ = w.Write(out)
			log.Printf("[TFTF-GO][go] %s %s -> 200 (cached raid resolve, %dB, %dms)", r.Method, r.URL.Path, len(out), time.Since(start).Milliseconds())
			return
		}
	}

	state := h.loadRaidNow()
	if !h.GD.RaidIsActive(state, qid) {
		if h.Fallback != nil {
			r.Body = newReadCloser(rawBody)
			h.Fallback.ServeHTTP(w, r)
			return
		}
		h.handleStoryResolveFight(w, r, req)
		return
	}

	start := time.Now()
	won := strings.ToUpper(resolvedOutcome(req)) == "WON"
	var mine, theirs map[string]any
	if gs, ok := req["game_stats"].(map[string]any); ok {
		mine, _ = gs["player_0_stats"].(map[string]any)
		theirs, _ = gs["player_1_stats"].(map[string]any)
	}
	hero, _ := mine["char"].(string)
	nextState, actions, ended, prog, teamData := h.GD.RaidFightOutcome(
		h.Store, state, qid, won, hero, statHealth(mine, 1.0), statHealth(theirs, 1.0), time.Now().Unix(),
	)
	_ = h.Store.SaveRaidState(nextState)

	battleID, _ := req["id"].(string)
	questItem := map[string]any{
		"component": "QuestsManager",
		"channel":   "",
		"message":   "match-resolved",
		"payload": map[string]any{
			"qid":         qidRaw,
			"battleId":    battleID,
			"results":     actions,
			"progression": prog,
			"teamData":    teamData,
		},
	}
	asyncItems := []any{}
	if ended {
		asyncItems = append(asyncItems, raidEndAsyncItems(nextState)...)
	}
	asyncItems = append(asyncItems, questItem)

	rawResp, _ := json.Marshal(map[string]any{
		"error":  nil,
		"result": map[string]any{},
		"async":  asyncItems,
	})
	if nonce != "" {
		nextCache := map[string]any{cacheKey: string(rawResp)}
		for k, v := range cache {
			if len(nextCache) >= 16 {
				break
			}
			if k != cacheKey {
				nextCache[k] = v
			}
		}
		_ = h.Store.WriteRaidSub("resolved", nextCache)
	}

	w.Header().Set("Content-Type", "application/json")
	w.Header().Set("Content-Length", strconv.Itoa(len(rawResp)))
	w.WriteHeader(http.StatusOK)
	_, _ = w.Write(rawResp)
	log.Printf("[TFTF-GO][go] %s %s -> 200 (%dB, %dms)", r.Method, r.URL.Path, len(rawResp), time.Since(start).Milliseconds())
}

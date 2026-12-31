package handlers

import (
	"encoding/json"
	"net/http"
	"os"
	"path/filepath"
	"strconv"
	"strings"
	"time"

	"tftf-server/internal/gamedata"
	"tftf-server/internal/store"
)

const offlineAllianceID = "2000000000001"

func levelXPThreshold(level int) int {
	return 50 * level * (level - 1)
}

func levelForXP(xp int) int {
	level := 1
	for level < 60 && levelXPThreshold(level+1) <= xp {
		level++
	}
	return level
}

func (h *Stage1) accountLevel() int {
	return levelForXP(h.Store.PlayerXP(h.GD.IsMuseum))
}

func (h *Stage1) entitlementsJSON(level int) map[string]any {
	act := map[string]any{}
	if !h.GD.IsMuseum && level >= 2 {
		act["ave_join"] = map[string]any{"a": true, "e": -1, "s": "level"}
	}
	return map[string]any{
		"act":  act,
		"desc": map[string]any{},
	}
}

func (h *Stage1) levelMilestonesJSON() []any {
	if h.GD.IsMuseum {
		return []any{}
	}
	return []any{
		map[string]any{
			"tag":       "ave_join",
			"category":  "xp",
			"level_num": 2,
			"redeemer":  map[string]any{"t": "gent", "n": "ave_join", "q": 1},
		},
		map[string]any{
			"tag":       "alliance_join",
			"category":  "xp",
			"level_num": 2,
			"redeemer":  map[string]any{"t": "inv", "n": "alliance_join_entitlement", "q": 1},
		},
	}
}

func levelRewardsJSON(xp int) map[string]any {
	lvl := levelForXP(xp)
	nextXP := levelXPThreshold(60)
	if lvl < 60 {
		nextXP = levelXPThreshold(lvl + 1)
	}
	return map[string]any{
		"xp": map[string]any{
			"last_awarded_level": lvl,
			"prevLevelXp":        levelXPThreshold(lvl),
			"nextLevelXp":        nextXP,
		},
	}
}

func chatConfig(allianceID string) map[string]any {
	room := func(name, kind string) map[string]any {
		return map[string]any{"name": name, "type": kind, "attr": map[string]any{}}
	}
	rooms := []any{room("global", "global")}
	if allianceID != "" {
		rooms = append(rooms,
			room(allianceID, "alliance"),
			room(allianceID+"a", "alliance_activity"),
			room(allianceID+"o", "alliance_leadership"),
			room(allianceID+"_bg0", "ave"),
			room(allianceID+"_bg1", "ave"),
			room(allianceID+"_bg2", "ave"),
		)
	}
	return map[string]any{
		"url":             "ws://127.0.0.1:8091/chat",
		"rooms":           rooms,
		"client_ctr_attr": map[string]any{},
		"splitToken":      "--",
		"roomPostfix":     "",
	}
}

func addChatFor(data map[string]any, allianceID string) map[string]any {
	data["chatEnabled"] = true
	data["chat"] = chatConfig(allianceID)
	if _, ok := data["friends"]; !ok {
		data["friends"] = []any{}
	}
	data["chat_ban"] = map[string]any{}
	if _, ok := data["max_friends"]; !ok {
		data["max_friends"] = 0
	}
	return data
}

func (h *Stage1) currentAllianceID() string {
	state := h.Store.LoadAlliance()
	if aid, ok := state["selected_aid"].(string); ok {
		return aid
	}
	if h.GD.IsMuseum {
		return ""
	}
	return offlineAllianceID
}

func (h *Stage1) loginUser(sess store.Session) map[string]any {
	uidInt, err := strconv.ParseInt(sess.UID, 10, 64)
	if err != nil {
		uidInt = 1000000000001
	}
	return map[string]any{
		"uid":     uidInt,
		"name":    sess.Name,
		"level":   h.accountLevel(),
		"email":   "",
		"fbid":    "",
		"geo":     "US",
		"naid":    "",
		"cohort":  0,
		"revenue": 0,
	}
}

// HandleAuthLogin serves POST/GET /auth/login.
func (h *Stage1) HandleAuthLogin(w http.ResponseWriter, r *http.Request) {
	start := time.Now()
	req := readJSONBody(r)
	creds, _ := req["credentials"].(map[string]any)
	if creds == nil {
		creds = map[string]any{}
	}
	udid, _ := creds["udid"].(string)
	bid, _ := req["bid"].(string)
	devName, _ := creds["deviceName"].(string)
	devModel, _ := creds["deviceModel"].(string)

	fp := "local"
	switch {
	case udid != "":
		fp = udid
	case bid != "":
		fp = bid
	case devName != "":
		fp = devName
	case devModel != "":
		fp = devModel
	}

	found := h.Store.EnsureSession(fp, store.RandomNickname())
	sess := found
	if found.Name == "" || found.Name == "Commander" ||
		found.Name == store.RosterSafe(devName) || found.Name == store.RosterSafe(devModel) {
		sess = h.Store.SetSessionName(found.Stoken, store.RandomNickname())
	}

	h.writeEnvelope(w, r, start, map[string]any{
		"stoken":     sess.Stoken,
		"server_tag": "",
		"userToken":  "",
		"auth_data":  map[string]any{},
		"user":       h.loginUser(sess),
	})
}

// HandleAccountData serves GET/POST /account/data.
func (h *Stage1) HandleAccountData(w http.ResponseWriter, r *http.Request) {
	start := time.Now()
	raw, _ := h.resolveCannedBytes(r)
	var doc map[string]any
	if json.Unmarshal(raw, &doc) != nil {
		h.HandleCannedFallback(w, r)
		return
	}
	result, ok := doc["result"].(map[string]any)
	if !ok {
		h.HandleCannedFallback(w, r)
		return
	}

	xp := h.Store.PlayerXP(h.GD.IsMuseum)
	lvl := levelForXP(xp)
	res, _ := result["res"].(map[string]any)
	if res == nil {
		res = map[string]any{}
	}
	xpObj := map[string]any{"v": xp, "max": 999999999}
	scObj := map[string]any{"v": h.Store.PlayerGold(h.GD.IsMuseum), "max": 999999999}
	hcObj := map[string]any{"v": h.Store.PlayerHC(h.GD.IsMuseum), "max": 999999999}
	spObj := map[string]any{"v": h.GD.MasteryPointsRemaining(h.Store, lvl), "max": 999}
	pvpObj := map[string]any{"v": h.Store.PvPCur(h.GD.IsMuseum), "max": 999999999}

	// Register live 10x independent per-defender base gold generator resources on login.
	placements, _ := h.GD.BasePlacements(h.Store)
	nowS := time.Now().Unix()
	slotStates := h.GD.ComputeBaseGoldSlots(h.Store, placements, nowS)
	gs := h.GD.ComputeBaseGold(h.Store, placements, nowS)
	baseGoldObj := gamedata.BaseGoldSlotAccountObj(gs)

	info, _ := res["user_info"].(map[string]any)
	if info == nil {
		info = map[string]any{}
	}
	info["xp"] = xpObj
	info["sc"] = scObj
	info["hc"] = hcObj
	info["sp"] = spObj
	info["pvp-cur"] = pvpObj
	info["generic_bot_chip"] = pvpObj
	info["gold"] = baseGoldObj
	for _, gKey := range gamedata.BaseGoldSlotKeys {
		obj := gamedata.BaseGoldSlotAccountObj(slotStates[gKey])
		info[gKey] = obj
		res[gKey] = obj
	}
	awayXP := h.GD.AwayBuildingXP(h.Store)
	xpB1Obj := map[string]any{"v": awayXP, "max": 999999999}
	lvlB1Obj := map[string]any{"v": gamedata.AwayBuildingLevel(awayXP), "max": 3}
	energyStatus := h.GD.ComputePvEEnergy(h.Store, nowS)
	energyObj := gamedata.PvEEnergyAccountObj(energyStatus)
	info["xpB1"] = xpB1Obj
	info["lvlB1"] = lvlB1Obj
	info["pve-energy"] = energyObj
	info["energy_pve"] = energyObj
	res["user_info"] = info
	res["xp"] = xpObj
	res["sc"] = scObj
	res["hc"] = hcObj
	res["sp"] = spObj
	res["pvp-cur"] = pvpObj
	res["generic_bot_chip"] = pvpObj
	res["gold"] = baseGoldObj
	res["xpB1"] = xpB1Obj
	res["lvlB1"] = lvlB1Obj
	res["pve-energy"] = energyObj
	res["energy_pve"] = energyObj

	result["res"] = res
	result["pve-energy"] = energyObj
	result["st_status"] = "Enabled"
	result["buffs_config"] = h.GD.BuffsConfigPayload()
	result["buffs_set"] = h.GD.BuffsSetPayload()
	result["buffs"] = map[string]any{"activeBuffs": h.GD.ActiveBuffsPayload(h.Store, time.Now().Unix())}
	result["levelrewards"] = levelRewardsJSON(xp)
	result["ent"] = h.entitlementsJSON(lvl)
	result["levelrewards_milestones"] = h.levelMilestonesJSON()
	result["inventory"] = h.buildInventoryPayload()
	result["message"] = map[string]any{
		"name":    "message",
		"err":     "",
		"check":   "msg-" + strconv.FormatInt(nowS, 10),
		"refresh": nowS + 3600,
		"cache":   false,
		"message": h.GD.MessagesPayload(h.Store, nowS),
	}
	h.patchAccountMissionsConfig(result)

	aid := h.currentAllianceID()
	if aid == "" || h.GD.IsMuseum {
		delete(result, "alliance")
	} else {
		sess := h.Store.SessionForToken(r.URL.Query().Get("stoken"))
		result["alliance"] = h.buildOfflineAlliance(sess.UID, sess.Name)
	}
	addChatFor(result, aid)
	h.writeEnvelope(w, r, start, result)
}

func (h *Stage1) buildInventoryPayload() map[string]any {
	unlocked := 0
	if !h.GD.IsMuseum && h.accountLevel() >= 2 {
		unlocked = 1
	}
	return map[string]any{
		"repair_kit":                    h.Store.InventoryCount("repair_kit"),
		"team_repair_kit":               h.Store.InventoryCount("team_repair_kit"),
		"revive_kit":                    h.Store.InventoryCount("revive_kit"),
		"generic_awaken_2s":             h.Store.InventoryCount("generic_awaken_2s"),
		"generic_awaken_3s":             h.Store.InventoryCount("generic_awaken_3s"),
		"generic_awaken_4s":             h.Store.InventoryCount("generic_awaken_4s"),
		"generic_sig_2s":                h.Store.InventoryCount("generic_sig_2s"),
		"generic_sig_3s":                h.Store.InventoryCount("generic_sig_3s"),
		"generic_sig_4s":                h.Store.InventoryCount("generic_sig_4s"),
		"mastery_core_tier1":            h.Store.InventoryCount("mastery_core_tier1"),
		"mastery_core_tier2":            h.Store.InventoryCount("mastery_core_tier2"),
		"xp_boost_t1":                   h.Store.InventoryCount("xp_boost_t1"),
		"xp_boost_t2":                   h.Store.InventoryCount("xp_boost_t2"),
		"xp_boost_t3":                   h.Store.InventoryCount("xp_boost_t3"),
		"generic_bot_chip":              h.Store.PvPCur(h.GD.IsMuseum),
		"alliance_join_entitlement":     unlocked,
		"alliance_creation_entitlement": unlocked,
	}
}

// HandleAccountName serves /account/check-name and /account/name.
func (h *Stage1) HandleAccountName(w http.ResponseWriter, r *http.Request) {
	start := time.Now()
	save := strings.HasSuffix(r.URL.Path, "/account/name")
	req := readJSONBody(r)
	rawName, _ := req["name"].(string)
	name := store.CleanNickname(rawName)
	if name == "" {
		raw, _ := json.Marshal(map[string]any{
			"err":    "请输入 2 至 15 个汉字、字母、数字、- 或 _。",
			"error":  "请输入 2 至 15 个汉字、字母、数字、- 或 _。",
			"retry":  false,
			"fatal":  false,
			"result": map[string]any{},
		})
		w.Header().Set("Content-Type", "application/json")
		w.Header().Set("Content-Length", strconv.Itoa(len(raw)))
		w.WriteHeader(http.StatusOK)
		_, _ = w.Write(raw)
		return
	}
	if !save {
		h.writeEnvelope(w, r, start, map[string]any{})
		return
	}
	stoken := r.URL.Query().Get("stoken")
	sess := h.Store.SessionForToken(stoken)
	updated := h.Store.SetSessionName(sess.Stoken, name)
	h.writeEnvelope(w, r, start, map[string]any{
		"user": h.loginUser(updated),
	})
}

// HandleEntitlementsRefresh serves /gameentitlements/refresh.
func (h *Stage1) HandleEntitlementsRefresh(w http.ResponseWriter, r *http.Request) {
	start := time.Now()
	h.writeEnvelope(w, r, start, h.entitlementsJSON(h.accountLevel()))
}

// HandleUserProfile serves /userprofile and /userprofile/bulk.
func (h *Stage1) HandleUserProfile(w http.ResponseWriter, r *http.Request) {
	start := time.Now()
	req := readJSONBody(r)
	sess := h.Store.SessionForToken(r.URL.Query().Get("stoken"))
	now := time.Now().Unix()

	buildOne := func(uid, name string, lvl int) map[string]any {
		uidInt, err := strconv.ParseInt(uid, 10, 64)
		if err != nil {
			uidInt = 1000000000001
		}
		team := h.GD.ResolveTeam(h.Store.GetSavedQuestTeam())
		if len(team) == 0 {
			team = h.GD.DefaultTeam()
		}
		lead := ""
		if len(team) > 0 {
			lead = team[0]
		}
		xp := h.Store.PlayerXP(h.GD.IsMuseum)
		spAvail := h.GD.MasteryPointsRemaining(h.Store, lvl)
		return map[string]any{
			"uid":           uidInt,
			"name":          name,
			"level":         lvl,
			"aid":           h.currentAllianceID(),
			"tag":           "OFF",
			"strongestHero": lead,
			"lastLogin":     now,
			"time_last":     now,
			"levelrewards":  levelRewardsJSON(xp),
			"res": map[string]any{
				"xp": map[string]any{"v": xp, "max": 999999999},
				"sp": map[string]any{"v": spAvail, "max": 999},
			},
			"stats": map[string]any{},
		}
	}

	trimmed := strings.TrimRight(r.URL.Path, "/")
	if strings.HasSuffix(trimmed, "/userprofile/bulk") {
		users := []any{}
		if uids, ok := req["uids"].([]any); ok {
			for _, u := range uids {
				uidStr := ""
				switch v := u.(type) {
				case string:
					uidStr = v
				case float64:
					uidStr = strconv.FormatInt(int64(v), 10)
				}
				if uidStr != "" {
					users = append(users, buildOne(uidStr, sess.Name, h.accountLevel()))
				}
			}
		}
		h.writeEnvelope(w, r, start, map[string]any{"users": users})
		return
	}

	uid := ""
	switch v := req["uid"].(type) {
	case string:
		uid = v
	case float64:
		uid = strconv.FormatInt(int64(v), 10)
	}
	if uid == "" {
		uid = sess.UID
	}
	h.writeEnvelope(w, r, start, buildOne(uid, sess.Name, h.accountLevel()))
}

// HandleTutorialLogin serves /tutorial/get-login-data.
func (h *Stage1) HandleTutorialLogin(w http.ResponseWriter, r *http.Request) {
	start := time.Now()
	done := func() map[string]any {
		return map[string]any{"s": "completed", "current_bid": "", "branches": map[string]any{}}
	}
	res := map[string]any{
		"FTE":                  map[string]any{"s": 2, "current_bid": "FTEComplete", "branches": map[string]any{}},
		"ShieldTutorial":       done(),
		"RaidsTutorial":        done(),
		"BotPlacementTutorial": done(),
		"NavToQuestTutorial":   done(),
		"FightResultsTutorial": done(),
		"ModTutorial":          done(),
		"RelicsTutorial":       done(),
		"SparksTutorial":       done(),
		"ForgeBotTutorial":     done(),
		"RankUpTutorial":       done(),
		"UpgradeBotsScreen":    done(),
		"BotDupedTutorial":     done(),
		"ForgeModTutorial":     done(),
	}
	for _, tid := range h.Store.LoadCompletedTutorials() {
		if tid != "" && tid != "FTE" {
			res[tid] = done()
		}
	}
	h.writeEnvelope(w, r, start, res)
}

// HandleTutorialAction serves /tutorial/start-tutorial, /tutorial/start-branch, /tutorial/complete-tutorial, etc.
func (h *Stage1) HandleTutorialAction(w http.ResponseWriter, r *http.Request) {
	if strings.HasSuffix(r.URL.Path, "/tutorial/get-login-data") {
		h.HandleTutorialLogin(w, r)
		return
	}
	start := time.Now()
	req := readJSONBody(r)
	tid := firstNonEmptyStr(req, "tid", "tutorialId", "id")
	if tid == "" {
		h.HandleCannedFallback(w, r)
		return
	}
	bid := firstNonEmptyStr(req, "bid", "branchId")
	state := "completed"
	if tid == "FTE" && !strings.HasSuffix(r.URL.Path, "/tutorial/complete-tutorial") {
		state = "started"
	} else if tid != "FTE" {
		// Persist any shown/completed tutorial so it never pops up again on future app launches.
		h.Store.MarkTutorialCompleted(tid)
	}
	branches := map[string]any{}
	if bid != "" {
		branches[bid] = map[string]any{"s": state}
	}
	h.writeEnvelope(w, r, start, map[string]any{
		tid: map[string]any{
			"current_bid": bid,
			"s":           state,
			"branches":    branches,
		},
	})
}

func firstNonEmptyStr(m map[string]any, keys ...string) string {
	for _, k := range keys {
		if s, ok := m[k].(string); ok && s != "" {
			return s
		}
	}
	return ""
}

// HandleGetBaseHeroData serves POST /bcg/getBaseHeroData.
func (h *Stage1) HandleGetBaseHeroData(w http.ResponseWriter, r *http.Request) {
	start := time.Now()
	req := readJSONBody(r)
	heroes, _ := req["heroes"].([]any)
	st := h.Store.LoadState()
	isChallenge := st.ActiveQID == "9.1.1" || st.ActiveQID == "1.1.2"
	h.writeEnvelope(w, r, start, h.GD.BuildBaseHeroDetailsScaled(heroes, isChallenge))
}

// HandleSetSavedTeam serves POST /bcg/setSavedTeam.
func (h *Stage1) HandleSetSavedTeam(w http.ResponseWriter, r *http.Request) {
	start := time.Now()
	req := readJSONBody(r)
	teamID := "0"
	switch v := req["teamID"].(type) {
	case string:
		if v != "" {
			teamID = v
		}
	case float64:
		teamID = strconv.Itoa(int(v))
	}

	var heroes []string
	if arr, ok := req["heroes"].([]any); ok {
		for _, it := range arr {
			if s, ok := it.(string); ok && s != "" {
				heroes = append(heroes, s)
			}
		}
	}
	resolved := h.GD.ResolveTeam(heroes)
	if strings.HasPrefix(teamID, "PVP") || teamID == "raid" {
		h.Store.SetSavedRaidTeam(resolved)
	} else {
		h.Store.SetSavedQuestTeam(resolved)
	}

	progress := h.Store.LoadAllHeroProgress()
	heroEntries := make([]any, 0, len(resolved))
	for _, bid := range resolved {
		heroEntries = append(heroEntries, h.GD.BuildHeroEntryWithForge(h.Store, bid, progress))
	}
	savedTeam := map[string]any{"sid": teamID, "heroes": heroEntries}

	activeAID := ""
	if !h.GD.IsMuseum {
		stState := h.Store.LoadState()
		if stState.ActiveQID != "" {
			for _, pos := range stState.Positions {
				if pos.QID == stState.ActiveQID && !h.GD.IsQuestFinalBossCompleted(pos) {
					activeAID = stState.ActiveQID + "-0"
					break
				}
			}
		}
	}
	hps := h.Store.LoadQuestHeroHPs()

	buildActive := func(aid string) map[string]any {
		bids := resolved
		if aid == "1.1.5-0" {
			bids = []string{"rodimusprime_gs_mp09"}
		} else if (aid == "1.1.3-0" || aid == "1.1.4-0" || aid == "1.1.6-0") && len(bids) > 1 {
			bids = bids[:1]
		}
		heroMap := map[string]any{}
		useSavedHP := !h.GD.IsMuseum && activeAID != "" && aid == activeAID
		for _, bid := range bids {
			ent := h.GD.BuildHeroEntryWithForge(h.Store, bid, progress)
			if !h.GD.IsMuseum {
				if useSavedHP {
					if hp, ok := hps[bid]; ok {
						ent["hp"] = hp
					} else {
						ent["hp"] = 1.0
					}
				} else {
					ent["hp"] = 1.0
				}
			}
			heroMap[bid] = ent
		}
		return map[string]any{
			"aid":    aid,
			"type":   "pve",
			"modes":  []any{"PvE"},
			"heroes": heroMap,
			"expire": 0,
		}
	}

	var activeTeams []any
	if strings.HasPrefix(teamID, "PVP") {
		activeTeams = []any{buildActive("arena_versus"), buildActive("custom_arena")}
	} else {
		aids := []string{"1.1.1-" + teamID, "1.1.2-0", "1.1.3-0", "1.1.4-0", "1.1.5-0", "1.1.6-0", "1.1.7-0", "2.1.1-0", "2.2.1-0", "2.3.1-0", "2.4.1-0", "2.5.1-0", "9.1.1-0"}
		for _, qid := range h.GD.StoryProgressionOrder() {
			aids = append(aids, qid+"-0")
		}
		activeTeams = make([]any, 0, len(aids))
		for _, aid := range aids {
			activeTeams = append(activeTeams, buildActive(aid))
		}
	}

	h.writeEnvelope(w, r, start, map[string]any{
		"updates": map[string]any{
			"savedTeams":  []any{savedTeam},
			"activeTeams": activeTeams,
		},
		"deletes": map[string]any{},
	})
}

// HandleEventsRefresh serves GET /autorefresh/events/refresh.
func (h *Stage1) HandleEventsRefresh(w http.ResponseWriter, r *http.Request) {
	start := time.Now()
	fname := "GET__events_refresh.json"
	if h.GD.IsMuseum {
		fname = "GET__events_refresh_museum.json"
	}
	if raw, err := os.ReadFile(filepath.Join(h.respDir(), fname)); err == nil {
		w.Header().Set("Content-Type", "application/json")
		w.Header().Set("Content-Length", strconv.Itoa(len(raw)))
		w.WriteHeader(http.StatusOK)
		_, _ = w.Write(raw)
		return
	}
	h.writeEnvelope(w, r, start, map[string]any{
		"check":   "museum-offline",
		"refresh": 0,
		"cache":   false,
		"events":  []any{},
	})
}

// HandleGroupRefresh serves GET /autorefresh/grouprefresh.
func (h *Stage1) HandleGroupRefresh(w http.ResponseWriter, r *http.Request) {
	start := time.Now()
	q := r.URL.Query()
	now := time.Now().Unix()

	var groupNames []string
	hasMissions := false
	hasGamestore := false
	for k, vals := range q {
		if strings.HasPrefix(k, "groups.") && strings.HasSuffix(k, ".name") {
			for _, v := range vals {
				if v == "" {
					continue
				}
				if v == "missionsconfig" {
					hasMissions = true
				} else if v == "gamestore" {
					hasGamestore = true
				}
				groupNames = append(groupNames, v)
			}
		}
	}

	updates := []any{}
	if hasMissions {
		updates = append(updates, map[string]any{
			"name":           "missionsconfig",
			"err":            "",
			"check":          "offline-away-v1",
			"refresh":        now + 3600,
			"cache":          false,
			"missionsconfig": h.MissionsConfigPayload(),
		})
	}
	if hasGamestore {
		updates = append(updates, map[string]any{
			"name":      "gamestore",
			"err":       "",
			"check":     "offline-gs-v3",
			"locCheck":  "",
			"refresh":   0,
			"gamestore": h.GD.GameStoreData(),
			"cache":     false,
		})
	}
	for _, group := range groupNames {
		if group == "missionsconfig" || group == "gamestore" || group == "tuning" {
			continue
		}
		switch group {
		case "raid":
			state := h.loadRaidNow()
			ref := h.GD.RaidRefreshResult(h.Store, state, now)
			raidData := map[string]any{}
			if rd, ok := ref["raid"].(map[string]any); ok {
				for k, v := range rd {
					if k != "activeQuests" {
						raidData[k] = v
					}
				}
			}
			updates = append(updates, map[string]any{
				"name":    "raid",
				"err":     "",
				"check":   "raid-live-" + strconv.FormatInt(now, 10),
				"refresh": now + 30,
				"cache":   false,
				"raid":    raidData,
			})
		case "gacha":
			updates = append(updates, map[string]any{
				"name":    "gacha",
				"err":     "",
				"check":   "offline-gacha-1",
				"refresh": now + 3600,
				"cache":   false,
				"gacha":   h.GD.GachaRefreshResult(h.Store, now)["gacha"],
			})
		case "objectives":
			updates = append(updates, map[string]any{
				"name":       "objectives",
				"err":        "",
				"check":      "offline-obj-" + strconv.FormatInt(now, 10),
				"refresh":    now + 300,
				"cache":      false,
				"objectives": h.GD.AwayObjectivesPayload(h.Store, now),
			})
		case "ave":
			updates = append(updates, map[string]any{
				"name":    "ave",
				"err":     "",
				"check":   "offline-ave-1",
				"refresh": now + 3600,
				"cache":   false,
				"ave":     map[string]any{"activeQuests": map[string]any{}},
			})
		case "message":
			msg := h.GD.MessagesPayload(h.Store, now)
			updates = append(updates, map[string]any{
				"name":    "message",
				"err":     "",
				"check":   "msg-" + strconv.FormatInt(now, 10),
				"refresh": now + 3600,
				"cache":   false,
				"message": msg,
			})
		default:
			check := "offline-1"
			if group == "events" {
				check = "offline-ave-v999"
			}
			updates = append(updates, map[string]any{
				"name":    group,
				"err":     "",
				"check":   check,
				"refresh": now + 3600,
				"cache":   false,
				group:     map[string]any{},
			})
		}
	}

	h.writeEnvelope(w, r, start, map[string]any{"updates": updates})
}

// HandleChatData serves /chat/data.
func (h *Stage1) HandleChatData(w http.ResponseWriter, r *http.Request) {
	start := time.Now()
	h.writeEnvelope(w, r, start, addChatFor(map[string]any{}, h.currentAllianceID()))
}

// HandleChatToken serves /chat/token.
func (h *Stage1) HandleChatToken(w http.ResponseWriter, r *http.Request) {
	start := time.Now()
	h.writeEnvelope(w, r, start, map[string]any{})
}

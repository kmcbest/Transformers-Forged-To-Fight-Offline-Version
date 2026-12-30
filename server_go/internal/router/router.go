package router

import (
	"encoding/json"
	"net/http"

	"tftf-server/internal/config"
	"tftf-server/internal/gamedata"
	"tftf-server/internal/handlers"
	"tftf-server/internal/store"
)

// New builds the main HTTP handler. Migrated Go endpoints are registered here;
// everything else falls through to fallback (the Legible reverse proxy).
func New(cfg config.Config, fallback http.Handler, legibleReady func() bool) http.Handler {
	mux := http.NewServeMux()
	st := store.New(cfg.LogDir, cfg.WorkDir)
	gd := gamedata.Load(cfg.WorkDir, cfg.Edition)
	s1 := handlers.NewStage1(cfg, st, gd, fallback)

	mux.HandleFunc("/_go/health", func(w http.ResponseWriter, r *http.Request) {
		ready := false
		if legibleReady != nil {
			ready = legibleReady()
		}
		w.Header().Set("Content-Type", "application/json")
		w.WriteHeader(http.StatusOK)
		_ = json.NewEncoder(w).Encode(map[string]any{
			"status":        "ok",
			"engine":        "go",
			"stage":         "stage-4-standalone",
			"standalone":    fallback == nil,
			"port":          cfg.HTTPPort,
			"edition":       cfg.Edition,
			"proxy_enabled": fallback != nil,
			"legible_ready": ready,
		})
	})

	// Stage 1 migrated hot-path endpoints.
	mux.HandleFunc("/odr/get-manifest", s1.HandleODRManifest)
	mux.HandleFunc("/bcg/getLoginData", s1.HandleGetLoginData)
	mux.HandleFunc("/bcg/getUserData", s1.HandleGetUserData)
	mux.HandleFunc("/quests/quest-list", s1.HandleQuestList)
	mux.HandleFunc("/quests/quest-progression", s1.HandleQuestProgression)
	mux.HandleFunc("/quests/quest-active", s1.HandleQuestActive)
	mux.HandleFunc("/quests/quest-detail/", s1.HandleQuestDetail)
	mux.HandleFunc("/quests/quest-map/", s1.HandleQuestMap)
	mux.HandleFunc("/quests/quest-quit/", s1.HandleQuestQuit)
	mux.HandleFunc("/quests/sweep/", s1.HandleQuestSweep)
	mux.HandleFunc("/quests/sweep-info/", s1.HandleQuestSweepInfo)

	// Stage 2A migrated upgrade & forging endpoints.
	mux.HandleFunc("/bcg/getHeroXPCurve", s1.HandleGetHeroXPCurve)
	mux.HandleFunc("/bcg/upgrade-hero", s1.HandleUpgradeHero)
	mux.HandleFunc("/bcg/evolve-hero", s1.HandleEvolveHero)
	mux.HandleFunc("/bcg/sell-hero", s1.HandleSellHero)

	// Stage 2B migrated gacha, gamestore & inventory endpoints.
	mux.HandleFunc("/autorefresh/gacha/refresh", s1.HandleGachaRefresh)
	mux.HandleFunc("/gacha/claimfree", s1.HandleGachaClaimFree)
	mux.HandleFunc("/gacha/pick", s1.HandleGachaPick)
	mux.HandleFunc("/autorefresh/gamestore/refresh", s1.HandleGameStoreRefresh)
	mux.HandleFunc("/inventory", s1.HandleInventory)
	mux.HandleFunc("/gamestore/buy", s1.HandleGameStoreBuy)
	mux.HandleFunc("/gamestore/use", s1.HandleGameStoreUse)
	mux.HandleFunc("/quests/use/", s1.HandleQuestUse)

	// Masteries (SkillTrees) endpoints.
	mux.HandleFunc("/skilltrees/skilltrees-list", s1.HandleSkillTreesList)
	mux.HandleFunc("/skilltrees/unlock-node-level/", s1.HandleSkillTreesUnlock)
	mux.HandleFunc("/skilltrees/activate-node-level/", s1.HandleSkillTreesActivate)
	mux.HandleFunc("/skilltrees/activate-multiple-nodes", s1.HandleSkillTreesActivateMultiple)
	mux.HandleFunc("/skilltrees/reset-tree-progress/", s1.HandleSkillTreesReset)

	// Stage 3 migrated base (with 10x gold generation/collection) & raid endpoints.
	mux.HandleFunc("/base/active", s1.HandleBaseActive)
	mux.HandleFunc("/base/place/", s1.HandleBaseEdit)
	mux.HandleFunc("/base/remove/", s1.HandleBaseEdit)
	mux.HandleFunc("/base/swap/", s1.HandleBaseEdit)
	mux.HandleFunc("/base/claim/", s1.HandleBaseClaim)
	mux.HandleFunc("/base/claimMultiple/", s1.HandleBaseClaim)
	mux.HandleFunc("/tftf/raid/fields", s1.HandleRaidBridgeFields)
	mux.HandleFunc("/tftf/raid/sync", s1.HandleRaidBridgeSync)
	mux.HandleFunc("/autorefresh/raid/refresh", s1.HandleRaidRefresh)
	mux.HandleFunc("/matches/find-match/raid", s1.HandleRaidFindMatch)
	mux.HandleFunc("/matches/activate-match/raid", s1.HandleRaidActivateMatch)
	mux.HandleFunc("/raid/claim/", s1.HandleRaidClaim)
	mux.HandleFunc("/quests/quest-join/", s1.HandleQuestJoin)
	mux.HandleFunc("/quests/quest-movedir/", s1.HandleQuestMoveDir)
	mux.HandleFunc("/matches/activate-match/quests_fight", s1.HandleActivateQuestFight)
	mux.HandleFunc("/matches/resolve-match/quests_fight", s1.HandleResolveQuestFight)

	// Stage 4 standalone endpoints (eliminating Legible completely).
	mux.HandleFunc("/auth/login", s1.HandleAuthLogin)
	mux.HandleFunc("/account/data", s1.HandleAccountData)
	mux.HandleFunc("/account/check-name", s1.HandleAccountName)
	mux.HandleFunc("/account/name", s1.HandleAccountName)
	mux.HandleFunc("/gameentitlements/refresh", s1.HandleEntitlementsRefresh)
	mux.HandleFunc("/userprofile", s1.HandleUserProfile)
	mux.HandleFunc("/userprofile/", s1.HandleUserProfile)
	mux.HandleFunc("/userprofile/bulk", s1.HandleUserProfile)
	mux.HandleFunc("/tutorial/", s1.HandleTutorialAction)
	mux.HandleFunc("/bcg/getBaseHeroData", s1.HandleGetBaseHeroData)
	mux.HandleFunc("/bcg/setSavedTeam", s1.HandleSetSavedTeam)
	mux.HandleFunc("/autorefresh/events/refresh", s1.HandleEventsRefresh)
	mux.HandleFunc("/events/refresh", s1.HandleEventsRefresh)
	mux.HandleFunc("/autorefresh/missionsconfig/refresh", s1.HandleMissionsConfigRefresh)
	mux.HandleFunc("/autorefresh/objectives/refresh", s1.HandleObjectivesAutoRefresh)
	mux.HandleFunc("/objectives/refresh", s1.HandleObjectivesRefresh)
	mux.HandleFunc("/objectives/activate", s1.HandleObjectivesActivate)
	mux.HandleFunc("/objectives/complete", s1.HandleObjectivesComplete)
	mux.HandleFunc("/objectives/cancel", s1.HandleObjectivesCancel)
	mux.HandleFunc("/autorefresh/grouprefresh", s1.HandleGroupRefresh)
	mux.HandleFunc("/chat/data", s1.HandleChatData)
	mux.HandleFunc("/chat/token", s1.HandleChatToken)
	mux.HandleFunc("/autorefresh/message/refresh", s1.HandleMessageRefresh)
	mux.HandleFunc("/messages/readmulti", s1.HandleMessageReadMulti)
	mux.HandleFunc("/messages/deletemulti", s1.HandleMessageDeleteMulti)
	mux.HandleFunc("/messages/claim/", s1.HandleMessageClaim)
	mux.HandleFunc("/quests/quest-begin/", s1.HandleQuestBegin)
	mux.HandleFunc("/tftf/alliance/sync", s1.HandleAllianceBridgeSync)
	mux.HandleFunc("/alliances/", s1.HandleAlliances)
	mux.HandleFunc("/tftf/ave/sync", s1.HandleAvESync)
	mux.HandleFunc("/pvp/", s1.HandlePvP)
	mux.HandleFunc("/matches/activate-match/pvp_fight", s1.HandlePvP)
	mux.HandleFunc("/matches/resolve-match/pvp_fight", s1.HandlePvP)

	if fallback != nil {
		mux.Handle("/", fallback)
	} else {
		mux.HandleFunc("/", s1.HandleCannedFallback)
	}

	return mux
}

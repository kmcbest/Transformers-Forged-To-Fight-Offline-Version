package handlers

import (
	"encoding/json"
	"log"
	"net/http"
	"os"
	"path/filepath"
	"strconv"
	"strings"
	"sync"
	"time"

	"tftf-server/internal/config"
	"tftf-server/internal/gamedata"
	"tftf-server/internal/store"
)

type Stage1 struct {
	Cfg        config.Config
	Store      *store.Store
	GD         *gamedata.Engine
	LoginData  []byte
	Fallback   http.Handler
	pvpMu      sync.Mutex
	pvpMatches map[string]*pvpSeriesState
}

func NewStage1(cfg config.Config, st *store.Store, gd *gamedata.Engine, fallback http.Handler) *Stage1 {
	h := &Stage1{
		Cfg:      cfg,
		Store:    st,
		GD:       gd,
		Fallback: fallback,
	}
	loginFile := "GET__bcg_getLoginData_progression.json"
	if gd.IsMuseum {
		loginFile = "GET__bcg_getLoginData_museum.json"
	}
	if raw, err := os.ReadFile(filepath.Join(cfg.WorkDir, "Server", "responses", loginFile)); err == nil && len(raw) > 0 {
		h.LoginData = overlayStatModifiers(cfg.WorkDir, raw)
		log.Printf("[TFTF-GO] preloaded %s (%d bytes)", loginFile, len(h.LoginData))
	}
	return h
}

// overlayStatModifiers merges Server/data/stat_modifiers.json and stat_mod_appears.json
// by key into pre-baked getLoginData, preserving injected UI profile entries while
// making skill table edits take effect immediately without re-running Legible.
func overlayStatModifiers(workDir string, raw []byte) []byte {
	modsRaw, modsErr := os.ReadFile(filepath.Join(workDir, "Server", "data", "stat_modifiers.json"))
	apprsRaw, apprsErr := os.ReadFile(filepath.Join(workDir, "Server", "data", "stat_mod_appears.json"))
	if modsErr != nil && apprsErr != nil {
		return raw
	}

	var top map[string]json.RawMessage
	if err := json.Unmarshal(raw, &top); err != nil {
		return raw
	}
	resRaw, ok := top["result"]
	if !ok {
		return raw
	}
	var res map[string]json.RawMessage
	if err := json.Unmarshal(resRaw, &res); err != nil {
		return raw
	}

	mergeSection := func(field string, diskRaw []byte) int {
		if len(diskRaw) == 0 {
			return 0
		}
		var diskMap map[string]json.RawMessage
		if err := json.Unmarshal(diskRaw, &diskMap); err != nil || len(diskMap) == 0 {
			return 0
		}
		existing := make(map[string]json.RawMessage, len(diskMap))
		if cur, ok := res[field]; ok && len(cur) > 0 {
			_ = json.Unmarshal(cur, &existing)
		}
		for k, v := range diskMap {
			existing[k] = v
		}
		if encoded, err := json.Marshal(existing); err == nil {
			res[field] = encoded
			return len(diskMap)
		}
		return 0
	}

	mCnt := mergeSection("statMods", modsRaw)
	aCnt := mergeSection("statModAppears", apprsRaw)
	if mCnt == 0 && aCnt == 0 {
		return raw
	}

	newRes, err := json.Marshal(res)
	if err != nil {
		return raw
	}
	top["result"] = newRes
	out, err := json.Marshal(top)
	if err != nil {
		return raw
	}
	log.Printf("[TFTF-GO] overlaid live stat_modifiers (%d) & stat_mod_appears (%d) into getLoginData", mCnt, aCnt)
	return out
}

// HandleODRManifest serves /odr/get-manifest with automatic :8090 -> :18090 rewrite.
func (h *Stage1) HandleODRManifest(w http.ResponseWriter, r *http.Request) {
	start := time.Now()
	var body []byte
	var src string

	if h.Cfg.ODRDir != "" {
		p := filepath.Join(h.Cfg.ODRDir, "manifest.json")
		if raw, err := os.ReadFile(p); err == nil {
			body = raw
			src = "odr_dir/manifest.json"
		}
	}
	if len(body) == 0 {
		p := filepath.Join(h.Cfg.WorkDir, "Server", "responses", "GET__odr_get-manifest.json")
		if raw, err := os.ReadFile(p); err == nil {
			body = raw
			src = "responses/GET__odr_get-manifest.json"
		}
	}
	if len(body) == 0 {
		if h.Fallback != nil {
			h.Fallback.ServeHTTP(w, r)
			return
		}
		http.Error(w, `{"error":"manifest_not_found","result":null}`, http.StatusNotFound)
		return
	}

	rewritten := []byte(strings.ReplaceAll(string(body), "http://127.0.0.1:8090", "http://127.0.0.1:18090"))
	w.Header().Set("Content-Type", "application/json")
	w.Header().Set("Content-Length", strconv.Itoa(len(rewritten)))
	w.WriteHeader(http.StatusOK)
	_, _ = w.Write(rewritten)
	log.Printf("[TFTF-GO][go] %s %s -> 200 (%s, %dB, %dms)", r.Method, r.URL.Path, src, len(rewritten), time.Since(start).Milliseconds())
}

// HandleGetLoginData serves pre-baked /bcg/getLoginData from memory in <2ms.
func (h *Stage1) HandleGetLoginData(w http.ResponseWriter, r *http.Request) {
	if len(h.LoginData) == 0 {
		if h.Fallback != nil {
			h.Fallback.ServeHTTP(w, r)
			return
		}
		http.Error(w, `{"error":"login_data_missing","result":null}`, http.StatusInternalServerError)
		return
	}
	start := time.Now()
	w.Header().Set("Content-Type", "application/json")
	w.Header().Set("Content-Length", strconv.Itoa(len(h.LoginData)))
	w.WriteHeader(http.StatusOK)
	_, _ = w.Write(h.LoginData)
	log.Printf("[TFTF-GO][go] %s %s -> 200 (cached, %dB, %dms)", r.Method, r.URL.Path, len(h.LoginData), time.Since(start).Milliseconds())
}

// HandleGetUserData serves /bcg/getUserData directly from .fakeserver-* saves in <5ms.
func (h *Stage1) HandleGetUserData(w http.ResponseWriter, r *http.Request) {
	start := time.Now()
	result := h.GD.BuildUserData(h.Store)
	envelope := map[string]any{
		"error":  nil,
		"result": result,
	}
	raw, err := json.Marshal(envelope)
	if err != nil {
		log.Printf("[TFTF-GO][err] marshal getUserData: %v", err)
		http.Error(w, `{"error":"marshal_error","result":null}`, http.StatusInternalServerError)
		return
	}
	w.Header().Set("Content-Type", "application/json")
	w.Header().Set("Content-Length", strconv.Itoa(len(raw)))
	w.WriteHeader(http.StatusOK)
	_, _ = w.Write(raw)
	log.Printf("[TFTF-GO][go] %s %s -> 200 (%dB, %dms)", r.Method, r.URL.Path, len(raw), time.Since(start).Milliseconds())
}

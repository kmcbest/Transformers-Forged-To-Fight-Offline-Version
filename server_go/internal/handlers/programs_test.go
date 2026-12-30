package handlers

import (
	"bytes"
	"encoding/json"
	"net/http"
	"net/http/httptest"
	"path/filepath"
	"strconv"
	"testing"
)

func TestLoginDataInjectsRarityPropertiesAndProgramsEndToEnd(t *testing.T) {
	base, _ := newMasteryTestStage(t, "progression")
	st := base.Store
	gd := base.GD
	cfg := base.Cfg
	if cfg.WorkDir == "" {
		cfg.WorkDir = filepath.Clean(filepath.Join("..", "..", ".."))
	}
	s1 := NewStage1(cfg, st, gd, http.NotFoundHandler())

	// 1. Verify getLoginData contains rarityProperties "1".."5" matching BCGRarityPropertiesBase.
	var loginEnv struct {
		Result struct {
			RarityProperties map[string]struct {
				ID        string `json:"id"`
				M         int    `json:"m"`
				RarityMap int    `json:"rarityMap"`
				MS        int    `json:"ms"`
			} `json:"rarityProperties"`
		} `json:"result"`
	}
	if err := json.Unmarshal(s1.LoginData, &loginEnv); err != nil {
		t.Fatalf("unmarshal LoginData: %v", err)
	}
	for star := 1; star <= 5; star++ {
		k := strconv.Itoa(star)
		rp, ok := loginEnv.Result.RarityProperties[k]
		if !ok {
			t.Fatalf("missing rarityProperties[%q] in getLoginData", k)
		}
		if rp.ID != k || rp.M != star || rp.RarityMap != star || rp.MS < 99 {
			t.Fatalf("bad rarityProperties[%q]: %+v", k, rp)
		}
	}

	// 2. Verify GameStore consumable definitions have bidirectional flags.
	gs := gd.GameStoreData()
	itemsMap := gs["items"].(map[string]any)
	consumables := itemsMap["consumable"].([]map[string]any)
	seen := map[string]map[string]any{}
	for _, it := range consumables {
		if n, ok := it["n"].(string); ok {
			seen[n] = it
		}
	}
	for _, name := range []string{"generic_awaken_3s", "generic_sig_3s"} {
		it, ok := seen[name]
		if !ok {
			t.Fatalf("missing %s in gamestore consumables", name)
		}
		if it["use_inv_scr"] != true || it["use_on_hero"] != true || it["h_tags"] != "3" {
			t.Fatalf("%s missing required client flags: %+v", name, it)
		}
	}

	// 3. End-to-end /gamestore/use: awaken an unawakened 3-star bot, then add 2 sig levels.
	targetBid := "cheetor_3s"
	st.GrantOwnedBot(gd.OwnedBots(st), targetBid)
	_ = st.SaveHeroProgress(targetBid, 1, 1, 0, 0)
	_ = st.UpdateInventoryCount("generic_awaken_3s", 1)
	_ = st.UpdateInventoryCount("generic_sig_3s", 3)

	postUse := func(body map[string]any) map[string]any {
		raw, _ := json.Marshal(body)
		req := httptest.NewRequest(http.MethodPost, "/gamestore/use", bytes.NewReader(raw))
		rec := httptest.NewRecorder()
		s1.HandleGameStoreUse(rec, req)
		if rec.Code != http.StatusOK {
			t.Fatalf("POST /gamestore/use status=%d body=%s", rec.Code, rec.Body.String())
		}
		var out map[string]any
		if err := json.Unmarshal(rec.Body.Bytes(), &out); err != nil {
			t.Fatalf("decode response: %v", err)
		}
		return out
	}

	// Awaken (single use)
	resp1 := postUse(map[string]any{
		"items": []map[string]any{
			{"version_id": "v1", "item_name": "generic_awaken_3s", "context": map[string]any{"bid": targetBid}},
		},
	})
	if resp1["error"] != nil {
		t.Fatalf("awaken error: %v", resp1["error"])
	}
	if got := st.LoadAllHeroProgress()[targetBid].SigLvl; got != 1 {
		t.Fatalf("expected SigLvl=1 after awaken, got %d", got)
	}
	if got := st.InventoryCount("generic_awaken_3s"); got != 0 {
		t.Fatalf("expected generic_awaken_3s count=0, got %d", got)
	}

	// Signature +2 (multi-order array as sent by ItemUseHelpers.UseMultiUseItem)
	resp2 := postUse(map[string]any{
		"items": []map[string]any{
			{"version_id": "v1", "item_name": "generic_sig_3s", "context": map[string]any{"bid": targetBid}},
			{"version_id": "v1", "item_name": "generic_sig_3s", "context": map[string]any{"bid": targetBid}},
		},
	})
	if resp2["error"] != nil {
		t.Fatalf("sig up error: %v", resp2["error"])
	}
	if got := st.LoadAllHeroProgress()[targetBid].SigLvl; got != 3 {
		t.Fatalf("expected SigLvl=3 after +2 sig, got %d", got)
	}
	if got := st.InventoryCount("generic_sig_3s"); got != 1 {
		t.Fatalf("expected generic_sig_3s count=1, got %d", got)
	}
}

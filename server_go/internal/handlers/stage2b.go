package handlers

import (
	"log"
	"net/http"
	"time"
)

func (h *Stage1) writeLoggedEnvelope(w http.ResponseWriter, r *http.Request, start time.Time, env map[string]any) {
	h.writeRawEnvelope(w, r, start, env)
	log.Printf("[TFTF-GO][go] %s %s -> 200 (%dms)", r.Method, r.URL.Path, time.Since(start).Milliseconds())
}

// HandleGachaRefresh serves /autorefresh/gacha/refresh in <2ms.
func (h *Stage1) HandleGachaRefresh(w http.ResponseWriter, r *http.Request) {
	start := time.Now()
	res := h.GD.GachaRefreshResult(h.Store, time.Now().Unix())
	h.writeEnvelope(w, r, start, res)
}

// HandleGachaClaimFree serves /gacha/claimfree in <2ms.
func (h *Stage1) HandleGachaClaimFree(w http.ResponseWriter, r *http.Request) {
	start := time.Now()
	req := readJSONBody(r)
	box := jsonString(req, "box", "")
	env := h.GD.GachaClaimFree(h.Store, box, time.Now().Unix())
	h.writeLoggedEnvelope(w, r, start, env)
}

// HandleGachaPick serves /gacha/pick in <2ms.
func (h *Stage1) HandleGachaPick(w http.ResponseWriter, r *http.Request) {
	start := time.Now()
	req := readJSONBody(r)
	box := jsonString(req, "box", "")
	payment := jsonString(req, "payment", "")
	spins := jsonInt(req, "spins", 1)
	env := h.GD.GachaPick(h.Store, box, payment, spins, nil)
	h.writeLoggedEnvelope(w, r, start, env)
}

// HandleGameStoreRefresh serves /autorefresh/gamestore/refresh in <1ms.
func (h *Stage1) HandleGameStoreRefresh(w http.ResponseWriter, r *http.Request) {
	start := time.Now()
	res := map[string]any{
		"check":     "offline-gs-v3",
		"refresh":   0,
		"cache":     false,
		"gamestore": h.GD.GameStoreData(),
	}
	h.writeEnvelope(w, r, start, res)
}

// HandleInventory serves /inventory in <1ms.
func (h *Stage1) HandleInventory(w http.ResponseWriter, r *http.Request) {
	start := time.Now()
	h.writeEnvelope(w, r, start, h.GD.InventoryJSON(h.Store))
}

// HandleGameStoreBuy serves /gamestore/buy in <2ms.
func (h *Stage1) HandleGameStoreBuy(w http.ResponseWriter, r *http.Request) {
	start := time.Now()
	req := readJSONBody(r)
	var pricingID string
	qty := 1
	if items, ok := req["items"].([]any); ok && len(items) > 0 {
		if first, ok := items[0].(map[string]any); ok {
			pricingID = jsonString(first, "pricing_id", "")
			qty = jsonInt(first, "quantity", 1)
		}
	}
	env := h.GD.BuyGameStore(h.Store, pricingID, qty)
	h.writeLoggedEnvelope(w, r, start, env)
}

func (h *Stage1) handleUseConsumable(w http.ResponseWriter, r *http.Request, questUse bool) {
	start := time.Now()
	req := readJSONBody(r)
	var itemNames []string
	var bid string
	if items, ok := req["items"].([]any); ok {
		for i, raw := range items {
			if m, ok := raw.(map[string]any); ok {
				name := jsonString(m, "item_name", "")
				cnt := jsonInt(m, "quantity", 1)
				if cnt < 1 {
					cnt = 1
				}
				for q := 0; q < cnt; q++ {
					itemNames = append(itemNames, name)
				}
				if i == 0 {
					if ctx, ok := m["context"].(map[string]any); ok {
						bid = jsonString(ctx, "bid", "")
					}
				}
			}
		}
	}
	if bid == "" {
		if ctx, ok := req["context"].(map[string]any); ok {
			bid = jsonString(ctx, "bid", "")
		}
	}
	env := h.GD.UseGameStore(h.Store, itemNames, bid, questUse)
	h.writeLoggedEnvelope(w, r, start, env)
}

// HandleGameStoreUse serves /gamestore/use in <2ms.
func (h *Stage1) HandleGameStoreUse(w http.ResponseWriter, r *http.Request) {
	h.handleUseConsumable(w, r, false)
}

// HandleQuestUse serves /quests/use/* in <2ms.
func (h *Stage1) HandleQuestUse(w http.ResponseWriter, r *http.Request) {
	h.handleUseConsumable(w, r, true)
}

package handlers

import (
	"encoding/json"
	"net/http"
	"net/http/httptest"
	"testing"
)

func TestSystemMailFlowContract(t *testing.T) {
	h, _ := newMasteryTestStage(t, "progression")

	// 1. /account/data must expose message section with New Quintessa launch mail.
	req := httptest.NewRequest(http.MethodGet, "/account/data", nil)
	rec := httptest.NewRecorder()
	h.HandleAccountData(rec, req)
	var acc map[string]any
	if err := json.Unmarshal(rec.Body.Bytes(), &acc); err != nil {
		t.Fatalf("unmarshal /account/data: %v", err)
	}
	res, _ := acc["result"].(map[string]any)
	msgEnv, _ := res["message"].(map[string]any)
	if msgEnv == nil {
		t.Fatalf("missing message section in /account/data")
	}
	if chk, _ := msgEnv["check"].(string); chk == "" {
		t.Fatalf("message envelope missing AutoRefreshAPI 'check' key: %+v", msgEnv)
	}
	if refVal, ok := msgEnv["refresh"].(float64); !ok || refVal <= 0 {
		t.Fatalf("message envelope missing AutoRefreshAPI 'refresh' key: %+v", msgEnv)
	}
	msg, _ := msgEnv["message"].(map[string]any)
	if msg == nil {
		t.Fatalf("missing inner message payload in /account/data message envelope: %+v", msgEnv)
	}
	msgs, _ := msg["messages"].([]any)
	if len(msgs) == 0 {
		t.Fatalf("expected at least 1 system mail in progression mode")
	}
	first, _ := msgs[0].(map[string]any)
	if first["mid"] != "nq_launch_2026_12_30" || first["mtype"] != "mass_basic" {
		t.Fatalf("unexpected mail header: %+v", first)
	}
	gift, _ := first["g"].(map[string]any)
	if gift == nil || gift["b"] != "default" || gift["curl"] != "/messages/claim/nq_launch_2026_12_30" || gift["c"] != false {
		t.Fatalf("unexpected gift payload: %+v", gift)
	}

	// 2. Deleting before claiming must be blocked in cants.
	delBefore := doJSONReq(t, h.HandleMessageDeleteMulti, http.MethodPost, "/messages/deletemulti", map[string]any{
		"mids": "nq_launch_2026_12_30",
	})
	cants, _ := delBefore["result"].(map[string]any)["cants"].([]any)
	if len(cants) != 1 {
		t.Fatalf("expected unclaimed gift mail to be protected from deletion, got %v", delBefore)
	}

	// 3. Read mail.
	readDoc := doJSONReq(t, h.HandleMessageReadMulti, http.MethodPost, "/messages/readmulti", map[string]any{
		"mids": "nq_launch_2026_12_30",
	})
	if readDoc["error"] != nil {
		t.Fatalf("readmulti error: %v", readDoc["error"])
	}

	// 4. Claim gift -> grants 1x crystal_3star_bot; second claim must fail idempotently.
	beforeTok := h.GD.TokenCount(h.Store, "crystal_3star_bot")
	claimDoc := doJSONReq(t, h.HandleMessageClaim, http.MethodPost, "/messages/claim/nq_launch_2026_12_30", map[string]any{})
	if claimDoc["error"] != nil {
		t.Fatalf("claim error: %v", claimDoc["error"])
	}
	foundGachaToken := false
	if asyncList, ok := claimDoc["async"].([]any); ok {
		for _, raw := range asyncList {
			if m, ok := raw.(map[string]any); ok && m["component"] == "GachaManager" && m["message"] == "token" {
				foundGachaToken = true
			}
		}
	}
	if !foundGachaToken {
		t.Fatalf("expected GachaManager 'token' async push on crystal mail claim, got %v", claimDoc["async"])
	}
	if afterTok := h.GD.TokenCount(h.Store, "crystal_3star_bot"); afterTok != beforeTok+1 {
		t.Fatalf("expected crystal_3star_bot tokens %d -> %d, got %d", beforeTok, beforeTok+1, afterTok)
	}
	dupClaim := doJSONReq(t, h.HandleMessageClaim, http.MethodPost, "/messages/claim/nq_launch_2026_12_30", map[string]any{})
	if dupClaim["error"] == nil {
		t.Fatalf("expected duplicate claim to return error, got %v", dupClaim)
	}

	// 5. Delete after claiming succeeds and hides mail from refresh payload.
	delAfter := doJSONReq(t, h.HandleMessageDeleteMulti, http.MethodPost, "/messages/deletemulti", map[string]any{
		"mids": "nq_launch_2026_12_30",
	})
	if delAfter["error"] != nil {
		t.Fatalf("deletemulti error: %v", delAfter["error"])
	}
	ref := h.GD.MessagesPayload(h.Store, 1798618700)
	for _, m := range ref["messages"].([]map[string]any) {
		if m["mid"] == "nq_launch_2026_12_30" {
			t.Fatalf("expected deleted mail nq_launch_2026_12_30 to disappear from MessagesPayload, got %v", ref["messages"])
		}
	}

	// 6. Claim v0.9.4 update mail -> grants 1x generic_awaken_4s, 10x crystal_premium_bot, 1x spark_alpha_t1 with live async updates.
	beforeAwk := h.Store.InventoryCount("generic_awaken_4s")
	beforePrem := h.GD.TokenCount(h.Store, "crystal_premium_bot")
	beforeEvos, _ := h.GD.CurrentEvoCounts(h.Store)
	beforeT1A := beforeEvos["spark_alpha_t1"]
	patchClaim := doJSONReq(t, h.HandleMessageClaim, http.MethodPost, "/messages/claim/nq_patch_v094_2026_12_30", map[string]any{})
	if patchClaim["error"] != nil {
		t.Fatalf("v0.9.4 claim error: %v", patchClaim["error"])
	}
	if h.Store.InventoryCount("generic_awaken_4s") != beforeAwk+1 {
		t.Fatalf("expected generic_awaken_4s %d -> %d", beforeAwk, beforeAwk+1)
	}
	if h.GD.TokenCount(h.Store, "crystal_premium_bot") != beforePrem+10 {
		t.Fatalf("expected crystal_premium_bot %d -> %d", beforePrem, beforePrem+10)
	}
	afterEvos, _ := h.GD.CurrentEvoCounts(h.Store)
	if afterEvos["spark_alpha_t1"] != beforeT1A+1 {
		t.Fatalf("expected spark_alpha_t1 %d -> %d", beforeT1A, beforeT1A+1)
	}
	foundInvUpdate := false
	if asyncList, ok := patchClaim["async"].([]any); ok {
		for _, raw := range asyncList {
			if m, ok := raw.(map[string]any); ok && m["component"] == "InventoryManager" {
				if pl, ok := m["payload"].([]any); ok && len(pl) > 0 {
					foundInvUpdate = true
				}
			}
		}
	}
	if !foundInvUpdate {
		t.Fatalf("expected non-empty InventoryManager async array on awakening program mail claim, got %v", patchClaim["async"])
	}

	// 6. Museum edition must not expose progression gift mails.
	hm, _ := newMasteryTestStage(t, "museum")
	mPayload := hm.GD.MessagesPayload(hm.Store, 1798618700)
	if len(mPayload["messages"].([]map[string]any)) != 0 {
		t.Fatalf("museum edition must not expose system gift mails")
	}
}

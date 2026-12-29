package handlers

import (
	"encoding/json"
	"net/http"
	"net/http/httptest"
	"testing"
)

// Regression test: HandleBaseClaim must not set a high "version" (Unix timestamp) on the "sc"
// (Gold) resource update. Otherwise EB.Sparx.ResourcesManager.UpdateResource sets
// ResourcesType.ResVersion = ~1.79e9, causing all subsequent "sc" updates (which omit "version",
// defaulting to 0) such as /bcg/upgrade-hero and /bcg/evolve-hero to be silently dropped by the
// client UI (`if (resourcesType.ResVersion > num8) break;`).
func TestBaseClaimSCUpdateDoesNotPoisonResVersion(t *testing.T) {
	h, _ := newMasteryTestStage(t, "progression")

	req := httptest.NewRequest(http.MethodPost, "/base/claim/users/user_base_1/generator/gold", nil)
	rec := httptest.NewRecorder()
	h.HandleBaseClaim(rec, req)
	if rec.Code != http.StatusOK {
		t.Fatalf("HandleBaseClaim status=%d body=%s", rec.Code, rec.Body.String())
	}

	var env struct {
		Async []struct {
			Component string           `json:"component"`
			Message   string           `json:"message"`
			Payload   []map[string]any `json:"payload"`
		} `json:"async"`
	}
	if err := json.Unmarshal(rec.Body.Bytes(), &env); err != nil {
		t.Fatalf("unmarshal HandleBaseClaim response: %v", err)
	}

	foundSC := false
	for _, a := range env.Async {
		if a.Component != "ResourcesManager" || a.Message != "update" {
			continue
		}
		for _, item := range a.Payload {
			if item["resource"] == "sc" {
				foundSC = true
				if v, ok := item["version"]; ok {
					if vf, isNum := v.(float64); isNum && vf > 0 {
						t.Fatalf("HandleBaseClaim sc update must not set version>0 (got %v), or subsequent upgrade-hero sc deductions will be ignored by client ResourcesManager", v)
					}
				}
			}
		}
	}
	if !foundSC {
		t.Fatalf("HandleBaseClaim did not emit ResourcesManager sc update: %s", rec.Body.String())
	}
}

package router

import (
	"encoding/json"
	"io"
	"net/http"
	"net/http/httptest"
	"strings"
	"testing"

	"tftf-server/internal/config"
	"tftf-server/internal/proxy"
)

func TestHealthEndpoint(t *testing.T) {
	cfg := config.Config{HTTPPort: 18080, Edition: "progression"}
	h := New(cfg, nil, func() bool { return true })

	req := httptest.NewRequest(http.MethodGet, "/_go/health", nil)
	rec := httptest.NewRecorder()
	h.ServeHTTP(rec, req)

	if rec.Code != http.StatusOK {
		t.Fatalf("expected 200, got %d", rec.Code)
	}
	var body map[string]any
	if err := json.Unmarshal(rec.Body.Bytes(), &body); err != nil {
		t.Fatalf("invalid json: %v", err)
	}
	if body["status"] != "ok" || body["engine"] != "go" || body["edition"] != "progression" {
		t.Fatalf("unexpected health payload: %+v", body)
	}
	if body["legible_ready"] != true {
		t.Fatalf("expected legible_ready=true, got %+v", body["legible_ready"])
	}
}

func TestProxyFallbackPreservesMethodQueryHeadersAndBody(t *testing.T) {
	upstream := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		raw, _ := io.ReadAll(r.Body)
		w.Header().Set("Content-Type", "application/json")
		w.Header().Set("X-Upstream", "legible-mock")
		w.WriteHeader(http.StatusCreated)
		_ = json.NewEncoder(w).Encode(map[string]string{
			"method": r.Method,
			"path":   r.URL.Path,
			"query":  r.URL.RawQuery,
			"hdr":    r.Header.Get("X-Client-Test"),
			"body":   string(raw),
		})
	}))
	defer upstream.Close()

	p, err := proxy.New(upstream.URL)
	if err != nil {
		t.Fatalf("proxy.New failed: %v", err)
	}
	cfg := config.Config{HTTPPort: 18080, Edition: "museum"}
	h := New(cfg, p, func() bool { return true })

	req := httptest.NewRequest(http.MethodPost, "/custom/unmapped-endpoint?foo=bar&n=1", strings.NewReader(`{"uid":42}`))
	req.Header.Set("X-Client-Test", "tftf-310")
	rec := httptest.NewRecorder()
	h.ServeHTTP(rec, req)

	if rec.Code != http.StatusCreated {
		t.Fatalf("expected 201, got %d", rec.Code)
	}
	if rec.Header().Get("X-Upstream") != "legible-mock" {
		t.Fatalf("missing upstream header: %q", rec.Header().Get("X-Upstream"))
	}
	var got map[string]string
	if err := json.Unmarshal(rec.Body.Bytes(), &got); err != nil {
		t.Fatalf("unmarshal response: %v", err)
	}
	if got["method"] != "POST" || got["path"] != "/custom/unmapped-endpoint" || got["query"] != "foo=bar&n=1" || got["hdr"] != "tftf-310" || got["body"] != `{"uid":42}` {
		t.Fatalf("proxy did not preserve request: %+v", got)
	}
}

package handlers

import (
	"encoding/json"
	"log"
	"net/http"
	"os"
	"path/filepath"
	"strconv"
	"strings"
	"time"
)

type prefixRule struct {
	Prefix   string
	Filename string
}

func (h *Stage1) respDir() string {
	return filepath.Join(h.Cfg.WorkDir, "Server", "responses")
}

func clientProfile(r *http.Request) string {
	if ov := os.Getenv("TFTF_CLIENT_PROFILE"); ov != "" {
		return ov
	}
	q := r.URL.RawQuery
	if strings.Contains(q, "cl=812553") {
		return "mono202"
	}
	if strings.Contains(q, "cl=822754") {
		return "mono310"
	}
	return ""
}

func respFilenameFor(method, urlPath string) string {
	trimmed := strings.Trim(urlPath, "/")
	if trimmed == "" {
		return method + "__root.json"
	}
	slug := strings.ReplaceAll(trimmed, "/", "_")
	if strings.HasSuffix(slug, ".json") {
		return method + "__" + slug
	}
	return method + "__" + slug + ".json"
}

func (h *Stage1) resolveCannedBytes(r *http.Request) ([]byte, string) {
	rDir := h.respDir()
	profile := clientProfile(r)
	baseName := respFilenameFor(r.Method, r.URL.Path)

	// Try profile-specific variant first (e.g. .mono310.json)
	if profile != "" && strings.HasSuffix(baseName, ".json") {
		variant := strings.TrimSuffix(baseName, ".json") + "." + profile + ".json"
		if raw, err := os.ReadFile(filepath.Join(rDir, variant)); err == nil {
			return raw, "canned " + variant
		}
	}
	if raw, err := os.ReadFile(filepath.Join(rDir, baseName)); err == nil {
		return raw, "canned " + baseName
	}

	// Prefix rules fallback (_prefix_rules.json)
	if rulesRaw, err := os.ReadFile(filepath.Join(rDir, "_prefix_rules.json")); err == nil {
		var rules [][]string
		if json.Unmarshal(rulesRaw, &rules) == nil {
			for _, pair := range rules {
				if len(pair) >= 2 && strings.HasPrefix(r.URL.Path, pair[0]) {
					if raw, err := os.ReadFile(filepath.Join(rDir, pair[1])); err == nil {
						return raw, "rule " + pair[0] + " -> " + pair[1]
					}
				}
			}
		}
	}

	return []byte(`{"error":null,"result":{}}`), "default"
}

// HandleCannedFallback replaces Legible's resolve_response for any static or unrecognized route.
func (h *Stage1) HandleCannedFallback(w http.ResponseWriter, r *http.Request) {
	if r.Method == http.MethodHead {
		w.Header().Set("Content-Length", "0")
		w.WriteHeader(http.StatusOK)
		return
	}
	start := time.Now()
	raw, src := h.resolveCannedBytes(r)
	w.Header().Set("Content-Type", "application/json")
	w.Header().Set("Content-Length", strconv.Itoa(len(raw)))
	w.WriteHeader(http.StatusOK)
	_, _ = w.Write(raw)
	log.Printf("[TFTF-GO][canned] %s %s -> 200 (%s, %dB, %dms)", r.Method, r.URL.Path, src, len(raw), time.Since(start).Milliseconds())
}

package handlers

import (
	"net/http"
	"strings"
	"time"
)

func parseMailIDs(r *http.Request) []string {
	body := readJSONBody(r)
	raw := ""
	if v, ok := body["mids"].(string); ok {
		raw = v
	}
	if raw == "" {
		raw = r.FormValue("mids")
	}
	if raw == "" {
		raw = r.URL.Query().Get("mids")
	}
	if raw == "" {
		return nil
	}
	parts := strings.Split(raw, ",")
	out := make([]string, 0, len(parts))
	for _, p := range parts {
		p = strings.TrimSpace(p)
		if p != "" {
			out = append(out, p)
		}
	}
	return out
}

func toAnySlice(items []map[string]any) []any {
	out := make([]any, len(items))
	for i, it := range items {
		out[i] = it
	}
	return out
}

// HandleMessageRefresh serves /autorefresh/message/refresh.
func (h *Stage1) HandleMessageRefresh(w http.ResponseWriter, r *http.Request) {
	start := time.Now()
	now := start.Unix()
	msg := h.GD.MessagesPayload(h.Store, now)
	h.writeEnvelope(w, r, start, map[string]any{
		"check":    "msg-" + strings.TrimSpace(time.Unix(now, 0).Format("20060102")),
		"refresh":  now + 3600,
		"cache":    false,
		"messages": msg["messages"],
		"cdn":      msg["cdn"],
		"mrpr":     msg["mrpr"],
		"mdpr":     msg["mdpr"],
	})
}

// HandleMessageReadMulti serves POST /messages/readmulti.
func (h *Stage1) HandleMessageReadMulti(w http.ResponseWriter, r *http.Request) {
	start := time.Now()
	mids := parseMailIDs(r)
	reads := h.GD.MarkMessagesRead(h.Store, mids, start.Unix())
	async := []any{}
	if len(reads) > 0 {
		async = append(async, map[string]any{
			"component": "MessageManager",
			"channel":   "",
			"message":   "update",
			"payload":   map[string]any{"reads": reads},
		})
	}
	h.writeEnvelopeAsync(w, r, start, map[string]any{"reads": reads}, async)
}

// HandleMessageDeleteMulti serves POST /messages/deletemulti.
func (h *Stage1) HandleMessageDeleteMulti(w http.ResponseWriter, r *http.Request) {
	start := time.Now()
	mids := parseMailIDs(r)
	deleted, cants := h.GD.DeleteMessages(h.Store, mids)
	async := []any{}
	if len(deleted) > 0 {
		async = append(async, map[string]any{
			"component": "MessageManager",
			"channel":   "",
			"message":   "update",
			"payload":   map[string]any{"deletes": deleted},
		})
	}
	h.writeEnvelopeAsync(w, r, start, map[string]any{"cants": cants}, async)
}

// HandleMessageClaim serves POST /messages/claim/{mid}.
func (h *Stage1) HandleMessageClaim(w http.ResponseWriter, r *http.Request) {
	start := time.Now()
	mid := strings.TrimPrefix(r.URL.Path, "/messages/claim/")
	mid = strings.Trim(mid, "/")
	async, errCode := h.GD.ClaimMessageGift(h.Store, mid, start.Unix())
	if errCode != "" {
		h.writeErrorEnvelope(w, r, start, errCode)
		return
	}
	h.writeEnvelopeAsync(w, r, start, map[string]any{"mid": mid, "c": true}, toAnySlice(async))
}

package gamedata

import (
	"path/filepath"
	"strings"

	"tftf-server/internal/store"
)

// SystemMailItem represents a single redeemer attachment inside a system mail gift.
type SystemMailItem struct {
	T string `json:"t"`
	N string `json:"n"`
	Q int    `json:"q"`
}

// SystemMailGift describes an optional claimable gift attached to a system mail.
type SystemMailGift struct {
	Box   string           `json:"box"`
	Items []SystemMailItem `json:"items"`
}

// SystemMail defines a static announcement/patch-note mail loaded from Server/data/system_mails.json.
type SystemMail struct {
	MID          string            `json:"mid"`
	MType        string            `json:"mtype"`
	Title        map[string]string `json:"title"`
	Subject      map[string]string `json:"subject"`
	ShortSubject map[string]string `json:"short_subject"`
	Body         any               `json:"body"`
	ImageURL     string            `json:"imageUrl,omitempty"`
	Timestamp    int64             `json:"timestamp"`
	Expiry       int64             `json:"expiry"`
	ForceShow    bool              `json:"forceShow"`
	Gift         *SystemMailGift   `json:"gift,omitempty"`
}

type systemMailsFile struct {
	Mails []SystemMail `json:"mails"`
}

func (e *Engine) loadSystemMails(dataDir string) {
	var file systemMailsFile
	if err := readJSONFile(filepath.Join(dataDir, "system_mails.json"), &file); err != nil {
		e.SystemMails = nil
		return
	}
	out := make([]SystemMail, 0, len(file.Mails))
	for _, m := range file.Mails {
		if strings.TrimSpace(m.MID) == "" {
			continue
		}
		// Client MessageConfig maps "mass_basic" -> BasicMessage.
		if strings.TrimSpace(m.MType) == "" {
			m.MType = "mass_basic"
		}
		if m.Expiry == 0 {
			m.Expiry = -1
		}
		out = append(out, m)
	}
	e.SystemMails = out
}

func (e *Engine) findSystemMail(mid string) (SystemMail, bool) {
	for _, m := range e.SystemMails {
		if m.MID == mid {
			return m, true
		}
	}
	return SystemMail{}, false
}

func copyLocMap(m map[string]string) map[string]any {
	out := make(map[string]any, len(m)+1)
	for k, v := range m {
		out[k] = v
	}
	if zh, ok := m["zh-CN"]; ok && zh != "" {
		if _, has := out["zh-Hans"]; !has {
			out["zh-Hans"] = zh
		}
	}
	return out
}

func copyLocAny(v any) any {
	switch tv := v.(type) {
	case map[string]any:
		out := make(map[string]any, len(tv)+1)
		for k, val := range tv {
			out[k] = val
		}
		if zh, ok := tv["zh-CN"].(string); ok && zh != "" {
			if _, has := out["zh-Hans"]; !has {
				out["zh-Hans"] = zh
			}
		}
		return out
	case map[string]string:
		return copyLocMap(tv)
	default:
		return v
	}
}

// MessagesPayload builds the "message" section expected by EB.Sparx.MessageManager.
func (e *Engine) MessagesPayload(st *store.Store, nowS int64) map[string]any {
	states := st.LoadMailStates()
	list := make([]map[string]any, 0, len(e.SystemMails))
	if !e.IsMuseum {
		for idx, m := range e.SystemMails {
			ms := states[m.MID]
			if ms.Deleted {
				continue
			}
			if m.Expiry > 0 && nowS >= m.Expiry {
				continue
			}
			ts := m.Timestamp
			if ts <= 0 {
				ts = nowS
			}
			entry := map[string]any{
				"mid":           m.MID,
				"mtype":         m.MType,
				"sk":            idx,
				"title":         copyLocMap(m.Title),
				"subject":       copyLocMap(m.Subject),
				"short_subject": copyLocMap(m.ShortSubject),
				"body":          copyLocAny(m.Body),
				"_ts":           ts,
				"e":             m.Expiry,
				"r":             ms.ReadTime,
				"fs":            m.ForceShow,
			}
			if m.ImageURL != "" {
				entry["imageUrl"] = m.ImageURL
			}
			if m.Gift != nil && len(m.Gift.Items) > 0 {
				box := m.Gift.Box
				if box == "" {
					box = "default"
				}
				items := make([]map[string]any, 0, len(m.Gift.Items))
				for _, it := range m.Gift.Items {
					if it.N == "" || it.Q <= 0 {
						continue
					}
					items = append(items, map[string]any{"t": it.T, "n": it.N, "q": it.Q})
				}
				if len(items) > 0 {
					entry["g"] = map[string]any{
						"b":     box,
						"curl":  "/messages/claim/" + m.MID,
						"c":     ms.Claimed,
						"items": items,
					}
				}
			}
			list = append(list, entry)
		}
	}
	return map[string]any{
		"cdn":      "",
		"mrpr":     8,
		"mdpr":     8,
		"messages": list,
	}
}

// MarkMessagesRead marks the given message IDs as read and returns the updates for both result and async.
func (e *Engine) MarkMessagesRead(st *store.Store, mids []string, nowS int64) []map[string]any {
	states := st.LoadMailStates()
	reads := make([]map[string]any, 0, len(mids))
	changed := false
	for _, mid := range mids {
		mid = strings.TrimSpace(mid)
		if mid == "" {
			continue
		}
		if _, ok := e.findSystemMail(mid); !ok {
			continue
		}
		ms := states[mid]
		if ms.ReadTime <= 0 {
			ms.ReadTime = nowS
			states[mid] = ms
			changed = true
		}
		reads = append(reads, map[string]any{
			"mid": mid,
			"r":   ms.ReadTime,
		})
	}
	if changed {
		_ = st.SaveMailStates(states)
	}
	return reads
}

// DeleteMessages deletes the given message IDs and returns (deletedIDs, cants).
// Unclaimed gift mails are kept safe in cants to match original client behavior.
func (e *Engine) DeleteMessages(st *store.Store, mids []string) ([]string, []map[string]any) {
	states := st.LoadMailStates()
	deleted := make([]string, 0, len(mids))
	cants := make([]map[string]any, 0)
	changed := false
	for _, mid := range mids {
		mid = strings.TrimSpace(mid)
		if mid == "" {
			continue
		}
		m, ok := e.findSystemMail(mid)
		if !ok {
			continue
		}
		ms := states[mid]
		if m.Gift != nil && len(m.Gift.Items) > 0 && !ms.Claimed {
			cants = append(cants, map[string]any{"mid": mid, "err": "unclaimed_gift"})
			continue
		}
		if !ms.Deleted {
			ms.Deleted = true
			states[mid] = ms
			changed = true
		}
		deleted = append(deleted, mid)
	}
	if changed {
		_ = st.SaveMailStates(states)
	}
	return deleted, cants
}

// ClaimMessageGift idempotently grants all attachments on a system mail.
// Returns (asyncEvents, errCode).
func (e *Engine) ClaimMessageGift(st *store.Store, mid string, nowS int64) ([]map[string]any, string) {
	if e.IsMuseum {
		return nil, "ID_ERROR_NOT_AVAILABLE"
	}
	m, ok := e.findSystemMail(mid)
	if !ok || m.Gift == nil || len(m.Gift.Items) == 0 {
		return nil, "ID_ERROR_MESSAGE_NOT_FOUND"
	}
	if m.Expiry > 0 && nowS >= m.Expiry {
		return nil, "ID_ERROR_MESSAGE_EXPIRED"
	}
	states := st.LoadMailStates()
	ms := states[mid]
	if ms.Claimed {
		return nil, "ID_ERROR_ALREADY_CLAIMED"
	}

	resPayload := make([]map[string]any, 0, 4)
	ebpChanges := map[string]int{}
	gachaChanges := make([]map[string]any, 0, 4)
	fragChanges := make([]map[string]any, 0, 4)
	invChanges := make([]map[string]any, 0, 4)

	for _, it := range m.Gift.Items {
		if it.N == "" || it.Q <= 0 {
			continue
		}
		switch it.T {
		case "res":
			switch it.N {
			case "sc":
				bal := st.AddPlayerGold(e.IsMuseum, it.Q)
				resPayload = append(resPayload, map[string]any{"resource": "sc", "balance": bal, "max": 999999999})
			case "hc":
				bal := st.AddPlayerHC(e.IsMuseum, it.Q)
				resPayload = append(resPayload, map[string]any{"resource": "hc", "balance": bal, "max": 999999999})
			case "generic_bot_chip", "pvp-cur":
				bal := st.AddPvPCur(e.IsMuseum, it.Q)
				resPayload = append(resPayload,
					map[string]any{"resource": "generic_bot_chip", "balance": bal, "max": 999999999},
					map[string]any{"resource": "pvp-cur", "balance": bal, "max": 999999999},
				)
			}
		case "hevl", "ebp":
			if e.EvoKnown(it.N) {
				ebpChanges[it.N] += it.Q
			}
		case "gs":
			nextTok := e.TokenCount(st, it.N) + it.Q
			e.SetTokenCount(st, it.N, nextTok)
			gachaChanges = append(gachaChanges, map[string]any{"token": it.N, "count": nextTok})
		case "gf":
			nextFrag := e.AddFragmentCount(st, it.N, it.Q)
			fragChanges = append(fragChanges, map[string]any{"token": it.N, "count": nextFrag})
		case "inv":
			_ = st.UpdateInventoryCount(it.N, it.Q)
			invChanges = append(invChanges, map[string]any{"item": it.N, "quantity": st.InventoryCount(it.N)})
		}
	}

	if len(ebpChanges) > 0 {
		counts, wins := e.CurrentEvoCounts(st)
		for k, q := range ebpChanges {
			counts[k] += q
		}
		_ = st.SaveEvoCounts(e.EvoItemIDs, counts, wins)
	}

	ms.Claimed = true
	if ms.ReadTime <= 0 {
		ms.ReadTime = nowS
	}
	states[mid] = ms
	_ = st.SaveMailStates(states)

	async := []map[string]any{
		{
			"component": "MessageManager",
			"channel":   "",
			"message":   "update",
			"payload": map[string]any{
				"reads":  []map[string]any{{"mid": mid, "r": ms.ReadTime}},
				"claims": []map[string]any{{"mid": mid, "c": true}},
			},
		},
	}
	if len(resPayload) > 0 {
		async = append(async, map[string]any{
			"component": "ResourcesManager",
			"channel":   "",
			"message":   "update",
			"payload":   resPayload,
		})
	}
	if len(ebpChanges) > 0 {
		async = append(async, map[string]any{
			"component": "BCGManager",
			"channel":   "",
			"message":   "redeem-ebp",
			"payload":   e.EvoInventoryJSON(st),
		})
	}
	if len(gachaChanges) > 0 {
		async = append(async, gachaAsync("token", gachaChanges))
	}
	if len(fragChanges) > 0 {
		async = append(async, gachaAsync("fragment", fragChanges))
	}
	if len(invChanges) > 0 {
		async = append(async, map[string]any{
			"component": "InventoryManager",
			"channel":   "",
			"message":   "update",
			"payload":   invChanges,
		})
	}
	return async, ""
}

package store

import (
	"os"
	"strconv"
	"strings"
)

// MailEntryState persists per-message user state in .fakeserver-mail.
type MailEntryState struct {
	ReadTime int64
	Claimed  bool
	Deleted  bool
}

// LoadMailStates reads per-mail read/claim/delete state from .fakeserver-mail.
// Format: mid|readTime|claimed(0/1)|deleted(0/1)
func (s *Store) LoadMailStates() map[string]MailEntryState {
	out := make(map[string]MailEntryState)
	raw, err := os.ReadFile(s.path(".fakeserver-mail"))
	if err != nil {
		return out
	}
	for _, line := range strings.Split(strings.ReplaceAll(string(raw), "\r", ""), "\n") {
		line = strings.TrimSpace(line)
		if line == "" {
			continue
		}
		parts := strings.Split(line, "|")
		if len(parts) < 4 {
			continue
		}
		mid := strings.TrimSpace(parts[0])
		if mid == "" {
			continue
		}
		rt, _ := strconv.ParseInt(parts[1], 10, 64)
		out[mid] = MailEntryState{
			ReadTime: rt,
			Claimed:  parts[2] == "1",
			Deleted:  parts[3] == "1",
		}
	}
	return out
}

// SaveMailStates persists per-mail state atomically to .fakeserver-mail.
func (s *Store) SaveMailStates(states map[string]MailEntryState) error {
	lines := make([]string, 0, len(states))
	for mid, st := range states {
		if mid == "" {
			continue
		}
		c := "0"
		if st.Claimed {
			c = "1"
		}
		d := "0"
		if st.Deleted {
			d = "1"
		}
		lines = append(lines, mid+"|"+strconv.FormatInt(st.ReadTime, 10)+"|"+c+"|"+d)
	}
	if err := os.MkdirAll(s.Dir, 0o755); err != nil {
		return err
	}
	return os.WriteFile(s.path(".fakeserver-mail"), []byte(strings.Join(lines, "\n")+"\n"), 0o644)
}

package store

import (
	"encoding/json"
	"os"
	"path/filepath"
)

func (s *Store) raidStatePath() string {
	return s.path(".fakeserver-raid.json")
}

func (s *Store) raidSubPath(name string) string {
	return s.path(".fakeserver-raid-" + name + ".json")
}

func readJSONObjectWithBak(p string) (map[string]any, bool) {
	for _, cand := range []string{p, p + ".bak"} {
		raw, err := os.ReadFile(cand)
		if err != nil || len(raw) == 0 {
			continue
		}
		var obj map[string]any
		if json.Unmarshal(raw, &obj) == nil && obj != nil {
			return obj, true
		}
	}
	return nil, false
}

func writeJSONObjectWithBak(p string, obj map[string]any) error {
	if err := os.MkdirAll(filepath.Dir(p), 0o755); err != nil {
		return err
	}
	if prev, err := os.ReadFile(p); err == nil && len(prev) > 0 {
		var tmp any
		if json.Unmarshal(prev, &tmp) == nil {
			_ = os.WriteFile(p+".bak", prev, 0o644)
		}
	}
	raw, err := json.Marshal(obj)
	if err != nil {
		return err
	}
	return os.WriteFile(p, raw, 0o644)
}

// EmptyRaidState returns the default empty raid state matching raid.lbl empty_state().
func EmptyRaidState() map[string]any {
	return map[string]any{
		"seq":     0,
		"active":  nil,
		"results": []any{},
	}
}

// LoadRaidState reads .fakeserver-raid.json (falling back to .bak or empty state).
func (s *Store) LoadRaidState() map[string]any {
	if obj, ok := readJSONObjectWithBak(s.raidStatePath()); ok {
		return obj
	}
	return EmptyRaidState()
}

// SaveRaidState persists .fakeserver-raid.json with a .bak copy of the previous valid file.
func (s *Store) SaveRaidState(state map[string]any) error {
	return writeJSONObjectWithBak(s.raidStatePath(), state)
}

// ReadRaidSub reads .fakeserver-raid-<name>.json (falling back to .bak or empty object).
func (s *Store) ReadRaidSub(name string) map[string]any {
	if obj, ok := readJSONObjectWithBak(s.raidSubPath(name)); ok {
		return obj
	}
	return map[string]any{}
}

// WriteRaidSub persists .fakeserver-raid-<name>.json with a .bak backup.
func (s *Store) WriteRaidSub(name string, obj map[string]any) error {
	return writeJSONObjectWithBak(s.raidSubPath(name), obj)
}

// ResetRaidState clears .fakeserver-raid.json and .fakeserver-raid-resolved.json.
func (s *Store) ResetRaidState() error {
	if err := s.SaveRaidState(EmptyRaidState()); err != nil {
		return err
	}
	return s.WriteRaidSub("resolved", map[string]any{})
}

package store

import (
	"encoding/json"
	"os"
	"strconv"
	"strings"
)

// MasteriesState persists per-profile Mastery unlocks and active ranks.
type MasteriesState struct {
	// Unlocked maps nodeId -> levelStr ("1".."5") -> true.
	Unlocked map[string]map[string]bool `json:"unlocked"`
	// Active maps treeId -> nodeId -> levelStr ("1".."5") -> true.
	Active map[string]map[string]map[string]bool `json:"active"`
}

func newMasteriesState() MasteriesState {
	return MasteriesState{
		Unlocked: map[string]map[string]bool{},
		Active:   map[string]map[string]map[string]bool{},
	}
}

func (s *Store) LoadMasteries() MasteriesState {
	st := newMasteriesState()
	raw, err := os.ReadFile(s.path(".fakeserver-masteries.json"))
	if err != nil {
		return st
	}
	_ = json.Unmarshal(raw, &st)
	if st.Unlocked == nil {
		st.Unlocked = map[string]map[string]bool{}
	}
	if st.Active == nil {
		st.Active = map[string]map[string]map[string]bool{}
	}
	return st
}

func (s *Store) SaveMasteries(st MasteriesState) error {
	if err := os.MkdirAll(s.Dir, 0o755); err != nil {
		return err
	}
	raw, err := json.MarshalIndent(st, "", "  ")
	if err != nil {
		return err
	}
	return os.WriteFile(s.path(".fakeserver-masteries.json"), raw, 0o644)
}

// ActiveBoost represents a timed player boost (e.g., XP boost).
type ActiveBoost struct {
	ID     string  `json:"id"`
	Group  string  `json:"group"`
	Mult   float64 `json:"mult"`
	Expiry int64   `json:"expiry"`
}

type boostsFile struct {
	Boosts []ActiveBoost `json:"boosts"`
}

func (s *Store) LoadActiveBoosts(nowUnix int64) []ActiveBoost {
	raw, err := os.ReadFile(s.path(".fakeserver-boosts.json"))
	if err != nil {
		return nil
	}
	var bf boostsFile
	if json.Unmarshal(raw, &bf) != nil {
		return nil
	}
	out := make([]ActiveBoost, 0, len(bf.Boosts))
	for _, b := range bf.Boosts {
		if b.Expiry > nowUnix && b.ID != "" {
			out = append(out, b)
		}
	}
	return out
}

func (s *Store) SetActiveBoost(boost ActiveBoost, nowUnix int64) ([]ActiveBoost, error) {
	existing := s.LoadActiveBoosts(nowUnix)
	out := make([]ActiveBoost, 0, len(existing)+1)
	for _, b := range existing {
		if b.Group != "" && b.Group == boost.Group {
			continue // replace conflicting boost in the same group
		}
		if b.ID == boost.ID {
			continue
		}
		out = append(out, b)
	}
	out = append(out, boost)
	if err := os.MkdirAll(s.Dir, 0o755); err != nil {
		return out, err
	}
	raw, err := json.MarshalIndent(boostsFile{Boosts: out}, "", "  ")
	if err != nil {
		return out, err
	}
	return out, os.WriteFile(s.path(".fakeserver-boosts.json"), raw, 0o644)
}

// --- Energon / Hard Currency (.fakeserver-hc) ---

func (s *Store) PlayerHC(isMuseum bool) int {
	if isMuseum {
		return 9999999
	}
	raw, err := os.ReadFile(s.path(".fakeserver-hc"))
	if err != nil {
		return 1500
	}
	t := strings.TrimSpace(string(raw))
	if t == "" {
		return 1500
	}
	v, err := strconv.Atoi(t)
	if err != nil || v < 0 {
		return 0
	}
	return v
}

func (s *Store) AddPlayerHC(isMuseum bool, delta int) int {
	if isMuseum {
		return 9999999
	}
	next := s.PlayerHC(false) + delta
	if next < 0 {
		next = 0
	}
	_ = os.MkdirAll(s.Dir, 0o755)
	_ = os.WriteFile(s.path(".fakeserver-hc"), []byte(strconv.Itoa(next)+"\n"), 0o644)
	return next
}

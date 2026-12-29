package store

import (
	"encoding/json"
	"os"
	"strings"
)

// DailyState tracks Progression Edition daily mission generation and per-day reward claims.
// Automatically resets when DateKey (local YYYY-MM-DD) rolls over to a new day.
type DailyState struct {
	DateKey   string              `json:"dateKey"`
	Seed      int64               `json:"seed"`
	AvgTop5PI int                 `json:"avgTop5PI"`
	Completed map[string]bool     `json:"completed"`
	Mastered  map[string]bool     `json:"mastered"`
	Explored  map[string][]string `json:"explored"`
}

func newEmptyDailyState(dateKey string) DailyState {
	return DailyState{
		DateKey:   dateKey,
		Completed: map[string]bool{},
		Mastered:  map[string]bool{},
		Explored:  map[string][]string{},
	}
}

// LoadDailyState reads .fakeserver-daily.json. If missing, corrupt, or from a previous day,
// returns a fresh DailyState for dateKey with reset=true.
func (s *Store) LoadDailyState(dateKey string) (DailyState, bool) {
	raw, err := os.ReadFile(s.path(".fakeserver-daily.json"))
	if err != nil {
		return newEmptyDailyState(dateKey), true
	}
	var ds DailyState
	if err := json.Unmarshal(raw, &ds); err != nil || ds.DateKey != dateKey {
		return newEmptyDailyState(dateKey), true
	}
	if ds.Completed == nil {
		ds.Completed = map[string]bool{}
	}
	if ds.Mastered == nil {
		ds.Mastered = map[string]bool{}
	}
	if ds.Explored == nil {
		ds.Explored = map[string][]string{}
	}
	return ds, false
}

// SaveDailyState persists .fakeserver-daily.json cleanly.
func (s *Store) SaveDailyState(ds DailyState) error {
	if err := os.MkdirAll(s.Dir, 0o755); err != nil {
		return err
	}
	raw, err := json.MarshalIndent(ds, "", "  ")
	if err != nil {
		return err
	}
	return os.WriteFile(s.path(".fakeserver-daily.json"), raw, 0o644)
}

// ClearDailyQuestPositions removes any stale in-progress daily_* quest positions from .fakeserver-state
// (e.g. after midnight reset).
func (s *Store) ClearDailyQuestPositions() {
	st := s.LoadState()
	changed := false
	filtered := make([]Position, 0, len(st.Positions))
	for _, p := range st.Positions {
		if strings.HasPrefix(p.QID, "daily_") {
			changed = true
			continue
		}
		filtered = append(filtered, p)
	}
	if strings.HasPrefix(st.ActiveQID, "daily_") {
		st.ActiveQID = ""
		changed = true
	}
	if changed {
		st.Positions = filtered
		_ = s.SaveState(st)
	}
}

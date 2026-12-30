package store

import (
	"encoding/json"
	"os"
)

// EnergyState persists the player's sweep energy pool (energy_pve).
type EnergyState struct {
	Balance   int   `json:"balance"`
	Max       int   `json:"max"`
	UpdatedAt int64 `json:"updatedAt"`
}

func (s *Store) LoadEnergyState(defaultMax int) EnergyState {
	if defaultMax <= 0 {
		defaultMax = 70
	}
	raw, err := os.ReadFile(s.path(".fakeserver-energy.json"))
	if err != nil {
		return EnergyState{Balance: defaultMax, Max: defaultMax, UpdatedAt: 0}
	}
	var st EnergyState
	if err := json.Unmarshal(raw, &st); err != nil {
		return EnergyState{Balance: defaultMax, Max: defaultMax, UpdatedAt: 0}
	}
	if st.Max <= 0 {
		st.Max = defaultMax
	}
	if st.Balance < 0 {
		st.Balance = 0
	}
	if st.Balance > st.Max {
		st.Balance = st.Max
	}
	return st
}

func (s *Store) SaveEnergyState(st EnergyState) error {
	if st.Max <= 0 {
		st.Max = 70
	}
	if st.Balance < 0 {
		st.Balance = 0
	}
	if st.Balance > st.Max {
		st.Balance = st.Max
	}
	if err := os.MkdirAll(s.Dir, 0o755); err != nil {
		return err
	}
	b, err := json.MarshalIndent(st, "", "  ")
	if err != nil {
		return err
	}
	return os.WriteFile(s.path(".fakeserver-energy.json"), b, 0o644)
}

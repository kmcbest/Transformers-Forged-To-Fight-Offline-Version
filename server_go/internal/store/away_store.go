package store

import (
	"encoding/json"
	"os"
)

// AwayRedeemer is a serializable reward/requirement entry matching the TFTF wire format.
type AwayRedeemer struct {
	T string `json:"t"`
	N string `json:"n,omitempty"`
	Q int    `json:"q"`
}

// AwayMissionRecord persists a single generated Away Mission and its runtime state.
type AwayMissionRecord struct {
	ID             string         `json:"id"`
	Name           string         `json:"n"`
	Rarity         string         `json:"rar"`
	DurationSec    int            `json:"t"`
	CompletionTime int64          `json:"ts"`
	Status         string         `json:"status"` // INACTIVE, ACTIVE, SUCCESS, FAILED
	BotsRequired   int            `json:"bots_required"`
	MinPI          int            `json:"min_pi"`
	MaxPI          int            `json:"max_pi"`
	SynergyClasses []string       `json:"syn"`
	BaseRewards    []AwayRedeemer `json:"br"`
	SuccessRewards []AwayRedeemer `json:"sr"`
	AwardedRewards []AwayRedeemer `json:"rewards,omitempty"`
	HeroIDs        []string       `json:"hero_ids,omitempty"`
	SuccessPct     float64        `json:"success_pct,omitempty"`
	BuildingXP     int            `json:"building_xp,omitempty"`
}

// AwayState is the persisted Away Mission pool & active deployment state.
type AwayState struct {
	SetID      string              `json:"set_id"`
	Expiry     int64               `json:"expiry"`
	TTL        int64               `json:"ttl"`
	Seq        int                 `json:"seq"`
	BuildingXP int                 `json:"building_xp"`
	Missions   []AwayMissionRecord `json:"missions"`
}

// LoadAwayState loads .fakeserver-away.json from the profile directory.
func (s *Store) LoadAwayState() AwayState {
	raw, err := os.ReadFile(s.path(".fakeserver-away.json"))
	if err != nil {
		return AwayState{}
	}
	var st AwayState
	if json.Unmarshal(raw, &st) != nil {
		return AwayState{}
	}
	return st
}

// SaveAwayState persists .fakeserver-away.json to the profile directory.
func (s *Store) SaveAwayState(st AwayState) error {
	_ = os.MkdirAll(s.Dir, 0o755)
	b, err := json.MarshalIndent(st, "", "  ")
	if err != nil {
		return err
	}
	return os.WriteFile(s.path(".fakeserver-away.json"), b, 0o644)
}

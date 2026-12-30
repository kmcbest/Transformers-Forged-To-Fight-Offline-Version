package gamedata

import (
	"tftf-server/internal/store"
)

const (
	DefaultMaxPvEEnergy  = 70
	PvEEnergyIntervalSec = 360 // 6 minutes per 1 energy point (matches original TFTF)
)

// EnergyStatus represents the computed live state of energy_pve (used for Sweep).
type EnergyStatus struct {
	Balance            int
	Max                int
	GrowthInterval     int
	NextGrowthAmount   int
	NextGrowthTime     int64
	NextFullGrowthTime int64
	Now                int64
}

// ComputePvEEnergy returns the live recovered sweep energy state without mutating disk unless needed.
func (e *Engine) ComputePvEEnergy(st *store.Store, now int64) EnergyStatus {
	cur := st.LoadEnergyState(DefaultMaxPvEEnergy)
	maxE := cur.Max
	if maxE <= 0 {
		maxE = DefaultMaxPvEEnergy
	}
	bal := cur.Balance
	updatedAt := cur.UpdatedAt
	if updatedAt <= 0 {
		updatedAt = now
		bal = maxE
	}
	if bal < maxE && now > updatedAt {
		elapsed := now - updatedAt
		gained := int(elapsed / PvEEnergyIntervalSec)
		if gained > 0 {
			bal += gained
			updatedAt += int64(gained) * PvEEnergyIntervalSec
			if bal >= maxE {
				bal = maxE
				updatedAt = now
			}
			_ = st.SaveEnergyState(store.EnergyState{
				Balance:   bal,
				Max:       maxE,
				UpdatedAt: updatedAt,
			})
		}
	}
	if bal > maxE {
		bal = maxE
	}
	if bal < 0 {
		bal = 0
	}
	var nextGrowthTime, nextFullTime int64
	if bal < maxE {
		rem := int64(PvEEnergyIntervalSec) - (now - updatedAt)
		if rem < 1 {
			rem = 1
		}
		nextGrowthTime = now + rem
		missing := maxE - bal
		nextFullTime = nextGrowthTime + int64(missing-1)*PvEEnergyIntervalSec
	} else {
		nextGrowthTime = now
		nextFullTime = now
	}
	return EnergyStatus{
		Balance:            bal,
		Max:                maxE,
		GrowthInterval:     PvEEnergyIntervalSec,
		NextGrowthAmount:   1,
		NextGrowthTime:     nextGrowthTime,
		NextFullGrowthTime: nextFullTime,
		Now:                now,
	}
}

// ConsumePvEEnergy deducts amount from energy_pve if sufficient, starting the regen clock when dropping below max.
func (e *Engine) ConsumePvEEnergy(st *store.Store, amount int, now int64) (EnergyStatus, bool) {
	status := e.ComputePvEEnergy(st, now)
	if amount <= 0 {
		return status, true
	}
	if status.Balance < amount {
		return status, false
	}
	wasFull := status.Balance >= status.Max
	cur := st.LoadEnergyState(DefaultMaxPvEEnergy)
	updatedAt := cur.UpdatedAt
	if wasFull || updatedAt <= 0 {
		updatedAt = now
	}
	nextBal := status.Balance - amount
	_ = st.SaveEnergyState(store.EnergyState{
		Balance:   nextBal,
		Max:       status.Max,
		UpdatedAt: updatedAt,
	})
	return e.ComputePvEEnergy(st, now), true
}

// RefillPvEEnergy restores energy_pve to full (e.g. battery consumable).
func (e *Engine) RefillPvEEnergy(st *store.Store, now int64) EnergyStatus {
	cur := st.LoadEnergyState(DefaultMaxPvEEnergy)
	_ = st.SaveEnergyState(store.EnergyState{
		Balance:   cur.Max,
		Max:       cur.Max,
		UpdatedAt: now,
	})
	return e.ComputePvEEnergy(st, now)
}

// PvEEnergyAccountObj builds the /account/data resource object for energy_pve.
func PvEEnergyAccountObj(es EnergyStatus) map[string]any {
	return map[string]any{
		"v":                  es.Balance,
		"max":                es.Max,
		"growthInterval":     es.GrowthInterval,
		"nextGrowthAmount":   es.NextGrowthAmount,
		"nextGrowthTime":     es.NextGrowthTime,
		"nextFullGrowthTime": es.NextFullGrowthTime,
	}
}

// PvEEnergyResourceUpdate builds the async ResourcesManager update object for pve-energy.
func PvEEnergyResourceUpdate(es EnergyStatus) map[string]any {
	return map[string]any{
		"resource":           "pve-energy",
		"balance":            es.Balance,
		"max":                es.Max,
		"ts":                 es.Now,
		"nextGrowthAmount":   es.NextGrowthAmount,
		"nextGrowthTime":     es.NextGrowthTime,
		"nextFullGrowthTime": es.NextFullGrowthTime,
		"growthInterval":     es.GrowthInterval,
		"version":            es.Now,
	}
}

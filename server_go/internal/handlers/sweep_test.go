package handlers

import (
	"testing"
	"time"

	"tftf-server/internal/gamedata"
)

func TestPvEEnergyConsumeAndRegen(t *testing.T) {
	h, _ := newMasteryTestStage(t, "progression")
	now := time.Now().Unix()

	es0 := h.GD.ComputePvEEnergy(h.Store, now)
	if es0.Balance != gamedata.DefaultMaxPvEEnergy || es0.Max != gamedata.DefaultMaxPvEEnergy {
		t.Fatalf("expected initial energy %d/%d, got %d/%d", gamedata.DefaultMaxPvEEnergy, gamedata.DefaultMaxPvEEnergy, es0.Balance, es0.Max)
	}

	es1, ok := h.GD.ConsumePvEEnergy(h.Store, 10, now)
	if !ok || es1.Balance != 60 {
		t.Fatalf("expected consume 10 -> 60, got ok=%v bal=%d", ok, es1.Balance)
	}

	// Fast-forward 3 * 360s = 18m -> +3 energy -> 63.
	es2 := h.GD.ComputePvEEnergy(h.Store, now+3*gamedata.PvEEnergyIntervalSec)
	if es2.Balance != 63 {
		t.Fatalf("expected regen +3 -> 63 after 18m, got %d", es2.Balance)
	}

	// Refill restores full 70.
	es3 := h.GD.RefillPvEEnergy(h.Store, now+4*gamedata.PvEEnergyIntervalSec)
	if es3.Balance != 70 {
		t.Fatalf("expected refill -> 70, got %d", es3.Balance)
	}
}

func TestSweepFullLifecycle(t *testing.T) {
	h, _ := newMasteryTestStage(t, "progression")
	now := time.Now()
	qid := "2.1.1"

	// 1. Before manual completion, sweep must NOT be eligible/visible.
	info0 := h.GD.BuildSweepInfo(h.Store, qid, "custom_story_act1", now)
	if info0.Visible || info0.Eligible {
		t.Fatalf("expected uncompleted quest sweep hidden/ineligible, got %+v", info0)
	}

	// Mark quest manually completed once with only start tile explored.
	st := h.Store.LoadState()
	st.CompletedQuests = []string{qid}
	st.Explored = map[string][]string{qid: {"0,1"}}
	if err := h.Store.SaveState(st); err != nil {
		t.Fatalf("SaveState: %v", err)
	}

	info1 := h.GD.BuildSweepInfo(h.Store, qid, "custom_story_act1", now)
	if !info1.Visible || !info1.Eligible || info1.EnergyCost <= 0 {
		t.Fatalf("expected completed unexplored quest sweep visible & eligible, got %+v", info1)
	}

	// 2. Team PI below 50% of recommended must be rejected.
	lowRes := h.GD.ExecuteSweep(h.Store, qid, "custom_story_act1", nil, info1.MinTeamPI-1, now)
	if lowRes["error"] == nil {
		t.Fatalf("expected low team PI sweep to fail, got %+v", lowRes)
	}

	// 3. Valid sweep consumes exact enemy-count energy and progresses exploration.
	beforeE := h.GD.ComputePvEEnergy(h.Store, now.Unix()).Balance
	okRes := h.GD.ExecuteSweep(h.Store, qid, "custom_story_act1", nil, info1.MinTeamPI, now)
	if okRes["error"] != nil {
		t.Fatalf("expected valid sweep to succeed, got %+v", okRes)
	}
	resMap := okRes["result"].(map[string]any)
	cost := resMap["energyCost"].(int)
	afterE := h.GD.ComputePvEEnergy(h.Store, now.Unix()).Balance
	if beforeE-afterE != cost {
		t.Fatalf("expected energy delta=%d, got %d (%d -> %d)", cost, beforeE-afterE, beforeE, afterE)
	}
	if resMap["explorationPct"].(int) <= 0 {
		t.Fatalf("expected explorationPct > 0 after sweep, got %+v", resMap)
	}
}

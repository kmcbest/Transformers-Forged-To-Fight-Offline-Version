package handlers

import "testing"

func TestStorySummaryIncludesRecommendedPartyPI(t *testing.T) {
	h, _ := newMasteryTestStage(t, "progression")

	s1 := h.GD.BuildImportedStorySummary("1.1.1", "custom_story_act1")
	rec1, _ := s1["recommendedPartyPI"].(int)
	mast1, _ := s1["recommendedMasteryPI"].(int)
	if rec1 <= 0 {
		t.Fatalf("expected 1.1.1 recommendedPartyPI > 0, got %v", s1["recommendedPartyPI"])
	}
	if mast1 < rec1 {
		t.Fatalf("expected 1.1.1 recommendedMasteryPI (%d) >= recommendedPartyPI (%d)", mast1, rec1)
	}

	s3 := h.GD.BuildImportedStorySummary("3.1.1", "custom_story_act2")
	rec3, _ := s3["recommendedPartyPI"].(int)
	if rec3 <= 0 {
		t.Fatalf("expected 3.1.1 recommendedPartyPI > 0, got %v", s3["recommendedPartyPI"])
	}
	if rec3 <= rec1 {
		t.Fatalf("expected 3.1.1 recommendedPartyPI (%d) > 1.1.1 (%d)", rec3, rec1)
	}
}

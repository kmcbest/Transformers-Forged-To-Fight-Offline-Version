package gamedata

import (
	"math"
	"testing"
)

func TestClassPowerForForge(t *testing.T) {
	cases := []struct {
		star int
		flvl int
		want float64
	}{
		{1, 0, 1.0},
		{1, 100, 1.0},
		{2, 0, 0.75},
		{2, 75, 1.10},
		{2, 100, 1.25},
		{3, 0, 1.0},
		{3, 75, 1.50},
		{3, 100, 1.0 + 100.0/150.0},
		{4, 0, 1.0},
		{4, 75, 1.50},
		{4, 100, 1.0 + 100.0/150.0},
		{5, 0, 1.0},
		{5, 75, 1.50},
		{5, 100, 1.0 + 100.0/150.0},
		// Clamp bounds
		{5, -10, 1.0},
		{5, 150, 1.0 + 100.0/150.0},
	}
	for _, tc := range cases {
		got := ClassPowerForForge(tc.star, tc.flvl)
		if math.Abs(got-tc.want) > 1e-6 {
			t.Fatalf("ClassPowerForForge(star=%d, flvl=%d) = %.6f, want %.6f", tc.star, tc.flvl, got, tc.want)
		}
	}
}

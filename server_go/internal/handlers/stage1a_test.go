package handlers

import (
	"encoding/json"
	"os"
	"path/filepath"
	"testing"
)

func TestOverlayStatModifiersPreservesUIProfilesAndAppliesEdits(t *testing.T) {
	dir := t.TempDir()
	dataDir := filepath.Join(dir, "Server", "data")
	if err := os.MkdirAll(dataDir, 0o755); err != nil {
		t.Fatal(err)
	}

	base := []byte(`{"error":null,"result":{"cdn":"http://127.0.0.1:18090","statMods":{"sig_ui_profile":{"t":"ui"},"bot_old":{"m":0.1}},"statModAppears":{"appr_ui":{"c":"ffffff"},"appr_old":{"c":"111111"}}}}`)
	if err := os.WriteFile(filepath.Join(dataDir, "stat_modifiers.json"), []byte(`{"bot_old":{"m":0.4},"bot_new":{"m":0.75}}`), 0o644); err != nil {
		t.Fatal(err)
	}
	if err := os.WriteFile(filepath.Join(dataDir, "stat_mod_appears.json"), []byte(`{"appr_new":{"c":"00ff00"}}`), 0o644); err != nil {
		t.Fatal(err)
	}

	merged := overlayStatModifiers(dir, base)

	var got struct {
		Error  any `json:"error"`
		Result struct {
			CDN            string                     `json:"cdn"`
			StatMods       map[string]map[string]any  `json:"statMods"`
			StatModAppears map[string]map[string]any  `json:"statModAppears"`
		} `json:"result"`
	}
	if err := json.Unmarshal(merged, &got); err != nil {
		t.Fatalf("unmarshal merged: %v", err)
	}
	if got.Result.CDN != "http://127.0.0.1:18090" {
		t.Fatalf("cdn lost: %q", got.Result.CDN)
	}
	if _, ok := got.Result.StatMods["sig_ui_profile"]; !ok {
		t.Fatalf("UI profile statMod was wiped out")
	}
	if got.Result.StatMods["bot_old"]["m"] != 0.4 {
		t.Fatalf("expected bot_old.m=0.4, got %v", got.Result.StatMods["bot_old"]["m"])
	}
	if got.Result.StatMods["bot_new"]["m"] != 0.75 {
		t.Fatalf("expected bot_new.m=0.75, got %v", got.Result.StatMods["bot_new"]["m"])
	}
	if _, ok := got.Result.StatModAppears["appr_ui"]; !ok {
		t.Fatalf("UI profile statModAppear was wiped out")
	}
	if got.Result.StatModAppears["appr_new"]["c"] != "00ff00" {
		t.Fatalf("expected appr_new.c=00ff00, got %v", got.Result.StatModAppears["appr_new"]["c"])
	}
}

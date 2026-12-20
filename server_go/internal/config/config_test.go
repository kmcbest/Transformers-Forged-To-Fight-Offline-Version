package config

import "testing"

func TestLoadFromEnvDefaults(t *testing.T) {
	t.Setenv("HTTP_PORT", "")
	t.Setenv("LEGIBLE_BIND", "")
	t.Setenv("TFTF_EDITION", "")
	t.Setenv("TFTF_LEGIBLE_BIN", "")
	t.Setenv("TFTF_LEGIBLE_PORT", "")
	t.Setenv("TFTF_LEGIBLE_SCRIPT", "")

	cfg := LoadFromEnv()
	if cfg.HTTPPort != 18080 {
		t.Fatalf("expected default HTTPPort=18080, got %d", cfg.HTTPPort)
	}
	if cfg.BindAddr != "127.0.0.1" {
		t.Fatalf("expected default BindAddr=127.0.0.1, got %q", cfg.BindAddr)
	}
	if cfg.Edition != "museum" {
		t.Fatalf("expected default Edition=museum, got %q", cfg.Edition)
	}
	if cfg.LegiblePort != 18081 {
		t.Fatalf("expected default LegiblePort=18081, got %d", cfg.LegiblePort)
	}
	if cfg.ListenAddr() != "127.0.0.1:18080" {
		t.Fatalf("unexpected ListenAddr: %q", cfg.ListenAddr())
	}
	if cfg.LegibleTargetURL() != "http://127.0.0.1:18081" {
		t.Fatalf("unexpected LegibleTargetURL: %q", cfg.LegibleTargetURL())
	}
}

func TestLoadFromEnvOverrides(t *testing.T) {
	t.Setenv("HTTP_PORT", "19080")
	t.Setenv("LEGIBLE_BIND", "0.0.0.0")
	t.Setenv("TFTF_EDITION", "progression")
	t.Setenv("TFTF_ODR_DIR", "/tmp/odr")
	t.Setenv("TFTF_LOG_DIR", "/tmp/profile")
	t.Setenv("TFTF_LEGIBLE_BIN", "/data/app/lib/arm64/liblegible.so")
	t.Setenv("TFTF_LEGIBLE_PORT", "19081")

	cfg := LoadFromEnv()
	if cfg.HTTPPort != 19080 || cfg.BindAddr != "0.0.0.0" || cfg.Edition != "progression" {
		t.Fatalf("unexpected overrides: %+v", cfg)
	}
	if cfg.ODRDir != "/tmp/odr" || cfg.LogDir != "/tmp/profile" {
		t.Fatalf("unexpected dirs: %+v", cfg)
	}
	if cfg.LegibleBin != "/data/app/lib/arm64/liblegible.so" || cfg.LegiblePort != 19081 {
		t.Fatalf("unexpected legible overrides: %+v", cfg)
	}
}

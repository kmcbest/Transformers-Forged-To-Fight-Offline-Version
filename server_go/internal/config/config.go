package config

import (
	"fmt"
	"os"
	"strconv"
	"strings"
)

// Config holds runtime settings compatible with the existing Legible launcher contract.
type Config struct {
	HTTPPort          int
	BindAddr          string
	TutorialBlocklist string
	ODRDir            string
	LogDir            string
	Edition           string

	// Strangler-fig upstream Legible settings (empty LegibleBin disables proxy).
	LegibleBin    string
	LegiblePort   int
	LegibleScript string

	WorkDir string
}

// LoadFromEnv loads configuration from process environment variables.
func LoadFromEnv() Config {
	wd, _ := os.Getwd()
	return Config{
		HTTPPort:          envInt("HTTP_PORT", 18080),
		BindAddr:          envString("LEGIBLE_BIND", "127.0.0.1"),
		TutorialBlocklist: os.Getenv("TFTF_TUTORIAL_BLOCKLIST"),
		ODRDir:            os.Getenv("TFTF_ODR_DIR"),
		LogDir:            os.Getenv("TFTF_LOG_DIR"),
		Edition:           envString("TFTF_EDITION", "museum"),
		LegibleBin:        strings.TrimSpace(os.Getenv("TFTF_LEGIBLE_BIN")),
		LegiblePort:       envInt("TFTF_LEGIBLE_PORT", 18081),
		LegibleScript:     envString("TFTF_LEGIBLE_SCRIPT", "Server/run_local.lbl"),
		WorkDir:           wd,
	}
}

func (c Config) ListenAddr() string {
	return fmt.Sprintf("%s:%d", c.BindAddr, c.HTTPPort)
}

func (c Config) LegibleAddr() string {
	return fmt.Sprintf("127.0.0.1:%d", c.LegiblePort)
}

func (c Config) LegibleTargetURL() string {
	return fmt.Sprintf("http://127.0.0.1:%d", c.LegiblePort)
}

func envString(key, fallback string) string {
	if v := strings.TrimSpace(os.Getenv(key)); v != "" {
		return v
	}
	return fallback
}

func envInt(key string, fallback int) int {
	raw := strings.TrimSpace(os.Getenv(key))
	if raw == "" {
		return fallback
	}
	v, err := strconv.Atoi(raw)
	if err != nil || v <= 0 || v > 65535 {
		return fallback
	}
	return v
}

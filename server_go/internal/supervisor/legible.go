package supervisor

import (
	"bufio"
	"context"
	"fmt"
	"io"
	"log"
	"net"
	"os"
	"os/exec"
	"strconv"
	"strings"
	"sync"
	"time"

	"tftf-server/internal/config"
)

// LegibleSupervisor manages the legacy Legible child process during strangler-fig migration.
type LegibleSupervisor struct {
	cfg config.Config

	mu      sync.Mutex
	cmd     *exec.Cmd
	running bool
	exited  chan struct{}
}

func NewLegible(cfg config.Config) *LegibleSupervisor {
	return &LegibleSupervisor{cfg: cfg}
}

// Start launches Legible on 127.0.0.1:<LegiblePort> and waits until its TCP port accepts connections.
func (s *LegibleSupervisor) Start(ctx context.Context) error {
	if s.cfg.LegibleBin == "" {
		return nil
	}

	cmd := exec.Command(s.cfg.LegibleBin, "run", s.cfg.LegibleScript)
	configureSysProcAttr(cmd)
	if s.cfg.WorkDir != "" {
		cmd.Dir = s.cfg.WorkDir
	}
	cmd.Env = buildChildEnv(os.Environ(), map[string]string{
		"HTTP_PORT":               strconv.Itoa(s.cfg.LegiblePort),
		"LEGIBLE_BIND":            "127.0.0.1",
		"TFTF_TUTORIAL_BLOCKLIST": s.cfg.TutorialBlocklist,
		"TFTF_ODR_DIR":            s.cfg.ODRDir,
		"TFTF_LOG_DIR":            s.cfg.LogDir,
		"TFTF_EDITION":            s.cfg.Edition,
	})

	stdout, err := cmd.StdoutPipe()
	if err != nil {
		return fmt.Errorf("legible stdout pipe: %w", err)
	}
	stderr, err := cmd.StderrPipe()
	if err != nil {
		return fmt.Errorf("legible stderr pipe: %w", err)
	}

	if err := cmd.Start(); err != nil {
		return fmt.Errorf("start legible (%s): %w", s.cfg.LegibleBin, err)
	}

	exited := make(chan struct{})
	s.mu.Lock()
	s.cmd = cmd
	s.running = true
	s.exited = exited
	s.mu.Unlock()

	log.Printf("[TFTF-GO] started upstream legible pid=%d port=%d bin=%s", cmd.Process.Pid, s.cfg.LegiblePort, s.cfg.LegibleBin)

	go pipeLogs("[legible]", stdout)
	go pipeLogs("[legible-err]", stderr)
	go func() {
		err := cmd.Wait()
		s.mu.Lock()
		s.running = false
		s.mu.Unlock()
		close(exited)
		if err != nil {
			log.Printf("[TFTF-GO] upstream legible exited: %v", err)
		} else {
			log.Printf("[TFTF-GO] upstream legible exited cleanly")
		}
	}()

	return s.waitReady(ctx, exited, 15*time.Second)
}

func (s *LegibleSupervisor) waitReady(ctx context.Context, exited <-chan struct{}, timeout time.Duration) error {
	addr := s.cfg.LegibleAddr()
	deadline := time.NewTimer(timeout)
	defer deadline.Stop()
	ticker := time.NewTicker(100 * time.Millisecond)
	defer ticker.Stop()

	for {
		conn, err := net.DialTimeout("tcp", addr, 250*time.Millisecond)
		if err == nil {
			_ = conn.Close()
			log.Printf("[TFTF-GO] upstream legible ready on %s", addr)
			return nil
		}
		select {
		case <-ctx.Done():
			return ctx.Err()
		case <-exited:
			return fmt.Errorf("upstream legible exited before listening on %s", addr)
		case <-deadline.C:
			return fmt.Errorf("timed out waiting for upstream legible on %s", addr)
		case <-ticker.C:
		}
	}
}

// Healthy reports whether the managed Legible process is currently running.
func (s *LegibleSupervisor) Healthy() bool {
	s.mu.Lock()
	defer s.mu.Unlock()
	return s.running
}

// Stop terminates the managed Legible process if still running.
func (s *LegibleSupervisor) Stop() {
	s.mu.Lock()
	cmd := s.cmd
	exited := s.exited
	running := s.running
	s.mu.Unlock()

	if !running || cmd == nil || cmd.Process == nil {
		return
	}
	log.Printf("[TFTF-GO] stopping upstream legible pid=%d", cmd.Process.Pid)
	_ = cmd.Process.Kill()
	if exited != nil {
		select {
		case <-exited:
		case <-time.After(3 * time.Second):
		}
	}
}

func pipeLogs(prefix string, r io.Reader) {
	sc := bufio.NewScanner(r)
	buf := make([]byte, 0, 64*1024)
	sc.Buffer(buf, 1024*1024)
	for sc.Scan() {
		log.Printf("%s %s", prefix, sc.Text())
	}
}

func buildChildEnv(base []string, overrides map[string]string) []string {
	out := make([]string, 0, len(base)+len(overrides))
	seen := make(map[string]bool, len(overrides))
	for _, entry := range base {
		k, _, ok := strings.Cut(entry, "=")
		if !ok {
			continue
		}
		if _, replace := overrides[k]; replace {
			if !seen[k] {
				out = append(out, k+"="+overrides[k])
				seen[k] = true
			}
			continue
		}
		out = append(out, entry)
	}
	for k, v := range overrides {
		if !seen[k] {
			out = append(out, k+"="+v)
		}
	}
	return out
}

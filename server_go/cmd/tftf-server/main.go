package main

import (
	"context"
	"errors"
	"log"
	"net"
	"net/http"
	"os"
	"os/signal"
	"syscall"
	"time"

	"tftf-server/internal/config"
	"tftf-server/internal/router"
)

func main() {
	log.SetFlags(log.LstdFlags | log.Lmicroseconds)
	cfg := config.LoadFromEnv()

	log.Printf("[TFTF-GO] starting stage-4 standalone server listen=%s edition=%s logDir=%s odrDir=%s",
		cfg.ListenAddr(), cfg.Edition, cfg.LogDir, cfg.ODRDir)

	ctx, stopSignals := signal.NotifyContext(context.Background(), os.Interrupt, syscall.SIGTERM)
	defer stopSignals()

	handler := router.New(cfg, nil, nil)
	srv := &http.Server{
		Addr:              cfg.ListenAddr(),
		Handler:           handler,
		ReadHeaderTimeout: 10 * time.Second,
	}

	ln, err := net.Listen("tcp", cfg.ListenAddr())
	if err != nil {
		log.Fatalf("[TFTF-GO] listen %s failed: %v", cfg.ListenAddr(), err)
	}
	log.Printf("[TFTF-GO] listening on http://%s (pure Go standalone, no Legible)", cfg.ListenAddr())

	errCh := make(chan error, 1)
	go func() {
		if err := srv.Serve(ln); err != nil && !errors.Is(err, http.ErrServerClosed) {
			errCh <- err
		}
		close(errCh)
	}()

	select {
	case <-ctx.Done():
		log.Printf("[TFTF-GO] shutdown signal received")
		shutCtx, cancel := context.WithTimeout(context.Background(), 5*time.Second)
		defer cancel()
		_ = srv.Shutdown(shutCtx)
	case err := <-errCh:
		if err != nil {
			log.Fatalf("[TFTF-GO] server error: %v", err)
		}
	}
}

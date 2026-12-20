package proxy

import (
	"fmt"
	"log"
	"net"
	"net/http"
	"net/http/httputil"
	"net/url"
	"time"
)

type statusRecorder struct {
	http.ResponseWriter
	status int
}

func (r *statusRecorder) WriteHeader(code int) {
	r.status = code
	r.ResponseWriter.WriteHeader(code)
}

// New creates a reverse proxy forwarding unmigrated routes to the upstream Legible server.
func New(rawTargetURL string) (http.Handler, error) {
	target, err := url.Parse(rawTargetURL)
	if err != nil {
		return nil, fmt.Errorf("parse proxy target %q: %w", rawTargetURL, err)
	}

	rp := httputil.NewSingleHostReverseProxy(target)
	rp.Transport = &http.Transport{
		Proxy: nil,
		DialContext: (&net.Dialer{
			Timeout:   5 * time.Second,
			KeepAlive: 30 * time.Second,
		}).DialContext,
		DisableKeepAlives:     true,
		ResponseHeaderTimeout: 60 * time.Second,
		DisableCompression:    true,
	}
	rp.ErrorHandler = func(w http.ResponseWriter, r *http.Request, err error) {
		log.Printf("[TFTF-GO][proxy-err] %s %s -> %v", r.Method, r.URL.RequestURI(), err)
		w.Header().Set("Content-Type", "application/json")
		w.WriteHeader(http.StatusBadGateway)
		_, _ = fmt.Fprintf(w, `{"error":"upstream_legible_unavailable","path":%q}`, r.URL.Path)
	}

	return http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		start := time.Now()
		rec := &statusRecorder{ResponseWriter: w, status: http.StatusOK}
		rp.ServeHTTP(rec, r)
		log.Printf("[TFTF-GO][proxy] %s %s -> %d (%dms)", r.Method, r.URL.RequestURI(), rec.status, time.Since(start).Milliseconds())
	}), nil
}

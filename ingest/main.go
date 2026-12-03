package main

import (
	"bytes"
	"encoding/json"
	"io"
	"log"
	"net"
	"net/http"
	"os"
	"strings"
	"sync"
	"time"
)

type Telemetry struct {
	Service        string                 `json:"service"`
	Application    string                 `json:"application,omitempty"`
	Environment    string                 `json:"environment"`
	Provider       string                 `json:"provider,omitempty"`
	Kind           string                 `json:"kind"`
	Name           string                 `json:"name"`
	Model          string                 `json:"model"`
	Status         string                 `json:"status"`
	LatencyMS      float64                `json:"latency_ms"`
	InputTokens    int                    `json:"input_tokens"`
	OutputTokens   int                    `json:"output_tokens"`
	CostUSD        float64                `json:"cost_usd"`
	Prompt         string                 `json:"prompt,omitempty"`
	Completion     string                 `json:"completion,omitempty"`
	ErrorMessage   string                 `json:"error_message,omitempty"`
	TraceID        string                 `json:"trace_id,omitempty"`
	SpanID         string                 `json:"span_id,omitempty"`
	ParentSpanID   string                 `json:"parent_span_id,omitempty"`
	IdempotencyKey string                 `json:"idempotency_key,omitempty"`
	Metadata       map[string]interface{} `json:"metadata,omitempty"`
	Timestamp      string                 `json:"timestamp,omitempty"`
}

type BatchTelemetry struct {
	Events []Telemetry `json:"events"`
}

type rateLimiter struct {
	mu      sync.Mutex
	buckets map[string][]time.Time
	limit   int
}

func newRateLimiter(limit int) *rateLimiter {
	return &rateLimiter{buckets: make(map[string][]time.Time), limit: limit}
}

func (rl *rateLimiter) allow(key string) bool {
	if rl.limit <= 0 {
		return true
	}
	now := time.Now()
	cutoff := now.Add(-time.Minute)
	rl.mu.Lock()
	defer rl.mu.Unlock()
	arr := rl.buckets[key]
	kept := arr[:0]
	for _, t := range arr {
		if t.After(cutoff) {
			kept = append(kept, t)
		}
	}
	if len(kept) >= rl.limit {
		rl.buckets[key] = kept
		return false
	}
	rl.buckets[key] = append(kept, now)
	return true
}

func applyDefaults(ev *Telemetry) {
	if ev.Status == "" {
		ev.Status = "ok"
	}
	if ev.Environment == "" {
		ev.Environment = "development"
	}
	if ev.Kind == "" {
		ev.Kind = "llm"
	}
	if ev.Model == "" {
		ev.Model = "unknown"
	}
}

func forwardWithRetry(client *http.Client, targetURL string, payload []byte, origHeaders http.Header) (*http.Response, error) {
	var lastErr error
	for attempt := 0; attempt < 3; attempt++ {
		req, err := http.NewRequest(http.MethodPost, targetURL, bytes.NewReader(payload))
		if err != nil {
			return nil, err
		}
		req.Header.Set("Content-Type", "application/json")
		for _, h := range []string{"X-API-Key", "Authorization", "X-Workspace-Id"} {
			if val := origHeaders.Get(h); val != "" {
				req.Header.Set(h, val)
			}
		}
		resp, err := client.Do(req)
		if err == nil && resp.StatusCode < 500 {
			return resp, nil
		}
		if err != nil {
			lastErr = err
		} else {
			lastErr = nil
			if attempt == 2 {
				return resp, nil
			}
			resp.Body.Close()
		}
		time.Sleep(time.Duration(100*(attempt+1)) * time.Millisecond)
	}
	return nil, lastErr
}

func main() {
	base := os.Getenv("API_BASE_URL")
	if base == "" {
		base = "http://localhost:8000"
	} else if !strings.HasPrefix(base, "http://") && !strings.HasPrefix(base, "https://") {
		base = "http://" + base
	}
	port := os.Getenv("PORT")
	if port == "" {
		port = "8090"
	}
	asyncMode := os.Getenv("ASYNC_INGEST") == "true"

	limiter := newRateLimiter(600)
	client := &http.Client{Timeout: 10 * time.Second}

	mux := http.NewServeMux()
	mux.HandleFunc("/health", func(w http.ResponseWriter, r *http.Request) {
		w.Header().Set("Content-Type", "application/json")
		json.NewEncoder(w).Encode(map[string]string{
			"status":  "ok",
			"service": "aetherops-go-ingest",
			"mode":    map[bool]string{true: "async", false: "sync"}[asyncMode],
		})
	})

	clientKey := func(r *http.Request) string {
		if k := r.Header.Get("X-API-Key"); k != "" {
			return k
		}
		host, _, err := net.SplitHostPort(r.RemoteAddr)
		if err != nil {
			return r.RemoteAddr
		}
		return host
	}

	mux.HandleFunc("/v1/telemetry", func(w http.ResponseWriter, r *http.Request) {
		if r.Method != http.MethodPost {
			http.Error(w, "POST required", http.StatusMethodNotAllowed)
			return
		}
		if !limiter.allow(clientKey(r)) {
			http.Error(w, "rate limit exceeded", http.StatusTooManyRequests)
			return
		}
		r.Body = http.MaxBytesReader(w, r.Body, 1<<20)
		var event Telemetry
		if err := json.NewDecoder(r.Body).Decode(&event); err != nil {
			http.Error(w, "invalid JSON: "+err.Error(), http.StatusBadRequest)
			return
		}
		if event.Service == "" || event.Name == "" {
			http.Error(w, "service and name are required", http.StatusBadRequest)
			return
		}
		applyDefaults(&event)
		body, _ := json.Marshal(event)
		endpoint := "/api/v1/events"
		if asyncMode {
			endpoint = "/api/v1/events/async"
		}
		resp, err := forwardWithRetry(client, base+endpoint, body, r.Header)
		if err != nil {
			http.Error(w, "API unavailable: "+err.Error(), http.StatusBadGateway)
			return
		}
		defer resp.Body.Close()
		w.Header().Set("Content-Type", "application/json")
		w.WriteHeader(resp.StatusCode)
		io.Copy(w, resp.Body)
	})

	mux.HandleFunc("/v1/telemetry/batch", func(w http.ResponseWriter, r *http.Request) {
		if r.Method != http.MethodPost {
			http.Error(w, "POST required", http.StatusMethodNotAllowed)
			return
		}
		if !limiter.allow(clientKey(r)) {
			http.Error(w, "rate limit exceeded", http.StatusTooManyRequests)
			return
		}
		r.Body = http.MaxBytesReader(w, r.Body, 5<<20)
		var batch BatchTelemetry
		if err := json.NewDecoder(r.Body).Decode(&batch); err != nil {
			http.Error(w, "invalid JSON: "+err.Error(), http.StatusBadRequest)
			return
		}
		if len(batch.Events) == 0 || len(batch.Events) > 500 {
			http.Error(w, "events must contain between 1 and 500 items", http.StatusBadRequest)
			return
		}
		for i := range batch.Events {
			if batch.Events[i].Service == "" || batch.Events[i].Name == "" {
				http.Error(w, "each event requires service and name", http.StatusBadRequest)
				return
			}
			applyDefaults(&batch.Events[i])
		}
		body, _ := json.Marshal(batch)
		endpoint := "/api/v1/events/batch"
		if asyncMode {
			endpoint = "/api/v1/events/batch/async"
		}
		resp, err := forwardWithRetry(client, base+endpoint, body, r.Header)
		if err != nil {
			http.Error(w, "API unavailable: "+err.Error(), http.StatusBadGateway)
			return
		}
		defer resp.Body.Close()
		w.Header().Set("Content-Type", "application/json")
		w.WriteHeader(resp.StatusCode)
		io.Copy(w, resp.Body)
	})

	log.Printf(`{"level":"info","msg":"AetherOps Go ingestion gateway listening","port":%q,"api":%q,"async":%v}`, port, base, asyncMode)
	log.Fatal(http.ListenAndServe(":"+port, mux))
}

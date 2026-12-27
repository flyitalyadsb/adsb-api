package flyitalyadsb

import (
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"math"
	"net/http"
	"net/http/httptest"
	"os"
	"reflect"
	"strings"
	"testing"
	"time"
)

type answer struct {
	Status  int               `json:"status"`
	Headers map[string]string `json:"headers"`
	Body    json.RawMessage   `json:"body"`
	Text    *string           `json:"text"`
}

// The behaviour shared by every FlyItalyADSB client library.
type shared struct {
	Cases []struct {
		Name     string   `json:"name"`
		Call     []any    `json:"call"`
		Answers  []answer `json:"answers"`
		Requests []string `json:"requests"`
		WaitsS   []int    `json:"waits_s"`
		Result   any      `json:"result"`
		Error    *struct {
			Kind        string `json:"kind"`
			Status      int    `json:"status"`
			Code        string `json:"code"`
			UpgradeTo   string `json:"upgrade_to"`
			RetryAfterS int    `json:"retry_after_s"`
		} `json:"error"`
	} `json:"cases"`
	Webhook struct {
		SignedWith string            `json:"signed_with"`
		Headers    map[string]string `json:"headers"`
		Body       string            `json:"body"`
	} `json:"webhook"`
}

func readShared(t *testing.T) (s shared) {
	t.Helper()
	data, err := os.ReadFile("../clients/cases.json")
	if err != nil {
		t.Fatal(err)
	}
	if err := json.Unmarshal(data, &s); err != nil {
		t.Fatal(err)
	}
	return s
}

// fake is a local API: it gives answers in order, the last one again and again, and
// records what it receives. Pauses are recorded, not waited.
type fake struct {
	*Client
	requests []string
	headers  []http.Header
	waits    []time.Duration
}

func newFake(t *testing.T, o Options, answers ...answer) *fake {
	t.Helper()
	f := &fake{}
	server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		a := answers[min(len(f.requests), len(answers)-1)]
		f.requests = append(f.requests, r.Method+" "+r.URL.RequestURI())
		f.headers = append(f.headers, r.Header)
		if a.Status == 0 { // drop the connection
			panic(http.ErrAbortHandler)
		}
		w.Header().Set("Content-Type", "application/json")
		for k, v := range a.Headers {
			w.Header().Set(k, v)
		}
		w.WriteHeader(a.Status)
		if a.Text != nil {
			fmt.Fprint(w, *a.Text)
		} else {
			w.Write(a.Body)
		}
	}))
	t.Cleanup(server.Close)
	o.APIKey, o.BaseURL = "test-key", server.URL+"/v2"
	c, err := New(o)
	if err != nil {
		t.Fatal(err)
	}
	c.sleep = func(ctx context.Context, d time.Duration) error {
		f.waits = append(f.waits, d)
		return ctx.Err()
	}
	f.Client = c
	return f
}

func call(c *Client, args []any) (any, error) {
	ctx := context.Background()
	number := func(i int) float64 {
		if args[i] == "NaN" {
			return math.NaN()
		}
		return args[i].(float64)
	}
	switch args[0] {
	case "near":
		var o *ListOptions
		if len(args) > 4 {
			m := args[4].(map[string]any)
			o = &ListOptions{Route: m["with"] == "route"}
			for _, f := range m["fields"].([]any) {
				o.Fields = append(o.Fields, f.(string))
			}
		}
		return c.Near(ctx, number(1), number(2), number(3), o)
	case "world":
		return c.World(ctx, nil)
	case "military":
		return c.Military(ctx, nil)
	case "callsign":
		return c.Callsign(ctx, args[1].(string), nil)
	case "registration":
		return c.Registration(ctx, args[1].(string), nil)
	}
	panic(fmt.Sprintf("a case this test cannot run yet: %v", args[0]))
}

func TestSharedCases(t *testing.T) {
	for _, tc := range readShared(t).Cases {
		t.Run(tc.Name, func(t *testing.T) {
			f := newFake(t, Options{}, tc.Answers...)
			result, err := call(f.Client, tc.Call)

			if strings.Join(f.requests, "\n") != strings.Join(tc.Requests, "\n") {
				t.Errorf("requests %q, want %q", f.requests, tc.Requests)
			}
			for _, h := range f.headers {
				if h.Get("X-Api-Key") != "test-key" {
					t.Error("a request without the key")
				}
			}
			var waits []int
			for _, w := range f.waits {
				waits = append(waits, int(w/time.Second))
			}
			if len(waits)+len(tc.WaitsS) > 0 && !reflect.DeepEqual(waits, tc.WaitsS) {
				t.Errorf("waits %v s, want %v", waits, tc.WaitsS)
			}

			if tc.Error == nil && tc.Result == nil {
				if !errors.Is(err, ErrNotSeen) {
					t.Fatalf("error %v, want ErrNotSeen", err)
				}
				return
			}
			if tc.Error == nil {
				if err != nil {
					t.Fatal(err)
				}
				data, _ := json.Marshal(result)
				var got any
				json.Unmarshal(data, &got)
				if !reflect.DeepEqual(got, tc.Result) {
					t.Errorf("result %v, want %v", got, tc.Result)
				}
				return
			}
			if err == nil {
				t.Fatal("no error")
			}
			if strings.Contains(fmt.Sprintf("%v %+v %#v", err, err, err), "test-key") {
				t.Error("the key is in the error")
			}
			if tc.Error.Kind == "input" {
				if !errors.Is(err, ErrInvalid) {
					t.Fatalf("error %v, want ErrInvalid", err)
				}
				return
			}
			var e *APIError
			if !errors.As(err, &e) {
				t.Fatalf("error %v, want an *APIError", err)
			}
			kind := "api"
			if e.Auth() {
				kind = "auth"
			} else if e.PlanLimit() {
				kind = "limit"
			}
			if kind != tc.Error.Kind || e.Status != tc.Error.Status {
				t.Errorf("%s %d, want %s %d", kind, e.Status, tc.Error.Kind, tc.Error.Status)
			}
			if tc.Error.Code != "" && e.Code != tc.Error.Code {
				t.Errorf("code %q, want %q", e.Code, tc.Error.Code)
			}
			if e.UpgradeTo != tc.Error.UpgradeTo {
				t.Errorf("upgrade to %q, want %q", e.UpgradeTo, tc.Error.UpgradeTo)
			}
			if want := time.Duration(tc.Error.RetryAfterS) * time.Second; e.RetryAfter != want {
				t.Errorf("retry after %v, want %v", e.RetryAfter, want)
			}
		})
	}
}

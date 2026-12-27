package flyitalyadsb

import (
	"context"
	"encoding/base64"
	"encoding/json"
	"errors"
	"fmt"
	"net/http"
	"strconv"
	"strings"
	"testing"
	"time"
)

func ok(now int) answer {
	return answer{Status: 200, Body: json.RawMessage(fmt.Sprintf(`{"now":%d,"count":0,"ac":[]}`, now))}
}

func TestNoKey(t *testing.T) {
	t.Setenv("FLYITALYADSB_API_KEY", "")
	if _, err := New(Options{}); err == nil || !strings.Contains(err.Error(), "free key") {
		t.Errorf("%v does not say where to get a free key", err)
	}
}

func TestPrintingTheClientHidesTheKey(t *testing.T) {
	f := newFake(t, Options{}, ok(1))
	for _, verb := range []string{"%v", "%+v", "%#v", "%s"} {
		if s := fmt.Sprintf(verb, f.Client); strings.Contains(s, "test-key") {
			t.Errorf("%s prints %s", verb, s)
		}
	}
}

func TestUsageAndUserAgent(t *testing.T) {
	a := ok(1)
	a.Headers = map[string]string{"X-FIA-Plan": "free", "X-FIA-Limit-Per-Min": "30", "X-FIA-Quota-Month": "300000", "X-FIA-Used-Month": "7"}
	f := newFake(t, Options{UserAgent: "my-app/1.0"}, a)
	if _, err := f.Military(context.Background(), nil); err != nil {
		t.Fatal(err)
	}
	if want := (Usage{"free", 30, 300000, 7}); f.Usage() != want {
		t.Errorf("usage %+v, want %+v", f.Usage(), want)
	}
	if ua := f.headers[0].Get("User-Agent"); !strings.HasPrefix(ua, "my-app/1.0 flyitalyadsb-go/") {
		t.Errorf("User-Agent %q", ua)
	}
}

func TestMissingIsNotZero(t *testing.T) {
	var a Aircraft
	if err := json.Unmarshal([]byte(`{"hex":"1","lat":0,"alt_baro":"ground","flight":"RYR1    ","dbFlags":9}`), &a); err != nil {
		t.Fatal(err)
	}
	if a.Lat == nil || *a.Lat != 0 || a.Lon != nil {
		t.Errorf("lat %v, lon %v: want 0 and missing", a.Lat, a.Lon)
	}
	if !a.AltBaro.OnGround || a.Callsign() != "RYR1" || !a.Military() {
		t.Errorf("%+v", a)
	}
}

func TestFollow(t *testing.T) {
	t.Run("goes on after a dropped connection and a 500", func(t *testing.T) {
		// Two drops: net/http itself asks again once when an open connection is closed.
		f := newFake(t, Options{}, ok(1), answer{}, answer{}, answer{Status: 500, Body: json.RawMessage(`{"error":"oops"}`)}, ok(2))
		var seen []float64
		failed := 0
		for list, err := range f.Follow(context.Background(), 45, 9, 50, time.Second, nil) {
			if err != nil {
				failed++
				continue
			}
			if seen = append(seen, list.Now); len(seen) == 2 {
				break
			}
		}
		if fmt.Sprint(seen) != "[1 2]" || failed != 2 {
			t.Errorf("seen %v, failed %d", seen, failed)
		}
	})
	for name, a := range map[string]answer{
		"a wrong key":       {Status: 401, Body: json.RawMessage(`{"error":"invalid key"}`)},
		"the month's quota": {Status: 429, Headers: map[string]string{"Retry-After": "90000"}, Body: json.RawMessage(`{"error":"quota","quota_month":300000}`)},
	} {
		t.Run(name+" ends it", func(t *testing.T) {
			f := newFake(t, Options{}, a)
			rounds := 0
			for _, err := range f.Follow(context.Background(), 45, 9, 50, time.Second, nil) {
				if rounds++; err == nil || rounds > 1 {
					t.Fatalf("round %d, error %v", rounds, err)
				}
			}
			if rounds != 1 {
				t.Errorf("%d rounds, want 1", rounds)
			}
		})
	}
	t.Run("ends with the context", func(t *testing.T) {
		f := newFake(t, Options{}, ok(1))
		ctx, cancel := context.WithCancel(context.Background())
		defer cancel()
		rounds := 0
		for range f.Follow(ctx, 45, 9, 50, time.Second, nil) {
			rounds++
			cancel()
		}
		if rounds != 1 {
			t.Errorf("%d rounds, want 1", rounds)
		}
	})
}

func TestCancellingStopsAPause(t *testing.T) {
	f := newFake(t, Options{}, answer{Status: 503, Headers: map[string]string{"Retry-After": "20"}, Body: json.RawMessage(`{"error":"busy"}`)})
	f.sleep = pause // for real
	ctx, cancel := context.WithTimeout(context.Background(), 100*time.Millisecond)
	defer cancel()
	start := time.Now()
	if _, err := f.Military(ctx, nil); !errors.Is(err, context.DeadlineExceeded) || time.Since(start) > 5*time.Second {
		t.Errorf("error %v after %v", err, time.Since(start))
	}
}

func TestVerifyWebhook(t *testing.T) {
	w := readShared(t).Webhook
	secret := "whsec_" + base64.StdEncoding.EncodeToString([]byte(w.SignedWith))
	h := http.Header{}
	for k, v := range w.Headers {
		h.Set(k, v)
	}
	stamp, _ := strconv.ParseInt(w.Headers["webhook-timestamp"], 10, 64)
	sent := time.Unix(stamp, 0)
	for name, c := range map[string]struct {
		header http.Header
		body   string
		now    time.Time
		want   bool
	}{
		"as sent":        {h, w.Body, sent.Add(time.Minute), true},
		"changed body":   {h, w.Body + " ", sent, false},
		"ten minutes on": {h, w.Body, sent.Add(10 * time.Minute), false},
		"no headers":     {http.Header{}, w.Body, sent, false},
	} {
		if got := verifyWebhook(secret, c.header, []byte(c.body), c.now); got != c.want {
			t.Errorf("%s: %v, want %v", name, got, c.want)
		}
	}
	if verifyWebhook("", h, []byte(w.Body), sent) {
		t.Error("an empty secret is accepted")
	}
}

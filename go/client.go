package flyitalyadsb

import (
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"iter"
	"math"
	"net/http"
	"net/url"
	"os"
	"regexp"
	"strconv"
	"strings"
	"sync/atomic"
	"time"
)

const (
	version    = "0.1.0"
	baseURL    = "https://api.flyitalyadsb.com/v2"
	freeKey    = "https://flyitalyadsb.com/data/api/?utm_source=go&utm_campaign=go-client#api-key"
	maxRetries = 3
	worldKm    = 20040
)

// Options configures a [Client]. The zero value works when FLYITALYADSB_API_KEY is set.
type Options struct {
	APIKey string
	// UserAgent is your app's name and version, for example "my-app/1.0".
	UserAgent string
	// MaxRetryWait is the longest pause the client takes on its own when the API answers
	// "try again in N seconds". A longer one is returned as an error at once.
	// 0 means 30 seconds; a negative value never waits.
	MaxRetryWait time.Duration
	// HTTPClient replaces the default one, which gives up after 30 seconds.
	HTTPClient *http.Client
	BaseURL    string
}

// Client asks the API. It is safe for use by many goroutines: make one and share it.
type Client struct {
	key, base, agent string
	maxWait          time.Duration
	http             *http.Client
	usage            atomic.Pointer[Usage]
	sleep            func(context.Context, time.Duration) error
}

// New makes a client. It fails only when there is no key.
func New(o Options) (*Client, error) {
	key := strings.TrimSpace(o.APIKey)
	if key == "" {
		key = strings.TrimSpace(os.Getenv("FLYITALYADSB_API_KEY"))
	}
	if key == "" {
		return nil, errors.New("flyitalyadsb: no API key: set FLYITALYADSB_API_KEY or Options.APIKey. A free key takes a minute, commercial use allowed: " + freeKey)
	}
	hc := http.Client{Timeout: 30 * time.Second}
	if o.HTTPClient != nil {
		hc = *o.HTTPClient
	}
	// A redirect would take the key somewhere else.
	hc.CheckRedirect = func(*http.Request, []*http.Request) error { return http.ErrUseLastResponse }
	c := &Client{key: key, base: baseURL, agent: "flyitalyadsb-go/" + version, maxWait: 30 * time.Second, http: &hc, sleep: pause}
	if o.BaseURL != "" {
		c.base = strings.TrimRight(o.BaseURL, "/")
	}
	if o.UserAgent != "" {
		c.agent = o.UserAgent + " " + c.agent
	}
	if o.MaxRetryWait != 0 {
		c.maxWait = o.MaxRetryWait
	}
	return c, nil
}

// Format keeps the key out of logs that print the client.
func (c *Client) Format(f fmt.State, _ rune) { io.WriteString(f, "flyitalyadsb.Client") }

// Usage is the plan and this month's use reported by the last answer. It is the zero
// value before the first one.
func (c *Client) Usage() Usage {
	if u := c.usage.Load(); u != nil {
		return *u
	}
	return Usage{}
}

// ListOptions are the choices common to the live lists and lookups. nil is fine.
type ListOptions struct {
	// Fields asks for these fields only, which makes the answer much smaller.
	// "light" is a ready-made set for a map. It has no military flag: add "dbFlags" for
	// [Aircraft.Military].
	Fields []string
	// Route adds the usual route of each callsign.
	Route bool
}

func (o *ListOptions) query() url.Values {
	q := url.Values{}
	if o != nil && len(o.Fields) > 0 {
		q.Set("fields", strings.Join(o.Fields, ","))
	}
	if o != nil && o.Route {
		q.Set("with", "route")
	}
	return q
}

// Near returns every aircraft within radiusKm kilometres of a point. The largest radius
// depends on the plan.
func (c *Client) Near(ctx context.Context, lat, lon, radiusKm float64, o *ListOptions) (*AircraftList, error) {
	path, err := areaPath(lat, lon, radiusKm)
	if err != nil {
		return nil, err
	}
	return c.list(ctx, path, o)
}

// World returns every aircraft in the world in one request. It needs the Pro or
// Production plan.
func (c *Client) World(ctx context.Context, o *ListOptions) (*AircraftList, error) {
	return c.Near(ctx, 0, 0, worldKm, o)
}

// Military returns the military aircraft seen now, worldwide.
func (c *Client) Military(ctx context.Context, o *ListOptions) (*AircraftList, error) {
	return c.list(ctx, "/mil", o)
}

var squawk = regexp.MustCompile(`^[0-7]{4}$`)

// Squawk returns the aircraft sending a squawk now, worldwide, for example "7700".
func (c *Client) Squawk(ctx context.Context, code string, o *ListOptions) (*AircraftList, error) {
	if !squawk.MatchString(code) {
		return nil, fmt.Errorf("%w: a squawk is 4 digits from 0 to 7, not %q", ErrInvalid, code)
	}
	return c.list(ctx, "/sqk/"+code, o)
}

// ICAO returns one aircraft by its 24-bit address, or [ErrNotSeen].
func (c *Client) ICAO(ctx context.Context, hex string, o *ListOptions) (*Aircraft, error) {
	return c.one(ctx, "icao", hex, o)
}

// Callsign returns one aircraft by callsign, or [ErrNotSeen]. A flight number such as
// FR5518 is tried too.
func (c *Client) Callsign(ctx context.Context, callsign string, o *ListOptions) (*Aircraft, error) {
	return c.one(ctx, "callsign", callsign, o)
}

// Registration returns one aircraft by registration, or [ErrNotSeen].
func (c *Client) Registration(ctx context.Context, registration string, o *ListOptions) (*Aircraft, error) {
	return c.one(ctx, "reg", registration, o)
}

// Departures returns the flights seen leaving an airport (ICAO or IATA code) on a UTC day.
// The zero time asks for the API's default day.
func (c *Client) Departures(ctx context.Context, airport string, day time.Time) (*FlightList, error) {
	return c.airport(ctx, airport, "departures", day)
}

// Arrivals returns the flights seen reaching an airport on a UTC day, like [Client.Departures].
func (c *Client) Arrivals(ctx context.Context, airport string, day time.Time) (*FlightList, error) {
	return c.airport(ctx, airport, "arrivals", day)
}

// AircraftFlights returns the recent flights of one aircraft, by its 24-bit address. How
// far back depends on the plan.
func (c *Client) AircraftFlights(ctx context.Context, hex string) (*FlightList, error) {
	s, err := segment(hex)
	if err != nil {
		return nil, err
	}
	var l FlightList
	if err := c.Get(ctx, "/flights/icao/"+s, nil, &l); err != nil {
		return nil, err
	}
	return &l, nil
}

// Follow asks for the same area again and again, every interval (at least a second):
//
//	for list, err := range client.Follow(ctx, 45.46, 9.19, 50, 5*time.Second, nil) {
//		if err != nil {
//			log.Print(err)
//			continue
//		}
//		fmt.Println(list.Count, "aircraft around Milan")
//	}
//
// There is one request at a time, however slow the loop is. After an error that may pass,
// such as the network or a busy server, it goes on. A wrong key or a month's quota used up
// is the last thing it gives. It also ends when ctx does.
func (c *Client) Follow(ctx context.Context, lat, lon, radiusKm float64, every time.Duration, o *ListOptions) iter.Seq2[*AircraftList, error] {
	return func(yield func(*AircraftList, error) bool) {
		if every < time.Second {
			yield(nil, fmt.Errorf("%w: the interval must be at least a second, not %v", ErrInvalid, every))
			return
		}
		for ctx.Err() == nil {
			next := time.Now().Add(every)
			list, err := c.Near(ctx, lat, lon, radiusKm, o)
			if ctx.Err() != nil {
				return
			}
			if !yield(list, err) || (err != nil && !passing(err)) {
				return
			}
			wait := time.Until(next)
			var e *APIError
			if errors.As(err, &e) {
				wait = max(wait, e.RetryAfter)
			}
			if c.sleep(ctx, wait) != nil {
				return
			}
		}
	}
}

// Get asks any other endpoint and decodes the answer into out, which may be nil:
//
//	client.Get(ctx, "/events", url.Values{"lat": {"45.5"}, "lon": {"9.2"}, "dist": {"100"}}, &events)
func (c *Client) Get(ctx context.Context, path string, query url.Values, out any) error {
	u := c.base + "/" + strings.TrimLeft(path, "/")
	if len(query) > 0 {
		u += "?" + query.Encode()
	}
	for attempt := 0; ; attempt++ {
		status, body, wait, err := c.send(ctx, u)
		if err != nil {
			return err
		}
		if status >= 200 && status < 300 {
			if out == nil {
				return nil
			}
			if err := json.Unmarshal(body, out); err != nil {
				return fmt.Errorf("flyitalyadsb: GET %s: unreadable answer: %w", path, err)
			}
			return nil
		}
		again := status == http.StatusTooManyRequests || status == http.StatusServiceUnavailable
		if again && wait >= 0 && wait <= c.maxWait && attempt < maxRetries {
			if err := c.sleep(ctx, wait); err != nil {
				return err
			}
			continue
		}
		return newAPIError(status, body, max(wait, 0))
	}
}

// send makes one request. wait is what Retry-After says, or -1.
func (c *Client) send(ctx context.Context, u string) (status int, body []byte, wait time.Duration, err error) {
	req, err := http.NewRequestWithContext(ctx, http.MethodGet, u, nil)
	if err != nil {
		return 0, nil, -1, fmt.Errorf("%w: %w", ErrInvalid, err)
	}
	req.Header.Set("X-Api-Key", c.key)
	req.Header.Set("User-Agent", c.agent)
	req.Header.Set("Accept", "application/json")
	res, err := c.http.Do(req)
	if err != nil {
		return 0, nil, -1, fmt.Errorf("flyitalyadsb: %w", err)
	}
	defer res.Body.Close()
	if body, err = io.ReadAll(res.Body); err != nil {
		return 0, nil, -1, fmt.Errorf("flyitalyadsb: reading the answer: %w", err)
	}
	if plan := res.Header.Get("X-FIA-Plan"); plan != "" {
		number := func(name string) int { n, _ := strconv.Atoi(res.Header.Get(name)); return n }
		c.usage.Store(&Usage{plan, number("X-FIA-Limit-Per-Min"), number("X-FIA-Quota-Month"), number("X-FIA-Used-Month")})
	}
	wait = -1
	if s, err := strconv.Atoi(res.Header.Get("Retry-After")); err == nil && s >= 0 {
		wait = time.Duration(s) * time.Second
	}
	return res.StatusCode, body, wait, nil
}

func (c *Client) list(ctx context.Context, path string, o *ListOptions) (*AircraftList, error) {
	var l AircraftList
	if err := c.Get(ctx, path, o.query(), &l); err != nil {
		return nil, err
	}
	return &l, nil
}

func (c *Client) one(ctx context.Context, kind, value string, o *ListOptions) (*Aircraft, error) {
	s, err := segment(value)
	if err != nil {
		return nil, err
	}
	var a Aircraft
	err = c.Get(ctx, "/"+kind+"/"+s, o.query(), &a)
	var e *APIError
	if errors.As(err, &e) && e.Status == http.StatusNotFound {
		return nil, ErrNotSeen
	}
	if err != nil {
		return nil, err
	}
	return &a, nil
}

func (c *Client) airport(ctx context.Context, code, kind string, day time.Time) (*FlightList, error) {
	s, err := segment(code)
	if err != nil {
		return nil, err
	}
	q := url.Values{"type": {kind}}
	if !day.IsZero() {
		q.Set("date", day.UTC().Format(time.DateOnly))
	}
	var l FlightList
	if err := c.Get(ctx, "/flights/airport/"+s, q, &l); err != nil {
		return nil, err
	}
	return &l, nil
}

func areaPath(lat, lon, radiusKm float64) (string, error) {
	for _, v := range []struct {
		name            string
		value, min, max float64
	}{{"lat", lat, -90, 90}, {"lon", lon, -180, 180}, {"radiusKm", radiusKm, 0, worldKm}} {
		if !(v.value >= v.min && v.value <= v.max) { // also false for NaN
			return "", fmt.Errorf("%w: %s must be from %v to %v, not %v", ErrInvalid, v.name, v.min, v.max, v.value)
		}
	}
	return "/lat/" + decimal(lat) + "/lon/" + decimal(lon) + "/dist/" + decimal(radiusKm), nil
}

// decimal writes at most 6 decimals, about 10 cm, and never an exponent.
func decimal(v float64) string {
	v = math.Round(v*1e6) / 1e6
	if v == 0 {
		return "0" // not "-0"
	}
	return strconv.FormatFloat(v, 'f', -1, 64)
}

func segment(value string) (string, error) {
	value = strings.TrimSpace(value)
	if value == "" || value == "." || value == ".." {
		return "", fmt.Errorf("%w: %q", ErrInvalid, value)
	}
	return url.PathEscape(value), nil
}

func pause(ctx context.Context, d time.Duration) error {
	if d <= 0 {
		return ctx.Err()
	}
	t := time.NewTimer(d)
	defer t.Stop()
	select {
	case <-t.C:
		return nil
	case <-ctx.Done():
		return ctx.Err()
	}
}

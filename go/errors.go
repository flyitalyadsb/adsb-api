package flyitalyadsb

import (
	"bytes"
	"encoding/json"
	"errors"
	"fmt"
	"net/http"
	"strings"
	"time"
)

var (
	// ErrNotSeen means the aircraft is not seen right now. Test it with errors.Is.
	ErrNotSeen = errors.New("flyitalyadsb: the aircraft is not seen now")
	// ErrInvalid means an argument is wrong and nothing was sent.
	ErrInvalid = errors.New("flyitalyadsb: invalid argument")
)

const errorsDocs = "https://flyitalyadsb.com/data/api/docs/limits-and-errors/"

// APIError is an error answer from the API. Get it with errors.As.
type APIError struct {
	// Status is the HTTP status.
	Status int
	// Code is the API's code when it sends one, for example busy or plan-feature.
	Code    string
	Message string
	// Help is a page about this error, when there is one.
	Help string
	// UpgradeTo is the cheapest plan that allows the request: starter, pro or production.
	UpgradeTo string
	// MaxRadiusKm is the plan's largest radius, when the radius was the problem.
	MaxRadiusKm float64
	// RetryAfter is how long the API asked to wait. 0 when it did not say.
	RetryAfter time.Duration

	json, monthly bool
}

func (e *APIError) Error() string {
	text := fmt.Sprintf("flyitalyadsb: HTTP %d: %s", e.Status, e.Message)
	if e.UpgradeTo != "" {
		text += " (the " + e.UpgradeTo + " plan allows it)"
	}
	if e.Help != "" {
		text += " " + e.Help
	}
	return text
}

// Auth reports whether the key is missing or wrong.
func (e *APIError) Auth() bool { return e.Status == http.StatusUnauthorized }

// PlanLimit reports whether a limit of the plan stopped the request. Such requests are
// not counted and never billed.
func (e *APIError) PlanLimit() bool {
	return e.json && (e.Status == http.StatusForbidden || e.Status == http.StatusTooManyRequests)
}

// passing reports whether the same request may work in a while.
func passing(err error) bool {
	if errors.Is(err, ErrInvalid) {
		return false
	}
	var e *APIError
	if !errors.As(err, &e) {
		return true // the network, or an unreadable answer
	}
	return e.Status >= 500 || (e.Status == http.StatusTooManyRequests && !e.monthly)
}

func newAPIError(status int, body []byte, retryAfter time.Duration) *APIError {
	e := &APIError{Status: status, RetryAfter: retryAfter}
	var b struct {
		Error       string  `json:"error"`
		Code        string  `json:"code"`
		Help        string  `json:"help"`
		UpgradeTo   string  `json:"upgrade_to"`
		MaxRadiusKm float64 `json:"max_radius_km"`
		Resets      string  `json:"resets"`
		QuotaMonth  int     `json:"quota_month"`
	}
	if json.Unmarshal(body, &b) == nil {
		e.json, e.monthly = true, b.Resets != "" || b.QuotaMonth != 0
		e.Message, e.Code, e.Help = b.Error, b.Code, b.Help
		e.UpgradeTo, e.MaxRadiusKm = b.UpgradeTo, b.MaxRadiusKm
		if e.Message == "" {
			e.Message = strings.ToLower(http.StatusText(status))
		}
		return e
	}
	head := bytes.ToLower(body[:min(len(body), 4096)])
	switch {
	case status >= 300 && status < 400:
		e.Message = "an unexpected redirect, not followed so that the key stays with the API"
	case bytes.Contains(head, []byte("<html")) || bytes.Contains(head, []byte("<!doctype")):
		e.Message = "a web page instead of JSON, so the request was stopped before the API. Set Options.UserAgent to your app's name. " + errorsDocs
	default:
		e.Message = strings.TrimSpace(string(body[:min(len(body), 200)]))
	}
	return e
}

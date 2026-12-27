package flyitalyadsb

import (
	"encoding/json"
	"errors"
	"strings"
)

// Attribution is the credit the data's licence asks for.
const Attribution = "Flight data: FlyItalyADSB (flyitalyadsb.com), CC BY-SA 4.0"

// AircraftList is the aircraft seen at one moment.
type AircraftList struct {
	// Now is when the picture was taken, in Unix seconds.
	Now      float64    `json:"now"`
	Count    int        `json:"count"`
	Aircraft []Aircraft `json:"ac"`
}

// Aircraft is one aircraft. Only Hex is always there. A nil pointer or an empty string
// is something the aircraft does not send: a missing Lat is not latitude 0.
//
// These are the most used fields. For the others, decode into a type of your own with
// [Client.Get]; the full list is at https://flyitalyadsb.com/data/api/docs/fields/
type Aircraft struct {
	// Hex is the 24-bit ICAO address in lower case. A leading ~ marks a non-ICAO one.
	Hex string `json:"hex"`
	// Source is where the position comes from, for example adsb_icao or mlat.
	Source string `json:"type,omitempty"`
	// Flight is the callsign as sent, padded with spaces. See [Aircraft.Callsign].
	Flight       string `json:"flight,omitempty"`
	Registration string `json:"r,omitempty"`
	// Type is the ICAO type designator, for example A320.
	Type    string   `json:"t,omitempty"`
	DBFlags int      `json:"dbFlags,omitempty"`
	Lat     *float64 `json:"lat,omitempty"`
	Lon     *float64 `json:"lon,omitempty"`
	// AltBaro is the barometric altitude, or "on the ground".
	AltBaro *Altitude `json:"alt_baro,omitempty"`
	// AltGeom is the geometric altitude in feet.
	AltGeom *float64 `json:"alt_geom,omitempty"`
	// GroundSpeed is in knots.
	GroundSpeed *float64 `json:"gs,omitempty"`
	// Track is the direction over the ground, in degrees.
	Track *float64 `json:"track,omitempty"`
	// BaroRate is the climb or descent, in feet per minute.
	BaroRate *float64 `json:"baro_rate,omitempty"`
	Squawk   string   `json:"squawk,omitempty"`
	// SeenPos is how old the position is, in seconds.
	SeenPos *float64 `json:"seen_pos,omitempty"`
	// Route is the usual route of the callsign, when asked with ListOptions.Route.
	Route *Route `json:"route,omitempty"`
}

// Callsign is Flight without its padding, or "" when the aircraft sends none.
func (a Aircraft) Callsign() string { return strings.TrimSpace(a.Flight) }

// Military reports whether the aircraft is flagged as military. It needs DBFlags, which
// the "light" fields leave out: ask for "light" and "dbFlags".
func (a Aircraft) Military() bool { return a.DBFlags&1 != 0 }

// Altitude is a barometric altitude. The API sends a number of feet or the word "ground".
type Altitude struct {
	Feet     float64
	OnGround bool
}

func (a *Altitude) UnmarshalJSON(data []byte) error {
	if string(data) == `"ground"` {
		*a = Altitude{OnGround: true}
		return nil
	}
	*a = Altitude{}
	if err := json.Unmarshal(data, &a.Feet); err != nil {
		return errors.New(`alt_baro is neither a number nor "ground"`)
	}
	return nil
}

func (a Altitude) MarshalJSON() ([]byte, error) {
	if a.OnGround {
		return []byte(`"ground"`), nil
	}
	return json.Marshal(a.Feet)
}

// Route is where a callsign usually flies. It is observed, not an airline schedule.
type Route struct {
	From     string `json:"from"`
	FromIATA string `json:"from_iata,omitempty"`
	To       string `json:"to"`
	ToIATA   string `json:"to_iata,omitempty"`
}

// Flight is a flight the receivers saw. It is observed, not an airline schedule.
type Flight struct {
	ICAO         string    `json:"icao"`
	Registration string    `json:"r,omitempty"`
	Type         string    `json:"t,omitempty"`
	Callsign     string    `json:"callsign,omitempty"`
	From         FlightEnd `json:"from"`
	To           FlightEnd `json:"to"`
	FirstSeen    int64     `json:"first_seen,omitempty"`
	LastSeen     int64     `json:"last_seen,omitempty"`
	DurationMin  int       `json:"duration_min,omitempty"`
	Day          string    `json:"day,omitempty"`
}

// FlightEnd is where a flight left from or arrived. Airport is "" when it was not seen.
type FlightEnd struct {
	Airport string `json:"airport,omitempty"`
	IATA    string `json:"iata,omitempty"`
	Name    string `json:"name,omitempty"`
	Country string `json:"country,omitempty"`
	// Time is in Unix seconds.
	Time int64 `json:"time,omitempty"`
	// Seen is how the airport was recognised: ground, low or approach.
	Seen string `json:"seen,omitempty"`
}

// FlightList is a list of observed flights. Truncated says there were more.
type FlightList struct {
	Count     int      `json:"count"`
	Truncated bool     `json:"truncated,omitempty"`
	Flights   []Flight `json:"flights"`
}

// Usage is the key's plan and its use this month, from the last answer.
type Usage struct {
	Plan           string
	LimitPerMinute int
	QuotaMonth     int
	UsedMonth      int
}

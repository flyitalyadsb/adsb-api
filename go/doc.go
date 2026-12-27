// Package flyitalyadsb is the official Go client for the FlyItalyADSB API: live
// aircraft positions from about 3,200 ADS-B receivers around the world. A free key
// takes a minute and allows commercial use:
// https://flyitalyadsb.com/data/api/?utm_source=go&utm_campaign=go-client#api-key
//
//	client, err := flyitalyadsb.New(flyitalyadsb.Options{UserAgent: "my-app/1.0"})
//	list, err := client.Near(ctx, 51.47, -0.45, 25, nil) // 25 km around London Heathrow
//
// The key comes from FLYITALYADSB_API_KEY unless Options has one. Keep it on your
// server: in an app anyone can read it.
//
// The data is CC BY-SA 4.0: show [Attribution] where people see it.
package flyitalyadsb

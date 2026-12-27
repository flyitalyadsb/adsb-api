# flyitalyadsb for Go

Live aircraft positions for Go. Ask for an area, one aircraft or the whole world, and get typed structs.

The data comes from [FlyItalyADSB](https://flyitalyadsb.com/data/api/?utm_source=go&utm_campaign=go-client), a global community network with about 3,200 ADS-B receivers. The service is operated by Nesso Labs S.r.l. The data is unfiltered, military aircraft included, and you can use it commercially on every plan, Free included.

This is the official client. It uses only the standard library and needs Go 1.23 or later.

```sh
go get github.com/flyitalyadsb/adsb-api/go
```

Get a [free key](https://flyitalyadsb.com/data/api/?utm_source=go&utm_campaign=go-client#api-key) by email, put it in `FLYITALYADSB_API_KEY`, then:

```go
package main

import (
	"context"
	"fmt"
	"log"

	flyitalyadsb "github.com/flyitalyadsb/adsb-api/go"
)

func main() {
	client, err := flyitalyadsb.New(flyitalyadsb.Options{UserAgent: "my-app/1.0"})
	if err != nil {
		log.Fatal(err)
	}
	// Aircraft within 25 km of London Heathrow
	list, err := client.Near(context.Background(), 51.47, -0.45, 25, nil)
	if err != nil {
		log.Fatal(err)
	}
	for _, a := range list.Aircraft {
		fmt.Println(a.Callsign(), a.Type, a.Registration)
	}
}
```

## Follow an area

```go
for list, err := range client.Follow(ctx, 45.46, 9.19, 50, 5*time.Second, nil) {
	if err != nil {
		log.Print(err) // the network or a busy server: it goes on by itself
		continue
	}
	fmt.Println(list.Count, "aircraft around Milan")
}
```

There is one request at a time. A wrong key or a month's quota used up is the last error, then the loop ends. If many people use your service, run one `Follow` and share its result: they then cost you one request, not one each.

## Good to know

- **A missing value is not zero.** `Lat`, `AltBaro` and the other numbers are pointers: nil means the aircraft does not send it.
- **An aircraft not seen now** gives `ErrNotSeen`; test it with `errors.Is`.
- **When the API says "try again in N seconds"**, the client waits and retries, up to three times and never longer than `Options.MaxRetryWait` (30 seconds).
- **Any other error answer** is an `*APIError`. Its `UpgradeTo` is the cheapest plan that would allow the request.
- **Every other endpoint** is one `client.Get` away: [the list](https://flyitalyadsb.com/data/api/docs/endpoints/).
- **`VerifyWebhook`** checks that an [alert](https://flyitalyadsb.com/data/api/docs/alerts/) comes from us.

What each plan includes: [plans and prices](https://flyitalyadsb.com/data/api/?utm_source=go&utm_campaign=go-client#piani).

The data is CC BY-SA 4.0: show `Attribution` where people see it. This library is MIT.

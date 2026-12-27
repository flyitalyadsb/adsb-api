package flyitalyadsb

import (
	"crypto/hmac"
	"crypto/sha256"
	"encoding/base64"
	"net/http"
	"strconv"
	"strings"
	"time"
)

// WebhookTolerance is how old a delivery may be for [VerifyWebhook].
const WebhookTolerance = 5 * time.Minute

// VerifyWebhook reports whether a webhook really comes from FlyItalyADSB and is recent.
// body is the request body as received, before it is decoded. Retries keep the same
// webhook-id header: use it to ignore duplicates.
func VerifyWebhook(secret string, header http.Header, body []byte) bool {
	return verifyWebhook(secret, header, body, time.Now())
}

func verifyWebhook(secret string, header http.Header, body []byte, now time.Time) bool {
	id, stamp := header.Get("webhook-id"), header.Get("webhook-timestamp")
	seconds, err := strconv.ParseInt(stamp, 10, 64)
	if id == "" || err != nil || now.Sub(time.Unix(seconds, 0)).Abs() > WebhookTolerance {
		return false
	}
	key, err := base64.StdEncoding.DecodeString(strings.TrimPrefix(secret, "whsec_"))
	if err != nil || len(key) == 0 {
		return false
	}
	mac := hmac.New(sha256.New, key)
	mac.Write([]byte(id + "." + stamp + "."))
	mac.Write(body)
	expected := mac.Sum(nil)
	for _, entry := range strings.Fields(header.Get("webhook-signature")) {
		if given, ok := strings.CutPrefix(entry, "v1,"); ok {
			if sig, err := base64.StdEncoding.DecodeString(given); err == nil && hmac.Equal(sig, expected) {
				return true
			}
		}
	}
	return false
}

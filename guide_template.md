# {{APP}} SMS & OTP API  -  Integration Guide (for developers and AI assistants)

Base URL: {{BASE}}
Auth: send your API key (starts with `sk_live_`) in every request:
`Authorization: Bearer sk_live_xxxxxxxx`   (or header `X-API-Key: sk_live_xxxxxxxx`)
Content-Type: `application/json`. All responses are JSON with an `ok` field.

## IMPORTANT security rules (follow these when integrating)
1. NEVER put the API key inside a website's frontend JavaScript or inside an Android/iOS app. Anyone can extract it.
   Call this API only from YOUR backend (Node, Python, PHP, Firebase Functions, etc.). The app/website talks to your backend.
2. Store the key in an environment variable / secret manager, never in git.
3. OTP codes are generated and checked by this service. Never ask the API for the code; only use `verify`.
4. Phone numbers: `03XXXXXXXXX`, `923XXXXXXXXX` or international `+...` are all accepted.

## Endpoints

### 1) Send OTP  -  POST /api/v1/otp/send
Body: `{"to": "03001234567"}`  (optional: `"brand": "MyShop"`, `"length": 6` (4-8))
Success 200: `{"ok": true, "to": "+9230****567", "expires_in": 300}`

### 2) Verify OTP  -  POST /api/v1/otp/verify
Body: `{"to": "03001234567", "code": "123456"}`
Success 200: `{"ok": true, "verified": true}`
Failure 400: `{"ok": false, "verified": false, "error": "Ghalat OTP (2 koshish baqi)"}`
OTP expires after 300 s and allows 3 wrong tries. Request a new OTP after that.

### 3) Send custom SMS  -  POST /api/v1/sms/send
Body: `{"to": "03001234567", "message": "Your order #45 is shipped"}`   (1-480 chars)
Success 200: `{"ok": true, "id": "ab12...", "status": "gateway state: Pending"}`

### 4) Check your limits  -  GET /api/v1/usage
Returns `{"ok": true, "hourly": {"used": 3, "limit": 20}, "daily": {"used": 10, "limit": 100}}`

## Error codes
- 400 invalid input (bad number, empty message, wrong OTP)
- 401 missing/invalid/revoked API key
- 403 phone disabled, or recipient not in the allowed list
- 429 a limit was reached (per key per hour/day, per phone per day/month, per number per hour, OTP resend gap 60 s). Wait and retry later; do not retry in a tight loop.
- 502 the SMS phone/gateway failed (phone offline, no balance, no signal). Show a friendly "try again later" message.

## Examples
curl:
```
curl -X POST {{BASE}}/api/v1/otp/send \
  -H "Authorization: Bearer $SMS_API_KEY" -H "Content-Type: application/json" \
  -d '{"to":"03001234567"}'
```
Node.js (backend):
```js
const r = await fetch("{{BASE}}/api/v1/otp/verify", {
  method: "POST",
  headers: { "Authorization": `Bearer ${process.env.SMS_API_KEY}`, "Content-Type": "application/json" },
  body: JSON.stringify({ to: phone, code })
});
const data = await r.json();            // data.verified === true  => login/signup allowed
```
Python (backend):
```python
import os, requests
H = {"Authorization": "Bearer " + os.environ["SMS_API_KEY"]}
requests.post("{{BASE}}/api/v1/otp/send", json={"to": phone}, headers=H, timeout=30)
ok = requests.post("{{BASE}}/api/v1/otp/verify", json={"to": phone, "code": code}, headers=H, timeout=30).json().get("verified")
```
PHP (backend):
```php
$ch = curl_init("{{BASE}}/api/v1/otp/send");
curl_setopt_array($ch, [CURLOPT_POST=>1, CURLOPT_RETURNTRANSFER=>1, CURLOPT_TIMEOUT=>30,
  CURLOPT_HTTPHEADER=>["Authorization: Bearer ".getenv("SMS_API_KEY"), "Content-Type: application/json"],
  CURLOPT_POSTFIELDS=>json_encode(["to"=>$phone])]);
$res = json_decode(curl_exec($ch), true);
```
Android app flow: app -> YOUR backend endpoint (e.g. /auth/send-otp) -> this API. The app never sees the key.

## Typical signup/login flow
1. User enters phone -> your backend calls `/otp/send`.
2. User enters the code -> your backend calls `/otp/verify`.
3. If `verified` is true, create the account / issue your own session token.

## Notes for the integrating AI
- Free hosting may "cold start": the first request after a long idle can take 30-60 s. Use a client timeout of at least 60 s and retry once on timeout.
- Respect 429: show "please wait" to the user and do not auto-retry immediately.
- The sender SIM is chosen by the key owner in the admin panel; you cannot choose it in requests.

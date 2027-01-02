# y2k_client User Guide

> Status: English edition of [README.md](README.md) (the Korean edition prevails if they differ) · Last checked 2026-12-29 · Client code 0.1.1 · Phase 1 (paper accounts)

`y2k_client` is Python code that **signs and sends** order and query requests to the Y2K execution desk. It is a single file (`y2k_client/__init__.py`). It does not read or send your strategy code, data or files. You can read it yourself to confirm.

- Your private key exists only in a file on your PC. The server receives only the public key.
- Phase 1 opens **paper accounts** only. The markets are Korean stocks (`equity_kr_stock`) and US stocks (`equity_us_stock`), **long only** (you can sell only what you hold).
- Orders cannot be cancelled yet (planned for phase 2). See "Cancelling orders" below.

| Address | What it is for |
|---|---|
| `https://api.y2k-inv.com` | The execution desk. Your code sends orders and queries here (first argument of `Client`, environment variable `Y2K_DESK_URL`) |
| [https://dash.y2k-inv.com](https://dash.y2k-inv.com) | The dashboard. View your account in a browser (section 4, "Viewing the dashboard") |

## 1. Installation

Requirements: Python 3.9 or later and `cryptography` (for signing). Everything else is in the standard library.

```bash
pip install https://github.com/y2k-investment/y2k-client-python/archive/refs/heads/develop.zip
```

This also installs `cryptography`. Then use `from y2k_client import Client, generate_key`. The code is public at [github.com/y2k-investment/y2k-client-python](https://github.com/y2k-investment/y2k-client-python). You can also skip the install and just put the `y2k_client` folder inside your project (then install `cryptography` yourself).

## 2. Creating a key

```python
from y2k_client import generate_key

public_key = generate_key("y2k_key.pem")   # only once, the first time
```

- This creates the private key (Ed25519, PEM) in `y2k_key.pem` and returns the public key (base64).
- The file is created with **owner-only read and write permission (0600)**.
- **If a file with the same name already exists, it is not overwritten and `FileExistsError` is raised.** This keeps you from losing a key.
- The key number (`key_id`) is derived from the public key (`k_` + the first 24 characters of its sha256). You can see it with `Client(...).key_id`.

## 3. Applying and waiting for approval

```python
from y2k_client import Client

c = Client("https://api.y2k-inv.com", key_file="y2k_key.pem", lang="en")
r = c.apply(client_name="Example Research", contact="me@example.com", market_type="equity_kr_stock",
            requested_symbols=["005930", "000660"], requested_cash=10_000_000, note="paper test")
print(r["status"], r["account_id"])        # pending CL_XXXXXXXX
```

- Put **the email you will use to log in to the dashboard** in `contact`.
- `client_name`, `contact` and `market_type` are required. `requested_symbols`, `requested_cash` and `note` state what you would like; the actual values are set at approval.
- The application is signed with that key. The response is `202` with `status: pending` and an `account_id`. **Write this number down.**
- Paper accounts also need an administrator's approval before you can order. Orders and queries sent before approval return `ACCOUNT_PENDING`; if the application is rejected they return `ACCOUNT_REJECTED`.
- If you did not get the response (network drop), call `apply()` **again with the same key**. It returns the same `account_id` (no second application is made, and the first application's details stand). A rejected or revoked key returns `BAD_REQUEST`; apply with a new key then.
- Right after approval, `UNAVAILABLE` is returned while the account is being opened (this can take up to a few minutes). Call `account()` again every 10 to 30 seconds and start ordering once it answers. Wait for approval (`ACCOUNT_PENDING`) the same way: limit the wait by time (for example, 10 minutes), not by number of tries.

## 4. Orders and queries

After approval, create the client with your account number.

```python
c = Client("https://api.y2k-inv.com", key_file="y2k_key.pem", account_id="CL_XXXXXXXX", lang="en")

c.buy("005930", 10)                      # market buy
c.buy("005930", 10, price=70000)         # limit buy (tif="day", expires at that day's regular close)
c.buy("005930", 10, price=70000, tif="gtc")  # limit, good till cancelled
c.sell("005930", 5, price=72000)         # limit sell (only what you hold)
c.close("005930")                        # close the full sellable quantity (market)
c.close("005930", qty=3)                 # close part of it (market)

c.account()          # status, cash, available cash, equity, halt reason, limits (risk)
c.positions()        # [{symbol, qty, avg_price}]
c.orders()           # all orders; c.orders(open_only=True) for unfinished ones only
c.get_order("o_…")   # one order
c.fills()            # [{order_id, symbol, side, qty, price, fee, ts}]
```

- Orders are answered with **`202` and `status: received`**. That means the order was received, not that it was filled. Check the result with `orders()` and `fills()`.
- Order statuses: `received` → `accepted` (working) → `partially_filled` → `filled`, or `rejected` (`reason` holds the error code), `cancelled` (withdrawn), `unknown` (result not known).
- Quantities are **whole shares**. Do not pass `price` for a market order. Market orders accept only `day` as the time in force.
- Market orders are accepted **only during regular hours** (Korea: weekdays 09:00–15:30 KST; US: weekdays 09:30–16:00 New York time). A market order sent on a holiday or outside these hours is refused with `MARKET_CLOSED`. Korea opens at 10:00 on the first trading day of the year, and the US closes early on early-close days. Limit orders are accepted outside regular hours too.
- Limit prices must be a multiple of the **tick size**.
  - Korea: below KRW 2,000: 1 · below 5,000: 5 · below 20,000: 10 · below 50,000: 50 · below 200,000: 100 · below 500,000: 500 · above that: 1,000
  - US: 0.01 at $1 or more · 0.0001 below $1
- With `lang="en"`, error messages and the explanations in `detail` come in English (the codes are the same). The default is Korean.
- **There is no function for the current price.** Take the prices you need for sizing and limit prices from your own data source. When an order arrives, the desk checks the limits and the limit-price band again using its own current price.
- Paper trading costs: a fee of 0.015% (1.5 bp) of the traded amount on both buys and sells, plus a 0.20% transaction tax on sales of Korean stocks. Market orders fill 0.05% (5 bp) worse than the current price. Each fill shows its `price` and `fee` in `fills()`.

### Viewing the dashboard

- Once you are approved, the operator opens dashboard viewing for the email you gave when applying. If you log in before that, it says you have no access. If that continues after approval, ask the operator.
- Go to [https://dash.y2k-inv.com](https://dash.y2k-inv.com), enter that email, and log in with the code sent to it. There is no password.
- Go to "계좌" (Accounts) → "모의" (Paper) tab and choose your account to see the equity curve, holdings, open orders and recent fills (up to 50). You see only the accounts opened to you. The equity curve appears once 2 days of records have built up. "현황" (Overview) and "성과" (Performance) are for real accounts, so they are empty.
- It is view only. Orders are placed only from code, and the screen may lag a little, so base order decisions on `account()` · `orders()`.
- The dashboard screens are in Korean.

### Avoiding duplicate orders (client_request_id)

- Every order and close carries a `client_request_id` (letters, digits and `_ . : -`, 1 to 64 characters). If you do not give one, the client code creates one.
- **For the same number within 24 hours, the server returns the first response unchanged** (`replayed: true`). This includes error responses.
- Therefore:
  - **If the network drops and you do not know the result** (a timeout, for example), send again **with the same number**. You will not buy twice.
  - The server does not remember `RATE_LIMITED`, `UNAVAILABLE` or `INTERNAL`, so you may send again with the same number. These three are the only codes whose exception has `retryable` set to true.
  - To correct and resend an order that got **any other error** (such as `MARKET_CLOSED` or `INSUFFICIENT_FUNDS`), use a **new number**. With the same number you get the first error back.

```python
import uuid
crid = uuid.uuid4().hex
try:
    c.buy("005930", 10, client_request_id=crid)
except OSError:                                  # timeout or lost connection (result unknown)
    c.buy("005930", 10, client_request_id=crid)   # same number: does not buy twice
```

### Cancelling orders

Phase 1 has no cancellation. The client code has no cancel function, and the server's cancel path returns `NOT_SUPPORTED`. A working limit order ends when it is filled, when its time in force expires, or when the account is disconnected. Please keep this in mind before placing a limit order.

## 5. Return codes and errors

A successful response is `{"ok": true, ...}`. On failure the client code raises an exception with `code` (fixed, use it for branching), `message` (text for people), `detail` (the numbers behind it), `request_id`, `retryable` and `http_status`. **Branch on `code`.** Messages may change; codes do not (new ones may be added).

| Code | HTTP | Exception | Meaning | What to do |
|---|---|---|---|---|
| `AUTH_MISSING` | 401 | AuthError | Authentication headers missing | Check that you are sending through the client code |
| `AUTH_INVALID` | 401 | AuthError | Unknown key | Check the key file and account number |
| `SIGNATURE_INVALID` | 401 | AuthError | Signature does not match (including a replayed request) | Do not resend; find the cause |
| `TIMESTAMP_SKEW` | 401 | AuthError | PC clock differs from the server by more than 30 seconds | Correct the PC clock, then try again |
| `AUTH_REVOKED` | 401 | AuthError | Revoked key | Request reconnection with a new key (section 6) |
| `ACCOUNT_NOT_FOUND` | 404 | AccountError | No such account (or not this key's account) | Check the account number |
| `ACCOUNT_PENDING` | 403 | AccountError | Waiting for approval | Wait for approval |
| `ACCOUNT_REJECTED` | 403 | AccountError | Application rejected | Contact us |
| `ACCOUNT_DISCONNECTED` | 403 | AccountError | Disconnected (positions are kept) | Request reconnection (section 6) |
| `ACCOUNT_HALTED` | 423 | AccountError | Account halted, no new orders (`detail.reason`) | Contact us; only the operator can resume it |
| `BAD_REQUEST` | 400 | OrderError | The request is wrong (`detail.why`) | Correct it and use a new number |
| `INVALID_QTY` | 400 | OrderError | Wrong quantity, or more than the sellable quantity | Correct it and use a new number |
| `INVALID_PRICE` | 400 | OrderError | Not a multiple of the tick size (`detail.tick`) | Match the tick and use a new number |
| `PRICE_OUT_OF_BAND` | 400 | OrderError | Limit price outside the band around the current price | Move it inside the band and use a new number |
| `SYMBOL_NOT_ALLOWED` | 403 | OrderError | Symbol not allowed | See `account()["risk"]` for allowed symbols |
| `NOT_SUPPORTED` | 422 | OrderError | Not supported (short selling, cancelling, live accounts, other markets, etc.) | Do not send it |
| `MARKET_CLOSED` | 409 | OrderError | Outside market hours (market order) | Use a new number during market hours, or a limit order |
| `RISK_ORDER_QTY` | 422 | RiskError | Over the per-order quantity limit | Split it |
| `RISK_EXPOSURE` | 422 | RiskError | Over the symbol or account notional limit (`detail.scope`) | Reduce it |
| `INSUFFICIENT_FUNDS` | 422 | RiskError | Not enough available cash | Reduce it |
| `RISK_DAILY_LOSS` | 423 | RiskError | Daily loss limit reached, account halted | Contact us; only the operator can resume it |
| `ORDER_ALREADY_LIVE` | 409 | RiskError | The symbol already has the maximum number of unfinished orders | Wait for them to finish |
| `ORDER_NOT_FOUND` | 404 | OrderError | No such order | Check the order number |
| `ORDER_ALREADY_DONE` | 409 | OrderError | The order has already finished | — |
| `RATE_LIMITED` | 429 | RateLimited | Too many requests | Same number after `detail.retry_after` seconds |
| `UNAVAILABLE` | 503 | ServerError | Temporarily unavailable | Same number after a short wait |
| `INTERNAL` | 500 | ServerError | Server error | Same number after a short wait; contact us if it continues |
| `BROKER_ERROR` | 502 | ServerError | Rejected by the broker (`detail.why`) | Contact us |
| `RESULT_UNKNOWN` | 202 | ServerError | Result not known, account halted | **Never resend**; contact us |

- The `reason` of a rejected order in `orders()` holds the same codes (for example `INSUFFICIENT_FUNDS`, `MARKET_CLOSED`, `BROKER_ERROR`).
- Every error has a `request_id`. Please include it when you contact us.

## 6. Disconnecting and reconnecting

- The administrator disconnects an account (ask the operator if you want to disconnect). When that happens:
  - The account's key is **revoked**. Requests with the old key fail with `AUTH_REVOKED`. A new key that has requested reconnection gets `ACCOUNT_DISCONNECTED` until it is approved.
  - Working orders are withdrawn.
  - **Positions are kept as they are.** They are closed only on your instruction.
- Reconnecting needs a request with a **new key** and a new approval. The old key cannot be used.

```python
generate_key("y2k_key2.pem")                                  # new key (new file name)
c = Client("https://api.y2k-inv.com", key_file="y2k_key2.pem", account_id="CL_XXXXXXXX", lang="en")
c.reconnect()                                                 # → status: pending, wait for approval
```

- If the account is not disconnected, or the key was already used, `reconnect()` returns `ACCOUNT_NOT_FOUND` (we do not reveal whether an account exists). Send it again with a new key file.

## 7. Limits

Each account's limits are set at approval. **Check the current values with `account()["risk"]` and stay within them before you order.**

| Limit | Field | If exceeded |
|---|---|---|
| Allowed symbols | `allowed_symbols` | `SYMBOL_NOT_ALLOWED` |
| Maximum quantity per order | `max_order_qty` | `RISK_ORDER_QTY` |
| Symbol notional (position + unfinished buys + this order) | `max_symbol_notional` | `RISK_EXPOSURE` (`scope: symbol`) |
| Total account notional | `max_gross_notional` | `RISK_EXPOSURE` (`scope: gross`) |
| Daily loss (from the day's first valuation) | `daily_loss_limit` | `RISK_DAILY_LOSS` → account halted |
| Limit-price band (current price ±%) | `price_band_pct` | `PRICE_OUT_OF_BAND` |
| Unfinished orders per symbol | `max_live_orders_per_symbol` | `ORDER_ALREADY_LIVE` |

- A buy needs available cash of `quantity × price (the limit price, or the current price for a market order) × (1 + fee)`. Money tied up in unfinished buys is already taken out of available cash.
- Orders that **reduce** exposure (sales within your position, closes) are not checked for cash or exposure.
- Sales within your position and closes are not subject to `allowed_symbols` or `max_order_qty` either. A symbol that was removed from the allowed list, or a position larger than `max_order_qty`, is closed in full with one `close()`, and the order is not split. Both limits still apply to new buys and to sales beyond your position.
- If a limit is lowered or a symbol is removed from the allowed list before a received order goes out, that order ends as `rejected` with `reason` `RISK_ORDER_QTY` or `SYMBOL_NOT_ALLOWED`. The cash it tied up is released.
- **Reaching the daily loss limit halts the account.** After that everything, including closes, is blocked with `ACCOUNT_HALTED`. Only the operator can resume it, so please contact us.
- Ask the operator if you want a limit changed. Changes are kept in the audit log.
- The number of requests is limited too. Above the limit you get `RATE_LIMITED` (429); send again after `detail.retry_after` seconds.

| Limit | Sustained | Burst | What is counted |
|---|---|---|---|
| Per key | 5 per second | 20 | Requests with a valid signature |
| Per address (IP), applications | 5 per second | 20 | Applications and reconnections (counted together for one address, even with new keys) |
| Per address (IP) | 20 per second | 60 | Every request received |

- "Burst" is how many you can send at once after a pause. Once used up, it refills at the sustained rate (5 per second for a key).
- Checking results (`orders()`, `fills()`, `account()`) once every few seconds is enough. Do not call them several times a second.
- The counts start over when the server restarts.

## 8. Looking after your key

- **Do not give the private key file (`.pem`) to anyone, print it, paste it into chat, email or issues, or commit it to git.** Add `*.pem` to `.gitignore`.
- If you think the key has leaked, tell the operator at once so the account can be disconnected. Then reconnect with a new key.
- Leave the key file at permission 0600. Do not keep copies in several places.
- If you delete the key file, you can no longer order with that key. In that case, too, reconnect with a new key.
- The operator never asks for your private key. Anyone who asks for it is an impostor.

## 9. Signing (only if you implement it yourself)

You do not need this if you use the client code. Follow it only if you send requests directly from another language.

- Text to sign: `"{timestamp}\n{nonce}\n{METHOD}\n{path?query}\n{sha256(body) hex}"` (with no body, the sha256 of empty bytes)
- Headers: `X-Y2K-Key` (key number), `X-Y2K-Timestamp` (Unix seconds), `X-Y2K-Nonce` (a new random value for every request, 8 to 64 characters), `X-Y2K-Signature` (Ed25519 signature, base64). Add `X-Y2K-Public-Key` (public key, base64) only when applying or reconnecting.
- The time must be within **±30 seconds** of the server. **Never reuse a nonce**: each (key, nonce) pair is accepted only once.
- Paths: `POST /v1/applications` · `POST /v1/accounts/{id}/reconnect` · `GET /v1/accounts/{id}` · `GET …/positions` · `GET …/orders[?status=open]` · `GET …/orders/{order_id}` · `GET …/fills` · `POST …/orders` · `POST …/close`.

## 10. Prompt to paste into an AI assistant

Give the text below to an AI coding assistant as it is, and it can write code that uses this client correctly. Show it the `y2k_client/__init__.py` file as well.

````text
You write Python code that sends orders to the Y2K execution desk. Talk to the desk only through the `y2k_client` module (one file, y2k_client/__init__.py, provided with this prompt).
Do not build HTTP requests or signatures yourself.
At present (phase 1) the desk opens paper accounts only. Orders are filled virtually at real market prices; no real money or shares move. Live accounts are refused with NOT_SUPPORTED.

## What you can use (there is nothing else)
- generate_key(path) -> public key in base64. Creates the private key PEM with permission 0600. If the file exists it raises FileExistsError (never overwrites).
- Client(base_url, *, key_file, account_id=None, timeout=10.0, lang="ko")   (lang="en" gives English error messages)
  - .apply(*, client_name, contact, market_type, requested_symbols=None, requested_cash=None, note="") -> {status: "pending", account_id, key_id}
    market_type is "equity_kr_stock" or "equity_us_stock".
  - .reconnect() -> {status: "pending"}  (asks to reconnect a disconnected account with a new key)
  - .order(symbol, side, qty, *, price=None, tif="day", client_request_id=None) -> {status: "received", order_id}
    side is "buy"/"sell". With price it is a limit order, without it a market order. tif is "day" or "gtc" (market orders: day only).
  - .buy(symbol, qty, **kw) / .sell(symbol, qty, **kw)  (short for order)
  - .close(symbol, qty=None, *, client_request_id=None)  (market close; without qty, the full sellable quantity)
  - .account() -> {account_id, status, market_type, halted, cash, available_cash, equity, day_start_equity, risk}
  - .positions() -> [{symbol, qty, avg_price}]
  - .orders(open_only=False) -> [{order_id, client_request_id, symbol, side, qty, type, price, tif, status, filled_qty, reason, created_at, cancel_requested}]
  - .get_order(order_id) -> one order
  - .fills() -> [{order_id, symbol, side, qty, price, fee, ts}]
- Exceptions: Y2KError (base class; attributes code, message, detail, request_id, retryable, http_status)
  and its subclasses AuthError, AccountError, OrderError, RiskError, RateLimited, ServerError.
- There is no function to cancel an order (phase 1). Do not invent one.
- There is no function for the current price either. Take prices from the data source the researcher gives you (a function, file or argument). If there is none, ask the researcher for one.
  The desk checks again with its own current price, so allow a margin (for example 1%) above the quote when you work out the cost of a market order.
- Paper costs: fee 0.015% (buys and sells), Korean transaction tax on sales 0.20%, market-order slippage 0.05%.

## Rules you must follow
1. Never put the contents of the private key file in output, logs or exception messages. Take the key file path from configuration (such as an environment variable); do not put it in the code or the repository. Add *.pem to .gitignore.
2. Call generate_key only once, when there is no key. Do not write code that deletes or overwrites an existing file.
3. The signing time must be within ±30 seconds of the server. On TIMESTAMP_SKEW, do not keep retrying: tell the user to correct the PC clock, and stop.
4. The client code makes a new nonce for every request. Do not store and resend a request, and do not fix the nonce.
5. Branch only on the exception's code (never on the message text). The only codes with retryable true are RATE_LIMITED, UNAVAILABLE and INTERNAL, covered in rule 6.
6. Create a client_request_id yourself for every order (uuid4().hex) and record it.
   - If a network error or timeout leaves the result unknown, resend with the same client_request_id (it does not buy twice).
   - On RATE_LIMITED, wait detail["retry_after"] seconds and resend with the same number. On UNAVAILABLE or INTERNAL, wait briefly and resend with the same number, only a few times (no endless loop).
     The same goes for queries (account, orders, get_order, positions, fills), not only orders: wait and call again. Do not stop because one query was refused.
   - If the result of apply() is unknown (network error or timeout), call apply() again with the same key, a few times: it returns the same account_id. Do not create a new key.
   - While waiting for approval (ACCOUNT_PENDING), and right after approval until the first account() succeeds (UNAVAILABLE: the account is being opened, up to a few minutes), "a few times" does not apply: call account() again every 10 to 30 seconds with a time limit (for example 10 minutes).
   - When you correct and resend an order that got any other error, use a new client_request_id (the same number returns the first error again).
   - On RESULT_UNKNOWN, never resend. Stop and tell a person.
7. Order only within the limits. Before ordering, check for yourself with account()["risk"] and available_cash:
   only symbols in allowed_symbols · quantity ≤ max_order_qty · symbol notional ≤ max_symbol_notional · total account notional ≤ max_gross_notional ·
   limit price within ±price_band_pct% of the current price · unfinished orders per symbol < max_live_orders_per_symbol ·
   cost of the buy (quantity × price × (1 + fee)) ≤ available_cash. Notional means holdings + unfinished buys + this order. If you get a limit error (RISK_*, INSUFFICIENT_FUNDS, SYMBOL_NOT_ALLOWED), do not repeat the same order.
   If an order is over a limit and the researcher has said it may be reduced, reduce it to fit (max_order_qty, symbol and total notional, available_cash) and send it with a new number. If the researcher has not said so, do not send it: report the reason and the largest quantity that could be sent.
   If one order is refused, give up only that order: record it and carry on with the rest of the task (other symbols, queries). Stop everything only on the stop codes in rules 3, 6 and 12.
8. Long only. Do not sell more than is held (short selling returns NOT_SUPPORTED).
9. Quantities are whole shares. Limit prices must match the tick size.
   Korea (KRW): <2,000: 1 · <5,000: 5 · <20,000: 10 · <50,000: 50 · <200,000: 100 · <500,000: 500 · above that: 1,000. US: ≥$1: 0.01 · <$1: 0.0001.
10. Send market orders only during regular hours (Korea: weekdays 09:00–15:30 KST; US: weekdays 09:30–16:00 New York time). Outside them, use a limit order or wait.
11. The order response "received" is not a fill. Check the result by calling orders() and fills() every few seconds.
    Request limits: 5 per second per key (burst 20), 20 per second per address (burst 60). Leave a gap between requests to stay within them.
12. On ACCOUNT_HALTED, RISK_DAILY_LOSS, ACCOUNT_DISCONNECTED or AUTH_REVOKED, stop ordering and tell a person (it cannot be cleared automatically).

## Example (follow this shape)
```python
import os, time, uuid
from y2k_client import Client, Y2KError, RateLimited

c = Client(os.environ["Y2K_DESK_URL"], key_file=os.environ["Y2K_KEY_FILE"], account_id=os.environ["Y2K_ACCOUNT_ID"], lang="en")
STOP = {"ACCOUNT_HALTED", "RISK_DAILY_LOSS", "ACCOUNT_DISCONNECTED", "AUTH_REVOKED", "RESULT_UNKNOWN", "TIMESTAMP_SKEW"}

def place(symbol, side, qty, price=None, tries=3):
    crid = uuid.uuid4().hex
    for _ in range(tries):
        try:
            return c.order(symbol, side, qty, price=price, client_request_id=crid)
        except RateLimited as e:
            time.sleep(int(e.detail.get("retry_after", 1)))
        except Y2KError as e:
            if e.code in STOP:
                raise SystemExit(f"Stopped: {e.code} {e.message} (request_id={e.request_id})")
            if e.code in ("UNAVAILABLE", "INTERNAL"):
                time.sleep(2)
                continue
            raise                        # order content or limit error: the caller catches it, records it and drops only this order (use a new number if corrected)
        except OSError:                  # network: result unknown, resend with the same number
            time.sleep(2)
    raise RuntimeError("Out of retries")

def ask(fn, *args, tries=5, **kw):       # use this for every query: ask(c.account), ask(c.orders, open_only=True)
    for i in range(tries):
        try:
            return fn(*args, **kw)
        except Y2KError as e:
            if e.code not in ("RATE_LIMITED", "UNAVAILABLE", "INTERNAL") or i == tries - 1:
                raise
            time.sleep(int(e.detail.get("retry_after", 2)))
        except OSError:
            if i == tries - 1:
                raise
            time.sleep(2)
```
````

## 11. Example: 5-day / 20-day golden cross

This code buys on the morning after the 5-day average rises above the 20-day average, and sells on the morning after it falls below. It trades KODEX 200, 1,000,000 won at a time. **It is an example of how to write the code, not investment advice.** It does not mean this rule does better than simply holding.

Prices come from the Toss Securities Open API. Orders go to your **Y2K paper account** (`paper`) or to **your own real Toss Securities account** (`live`). `live` orders go straight to Toss Securities, not through the Y2K desk.

### Preparation

- On the Toss Securities website (WTS), open Settings > Open API, create a key, and add the IP of the PC that will run this code to the allowed IPs. Without it every request is refused. To place orders, the investor-designated exchange must be set to "통합" (integrated).
- Save the key in a file named `toss.json` as `{"client_id": "…", "client_secret": "…"}`. As in section 8, never give this file to anyone or commit it to git.
- Apply for a paper account as in sections 1 to 3. Put `069500` in `requested_symbols`.
- Set the environment variables: `TOSS_KEY_FILE` (path of the file above) and, for the paper account, also `Y2K_DESK_URL` (`https://api.y2k-inv.com`) · `Y2K_KEY_FILE` · `Y2K_ACCOUNT_ID`.

### Code

Download [`examples/en/golden_cross.py`](https://github.com/y2k-investment/y2k-client-python/blob/develop/examples/en/golden_cross.py) (the `examples` folder at github.com/y2k-investment/y2k-client-python). It is the same code as below. Copying from the PDF can break the indentation, so use the file.

```python
"""5-day / 20-day moving average cross. Run once every weekday at 09:05 Korean time.

python golden_cross.py          shows the decision only, no order
python golden_cross.py paper    orders on your Y2K paper account
python golden_cross.py live     orders on your real Toss Securities account (real money)
"""
import gzip
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone

SYMBOL, BUDGET = "069500", 1_000_000   # symbol (KODEX 200) and the amount to buy at a time, in won
SHORT, LONG = 5, 20                    # short and long averages, in days
UNKNOWN = "Order result unknown. Do not run this again; check your orders in the Toss Securities app."


def read_text(reply):
    """Turn a reply into text. Toss Securities may send it compressed."""
    raw = reply.read()
    return (gzip.decompress(raw) if raw[:2] == b"\x1f\x8b" else raw).decode("utf-8", "replace")


def toss(path, token=None, account=None, body=None, **query):
    """One request to Toss Securities. Without a token it issues one."""
    url = "https://openapi.tossinvest.com" + path + ("?" + urllib.parse.urlencode(query) if query else "")
    headers, data = {"User-Agent": "golden-cross-example"}, None
    if token is None:
        data = urllib.parse.urlencode(body).encode()
    else:
        headers["Authorization"] = "Bearer " + token
        if account is not None:
            headers["X-Tossinvest-Account"] = str(account)
        if body is not None:
            headers["Content-Type"], data = "application/json", json.dumps(body).encode()
    with urllib.request.urlopen(urllib.request.Request(url, data=data, headers=headers), timeout=15) as r:
        out = json.loads(read_text(r))
    return out if token is None else out["result"]


def read_signal(token, now, ordering):
    """From closes up to yesterday: (above yesterday, above the day before, last close). None on a holiday."""
    today = now.date().isoformat()
    calendar = toss("/api/v1/market-calendar/KR", token, date=today)
    market = (calendar["today"].get("integrated") or {}).get("regularMarket")
    if not market:
        return None
    if ordering and now.isoformat()[:16] <= market["startTime"][:16]:   # the first trading day of the year opens at 10:00
        sys.exit("The market is not open yet. Run this again after it opens.")
    candles = toss("/api/v1/candles", token, symbol=SYMBOL, interval="1d", count=LONG + 10)["candles"]
    days = sorted((c["timestamp"][:10], float(c["closePrice"])) for c in candles)
    days = [d for d in days if d[0] < today]   # today's bar is not finished, so leave it out
    if len(days) <= LONG or days[-1][0] != calendar["previousBusinessDay"]["date"]:
        sys.exit("Not enough daily bars, or yesterday's bar is missing. Skipping today.")
    closes = [close for _, close in days]

    def average(length, back):
        """average of length days ending back days ago"""
        end = len(closes) - back
        return sum(closes[end - length:end]) / length
    return average(SHORT, 0) > average(LONG, 0), average(SHORT, 1) > average(LONG, 1), closes[-1]


def paper_account():
    """Y2K paper account: (quantity held, any open order, function that orders)"""
    from y2k_client import Client
    desk = Client(os.environ["Y2K_DESK_URL"], key_file=os.environ["Y2K_KEY_FILE"], account_id=os.environ["Y2K_ACCOUNT_ID"])
    held = sum(p["qty"] for p in desk.positions() if p["symbol"] == SYMBOL)
    waiting = any(o["symbol"] == SYMBOL for o in desk.orders(open_only=True))

    def send(side, quantity, number):
        """Market order. If the connection drops, resend once with the same number; it will not buy twice."""
        try:
            return desk.order(SYMBOL, side.lower(), quantity, client_request_id=number)["order_id"]
        except OSError:
            time.sleep(3)
            return desk.order(SYMBOL, side.lower(), quantity, client_request_id=number)["order_id"]
    return held, waiting, send


def live_account(token):
    """Real Toss Securities account: (quantity held, any open order, function that orders)"""
    accounts = [a["accountSeq"] for a in toss("/api/v1/accounts", token) if a["accountType"] == "BROKERAGE"]
    if len(accounts) != 1:
        sys.exit("There is not exactly one stock account. No order sent.")
    account = accounts[0]
    items = toss("/api/v1/holdings", token, account, symbol=SYMBOL)["items"]
    held = int(sum(float(i["quantity"]) for i in items if i["symbol"] == SYMBOL))
    waiting = bool(toss("/api/v1/orders", token, account, status="OPEN", symbol=SYMBOL)["orders"])

    def send(side, quantity, number):
        """Market order. If the reply is lost, resend once with the same number; within 10 minutes it does not become a new order."""
        body = {"clientOrderId": number, "symbol": SYMBOL, "side": side, "orderType": "MARKET",
                "timeInForce": "DAY", "quantity": str(quantity)}
        for _ in range(2):
            try:
                return toss("/api/v1/orders", token, account, body)["orderId"]
            except urllib.error.HTTPError as e:
                if e.code >= 500:
                    sys.exit(UNKNOWN)
                raise                          # 4xx means refused: no order was placed
            except (OSError, ValueError):
                time.sleep(3)
        sys.exit(UNKNOWN)
    return held, waiting, send


def main(mode, now):
    """Decide, order if needed, and return one line of result."""
    if mode not in ("", "paper", "live"):
        return "Only paper or live can be used"
    if mode and not "09:01" <= now.strftime("%H:%M") <= "15:20":
        return "Outside market hours"
    with open(os.environ["TOSS_KEY_FILE"], encoding="utf-8") as f:
        key = json.load(f)
    token = toss("/oauth2/token", body={"grant_type": "client_credentials", "client_id": key["client_id"],
                                        "client_secret": key["client_secret"]})["access_token"]
    signal = read_signal(token, now, bool(mode))
    if signal is None:
        return "The market is closed today"
    above, was_above, price = signal
    if not mode:
        return ("Golden cross: a day to buy" if above and not was_above else
                "Above the average: keep it if you hold it" if above else "Below the average: sell it if you hold it")
    held, waiting, send = paper_account() if mode == "paper" else live_account(token)
    if waiting:
        return "An earlier order is still open"
    if above and not was_above and held == 0:
        side, quantity = "BUY", int(BUDGET // price)
    elif not above and held > 0:               # sells below the average even if a day was missed
        side, quantity = "SELL", held
    else:
        return "Nothing to do"
    if quantity < 1:
        return "BUDGET is less than the price of one share"
    order_id = send(side, quantity, f"gc-{now:%Y%m%d}-{side}")
    return f"Order sent: {side} {quantity} ({order_id})"


if __name__ == "__main__":
    try:
        print(main(sys.argv[1] if len(sys.argv) > 1 else "", datetime.now(timezone(timedelta(hours=9)))))
    except urllib.error.HTTPError as e:
        sys.exit(f"Toss Securities refused: HTTP {e.code} {read_text(e)[:300]}")
```

### Order of running

| Step | Command | What it does |
|---|---|---|
| 1 | `python golden_cross.py` | Shows today's decision without ordering |
| 2 | `python golden_cross.py paper` | Orders on the Y2K paper account. Run it for a few weeks |
| 3 | `python golden_cross.py live` | Orders on the real Toss Securities account. **Real money is spent** |

- Run it once every weekday at 09:05 Korean time. Register it in Task Scheduler on Windows or cron on Linux. The PC must be on. The first trading day of the year opens at 10:00, so on that day run it once yourself at 10:05.
- Test it on past data first. Include fees and taxes, and compare with simply holding.
- Toss Securities has no paper trading. Start `live` with a small `BUDGET`.
- `live` sells **all** of this symbol held in that account. Do not use it on a symbol you also hold for other reasons.
- A market buy may reserve cash at the daily upper limit price, so you may need 30% more cash than `BUDGET`.
- One Toss Securities key has only one token. If another program uses the same key, they cut each other off.
- "Order sent" means accepted, not filled. Check fills with `orders()` for paper, and in the Toss Securities app for real orders.
- To change the rule, edit `SYMBOL` · `BUDGET` · `SHORT` · `LONG`. With `SHORT = 1` it trades when the close crosses the 20-day average. This code is for Korean stocks.

## See also

- Client code: [`y2k_client/__init__.py`](y2k_client/__init__.py)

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

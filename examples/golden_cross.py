"""5일 · 20일 평균선 교차 매매. 평일 아침 9시 5분에 하루 한 번 실행합니다.

python golden_cross.py          주문 없이 판단만 봅니다
python golden_cross.py paper    Y2K 모의 계좌에 주문합니다
python golden_cross.py live     토스증권 실제 계좌에 주문합니다(실제 돈)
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

SYMBOL, BUDGET = "069500", 1_000_000   # 종목(KODEX 200) · 한 번에 살 금액(원)
SHORT, LONG = 5, 20                    # 짧은 평균 · 긴 평균(일)
UNKNOWN = "주문 결과를 모릅니다. 다시 실행하지 말고 토스증권 앱에서 주문 내역을 확인하십시오."


def read_text(reply):
    """답을 글로 바꿉니다. 토스증권은 압축해서 보내기도 합니다."""
    raw = reply.read()
    return (gzip.decompress(raw) if raw[:2] == b"\x1f\x8b" else raw).decode("utf-8", "replace")


def toss(path, token=None, account=None, body=None, **query):
    """토스증권에 요청 한 번. token 이 없으면 토큰 발급입니다."""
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
    """어제까지의 종가로 (어제 위였나, 그제 위였나, 어제 종가). 휴장이면 None."""
    today = now.date().isoformat()
    calendar = toss("/api/v1/market-calendar/KR", token, date=today)
    market = (calendar["today"].get("integrated") or {}).get("regularMarket")
    if not market:
        return None
    if ordering and now.isoformat()[:16] <= market["startTime"][:16]:   # 새해 첫 거래일은 10시에 엽니다
        sys.exit("아직 장이 열리지 않았습니다. 장이 열린 뒤 다시 실행하십시오.")
    candles = toss("/api/v1/candles", token, symbol=SYMBOL, interval="1d", count=LONG + 10)["candles"]
    days = sorted((c["timestamp"][:10], float(c["closePrice"])) for c in candles)
    days = [d for d in days if d[0] < today]   # 오늘 봉은 아직 안 끝났으므로 뺍니다
    if len(days) <= LONG or days[-1][0] != calendar["previousBusinessDay"]["date"]:
        sys.exit("일봉이 모자라거나 어제 봉이 없습니다. 오늘은 쉽니다.")
    closes = [close for _, close in days]

    def average(length, back):
        """back 일 전에 끝나는 length 일 평균"""
        end = len(closes) - back
        return sum(closes[end - length:end]) / length
    return average(SHORT, 0) > average(LONG, 0), average(SHORT, 1) > average(LONG, 1), closes[-1]


def paper_account():
    """Y2K 모의 계좌: (보유 수량, 안 끝난 주문이 있나, 주문 함수)"""
    from y2k_client import Client
    desk = Client(os.environ["Y2K_DESK_URL"], key_file=os.environ["Y2K_KEY_FILE"], account_id=os.environ["Y2K_ACCOUNT_ID"])
    held = sum(p["qty"] for p in desk.positions() if p["symbol"] == SYMBOL)
    waiting = any(o["symbol"] == SYMBOL for o in desk.orders(open_only=True))

    def send(side, quantity, number):
        """시장가 주문. 연결이 끊기면 같은 번호로 한 번 더 — 두 번 사지 않습니다."""
        try:
            return desk.order(SYMBOL, side.lower(), quantity, client_request_id=number)["order_id"]
        except OSError:
            time.sleep(3)
            return desk.order(SYMBOL, side.lower(), quantity, client_request_id=number)["order_id"]
    return held, waiting, send


def live_account(token):
    """토스증권 실제 계좌: (보유 수량, 안 끝난 주문이 있나, 주문 함수)"""
    accounts = [a["accountSeq"] for a in toss("/api/v1/accounts", token) if a["accountType"] == "BROKERAGE"]
    if len(accounts) != 1:
        sys.exit("주식 계좌가 하나가 아닙니다. 주문하지 않습니다.")
    account = accounts[0]
    items = toss("/api/v1/holdings", token, account, symbol=SYMBOL)["items"]
    held = int(sum(float(i["quantity"]) for i in items if i["symbol"] == SYMBOL))
    waiting = bool(toss("/api/v1/orders", token, account, status="OPEN", symbol=SYMBOL)["orders"])

    def send(side, quantity, number):
        """시장가 주문. 답이 끊기면 같은 번호로 한 번 더 — 10분 안의 같은 번호는 새 주문이 되지 않습니다."""
        body = {"clientOrderId": number, "symbol": SYMBOL, "side": side, "orderType": "MARKET",
                "timeInForce": "DAY", "quantity": str(quantity)}
        for _ in range(2):
            try:
                return toss("/api/v1/orders", token, account, body)["orderId"]
            except urllib.error.HTTPError as e:
                if e.code >= 500:
                    sys.exit(UNKNOWN)
                raise                          # 4xx 는 거부 — 주문이 나가지 않았습니다
            except (OSError, ValueError):
                time.sleep(3)
        sys.exit(UNKNOWN)
    return held, waiting, send


def main(mode, now):
    """판단 → 필요하면 주문. 결과를 한 줄로 돌려줍니다."""
    if mode not in ("", "paper", "live"):
        return "paper 또는 live 만 쓸 수 있습니다"
    if mode and not "09:01" <= now.strftime("%H:%M") <= "15:20":
        return "장 시간이 아닙니다"
    with open(os.environ["TOSS_KEY_FILE"], encoding="utf-8") as f:
        key = json.load(f)
    token = toss("/oauth2/token", body={"grant_type": "client_credentials", "client_id": key["client_id"],
                                        "client_secret": key["client_secret"]})["access_token"]
    signal = read_signal(token, now, bool(mode))
    if signal is None:
        return "오늘은 휴장입니다"
    above, was_above, price = signal
    if not mode:
        return ("골든크로스: 사는 날입니다" if above and not was_above else
                "평균선 위: 들고 있으면 유지합니다" if above else "평균선 아래: 들고 있으면 팝니다")
    held, waiting, send = paper_account() if mode == "paper" else live_account(token)
    if waiting:
        return "앞 주문이 아직 안 끝났습니다"
    if above and not was_above and held == 0:
        side, quantity = "BUY", int(BUDGET // price)
    elif not above and held > 0:               # 하루 놓쳤어도 평균선 아래면 팝니다
        side, quantity = "SELL", held
    else:
        return "할 일이 없습니다"
    if quantity < 1:
        return "BUDGET 이 한 주 값보다 작습니다"
    order_id = send(side, quantity, f"gc-{now:%Y%m%d}-{side}")
    return f"주문을 보냈습니다: {side} {quantity} ({order_id})"


if __name__ == "__main__":
    try:
        print(main(sys.argv[1] if len(sys.argv) > 1 else "", datetime.now(timezone(timedelta(hours=9)))))
    except urllib.error.HTTPError as e:
        sys.exit(f"토스증권이 거절했습니다: HTTP {e.code} {read_text(e)[:300]}")

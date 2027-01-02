# y2k_client 사용 설명서

> 상태: 정본 · 마지막 확인 2026-12-29 · 이식 코드 0.1.1 · 1단계(모의 계좌)

`y2k_client` 는 Y2K 체결 창구에 주문 · 조회 요청을 **서명해 보내는** 파이썬 코드입니다. 파일 하나(`y2k_client/__init__.py`)가 전부이며, 전략 코드 · 데이터 · 파일을 읽거나 보내지 않습니다. 직접 읽어 확인하실 수 있습니다.

- 비밀키는 고객 PC 의 파일에만 있습니다. 서버에는 공개키만 갑니다.
- 1단계는 **모의 계좌**만 엽니다. 시장은 국내 주식(`equity_kr_stock`) · 미국 주식(`equity_us_stock`)이며, **롱만**(보유 안에서만 매도) 받습니다.
- 주문 취소는 아직 없습니다(2단계). 아래 «주문 취소» 를 보십시오.

| 주소 | 쓰는 곳 |
|---|---|
| `https://api.y2k-inv.com` | 체결 창구. 코드가 주문 · 조회를 보내는 곳(`Client` 의 첫 인자, 환경 변수 `Y2K_DESK_URL`) |
| [https://dash.y2k-inv.com](https://dash.y2k-inv.com) | 대시보드. 브라우저로 계좌를 보는 곳(4절 «대시보드에서 보기») |

## 1. 설치

필요한 것: Python 3.9 이상, `cryptography`(서명). 나머지는 표준 라이브러리만 씁니다.

```bash
pip install https://github.com/y2k-investment/y2k-client-python/archive/refs/heads/develop.zip
```

`cryptography` 도 함께 설치됩니다. 그 뒤 `from y2k_client import Client, generate_key` 로 씁니다. 코드는 [github.com/y2k-investment/y2k-client-python](https://github.com/y2k-investment/y2k-client-python) 에 공개되어 있습니다. 설치하지 않고 `y2k_client` 폴더만 프로젝트 안에 두어도 됩니다(그때는 `cryptography` 를 따로 설치합니다).

## 2. 키 만들기

```python
from y2k_client import generate_key

public_key = generate_key("y2k_key.pem")   # 처음 한 번만
```

- 비밀키(Ed25519, PEM)를 `y2k_key.pem` 에 만들고 공개키(base64)를 돌려줍니다.
- 파일은 **소유자만 읽고 쓰는 권한(0600)** 으로 만들어집니다.
- **같은 이름의 파일이 이미 있으면 덮어쓰지 않고 `FileExistsError` 를 냅니다.** 키를 잃지 않게 하려는 것입니다.
- 키 번호(`key_id`)는 공개키에서 정해집니다(`k_` + 공개키 sha256 앞 24자리). `Client(...).key_id` 로 볼 수 있습니다.

## 3. 신청 → 승인 대기

```python
from y2k_client import Client

c = Client("https://api.y2k-inv.com", key_file="y2k_key.pem")
r = c.apply(client_name="홍길동 리서치", contact="me@example.com", market_type="equity_kr_stock",
            requested_symbols=["005930", "000660"], requested_cash=10_000_000, note="모의 시험")
print(r["status"], r["account_id"])        # pending CL_XXXXXXXX
```

- `contact` 에는 **대시보드에 로그인할 이메일**을 적으십시오.
- `client_name` · `contact` · `market_type` 은 반드시 줍니다. `requested_symbols` · `requested_cash` · `note` 는 바라는 바를 적는 칸이며, 실제 값은 승인할 때 정해집니다.
- 신청은 그 키로 서명해 보냅니다. 응답은 `202` · `status: pending` 이며 `account_id` 를 줍니다. **이 번호를 적어 두십시오.**
- 모의 계좌도 관리자 승인이 있어야 주문할 수 있습니다. 승인 전에 주문 · 조회를 보내면 `ACCOUNT_PENDING`, 거절되면 `ACCOUNT_REJECTED` 입니다.
- 신청 응답을 못 받았으면(네트워크 끊김) **같은 키로 `apply()` 를 다시** 부르십시오. 같은 `account_id` 를 돌려줍니다(신청이 두 번 들어가지 않고, 내용은 처음 신청 그대로입니다). 거절되었거나 폐기된 키는 `BAD_REQUEST` 이며, 그때는 새 키로 신청합니다.
- 승인 직후 계좌를 여는 동안(몇 분까지 걸릴 수 있습니다) `UNAVAILABLE` 이 납니다. 10~30초 간격으로 `account()` 를 다시 보다가 응답이 오면 주문하십시오. 승인을 기다릴 때(`ACCOUNT_PENDING`)도 같은 방식으로, 횟수가 아니라 시간 상한(예: 10분)을 두고 기다리십시오.

## 4. 주문 · 조회

승인 뒤에는 계좌 번호를 넣어 만듭니다.

```python
c = Client("https://api.y2k-inv.com", key_file="y2k_key.pem", account_id="CL_XXXXXXXX")

c.buy("005930", 10)                      # 시장가 매수
c.buy("005930", 10, price=70000)         # 지정가 매수(tif="day", 그날 정규장 마감에 만료)
c.buy("005930", 10, price=70000, tif="gtc")  # 지정가, 취소 전까지
c.sell("005930", 5, price=72000)         # 지정가 매도(보유 안에서만)
c.close("005930")                        # 매도가능 전량 청산(시장가)
c.close("005930", qty=3)                 # 일부 청산(시장가)

c.account()          # 상태 · 현금 · 주문가능 현금 · 평가 · 정지 사유 · 한도(risk)
c.positions()        # [{symbol, qty, avg_price}]
c.orders()           # 주문 전부, c.orders(open_only=True) 는 안 끝난 것만
c.get_order("o_…")   # 주문 한 건
c.fills()            # [{order_id, symbol, side, qty, price, fee, ts}]
```

- 주문은 **`202` · `status: received`** 로 받습니다. 받았다는 뜻이지 체결됐다는 뜻이 아닙니다. 결과는 `orders()` · `fills()` 로 봅니다.
- 주문 상태: `received`(받음) → `accepted`(걸림) → `partially_filled` → `filled`, 또는 `rejected`(거부, `reason` 에 오류 코드) · `cancelled`(거둠) · `unknown`(결과 모름).
- 수량은 **정수(주)** 입니다. 시장가에는 `price` 를 주지 않습니다. 시장가의 유효 기간은 `day` 만 됩니다.
- 시장가는 **정규장에만** 받습니다(국내 평일 09:00~15:30 KST, 미국 평일 09:30~16:00 뉴욕 시각). 휴장일과 장 밖에 낸 시장가는 `MARKET_CLOSED` 로 거절됩니다. 한국은 새해 첫 거래일에 10:00 에 열고, 미국은 조기 폐장 날에 일찍 닫습니다. 지정가는 장 밖에도 받습니다.
- 지정가는 **호가 단위**에 맞아야 합니다.
  - 국내: 2천 원 미만 1원 · 5천 원 미만 5원 · 2만 원 미만 10원 · 5만 원 미만 50원 · 20만 원 미만 100원 · 50만 원 미만 500원 · 그 이상 1,000원
  - 미국: 1달러 이상 0.01 · 미만 0.0001
- `lang="en"` 으로 만들면 오류 문구와 `detail` 의 설명이 영어로 옵니다(코드는 같습니다).
- **현재가를 조회하는 함수는 없습니다.** 주문 수량 · 지정가를 정할 시세는 리서처가 쓰는 시세원에서 가져오십시오. 창구는 받을 때 자기 현재가로 한도 · 지정가 폭을 다시 검사합니다.
- 모의 체결 비용: 수수료는 사고팔 때 모두 체결 금액의 0.015%(1.5bp), 국내 주식 매도는 거래세 0.20% 를 더합니다. 시장가는 현재가보다 0.05%(5bp) 불리하게 체결됩니다. 체결마다 `fills()` 의 `price` · `fee` 에 찍힙니다.

### 대시보드에서 보기

- 승인되면 운영자가 신청 때 적은 이메일에 대시보드 보기 권한을 엽니다. 그 전에 로그인하면 접근 권한이 없다고 나옵니다. 승인 뒤에도 그러면 운영자에게 요청하십시오.
- [https://dash.y2k-inv.com](https://dash.y2k-inv.com) 에서 그 이메일을 넣고, 메일로 받은 인증 코드로 로그인합니다. 비밀번호는 없습니다.
- «계좌» → «모의» 탭에서 자기 계좌를 고르면 수익 곡선 · 보유 · 미체결 · 최근 체결(50건까지)이 나옵니다. 권한이 열린 계좌만 보입니다. 수익 곡선은 기록이 2일 이상 쌓여야 나옵니다. «현황» · «성과» 는 실전 계좌용이라 비어 있습니다.
- 보기만 됩니다. 주문은 코드로만 내며, 화면은 조금 늦게 바뀔 수 있으니 주문 판단은 `account()` · `orders()` 로 하십시오.
- 대시보드 화면은 한국어입니다.

### 같은 주문을 두 번 사지 않게 (client_request_id)

- 주문 · 청산마다 `client_request_id`(영숫자 · `_ . : -`, 1~64자)가 붙습니다. 주지 않으면 이식 코드가 새로 만듭니다.
- 서버는 **24시간 안의 같은 번호에는 처음 응답을 그대로** 돌려줍니다(`replayed: true`). 오류 응답도 그대로입니다.
- 그래서:
  - **네트워크가 끊겨 결과를 모를 때**(타임아웃 등)는 **같은 번호로** 다시 보냅니다. 두 번 사지 않습니다.
  - `RATE_LIMITED` · `UNAVAILABLE` · `INTERNAL` 은 서버가 기억하지 않으므로 같은 번호로 다시 보내도 됩니다. 예외의 `retryable` 이 참인 코드가 이 셋입니다.
  - **그 밖의 오류**(예: `MARKET_CLOSED`, `INSUFFICIENT_FUNDS`)를 받은 주문을 고쳐 다시 내려면 **새 번호**로 보냅니다. 같은 번호면 처음 오류가 그대로 돌아옵니다.

```python
import uuid
crid = uuid.uuid4().hex
try:
    c.buy("005930", 10, client_request_id=crid)
except OSError:                                  # 타임아웃 · 연결 끊김(결과 모름)
    c.buy("005930", 10, client_request_id=crid)   # 같은 번호 — 두 번 사지 않음
```

### 주문 취소

1단계에는 취소가 없습니다. 이식 코드에 취소 함수가 없고, 서버의 취소 경로는 `NOT_SUPPORTED` 를 돌려줍니다. 걸어 둔 지정가는 체결되거나, 유효 기간이 끝나거나, 연동을 끊을 때 거둬집니다. 지정가를 걸기 전에 이 점을 생각해 주십시오.

## 5. 반환 코드 · 오류

성공 응답은 `{"ok": true, ...}` 입니다. 실패하면 이식 코드가 예외를 냅니다. 예외에는 `code`(영문 고정, 분기에 씀) · `message`(사람이 읽는 문구) · `detail`(숫자 근거) · `request_id` · `retryable` · `http_status` 가 있습니다. **분기는 `code` 로 하십시오.** 문구는 바뀔 수 있고, 코드는 바뀌지 않습니다(새 코드만 더해집니다).

| 코드 | HTTP | 예외 | 뜻 | 할 일 |
|---|---|---|---|---|
| `AUTH_MISSING` | 401 | AuthError | 인증 헤더가 없음 | 이식 코드로 보내는지 확인 |
| `AUTH_INVALID` | 401 | AuthError | 알 수 없는 키 | 키 파일 · 계좌 번호 확인 |
| `SIGNATURE_INVALID` | 401 | AuthError | 서명이 맞지 않음(같은 요청 재전송 포함) | 다시 보내지 말고 원인 확인 |
| `TIMESTAMP_SKEW` | 401 | AuthError | PC 시각이 서버와 30초 넘게 다름 | PC 시계를 맞춘 뒤 다시 |
| `AUTH_REVOKED` | 401 | AuthError | 폐기된 키 | 새 키로 다시 연결 신청(6절) |
| `ACCOUNT_NOT_FOUND` | 404 | AccountError | 계좌 없음(또는 이 키의 계좌가 아님) | 계좌 번호 확인 |
| `ACCOUNT_PENDING` | 403 | AccountError | 승인 대기 | 승인 뒤 |
| `ACCOUNT_REJECTED` | 403 | AccountError | 신청 거절 | 문의 |
| `ACCOUNT_DISCONNECTED` | 403 | AccountError | 연동 끊김(보유는 그대로) | 다시 연결 신청(6절) |
| `ACCOUNT_HALTED` | 423 | AccountError | 계좌 정지, 새 주문 안 받음(`detail.reason`) | 문의 — 재개는 운영자가 |
| `BAD_REQUEST` | 400 | OrderError | 요청이 틀림(`detail.why`) | 고쳐서 새 번호로 |
| `INVALID_QTY` | 400 | OrderError | 수량이 틀림 · 매도가능 수량 초과 | 고쳐서 새 번호로 |
| `INVALID_PRICE` | 400 | OrderError | 호가 단위가 안 맞음(`detail.tick`) | 단위에 맞춰 새 번호로 |
| `PRICE_OUT_OF_BAND` | 400 | OrderError | 지정가가 현재가 ±폭을 벗어남 | 폭 안으로 새 번호로 |
| `SYMBOL_NOT_ALLOWED` | 403 | OrderError | 허용 종목이 아님 | 허용 종목은 `account()["risk"]` |
| `NOT_SUPPORTED` | 422 | OrderError | 지원 안 함(공매도 · 취소 · 실전 계좌 · 다른 시장 등) | 보내지 않음 |
| `MARKET_CLOSED` | 409 | OrderError | 장 시간이 아님(시장가) | 장중에 새 번호로, 또는 지정가 |
| `RISK_ORDER_QTY` | 422 | RiskError | 한 주문 수량 한도 초과 | 나눠서 |
| `RISK_EXPOSURE` | 422 | RiskError | 종목 · 계좌 명목 한도 초과(`detail.scope`) | 줄여서 |
| `INSUFFICIENT_FUNDS` | 422 | RiskError | 주문가능 금액 부족 | 줄여서 |
| `RISK_DAILY_LOSS` | 423 | RiskError | 하루 손실 한도에 닿아 계좌 정지 | 문의 — 재개는 운영자가 |
| `ORDER_ALREADY_LIVE` | 409 | RiskError | 그 종목에 안 끝난 주문이 상한만큼 있음 | 끝나길 기다림 |
| `ORDER_NOT_FOUND` | 404 | OrderError | 주문 없음 | 주문 번호 확인 |
| `ORDER_ALREADY_DONE` | 409 | OrderError | 이미 끝난 주문 | — |
| `RATE_LIMITED` | 429 | RateLimited | 요청이 잦음 | `detail.retry_after` 초 뒤 같은 번호로 |
| `UNAVAILABLE` | 503 | ServerError | 잠시 못 받음 | 잠시 뒤 같은 번호로 |
| `INTERNAL` | 500 | ServerError | 서버 오류 | 잠시 뒤 같은 번호로, 이어지면 문의 |
| `BROKER_ERROR` | 502 | ServerError | 브로커 거부(`detail.why`) | 문의 |
| `RESULT_UNKNOWN` | 202 | ServerError | 결과를 몰라 계좌 정지 | **절대 다시 보내지 말 것**, 문의 |

- 거부된 주문의 `orders()` 줄 `reason` 에도 같은 코드가 들어갑니다(예: `INSUFFICIENT_FUNDS` · `MARKET_CLOSED` · `BROKER_ERROR`).
- 오류마다 `request_id` 가 있습니다. 문의할 때 이 값을 알려 주십시오.

## 6. 끊기 · 다시 연결

- 연동은 관리자가 끊습니다(고객이 끊고 싶으면 운영자에게 요청). 끊기면:
  - 그 계좌의 키는 **폐기**됩니다. 옛 키로 보낸 요청은 `AUTH_REVOKED` 로 막힙니다. 다시 연결을 신청한 새 키는 승인 전까지 `ACCOUNT_DISCONNECTED` 입니다.
  - 걸어 둔 주문은 거둡니다.
  - **보유는 그대로 둡니다.** 청산은 고객 명령이 있을 때만 합니다.
- 다시 연결은 **새 키**로 신청하고, 다시 승인을 받아야 합니다. 옛 키는 쓸 수 없습니다.

```python
generate_key("y2k_key2.pem")                                  # 새 키(새 파일 이름)
c = Client("https://api.y2k-inv.com", key_file="y2k_key2.pem", account_id="CL_XXXXXXXX")
c.reconnect()                                                 # → status: pending, 승인을 기다림
```

- 끊긴 계좌가 아니거나 이미 쓴 키로 보내면 `reconnect()` 는 `ACCOUNT_NOT_FOUND` 입니다(계좌가 있는지 알리지 않습니다). 새 키 파일로 다시 보내십시오.

## 7. 한도에 걸렸을 때

계좌마다 승인할 때 한도가 정해집니다. **`account()["risk"]` 로 지금 값을 보고, 주문 전에 스스로 맞추십시오.**

| 한도 | 칸 | 넘으면 |
|---|---|---|
| 허용 종목 | `allowed_symbols` | `SYMBOL_NOT_ALLOWED` |
| 한 주문 최대 수량 | `max_order_qty` | `RISK_ORDER_QTY` |
| 종목 명목(보유 + 안 끝난 매수 + 이 주문) | `max_symbol_notional` | `RISK_EXPOSURE` (`scope: symbol`) |
| 계좌 총 명목 | `max_gross_notional` | `RISK_EXPOSURE` (`scope: gross`) |
| 하루 손실(그날 첫 평가 대비) | `daily_loss_limit` | `RISK_DAILY_LOSS` → 계좌 정지 |
| 지정가 폭(현재가 ±%) | `price_band_pct` | `PRICE_OUT_OF_BAND` |
| 종목당 안 끝난 주문 수 | `max_live_orders_per_symbol` | `ORDER_ALREADY_LIVE` |

- 매수는 `수량 × 가격(지정가, 시장가면 현재가) × (1 + 수수료)` 만큼 주문가능 현금이 있어야 합니다. 안 끝난 매수에 묶인 돈은 주문가능 현금에서 빠집니다.
- 노출을 **줄이는** 주문(보유 안의 매도 · 청산)에는 돈 · 노출 검사를 하지 않습니다.
- 보유 안의 매도 · 청산은 `allowed_symbols` · `max_order_qty` 에도 걸리지 않습니다. 허용 종목에서 빠진 종목도, `max_order_qty` 보다 많은 보유도 `close()` 한 번으로 전량 청산되며 주문은 나뉘지 않습니다. 새 매수와 보유를 넘는 매도에는 두 한도가 그대로 적용됩니다.
- 받은 주문이 나가기 전에 한도가 줄거나 종목이 허용 종목에서 빠지면, 그 주문은 `rejected` 로 끝나고 `reason` 은 `RISK_ORDER_QTY` · `SYMBOL_NOT_ALLOWED` 입니다. 묶였던 주문가능 현금은 풀립니다.
- **하루 손실 한도에 닿으면 계좌가 정지**됩니다. 그 뒤로는 청산까지 `ACCOUNT_HALTED` 로 막힙니다. 재개는 운영자가 하므로 문의해 주십시오.
- 한도를 바꾸고 싶으면 운영자에게 요청합니다. 바뀐 기록은 감사 기록에 남습니다.
- 요청 횟수도 제한됩니다. 넘으면 `RATE_LIMITED`(429) 이며 `detail.retry_after` 초 뒤에 다시 보냅니다.

| 제한 | 평소 | 한꺼번에 | 세는 것 |
|---|---|---|---|
| 키마다 | 초당 5번 | 20번 | 서명이 맞은 요청 |
| 접속 주소(IP)마다 — 신청 | 초당 5번 | 20번 | 신청 · 다시 연결(새 키를 만들어도 같은 주소면 같이 셉니다) |
| 접속 주소(IP)마다 | 초당 20번 | 60번 | 들어온 요청 전부 |

- «한꺼번에» 는 쉬던 뒤 몰아서 보낼 수 있는 수입니다. 다 쓰면 초당 5번(키) 속도로 다시 찹니다.
- 결과 조회(`orders()` · `fills()` · `account()`)는 몇 초에 한 번이면 충분합니다. 1초에 여러 번 돌리지 마십시오.
- 서버가 다시 시작되면 횟수는 처음부터 셉니다.

## 8. 키 관리 주의

- **비밀키 파일(`.pem`)을 남에게 주거나, 출력하거나, 채팅 · 메일 · 이슈에 붙여 넣거나, 깃에 커밋하지 마십시오.** `.gitignore` 에 `*.pem` 을 넣어 두십시오.
- 키가 새었다고 생각되면 바로 운영자에게 알려 연동을 끊으십시오. 그 뒤 새 키로 다시 연결합니다.
- 키 파일은 0600 권한 그대로 두십시오. 복사본을 여러 곳에 두지 마십시오.
- 키 파일을 지우면 그 키로는 다시 주문할 수 없습니다. 그때도 새 키로 다시 연결합니다.
- 운영자는 비밀키를 묻지 않습니다. 비밀키를 달라는 연락은 사칭입니다.

## 9. 서명 방식 (직접 구현할 때만)

이식 코드를 쓰면 몰라도 됩니다. 다른 언어로 직접 보낼 때만 맞추십시오.

- 서명할 글: `"{timestamp}\n{nonce}\n{METHOD}\n{path?query}\n{sha256(body) hex}"` (몸통이 없으면 빈 바이트의 sha256)
- 헤더: `X-Y2K-Key`(키 번호) · `X-Y2K-Timestamp`(유닉스 초) · `X-Y2K-Nonce`(요청마다 새 임의 값, 8~64자) · `X-Y2K-Signature`(Ed25519 서명 base64). 신청 · 다시 연결 때만 `X-Y2K-Public-Key`(공개키 base64) 를 더합니다.
- 시각은 서버와 **±30초** 안이어야 합니다. **nonce 는 절대 다시 쓰지 않습니다** — 같은 (키, nonce) 는 한 번만 받습니다.
- 경로: `POST /v1/applications` · `POST /v1/accounts/{id}/reconnect` · `GET /v1/accounts/{id}` · `GET …/positions` · `GET …/orders[?status=open]` · `GET …/orders/{order_id}` · `GET …/fills` · `POST …/orders` · `POST …/close`.

## 10. AI 에게 붙여 넣을 프롬프트

AI 코딩 도우미에게 아래 글을 그대로 주면, 이 이식 코드를 바르게 쓰는 코드를 짜게 할 수 있습니다. `y2k_client/__init__.py` 파일도 함께 보여 주십시오.

````text
너는 Y2K 체결 창구에 주문을 보내는 파이썬 코드를 짠다. 창구와는 반드시 `y2k_client` 모듈(파일 하나, 함께 준 y2k_client/__init__.py)로만 통신한다.
HTTP 요청이나 서명을 직접 만들지 않는다.
지금(1단계) 창구는 모의 계좌만 연다. 주문은 실제 시세로 가상 체결되며 실제 돈이나 주식은 움직이지 않는다. 실전 계좌는 NOT_SUPPORTED 로 거절된다.

## 쓸 수 있는 것 (이것 말고는 없다)
- generate_key(path) -> 공개키 base64. 비밀키 PEM 을 0600 으로 만든다. 파일이 있으면 FileExistsError(덮어쓰지 않음).
- Client(base_url, *, key_file, account_id=None, timeout=10.0, lang="ko")
  - .apply(*, client_name, contact, market_type, requested_symbols=None, requested_cash=None, note="") -> {status: "pending", account_id, key_id}
    market_type 은 "equity_kr_stock" 또는 "equity_us_stock".
  - .reconnect() -> {status: "pending"}  (끊긴 계좌를 새 키로 다시 연결 신청)
  - .order(symbol, side, qty, *, price=None, tif="day", client_request_id=None) -> {status: "received", order_id}
    side 는 "buy"/"sell". price 를 주면 지정가, 없으면 시장가. tif 는 "day" 또는 "gtc"(시장가는 day 만).
  - .buy(symbol, qty, **kw) / .sell(symbol, qty, **kw)  (order 의 줄임)
  - .close(symbol, qty=None, *, client_request_id=None)  (시장가 청산, qty 없으면 매도가능 전량)
  - .account() -> {account_id, status, market_type, halted, cash, available_cash, equity, day_start_equity, risk}
  - .positions() -> [{symbol, qty, avg_price}]
  - .orders(open_only=False) -> [{order_id, client_request_id, symbol, side, qty, type, price, tif, status, filled_qty, reason, created_at, cancel_requested}]
  - .get_order(order_id) -> 주문 한 건
  - .fills() -> [{order_id, symbol, side, qty, price, fee, ts}]
- 예외: Y2KError(바탕, 속성 code · message · detail · request_id · retryable · http_status)
  와 그 아래 AuthError · AccountError · OrderError · RiskError · RateLimited · ServerError.
- 주문 취소 함수는 없다(1단계). 취소를 만들어 내지 않는다.
- 현재가를 조회하는 함수도 없다. 시세는 리서처가 따로 주는 시세원(함수 · 파일 · 인자)에서 받는다. 받을 수 없으면 리서처에게 시세원을 물어본다.
  창구는 자기 현재가로 다시 검사하므로, 시장가 금액은 시세보다 넉넉히(예: 1%) 잡아 계산한다.
- 모의 비용: 수수료 0.015%(사고팔 때 모두), 국내 매도 거래세 0.20%, 시장가 슬리피지 0.05%.

## 꼭 지킬 규칙
1. 비밀키 파일 내용을 출력 · 로그 · 예외 문구에 넣지 않는다. 키 파일 경로는 설정(환경 변수 등)에서 받고, 코드 · 저장소에 넣지 않는다. .gitignore 에 *.pem 을 넣는다.
2. generate_key 는 키가 없을 때 한 번만 부른다. 있는 파일을 지우거나 덮어쓰는 코드를 쓰지 않는다.
3. 서명 시각은 서버와 ±30초 안이어야 한다. TIMESTAMP_SKEW 가 나면 재시도 반복하지 말고 «PC 시계를 맞추라» 고 알리고 멈춘다.
4. nonce 는 이식 코드가 요청마다 새로 만든다. 같은 요청을 저장했다가 다시 보내거나 nonce 를 고정하지 않는다.
5. 분기는 예외의 code 로만 한다(message 문구로 분기하지 않는다). retryable 이 참인 코드는 규칙 6 의 RATE_LIMITED · UNAVAILABLE · INTERNAL 뿐이다.
6. 주문마다 client_request_id 를 직접 만들어(uuid4().hex) 기록해 둔다.
   - 네트워크 오류 · 타임아웃으로 결과를 모르면 같은 client_request_id 로 다시 보낸다(두 번 사지 않는다).
   - RATE_LIMITED 는 detail["retry_after"] 초 기다린 뒤 같은 번호로, UNAVAILABLE · INTERNAL 은 잠시 뒤 같은 번호로 몇 번만 다시 보낸다(무한 반복 금지).
     주문만이 아니라 조회(account · orders · get_order · positions · fills)도 똑같이 기다렸다 다시 부른다 — 조회 한 번이 막혔다고 멈추지 않는다.
   - apply() 의 결과를 모르면(네트워크 오류 · 타임아웃) 같은 키로 apply() 를 몇 번 다시 부른다 — 같은 account_id 를 돌려준다. 새 키를 만들지 않는다.
   - 승인을 기다릴 때(ACCOUNT_PENDING)와 승인 직후 첫 account() 가 성공할 때까지(UNAVAILABLE — 계좌를 여는 중, 몇 분까지)는 «몇 번만» 이 아니라 시간 상한(예: 10분)을 두고 10~30초 간격으로 account() 를 다시 본다.
   - 그 밖의 오류를 받은 주문을 고쳐 다시 낼 때는 새 client_request_id 를 쓴다(같은 번호는 처음 오류를 그대로 돌려준다).
   - RESULT_UNKNOWN 이면 절대 다시 보내지 않고 멈춘 뒤 사람에게 알린다.
7. 한도 안에서만 주문한다. 주문 전에 account()["risk"] 와 available_cash 로 스스로 확인한다:
   allowed_symbols 안의 종목만 · 수량 ≤ max_order_qty · 종목 명목 ≤ max_symbol_notional · 계좌 총 명목 ≤ max_gross_notional ·
   지정가는 현재가 ±price_band_pct% 안 · 종목당 안 끝난 주문 < max_live_orders_per_symbol ·
   매수 금액(수량 × 가격 × (1 + 수수료)) ≤ available_cash. 명목은 보유 + 안 끝난 매수 + 이번 주문이다. 한도 오류(RISK_* · INSUFFICIENT_FUNDS · SYMBOL_NOT_ALLOWED)를 받으면 같은 주문을 되풀이하지 않는다.
   한도를 넘는 주문은 리서처가 줄여도 된다고 했으면 한도 안으로 줄여(max_order_qty · 종목 · 총 명목 · available_cash 에 맞춰) 새 번호로 내고, 말이 없으면 내지 말고 이유와 낼 수 있는 최대 수량을 알린다.
   주문 하나가 거절되면 그 주문만 접고 기록한 뒤 맡은 일의 나머지(다른 종목 · 조회)는 이어서 한다. 전부 멈추는 것은 규칙 3 · 6 · 12 의 멈춤 코드뿐이다.
8. 롱만 한다. 보유보다 많이 팔지 않는다(공매도는 NOT_SUPPORTED).
9. 수량은 정수(주). 지정가는 호가 단위에 맞춘다.
   국내: <2,000원 1 · <5,000 5 · <20,000 10 · <50,000 50 · <200,000 100 · <500,000 500 · 그 이상 1,000. 미국: ≥$1 0.01 · <$1 0.0001.
10. 시장가는 정규장에만 낸다(국내 평일 09:00~15:30 KST, 미국 평일 09:30~16:00 뉴욕 시각). 장 밖이면 지정가로 내거나 기다린다.
11. 주문 응답 "received" 는 체결이 아니다. 결과는 orders() · fills() 를 몇 초 간격으로 조회해 본다.
    요청 한도: 키마다 초당 5번(한꺼번에 20번), 접속 주소마다 초당 20번(한꺼번에 60번). 이 안에 들도록 요청 사이에 간격을 둔다.
12. ACCOUNT_HALTED · RISK_DAILY_LOSS · ACCOUNT_DISCONNECTED · AUTH_REVOKED 가 나면 주문을 멈추고 사람에게 알린다(자동으로 풀 수 없다).

## 예제 (이 모양을 따른다)
```python
import os, time, uuid
from y2k_client import Client, Y2KError, RateLimited

c = Client(os.environ["Y2K_DESK_URL"], key_file=os.environ["Y2K_KEY_FILE"], account_id=os.environ["Y2K_ACCOUNT_ID"])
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
                raise SystemExit(f"멈춤: {e.code} {e.message} (request_id={e.request_id})")
            if e.code in ("UNAVAILABLE", "INTERNAL"):
                time.sleep(2)
                continue
            raise                        # 주문 내용 · 한도 오류 — 부르는 쪽이 받아 이 주문만 접고 기록(고쳐 낼 땐 새 번호)
        except OSError:                  # 네트워크 — 결과 모름, 같은 번호로 다시
            time.sleep(2)
    raise RuntimeError("재시도 다 씀")

def ask(fn, *args, tries=5, **kw):       # 조회는 모두 이걸로 부른다: ask(c.account), ask(c.orders, open_only=True)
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

## 11. 예시: 5일 · 20일 골든크로스 매매

5일 평균선이 20일 평균선을 위로 뚫은 다음 날 아침에 사고, 아래로 내려가면 다음 날 아침에 파는 코드입니다. 종목은 KODEX 200, 한 번에 100만 원입니다. **코드 짜는 법을 보이는 예시이며 투자 권유가 아닙니다.** 이 규칙이 그냥 들고 있는 것보다 낫다는 뜻도 아닙니다.

시세는 토스증권 Open API 에서 받습니다. 주문은 **Y2K 모의 계좌**(`paper`) 또는 **본인의 토스증권 실제 계좌**(`live`) 로 냅니다. `live` 주문은 Y2K 창구를 거치지 않고 토스증권으로 바로 갑니다.

### 준비

- 토스증권 웹(WTS)의 설정 > Open API 에서 키를 만들고, 허용 IP 에 이 코드를 돌릴 PC 의 IP 를 넣습니다. 안 넣으면 모든 요청이 거절됩니다. 주문까지 내려면 투자자지시 거래소가 «통합» 이어야 합니다.
- 받은 키를 `toss.json` 파일에 `{"client_id": "…", "client_secret": "…"}` 로 저장합니다. 이 파일도 8절처럼 남에게 주거나 깃에 커밋하지 마십시오.
- 모의 계좌는 1~3절에 적힌 방법으로 신청합니다. `requested_symbols` 에 `069500` 을 넣으십시오.
- 환경 변수를 둡니다: `TOSS_KEY_FILE`(위 파일 경로), 모의 계좌는 `Y2K_DESK_URL`(`https://api.y2k-inv.com`) · `Y2K_KEY_FILE` · `Y2K_ACCOUNT_ID` 도 둡니다.

### 코드

[`examples/golden_cross.py`](https://github.com/y2k-investment/y2k-client-python/blob/develop/examples/golden_cross.py) 를 내려받아 씁니다(github.com/y2k-investment/y2k-client-python 의 `examples` 폴더). 아래와 같은 코드입니다. PDF 에서 복사하면 들여쓰기가 깨질 수 있으니 파일을 쓰십시오.

```python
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
```

### 돌리는 순서

| 순서 | 명령 | 하는 일 |
|---|---|---|
| 1 | `python golden_cross.py` | 주문 없이 오늘의 판단만 봅니다 |
| 2 | `python golden_cross.py paper` | Y2K 모의 계좌에 주문합니다. 몇 주 돌려 보십시오 |
| 3 | `python golden_cross.py live` | 토스증권 실제 계좌에 주문합니다. **실제 돈이 나갑니다** |

- 평일 오전 9시 5분에 하루 한 번 돌립니다. 윈도우는 작업 스케줄러, 리눅스는 cron 에 등록합니다. PC 가 켜져 있어야 합니다. 새해 첫 거래일은 10시에 열므로 그날만 10시 5분에 직접 한 번 실행하십시오.
- 돌리기 전에 과거 자료로 먼저 시험하십시오. 수수료 · 세금을 넣고, 그냥 들고 있었을 때와 비교합니다.
- 토스증권에는 모의투자가 없습니다. `live` 는 `BUDGET` 을 작게 바꿔 시작하십시오.
- `live` 는 그 계좌의 이 종목 보유를 **전부** 팝니다. 따로 들고 있는 종목이면 쓰지 마십시오.
- 시장가 매수는 상한가 기준으로 돈이 묶일 수 있어, `BUDGET` 보다 30% 넉넉한 현금이 필요할 수 있습니다.
- 토스증권 키 하나에는 토큰이 하나뿐입니다. 같은 키를 다른 프로그램과 함께 쓰면 서로 끊깁니다.
- «주문을 보냈습니다» 는 접수이며 체결이 아닙니다. 모의는 `orders()`, 실제는 토스증권 앱에서 체결을 확인하십시오.
- 다른 규칙으로 바꾸려면 `SYMBOL` · `BUDGET` · `SHORT` · `LONG` 을 고칩니다. `SHORT = 1` 이면 종가가 20일 평균선을 넘을 때 사고팝니다. 이 코드는 국내 주식용입니다.

## 함께 보기

- 이식 코드: [`y2k_client/__init__.py`](y2k_client/__init__.py)

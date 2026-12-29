"""y2k_client — Y2K 체결 창구 이식 코드(공개).

이 파일 하나가 전부다. 하는 일은 «주문 · 조회 요청을 서명해 보내기» 뿐이다 — 전략 코드 · 데이터 · 파일을 읽거나
보내지 않는다. 직접 읽어 확인해 주십시오. 비밀키는 이 PC 의 파일에만 있고, 서버에는 공개키만 갑니다.

    from y2k_client import Client, generate_key
    generate_key("y2k_key.pem")                       # 한 번 — 비밀키 파일(남에게 주지 않는다)
    c = Client("https://desk.example", key_file="y2k_key.pem")
    c.apply(client_name="홍길동 리서치", contact="me@example.com", market_type="equity_kr_stock")
    # 승인 뒤
    c = Client("https://desk.example", key_file="y2k_key.pem", account_id="CL_ABCD1234")
    o = c.buy("005930", 10)                            # 시장가
    o = c.buy("005930", 10, price=70000)               # 지정가
    c.close("005930")                                  # 전량 청산(시장가)
    c.orders(); c.positions(); c.fills()

필요한 것: Python 3.9+, cryptography(서명). 나머지는 표준 라이브러리(urllib).
주문은 202 «received» 로 받고 결과는 orders() · fills() 로 본다. 같은 client_request_id 를 다시 보내면 처음 응답이 돌아온다 —
네트워크가 끊겨 결과를 모르면 **같은 번호로** 다시 보내면 두 번 사지 않는다.

English: this single file signs and sends order and query requests to the Y2K execution desk, and does nothing else.
It does not read or send your strategy code, data or files. Your private key stays in a file on your PC; the server
gets only the public key. Client(..., lang="en") gives English messages. See README.en.md for the full guide.
"""
from __future__ import annotations

import base64
import hashlib
import json
import time
import urllib.error
import urllib.request
import uuid
from typing import Any, Dict, List, Optional

__all__ = ["Client", "generate_key", "Y2KError", "AuthError", "AccountError", "OrderError", "RiskError",
           "RateLimited", "ServerError"]
__version__ = "0.1.1"


class Y2KError(Exception):
    """창구 오류 — code(영문 고정) · message(사람이 읽는 문구) · detail(숫자 근거) · request_id · retryable."""

    def __init__(self, code: str, message: str, detail: Optional[Dict] = None, request_id: Optional[str] = None,
                 retryable: bool = False, http_status: int = 0):
        super().__init__(f"{code}: {message}")
        self.code, self.message, self.detail = code, message, detail or {}
        self.request_id, self.retryable, self.http_status = request_id, retryable, http_status


class AuthError(Y2KError):
    """인증(키 · 서명 · 시각 · 폐기)."""


class AccountError(Y2KError):
    """계좌(없음 · 대기 · 거절 · 끊김 · 정지)."""


class OrderError(Y2KError):
    """주문 내용(수량 · 가격 · 종목 · 장 시간 · 지원 안 함 · 이미 끝남)."""


class RiskError(Y2KError):
    """위험 한도(수량 · 노출 · 돈 · 하루 손실 · 살아 있는 주문)."""


class RateLimited(Y2KError):
    """요청이 잦음 — detail['retry_after'] 초 뒤에."""


class ServerError(Y2KError):
    """서버 · 브로커 · 결과 모름. RESULT_UNKNOWN 이면 절대 다시 보내지 말 것."""


_KIND = {"AUTH_": AuthError, "SIGNATURE_": AuthError, "TIMESTAMP_": AuthError, "ACCOUNT_": AccountError,
         "RISK_": RiskError, "INSUFFICIENT_": RiskError, "ORDER_ALREADY_LIVE": RiskError, "RATE_": RateLimited,
         "UNAVAILABLE": ServerError, "INTERNAL": ServerError, "BROKER_": ServerError, "RESULT_": ServerError}


def _error(status: int, body: Dict) -> Y2KError:
    """응답 몸통 → 예외(코드 앞머리로 종류를 고른다)."""
    code = str(body.get("code") or "INTERNAL")
    cls = next((c for p, c in _KIND.items() if code.startswith(p)), OrderError)
    return cls(code, str(body.get("message") or ""), body.get("detail"), body.get("request_id"),
               bool(body.get("retryable")), status)


def generate_key(path: str) -> str:
    """Ed25519 비밀키를 path 에 만든다(PEM, 이미 있으면 덮어쓰지 않음) → 공개키 base64."""
    import os
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    if os.path.exists(path):
        raise FileExistsError(f"{path} 가 이미 있습니다 — 덮어쓰지 않습니다 (file already exists; not overwritten)")
    key = Ed25519PrivateKey.generate()
    pem = key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                            serialization.NoEncryption())
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "wb") as f:
        f.write(pem)
    return _public_b64(key)


def _public_b64(key) -> str:
    """비밀키 → 공개키 base64(32바이트)."""
    from cryptography.hazmat.primitives import serialization
    raw = key.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
    return base64.b64encode(raw).decode()


def signing_text(timestamp: str, nonce: str, method: str, path: str, body: bytes) -> bytes:
    """서명할 글 — 서버(y2k_platform.clients.auth)와 같아야 한다. nonce 는 요청마다 새 값(재전송 막기)."""
    return f"{timestamp}\n{nonce}\n{method.upper()}\n{path}\n{hashlib.sha256(body or b'').hexdigest()}".encode()


class Client:
    """창구 하나. account_id 는 승인 뒤에 받은 계좌 번호(신청할 땐 없어도 된다)."""

    def __init__(self, base_url: str, *, key_file: str, account_id: Optional[str] = None, timeout: float = 10.0,
                 lang: str = "ko", _opener=None):
        """key_file 은 generate_key 로 만든 비밀키 PEM."""
        from cryptography.hazmat.primitives import serialization
        with open(key_file, "rb") as f:
            self._key = serialization.load_pem_private_key(f.read(), password=None)
        self.public_key = _public_b64(self._key)
        self.key_id = "k_" + hashlib.sha256(base64.b64decode(self.public_key)).hexdigest()[:24]
        self.base, self.account_id, self.timeout, self.lang = base_url.rstrip("/"), account_id, timeout, lang
        self._opener = _opener or urllib.request.urlopen

    # ─────────────── 보내기 ───────────────

    def _call(self, method: str, path: str, body: Optional[Dict] = None, *, with_public_key: bool = False) -> Dict:
        """서명해 보내고 응답 dict. 오류는 예외 — 몸통이 JSON 객체가 아니면(앞단 HTML 오류 등) ServerError(UNAVAILABLE)."""
        data = b"" if body is None else json.dumps(body, ensure_ascii=False).encode()
        ts, nonce = str(int(time.time())), uuid.uuid4().hex
        sig = base64.b64encode(self._key.sign(signing_text(ts, nonce, method, path, data))).decode()
        headers = {"Content-Type": "application/json", "Accept-Language": self.lang, "X-Y2K-Key": self.key_id,
                   "X-Y2K-Timestamp": ts, "X-Y2K-Nonce": nonce, "X-Y2K-Signature": sig}
        if with_public_key:
            headers["X-Y2K-Public-Key"] = self.public_key
        req = urllib.request.Request(self.base + path, data=data if body is not None else None, method=method,
                                     headers=headers)
        try:
            with self._opener(req, timeout=self.timeout) as r:
                status, raw = r.status, r.read()
        except urllib.error.HTTPError as e:
            status, raw = e.code, e.read()
        try:
            out = json.loads(raw or b"{}")
        except ValueError:                  # 앞단이 준 HTML 오류(502 등) — 창구 응답이 아니다. 같은 번호로 다시 보내면 된다
            out = None
        if not isinstance(out, dict):
            text = (f"Response is not JSON (HTTP {status})" if self.lang.startswith("en")
                    else f"응답이 JSON 이 아닙니다(HTTP {status})")
            raise ServerError("UNAVAILABLE", text, None, None, True, status)
        if not out.get("ok"):
            raise _error(status, out)
        return out

    def _acct(self) -> str:
        """계좌 번호(없으면 예외)."""
        if not self.account_id:
            raise ValueError("account_id is missing: pass the account number you were given"
                             if self.lang.startswith("en") else "account_id 가 없습니다 — 승인 뒤 받은 계좌 번호를 주십시오")
        return f"/v1/accounts/{self.account_id}"

    # ─────────────── 신청 ───────────────

    def apply(self, *, client_name: str, contact: str, market_type: str, requested_symbols: Optional[List[str]] = None,
              requested_cash: Optional[float] = None, note: str = "") -> Dict:
        """새 모의 계좌 신청 → {status: pending, account_id, key_id}. 승인되면 이 키로 주문한다."""
        body: Dict[str, Any] = {"client_name": client_name, "contact": contact, "market_type": market_type, "mode": "paper"}
        if requested_symbols:
            body["requested_symbols"] = list(requested_symbols)
        if requested_cash:
            body["requested_cash"] = requested_cash
        if note:
            body["note"] = note
        out = self._call("POST", "/v1/applications", body, with_public_key=True)
        self.account_id = out.get("account_id")
        return out

    def reconnect(self) -> Dict:
        """끊긴 계좌를 이 (새) 키로 다시 연결해 달라는 신청 → pending."""
        return self._call("POST", self._acct() + "/reconnect", {}, with_public_key=True)

    # ─────────────── 주문 ───────────────

    def order(self, symbol: str, side: str, qty: int, *, price: Optional[float] = None, tif: str = "day",
              client_request_id: Optional[str] = None) -> Dict:
        """주문 → {status: received, order_id}. price 를 주면 지정가. client_request_id 는 없으면 만든다(재시도 땐 같은 값을)."""
        body: Dict[str, Any] = {"client_request_id": client_request_id or uuid.uuid4().hex, "symbol": symbol,
                                "side": side, "qty": int(qty), "type": "limit" if price is not None else "market",
                                "tif": tif}
        if price is not None:
            body["price"] = price
        return self._call("POST", self._acct() + "/orders", body)

    def buy(self, symbol: str, qty: int, **kw) -> Dict:
        """매수(시장가 · price 주면 지정가)."""
        return self.order(symbol, "buy", qty, **kw)

    def sell(self, symbol: str, qty: int, **kw) -> Dict:
        """매도(보유 안에서만)."""
        return self.order(symbol, "sell", qty, **kw)

    def close(self, symbol: str, qty: Optional[int] = None, *, client_request_id: Optional[str] = None) -> Dict:
        """청산(시장가) — qty 없으면 매도가능 전량."""
        body: Dict[str, Any] = {"client_request_id": client_request_id or uuid.uuid4().hex, "symbol": symbol}
        if qty is not None:
            body["qty"] = int(qty)
        return self._call("POST", self._acct() + "/close", body)

    # ─────────────── 조회 ───────────────

    def account(self) -> Dict:
        """계좌 상태 · 현금 · 평가 · 정지 · 한도."""
        return self._call("GET", self._acct())["account"]

    def positions(self) -> List[Dict]:
        """보유."""
        return self._call("GET", self._acct() + "/positions")["positions"]

    def orders(self, open_only: bool = False) -> List[Dict]:
        """주문(status: received · accepted · partially_filled · filled · cancelled · rejected · unknown)."""
        return self._call("GET", self._acct() + "/orders" + ("?status=open" if open_only else ""))["orders"]

    def get_order(self, order_id: str) -> Dict:
        """주문 한 건."""
        return self._call("GET", self._acct() + f"/orders/{order_id}")["order"]

    def fills(self) -> List[Dict]:
        """체결(가격 · 수수료)."""
        return self._call("GET", self._acct() + "/fills")["fills"]

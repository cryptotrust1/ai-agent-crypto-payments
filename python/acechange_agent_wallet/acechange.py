"""Signed client for the AceChange Agent API (acechange-agent/v1).

Auth: HMAC-SHA256 over "METHOD\\nROUTE\\nTS\\nBODY" keyed by sha256(secret),
matching FFE_Agent_Keys::authenticate() on the server (and the TS SDK).
"""
from __future__ import annotations
import hashlib
import hmac
import json
import time
import urllib.parse
import requests

_NS = "/wp-json/acechange-agent/v1"


class AceChangeAgent:
    def __init__(self, base_url: str, key_id: str, secret: str):
        self.base_url = base_url.rstrip("/")
        self.key_id = key_id
        self.secret = secret

    def _sign(self, method: str, route: str, ts: int, body: str) -> str:
        key = hashlib.sha256(self.secret.encode("utf-8")).hexdigest()
        msg = f"{method}\n{route}\n{ts}\n{body}".encode("utf-8")
        return hmac.new(key.encode("utf-8"), msg, hashlib.sha256).hexdigest()

    @staticmethod
    def register(base_url: str, label: str = "") -> dict:
        """Self-register a new agent key (the only call that needs no key).

        Returns key_id + secret (shown once; store them), owner_token for the human
        owner and the starting limits. Then: AceChangeAgent(base_url, key_id, secret).
        """
        resp = requests.post(f"{base_url.rstrip('/')}{_NS}/agent/register", json={"label": label}, timeout=20)
        try:
            data = resp.json()
        except ValueError:
            data = {}
        if not resp.ok:
            raise RuntimeError(f"AceChange /agent/register -> {resp.status_code}: {data}")
        return data

    def _call(self, method: str, path: str, json_body: dict | None = None, params: dict | None = None) -> dict:
        route = f"{_NS}{path}"  # signed route: no query string
        ts = int(time.time())
        body = json.dumps(json_body, separators=(",", ":")) if json_body is not None else ""
        headers = {
            "Content-Type": "application/json",
            "X-Ace-Agent-Key": self.key_id,
            "X-Ace-Agent-Timestamp": str(ts),
            "X-Ace-Agent-Sign": self._sign(method, route, ts, body),
        }
        query = ("?" + urllib.parse.urlencode({k: v for k, v in params.items() if v is not None})) if params else ""
        resp = requests.request(method, f"{self.base_url}{route}{query}", headers=headers,
                                data=body or None, timeout=45)
        try:
            data = resp.json()
        except ValueError:
            data = {}
        if not resp.ok:
            raise RuntimeError(f"AceChange {path} -> {resp.status_code}: {data}")
        return data

    def limits(self):
        return self._call("GET", "/limits")

    # cross-chain swaps on the main coins (BTC, USDT TRC20/ERC20, XMR, ...)
    def ff_currencies(self):
        return self._call("GET", "/ff/currencies")

    def ff_estimate(self, from_, to, amount, type_="float", direction="from"):
        return self._call("POST", "/ff/estimate", {"from": from_, "to": to, "amount": amount, "type": type_, "direction": direction})

    def ff_create(self, from_, to, amount, to_address, est_usd, tag="", type_="float", direction="from", idempotency_key=""):
        body = {"from": from_, "to": to, "amount": amount, "toAddress": to_address, "est_usd": est_usd,
                "type": type_, "direction": direction}
        if tag:
            body["tag"] = tag
        if idempotency_key:
            body["idempotency_key"] = idempotency_key
        return self._call("POST", "/ff/create", body)

    def ff_status(self, order_id):
        return self._call("GET", "/ff/status", params={"order": order_id})

    # swaps on the full coin list (2,600+ coins and tokens, any to any, floating rate)
    def xc_coins(self, query="", limit=50, offset=0):
        return self._call("GET", "/xc/coins", params={"query": query, "limit": limit, "offset": offset})

    def xc_quote(self, from_, to, amount):
        return self._call("POST", "/xc/quote", {"from": from_, "to": to, "amount": str(amount)})

    def xc_create(self, from_, to, amount, to_address, est_usd, refund_address="", tag="", min_receive="", idempotency_key=""):
        body = {"from": from_, "to": to, "amount": str(amount), "toAddress": to_address, "est_usd": est_usd}
        for k, v in (("refund_address", refund_address), ("tag", tag), ("min_receive", str(min_receive) if min_receive else ""),
                     ("idempotency_key", idempotency_key)):
            if v:
                body[k] = v
        return self._call("POST", "/xc/create", body)

    def xc_status(self, order_id):
        return self._call("GET", "/xc/status", params={"order": order_id})

    # swaps (non-custodial; you sign the returned payload)
    def swap_quote(self, sell, buy, amount, taker):
        return self._call("POST", "/swap/quote", {"sell": sell, "buy": buy, "amount": amount, "taker": taker})

    def swap_submit(self, signed, est_usd=0):
        return self._call("POST", "/swap/submit", {"signed": signed, "est_usd": est_usd})

    # pay anyone (non-custodial; returns a tx for you to sign)
    def pay(self, to, token, amount, from_=None, est_usd=0, session=None):
        body = {"to": to, "token": token, "amount": amount, "est_usd": est_usd}
        if from_:
            body["from"] = from_
        if session:
            body["session"] = session
        return self._call("POST", "/pay", body)

    # wallet registry (public addresses + policy only)
    def wallet_register(self, owner_address, label=""):
        return self._call("POST", "/wallet/register", {"owner_address": owner_address, "label": label})

    def wallet_smart_account(self, smart_account, owner_address, label=""):
        return self._call("POST", "/wallet/smart-account",
                          {"smart_account": smart_account, "owner_address": owner_address, "label": label})

    def wallet_session(self, session_address, per_tx_usd=0, daily_usd=0,
                       allowed_tokens="any", allowed_recipients="any", expires_in=0, **extra):
        body = {"session_address": session_address, "per_tx_usd": per_tx_usd, "daily_usd": daily_usd,
                "allowed_tokens": allowed_tokens, "allowed_recipients": allowed_recipients, "expires_in": expires_in}
        body.update(extra)
        return self._call("POST", "/wallet/session", body)

    def wallet_revoke(self, session_address):
        return self._call("POST", "/wallet/revoke", {"session_address": session_address})

    def provision(self):
        return self._call("GET", "/wallet/provision")

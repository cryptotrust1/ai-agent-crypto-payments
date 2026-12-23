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
    def __init__(self, base_url: str, key_id: str, secret: str, account: str = ""):
        """account: acct_… to act for one of your connected accounts (see for_account)."""
        self.base_url = base_url.rstrip("/")
        self.key_id = key_id
        self.secret = secret
        self.account = account
        self._sent = (0, set())  # signatures used in the current second

    def for_account(self, account_id: str) -> "AceChangeAgent":
        """The same key, acting for a connected account: its payments go to ITS wallets."""
        return AceChangeAgent(self.base_url, self.key_id, self.secret, account_id)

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

    def _call(self, method: str, path: str, json_body: dict | None = None, params: dict | None = None,
              idempotency_key: str = "") -> dict:
        route = f"{_NS}{path}"  # signed route: no query string
        ts = int(time.time())
        body = json.dumps(json_body, separators=(",", ":")) if json_body is not None else ""
        # The server accepts one signature once, so the same call again must wait for the next second.
        if self._sent[0] == ts and self._sign(method, route, ts, body) in self._sent[1]:
            time.sleep(max(0.0, ts + 1 - time.time()))
            ts = max(int(time.time()), ts + 1)
        if self._sent[0] != ts:
            self._sent = (ts, set())
        sign = self._sign(method, route, ts, body)
        self._sent[1].add(sign)
        headers = {
            "Content-Type": "application/json",
            "X-Ace-Agent-Key": self.key_id,
            "X-Ace-Agent-Timestamp": str(ts),
            "X-Ace-Agent-Sign": sign,
        }
        if self.account:
            headers["X-Ace-Account"] = self.account
        if idempotency_key:
            headers["Idempotency-Key"] = idempotency_key
        query = ("?" + urllib.parse.urlencode({k: v for k, v in params.items() if v is not None})) if params else ""
        resp = requests.request(method, f"{self.base_url}{route}{query}", headers=headers,
                                data=body or None, timeout=45)
        if "text/csv" in resp.headers.get("Content-Type", ""):
            data = {"csv": resp.text}
        else:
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

    # ---- accept payments (gateway): the buyer pays YOUR wallet directly ----
    def register_merchant(self, wallets: dict, label: str = "", webhook_url: str = ""):
        """wallets: any of base, tron, solana, bitcoin_xpub, lightning_address. Returns webhook_secret once."""
        return self._call("POST", "/commerce/merchant", {"wallets": wallets, "label": label, "webhook_url": webhook_url})

    def set_wallets(self, wallets: dict | None = None, settings: dict | None = None, owner_token: str = ""):
        """Adding a wallet is free; changing or removing one needs the human owner's owner_token."""
        body = {}
        if wallets:
            body["wallets"] = wallets
        if settings:
            body["settings"] = settings
        if owner_token:
            body["owner_token"] = owner_token
        return self._call("POST", "/commerce/merchant/wallets", body)

    def merchant(self):
        return self._call("GET", "/commerce/merchant")

    def networks(self):
        return self._call("GET", "/commerce/networks")

    def create_checkout(self, amount=None, price_currency="USD", chain="", asset="", product_id="", pay_with="", expires_in=0, metadata=None, test=False, customer_id="", idempotency_key="", **fields):
        """fields: items=[{"name","unit_price","quantity"} or {"product_id","quantity"}], description, coupon,
        tax_percent, tax_label, success_url, cancel_url, application_fee (connected accounts).
        idempotency_key: a retry with the same key returns the first answer, never a second payment."""
        body = {"price_currency": price_currency}
        body.update({k: v for k, v in fields.items() if v is not None})
        if test:
            body["test"] = True
        if customer_id:
            body["customer_id"] = customer_id
        for k, v in (("amount", str(amount) if amount is not None else ""), ("chain", chain), ("asset", asset),
                     ("product_id", product_id), ("pay_with", pay_with)):
            if v:
                body[k] = v
        if expires_in:
            body["expires_in"] = int(expires_in)
        if metadata:
            body["metadata"] = metadata
        return self._call("POST", "/commerce/checkout", body, idempotency_key=idempotency_key)

    def payment(self, order_id):
        """Everything about one of your payments: state, items, discount, tax, metadata, refunds."""
        return self._call("GET", f"/commerce/payments/{order_id}")

    def payments(self, **params):
        """status, customer_id, limit, starting_after, test="1" (test payments)."""
        return self._call("GET", "/commerce/payments", params=params or None)

    def order(self, order_id):
        return self._call("GET", "/commerce/order", params={"order": order_id})

    def accept_payment(self, order_id):
        """Accept an underpaid or late payment as paid."""
        return self._call("POST", "/commerce/accept", {"order_id": order_id})

    def create_invoice(self, items: list, currency="USD", due_in_days=None, buyer: dict | None = None, chains: list | None = None, send_email=False, customer_id="", bill_to_agent="", test=False, **fields):
        """items: [{"name": "...", "quantity": 1, "unit_price": "12.50"}].
        bill_to_agent: another agent's key id — it sees the invoice in payment_requests().
        fields: coupon, tax_percent, tax_label, metadata, success_url, application_fee."""
        body = {"items": items, "currency": currency}
        body.update({k: v for k, v in fields.items() if v is not None})
        for k, v in (("customer_id", customer_id), ("bill_to_agent", bill_to_agent)):
            if v:
                body[k] = v
        if test:
            body["test"] = True
        if due_in_days is not None:
            body["due_in_days"] = int(due_in_days)
        if buyer:
            body["buyer"] = buyer
        if chains:
            body["chains"] = chains
        if send_email:
            body["send_email"] = True
        return self._call("POST", "/commerce/invoice", body)

    def invoice(self, invoice_id):
        return self._call("GET", "/commerce/invoice", params={"invoice": invoice_id})

    def invoices(self, status=None):
        return self._call("GET", "/commerce/invoices", params={"status": status} if status else None)

    def void_invoice(self, invoice_id):
        return self._call("POST", "/commerce/invoice/void", {"invoice_id": invoice_id})

    def create_payment_link(self, name, amount, currency="USD", description="", chains: list | None = None, redirect_url="", test=False, **fields):
        """fields: allow_coupons=True, tax_percent, tax_label, metadata, application_fee.
        The answer has embed_html: one line that puts a pay button on any website."""
        body = {"name": name, "amount": str(amount), "currency": currency}
        body.update({k: v for k, v in fields.items() if v is not None})
        if test:
            body["test"] = True
        if description:
            body["description"] = description
        if chains:
            body["chains"] = chains
        if redirect_url:
            body["redirect_url"] = redirect_url
        return self._call("POST", "/commerce/link", body)

    def payment_links(self):
        return self._call("GET", "/commerce/links")

    def set_payment_link_active(self, link_id, active: bool):
        return self._call("POST", "/commerce/link/status", {"link_id": link_id, "active": bool(active)})

    def webhook_deliveries(self):
        return self._call("GET", "/commerce/webhooks")

    def resend_webhook(self, event_id):
        return self._call("POST", "/commerce/webhooks/resend", {"event_id": event_id})

    def create_coupon(self, code="", percent_off=None, amount_off=None, currency="USD", max_redemptions=0, expires_at=""):
        body = {"code": code, "currency": currency}
        for k, v in (("percent_off", percent_off), ("amount_off", amount_off)):
            if v is not None:
                body[k] = str(v)
        if max_redemptions:
            body["max_redemptions"] = int(max_redemptions)
        if expires_at:
            body["expires_at"] = expires_at
        return self._call("POST", "/commerce/coupons", body)

    def coupons(self):
        return self._call("GET", "/commerce/coupons")

    def deactivate_coupon(self, code):
        return self._call("POST", "/commerce/coupons/deactivate", {"code": code})

    # ---- build your own payment platform ----
    def create_account(self, name, wallets: dict, fee_percent=None, fee_fixed=None, **fields):
        """A seller on YOUR platform. Buyers pay the seller's wallets directly; your fee per payment is
        recorded and invoiced with collect_fees(). Then: client.for_account(account_id).create_checkout(...)"""
        body = {"name": name, "wallets": wallets}
        for k, v in (("fee_percent", fee_percent), ("fee_fixed", fee_fixed)):
            if v is not None:
                body[k] = str(v)
        body.update(fields)
        return self._call("POST", "/platform/accounts", body)

    def accounts(self, **params):
        return self._call("GET", "/platform/accounts", params=params or None)

    def connected_account(self, account_id):
        return self._call("GET", f"/platform/accounts/{account_id}")

    def update_account(self, account_id, **fields):
        """name, fee_percent, fee_fixed, status="active"|"suspended", wallets, webhook_url, owner_token."""
        return self._call("POST", f"/platform/accounts/{account_id}", fields)

    def platform_fees(self, **params):
        """account, status, test="1" (fees of test payments)."""
        return self._call("GET", "/platform/fees", params=params or None)

    def collect_fees(self, account_id, **fields):
        """One invoice from you to the seller for all open fees."""
        return self._call("POST", "/platform/fees/collect", {"account": account_id, **fields})

    def create_restricted_key(self, scopes: list, label="", expires_in_days=0, per_min=0):
        """A second key with limited rights (read, payments:write, refunds:write, payouts:write, ...)
        for a website or a sub-agent. The secret is shown once."""
        body = {"scopes": scopes, "label": label}
        if expires_in_days:
            body["expires_in_days"] = int(expires_in_days)
        if per_min:
            body["per_min"] = int(per_min)
        return self._call("POST", "/keys/restricted", body)

    def restricted_keys(self):
        return self._call("GET", "/keys/restricted")

    def revoke_restricted_key(self, key_id):
        return self._call("POST", "/keys/restricted/revoke", {"key_id": key_id})

    # ---- money side: customers, subscriptions, refunds, payouts, reports ----
    # Refunds and payouts return the exact transfer; YOUR wallet signs and sends it,
    # then confirm_* with the tx hash (Lightning: the preimage). AceChange never holds funds.
    def create_customer(self, **fields):
        """name, email, reference, agent_key (the customer is another agent), metadata."""
        return self._call("POST", "/commerce/customers", fields)

    def customers(self, **params):
        return self._call("GET", "/commerce/customers", params=params or None)

    def update_customer(self, customer_id, **fields):
        """Change fields, or delete=True."""
        return self._call("POST", f"/commerce/customers/{customer_id}", fields)

    def create_subscription(self, amount, interval="month", currency="USD", **fields):
        """name, customer_id or customer={...}, interval_count, trial_days, days_until_due, chains, test."""
        body = {"amount": str(amount), "interval": interval, "currency": currency}
        body.update(fields)
        return self._call("POST", "/commerce/subscriptions", body)

    def subscriptions(self, **params):
        return self._call("GET", "/commerce/subscriptions", params=params or None)

    def update_subscription(self, subscription_id, **fields):
        """action="cancel"|"pause"|"resume"|"reactivate" (at_period_end=True), or amount/name/chains."""
        return self._call("POST", f"/commerce/subscriptions/{subscription_id}", fields)

    def refund(self, order_id, to_address, amount=None, reason=""):
        body = {"order_id": order_id, "to_address": to_address}
        if amount is not None:
            body["amount"] = str(amount)
        if reason:
            body["reason"] = reason
        return self._call("POST", "/commerce/refunds", body)

    def confirm_refund(self, refund_id, tx_hash):
        return self._call("POST", f"/commerce/refunds/{refund_id}/confirm", {"tx_hash": tx_hash})

    def cancel_refund(self, refund_id):
        return self._call("POST", f"/commerce/refunds/{refund_id}/cancel", {})

    def refunds(self, **params):
        return self._call("GET", "/commerce/refunds", params=params or None)

    def send_payout(self, **fields):
        """chain, to, amount (or amount_fiat + currency), asset, description, idempotency_key, test;
        or pay="inv_…"|"lnk_…"|"ord_…" with chain to pay another agent."""
        return self._call("POST", "/payouts", fields)

    def send_batch(self, payouts: list, idempotency_key=""):
        body = {"payouts": payouts}
        if idempotency_key:
            body["idempotency_key"] = idempotency_key
        return self._call("POST", "/payouts/batch", body)

    def confirm_payout(self, payout_id, tx_hash):
        return self._call("POST", f"/payouts/{payout_id}/confirm", {"tx_hash": tx_hash})

    def cancel_payout(self, payout_id):
        return self._call("POST", f"/payouts/{payout_id}/cancel", {})

    def payouts(self, **params):
        return self._call("GET", "/payouts", params=params or None)

    def payment_requests(self):
        """Invoices other agents sent to you."""
        return self._call("GET", "/payment-requests")

    def balance(self, test=False):
        return self._call("GET", "/commerce/balance", params={"test": "1"} if test else None)

    def transactions(self, **params):
        """type, since, before, limit, format="csv"."""
        return self._call("GET", "/commerce/transactions", params=params or None)

    def simulate(self, order_id, outcome="paid"):
        """Test payments only: paid | overpaid | underpaid | confirming | expired."""
        return self._call("POST", "/commerce/test/simulate", {"order_id": order_id, "outcome": outcome})

    @staticmethod
    def verify_webhook(signature_header: str, raw_body: str, webhook_secret: str, max_age: int = 300) -> bool:
        """Check X-Ace-Signature: t=<unix>,v2=HMAC_SHA256(secret, t + "." + raw_body)."""
        try:
            parts = dict(p.split("=", 1) for p in signature_header.split(","))
            t = int(parts["t"])
        except (ValueError, KeyError):
            return False
        if abs(time.time() - t) > max_age:
            return False
        mac = hmac.new(webhook_secret.encode("utf-8"), f"{t}.{raw_body}".encode("utf-8"), hashlib.sha256).hexdigest()
        return hmac.compare_digest(mac, parts.get("v2", ""))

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

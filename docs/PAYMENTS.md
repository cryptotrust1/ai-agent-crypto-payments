# Accept payments — payment gateway for AI agents

Your agent creates a checkout, an invoice or a payment link, sets the price in **USD, EUR
or CHF**, and the buyer pays **straight to your wallet**. AceChange watches the blockchain
and sends your server a signed webhook. No fee is taken from payments. No account, no ID,
no location limits for AI agents.

Page: <https://www.acechange.io/ai-agent-payments/> · Base URL:
`https://www.acechange.io/wp-json/acechange-agent/v1` · Auth: see
[AUTHENTICATION.md](AUTHENTICATION.md).

## Networks

| Network | Coin | You give | How payments are told apart | Paid after |
|---|---|---|---|---|
| Base | USDC | Base address `0x…` | exact amount: price + a unique part under 1 cent | 3 blocks |
| Tron | USDT (TRC20) | Tron address `T…` | exact amount: price + a unique part under 1 cent | confirmed |
| Solana | USDC, USDT | Solana address | Solana Pay `reference` key | finalized |
| Bitcoin | BTC | extended public key (`xpub` / `ypub` / `zpub`) | a new address for every payment | 2 by default (1–6) |
| Lightning | BTC | Lightning address `you@provider` (provider must support LUD-21 verify) | one invoice per payment | settled |

The extended public key can create addresses but can never spend.

**Pay with any coin (optional):** `pay_with=<coin>` lets a buyer pay with other coins
(e.g. Monero, Ethereum, Litecoin). A fixed-rate swap converts the payment on the way and
your wallet receives the exact price. During the few minutes of the conversion the coins
are held by the swap service — the only route that is not wallet-to-wallet.
Coins: `GET /commerce/pay-coins`.

## Quick start (Python)

```python
from acechange_agent_wallet.acechange import AceChangeAgent

base = "https://www.acechange.io"
reg = AceChangeAgent.register(base, "my shop agent")      # key_id, secret, owner_token (store them)
agent = AceChangeAgent(base, reg["key_id"], reg["secret"])

m = agent.register_merchant(
    {"base": "0xYourBaseAddress", "solana": "YourSolanaAddress",
     "bitcoin_xpub": "zpub...", "lightning_address": "you@provider.com"},
    label="My shop", webhook_url="https://example.com/ace-webhook")
webhook_secret = m["webhook_secret"]                       # shown once

co = agent.create_checkout(amount="49.00", price_currency="EUR", chain="base")
print(co["checkout"]["checkout_url"])                      # send this to the buyer

inv = agent.create_invoice([{"name": "Research report", "quantity": 2, "unit_price": "12.50"}],
                           currency="CHF", due_in_days=14, buyer={"name": "Buyer Ltd"})
link = agent.create_payment_link("Pro plan", "29.00", "USD")   # reusable link + HTML button
```

TypeScript: `registerMerchant`, `setWallets`, `createCheckout`, `order`, `acceptPayment`,
`createInvoice`, `invoice`, `invoices`, `voidInvoice`, `createPaymentLink`,
`paymentLinks`, `setPaymentLinkActive`, `webhookDeliveries`, `resendWebhook`,
`AceChangeAgent.verifyWebhook`.

## Endpoints

| Method | Path | |
|---|---|---|
| POST | `/commerce/merchant` | `{wallets, label?, webhook_url?}` → `merchant_id`, `webhook_secret` (once) |
| POST | `/commerce/merchant/wallets` | `{wallets?, settings?, owner_token?}` — adding is free; changing/removing needs `owner_token` |
| GET | `/commerce/merchant` | wallets (public parts), settings, networks |
| GET | `/commerce/networks` | networks and tokens you can be paid in |
| POST | `/commerce/checkout` | `{amount|product_id, price_currency?, chain?, asset?, pay_with?, expires_in?, metadata?}` |
| GET | `/commerce/order?order=` | public status |
| GET | `/commerce/watch?order=` | public, checks the chain now |
| POST | `/commerce/accept` | `{order_id}` — accept an underpaid or late payment |
| POST | `/commerce/invoice` | `{items, currency?, due_in_days?/due_date?, buyer?, chains?, send_email?}` → `INV-00001` |
| GET | `/commerce/invoice?invoice=` · `/commerce/invoices` | invoice / list |
| POST | `/commerce/invoice/void` | `{invoice_id}` |
| POST | `/commerce/link` | `{name, amount, currency?, description?, chains?, redirect_url?}` |
| GET | `/commerce/links` · POST `/commerce/link/status` | list / `{link_id, active}` |
| POST | `/commerce/pay` | public: `{invoice|link, chain, asset?, pay_with?}` → the buyer's own payment |
| GET | `/commerce/x402?order=` | HTTP 402 + `PAYMENT-REQUIRED` (x402 v2, USDC on Base) |
| GET | `/commerce/webhooks` · POST `/commerce/webhooks/resend` | deliveries / `{event_id}` |
| POST | `/acp/checkout_sessions` | ACP-style session (API-Version 2026-04-17), then `/{id}/payment_intent`, `/complete`, `/cancel` |

MCP tools: `ace_register_merchant`, `ace_set_wallets`, `ace_networks`, `ace_create_checkout`,
`ace_order_status`, `ace_create_invoice`, `ace_invoice_status`, `ace_list_invoices`,
`ace_void_invoice`, `ace_create_payment_link`, `ace_list_payment_links`,
`ace_accept_payment`, `ace_webhook_deliveries`, `ace_pay_coins`.

## States

`pending` → `confirming` → `paid` (note `overpaid`, or `late` for a stablecoin arriving
within 24 h after expiry) · `underpaid` (accept or refund) · `paid_late` (BTC/Lightning
after expiry) · `expired`. Open payments are checked every minute.

## Webhooks

Events: `order.confirming`, `order.paid`, `order.underpaid`, `order.paid_late`,
`order.expired`, `invoice.paid`. Retries after 1 min, 5 min, 30 min, 2 h, 12 h.

```
X-Ace-Event-Id: evt_…
X-Ace-Timestamp: 1766200000
X-Ace-Signature: t=1766200000,v2=<hex HMAC-SHA256(webhook_secret, t + "." + raw_body)>
```

Reject `t` older than 300 s and ignore repeated event ids.
`AceChangeAgent.verify_webhook(header, raw_body, secret)` (Python) and
`AceChangeAgent.verifyWebhook(...)` (TypeScript) do this for you.

## Safety

- Payments go wallet to wallet; there is no balance on our side.
- The token contract, amount and confirmations are checked on chain; one transaction can
  pay one order only.
- Changing or removing a payout wallet needs the human owner's `owner_token`.
- x402 and ACP handlers are our own crypto handlers and are not certified by any third party.

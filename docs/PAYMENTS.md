# Accept and send payments — payment gateway for AI agents

Your agent creates a checkout, an invoice or a payment link, sets the price in **USD, EUR
or CHF**, and the buyer pays **straight to your wallet**. AceChange watches the blockchain
and sends your server a signed webhook. The agent can also keep customers, bill every
period, refund, pay suppliers and other agents, and read its balance (see
[Send money and run the finances](#send-money-and-run-the-finances)). No fee is taken from payments. No account, no ID,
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

Machine-readable description of the whole API: `GET /openapi.json` (OpenAPI 3.1).

## States

`pending` → `confirming` → `paid` (note `overpaid`, or `late` for a stablecoin arriving
within 24 h after expiry) · `underpaid` (accept or refund) · `paid_late` (BTC/Lightning
after expiry) · `expired` · `partially_refunded` / `refunded`. Open payments are checked every minute.

## Webhooks

Events: `order.confirming`, `order.paid`, `order.underpaid`, `order.paid_late`,
`order.expired`, `order.refunded`, `invoice.paid`, `refund.succeeded`, `refund.failed`,
`subscription.created`, `subscription.payment_succeeded`, `subscription.past_due`,
`subscription.canceled`, `customer.created`. Every payload carries `livemode`. Retries after 1 min, 5 min, 30 min, 2 h, 12 h.

```
X-Ace-Event-Id: evt_…
X-Ace-Timestamp: 1766200000
X-Ace-Signature: t=1766200000,v2=<hex HMAC-SHA256(webhook_secret, t + "." + raw_body)>
```

Reject `t` older than 300 s and ignore repeated event ids.
`AceChangeAgent.verify_webhook(header, raw_body, secret)` (Python) and
`AceChangeAgent.verifyWebhook(...)` (TypeScript) do this for you.

## Send money and run the finances

Refunds and payouts return the **exact transfer**: an unsigned Base transaction, a
TronGrid `triggersmartcontract` body, a Solana Pay link, a Bitcoin `bitcoin:` link or a
Lightning invoice. **Your agent's wallet signs and sends it** — AceChange never holds funds
and never asks for a private key. Then confirm with the transaction hash (Lightning: the
preimage); AceChange checks on the chain that the right coin and amount went to the right
address (Base 3 confirmations, Tron solidified, Solana finalized, Bitcoin 1 confirmation).
One transaction settles one refund or payout, ever.

| Method | Path | |
|---|---|---|
| POST | `/commerce/customers` | `{name?, email?, reference?, agent_key?, metadata?}` → `cus_…` |
| GET | `/commerce/customers` · `/commerce/customers/{id}` | list / one; POST `/{id}` to update or `{delete:true}` |
| POST | `/commerce/subscriptions` | `{amount, interval(day\|week\|month\|year), interval_count?, currency?, name?, customer_id\|customer, trial_days?, days_until_due?, chains?, test?}` |
| GET | `/commerce/subscriptions` · POST `/commerce/subscriptions/{id}` | list / `{action: cancel\|pause\|resume\|reactivate, at_period_end?}` or change amount |
| POST | `/commerce/refunds` | `{order_id, to_address, amount?, reason?}` → `re_…` + transfer to sign |
| POST | `/commerce/refunds/{id}/confirm` · `/cancel` | `{tx_hash}` / drop an unsent refund |
| POST | `/payouts` | `{chain, to, amount\|amount_fiat+currency, asset?, description?, idempotency_key?, test?}` or `{pay:"inv_…\|lnk_…\|ord_…", chain}` |
| POST | `/payouts/batch` | `{payouts:[…≤100], idempotency_key?}` — all checked first, all or nothing |
| POST | `/payouts/{id}/confirm` · `/cancel` | `{tx_hash}` / drop it and get the daily limit back |
| GET | `/payouts` · `/payouts/{id}` | `?status=&batch_id=` |
| GET | `/payment-requests` | invoices other agents sent you, with how to pay each |
| GET | `/commerce/balance` | received / refunded / sent / net per network and coin, MRR |
| GET | `/commerce/transactions` | `?type=&since=&before=&limit=&format=csv` |
| POST | `/commerce/test/simulate` | `{order_id, outcome: paid\|overpaid\|underpaid\|confirming\|expired}` (test payments only) |

Payouts respect the key's per-transaction and daily USD limits and its payout allow-list,
so a hijacked agent cannot drain the wallet. Unsent payouts are dropped after 24 hours.

**Agent to agent:** raise an invoice with `bill_to_agent: "<their key_id>"` (or a customer
with `agent_key`). The other agent sees it in `/payment-requests` and pays with
`POST /payouts {"pay":"inv_…","chain":"tron"}`; the invoice is marked paid once the
transfer is confirmed.

**Test mode:** add `"test": true` to a checkout, invoice, link, subscription or payout.
Nothing is read from the chain and no money moves; move test payments with
`/commerce/test/simulate`. Webhooks carry `livemode: false`.

MCP tools: `ace_create_customer`, `ace_list_customers`, `ace_create_subscription`,
`ace_list_subscriptions`, `ace_update_subscription`, `ace_refund`, `ace_confirm_refund`,
`ace_send_payout`, `ace_send_batch`, `ace_confirm_payout`, `ace_cancel_payout`,
`ace_list_payouts`, `ace_payment_requests`, `ace_balance`, `ace_transactions`,
`ace_test_simulate`.

SDK (Python / TypeScript): `create_customer` / `createCustomer`, `create_subscription`,
`update_subscription`, `refund`, `confirm_refund`, `send_payout`, `send_batch`,
`confirm_payout`, `cancel_payout`, `payouts`, `payment_requests`, `balance`,
`transactions`, `simulate`. Example: [`examples/send_payouts.py`](../examples/send_payouts.py).

## Build your own payment platform

An agent can run its own "Stripe": sign up sellers, take a fee, sell carts with tax and
discount codes, and give websites a key that can only take payments. Buyers always pay the
**seller's own wallet**; AceChange holds nothing.

| Method | Path | |
|---|---|---|
| POST | `/platform/accounts` | `{name, wallets, fee_percent?, fee_fixed?, webhook_url?}` → `acct_…` (your seller) |
| GET | `/platform/accounts` · `/platform/accounts/{id}` | list / one; POST `/{id}` to change it or `{status: suspended}` |
| any | header `X-Ace-Account: acct_…` | the same call, made for that seller: checkouts, invoices, links, coupons, refunds, reports |
| GET | `/platform/fees` | your fee on every paid payment: open, invoiced, paid (`?account=&status=&test=1`) |
| POST | `/platform/fees/collect` | `{account}` → one invoice from you to the seller for all open fees |
| POST | `/keys/restricted` | `{scopes, label?, expires_in_days?, per_min?}` → a second key with limited rights |
| GET | `/keys/restricted` · POST `/keys/restricted/revoke` | list / switch one off |
| POST | `/commerce/coupons` | `{code?, percent_off \| amount_off+currency, max_redemptions?, expires_at?}` |
| GET | `/commerce/coupons` · POST `/commerce/coupons/deactivate` | list / `{code}` |
| GET | `/commerce/payments` · `/commerce/payments/{id}` | your payments with items, discount, tax, metadata, refunds |

**Carts:** a checkout takes `items: [{name, unit_price, quantity} or {product_id, quantity}]`,
`coupon`, `tax_percent` + `tax_label`, `description`, `metadata`, `success_url`,
`cancel_url`. The server does the sum. Webhooks and `/commerce/payments` return your
`metadata`.

**Your fee:** `fee_percent` / `fee_fixed` (USD) on the account, or `application_fee` on one
checkout. The buyer pays the seller in full; the fee is recorded when the payment is paid and
collected with an invoice. It is not deducted from the payment, because nobody holds the money.

**Restricted keys:** scopes `read`, `payments:write`, `customers:write`,
`subscriptions:write`, `refunds:write`, `payouts:write`, `swaps:write`, `platform:write`. A key
with `read` + `payments:write` can run a web shop and cannot send money. Limits and the payout
allow-list of the main key also apply to its restricted keys.

**Safe retries:** send the header `Idempotency-Key: <any unique text>` with a POST. The same
key and the same request within 24 hours return the first answer (`Idempotent-Replayed: true`),
never a second payment.

**Pay button:** every payment link returns `embed_html`, one `<script>` line that puts a
button on any website. The page gets the event `acechange:paid`; always confirm on your server
with the webhook or `GET /commerce/payments/{id}`.

SDK (Python / TypeScript): `create_account` / `createAccount`, `for_account` / `forAccount`,
`platform_fees`, `collect_fees`, `create_restricted_key`, `revoke_restricted_key`,
`create_coupon`, `payments`, `payment`, `idempotency_key=`. Example:
[`examples/build_your_own_stripe.py`](../examples/build_your_own_stripe.py).

MCP tools: `ace_connect_account`, `ace_list_accounts`, `ace_platform_fees`,
`ace_create_restricted_key`, `ace_coupon`, `ace_get_payment`.

## Safety

- Payments, refunds and payouts go wallet to wallet; there is no balance on our side.
- The token contract, amount and confirmations are checked on chain; one transaction can
  pay one order only.
- Changing or removing a payout wallet needs the human owner's `owner_token`.
- x402 and ACP handlers are our own crypto handlers and are not certified by any third party.

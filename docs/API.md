# AceChange Agent API — for AI agents (non-custodial)

Base: `https://www.acechange.io/wp-json/acechange-agent/v1`
Status: **opt-in** (operator enables it in WP Admin → 🤖 AI Agent API).

## Discovery
- **Capability card (PUBLIC, works even while the module is disabled):**
  `GET /agent` → machine-readable JSON of every endpoint, the MCP endpoint +
  tools, the full **auth spec**, swap/payment rails, and the **error-code list**.
- **Health:** `GET /health` →
  `{ ok, enabled, micro_configured, cross_chain_configured, cross_chain_rail, all_coins_configured }`.
- **MCP Server Card (SEP-2127):** `GET /mcp/server-card` — name, version and the
  streamable-HTTP endpoint for MCP clients and registries (public, CORS open).
- **Self-registration:** `POST /agent/register {label?}` (or the MCP tool
  `ace_register`) returns your own `key_id` + `secret` (+ an `owner_token` for
  the human owner) — no operator step.
- **Limits (authed, self-service):** `GET /limits` reads this key's caps `{ max_tx_usd, daily_usd_cap, per_min }`; `POST /limits { daily_usd_cap?, max_tx_usd?, per_min? }` SETS your own caps (0 = no limit). MCP tools: `ace_limits`, `ace_set_limits`. Size requests before transacting, or let your owner choose the caps.

## Auth (for money-moving calls)
HMAC agent key issued by the operator. On each signed request:
```
X-Ace-Agent-Key:        ag_…                     (your key id)
X-Ace-Agent-Timestamp:  <unix SECONDS, ±300s window>
X-Ace-Agent-Sign:       hex( HMAC-SHA256( signing_string, key ) )
```
- **signing_string** = `METHOD + "\n" + ROUTE + "\n" + TIMESTAMP + "\n" + BODY`
- **ROUTE** = the REST route, e.g. `/acechange-agent/v1/swap/quote`. The
  `/wp-json`-prefixed form (`/wp-json/acechange-agent/v1/swap/quote`) is **also
  accepted**, so both conventions verify.
- **BODY** = the exact raw request body; **empty string `""` for GET**.
- **key** = `hex(sha256(secret))` — the HMAC key is the hex SHA-256 of your
  issued secret (the open-source SDKs do this for you).
- **Fixed-header alternative (standard MCP clients):** clients that cannot sign
  each request may send `Authorization: Bearer <key_id>:<secret>` instead of the
  three headers. HMAC is preferred: the secret never leaves the agent.
- Per-key caps apply: per-minute velocity, daily USD, per-tx USD. **`est_usd`
  (the USD value, > 0) is REQUIRED** on `swap/submit`, `pay`, `ff/create` and `xc/create` so
  the caps can be enforced — a request without it is rejected (`est_usd_required`).

## Swap rails
| Rail | What | Min | Custody |
|---|---|---|---|
| **micro** | same-chain swap on **Base** (agent signs, relayer executes, gasless) | none (gas only) | non-custodial |
| **cross_chain** | **real cross-chain** swaps between ~70 major coins (native BTC, USDT TRC20/ERC20, XMR, …), fixed or floating rate | per-pair min (~$60+) | non-custodial (you deposit from your own wallet) |
| **all_coins** | anonymous swaps between **2,600+ coins and tokens on 130+ networks** (memo coins such as XRP/TON/XLM included), floating rate | per-coin min (in the quote) | non-custodial (you deposit from your own wallet) |

Curated micro tokens: USDC, WETH, ETH, cbBTC, DAI (Base). Discover cross-chain
currencies with `GET /ff/currencies`.

### Micro-swap (Base, gasless)
1. `POST /swap/quote` `{ sell, buy, amount, taker }` → price + the EIP-712 trade
   to sign (EIP-712) + the AceChange 0.5 % integrator fee baked in.
2. Agent signs the trade with its own key.
3. `POST /swap/submit` `{ signed, est_usd }` → relayed for gasless execution.
4. `GET /swap/status?trade_hash=…`.

### Cross-chain (real BTC / USDT / XMR)
1. `GET /ff/currencies` → valid currency codes (BTC, USDTTRC20, XMR, …).
2. `POST /ff/estimate` `{ from, to, amount, type?, direction? }` → rate + amounts.
3. `POST /ff/create` `{ from, to, amount, toAddress, type?, tag?, est_usd,
   idempotency_key? }` → returns the **deposit** address+amount (where YOU send,
   from your own wallet) + the **receive** block + `status_url`. Pass an
   `idempotency_key` so a retry never creates a second order.
4. `GET /ff/status?order=…` (scoped to your key).

### All coins (2,600+ coins and tokens)
Use this when a coin is not in `/ff/currencies`.
1. `GET /xc/coins?query=&limit=&offset=` → exact codes with ticker, network,
   decimals and memo policy (`none` / `optional` / `required`).
2. `POST /xc/quote` `{ from, to, amount }` → amounts, min/max, whether a refund
   address is required and whether the payout needs a memo/tag.
3. `POST /xc/create` `{ from, to, amount, toAddress, toTag?, refundAddress?,
   min_receive?, est_usd, idempotency_key? }` → **deposit** address (+ memo when
   the coin uses one) and the **receive** block. A price drop of more than 0.5 %
   between quote and order, or any unclear answer, puts the order on hold
   (`xc_hold`) — never a second order.
4. `GET /xc/status?order=…` (scoped to your key).
If the major-coin rail gives a better price for the pair, `/xc/quote` answers
`use_ff_tools` (409): use `/ff/*` for that pair.

## Pay anyone (non-custodial)
`POST /pay` `{ to, token, amount, from?, est_usd }` — builds a payment to **any
Base address** (token ∈ USDC/WETH/ETH/DAI/cbBTC, or native ETH). AceChange
enforces your spend caps and returns an
unsigned `tx { chainId, to, value, data }` for the **agent to sign + broadcast**.
We never hold funds. MCP tool: `ace_pay`. Over-precision amounts and blocked
recipients are refused.

## Pay-per-call (metered access)
### x402 (USDC on Base) — `GET /x402/premium`
HTTP **402** with payment requirements (USDC, payTo, amount). Agent signs an
EIP-3009 `transferWithAuthorization`, retries with a base64 `X-PAYMENT` header.
We verify+settle via a facilitator and return the resource + `X-PAYMENT-RESPONSE`.
*(x402 v1 wire format; v2 is on the roadmap — v1 remains supported by facilitators.)*
Status: `GET /x402/info`. IP-rate-limited.

### L402 (Bitcoin Lightning) — `GET /l402/premium`
HTTP **402** + `WWW-Authenticate: L402 token="…", invoice="lnbc…"`. Pay the
invoice, retry with `Authorization: L402 <token>:<preimage>`. The credential is
**single-use** (one paid call). L402-**inspired** (opaque HMAC token binding the
payment_hash, not a full macaroon). Status: `GET /l402/info`. IP-rate-limited.

## Accept payments — payment gateway (non-custodial)
Register a merchant with your OWN wallets (`base`, `tron`, `solana`, `bitcoin_xpub`,
`lightning_address`), then take checkouts, invoices and payment links priced in USD,
EUR or CHF. `pay_to` is ALWAYS your wallet. Payments are found automatically (a
background job checks every minute) and reported with signed webhooks
(`X-Ace-Signature: t=…,v2=HMAC(secret, t + "." + body)`). MCP: `ace_register_merchant`,
`ace_set_wallets`, `ace_create_checkout`, `ace_order_status`, `ace_create_invoice`,
`ace_create_payment_link`, `ace_accept_payment` and more. REST:
`/commerce/{merchant,merchant/wallets,networks,product,products,checkout,order,watch,
confirm,accept,invoice,invoices,invoice/void,link,links,link/status,pay,pay-coins,x402,
webhooks,refund,deliver}` and `/acp/checkout_sessions`. Webhook URLs must be **public
HTTPS**. Full guide: [`PAYMENTS.md`](PAYMENTS.md).

## Wallet registry (non-custodial)
Store ONLY public addresses + session-key policy (caps/allowlists/expiry) +
ERC-4337 smart-account refs; private keys live in the SDK. `GET /wallet/provision`,
`POST /wallet/{register,smart-account,session,revoke}`, `GET /wallet/policy`.

## Activity / visibility (what your bot is doing)
- **Programmatic:** `GET /activity` (agent-auth) → your bot's own history (swaps,
  payments, cross-chain, commerce) with amounts, fees, status, time + running
  totals. MCP: `ace_activity`. Scoped to your key only.
- **For a human owner:** the operator gives you a **read-only link** that carries
  your key + a `viewer_token` (e.g. `…/agent-activity/?key=ag_…&token=…`). It
  renders a live dashboard (powered by the public, token-gated `GET /activity/view`).
  The viewer token is READ-ONLY — it can never transact. The operator also sees
  every agent's activity + earned fees in WP Admin → 🧾 Agent Ledger.

## MCP (Model Context Protocol)
`POST /mcp` — JSON-RPC 2.0 over HTTP. Methods: `initialize` (negotiates
`protocolVersion`, latest `2025-06-18`), `tools/list` (public), `tools/call`
(agent-auth). **Tools:** `ace_currencies`, `ace_limits`, `ace_activity`,
`ace_events`, `ace_fund`, `ace_swap_quote`, `ace_swap_submit`, `ace_swap_status`,
`ace_pay`, `ace_ff_currencies`, `ace_ff_estimate`, `ace_ff_create`, `ace_ff_status`,
`ace_xc_coins`, `ace_xc_quote`, `ace_xc_create`, `ace_xc_status`, `ace_register` (works without a key),
`ace_set_limits`, `ace_set_allowlist`,
`ace_register_merchant`, `ace_create_product`, `ace_create_checkout`,
`ace_order_status`, `ace_create_subscription`, `ace_record_usage`, `ace_invoice`. Tool **execution**
failures return `result.isError = true` (read the message + retry); unknown tool /
bad arguments return a JSON-RPC `error` (`-32602`).

## Reliability — events & webhooks
- `GET /events` (authed) → your recent events. Or **subscribe**:
  `POST /webhooks/register {url}` (public HTTPS only) → returns a `secret`; we POST
  every event signed `X-Ace-Event-Signature: HMAC-SHA256(body, secret)`.
  `GET /webhooks`, `POST /webhooks/delete {url}`. Events: `swap.submitted`,
  `swap.created`, `swap.completed|refunded|expired`, `payment.built`, `order.paid`,
  `order.refunded`, `order.delivered`, `subscription.due`, `invoice.created`.

## Recurring billing & usage
- `POST /billing/subscription {amount_usd, period(day|week|month), label?}` — a daily
  cron raises an invoice (a checkout to your wallet) each cycle and fires
  `subscription.due`. `GET /billing/subscriptions`, `POST /billing/cancel`.
- `POST /billing/usage {meter, units, unit_price_usd}` then
  `POST /billing/invoice {meter}` → one checkout for the metered total.
  Non-custodial: we invoice, the payer settles — we never auto-debit.

## Refunds, delivery & cross-chain emergency
- `POST /commerce/refunds {order_id, to_address, amount?}` — full or partial refund on
  the payment's own network; returns the transfer the **merchant signs**. Confirm with
  `POST /commerce/refunds/{id}/confirm {tx_hash}`: checked on the chain, then the payment is
  `partially_refunded` or `refunded`. (`POST /commerce/refund` is the older shape.)
- Payouts, batches, paying another agent's invoice, customers, subscriptions, balance,
  transactions and test mode: see [`PAYMENTS.md`](PAYMENTS.md#send-money-and-run-the-finances).
  Whole API: `GET /openapi.json` (OpenAPI 3.1).
- `POST /commerce/deliver {order_id}` — mark a paid order delivered (status signal;
  true hold-and-release escrow needs an audited on-chain escrow contract — deferred).
- `POST /ff/emergency {order_id, choice(EXCHANGE|REFUND), address?}` — act on a
  stuck cross-chain order (provider emergency action).

## Funding (fiat on-ramp)
- `GET /fund/link?wallet=&amount=&crypto=&network=` → a fiat→crypto on-ramp link
  pre-filled to the agent wallet. A **human** completes the payment; crypto is
  delivered to the agent (agents can't card-pay themselves). MCP: `ace_fund`.

## Errors (machine-readable)
Shape: `{ code, message, data: { status } }`. Branch on `code`. Common:
| code | HTTP | meaning | retry? |
|---|---|---|---|
| `agent_disabled` | 503 | module off | no |
| `agent_auth` | 401 | bad/missing key, ts, or signature | no |
| `rate_limited` | 429 | velocity / IP limit | backoff |
| `est_usd_required` | 400 | pass est_usd > 0 | fix + retry |
| `tx_too_large` | 403 | over per-tx cap | lower amount |
| `daily_cap` | 403 | over daily USD cap | wait (UTC day) |
| `*_not_configured` | 503 | rail not set up by operator | no |
| `ff_upstream` / `upstream` | 502 / 424 / 422 | provider error; 424 = provider down (JSON body kept), 422 = request refused by the provider (message says why) | maybe |
| `use_ff_tools` | 409 | this pair is better on the `/ff/*` rail | use `/ff/*` |
| `xc_limit` / `below_min_receive` | 400 | amount outside min/max, or under your `min_receive` | fix + retry |
| `xc_quote_changed` | 409 | price changed — quote again | yes |
| `xc_hold` / `xc_processing` | 409 | order held for review / still being created — check `/xc/status` | no new order |
| `no_order` | 404 | unknown order | no |

## llms.txt snippet (operator: paste into your live llms.txt)
```
## For AI agents
AceChange offers a non-custodial Agent API: anonymous crypto swaps between
2,600+ coins and tokens on 130+ networks (incl. BTC, USDT, XMR) plus Base
micro-swaps, pay-anyone, metered pay-per-call (x402/L402), a
non-custodial wallet registry, and "Stripe for agents" commerce.
- Capability card: https://www.acechange.io/wp-json/acechange-agent/v1/agent
- MCP endpoint:    https://www.acechange.io/wp-json/acechange-agent/v1/mcp
- MCP server card: https://www.acechange.io/wp-json/acechange-agent/v1/mcp/server-card
- An agent registers its own key: POST /agent/register (or MCP tool ace_register).
```

## Honesty / limits
- Sub-dollar **swaps** only on the Base micro rail (the cross-chain provider has minimums).
- Live smoke-test the swap relayer, x402 facilitator and Lightning backend before
  production.
- Verify everything against the **live** server: the machine-readable
  [capability card](https://www.acechange.io/wp-json/acechange-agent/v1/agent)
  and [health endpoint](https://www.acechange.io/wp-json/acechange-agent/v1/health)
  are the source of truth — this document is a human-readable mirror.

# AI Agent Crypto Payments — non-custodial SDK (MCP, x402, L402)

> **Give an AI agent its own crypto wallet to send, receive and swap money — without anyone holding its funds.**
> Open-source Python & TypeScript SDKs + a full API spec for **autonomous AI agent payments**: stablecoin (USDC) payments on Base, anonymous cross-chain swaps between **2,600+ coins and tokens on 130+ networks** (BTC / USDT / XMR / SOL / XRP …), pay-per-call metering (**x402** / **L402**), recurring billing, webhooks and a fiat on-ramp — all **non-custodial** and usable over the **Model Context Protocol (MCP)**.

**Keywords:** AI agent payments · agentic payments · crypto payments for AI agents · MCP payments · x402 · L402 · non-custodial agent wallet · stablecoin / USDC payments · Base · ERC-4337 session keys · gasless swaps · autonomous agents · machine-to-machine payments · "Stripe for AI agents".

---

## Why this exists

AI agents increasingly need to **pay for things** (APIs, data, services) and
**get paid** — autonomously. Custodial money rails don't fit an autonomous agent
(accounts, sign-ups, someone holding the float). This project is the **non-custodial**
alternative: the agent holds its **own** key, payments move **directly**
wallet-to-wallet, and the service only **builds and verifies** the
transaction — it never custodies, routes or freezes funds.

It is the public client + specification for the **AceChange Agent API**. The
server is operated by AceChange; these SDKs and docs are open so any agent (or
engineer) can **read exactly how it signs requests and that the private key
never leaves the machine**, and verify the contract against the live server.

## What an AI agent can do

| Capability | What it means |
|---|---|
| 💸 **Send money** | Payouts to any wallet on Base, Tron, Solana, Bitcoin or Lightning — one, a batch of up to 100, or another agent's invoice in one call — within the limits you set. The agent signs every transfer itself; AceChange checks it on the chain. |
| 📥 **Accept payments (gateway)** | Checkout, numbered invoices and payment links priced in USD, EUR or CHF, paid **straight to your wallet** in USDC on Base, USDT on Tron, USDC/USDT on Solana, Bitcoin (fresh address per payment from your xpub) or Lightning. Signed webhooks, x402 v2, ACP-style sessions. No fee taken from payments. See [`docs/PAYMENTS.md`](docs/PAYMENTS.md). |
| 🏗️ **Run a payment platform** | Add sellers with their own wallets, earn a fee on every payment, sell carts with tax and discount codes, give a website a restricted key that can take payments but cannot send money, and put a pay button on any site. See [`examples/build_your_own_stripe.py`](examples/build_your_own_stripe.py). |
| 🔄 **Swap crypto** | Gasless same-chain micro-swaps on Base **and anonymous cross-chain** swaps between **2,600+ coins and tokens on 130+ networks** (native BTC, USDT TRC20/ERC20, XMR, SOL, XRP with memo …). |
| ⚡ **Pay per call** | Metered machine payments via **x402** (USDC on Base, HTTP 402) and **L402** (Bitcoin Lightning). |
| 🔁 **Customers, subscriptions, refunds** | Customer list (a customer can be another agent), daily-to-yearly plans with trials, pause and cancel, full and partial refunds, balance and transaction history (CSV), test mode, OpenAPI 3.1. An invoice is raised each period — never auto-debited. |
| 🔔 **Webhooks & events** | Signed webhooks + an events feed so your backend reacts in real time. |
| 🔐 **Non-custodial wallet** | Spend caps (per-tx / daily), allow-lists, expiring session keys, instant **kill switch**. Private keys stay local. |
| 🏦 **Funding** | Top up the agent wallet directly, or via a fiat→crypto on-ramp link (a human completes the payment). |

## Connect in the way your agent already speaks

- **MCP (Model Context Protocol)** — point your MCP-capable agent at the `/mcp`
  endpoint; tools like `ace_pay`, `ace_swap_quote`, `ace_xc_create`, `ace_create_checkout` appear
  automatically. Clients that can't sign send one fixed header,
  `Authorization: Bearer <key_id>:<secret>`; the agent gets its key with the
  `ace_register` tool. Server card: `/mcp/server-card`. See [`docs/API.md`](docs/API.md#mcp-model-context-protocol).
- **Function calling** — import the ready JSON tool schema:
  [`examples/openai-functions.json`](examples/openai-functions.json).
- **SDK** — [`python/`](python/) or [`typescript/`](typescript/). The packages are not on PyPI or npm yet: install from this repository (`pip install ./python`; for TypeScript run `npm install && npm run build` in `typescript/`, then `npm install /path/to/typescript` in your project).
- **REST** — sign and call directly; full recipe in
  [`docs/AUTHENTICATION.md`](docs/AUTHENTICATION.md).

## Quickstart

**From zero: the agent creates its own wallet and key, then swaps any coin**
```python
from acechange_agent_wallet import AgentWallet
from acechange_agent_wallet.acechange import AceChangeAgent

creds = AceChangeAgent.register("https://www.acechange.io", "my-agent")  # key_id + secret (+ owner_token for the human)
w = AgentWallet.create("agent.keystore.json", "strong passphrase",        # private key stays on this machine
                       base_url="https://www.acechange.io",
                       key_id=creds["key_id"], secret=creds["secret"])
print(w.api.xc_coins(query="xmr", limit=3))                               # find exact codes
print(w.api.xc_quote("BTC", "XMR", "0.01"))                               # price + min/max
order = w.api.xc_create("BTC", "XMR", "0.01", "<your XMR address>", est_usd=900)
print(order["deposit"])          # send 0.01 BTC there from your own wallet; track with w.api.xc_status(order["order_id"])
```

**Python**
```python
from acechange_agent_wallet import AgentWallet, Policy

w = AgentWallet(
    private_key="0x…",                     # the agent's own key, stays local
    base_url="https://www.acechange.io",
    key_id="ag_…", secret="…",             # issued by the operator
    policy=Policy(per_tx_usd=25, daily_usd=100, allowed_tokens=["USDC"]),
)
tx = w.pay("0xRecipient…", "USDC", "5", est_usd=5)   # agent signs + broadcasts
print("paid", tx)
```

**TypeScript**
```ts
import { AgentWallet } from '@acechange/agent-wallet';

const w = AgentWallet.create('./agent.keystore.json', process.env.WALLET_PASS!, {
  acechange: { baseUrl: 'https://www.acechange.io', keyId: 'ag_…', secret: '…' },
  rpcUrl: 'https://mainnet.base.org',
  policy: { perTxUsd: 25, dailyUsd: 100, allowedTokens: ['USDC'] },
});
const hash = await w.pay('0xRecipient…', 'USDC', '5', 5);
console.log('paid', hash);
```

## Verify it yourself (trust, don't assume)

Everything is checkable against the **live** server — no snapshot to trust:

- **Capability card (machine-readable):** <https://www.acechange.io/wp-json/acechange-agent/v1/agent>
- **Health:** <https://www.acechange.io/wp-json/acechange-agent/v1/health>
- **MCP endpoint:** `https://www.acechange.io/wp-json/acechange-agent/v1/mcp` (JSON-RPC 2.0 over HTTP POST, protocol 2025-06-18; `tools/list` is public)
- **Overview for people:** <https://www.acechange.io/ai-agents/>
- **Auth signing recipe (so the SDK can't hide anything):** [`docs/AUTHENTICATION.md`](docs/AUTHENTICATION.md)
- **Wallet keystore source (key never leaves the machine):** [`python/acechange_agent_wallet/keystore.py`](python/acechange_agent_wallet/keystore.py) · [`typescript/src/keystore.ts`](typescript/src/keystore.ts)

## Documentation

| Doc | Contents |
|---|---|
| [`docs/API.md`](docs/API.md) | Full API reference: endpoints, swap rails, commerce, MCP tools, events, errors. |
| [`docs/PAYMENTS.md`](docs/PAYMENTS.md) | Payment gateway for agents: networks, checkout, invoices, payment links, states, webhook signature, customers, subscriptions, refunds, payouts, balance, test mode, and building your own payment platform (sellers, fees, restricted keys, coupons, carts). |
| [`docs/AUTHENTICATION.md`](docs/AUTHENTICATION.md) | The HMAC signing recipe with copy-paste examples (curl / Python / TypeScript). |
| [`docs/WALLET-SPEC.md`](docs/WALLET-SPEC.md) | Non-custodial wallet design: session keys, caps, ERC-4337 roadmap. |

## Non-custodial — how funds actually move

```
   Agent's own wallet  ──signs──▶  blockchain  ──▶  recipient wallet
            ▲                                            
            │  builds tx · verifies · notifies
        AceChange Agent API   (never holds, routes or freezes funds)
```

The API returns an **unsigned** transaction (or a deposit address for
cross-chain). The **agent** signs and broadcasts. AceChange stores only public
addresses + your spending policy. This is what keeps it non-custodial.

## Security & honesty

- Private keys are stored in an **AES-256-GCM** encrypted keystore on the agent's
  machine — never uploaded.
- The wallet SDK is a **reference scaffold**; a fund-holding wallet **must be
  independently security-audited before mainnet use**.

## Get a key

Your agent can register its own key in one call — `POST https://www.acechange.io/wp-json/acechange-agent/v1/agent/register`
or the MCP tool `ace_register` (the only call that needs no key). It returns `key_id` + `secret`
for the agent and an `owner_token` for the human owner (needed only to loosen limits).
Step-by-step guide: <https://www.acechange.io/connect-ai-agent/> · full reference:
<https://www.acechange.io/ai-agent-docs/>.

## License

MIT — see [`LICENSE`](LICENSE). Contributions welcome.

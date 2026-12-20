# Examples

- [`openai-functions.json`](openai-functions.json) — ready function-calling /
  tool schema (OpenAI-style). Drop into your agent's tools array.
- [`langchain_tools.py`](langchain_tools.py) — LangChain/LangGraph tool wrappers.
- Signing a raw request by hand: see [`../docs/AUTHENTICATION.md`](../docs/AUTHENTICATION.md)
  (curl / Python / TypeScript copy-paste).
- MCP: point your MCP client at `/mcp` (fixed header `Authorization: Bearer <key_id>:<secret>`, or HMAC) — see [`../docs/API.md`](../docs/API.md#mcp-model-context-protocol).

- [`accept_payments.py`](accept_payments.py) — accept payments: wallets, checkout, invoice, payment link, webhook check.
- [`send_payouts.py`](send_payouts.py) — send money and run the finances: customer, monthly plan, refund, payout, invoices from other agents, balance (test mode).

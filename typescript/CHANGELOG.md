# Changelog

## 0.1.0 (unreleased)
- Build your own payment platform: `createAccount` / `forAccount`, `platformFees`,
  `collectFees`, `createRestrictedKey`, `createCoupon`, carts with tax, `payments` / `payment`,
  `Idempotency-Key` (same in Python). Example: `examples/build_your_own_stripe.py`.
- The same signed call repeated within one second waits for the next second (the server
  accepts a signature once).
- Accept payments: `registerMerchant`/`setWallets`, checkout in USD/EUR/CHF, invoices,
  payment links, `acceptPayment`, webhook deliveries and `verifyWebhook` (same in Python).
  Guide: `docs/PAYMENTS.md`.
- Phase 1: non-custodial EOA wallet — encrypted keystore (AES-256-GCM), signed
  AceChange Agent API client, client-side policy, `pay()` (pay anyone) + `swap()`.
- Phase 2: real gasless EIP-712 swap signing; ERC-4337 smart-account + session-key
  + paymaster scaffold (integration points for audited infra).
- Phase 3: Python port (`acechange-agent-wallet`), agent-framework adapters
  (LangChain tools, OpenAI/Anthropic function schemas), audit/publish prep.
- ⚠ Pre-1.0: requires an independent security audit before mainnet use.

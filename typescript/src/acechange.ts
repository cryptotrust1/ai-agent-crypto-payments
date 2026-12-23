/**
 * Signed client for the AceChange Agent API (acechange-agent/v1).
 * Auth: HMAC-SHA256 over "METHOD\nROUTE\nTS\nBODY" keyed by sha256(secret),
 * matching FFE_Agent_Keys::authenticate() on the server.
 */
import { createHash, createHmac, timingSafeEqual } from 'node:crypto';

export interface AceChangeConfig {
  baseUrl: string;   // e.g. https://www.acechange.io
  keyId: string;     // ag_…
  secret: string;    // issued once by the operator
  account?: string;  // acct_… = act for one of your connected accounts (see forAccount)
}

/** Extra fields of checkouts and invoices. */
export interface PaymentExtras {
  coupon?: string; tax_percent?: string; tax_label?: string; metadata?: Record<string, unknown>;
  success_url?: string; cancel_url?: string;
  /** USD your platform earns on this payment (connected accounts only). */
  application_fee?: string;
}

const NS = '/wp-json/acechange-agent/v1';

export class AceChangeAgent {
  private sent = { ts: 0, signs: new Set<string>() }; // signatures used in the current second
  constructor(private cfg: AceChangeConfig) {}

  /** The same key, acting for a connected account: its payments go to ITS wallets. */
  forAccount(accountId: string): AceChangeAgent { return new AceChangeAgent({ ...this.cfg, account: accountId }); }

  private sign(method: string, route: string, ts: number, body: string): string {
    const key = createHash('sha256').update(this.cfg.secret).digest('hex');
    return createHmac('sha256', key).update(`${method}\n${route}\n${ts}\n${body}`).digest('hex');
  }

  /** Self-register a new agent key (the only call that needs no key). key_id + secret are shown once. */
  static async register(baseUrl: string, label = ''): Promise<any> {
    const res = await fetch(`${baseUrl.replace(/\/$/, '')}${NS}/agent/register`, {
      method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ label }),
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) throw new Error(`AceChange /agent/register → ${res.status}: ${JSON.stringify(data)}`);
    return data;
  }

  private async call(method: 'GET' | 'POST', path: string, json?: unknown, params?: Record<string, string | number>, idempotencyKey?: string): Promise<any> {
    const route = `${NS}${path}`; // signed route: no query string
    let ts = Math.floor(Date.now() / 1000);
    const body = json ? JSON.stringify(json) : '';
    // The server accepts one signature once, so the same call again must wait for the next second.
    if (this.sent.ts === ts && this.sent.signs.has(this.sign(method, route, ts, body))) {
      await new Promise((r) => setTimeout(r, Math.max(0, (ts + 1) * 1000 - Date.now())));
      ts = Math.max(Math.floor(Date.now() / 1000), ts + 1);
    }
    if (this.sent.ts !== ts) this.sent = { ts, signs: new Set() };
    const sign = this.sign(method, route, ts, body);
    this.sent.signs.add(sign);
    const headers: Record<string, string> = {
      'Content-Type': 'application/json',
      'X-Ace-Agent-Key': this.cfg.keyId,
      'X-Ace-Agent-Timestamp': String(ts),
      'X-Ace-Agent-Sign': sign,
    };
    if (this.cfg.account) headers['X-Ace-Account'] = this.cfg.account;
    if (idempotencyKey) headers['Idempotency-Key'] = idempotencyKey;
    const query = params ? '?' + new URLSearchParams(Object.entries(params).map(([k, v]): [string, string] => [k, String(v)])).toString() : '';
    const res = await fetch(`${this.cfg.baseUrl}${route}${query}`, { method, headers, body: body || undefined });
    const data = (res.headers.get('content-type') || '').includes('text/csv') ? { csv: await res.text() } : await res.json().catch(() => ({}));
    if (!res.ok) throw new Error(`AceChange ${path} → ${res.status}: ${JSON.stringify(data)}`);
    return data;
  }

  limits() { return this.call('GET', '/limits'); }

  // ---- cross-chain swaps on the main coins (BTC, USDT TRC20/ERC20, XMR, …) ----
  ffCurrencies() { return this.call('GET', '/ff/currencies'); }
  ffEstimate(p: { from: string; to: string; amount: number | string; type?: 'float' | 'fixed'; direction?: 'from' | 'to' }) { return this.call('POST', '/ff/estimate', p); }
  ffCreate(p: { from: string; to: string; amount: number | string; toAddress: string; est_usd: number; tag?: string; type?: 'float' | 'fixed'; direction?: 'from' | 'to'; idempotency_key?: string }) { return this.call('POST', '/ff/create', p); }
  ffStatus(orderId: string) { return this.call('GET', '/ff/status', undefined, { order: orderId }); }

  // ---- swaps on the full coin list (2,600+ coins and tokens, any to any, floating rate) ----
  xcCoins(p: { query?: string; limit?: number; offset?: number } = {}) { return this.call('GET', '/xc/coins', undefined, { query: p.query ?? '', limit: p.limit ?? 50, offset: p.offset ?? 0 }); }
  xcQuote(p: { from: string; to: string; amount: string }) { return this.call('POST', '/xc/quote', p); }
  xcCreate(p: { from: string; to: string; amount: string; toAddress: string; est_usd: number; refund_address?: string; tag?: string; min_receive?: string; idempotency_key?: string }) { return this.call('POST', '/xc/create', p); }
  xcStatus(orderId: string) { return this.call('GET', '/xc/status', undefined, { order: orderId }); }

  // ---- accept payments (gateway): the buyer pays YOUR wallet directly ----
  /** wallets: any of base, tron, solana, bitcoin_xpub, lightning_address. Returns webhook_secret once. */
  registerMerchant(p: { wallets: Record<string, string>; label?: string; webhook_url?: string }) { return this.call('POST', '/commerce/merchant', p); }
  /** Adding a wallet is free; changing or removing one needs the human owner's owner_token. */
  setWallets(p: { wallets?: Record<string, string>; settings?: Record<string, unknown>; owner_token?: string }) { return this.call('POST', '/commerce/merchant/wallets', p); }
  merchant() { return this.call('GET', '/commerce/merchant'); }
  networks() { return this.call('GET', '/commerce/networks'); }
  /** idempotencyKey: a retry with the same key returns the first answer, never a second payment. */
  createCheckout(p: { amount?: string; price_currency?: 'USD' | 'EUR' | 'CHF'; chain?: string; asset?: string; product_id?: string; pay_with?: string; expires_in?: number; test?: boolean; customer_id?: string; items?: ({ name: string; unit_price: string; quantity?: number } | { product_id: string; quantity?: number })[]; description?: string } & PaymentExtras, idempotencyKey?: string) { return this.call('POST', '/commerce/checkout', p, undefined, idempotencyKey); }
  /** Everything about one of your payments: state, items, discount, tax, metadata, refunds. */
  payment(orderId: string) { return this.call('GET', `/commerce/payments/${orderId}`); }
  payments(p: { status?: string; customer_id?: string; limit?: number; starting_after?: string; test?: '1' } = {}) { return this.call('GET', '/commerce/payments', undefined, p as Record<string, string | number>); }
  order(orderId: string) { return this.call('GET', '/commerce/order', undefined, { order: orderId }); }
  /** Accept an underpaid or late payment as paid. */
  acceptPayment(orderId: string) { return this.call('POST', '/commerce/accept', { order_id: orderId }); }
  createInvoice(p: { items: { name: string; quantity: number; unit_price: string }[]; currency?: 'USD' | 'EUR' | 'CHF'; due_in_days?: number; due_date?: string; buyer?: { name?: string; email?: string; reference?: string }; chains?: string[]; send_email?: boolean; customer_id?: string; bill_to_agent?: string; test?: boolean } & PaymentExtras) { return this.call('POST', '/commerce/invoice', p); }
  invoice(invoiceId: string) { return this.call('GET', '/commerce/invoice', undefined, { invoice: invoiceId }); }
  invoices(status?: string) { return this.call('GET', '/commerce/invoices', undefined, status ? { status } : undefined); }
  voidInvoice(invoiceId: string) { return this.call('POST', '/commerce/invoice/void', { invoice_id: invoiceId }); }
  /** The answer has embed_html: one line that puts a pay button on any website. */
  createPaymentLink(p: { name: string; amount: string; currency?: 'USD' | 'EUR' | 'CHF'; description?: string; chains?: string[]; redirect_url?: string; test?: boolean; allow_coupons?: boolean; tax_percent?: string; tax_label?: string; metadata?: Record<string, unknown>; application_fee?: string }) { return this.call('POST', '/commerce/link', p); }
  paymentLinks() { return this.call('GET', '/commerce/links'); }
  setPaymentLinkActive(linkId: string, active: boolean) { return this.call('POST', '/commerce/link/status', { link_id: linkId, active }); }
  webhookDeliveries() { return this.call('GET', '/commerce/webhooks'); }
  resendWebhook(eventId: string) { return this.call('POST', '/commerce/webhooks/resend', { event_id: eventId }); }

  createCoupon(p: { code?: string; percent_off?: string; amount_off?: string; currency?: 'USD' | 'EUR' | 'CHF'; max_redemptions?: number; expires_at?: string }) { return this.call('POST', '/commerce/coupons', p); }
  coupons() { return this.call('GET', '/commerce/coupons'); }
  deactivateCoupon(code: string) { return this.call('POST', '/commerce/coupons/deactivate', { code }); }

  // ---- build your own payment platform ----
  /** A seller on YOUR platform. Buyers pay the seller's wallets directly; your fee per payment is recorded
   *  and invoiced with collectFees(). Then: client.forAccount(accountId).createCheckout(…) */
  createAccount(p: { name: string; wallets: Record<string, string>; fee_percent?: string; fee_fixed?: string; webhook_url?: string }) { return this.call('POST', '/platform/accounts', p); }
  accounts(p: { limit?: number; starting_after?: string } = {}) { return this.call('GET', '/platform/accounts', undefined, p as Record<string, string | number>); }
  connectedAccount(accountId: string) { return this.call('GET', `/platform/accounts/${accountId}`); }
  updateAccount(accountId: string, p: Record<string, unknown>) { return this.call('POST', `/platform/accounts/${accountId}`, p); }
  platformFees(p: { account?: string; status?: string; test?: '1' } = {}) { return this.call('GET', '/platform/fees', undefined, p as Record<string, string>); }
  /** One invoice from you to the seller for all open fees. */
  collectFees(accountId: string, p: Record<string, unknown> = {}) { return this.call('POST', '/platform/fees/collect', { account: accountId, ...p }); }
  /** A second key with limited rights for a website or a sub-agent. The secret is shown once. */
  createRestrictedKey(p: { scopes: ('read' | 'payments:write' | 'customers:write' | 'subscriptions:write' | 'refunds:write' | 'payouts:write' | 'swaps:write' | 'platform:write')[]; label?: string; expires_in_days?: number; per_min?: number }) { return this.call('POST', '/keys/restricted', p); }
  restrictedKeys() { return this.call('GET', '/keys/restricted'); }
  revokeRestrictedKey(keyId: string) { return this.call('POST', '/keys/restricted/revoke', { key_id: keyId }); }

  // ---- money side: customers, subscriptions, refunds, payouts, reports ----
  // Refunds and payouts return the exact transfer; YOUR wallet signs and sends it,
  // then confirm* with the tx hash (Lightning: the preimage). AceChange never holds funds.
  createCustomer(p: { name?: string; email?: string; reference?: string; agent_key?: string; metadata?: Record<string, string | number | boolean> }) { return this.call('POST', '/commerce/customers', p); }
  customers(p: { email?: string; limit?: number; starting_after?: string } = {}) { return this.call('GET', '/commerce/customers', undefined, p as Record<string, string | number>); }
  updateCustomer(customerId: string, p: Record<string, unknown>) { return this.call('POST', `/commerce/customers/${customerId}`, p); }
  createSubscription(p: { amount: string; interval?: 'day' | 'week' | 'month' | 'year'; interval_count?: number; currency?: 'USD' | 'EUR' | 'CHF'; name?: string; customer_id?: string; customer?: Record<string, unknown>; trial_days?: number; days_until_due?: number; chains?: string[]; test?: boolean }) { return this.call('POST', '/commerce/subscriptions', p); }
  subscriptions(p: { status?: string; customer_id?: string } = {}) { return this.call('GET', '/commerce/subscriptions', undefined, p as Record<string, string>); }
  /** action: cancel | pause | resume | reactivate (at_period_end), or change amount / name / chains. */
  updateSubscription(subscriptionId: string, p: Record<string, unknown>) { return this.call('POST', `/commerce/subscriptions/${subscriptionId}`, p); }
  refund(p: { order_id: string; to_address: string; amount?: string; reason?: string }) { return this.call('POST', '/commerce/refunds', p); }
  confirmRefund(refundId: string, txHash: string) { return this.call('POST', `/commerce/refunds/${refundId}/confirm`, { tx_hash: txHash }); }
  cancelRefund(refundId: string) { return this.call('POST', `/commerce/refunds/${refundId}/cancel`, {}); }
  refunds(p: { order_id?: string; status?: string } = {}) { return this.call('GET', '/commerce/refunds', undefined, p as Record<string, string>); }
  /** {chain,to,amount} or {amount_fiat,currency}, or {pay:'inv_…'|'lnk_…'|'ord_…',chain} to pay another agent. */
  sendPayout(p: { chain?: string; to?: string; amount?: string; amount_fiat?: string; currency?: 'USD' | 'EUR' | 'CHF'; asset?: string; pay?: string; description?: string; idempotency_key?: string; test?: boolean }) { return this.call('POST', '/payouts', p); }
  sendBatch(payouts: Record<string, unknown>[], idempotencyKey?: string) { return this.call('POST', '/payouts/batch', idempotencyKey ? { payouts, idempotency_key: idempotencyKey } : { payouts }); }
  confirmPayout(payoutId: string, txHash: string) { return this.call('POST', `/payouts/${payoutId}/confirm`, { tx_hash: txHash }); }
  cancelPayout(payoutId: string) { return this.call('POST', `/payouts/${payoutId}/cancel`, {}); }
  payouts(p: { status?: string; batch_id?: string } = {}) { return this.call('GET', '/payouts', undefined, p as Record<string, string>); }
  /** Invoices other agents sent to you. */
  paymentRequests() { return this.call('GET', '/payment-requests'); }
  balance(test = false) { return this.call('GET', '/commerce/balance', undefined, test ? { test: '1' } : undefined); }
  transactions(p: { type?: string; since?: string; before?: string; limit?: number; format?: 'json' | 'csv' } = {}) { return this.call('GET', '/commerce/transactions', undefined, p as Record<string, string | number>); }
  /** Test payments only. */
  simulate(orderId: string, outcome: 'paid' | 'overpaid' | 'underpaid' | 'confirming' | 'expired' = 'paid') { return this.call('POST', '/commerce/test/simulate', { order_id: orderId, outcome }); }

  /** Check X-Ace-Signature: t=<unix>,v2=HMAC_SHA256(secret, t + "." + rawBody). */
  static verifyWebhook(signatureHeader: string, rawBody: string, webhookSecret: string, maxAge = 300): boolean {
    const parts: Record<string, string> = {};
    for (const kv of signatureHeader.split(',')) { const i = kv.indexOf('='); if (i > 0) parts[kv.slice(0, i)] = kv.slice(i + 1); }
    const t = Number(parts.t);
    if (!Number.isInteger(t) || Math.abs(Date.now() / 1000 - t) > maxAge || !parts.v2) return false;
    const mac = createHmac('sha256', webhookSecret).update(`${t}.${rawBody}`).digest('hex');
    return mac.length === parts.v2.length && timingSafeEqual(Buffer.from(mac), Buffer.from(parts.v2));
  }

  // ---- swaps (non-custodial; you sign the returned payload) ----
  swapQuote(p: { sell: string; buy: string; amount: string; taker: string }) { return this.call('POST', '/swap/quote', p); }
  swapSubmit(p: { signed: unknown; est_usd?: number }) { return this.call('POST', '/swap/submit', p); }

  // ---- pay anyone (non-custodial; returns a tx for you to sign) ----
  pay(p: { to: string; token: string; amount: string; from?: string; est_usd?: number; session?: string }) { return this.call('POST', '/pay', p); }

  // ---- wallet registry (public addresses + policy only) ----
  walletRegister(p: { owner_address: string; label?: string }) { return this.call('POST', '/wallet/register', p); }
  walletSession(p: { session_address: string; per_tx_usd?: number; daily_usd?: number; allowed_tokens?: string; allowed_recipients?: string; expires_in?: number; label?: string }) { return this.call('POST', '/wallet/session', p); }
  walletRevoke(p: { session_address: string }) { return this.call('POST', '/wallet/revoke', p); }

  provision() { return this.call('GET', '/wallet/provision'); }
}

/**
 * Signed client for the AceChange Agent API (acechange-agent/v1).
 * Auth: HMAC-SHA256 over "METHOD\nROUTE\nTS\nBODY" keyed by sha256(secret),
 * matching FFE_Agent_Keys::authenticate() on the server.
 */
import { createHash, createHmac } from 'node:crypto';

export interface AceChangeConfig {
  baseUrl: string;   // e.g. https://www.acechange.io
  keyId: string;     // ag_…
  secret: string;    // issued once by the operator
}

const NS = '/wp-json/acechange-agent/v1';

export class AceChangeAgent {
  constructor(private cfg: AceChangeConfig) {}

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

  private async call(method: 'GET' | 'POST', path: string, json?: unknown, params?: Record<string, string | number>): Promise<any> {
    const route = `${NS}${path}`; // signed route: no query string
    const ts = Math.floor(Date.now() / 1000);
    const body = json ? JSON.stringify(json) : '';
    const headers: Record<string, string> = {
      'Content-Type': 'application/json',
      'X-Ace-Agent-Key': this.cfg.keyId,
      'X-Ace-Agent-Timestamp': String(ts),
      'X-Ace-Agent-Sign': this.sign(method, route, ts, body),
    };
    const query = params ? '?' + new URLSearchParams(Object.entries(params).map(([k, v]): [string, string] => [k, String(v)])).toString() : '';
    const res = await fetch(`${this.cfg.baseUrl}${route}${query}`, { method, headers, body: body || undefined });
    const data = await res.json().catch(() => ({}));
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

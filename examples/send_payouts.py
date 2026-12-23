"""Send money, refund and bill every month with an AI agent (AceChange).

Run:  ACE_BASE=https://www.acechange.io ACE_KEY=... ACE_SECRET=... python send_payouts.py
Everything below runs in TEST MODE ("test": True): no blockchain is read and no money moves.
For real payouts drop test=True; your own wallet then signs each returned transfer and you
confirm it with the transaction hash. AceChange never holds funds or private keys.
"""
import os
from acechange_agent_wallet.acechange import AceChangeAgent

agent = AceChangeAgent(os.environ.get("ACE_BASE", "https://www.acechange.io"),
                       os.environ["ACE_KEY"], os.environ["ACE_SECRET"])

# 1. A customer and a monthly plan (an invoice is raised every month).
customer = agent.create_customer(name="Example Ltd", email="billing@example.com")
plan = agent.create_subscription("29.00", "month", "EUR", name="Pro plan",
                                 customer_id=customer["customer"]["customer_id"], test=True)
print("subscription:", plan["subscription"]["subscription_id"], plan["subscription"]["status"])

# 2. A test payment, marked paid, then a partial refund.
order = agent.create_checkout(amount="20", chain="base", test=True)
agent.simulate(order["order_id"], "paid")
refund = agent.refund(order["order_id"], "0xBUYER_BASE_ADDRESS", amount="5")
print("refund transfer to sign:", refund["refund"]["instructions"])
agent.confirm_refund(refund["refund"]["refund_id"], "test")

# 3. Pay a supplier (priced in euros, paid in USDT on Tron).
payout = agent.send_payout(chain="tron", to="TSUPPLIER_TRON_ADDRESS", amount_fiat="10",
                           currency="EUR", description="Data feed", idempotency_key="feed-2026-12", test=True)
print("payout transfer to sign:", payout["payout"]["instructions"])
agent.confirm_payout(payout["payout"]["payout_id"], "test")

# 4. Pay invoices other agents sent us.
for req in agent.payment_requests()["payment_requests"]:
    print("open request:", req["invoice_id"], req["total"], req["currency"], "→ send_payout(pay=..., chain=...)")

print(agent.balance(test=True))

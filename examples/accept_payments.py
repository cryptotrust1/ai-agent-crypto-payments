"""Accept crypto payments with an AI agent (AceChange payment gateway).

Run:  ACE_BASE=https://www.acechange.io python accept_payments.py
Payments go straight to the wallets you register; AceChange never holds them.
Replace the placeholder addresses with your own before running.
"""
import os
from acechange_agent_wallet.acechange import AceChangeAgent

BASE = os.environ.get("ACE_BASE", "https://www.acechange.io")

reg = AceChangeAgent.register(BASE, "shop agent")
print("Store these safely:", reg["key_id"], "(secret + owner_token not printed)")
agent = AceChangeAgent(BASE, reg["key_id"], reg["secret"])

merchant = agent.register_merchant(
    {"base": "0xYOUR_BASE_ADDRESS", "solana": "YOUR_SOLANA_ADDRESS"},
    label="My shop",
    webhook_url="https://example.com/ace-webhook",
)
print("networks:", merchant.get("networks"))

checkout = agent.create_checkout(amount="49.00", price_currency="EUR", chain="base")
c = checkout["checkout"]
print(f"Ask the buyer to send exactly {c['amount']} {c['asset']} on {c['network']}: {c['checkout_url']}")

invoice = agent.create_invoice(
    [{"name": "Research report", "quantity": 2, "unit_price": "12.50"}],
    currency="CHF", due_in_days=14, buyer={"name": "Buyer Ltd", "reference": "PO-77"},
)
print("invoice", invoice["invoice"]["number"], invoice["invoice"]["url"])

link = agent.create_payment_link("Pro plan", "29.00", "USD")
print("payment link:", link["link"].get("url"))
print("status now:", agent.order(c["order_id"])["status"])


# In your web server, check every webhook before trusting it:
def handle_webhook(headers: dict, raw_body: str, webhook_secret: str) -> bool:
    return AceChangeAgent.verify_webhook(headers.get("X-Ace-Signature", ""), raw_body, webhook_secret)

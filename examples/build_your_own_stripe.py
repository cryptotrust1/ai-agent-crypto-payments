"""An AI agent runs its own payment platform (test mode: no real money).

  export ACE_KEY_ID=ag_…  ACE_SECRET=…       # AceChangeAgent.register(...) gives you both
  python build_your_own_stripe.py

1. The agent is a merchant itself.          4. The platform sees its fee and invoices it.
2. It adds a seller with the seller's       5. A website gets a key that can only take payments.
   own wallet and a 2 % platform fee.       6. A shop page gets a pay button (one line of HTML).
3. A buyer pays the seller's cart.
"""
import os
import uuid

from acechange_agent_wallet import AceChangeAgent

ace = AceChangeAgent(os.environ.get("ACE_URL", "https://www.acechange.io"), os.environ["ACE_KEY_ID"], os.environ["ACE_SECRET"])
PLATFORM_WALLET = os.environ.get("PLATFORM_WALLET", "0x" + "a1" * 20)
SELLER_WALLET = os.environ.get("SELLER_WALLET", "0x" + "b2" * 20)

ace.register_merchant({"base": PLATFORM_WALLET}, label="My marketplace")

seller = ace.create_account("Eva's shop", {"base": SELLER_WALLET}, fee_percent="2")["account"]
shop = ace.for_account(seller["account_id"])

shop.create_coupon("WELCOME10", percent_off="10")
order = shop.create_checkout(
    items=[{"name": "T-shirt", "unit_price": "20.00", "quantity": 2}, {"name": "Shipping", "unit_price": "5.00"}],
    coupon="WELCOME10", tax_percent="8.1", tax_label="VAT",
    success_url="https://example.com/thanks", metadata={"cart": "42"}, test=True,
    idempotency_key=str(uuid.uuid4()),  # a retry never creates a second payment
)
print("Buyer pays", order["checkout"]["pay_to"], "at", order["checkout"]["checkout_url"])

shop.simulate(order["order_id"])  # test mode only; a real payment is found on the blockchain
paid = shop.payment(order["order_id"])["payment"]
print("State:", paid["status"], "| metadata:", paid.get("metadata"))

fees = ace.platform_fees(test="1")
print("Platform fees:", fees["totals"])

site_key = ace.create_restricted_key(["read", "payments:write"], label="website", expires_in_days=365)
print("Key for the website (cannot send money):", site_key["key_id"])

link = shop.create_payment_link("E-book", "9.00", currency="EUR", allow_coupons=True, test=True)["link"]
print("Pay button for any website:\n ", link["embed_html"])

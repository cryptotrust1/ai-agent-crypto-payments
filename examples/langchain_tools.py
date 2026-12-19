"""LangChain adapter — expose the AceChange agent wallet as LangChain tools.

An LLM agent (via LangChain) can then `pay`, `swap` on Base, and swap between
2,600+ coins and tokens non-custodially: the
wallet signs locally, AceChange screens + builds, the bot broadcasts.

    pip install ./python langchain-core   # from a clone of this repository (not on PyPI yet)
"""
import os
from langchain_core.tools import tool
from acechange_agent_wallet import AgentWallet, Policy

_wallet = AgentWallet.load(
    os.environ["WALLET_KEYSTORE"], os.environ["WALLET_PASS"],
    base_url=os.environ.get("ACECHANGE_URL", "https://www.acechange.io"),
    key_id=os.environ["ACE_AGENT_KEY"], secret=os.environ["ACE_AGENT_SECRET"],
    policy=Policy(per_tx_usd=25, daily_usd=100, allowed_tokens=["USDC", "WETH"]),
)


@tool
def pay_crypto(to: str, token: str, amount: str, est_usd: float) -> str:
    """Pay `amount` of `token` (USDC/WETH/ETH) to a Base address `to`. Non-custodial; returns the tx hash."""
    return _wallet.pay(to, token, amount, est_usd=est_usd, session=_wallet.address)


@tool
def swap_crypto(sell: str, buy: str, amount: str, est_usd: float) -> dict:
    """Swap `amount` of `sell` token for `buy` token on Base (gasless, no minimum). Returns the swap result."""
    return _wallet.swap(sell, buy, amount, est_usd=est_usd)


@tool
def find_swap_coin(query: str, limit: int = 20) -> dict:
    """Search the 2,600+ coins and tokens AceChange can swap; returns exact codes, network and memo policy."""
    return _wallet.api.xc_coins(query=query, limit=limit)


@tool
def quote_cross_chain_swap(from_code: str, to_code: str, amount: str) -> dict:
    """Quote a floating-rate swap between any two listed coins (amount in whole `from_code` units)."""
    return _wallet.api.xc_quote(from_code, to_code, amount)


@tool
def create_cross_chain_swap(from_code: str, to_code: str, amount: str, to_address: str, est_usd: float,
                            refund_address: str = "", to_tag: str = "") -> dict:
    """Create a swap order; returns the deposit address the agent must fund from its own wallet."""
    return _wallet.api.xc_create(from_code, to_code, amount, to_address, est_usd,
                                 refund_address=refund_address, tag=to_tag)


@tool
def cross_chain_swap_status(order_id: str) -> dict:
    """Status of a swap order created by this agent."""
    return _wallet.api.xc_status(order_id)


TOOLS = [pay_crypto, swap_crypto, find_swap_coin, quote_cross_chain_swap, create_cross_chain_swap, cross_chain_swap_status]
# e.g. agent = create_react_agent(llm, TOOLS)

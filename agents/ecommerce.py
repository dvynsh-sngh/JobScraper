"""E-commerce reseller — same graphs, different spec. Applier = sales agent
that takes orders (directive intent 'take_order' created by your WhatsApp
inbound webhook) and writes them to the datastore."""
from __future__ import annotations

import json
from typing import Optional

from langchain_core.tools import tool
from pydantic import BaseModel, Field

from core.spec import AgentSpec


class Product(BaseModel):
    url: str
    title: str
    price_text: str = Field("", description="raw price string on the card")
    category: str = ""


class ProductReport(BaseModel):
    url: str
    title: str
    category: str = ""
    cost_price: Optional[float] = None
    sell_price: Optional[float] = Field(None, description="cost + ~30% margin, rounded")
    margin_pct: Optional[float] = None


def good_margin(r: dict) -> list[str]:
    if (r.get("margin_pct") or 0) >= 30:
        return ["notify:whatsapp", "tag:posted"]
    return []


def render_card(r: dict, urgency: str) -> str:
    return f"🛍️ {r.get('title')}\nPrice: ₹{r.get('sell_price')}\nDM to order! {r.get('url')}"


# ---- sales-agent tools -------------------------------------------------------
_STORE = {"ref": None}   # injected by run.py so tools can write orders


@tool
def save_order(product_report_id: str, customer_name: str, customer_phone: str,
               address: str, quantity: int = 1) -> str:
    """Record a confirmed customer order in the datastore. Only call when
    phone AND address are known — otherwise ask the customer."""
    oid = _STORE["ref"].insert("orders", {
        "product_report_id": product_report_id, "customer_name": customer_name,
        "customer_phone": customer_phone, "address": address,
        "quantity": quantity, "status": "received"})
    return f"order saved: {oid}"


@tool
def get_product(report_id: str) -> str:
    """Fetch product details (price, title, url) for answering a customer."""
    return json.dumps(_STORE["ref"].get("reports", report_id) or {})


SPEC = AgentSpec(
    name="ecommerce",
    item_model=Product,
    report_model=ProductReport,
    crawl_targets=[
        # "https://www.meesho.com/<category-page>",
    ],
    extract_prompt="Extract every product card on this listing page.",
    enrich_prompt=("Build a product report: parse cost_price from price_text, "
                   "set sell_price = cost * 1.3 rounded to 9, margin_pct accordingly."),
    rank_prompt="Score 0-100 by resale attractiveness. Category = product category.",
    rules=[good_margin],
    render=render_card,
    applier_prompt=(
        "You are a friendly sales agent. The directive context contains a customer "
        "message about a product. Use get_product for details, answer their "
        "question, and once name+phone+address+quantity are confirmed, save_order. "
        "If anything is missing, end with NEEDS_HUMAN listing what to ask."
    ),
    applier_tools=[save_order, get_product],
)

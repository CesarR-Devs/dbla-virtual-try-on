"""Read explicitly linked Shopify orders. All network operations are queries."""

import json
import re
from urllib.error import URLError
from urllib.request import HTTPRedirectHandler, Request, build_opener

from app.hub import now

SHOPIFY_API_VERSION = "2026-10"
QUERY = """
query OrderForStudio($id: ID!) {
  order(id: $id) {
    id name displayFinancialStatus cancelledAt
    disputes { id initiatedAs status }
    transactions(first: 100) {
      id kind status test processedAt
      amountSet { shopMoney { amount currencyCode } }
    }
  }
}
"""


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, request, fp, code, msg, headers, newurl):
        return None


def link(shop, order):
    if not isinstance(shop, str) or not isinstance(order, str):
        raise ValueError("Enter your Shopify store and order ID.")
    shop = shop.strip().lower()
    order = order.strip().removeprefix("gid://shopify/Order/")
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,62}\.myshopify\.com", shop):
        raise ValueError("Enter the store's myshopify.com domain.")
    if not re.fullmatch(r"[0-9]{1,25}", order):
        raise ValueError("Enter the numeric order ID from its Shopify admin URL.")
    return {"shop": shop, "order": order, "snapshot": None}


def fetch(linked, token):
    if not token:
        raise ValueError("Add a Shopify read-access token in Settings to sync transactions.")
    data = link(linked["shop"], linked["order"])
    oid = "gid://shopify/Order/" + data["order"]
    endpoint = f"https://{data['shop']}/admin/api/{SHOPIFY_API_VERSION}/graphql.json"
    request = Request(endpoint, method="POST", data=json.dumps({"query": QUERY, "variables": {"id": oid}}).encode(),
                      headers={"Content-Type": "application/json", "X-Shopify-Access-Token": token})
    try:
        with build_opener(NoRedirect()).open(request, timeout=25) as response:
            payload = json.load(response)
    except (URLError, TimeoutError):
        raise ValueError("Shopify did not respond. Check the store, token and order access.") from None
    order = (payload.get("data") or {}).get("order")
    if payload.get("errors") or not isinstance(order, dict) or order.get("id") != oid:
        raise ValueError("Shopify could not read this order. Check order permissions and the order ID.")
    payments = []
    issues = []
    if order.get("cancelledAt"):
        issues.append("Order cancelled")
    if order.get("displayFinancialStatus") in {"REFUNDED", "PARTIALLY_REFUNDED", "VOIDED"}:
        issues.append(order["displayFinancialStatus"])
    disputes = order.get("disputes", [])
    for dispute in disputes:
        if dispute["status"] in {"ACCEPTED", "LOST", "CHARGE_REFUNDED"}:
            issues.append(f"{dispute['id']} {dispute['status']}")
    for item in order["transactions"]:
        if item["status"] != "SUCCESS" or item["test"]:
            continue
        if item["kind"] == "REFUND":
            issues.append(item["id"])
        if item["kind"] not in {"SALE", "CAPTURE"}:
            continue
        amount = item["amountSet"]["shopMoney"]
        payments.append({"reference": item["id"], "amount": amount["amount"],
                         "currency": amount["currencyCode"], "at": item["processedAt"]})
    active = [entry for entry in disputes if entry["status"] not in {
        "ACCEPTED", "LOST", "CHARGE_REFUNDED", "PREVENTED", "WON",
    }]
    return {"name": order["name"], "financial_status": order["displayFinancialStatus"],
            "payments": payments, "reversals": bool(issues), "issue": "|".join(sorted(issues)),
            "disputes": disputes, "active_disputes": active, "at": now()}

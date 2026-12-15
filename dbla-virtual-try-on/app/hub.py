"""Private commission records and the conditions for production and dispatch."""

import json
import re
import sqlite3
from contextlib import closing
from datetime import date, datetime, timezone
from decimal import Decimal, InvalidOperation
from uuid import uuid4


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def text(value, label, maximum=300, required=True):
    value = value.strip() if isinstance(value, str) else ""
    if not value and required:
        raise ValueError(f"Enter {label}.")
    if len(value) > maximum:
        raise ValueError(f"Keep {label} under {maximum} characters.")
    return value


def day(value, label, required=False):
    value = text(value, label, 10, required)
    if value:
        return date.fromisoformat(value).isoformat()
    return ""


def cents(value):
    try:
        amount = Decimal(str(value))
        if amount.is_finite() and 0 < amount <= 1_000_000 and amount == amount.quantize(Decimal(".01")):
            return int(amount * 100)
    except InvalidOperation:
        pass
    raise ValueError("Enter a positive amount with up to two decimal places.")


def asset(record, identifier, kinds=()):
    for entry in record["files"]:
        if entry["id"] == identifier and (not kinds or entry["kind"] in kinds):
            return entry
    raise ValueError("Choose a file from this client's record.")


def readiness(record):
    design, terms, final = (record[field][-1] if record[field] else None for field in ("designs", "agreements", "finals"))
    agreement_matches = bool(design and terms and terms["design"] == design["version"] and
                             terms.get("plan", 0) == record.get("plan_revision", 0) and terms["accepted"])
    payments = record["payments"]
    # The plan itself is itemized. A pending, refunded or removed payment never counts.
    paid = [entry for entry in payments if entry.get("status") == "confirmed"]
    return {
        "design": bool(design and design["approved"]),
        "agreement": agreement_matches,
        "initial": bool(payments and payments[0] in paid),
        "fully_paid": bool(payments and len(payments) == len(paid)),
        "final": bool(final and final["approved"] and design and final["design"] == design["version"]),
        "blocked": bool(record["dispute"] or record.get("payment_hold") or
                        (((record["shopify"] or {}).get("snapshot") or {}).get("active_disputes"))),
        "paid_count": len(paid),
        "paid_cents": sum(entry["cents"] for entry in paid),
        "total_cents": sum(entry["cents"] for entry in payments),
    }


def summary(record):
    state = readiness(record)
    if record["shipment"]:
        action = "Review payment dispute" if state["blocked"] else "Shipped"
    elif state["blocked"]:
        action = "Review payment hold"
    elif not state["design"]:
        action = "Review the design"
    elif not state["agreement"]:
        action = "Record agreement acceptance"
    elif not state["initial"]:
        action = "Confirm the first payment"
    elif not record["started_at"]:
        action = "Review before starting production"
    elif not state["final"]:
        action = "Record final photo approval"
    elif not state["fully_paid"]:
        action = "Check remaining payments"
    else:
        action = "Review before shipping"
    return {**{key: record[key] for key in ("id", "name", "email", "event", "target_ship", "followup", "started_at", "shipment")},
            "dispute_deadline": (record["dispute"] or {}).get("deadline", ""), "next": action, **state}


class Hub:
    def __init__(self, root):
        self.root = root
        self.root.mkdir(parents=True, exist_ok=True)
        self.db = root / "commissions.db"
        with closing(self._connect()) as conn, conn:
            conn.execute("CREATE TABLE IF NOT EXISTS commissions (id TEXT PRIMARY KEY, record TEXT NOT NULL)")

    def _connect(self):
        return sqlite3.connect(self.db)

    @staticmethod
    def _load(conn, identifier):
        found = conn.execute("SELECT record FROM commissions WHERE id = ?", (identifier,)).fetchone()
        if not found:
            raise ValueError("Choose a client file.")
        return json.loads(found[0])

    def get(self, identifier):
        with closing(self._connect()) as conn:
            return self._load(conn, identifier)

    def list(self):
        with closing(self._connect()) as conn:
            items = [summary(json.loads(row[0])) for row in conn.execute("SELECT record FROM commissions")]
        return sorted(items, key=lambda row: (not row["blocked"], bool(row["shipment"]),
                                               row["dispute_deadline"] or row["followup"] or row["target_ship"] or "9999",
                                               row["name"].casefold()))

    def create(self, data):
        record = dict(id=uuid4().hex, files=[], emails=[], designs=[], agreements=[], finals=[], payments=[],
                      dispute=None, dispute_history=[], payment_hold="", shopify=None, started_at="", shipment=None,
                      plan_revision=0,
                      generation=None, timeline=[])
        update_details(record, data)
        self._event(record, "Client file created")
        with closing(self._connect()) as conn, conn:
            conn.execute("INSERT INTO commissions VALUES (?, ?)", (record["id"], json.dumps(record)))
        return record

    def update(self, identifier, change):
        with closing(self._connect()) as conn, conn:
            conn.execute("BEGIN IMMEDIATE")
            record = self._load(conn, identifier)
            description = change(record)
            if description:
                self._event(record, description)
                conn.execute("UPDATE commissions SET record = ? WHERE id = ?", (json.dumps(record), identifier))
            return record

    @staticmethod
    def _event(record, description):
        record["timeline"].append({"at": now(), "event": description})


def update_details(record, data):
    event = day(data.get("event"), "the event date")
    target = day(data.get("target_ship"), "the target ship date")
    if event and target and target > event:
        raise ValueError("The target ship date must be on or before the event date.")
    email = text(data.get("email"), "the email address", required=False)
    if email and not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", email):
        raise ValueError("Enter a valid email address.")
    record.update(name=text(data.get("name"), "the client name"), email=email, event=event, target_ship=target,
                  followup=day(data.get("followup"), "the follow-up date"),
                  brief=text(data.get("brief"), "the client brief", 14000, required=False))
    return "Client details updated"


def add_design(record, data):
    if record["shipment"]:
        raise ValueError("This commission has already shipped.")
    image = asset(record, data.get("image"), ("design", "reference"))
    record["designs"].append({
        "version": len(record["designs"]) + 1, "image": image["id"], "approved": None,
        "materials": {key: text(data.get(key), key, 1500, required=False) for key in
                      ("fabric", "lace", "color", "finish", "notes")}, "created": now(),
        "options": {key: text(data.get(f"{key}_options"), f"{key} options", 1500, required=False) for key in
                    ("fabric", "lace", "color", "finish")},
    })
    return "Design version saved"


def reject_design(record, data):
    if record["shipment"]:
        raise ValueError("This commission has already shipped.")
    designs = record["designs"]
    if not designs or designs[-1]["version"] != data.get("version"):
        raise ValueError("Refresh and choose the current design.")
    design = designs[-1]
    if design["approved"] or design.get("rejection"):
        raise ValueError("A decision is already recorded for this design. Save a new version to record another decision.")
    design["rejection"] = {
        "reason": text(data.get("reason"), "why the customer requested changes", 4000),
        "recorded_at": now(),
    }
    return f"Customer requested changes to design v{design['version']}"


def label_reference(record, data):
    image = asset(record, data.get("file"), ("reference",))
    image["label"] = text(data.get("label"), "the reference label", 500)
    return "Photo reference labeled"


def add_agreement(record, data):
    if record["shipment"] or not record["designs"] or not record["payments"]:
        raise ValueError("Save the design and payment schedule before adding the agreement.")
    document = asset(record, data.get("document"), ("document",))
    record["agreements"].append({
        "version": len(record["agreements"]) + 1, "design": record["designs"][-1]["version"],
        "plan": record.get("plan_revision", 0),
        "document": document["id"], "accepted": None, "created": now(),
    })
    return "Agreement version saved"


def record_approval(record, data, category):
    versions = record[category]
    if not versions or versions[-1]["version"] != data.get("version"):
        raise ValueError("Refresh and choose the current version.")
    entry = versions[-1]
    if category == "designs" and entry.get("rejection"):
        raise ValueError("Save a revised design before recording approval.")
    if category == "agreements" and (entry["design"] != record["designs"][-1]["version"] or
                                     entry.get("plan", 0) != record.get("plan_revision", 0)):
        raise ValueError("Create an agreement for the current design and payment schedule.")
    key = "accepted" if category == "agreements" else "approved"
    if entry[key]:
        raise ValueError("Approval is already recorded for this version.")
    proof = asset(record, data.get("proof"), ("document", "email", "proof"))
    entry[key] = {"proof": proof["id"], "by": text(data.get("by"), "the customer's name"),
                  "date": day(data.get("date"), "the approval date", True), "recorded_at": now(),
                  "note": text(data.get("note"), "approval notes", 1200, required=False)}
    return {"designs": "Design approval recorded", "agreements": "Agreement acceptance recorded",
            "finals": "Final photo approval recorded"}[category]


def add_final(record, data):
    if not record["started_at"] or record["shipment"]:
        raise ValueError("Record final photos during production, before shipment.")
    assets = data.get("photos")
    if not isinstance(assets, list) or not 1 <= len(assets) <= 20 or len(set(assets)) != len(assets):
        raise ValueError("Choose one to twenty distinct photos of the finished gown.")
    photos = [asset(record, identifier, ("final",))["id"] for identifier in assets]
    record["finals"].append({"version": len(record["finals"]) + 1, "photos": photos,
                             "design": record["designs"][-1]["version"], "approved": None, "created": now()})
    return "Final photo set recorded"


def set_plan(record, data):
    if record["shipment"] or any(entry.get("status") for entry in record["payments"]):
        raise ValueError("Keep the original schedule after a payment has been recorded.")
    entries = data.get("entries")
    currency = text(data.get("currency"), "the currency", 3).upper()
    if not re.fullmatch("[A-Z]{3}", currency) or not isinstance(entries, list) or not 1 <= len(entries) <= 36:
        raise ValueError("Enter a currency and between one and 36 installments.")
    payments = [{"number": i, "cents": cents(value.get("amount")),
                 "due": day(value.get("due"), "the due date"), "status": ""}
                for i, value in enumerate(entries, 1)]
    if record.get("currency") == currency and record["payments"] == payments:
        return None
    record["currency"] = currency
    record["payments"] = payments
    record["plan_revision"] = record.get("plan_revision", 0) + 1
    return "Payment schedule saved"


def record_payment(record, data, source="Recorded from Shopify"):
    number = data.get("number")
    entries = record["payments"]
    if type(number) is not int or not 1 <= number <= len(entries):
        raise ValueError("Choose an installment.")
    entry = entries[number - 1]
    if entry["status"] == "confirmed":
        raise ValueError("This installment is already confirmed.")
    transaction = text(data.get("reference"), "the Shopify transaction reference")
    used = [value for other in entries for value in [other, *other.get("history", [])]]
    if any(other.get("reference", "").casefold() == transaction.casefold() for other in used):
        raise ValueError("This Shopify transaction has already been recorded.")
    received = cents(data.get("amount"))
    if received != entry["cents"]:
        raise ValueError("The payment amount must match the selected installment.")
    previous = list(entry.get("history", []))
    if entry["status"]:
        previous.append({key: value for key, value in entry.items() if key != "history"})
    entry.update(reference=transaction, source=source, status="confirmed", received_at=now(), history=previous)
    return f"Installment {number} confirmed"


def reverse_payment(record, data):
    number = data.get("number")
    if type(number) is not int or not 1 <= number <= len(record["payments"]):
        raise ValueError("Choose an installment.")
    entry = record["payments"][number - 1]
    if entry["status"] != "confirmed":
        raise ValueError("Choose a confirmed payment to record its reversal.")
    entry.update(status="reversed", reversal=text(data.get("reason"), "the reversal reference"), reversed_at=now())
    return f"Installment {number} reversed"


def set_dispute(record, data):
    if data.get("open") is True:
        if record["dispute"]:
            raise ValueError("This commission already has an open dispute.")
        reference = text(data.get("reference"), "the dispute reference")
        deadline = day(data.get("deadline"), "the response deadline")
        record["dispute"] = {"reference": reference, "deadline": deadline, "opened_at": now()}
        return "Payment dispute recorded"
    if not record["dispute"]:
        raise ValueError("There is no open dispute.")
    outcome = text(data.get("outcome"), "the dispute outcome", 28)
    if outcome not in {"won", "lost", "other"}:
        raise ValueError("Choose a verified outcome.")
    detail = text(data.get("note"), "how the dispute was resolved", 1200)
    record.setdefault("dispute_history", []).append({**record["dispute"], "outcome": outcome,
                                                      "resolution": detail, "closed_at": now()})
    record["dispute"] = None
    if outcome != "won":
        record["payment_hold"] = detail
    return f"Dispute closed ({outcome}): {detail}"


def clear_payment_hold(record, data):
    if not record["payment_hold"]:
        raise ValueError("There is no payment hold.")
    note = text(data.get("note"), "how the balance was verified in Shopify", 1200)
    record["payment_hold"] = ""
    record["shopify_issue_ack"] = ((record["shopify"] or {}).get("snapshot") or {}).get("issue", "")
    return f"Payment hold cleared: {note}"


def start_production(record):
    state = readiness(record)
    if not all(state[key] for key in ("design", "agreement", "initial")) or state["blocked"]:
        raise ValueError("Confirm design approval, agreement acceptance and the first payment before production.")
    if record["started_at"]:
        raise ValueError("Production has already been recorded.")
    record["started_at"] = now()
    return "Production started"


def ship(record, data):
    state = readiness(record)
    if not record["started_at"] or record["shipment"] or state["blocked"] or not all(
        state[key] for key in ("design", "agreement", "fully_paid", "final")
    ):
        raise ValueError("Shipping requires current approvals, all payments confirmed and a clear dispute check.")
    record["shipment"] = {"carrier": text(data.get("carrier"), "the carrier"),
                          "tracking": text(data.get("tracking"), "the tracking number"), "at": now()}
    return "Shipment recorded"

import json
from email.message import EmailMessage
from pathlib import Path
from zipfile import ZipFile

from PIL import Image

from app import hub_mail, hub_shopify
from app.window import Api


def test_customer_feedback_is_saved_and_revises_the_rejected_design(tree, tmp_path):
    api = Api(tree.settings, scan_on_start=False)
    key = api.studio_action("create", None, {"name": "Test Client"})["client"]["id"]

    def action(name, **options):
        return api.studio_action(name, key, options)

    for name, kind in (("old-design.jpg", "design"), ("lace-detail.jpg", "reference")):
        photo = tmp_path / name
        Image.new("RGB", (40, 60), "ivory").save(photo)
        api._pick_hub_files = lambda _, photo=photo: [photo]
        action("import_files", kind=kind)
    design, other = action("load")["client"]["files"]
    action("save_design", image=design["id"])
    reason = "The train is too long. Keep the original neckline."
    assert "error" in action("reject_design", version=2, reason=reason)
    assert "error" in action("reject_design", version=1, reason="  ")
    assert action("reject_design", version=1, reason=reason)["client"]["designs"][0]["rejection"]["reason"] == reason
    assert not action("load")["status"]["design"]
    assert "Save a revised design" in action("approve_design", version=1)["error"]

    result = action("generate", engine="manual", refs=[other["id"]], brief="")
    revision = result["client"]["generation"]
    assert result["staged"] and revision["revision_of"] == 1
    job = api._hub_files / key / "jobs" / revision["id"]
    prompt = (job / "prompt.txt").read_text(encoding="utf-8")
    assert reason in prompt
    assert f"The previous design is the first image, {Path(design['path']).name}" in prompt
    assert prompt.index(design["name"]) < prompt.index(other["name"])
    assert action("save_design", image=other["id"])["client"]["designs"][-1]["version"] == 2
    next_job = action("generate", engine="manual", refs=[other["id"]], brief="A new design")
    assert next_job["client"]["generation"]["revision_of"] is None


def test_full_commission_keeps_documents_and_holds_shipping(tree, tmp_path):
    api = Api(tree.settings, scan_on_start=False)
    client = api.studio_action("create", None, {"name": "Test Client", "email": "test@example.invalid",
                                                "event": "2027-09-20"})["client"]
    key = client["id"]

    def action(name, **settings):
        return api.studio_action(name, key, settings)

    def imported(path, kind):
        api._pick_hub_files = lambda _: [path]
        output = action("import_files", kind=kind)["client"]
        return output["files"][-1]["id"]

    photo = tmp_path / "gown.jpg"
    Image.new("RGB", (64, 96), "ivory").save(photo)
    agreement = tmp_path / "agreement.txt"
    agreement.write_text("Test agreement — version 1", encoding="utf-8")
    original = EmailMessage()
    original["From"] = "Test Client <test@example.invalid>"
    original["Subject"] = "I approve the gown design"
    original.set_content("Please use the lace shown in my attachment.")
    original.add_attachment(photo.read_bytes(), maintype="image", subtype="jpeg", filename="lace.jpg")
    mail = tmp_path / "message.eml"
    mail.write_bytes(original.as_bytes())
    api._pick_hub_files = lambda _: [mail]
    inbox = action("import_mail")["client"]
    proof = inbox["emails"][0]["file"]
    assert len(action("import_mail")["client"]["emails"]) == 1
    design_image = imported(photo, "design")
    paper = imported(agreement, "document")
    profile = {"proof": proof, "by": "Test Client", "date": "2027-02-10", "version": 1}
    assert "error" in action("start")
    action("save_design", image=design_image, fabric="Matte satin", lace="Floral")
    assert "error" in action("save_agreement", document=paper)
    action("approve_design", **profile)
    action("payment_plan", currency="USD", entries=[{"amount": "520"}, {"amount": "520"}])
    action("save_agreement", document=paper)
    action("accept_agreement", **profile)
    assert "error" in action("start")
    action("confirm_payment", number=1, amount="520", reference="TEST-1")
    assert "error" in action("confirm_payment", number=2, amount="520", reference="TEST-1")
    assert action("start")["client"]["started_at"]
    final_photo = imported(photo, "final")
    action("save_finals", photos=[final_photo])
    action("approve_finals", **profile)
    assert "error" in action("ship", carrier="Test carrier", tracking="T123")
    action("confirm_payment", number=2, amount="520", reference="TEST-2")
    action("dispute", open=True, reference="DISPUTE-1", deadline="2027-05-01")
    assert "error" in action("ship", carrier="Test carrier", tracking="T123")
    action("dispute", open=False, outcome="lost", note="Refund recorded for testing.")
    assert action("load")["status"]["blocked"]
    action("reverse_payment", number=2, reason="Refund reference R1")
    action("clear_hold", note="Verified with Shopify test record.")
    assert "error" in action("ship", carrier="Test carrier", tracking="T123")
    action("confirm_payment", number=2, amount="520", reference="TEST-3")
    assert action("ship", carrier="Test carrier", tracking="T123")["client"]["shipment"]["tracking"] == "T123"
    archive = Path(action("export", files=[proof, paper])["path"])
    assert archive.is_relative_to(tree.settings.work) and not archive.is_relative_to(tree.settings.output)
    with ZipFile(archive) as bundle:
        saved = json.loads(bundle.read("commission-record.json"))
        assert saved["dispute_history"][0]["reference"] == "DISPUTE-1"
        assert len([name for name in bundle.namelist() if name.startswith("files/")]) == 2
        assert "lace.jpg" not in " ".join(bundle.namelist())
    reopened = Api(tree.settings, scan_on_start=False)
    assert reopened.studio_action("load", key)["client"]["shipment"]["tracking"] == "T123"


def test_shopify_matches_only_successful_live_payments(monkeypatch):
    endpoint = "https://test-shop.myshopify.com/admin/api/2026-10/graphql.json"
    order = "gid://shopify/Order/123"

    def transaction(identifier, kind, status, test=False):
        return {"id": identifier, "kind": kind, "status": status, "test": test, "processedAt": None,
                "amountSet": {"shopMoney": {"amount": "50.00", "currencyCode": "USD"}}}

    payload = {"data": {"order": {"id": order, "name": "#123", "displayFinancialStatus": "PARTIALLY_REFUNDED",
                                  "disputes": [{"id": "d1", "status": "NEEDS_RESPONSE", "initiatedAs": "CHARGEBACK"},
                                               {"id": "d2", "status": "WON", "initiatedAs": "CHARGEBACK"}],
                                  "transactions": [transaction("one", "SALE", "SUCCESS"),
                                                   transaction("two", "AUTHORIZATION", "SUCCESS"),
                                                   transaction("three", "CAPTURE", "PENDING"),
                                                   transaction("four", "CAPTURE", "SUCCESS", True)]}}}

    class Opener:
        def open(self, request, timeout):
            from io import BytesIO

            assert request.full_url == endpoint and timeout
            assert json.loads(request.data)["variables"] == {"id": order}
            return BytesIO(json.dumps(payload).encode())

    monkeypatch.setattr(hub_shopify, "build_opener", lambda _: Opener())
    snapshot = hub_shopify.fetch(hub_shopify.link("test-shop.myshopify.com", "123"), "fixture")
    assert [entry["reference"] for entry in snapshot["payments"]] == ["one"]
    assert [entry["id"] for entry in snapshot["active_disputes"]] == ["d1"]
    assert snapshot["reversals"]


def test_ship_rechecks_shopify_and_keeps_new_dispute_open(tree, monkeypatch):
    api = Api(tree.settings, scan_on_start=False)
    key = api.studio_action("create", None, {"name": "Test client"})["client"]["id"]
    api.studio_action("shopify_link", key, {"shop": "test-shop.myshopify.com", "order": "123"})
    monkeypatch.setattr(api._preferences, "key", lambda _: "fixture")
    monkeypatch.setattr(hub_shopify, "fetch", lambda *_: {
        "name": "#123", "financial_status": "PAID", "payments": [], "reversals": False, "issue": "",
        "disputes": [{"id": "d1", "status": "NEEDS_RESPONSE", "initiatedAs": "CHARGEBACK"}],
        "active_disputes": [{"id": "d1", "status": "NEEDS_RESPONSE", "initiatedAs": "CHARGEBACK"}],
        "at": "2026-12-04T08:00:00+00:00",
    })
    response = api.studio_action("ship", key, {"carrier": "Test", "tracking": "TEST"})
    assert response["warning"] and response["status"]["blocked"]
    assert api.studio_action("load", key)["client"]["shipment"] is None


def test_inbox_stays_read_only_and_fetches_one_message(monkeypatch):
    raw = b"From: Client <test@example.invalid>\r\nSubject: My dress\r\n\r\nReference\r\n"
    settings = hub_mail.configuration({"host": "imap.example.com", "address": "shop@example.com", "auth": "app_password"})

    class Mail:
        def __init__(self, host, ssl_context, timeout):
            assert host == "imap.example.com" and ssl_context and timeout

        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def login(self, address, secret):
            assert (address, secret) == ("shop@example.com", "fixture-only")

        def select(self, name, readonly):
            assert name == "INBOX" and readonly
            return "OK", []

        def response(self, key):
            assert key == "UIDVALIDITY"
            return key, [b"123"]

        def uid(self, command, key, query):
            if command == "search":
                return "OK", [b"42"]
            if query == "(RFC822.SIZE)":
                return "OK", [f"1 (UID 42 RFC822.SIZE {len(raw)})".encode()]
            if "HEADER.FIELDS" in query:
                return "OK", [(b"1 (BODY[HEADER.FIELDS (FROM SUBJECT DATE)]", raw), b" UID 42)"]
            assert "BODY.PEEK" in query
            return "OK", [(b"1 (UID 42)", raw)]

    monkeypatch.setattr(hub_mail.imaplib, "IMAP4_SSL", Mail)
    inbox = hub_mail.messages(settings, "fixture-only")
    assert inbox["messages"][0]["id"] == "42"
    assert hub_mail.retrieve(settings, "fixture-only", "123", "42") == ("inbox-42.eml", raw)

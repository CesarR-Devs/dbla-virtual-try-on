"""Desktop bridge for the private store workspace."""

import logging
import os
import sqlite3
import subprocess
import webbrowser
from functools import cached_property
from urllib.parse import quote, urlencode
from uuid import uuid4

from app import hub, hub_files, hub_mail, hub_shopify
from app.generators.chatgpt_web import BROWSER_ENGINES, DOWNLOAD_DIR, fill_chatgpt_draft

logger = logging.getLogger(__name__)
EDITS = {
    "details": hub.update_details, "save_design": hub.add_design, "save_agreement": hub.add_agreement,
    "save_finals": hub.add_final, "payment_plan": hub.set_plan, "confirm_payment": hub.record_payment,
    "reverse_payment": hub.reverse_payment, "dispute": hub.set_dispute, "clear_hold": hub.clear_payment_hold,
    "ship": hub.ship, "label_reference": hub.label_reference, "reject_design": hub.reject_design,
}
APPROVALS = {"approve_design": "designs", "accept_agreement": "agreements", "approve_finals": "finals"}


class HubApi:
    @cached_property
    def _hub(self):
        return hub.Hub(self.settings.work / "store-workspace")

    @property
    def _hub_files(self):
        return self._hub.root / "clients"

    def studio_action(self, action, identifier=None, options=None):
        options = options if isinstance(options, dict) else {}
        try:
            if action == "list":
                return {"clients": self._hub.list()}
            if action == "mail_settings":
                return {"mail": self._preferences.studio_mail(), "ready": bool(self._preferences.key("mail"))}
            if action == "save_mail_settings":
                settings = hub_mail.configuration(options)
                self._preferences.set_studio_mail(settings)
                return {"mail": settings, "ready": bool(self._preferences.key("mail"))}
            if action == "read_inbox":
                return hub_mail.messages(self._preferences.studio_mail(), self._preferences.key("mail"))
            if action == "create":
                record = self._hub.create(options)
                return {"client": record, "status": hub.summary(record)}
            record = self._hub.get(identifier)
            result = self._studio_client(action, record, options)
            if "client" in result:
                result["status"] = hub.summary(result["client"])
            return result
        except (ValueError, UnicodeError) as exc:
            return {"error": str(exc)}
        except (OSError, sqlite3.Error, KeyError, TypeError, RuntimeError):
            logger.exception("Could not complete a studio workspace operation")
            return {"error": "The operation could not be completed. Check your files or Settings and try again."}

    def _studio_client(self, action, record, options):
        identifier = record["id"]
        if action == "load":
            return {"client": record}
        if action == "ship" and record["shopify"] and self._preferences.key("shopify"):
            synced = self._studio_shopify("shopify_sync", record, {})["client"]
            if hub.readiness(synced)["blocked"]:
                return {"client": synced, "warning": "The latest Shopify check placed this shipment on hold."}
        if action in EDITS:
            return {"client": self._hub.update(identifier, lambda current: EDITS[action](current, options))}
        if action in APPROVALS:
            return {"client": self._hub.update(identifier, lambda current: hub.record_approval(
                current, options, APPROVALS[action]))}
        if action == "start":
            return {"client": self._hub.update(identifier, hub.start_production)}
        if action in {"import_files", "import_mail"}:
            kind = options.get("kind") if action == "import_files" else "email"
            return self._import_studio_files(identifier, kind)
        if action == "save_inbox_message":
            settings = self._preferences.studio_mail()
            if any(settings.get(key) != options.get(key) for key in ("host", "address")):
                raise ValueError("The mailbox changed. Refresh the inbox before importing.")
            filename, content = hub_mail.retrieve(settings, self._preferences.key("mail"),
                                                  options.get("identity"), options.get("message_id"))
            return {"client": self._hub.update(identifier, lambda current: hub_files.import_mail(
                self._hub_files, current, filename, content))}
        if action in {"preview", "open_file"}:
            attachment = hub.asset(record, options.get("file"))
            path = self._hub_files / identifier / attachment["path"]
            if action == "preview":
                return {"preview": self._preview_path(path, thumbnail=not options.get("large"))}
            os.startfile(path)
            return {"opened": True}
        if action == "try_on":
            entry = hub.asset(record, options.get("file"), ("reference", "design"))
            self.clear_client_sample()
            return self._set_client_image("vestido", self._hub_files / identifier / entry["path"])
        if action == "reply":
            address = hub.text(record["email"], "the customer's email address")
            subject = hub.text(options.get("subject"), "the subject", 280)
            body = hub.text(options.get("body"), "the draft reply", 6000)
            opened = webbrowser.open("mailto:" + quote(address, safe="@") + "?" + urlencode(
                {"subject": subject, "body": body}, quote_via=quote))
            return {"opened": opened}
        if action == "export":
            path = hub_files.export_evidence(self._hub_files, self._hub.root / "private-exports", record,
                                             options.get("files"))
            return {"path": str(path)}
        if action == "open_exports":
            directory = self._hub.root / "private-exports"
            if directory.is_dir():
                os.startfile(directory)
            return {}
        if action in {"shopify_link", "shopify_open", "shopify_sync", "shopify_confirm"}:
            return self._studio_shopify(action, record, options)
        if action in {"generate", "open_job", "browser_draft", "copy_prompt", "copy_download_path"}:
            return self._studio_generation(action, record, options)
        raise ValueError("Choose a supported studio action.")

    def _import_studio_files(self, identifier, kind):
        filters = {
            "email": ("Saved emails (*.eml)",), "document": ("Documents (*.pdf;*.txt)",),
            "proof": ("Evidence (*.pdf;*.txt;*.jpg;*.png;*.jpeg;*.webp;*.tiff;*.tif)",),
        }
        if kind not in hub_files.FILE_ROLES:
            raise ValueError("Choose what kind of file to add.")
        types = filters.get(kind, ("Images (*.jpg;*.jpeg;*.png;*.webp;*.tiff;*.tif)",))
        paths = self._pick_hub_files(types) if self._pick_hub_files else []
        if not paths:
            return {"cancelled": True}
        if len(paths) > 30:
            raise ValueError("Choose up to 30 files at a time.")
        messages = []
        result = None
        for path in paths:
            try:
                content = hub_files.read_file(path)

                def import_one(record):
                    if kind == "email":
                        return hub_files.import_mail(self._hub_files, record, path.name, content)
                    count = len(record["files"])
                    hub_files.add_file(self._hub_files, record, path.name, content, kind)
                    return f"{kind.capitalize()} file added" if count != len(record["files"]) else None

                result = self._hub.update(identifier, import_one)
            except (OSError, ValueError) as exc:
                messages.append(f"{path.name}: {exc}")
        if result is None:
            raise ValueError("\n".join(messages))
        return {"client": result, "warning": "\n".join(messages)}

    def _studio_shopify(self, action, record, options):
        current = record["shopify"]
        identifier = record["id"]
        if action == "shopify_link":
            linked = hub_shopify.link(options.get("shop"), options.get("order"))

            def save_link(data):
                if data["shopify"] and any(payment.get("status") for payment in data["payments"]):
                    if any(linked[key] != data["shopify"][key] for key in ("shop", "order")):
                        raise ValueError("The linked order cannot change after payments are recorded.")
                data["shopify"] = linked
                return "Shopify order linked"

            return {"client": self._hub.update(identifier, save_link)}
        if not current:
            raise ValueError("Link a Shopify order first.")
        if action == "shopify_open":
            return {"opened": webbrowser.open(f"https://{current['shop']}/admin/orders/{current['order']}")}
        if action == "shopify_sync":
            snapshot = hub_shopify.fetch(current, self._preferences.key("shopify"))

            def save_sync(data):
                if data["shopify"] != current:
                    raise ValueError("The Shopify link changed while reading the order.")
                data["shopify"]["snapshot"] = snapshot
                if snapshot["issue"] and snapshot["issue"] != data.get("shopify_issue_ack"):
                    data["payment_hold"] = "Shopify reported a refund, cancellation or adverse dispute. Review the balance before shipping."
                return "Shopify order and transaction status read"

            return {"client": self._hub.update(identifier, save_sync)}

        def confirm(data):
            snapshot = (data["shopify"] or {}).get("snapshot") or {}
            transaction = next((item for item in snapshot.get("payments", [])
                                if item["reference"] == options.get("reference")), None)
            if hub.readiness(data)["blocked"] or not transaction or transaction["currency"] != data.get("currency"):
                raise ValueError("Choose a successful transaction in the schedule currency and check Shopify for refunds.")
            return hub.record_payment(data, {**options, "amount": transaction["amount"]}, "Read from Shopify API")

        return {"client": self._hub.update(identifier, confirm)}

    def _studio_generation(self, action, record, options):
        identifier = record["id"]
        if action != "generate":
            current = record["generation"]
            if not current:
                raise ValueError("Prepare a design job first.")
            directory = self._hub_files / identifier / "jobs" / current["id"]
            if action == "open_job":
                os.startfile(directory)
                return {"opened": True}
            if action == "copy_prompt":
                self._copy_to_clipboard((directory / "prompt.txt").read_bytes())
                return {"copied": True}
            if current["engine"] not in BROWSER_ENGINES:
                raise ValueError("Prepare a ChatGPT web job first.")
            download = str(directory / DOWNLOAD_DIR)
            if action == "copy_download_path":
                self._copy_to_clipboard(download.encode("utf-8"))
                return {"copied_path": True}
            browser = fill_chatgpt_draft(directory, self.settings.chatgpt_chrome_profile)
            if not browser["opened"] and browser.get("step") in {"playwright", "connection", "page"}:
                browser["opened"] = self.open_chatgpt()
            if browser["prepared"]:
                try:
                    self._copy_to_clipboard(download.encode("utf-8"))
                except (OSError, subprocess.SubprocessError):
                    logger.warning("Could not copy the ChatGPT download folder")
            return {"browser": browser, "download": download}
        if record["shipment"]:
            raise ValueError("This commission has already shipped.")
        engine = options.get("engine")
        if engine not in self.available_generators():
            raise ValueError("Choose an available image engine.")
        if engine != "manual" and options.get("consent") is not True:
            raise ValueError("Confirm permission before sending the selected references to an image service.")
        design = record["designs"][-1] if record["designs"] else None
        rejection = (design or {}).get("rejection")
        selected = options.get("refs")
        if (not isinstance(selected, list) or not all(isinstance(item, str) for item in selected)
                or len(set(selected)) != len(selected)):
            raise ValueError("Choose distinct reference photos.")
        if rejection:
            selected = [design["image"], *(item for item in selected if item != design["image"])]
        if not 1 <= len(selected) <= 8:
            raise ValueError("Use up to eight photos, including the previous design when revising.")
        refs = [hub.asset(record, entry, ("reference", "design")) for entry in selected]
        references = [self._hub_files / identifier / entry["path"] for entry in refs]
        description = hub.text(options.get("brief"), "the design instructions", 9000, required=not rejection)
        job = uuid4().hex
        directory = self._hub_files / identifier / "jobs" / job
        generator = self._generator(directory, engine)
        names = generator.attachment_names(references) if engine in BROWSER_ENGINES else [path.name for path in references]
        roles = "\n".join(f"{index}. {name}: {entry['name']} — {entry.get('label', 'general inspiration')}"
                          for index, (name, entry) in enumerate(zip(names, refs), 1))
        prompt = (
            "Create one clean visual concept of an original bridal gown on a neutral studio background. "
            "Use the numbered photos as inspiration for the specific details requested below. "
            "Show the requested camera view and dress silhouette. Do not copy faces or include text.\n\n"
            f"{description}\n\nReference files in order:\n{roles}"
        )
        if rejection:
            prompt = (
                "Create one revised bridal gown concept on a neutral studio background. "
                f"The previous design is the first image, {names[0]}. "
                "Use it as the base and preserve its silhouette, fabric and other details wherever the requested changes allow. "
                "Apply the customer's feedback only to the gown and its presentation. "
                "The feedback takes precedence over conflicting visual details in the original brief. "
                "Use the other images as inspiration only for the requested changes. Do not copy faces or include text.\n\n"
                f"Customer feedback on design v{design['version']}:\n{rejection['reason']}\n\n"
                f"Additional design instructions:\n{description or 'Use the customer feedback above.'}\n\n"
                f"Reference files in order:\n{roles}"
            )
        outcome = generator.generate(prompt, references, directory / "design.png")
        if outcome.error:
            return {"error": outcome.error}

        def save(record):
            if (record["designs"][-1] if record["designs"] else None) != design:
                raise ValueError("The current design changed while this concept was being prepared. Prepare it again.")
            candidate = hub_files.add_file(self._hub_files, record, "Generated design concept",
                                           hub_files.read_file(outcome.image), "design") if outcome.image else None
            record["generation"] = {"id": job, "engine": engine, "at": hub.now(),
                                    "candidate": candidate["id"] if candidate else None,
                                    "revision_of": design["version"] if rejection else None}
            return "Design concept generated" if candidate else "Design generation prepared"

        return {"client": self._hub.update(identifier, save), "staged": not bool(outcome.image)}

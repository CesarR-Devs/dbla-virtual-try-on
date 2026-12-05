"""Import mail and preserve the exact files used in a commission."""

import hashlib
import json
import re
from email import policy
from email.parser import BytesParser
from html.parser import HTMLParser
from io import BytesIO
from pathlib import Path
from uuid import uuid4
from zipfile import ZIP_DEFLATED, ZipFile

from PIL import Image

from app.hub import now

MAX_FILE = 32 * 1024 * 1024
FILE_ROLES = {
    "reference": {".jpg", ".png", ".webp", ".tif"},
    "design": {".jpg", ".png", ".webp", ".tif"},
    "final": {".jpg", ".png", ".webp", ".tif"},
    "progress": {".jpg", ".png", ".webp", ".tif"},
    "document": {".pdf", ".txt"},
    "proof": {".pdf", ".txt", ".jpg", ".png", ".webp", ".tif"},
    "email": {".eml"},
}
FORMATS = {"PNG": ".png", "JPEG": ".jpg", "WEBP": ".webp", "TIFF": ".tif"}


class PlainText(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts = []
        self.hidden = None

    def handle_starttag(self, tag, attrs):
        if tag in {"script", "style", "head"}:
            self.hidden = tag
        elif not self.hidden and tag in {"br", "p", "li", "div"}:
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if tag == self.hidden:
            self.hidden = None

    def handle_data(self, data):
        if not self.hidden:
            self.parts.append(data)


def read_file(path):
    with path.open("rb") as stream:
        content = stream.read(MAX_FILE + 1)
    if not content or len(content) > MAX_FILE:
        raise ValueError("Choose a nonempty file of up to 32 MB.")
    return content


def add_file(folder, record, name, content, kind):
    if kind not in FILE_ROLES or not 0 < len(content) <= MAX_FILE:
        raise ValueError("Choose a supported file of up to 32 MB.")
    digest = hashlib.sha256(content).hexdigest()
    existing = next((item for item in record["files"] if item["hash"] == digest and item["kind"] == kind), None)
    if existing:
        return existing
    label = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", str(name))[:180].strip(" .") or "attachment"
    extension = Path(label).suffix.lower()
    if extension == ".pdf" and not content.startswith(b"%PDF-"):
        raise ValueError("Choose a readable PDF.")
    if extension == ".txt":
        content.decode("utf-8-sig")
    if extension not in {".pdf", ".txt", ".eml"}:
        try:
            with Image.open(BytesIO(content)) as image:
                extension = FORMATS.get(image.format)
                image.verify()
        except (OSError, ValueError, Image.DecompressionBombError):
            raise ValueError("Choose a readable image.") from None
    if extension not in FILE_ROLES[kind]:
        raise ValueError("This file type cannot be used for the selected purpose.")
    identifier = uuid4().hex
    payload = f"{identifier}{extension}"
    directory = folder / record["id"]
    directory.mkdir(exist_ok=True, parents=True)
    with (directory / payload).open("xb") as stream:
        stream.write(content)
    entry = {"id": identifier, "name": label, "path": payload, "hash": digest, "kind": kind, "at": now()}
    record["files"].append(entry)
    return entry


def import_mail(folder, record, name, content):
    message = BytesParser(policy=policy.default).parsebytes(content)
    if not (message["From"] or message["Subject"]):
        raise ValueError("Choose an email saved as an EML file.")
    source = add_file(folder, record, name, content, "email")
    if any(email["file"] == source["id"] for email in record["emails"]):
        return None
    body = message.get_body(preferencelist=("plain", "html"))
    try:
        excerpt = body.get_content() if body else ""
        if body and body.get_content_subtype() == "html":
            parser = PlainText()
            parser.feed(excerpt[:100000])
            excerpt = "".join(parser.parts).strip()
        excerpt = excerpt[:18000]
    except (LookupError, UnicodeError):
        excerpt = ""
    attachments = []
    ignored = 0
    for part in message.iter_attachments():
        mimetype = part.get_content_maintype()
        filename = part.get_filename()
        payload = part.get_payload(decode=True)
        if not filename or not payload or len(attachments) >= 30 or mimetype != "image":
            ignored += 1
            continue
        try:
            attachments.append(add_file(folder, record, filename, payload, "reference")["id"])
        except ValueError:
            ignored += 1
    record["emails"].append({"file": source["id"], "from": str(message["From"] or "")[:500],
                             "subject": str(message["Subject"] or "(No subject)")[:500],
                             "date": str(message["Date"] or "")[:120], "body": excerpt,
                             "attachments": list(dict.fromkeys(attachments)), "ignored": ignored, "at": now()})
    return "Email and its supported photo attachments imported"


def export_evidence(folder, destination, record, ids):
    if not isinstance(ids, list) or any(not isinstance(value, str) for value in ids):
        raise ValueError("Choose which files to include.")
    selected = set(ids)
    known = {entry["id"] for entry in record["files"]}
    if not selected <= known:
        raise ValueError("Choose files from this client's record.")
    destination.mkdir(parents=True, exist_ok=True)
    unique = f"dbla-evidence-{record['id'][:8]}-{uuid4().hex[:8]}"
    staging = destination / (unique + ".tmp")
    target = destination / (unique + ".zip")
    files = [entry for entry in record["files"] if entry["id"] in selected]
    try:
        with ZipFile(staging, "x", compression=ZIP_DEFLATED) as archive:
            metadata = {key: value for key, value in record.items() if key not in {"emails", "files", "generation"}}
            metadata["files"] = files
            archive.writestr("commission-record.json", json.dumps(metadata, ensure_ascii=False, indent=2))
            report = [f"DBLA Studio — {record['name']}", "Private evidence review", ""]
            report.extend(f"{entry['at']}  {entry['event']}" for entry in record["timeline"])
            report.extend(["", "Included files and SHA-256 digests"])
            for entry in files:
                suffix = Path(entry["path"]).suffix
                label = Path(entry["name"]).stem.rstrip(". ")[:110] + suffix
                report.append(f"{entry['id']}  {entry['hash']}  {label}")
                archive.write(folder / record["id"] / entry["path"], f"files/{entry['id'][:10]}-{label}")
            archive.writestr("review.txt", "\n".join(report))
        staging.replace(target)
    finally:
        staging.unlink(missing_ok=True)
    return target

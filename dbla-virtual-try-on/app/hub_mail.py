"""Read selected business email over TLS without changing mailbox state."""

import imaplib
import re
import ssl
from contextlib import contextmanager
from email import policy
from email.parser import BytesParser

from app.hub_files import MAX_FILE


def configuration(data):
    host = str(data.get("host", "")).strip().lower()
    address = str(data.get("address", "")).strip()
    mode = data.get("auth")
    if not re.fullmatch(r"[a-z0-9](?:[a-z0-9.-]{1,250})\.[a-z]{2,24}", host):
        raise ValueError("Enter the provider's IMAP server hostname.")
    if not re.fullmatch(r"[^\s@\x00-\x1f]+@[^\s@\x00-\x1f]+\.[^\s@\x00-\x1f]+", address) or len(address) > 300:
        raise ValueError("Enter the business email address.")
    if mode not in {"app_password", "oauth"}:
        raise ValueError("Choose the authentication method required by your provider.")
    return {"host": host, "address": address, "auth": mode}


@contextmanager
def inbox(settings, secret):
    if not settings or not secret:
        raise ValueError("Configure the business inbox and save its credential in Settings.")
    settings = configuration(settings)
    try:
        with imaplib.IMAP4_SSL(settings["host"], ssl_context=ssl.create_default_context(), timeout=20) as mail:
            if settings["auth"] == "oauth":
                credentials = f"user={settings['address']}\x01auth=Bearer {secret}\x01\x01"
                mail.authenticate("XOAUTH2", lambda challenge: credentials.encode() if not challenge else b"")
            else:
                mail.login(settings["address"], secret)
            if mail.select("INBOX", readonly=True)[0] != "OK":
                raise ValueError("The provider did not open this inbox.")
            yield mail
    except (OSError, imaplib.IMAP4.error):
        raise ValueError("Could not read the inbox. Check its server, credential, and provider permissions.") from None


def _identity(mail):
    value = mail.response("UIDVALIDITY")[1]
    if not value or not value[0] or not re.fullmatch(rb"\d+", value[0]):
        raise ValueError("The email provider did not identify this mailbox.")
    return value[0].decode()


def _message_headers(headers):
    pending = None
    for entry in headers:
        if isinstance(entry, tuple):
            marker, content = entry
            found = re.search(rb"\bUID (\d+)\b", marker)
            if found:
                yield found[1].decode(), content
                pending = None
            else:
                pending = content
        elif pending is not None and isinstance(entry, bytes):
            # A provider may place UID after the literal containing the headers.
            found = re.search(rb"\bUID (\d+)\b", entry)
            if found:
                yield found[1].decode(), pending
            pending = None


def messages(settings, secret):
    with inbox(settings, secret) as mail:
        status, items = mail.uid("search", None, "ALL")
        if status != "OK":
            raise ValueError("The email provider did not list messages.")
        ids = (items[0] or b"").split()[-25:]
        identity = _identity(mail)
        if not ids:
            return {"messages": [], "identity": identity, "address": settings["address"], "host": settings["host"]}
        status, headers = mail.uid("fetch", b",".join(ids), "(UID BODY.PEEK[HEADER.FIELDS (FROM SUBJECT DATE)])")
        if status != "OK":
            raise ValueError("The email provider did not return message headers.")
        result = []
        for identifier, content in _message_headers(headers):
            header = BytesParser(policy=policy.default).parsebytes(content)
            result.append({"id": identifier, "subject": str(header["Subject"] or "(No subject)")[:500],
                           "from": str(header["From"] or "")[:500], "date": str(header["Date"] or "")[:120]})
        return {"messages": sorted(result, key=lambda value: int(value["id"]), reverse=True),
                "identity": identity, "address": settings["address"], "host": settings["host"]}


def retrieve(settings, secret, identity, identifier):
    if not isinstance(identifier, str) or not re.fullmatch(r"[0-9]{1,20}", identifier):
        raise ValueError("Choose a message from the inbox.")
    with inbox(settings, secret) as mail:
        if identity != _identity(mail):
            raise ValueError("The inbox changed. Refresh it before importing this email.")
        status, sizes = mail.uid("fetch", identifier, "(RFC822.SIZE)")
        size = re.search(rb"RFC822\.SIZE (\d+)", sizes[0] or b"") if sizes and isinstance(sizes[0], bytes) else None
        if status != "OK" or not size or int(size[1]) > MAX_FILE:
            raise ValueError("The message was unavailable or was larger than 32 MB.")
        status, parts = mail.uid("fetch", identifier, f"(BODY.PEEK[]<0.{MAX_FILE + 1}>)")
        body = next((value[1] for value in parts if isinstance(value, tuple)), b"")
        if status != "OK" or not body or len(body) > MAX_FILE or len(body) != int(size[1]):
            raise ValueError("Could not read the complete email.")
        return f"inbox-{identifier}.eml", body

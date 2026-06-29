"""Gmail API client: OAuth bootstrap, fetch labelled messages, parse to plain fields."""

from __future__ import annotations

import base64
import os
from dataclasses import dataclass
from datetime import date, datetime, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path
from typing import Iterator

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build
from google.auth.exceptions import RefreshError

# Read-only is enough — we never modify or send mail.
SCOPES = ["https://www.googleapis.com/auth/gmail.readonly"]

CREDENTIALS_PATH = Path("credentials.json")
TOKEN_PATH = Path("token.json")


@dataclass
class ParsedEmail:
    """A Gmail message reduced to the fields the extractor needs."""
    message_id: str
    thread_id: str
    subject: str
    sender: str
    body: str
    received_date: date


def _authenticate():
    """Run the OAuth dance if needed, return a Gmail API service object."""
    creds: Credentials | None = None

    if TOKEN_PATH.exists():
        creds = Credentials.from_authorized_user_file(str(TOKEN_PATH), SCOPES)

    # If creds are missing or stale, refresh or re-run the flow.
    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            try:
                creds.refresh(Request())
            except RefreshError:
                # Token revoked or expired beyond refresh — fall through to re-auth
                creds = None

        if not creds:
            if not CREDENTIALS_PATH.exists():
                raise FileNotFoundError(...)
            flow = InstalledAppFlow.from_client_secrets_file(str(CREDENTIALS_PATH), SCOPES)
            creds = flow.run_local_server(port=0)

        TOKEN_PATH.write_text(creds.to_json())

    return build("gmail", "v1", credentials=creds, cache_discovery=False)


def _find_label_id(service, label_name: str) -> str:
    """Gmail's API works with label IDs, not names. Look up the ID for a given name."""
    result = service.users().labels().list(userId="me").execute()
    for label in result.get("labels", []):
        if label["name"].lower() == label_name.lower():
            return label["id"]
    raise ValueError(f"Label '{label_name}' not found in Gmail account.")


def _list_message_ids(service, label_id: str) -> Iterator[str]:
    """Yield all message IDs that carry the given label, paginating as needed."""
    page_token: str | None = None
    while True:
        response = service.users().messages().list(
            userId="me",
            labelIds=[label_id],
            pageToken=page_token,
            maxResults=500,
        ).execute()

        for msg in response.get("messages", []):
            yield msg["id"]

        page_token = response.get("nextPageToken")
        if not page_token:
            return


def _decode_body(data: str) -> str:
    """Gmail bodies are base64url-encoded. Decode to a UTF-8 string."""
    decoded = base64.urlsafe_b64decode(data.encode("ASCII"))
    return decoded.decode("utf-8", errors="replace")


def _extract_body(payload: dict) -> str:
    """
    Walk the (possibly nested) MIME parts and return the best text body we can find.
    Prefer text/plain; fall back to text/html (raw, not stripped — extractor handles it).
    """
    # Simple case: not multipart, body is directly on the payload.
    mime_type = payload.get("mimeType", "")
    body_data = payload.get("body", {}).get("data")
    if body_data and mime_type.startswith("text/"):
        return _decode_body(body_data)

    # Multipart: recurse through parts, prefer plain text.
    parts = payload.get("parts", [])
    plain_body = None
    html_body = None
    for part in parts:
        text = _extract_body(part)  # recursive — handles nested multipart/alternative
        if not text:
            continue
        if part.get("mimeType") == "text/plain" and plain_body is None:
            plain_body = text
        elif part.get("mimeType") == "text/html" and html_body is None:
            html_body = text

    return plain_body or html_body or ""


def _header(headers: list[dict], name: str) -> str:
    """Look up a header value by name, case-insensitive. Empty string if absent."""
    for h in headers:
        if h["name"].lower() == name.lower():
            return h["value"]
    return ""


def _parse_message(service, message_id: str) -> ParsedEmail:
    msg = service.users().messages().get(userId="me", id=message_id, format="full").execute()
    payload = msg["payload"]
    headers = payload.get("headers", [])

    subject = _header(headers, "Subject")
    sender = _header(headers, "From")
    body = _extract_body(payload)

    # internalDate is a millisecond epoch string. More reliable than the Date header,
    # which is sender-controlled and sometimes wrong.
    received_ts = int(msg["internalDate"]) / 1000
    received_date = datetime.fromtimestamp(received_ts, tz=timezone.utc).date()

    return ParsedEmail(
        message_id=msg["id"],
        thread_id=msg["threadId"],
        subject=subject,
        sender=sender,
        body=body,
        received_date=received_date,
    )


def fetch_labelled_emails(label_name: str = "lavoro") -> Iterator[ParsedEmail]:
    """Public entry point: yield ParsedEmail for every message carrying the label."""
    service = _authenticate()
    label_id = _find_label_id(service, label_name)
    for message_id in _list_message_ids(service, label_id):
        yield _parse_message(service, message_id)


if __name__ == "__main__":
    # Smoke test: fetch the first email and print a summary.
    for i, email in enumerate(fetch_labelled_emails()):
        print(f"--- Email {i + 1} ---")
        print(f"ID:       {email.message_id}")
        print(f"Date:     {email.received_date}")
        print(f"From:     {email.sender}")
        print(f"Subject:  {email.subject}")
        print(f"Body (first 300 chars):\n{email.body[:300]}")
        print()
        if i >= 2:  # stop after 3
            break
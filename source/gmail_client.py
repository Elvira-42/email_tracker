"""This script contains the functions used to run the Gmail API client: 
OAuth bootstrap, fetch labelled messages, parse to plain fields.
"""

from __future__ import annotations

import base64
from dataclasses import dataclass
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Iterator

from google.auth.transport.requests import Request 
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow  # runs OAuth consent flow for local applications
from googleapiclient.discovery import build  # constructs the Gmail API service object
from google.auth.exceptions import RefreshError

# Read-only is enough, emails are never modified or sent.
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
    """
    Run the OAuth if needed, return a Gmail API service object.
    In:
        - nothing
    Out:
        - Gmail Resource object
    """
    creds: Credentials | None = None

    if TOKEN_PATH.exists():
        creds = Credentials.from_authorized_user_file(str(TOKEN_PATH), SCOPES)

    # If credentials are missing or stale, refresh or re-run the flow.
    if not creds or not creds.valid:
        # credentials exists but are expired
        if creds and creds.expired and creds.refresh_token:
            try:
                creds.refresh(Request())
            except RefreshError:
                # Token revoked or expired beyond refresh —> fall through to re-authenticate
                creds = None
        # credentials not present
        if not creds:
            if not CREDENTIALS_PATH.exists():
                raise FileNotFoundError('credentials.json not found. Download from Google Cloud Console')
            flow = InstalledAppFlow.from_client_secrets_file(str(CREDENTIALS_PATH), SCOPES)
            creds = flow.run_local_server(port=0)

        TOKEN_PATH.write_text(creds.to_json())
    # return
    return build("gmail", "v1", credentials=creds, cache_discovery=False)




def _find_label_id(service, label_name: str) -> str:
    """
    Function to look up the label ID corresponding to a given label name.
    In:
        - service: Gmail Resource Object
        - label_name: user-assigned email label for extraction
    Out:
        - label['id']: id of the label matching label_name
    """
    # result -> {"labels": [{id, name, type, ...}, ...]}, one dict per Gmail label
    result = service.users().labels().list(userId="me").execute() 
    for label in result.get("labels", []):
        if label["name"].lower() == label_name.lower():
            return label["id"]
    raise ValueError(f"Label '{label_name}' not found in Gmail account.")




def _list_message_ids(service, label_id: str) -> Iterator[str]:
    """
    Function that yields all message IDs that carry the given label, paginating as needed.
    In:
        - service: Gmail Resource Object
        - label_id: id of label to be used it the search
    Out:
        - Iterator[str]: yields one message ID at a time for all messages carrying the label
    """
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
    """
    Function to decode Gmail bodies (base64url-encoded) to a UTF-8 string.
    In:
        - data: base64 encoded email body data extracted from the MIME level
    Out: utf-8 decoded email body
    """
    decoded = base64.urlsafe_b64decode(data.encode("ASCII"))
    return decoded.decode("utf-8", errors="replace")




def _collect_text_parts(payload: dict) -> tuple[str | None, str | None]:
    """
    Function to recursively walk the MIME tree and return the best plain text and HTML bodies.
    In:
        - payload: MessagePart object {"partId": str, "mimeType": str, "body": {obj(MessagePartBody)}, "parts": [{obj(MessagePart)}], ...}
    Out:
        - (plain text body, html body), either may be None if not found
    """
    plain = None
    html = None

    # extract mimeType and base64url-encoded body data from current MIME level
    mime = payload.get("mimeType", "")
    data = payload.get("body", {}).get("data")

    # decode and assign body data based on MIME type
    if data and mime == "text/plain":
        plain = _decode_body(data)
    elif data and mime == "text/html":
        html = _decode_body(data)

    # recurse into nested parts, keeping first plain and html found
    for part in payload.get("parts", []):
        part_plain, part_html = _collect_text_parts(part)
        if part_plain and plain is None:
            plain = part_plain
        if part_html and html is None:
            html = part_html

    return plain, html




def _extract_body(payload: dict) -> str:
    """
    Function to extract the best available body text from a message payload.
    In:
        - payload: MessagePart object {"partId": str, "mimeType": str, "body": {obj(MessagePartBody)}, "parts": [{obj(MessagePart)}], ...}
    Out:
        - str: plain text body if available, HTML body otherwise. Empty string if neither found.
    """
    plain, html = _collect_text_parts(payload)
    return plain or html or ""



def _header(headers: list[dict], name: str) -> str:
    """
    Function to look up a header value by name, case-insensitive. Empty string if absent.
    In:
        - headers:
        - name: field to extract from headers
    Out: 
        - h['value']: header value for the required field
    """
    for h in headers:
        if h["name"].lower() == name.lower():
            return h["value"]
    return ""




def _parse_message(service, message_id: str) -> ParsedEmail:
    """
    Function to collect the information necessary to create an instance of ParsedEmail object
    In:
        - service: Gmail Resource object
        - message_id: id of message to fetch (yielded by _list_message_ids)
    Out:
        - ParsedEmail object
    """
    # msg -> {"id": str, "thread_id": str, ..., "internalDate": str, "payload": {obj(MessagePart)}}
    msg = service.users().messages().get(userId="me", id=message_id, format="full").execute()
   
    # payload -> {"partId": str, "mimeType": str, "filename": str, "headers": list[{obj(Header)}], "body": {obj(MessagePartBody)}, "parts": list[{obj(MessagePart)}]}
    payload = msg["payload"]
    
    # headers -> [{"name": str, "value":str}, ...]
    headers = payload.get("headers", [])

    # extract subject and sender from email headers
    subject = _header(headers, "Subject")
    sender = _header(headers, "From")
    # extract email body
    body = _extract_body(payload)

    # obtain email date from received timestamp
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
    """
    Public entry point: yield ParsedEmail for every message carrying the label.
    In:
        - label_name: label assigned to emails to be fetched
    Out:
        - Iterator[ParsedEmail]: yields one ParsedEmail object at a time, based on label_name
    """
    service = _authenticate()
    label_id = _find_label_id(service, label_name)
    for message_id in _list_message_ids(service, label_id):
        yield _parse_message(service, message_id)










if __name__ == "__main__":
    # Test: fetch the first email and print a summary.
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
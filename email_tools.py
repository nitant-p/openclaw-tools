"""
Minimal Gmail auth + search tool for OpenClaw agents.

Setup:
1) Create OAuth credentials in Google Cloud Console (Desktop app).
2) Put values in `.env` (copy from `.env.example`).
3) Run one-time consent flow to generate a refresh token:
   python email_tools.py init-auth
4) Paste printed refresh token into `.env` as GMAIL_REFRESH_TOKEN.
5) Fetch emails:
   python email_tools.py fetch --from-date 2026-04-01 --to-date 2026-04-08 --sender alerts@example.com
"""

from __future__ import annotations

import argparse
import json
import os
from datetime import date
from pathlib import Path
from typing import Any

from dotenv import load_dotenv
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build

SCOPES = ["https://www.googleapis.com/auth/gmail.readonly"]


def _require_env(name: str) -> str:
    value = os.getenv(name)
    if not value:
        raise ValueError(f"Missing required env var: {name}")
    return value


def get_gmail_credentials() -> Credentials:
    """
    Build Gmail OAuth credentials from env vars.

    Required env vars:
    - GMAIL_CLIENT_ID
    - GMAIL_CLIENT_SECRET
    - GMAIL_REFRESH_TOKEN
    """
    client_id = _require_env("GMAIL_CLIENT_ID")
    client_secret = _require_env("GMAIL_CLIENT_SECRET")
    refresh_token = _require_env("GMAIL_REFRESH_TOKEN")

    creds = Credentials(
        token=None,
        refresh_token=refresh_token,
        token_uri="https://oauth2.googleapis.com/token",
        client_id=client_id,
        client_secret=client_secret,
        scopes=SCOPES,
    )
    creds.refresh(Request())
    return creds


def generate_refresh_token() -> str:
    """
    One-time interactive auth flow to create a refresh token.
    """
    client_id = _require_env("GMAIL_CLIENT_ID")
    client_secret = _require_env("GMAIL_CLIENT_SECRET")

    flow_config = {
        "installed": {
            "client_id": client_id,
            "client_secret": client_secret,
            "auth_uri": "https://accounts.google.com/o/oauth2/auth",
            "token_uri": "https://oauth2.googleapis.com/token",
            "redirect_uris": ["http://localhost"],
        }
    }
    flow = InstalledAppFlow.from_client_config(flow_config, SCOPES)
    creds = flow.run_local_server(port=0)

    if not creds.refresh_token:
        raise RuntimeError("No refresh token returned. Retry and ensure consent is granted.")
    return creds.refresh_token


def _build_gmail_query(
    from_date: date | None = None,
    to_date: date | None = None,
    sender: str | None = None,
    subject: str | None = None,
    has_words: str | None = None,
    is_unread: bool | None = None,
) -> str:
    parts: list[str] = []

    if from_date:
        parts.append(f"after:{from_date.strftime('%Y/%m/%d')}")
    if to_date:
        parts.append(f"before:{to_date.strftime('%Y/%m/%d')}")
    if sender:
        parts.append(f"from:{sender}")
    if subject:
        parts.append(f"subject:{subject}")
    if has_words:
        parts.append(has_words)
    if is_unread is True:
        parts.append("is:unread")
    if is_unread is False:
        parts.append("-is:unread")

    return " ".join(parts)


def fetch_emails(
    from_date: date | None = None,
    to_date: date | None = None,
    sender: str | None = None,
    subject: str | None = None,
    has_words: str | None = None,
    is_unread: bool | None = None,
    label_ids: list[str] | None = None,
    max_results: int = 25,
    include_spam_trash: bool = False,
) -> list[dict[str, Any]]:
    """
    Fetch emails with optional filters.
    Returns a list of dicts with basic message metadata.
    """
    creds = get_gmail_credentials()
    service = build("gmail", "v1", credentials=creds)
    expected_email = _require_env("GMAIL_ACCOUNT_EMAIL").lower().strip()
    profile = service.users().getProfile(userId="me").execute()
    actual_email = profile.get("emailAddress", "").lower().strip()
    if actual_email != expected_email:
        raise RuntimeError(
            f"Authenticated Gmail account '{actual_email}' does not match GMAIL_ACCOUNT_EMAIL '{expected_email}'."
        )

    query = _build_gmail_query(
        from_date=from_date,
        to_date=to_date,
        sender=sender,
        subject=subject,
        has_words=has_words,
        is_unread=is_unread,
    )

    response = (
        service.users()
        .messages()
        .list(
            userId="me",
            q=query or None,
            labelIds=label_ids or None,
            maxResults=max_results,
            includeSpamTrash=include_spam_trash,
        )
        .execute()
    )

    messages = response.get("messages", [])
    results: list[dict[str, Any]] = []
    for item in messages:
        message = (
            service.users()
            .messages()
            .get(userId="me", id=item["id"], format="metadata")
            .execute()
        )
        headers = {h["name"].lower(): h["value"] for h in message.get("payload", {}).get("headers", [])}
        results.append(
            {
                "id": message.get("id"),
                "thread_id": message.get("threadId"),
                "snippet": message.get("snippet"),
                "from": headers.get("from"),
                "to": headers.get("to"),
                "subject": headers.get("subject"),
                "date": headers.get("date"),
            }
        )
    return results


def _parse_date(value: str | None) -> date | None:
    return date.fromisoformat(value) if value else None


def _parse_labels(value: str | None) -> list[str] | None:
    if not value:
        return None
    labels = [x.strip() for x in value.split(",") if x.strip()]
    return labels or None


def _parse_bool(value: str | None) -> bool | None:
    if value is None:
        return None
    lowered = value.lower().strip()
    if lowered in {"true", "1", "yes"}:
        return True
    if lowered in {"false", "0", "no"}:
        return False
    raise ValueError("Value for unread must be one of true/false/1/0/yes/no")


def _build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Gmail tool")
    subparsers = parser.add_subparsers(dest="command", required=True)

    subparsers.add_parser("init-auth", help="Run browser auth flow and print a refresh token")

    fetch = subparsers.add_parser("fetch", help="Fetch emails with optional filters")
    fetch.add_argument("--from-date", help="Start date (inclusive), format YYYY-MM-DD")
    fetch.add_argument("--to-date", help="End date (exclusive), format YYYY-MM-DD")
    fetch.add_argument("--sender", help="Filter by sender email")
    fetch.add_argument("--subject", help="Filter by subject text")
    fetch.add_argument("--has-words", help="Free Gmail query text")
    fetch.add_argument("--unread", help="true/false")
    fetch.add_argument("--labels", help="Comma-separated Gmail label IDs, e.g. INBOX,UNREAD")
    fetch.add_argument("--max-results", type=int, default=25, help="Max number of emails")
    fetch.add_argument("--include-spam-trash", action="store_true")
    return parser


def main() -> None:
    env_path = Path(".env")
    if env_path.exists():
        load_dotenv(env_path)
    else:
        # Fallback for local dev if only template exists.
        fallback_path = Path(".env.example")
        if fallback_path.exists():
            load_dotenv(fallback_path)
        else:
            load_dotenv()

    parser = _build_arg_parser()
    args = parser.parse_args()

    if args.command == "init-auth":
        token = generate_refresh_token()
        print("Refresh token generated. Paste this into .env as GMAIL_REFRESH_TOKEN:")
        print(token)
        return

    if args.command == "fetch":
        emails = fetch_emails(
            from_date=_parse_date(args.from_date),
            to_date=_parse_date(args.to_date),
            sender=args.sender,
            subject=args.subject,
            has_words=args.has_words,
            is_unread=_parse_bool(args.unread),
            label_ids=_parse_labels(args.labels),
            max_results=args.max_results,
            include_spam_trash=args.include_spam_trash,
        )
        print(json.dumps(emails, indent=2))
        return

    raise ValueError(f"Unknown command: {args.command}")


if __name__ == "__main__":
    main()

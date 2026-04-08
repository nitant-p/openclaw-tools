# Gmail Tool for OpenClaw

This repo includes a minimal Gmail tool with:
- OAuth authentication
- Fetch emails by optional filters (date range, sender, subject, labels, unread, text query)

## 1) Install dependencies

```bash
pip install -r requirements.txt
```

## 2) Configure env

```bash
cp .env.example .env.example
```

Then fill:
- `GMAIL_ACCOUNT_EMAIL`
- `GMAIL_CLIENT_ID`
- `GMAIL_CLIENT_SECRET`

`GMAIL_REFRESH_TOKEN` can be generated in step 3.

## 3) Generate refresh token (one-time)

```bash
python email_tools.py init-auth
```

A browser consent screen opens. After success, the command prints a refresh token.
Paste it into `.env` as `GMAIL_REFRESH_TOKEN`.

## 4) Fetch emails

Example:

```bash
python email_tools.py fetch \
  --from-date 2026-04-01 \
  --to-date 2026-04-08 \
  --sender alerts@example.com \
  --unread true \
  --max-results 20
```

Output is JSON with basic message metadata.

## Notes on Google setup

You need a Google Cloud OAuth Client ID (Desktop app) with Gmail API enabled.
Scope used:
- `https://www.googleapis.com/auth/gmail.readonly`

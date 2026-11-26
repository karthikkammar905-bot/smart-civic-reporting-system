"""Sending email.

Two ways to send real email (choose one with environment variables):

1. Brevo (recommended on Render). Sends through Brevo's web API over HTTPS,
   which hosting providers such as Render allow.
     BREVO_API_KEY          API key from Brevo (SMTP & API > API Keys)
     BREVO_SENDER_EMAIL     the sender address you verified in Brevo
     BREVO_SENDER_NAME      name shown to users (default: Smart Civic Reporting)

2. SMTP (Gmail). Works on your laptop, but some hosts block it.
     SMTP_HOST, SMTP_PORT (default 587), SMTP_USER, SMTP_PASSWORD, SMTP_FROM

If neither is set, the message is printed in the terminal (demo mode).
"""
import json
import os
import smtplib
import ssl
import urllib.error
import urllib.request
from email.message import EmailMessage

BREVO_URL = "https://api.brevo.com/v3/smtp/email"


def brevo_configured():
    return bool(os.environ.get("BREVO_API_KEY"))


def email_configured():
    return brevo_configured() or bool(os.environ.get("SMTP_HOST"))


def _send_brevo(to, subject, body):
    payload = {
        "sender": {
            "name": os.environ.get("BREVO_SENDER_NAME", "Smart Civic Reporting"),
            "email": os.environ.get("BREVO_SENDER_EMAIL", ""),
        },
        "to": [{"email": to}],
        "subject": subject,
        "textContent": body,
    }
    request = urllib.request.Request(
        BREVO_URL,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "api-key": os.environ["BREVO_API_KEY"],
            "content-type": "application/json",
            "accept": "application/json",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            response.read()
    except urllib.error.HTTPError as err:
        # Log Brevo's reason (never the API key), then let the caller show a friendly message.
        detail = err.read().decode("utf-8", "replace")[:300]
        raise RuntimeError(f"Brevo refused the email (HTTP {err.code}): {detail}") from err
    return "sent"


def _send_smtp(to, subject, body):
    msg = EmailMessage()
    msg["Subject"] = subject
    msg["To"] = to
    msg["From"] = os.environ.get("SMTP_FROM") or os.environ.get("SMTP_USER", "")
    msg.set_content(body)
    port = int(os.environ.get("SMTP_PORT", "587"))
    with smtplib.SMTP(os.environ["SMTP_HOST"], port, timeout=20) as server:
        server.starttls(context=ssl.create_default_context())
        user = os.environ.get("SMTP_USER")
        if user:
            server.login(user, os.environ.get("SMTP_PASSWORD", ""))
        server.send_message(msg)
    return "sent"


def send_email(to, subject, body):
    """Returns 'sent' for real email, 'demo' when only printed. Raises on errors."""
    if brevo_configured():
        return _send_brevo(to, subject, body)
    if os.environ.get("SMTP_HOST"):
        return _send_smtp(to, subject, body)
    print("\n" + "=" * 60)
    print("[DEMO MODE - email not configured, nothing was sent]")
    print(f"To: {to}\nSubject: {subject}\n\n{body}")
    print("=" * 60 + "\n", flush=True)
    return "demo"

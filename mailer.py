"""Sending email. Uses SMTP when SMTP_HOST is set; otherwise prints the message in the terminal (demo mode).

Environment variables (all optional, set them to send real email):
  SMTP_HOST      e.g. smtp.gmail.com
  SMTP_PORT      default 587 (STARTTLS)
  SMTP_USER      your email address
  SMTP_PASSWORD  for Gmail: an App Password (not your normal password)
  SMTP_FROM      sender address shown to users (defaults to SMTP_USER)
"""
import os
import smtplib
import ssl
from email.message import EmailMessage


def email_configured():
    return bool(os.environ.get("SMTP_HOST"))


def send_email(to, subject, body):
    """Returns 'sent' for real email, 'demo' when only printed. Raises on SMTP errors."""
    if not email_configured():
        print("\n" + "=" * 60)
        print("[DEMO MODE - email not configured, nothing was sent]")
        print(f"To: {to}\nSubject: {subject}\n\n{body}")
        print("=" * 60 + "\n", flush=True)
        return "demo"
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

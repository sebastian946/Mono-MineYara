"""Outgoing email. Used for password reset codes.

Two transports, picked by what is configured:
- RESEND_API_KEY: Resend's HTTP API (HTTPS, so it works where outbound SMTP ports are blocked).
- SMTP_HOST: plain SMTP, for any other provider.

With neither, nothing is sent: in development the message is logged so the flow can be tried
locally; in production only a warning is logged (never the message, which holds a code).
"""

import json
import logging
import smtplib
import ssl
import urllib.request
from email.message import EmailMessage

from settings.settings import settings

logger = logging.getLogger(__name__)

RESEND_URL = "https://api.resend.com/emails"
TIMEOUT_SECONDS = 20


def send_email(to: str, subject: str, body: str) -> None:
    """Send a plain-text email. Errors are logged, not raised: callers run it in the background."""
    try:
        if settings.RESEND_API_KEY and settings.RESEND_API_KEY.get_secret_value():
            _send_with_resend(to, subject, body)
        elif settings.SMTP_HOST:
            _send_with_smtp(to, subject, body)
        elif settings.is_production:
            logger.warning("Email is not configured: an email to an account could not be sent")
        else:
            logger.info("Email not configured; email that would be sent to %s:\n%s\n%s", to, subject, body)
    except Exception:
        logger.exception("Could not send an email (subject %r)", subject)


def _send_with_resend(to: str, subject: str, body: str) -> None:
    assert settings.RESEND_API_KEY is not None
    payload = {"from": settings.EMAIL_FROM, "to": [to], "subject": subject, "text": body}
    request = urllib.request.Request(
        RESEND_URL,
        data=json.dumps(payload).encode(),
        headers={
            "Authorization": f"Bearer {settings.RESEND_API_KEY.get_secret_value()}",
            "Content-Type": "application/json",
            "User-Agent": "mineyara-backend",
        },
        method="POST",
    )
    # urlopen raises HTTPError for 4xx/5xx, which send_email logs.
    with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS) as response:
        response.read()


def _send_with_smtp(to: str, subject: str, body: str) -> None:
    assert settings.SMTP_HOST is not None
    message = EmailMessage()
    message["From"] = settings.EMAIL_FROM
    message["To"] = to
    message["Subject"] = subject
    message.set_content(body)

    context = ssl.create_default_context()
    if settings.SMTP_SSL:
        server: smtplib.SMTP = smtplib.SMTP_SSL(
            settings.SMTP_HOST, settings.SMTP_PORT, context=context, timeout=TIMEOUT_SECONDS
        )
    else:
        server = smtplib.SMTP(settings.SMTP_HOST, settings.SMTP_PORT, timeout=TIMEOUT_SECONDS)
        server.starttls(context=context)
    with server:
        if settings.SMTP_USERNAME and settings.SMTP_PASSWORD:
            server.login(settings.SMTP_USERNAME, settings.SMTP_PASSWORD.get_secret_value())
        server.send_message(message)

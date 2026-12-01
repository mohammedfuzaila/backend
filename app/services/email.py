"""Contact notification sender executed in FastAPI BackgroundTasks (Resend HTTPS or SMTP fallback)."""

import logging
import smtplib
from email.message import EmailMessage

import httpx

from app.core.config import get_settings

logger = logging.getLogger(__name__)

RESEND_API_URL = "https://api.resend.com/emails"


def _send_via_resend(
    *,
    api_key: str,
    from_email: str,
    recipient: str,
    reply_to: str,
    email_subject: str,
    body_text: str,
    timeout: int,
) -> None:
    response = httpx.post(
        RESEND_API_URL,
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        },
        json={
            "from": from_email,
            "to": [recipient],
            "reply_to": reply_to,
            "subject": email_subject,
            "text": body_text,
        },
        timeout=timeout,
    )
    response.raise_for_status()


def send_contact_email(name: str, email_addr: str, subject: str, message_text: str) -> None:
    """Send contact notification via Resend HTTPS API when configured, else SMTP STARTTLS."""
    settings = get_settings()
    recipient = settings.RECIPIENT_EMAIL.strip()
    if not recipient:
        logger.info("RECIPIENT_EMAIL not configured; skipping email dispatch.")
        return

    email_subject = f"Portfolio Contact: {subject} - from {name}"
    body_text = (
        f"New contact form message\n\n"
        f"Name:    {name}\n"
        f"Email:   {email_addr}\n"
        f"Subject: {subject}\n\n"
        f"Message:\n{message_text}\n\n"
        f"Reply directly to this email to respond to {name}."
    )

    resend_key = settings.RESEND_API_KEY.strip()
    if resend_key:
        try:
            _send_via_resend(
                api_key=resend_key,
                from_email=settings.RESEND_FROM_EMAIL.strip()
                or "Portfolio Contact <onboarding@resend.dev>",
                recipient=recipient,
                reply_to=email_addr,
                email_subject=email_subject,
                body_text=body_text,
                timeout=settings.EMAIL_TIMEOUT,
            )
        except Exception as exc:
            logger.error("Error sending contact email via Resend: %s", exc, exc_info=True)
        return

    sender = settings.effective_from_email
    if not settings.EMAIL_HOST_USER or not settings.EMAIL_HOST_PASSWORD or not sender:
        logger.info("Email credentials not configured; skipping email dispatch.")
        return

    msg = EmailMessage()
    msg["Subject"] = email_subject
    msg["From"] = sender
    msg["To"] = recipient
    msg["Reply-To"] = email_addr
    msg.set_content(body_text)

    try:
        with smtplib.SMTP(
            settings.EMAIL_HOST, settings.EMAIL_PORT, timeout=settings.EMAIL_TIMEOUT
        ) as server:
            server.ehlo()
            server.starttls()
            server.ehlo()
            server.login(settings.EMAIL_HOST_USER, settings.EMAIL_HOST_PASSWORD)
            server.send_message(msg)
    except Exception as exc:
        logger.error("Error sending contact email notification: %s", exc, exc_info=True)

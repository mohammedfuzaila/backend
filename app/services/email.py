"""Brevo SMTP email sender executed in FastAPI BackgroundTasks."""

import logging
import smtplib
from email.message import EmailMessage

from app.core.config import get_settings

logger = logging.getLogger(__name__)


def send_contact_email(name: str, email_addr: str, subject: str, message_text: str) -> None:
    """Send contact notification email over Brevo SMTP with STARTTLS (port 587)."""
    settings = get_settings()
    recipient = settings.RECIPIENT_EMAIL
    sender = settings.effective_from_email
    if not settings.EMAIL_HOST_USER or not settings.EMAIL_HOST_PASSWORD or not recipient or not sender:
        logger.info("SMTP credentials or recipient not configured; skipping email dispatch.")
        return

    msg = EmailMessage()
    msg["Subject"] = f"Portfolio Contact: {subject} - from {name}"
    msg["From"] = sender
    msg["To"] = recipient
    msg["Reply-To"] = email_addr
    msg.set_content(
        f"New contact form message\n\n"
        f"Name:    {name}\n"
        f"Email:   {email_addr}\n"
        f"Subject: {subject}\n\n"
        f"Message:\n{message_text}\n\n"
        f"Reply directly to this email to respond to {name}."
    )

    try:
        with smtplib.SMTP(settings.EMAIL_HOST, settings.EMAIL_PORT, timeout=settings.EMAIL_TIMEOUT) as server:
            server.ehlo()
            server.starttls()
            server.ehlo()
            server.login(settings.EMAIL_HOST_USER, settings.EMAIL_HOST_PASSWORD)
            server.send_message(msg)
    except Exception as exc:
        logger.error("Error sending contact email notification: %s", exc, exc_info=True)

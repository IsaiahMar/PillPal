"""Outbound phone calls (Twilio Voice) and email (SMTP).

Both run in "simulated" mode until credentials are set, so the whole reminder flow can be
demoed and tested without a Twilio account or mail server. Each function returns
(status, detail) where status is "sent", "simulated" or "failed"; they never raise.
"""
import re
import smtplib
from email.message import EmailMessage
from xml.sax.saxutils import escape

import httpx

from ..config import Settings

TWILIO_API = "https://api.twilio.com/2010-04-01"


def normalize_phone(raw: str, default_country: str = "1") -> str:
    """'(415) 555-0123' -> '+14155550123'. Raises ValueError if it can't be a phone number."""
    raw = raw.strip()
    digits = re.sub(r"\D", "", raw)
    if raw.startswith("+"):
        number = "+" + digits
    elif len(digits) == 10:
        number = f"+{default_country}{digits}"
    elif len(digits) == 11 and digits.startswith(default_country):
        number = "+" + digits
    else:
        raise ValueError("Enter a 10-digit phone number, or include the country code starting with +.")
    if not re.fullmatch(r"\+[1-9]\d{7,14}", number):
        raise ValueError("That doesn't look like a phone number.")
    return number


# Premium-rate numbers inside +1 that bill the caller.
PREMIUM_PREFIXES = ("+1900", "+1976")


def callable_number(settings: Settings, phone: str) -> bool:
    """True if PillPal is willing to dial this number at all."""
    return phone.startswith(tuple(settings.call_country_codes)) and not phone.startswith(PREMIUM_PREFIXES)


def plain_name(name: str) -> str:
    """A person's name made safe to drop into an email: no links, no line breaks."""
    name = re.sub(r"(https?://|www\.)\S+", "", name, flags=re.I)
    return re.sub(r"\s+", " ", name).strip()[:60] or "A PillPal user"


def call_twiml(message: str) -> str:
    """The message is spoken twice, in case the first words are lost while picking up."""
    say = f'<Say voice="alice">{escape(message)}</Say>'
    return f'<?xml version="1.0" encoding="UTF-8"?><Response><Pause length="1"/>{say}<Pause length="1"/>{say}</Response>'


def place_call(settings: Settings, to: str, message: str) -> tuple[str, str]:
    if not settings.calls_configured:
        return "simulated", "Twilio isn't set up, so no phone rang. The call would say: " + message[:150]
    try:
        r = httpx.post(
            f"{TWILIO_API}/Accounts/{settings.twilio_account_sid}/Calls.json",
            auth=(settings.twilio_account_sid, settings.twilio_auth_token),
            data={"To": to, "From": settings.twilio_from_number, "Twiml": call_twiml(message)},
            timeout=15,
        )
    except httpx.HTTPError as exc:
        return "failed", f"Couldn't reach Twilio: {type(exc).__name__}"
    if r.status_code >= 400:
        try:
            reason = r.json().get("message", "")
        except ValueError:
            reason = ""
        return "failed", f"Twilio refused the call ({r.status_code}). {reason}"[:255]
    return "sent", "Call placed."


def send_email(settings: Settings, to: str, subject: str, body: str) -> tuple[str, str]:
    if not settings.email_configured:
        return "simulated", f"Email isn't set up, so nothing was sent. Subject: {subject}"[:255]
    msg = EmailMessage()
    msg["From"] = settings.email_from
    msg["To"] = to
    msg["Subject"] = subject
    msg.set_content(body)
    try:
        with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=15) as smtp:
            smtp.ehlo()
            if smtp.has_extn("starttls"):
                smtp.starttls()
                smtp.ehlo()
            if settings.smtp_username:
                smtp.login(settings.smtp_username, settings.smtp_password)
            smtp.send_message(msg)
    except (smtplib.SMTPException, OSError) as exc:
        return "failed", f"Couldn't send email: {type(exc).__name__}"
    return "sent", "Email sent."

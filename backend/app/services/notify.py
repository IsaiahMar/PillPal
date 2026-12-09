"""Outbound phone calls (Twilio Voice) and email (SMTP).

Both run in "simulated" mode until credentials are set, so the whole reminder flow can be
demoed and tested without a Twilio account or mail server. Each function returns
(status, detail) where status is "sent", "simulated" or "failed"; they never raise.
"""
import base64
import hashlib
import hmac
import re
import smtplib
from email.message import EmailMessage
from urllib.parse import urlencode
from xml.sax.saxutils import escape

import httpx
import phonenumbers
from phonenumbers import PhoneNumberType

from ..config import Settings

TWILIO_API = "https://api.twilio.com/2010-04-01"
TWIMLET_ECHO = "https://twimlets.com/echo"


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


ORDINARY_LINES = {
    PhoneNumberType.FIXED_LINE, PhoneNumberType.MOBILE, PhoneNumberType.FIXED_LINE_OR_MOBILE,
}


def callable_number(settings: Settings, phone: str) -> bool:
    """True if PillPal is willing to dial this number at all: a valid, ordinary landline or mobile
    in an allowed region. Checking the "+1" prefix alone isn't enough, because +1 is shared with
    other countries and includes premium-rate (900) and personal (5XX) numbers that bill the caller.
    Also switch on Geo Permissions in the Twilio console as a second line of defence."""
    try:
        parsed = phonenumbers.parse(phone, None)
    except phonenumbers.NumberParseException:
        return False
    return (
        phonenumbers.is_valid_number(parsed)
        and phonenumbers.region_code_for_number(parsed) in settings.call_regions
        and phonenumbers.number_type(parsed) in ORDINARY_LINES
    )


def plain_name(name: str) -> str:
    """A person's name made safe to drop into an email. Only name-like characters survive
    (letters, spaces, hyphens, apostrophes, and a full stop after an initial or title), so a
    "name" can't carry a link or a web address to the person being emailed."""
    kept = "".join(ch if ch.isalpha() or ch in " -'’." else " " for ch in name)
    kept = re.sub(r"\.(?=\S)", " ", kept)  # "evil.example" -> "evil example"
    return re.sub(r"\s+", " ", kept).strip()[:60] or "A PillPal user"


def say(text: str) -> str:
    return f'<Say voice="alice">{escape(text)}</Say>'


def twiml(body: str) -> str:
    return f'<?xml version="1.0" encoding="UTF-8"?><Response>{body}</Response>'


def gather(action_url: str, text: str) -> str:
    """Speak `text` and listen for one key. Twilio posts the key to `action_url`; if nothing is
    pressed it carries on with whatever follows in the response."""
    return f'<Gather numDigits="1" timeout="8" method="POST" action="{escape(action_url)}">{say(text)}</Gather>'


PRESS_ONE = "Once you have taken it, press 1, and I will mark it as taken for you."


def call_twiml(message: str, keypress_url: str | None = None) -> str:
    """The message is spoken twice, in case the first words are lost while picking up. With a
    keypress_url the second time round also listens for "1"."""
    if keypress_url is None:
        return twiml(f'<Pause length="1"/>{say(message)}<Pause length="1"/>{say(message)}')
    return twiml(
        f'<Pause length="1"/>{gather(keypress_url, message + " " + PRESS_ONE)}'
        f'{gather(keypress_url, "Once more. " + message + " " + PRESS_ONE)}'
        f'{say("You can also mark it as taken in the PillPal app. Goodbye.")}'
    )


def twilio_signature(auth_token: str, url: str, params: dict[str, str]) -> str:
    """What Twilio puts in the X-Twilio-Signature header of a request to `url` with these form
    fields: HMAC-SHA1 of the URL followed by each field name and value, sorted by name."""
    data = url + "".join(k + params[k] for k in sorted(params))
    return base64.b64encode(hmac.new(auth_token.encode(), data.encode(), hashlib.sha1).digest()).decode()


def place_call(settings: Settings, to: str, message: str, keypress_url: str | None = None) -> tuple[str, str]:
    if not settings.calls_configured:
        return "simulated", "Twilio isn't set up, so no phone rang. The call would say: " + message[:150]
    script = call_twiml(message, keypress_url)
    url = f"{TWILIO_API}/Accounts/{settings.twilio_account_sid}/Calls.json"
    auth = (settings.twilio_account_sid, settings.twilio_auth_token)
    base = {"To": to, "From": settings.twilio_from_number}
    try:
        r = httpx.post(url, auth=auth, data={**base, "Twiml": script}, timeout=15)
        if r.status_code == 400 and "disallowed parameters" in r.text:
            # A trial Twilio account: it may not send the script inline.
            if not settings.twilio_trial_echo:
                return "failed", (
                    "This is a trial Twilio account, which can't place PillPal's calls. Upgrade the "
                    "Twilio account, or for a local demo set TWILIO_TRIAL_ECHO=true (see .env.example)."
                )
            # Opt-in, local demos only (see config.py): link to Twilio's "echo" Twimlet, which
            # serves back the script given in the link. Trial accounts refuse the Method
            # parameter too, so only To, From and Url are sent.
            r = httpx.post(
                url, auth=auth, timeout=15,
                data={**base, "Url": f"{TWIMLET_ECHO}?{urlencode({'Twiml': script})}"},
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


def send_email(settings: Settings, to: str, subject: str, body: str, html: str | None = None) -> tuple[str, str]:
    if not settings.email_configured:
        return "simulated", f"Email isn't set up, so nothing was sent. Subject: {subject}"[:255]
    msg = EmailMessage()
    msg["From"] = settings.email_from
    msg["To"] = to
    msg["Subject"] = subject
    msg.set_content(body)
    if html:
        msg.add_alternative(html, subtype="html")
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

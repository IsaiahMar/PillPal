from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "sqlite:///./pillpal.db"
    supabase_url: str = ""
    supabase_jwt_secret: str = ""  # legacy HS256 projects only
    cors_origins: list[str] = ["http://localhost:5173"]
    # A dose still not taken this many minutes after its time counts as missed.
    missed_after_minutes: int = 60
    # LOCAL DEMOS ONLY: lets the sign-in form use built-in demo accounts without Supabase.
    # Tokens are signed with SUPABASE_JWT_SECRET. Never enable on a real deployment.
    dev_login: bool = False

    # Where the frontend lives; used for links in emails (caregiver invitations).
    frontend_url: str = "http://localhost:5173"

    # --- Reminders -----------------------------------------------------------------
    # The background job that sends reminders and missed-dose emails.
    reminders_enabled: bool = True
    reminder_interval_seconds: int = 30
    # Hosts that only run code per request (serverless) can't keep the reminder loop alive.
    # Set CRON_SECRET and have a scheduler POST /api/cron/tick every minute with the header
    # "X-Cron-Secret: <value>". Blank leaves that endpoint switched off (404).
    cron_secret: str = ""
    invite_valid_days: int = 7

    # Phone calls (Twilio Voice). Leave blank to run in "simulated" mode: calls are
    # recorded in the notifications table and shown in the app, but no phone rings.
    twilio_account_sid: str = ""
    twilio_auth_token: str = ""
    twilio_from_number: str = ""  # your Twilio number, e.g. +15551234567
    # LOCAL DEMOS ON A TRIAL TWILIO ACCOUNT ONLY. Trial accounts refuse the call script sent
    # inline, so with this on PillPal hands Twilio a link to its public "echo" Twimlet
    # (twimlets.com) with the script in the link. That puts what the call says (medicine names,
    # verification codes) and the press-1 link into a web address on a second Twilio service,
    # where it may be logged. Never enable it with real patients; upgrade the account instead.
    twilio_trial_echo: bool = False
    # Only ordinary phone numbers in these regions can be called (stops calls to expensive
    # destinations: other countries that share +1, premium-rate and personal numbers).
    call_regions: list[str] = ["US", "CA"]
    # Safety cap on reminder calls to one patient in any 24 hours.
    max_calls_per_day: int = 30
    # The address Twilio can reach this API at from the internet (a deployed URL, or a tunnel
    # such as ngrok/cloudflared while developing), e.g. https://abc123.ngrok-free.app
    # When set, reminder calls say "press 1 once you've taken it" and pressing 1 marks the doses
    # taken. Leave blank and calls just speak the reminder.
    public_api_url: str = ""

    # Label photos (optional). With a Google Gemini API key, a photo of a prescription label is
    # sent to Gemini to be read, which copes with curved bottles and poor light far better than
    # the on-device reader. Leave blank and photos are read on the patient's device and never
    # leave it. Keep the key on the server only.
    gemini_api_key: str = ""
    gemini_model: str = "gemini-2.5-flash"

    # Email (any SMTP server). Leave SMTP_HOST blank for simulated mode.
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_username: str = ""
    smtp_password: str = ""
    email_from: str = "PillPal <no-reply@pillpal.local>"

    @property
    def calls_configured(self) -> bool:
        return bool(self.twilio_account_sid and self.twilio_auth_token and self.twilio_from_number)

    @property
    def keypress_configured(self) -> bool:
        return self.calls_configured and self.public_api_url.startswith("https://")

    @property
    def label_ai_configured(self) -> bool:
        return bool(self.gemini_api_key)

    @property
    def email_configured(self) -> bool:
        return bool(self.smtp_host)


@lru_cache
def get_settings() -> Settings:
    return Settings()

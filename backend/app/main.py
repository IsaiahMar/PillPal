import asyncio
import logging
from contextlib import asynccontextmanager, suppress

from urllib.parse import urlsplit

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from . import models  # noqa: F401  (registers tables)
from .config import get_settings
from .db import Base, SessionLocal, engine
from .routers import caregivers, contacts, dev, doctors, doses, medications, profile, reminders, voice, workflow
from .services.reminders import run_tick
from .timeutil import utcnow

log = logging.getLogger("pillpal.reminders")


def _tick_once() -> dict:
    with SessionLocal() as db:
        return run_tick(db, utcnow(), get_settings())


async def reminder_loop(interval: int) -> None:
    """Sends due-dose calls/emails and missed-dose emails for as long as the server runs."""
    while True:
        try:
            result = await asyncio.to_thread(_tick_once)
            if any(result.values()):
                log.info("Reminder job: %s", result)
        except Exception:
            log.exception("Reminder job failed; will try again")
        await asyncio.sleep(interval)


def create_app(create_tables: bool = True) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI):
        if create_tables:
            # Prototype convenience. Switch to Alembic migrations before real data.
            Base.metadata.create_all(engine)
        job = None
        settings = get_settings()
        if create_tables and settings.reminders_enabled:
            job = asyncio.create_task(reminder_loop(settings.reminder_interval_seconds))
        yield
        if job is not None:
            job.cancel()
            with suppress(asyncio.CancelledError):
                await job

    app = FastAPI(title="PillPal API", version="0.1.0", lifespan=lifespan)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=get_settings().cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    settings = get_settings()
    if settings.dev_login and settings.public_api_url:
        # Local demo behind a public tunnel (so Twilio can post keypresses): the demo accounts
        # must not be reachable from the internet, so tunnelled requests may only use /api/voice/.
        public_host = urlsplit(settings.public_api_url).netloc.lower()

        @app.middleware("http")
        async def tunnel_guard(request: Request, call_next):
            hosts = {request.headers.get("host", "").lower(), request.headers.get("x-forwarded-host", "").lower()}
            tunnelled = public_host in hosts or "x-forwarded-for" in request.headers or "cf-connecting-ip" in request.headers
            if tunnelled and not request.url.path.startswith("/api/voice/"):
                return JSONResponse({"detail": "Not found"}, status_code=404)
            return await call_next(request)

    @app.get("/api/health", tags=["health"])
    def health():
        return {"ok": True}

    for r in (
        workflow.router,
        profile.router,
        medications.router,
        doses.router,
        contacts.router,
        doctors.patient_router,
        doctors.doctor_router,
        reminders.router,
        voice.router,
        caregivers.patient_router,
        caregivers.care_router,
        dev.router,
    ):
        app.include_router(r)
    return app


app = create_app()

import asyncio
import logging
from contextlib import asynccontextmanager, suppress

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from . import models  # noqa: F401  (registers tables)
from .config import get_settings
from .db import Base, SessionLocal, engine
from .routers import caregivers, contacts, dev, doctors, doses, medications, profile, reminders, workflow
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
        caregivers.patient_router,
        caregivers.care_router,
        dev.router,
    ):
        app.include_router(r)
    return app


app = create_app()

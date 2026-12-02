from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from . import models  # noqa: F401  (registers tables)
from .config import get_settings
from .db import Base, engine
from .routers import contacts, dev, doses, medications, profile


def create_app(create_tables: bool = True) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI):
        if create_tables:
            # Prototype convenience. Switch to Alembic migrations before real data.
            Base.metadata.create_all(engine)
        yield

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

    for r in (profile.router, medications.router, doses.router, contacts.router, dev.router):
        app.include_router(r)
    return app


app = create_app()

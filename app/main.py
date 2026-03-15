import asyncio
import logging
from contextlib import asynccontextmanager
from datetime import datetime, timezone

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import select

from app.config import settings
from app.database import async_session, engine, Base
from app.models import Link  # noqa: F401 — register models
from app.redis import close_redis, init_redis
from app.routers import auth_router, links_router, redirect_router

logger = logging.getLogger("url_shortener")


async def _expire_links_loop():  # pragma: no cover
    """Background loop that deactivates expired links."""
    while True:
        try:
            async with async_session() as session:
                now = datetime.now(timezone.utc)
                result = await session.execute(
                    select(Link).where(
                        Link.is_active == True,  # noqa: E712
                        Link.expires_at != None,  # noqa: E711
                        Link.expires_at < now,
                    )
                )
                expired = result.scalars().all()
                for link in expired:
                    link.is_active = False
                if expired:
                    await session.commit()
                    logger.info("Deactivated %d expired link(s)", len(expired))
        except Exception as exc:
            logger.error("Error in expiry loop: %s", exc)
        await asyncio.sleep(settings.EXPIRY_CHECK_INTERVAL_SECONDS)


@asynccontextmanager
async def lifespan(app: FastAPI):  # pragma: no cover
    # Startup
    await init_redis()
    # Create tables (for dev convenience; Alembic for prod)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    # Start background task
    task = asyncio.create_task(_expire_links_loop())
    logger.info("URL Shortener started")
    yield
    # Shutdown
    task.cancel()
    await close_redis()
    await engine.dispose()


app = FastAPI(
    title="URL Shortener",
    description="A fast, feature-rich URL shortener with analytics, auth, and caching.",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Register routers — order matters: /links/* before /{short_code}
app.include_router(auth_router.router)
app.include_router(links_router.router)
app.include_router(redirect_router.router)


@app.get("/", tags=["Health"])
async def health():
    return {"status": "ok", "service": "url-shortener"}

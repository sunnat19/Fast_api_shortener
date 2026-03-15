import json
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import RedirectResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.dependencies import get_db
from app.models import Link
from app.redis import get_redis
from app.config import settings

router = APIRouter(tags=["Redirect"])


@router.get("/{short_code}")
async def redirect_to_original(
    short_code: str,
    db: AsyncSession = Depends(get_db),
):
    r = get_redis()

    # 1. Try Redis cache
    cached = await r.get(f"link:{short_code}")
    if cached:
        data = json.loads(cached)
        if not data.get("is_active", True):
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Link is not active")
        # Check expiry from cache
        if data.get("expires_at"):
            exp = datetime.fromisoformat(data["expires_at"])
            if exp.tzinfo is None:
                exp = exp.replace(tzinfo=timezone.utc)
            if exp < datetime.now(timezone.utc):
                raise HTTPException(
                    status_code=status.HTTP_410_GONE, detail="Link has expired"
                )
        original_url = data["original_url"]

        # Update stats in DB (fire-and-forget in background would be ideal,
        # but for correctness we do it inline)
        result = await db.execute(
            select(Link).where(
                Link.short_code == short_code, Link.is_active == True  # noqa: E712
            )
        )
        link = result.scalar_one_or_none()
        if link:
            link.access_count += 1
            link.last_accessed_at = datetime.now(timezone.utc)
            await db.commit()

        return RedirectResponse(url=original_url, status_code=status.HTTP_307_TEMPORARY_REDIRECT)

    # 2. Fallback to DB
    result = await db.execute(
        select(Link).where(
            Link.short_code == short_code, Link.is_active == True  # noqa: E712
        )
    )
    link = result.scalar_one_or_none()
    if link is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Short link not found"
        )

    # Check expiry
    if link.expires_at and link.expires_at.replace(tzinfo=timezone.utc) < datetime.now(timezone.utc):
        link.is_active = False
        await db.commit()
        raise HTTPException(
            status_code=status.HTTP_410_GONE, detail="Link has expired"
        )

    # Update stats
    link.access_count += 1
    link.last_accessed_at = datetime.now(timezone.utc)
    await db.commit()

    # Populate cache
    payload = json.dumps(
        {
            "original_url": link.original_url,
            "expires_at": link.expires_at.isoformat() if link.expires_at else None,
            "is_active": link.is_active,
        }
    )
    ttl = settings.LINK_CACHE_TTL_SECONDS
    if link.expires_at:
        remaining = (
            link.expires_at.replace(tzinfo=timezone.utc) - datetime.now(timezone.utc)
        ).total_seconds()
        if remaining > 0:
            ttl = min(ttl, int(remaining))
    await r.setex(f"link:{short_code}", ttl, payload)

    return RedirectResponse(
        url=link.original_url, status_code=status.HTTP_307_TEMPORARY_REDIRECT
    )

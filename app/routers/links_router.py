import json
import secrets
import string
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.dependencies import get_current_user, get_current_user_optional, get_db
from app.models import Link, User
from app.redis import get_redis
from app.schemas import CleanupRequest, LinkCreate, LinkResponse, LinkStats, LinkUpdate

router = APIRouter(prefix="/links", tags=["Links"])

ALPHABET = string.ascii_letters + string.digits


def _generate_code(length: int = settings.SHORT_CODE_LENGTH) -> str:
    return "".join(secrets.choice(ALPHABET) for _ in range(length))


# ─── helpers ───────────────────────────────────────────────────────
async def _cache_link(link: Link) -> None:
    """Put link data into Redis."""
    r = get_redis()
    payload = json.dumps(
        {
            "original_url": link.original_url,
            "expires_at": link.expires_at.isoformat() if link.expires_at else None,
            "is_active": link.is_active,
        }
    )
    ttl = settings.LINK_CACHE_TTL_SECONDS
    if link.expires_at:
        remaining = (link.expires_at.replace(tzinfo=timezone.utc) - datetime.now(timezone.utc)).total_seconds()
        if remaining > 0:
            ttl = min(ttl, int(remaining))
    await r.setex(f"link:{link.short_code}", ttl, payload)


async def _invalidate_cache(short_code: str) -> None:
    r = get_redis()
    await r.delete(f"link:{short_code}")


async def _get_link_or_404(
    short_code: str, db: AsyncSession, active_only: bool = True
) -> Link:
    stmt = select(Link).where(Link.short_code == short_code)
    if active_only:
        stmt = stmt.where(Link.is_active == True)  # noqa: E712
    result = await db.execute(stmt)
    link = result.scalar_one_or_none()
    if link is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Short link not found"
        )
    return link


# ─── POST /links/shorten ──────────────────────────────────────────
@router.post("/shorten", response_model=LinkResponse, status_code=status.HTTP_201_CREATED)
async def create_short_link(
    data: LinkCreate,
    db: AsyncSession = Depends(get_db),
    user: User | None = Depends(get_current_user_optional),
):
    if data.custom_alias:
        existing = await db.execute(
            select(Link).where(Link.short_code == data.custom_alias)
        )
        if existing.scalar_one_or_none():
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Custom alias already in use",
            )
        short_code = data.custom_alias
    else:
        for _ in range(10):
            short_code = _generate_code()
            existing = await db.execute(
                select(Link).where(Link.short_code == short_code)
            )
            if existing.scalar_one_or_none() is None:
                break
        else:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Unable to generate unique short code",
            )

    link = Link(
        short_code=short_code,
        original_url=str(data.original_url),
        user_id=user.id if user else None,
        expires_at=data.expires_at,
    )
    db.add(link)
    await db.commit()
    await db.refresh(link)

    await _cache_link(link)
    return link


# ─── GET /links/search ────────────────────────────────────────────
@router.get("/search", response_model=list[LinkResponse])
async def search_by_url(
    original_url: str = Query(..., description="Original URL to search for"),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(Link).where(
            Link.original_url == original_url, Link.is_active == True  # noqa: E712
        )
    )
    return result.scalars().all()


# ─── GET /links/expired ───────────────────────────────────────────
@router.get("/expired", response_model=list[LinkResponse])
async def list_expired(db: AsyncSession = Depends(get_db)):
    result = await db.execute(
        select(Link).where(Link.is_active == False).order_by(Link.created_at.desc())  # noqa: E712
    )
    return result.scalars().all()


# ─── POST /links/cleanup ──────────────────────────────────────────
@router.post("/cleanup", status_code=status.HTTP_200_OK)
async def cleanup_unused(
    body: CleanupRequest,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    threshold = datetime.now(timezone.utc) - timedelta(days=body.days)
    result = await db.execute(
        select(Link).where(
            Link.is_active == True,  # noqa: E712
            (Link.last_accessed_at < threshold) | (
                (Link.last_accessed_at == None) & (Link.created_at < threshold)  # noqa: E711
            ),
        )
    )
    links = result.scalars().all()
    count = 0
    for link in links:
        link.is_active = False
        await _invalidate_cache(link.short_code)
        count += 1
    await db.commit()
    return {"deactivated": count}


# ─── GET /links/{short_code} ──────────────────────────────────────
@router.get("/{short_code}", response_model=LinkResponse)
async def get_link_info(
    short_code: str,
    db: AsyncSession = Depends(get_db),
):
    return await _get_link_or_404(short_code, db)


# ─── PUT /links/{short_code} ──────────────────────────────────────
@router.put("/{short_code}", response_model=LinkResponse)
async def update_link(
    short_code: str,
    data: LinkUpdate,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    link = await _get_link_or_404(short_code, db)
    if link.user_id is not None and link.user_id != user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You are not the owner of this link",
        )
    link.original_url = str(data.original_url)
    await db.commit()
    await db.refresh(link)
    await _invalidate_cache(short_code)
    await _cache_link(link)
    return link


# ─── DELETE /links/{short_code} ───────────────────────────────────
@router.delete("/{short_code}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_link(
    short_code: str,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    link = await _get_link_or_404(short_code, db)
    if link.user_id is not None and link.user_id != user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You are not the owner of this link",
        )
    link.is_active = False
    await db.commit()
    await _invalidate_cache(short_code)


# ─── GET /links/{short_code}/stats ────────────────────────────────
@router.get("/{short_code}/stats", response_model=LinkStats)
async def link_stats(
    short_code: str,
    db: AsyncSession = Depends(get_db),
):
    return await _get_link_or_404(short_code, db, active_only=False)

"""Functional tests for GET /{short_code} — redirect endpoint."""

import json
from datetime import datetime, timedelta, timezone

import pytest
from httpx import AsyncClient


class TestRedirect:
    async def test_redirect_success(self, client: AsyncClient, created_link):
        code = created_link["short_code"]
        resp = await client.get(f"/{code}", follow_redirects=False)
        assert resp.status_code == 307
        assert resp.headers["location"] == created_link["original_url"]

    async def test_redirect_increments_count(self, client: AsyncClient, created_link):
        code = created_link["short_code"]
        # Access twice
        await client.get(f"/{code}", follow_redirects=False)
        await client.get(f"/{code}", follow_redirects=False)
        # Check stats
        resp = await client.get(f"/links/{code}/stats")
        assert resp.json()["access_count"] == 2

    async def test_redirect_nonexistent(self, client: AsyncClient):
        resp = await client.get("/nonexistent99", follow_redirects=False)
        assert resp.status_code == 404

    async def test_redirect_deleted_link(self, client: AsyncClient, auth_headers, created_link):
        code = created_link["short_code"]
        await client.delete(f"/links/{code}", headers=auth_headers)
        resp = await client.get(f"/{code}", follow_redirects=False)
        assert resp.status_code == 404

    async def test_redirect_expired_link(self, client: AsyncClient):
        """Create a link with expires_at in the past, then try to redirect."""
        past = (datetime.now(timezone.utc) - timedelta(hours=1)).isoformat()
        create_resp = await client.post(
            "/links/shorten",
            json={"original_url": "https://expired.com", "expires_at": past},
        )
        code = create_resp.json()["short_code"]
        resp = await client.get(f"/{code}", follow_redirects=False)
        assert resp.status_code in (404, 410)

    async def test_redirect_updates_last_accessed(self, client: AsyncClient, created_link):
        code = created_link["short_code"]
        await client.get(f"/{code}", follow_redirects=False)
        resp = await client.get(f"/links/{code}/stats")
        assert resp.json()["last_accessed_at"] is not None

    async def test_redirect_cache_hit(self, client: AsyncClient, created_link):
        """Second redirect should hit the Redis cache populated by the first."""
        code = created_link["short_code"]
        # First call — cache miss, populates cache
        r1 = await client.get(f"/{code}", follow_redirects=False)
        assert r1.status_code == 307
        # Second call — should hit cache
        r2 = await client.get(f"/{code}", follow_redirects=False)
        assert r2.status_code == 307
        assert r2.headers["location"] == created_link["original_url"]
        # Stats should reflect both accesses
        resp = await client.get(f"/links/{code}/stats")
        assert resp.json()["access_count"] == 2

    async def test_redirect_after_update_invalidates_cache(
        self, client: AsyncClient, auth_headers, created_link
    ):
        code = created_link["short_code"]
        # Hit redirect to populate cache
        await client.get(f"/{code}", follow_redirects=False)
        # Update the URL
        await client.put(
            f"/links/{code}",
            json={"original_url": "https://updated-url.com"},
            headers=auth_headers,
        )
        # Next redirect should serve the new URL
        resp = await client.get(f"/{code}", follow_redirects=False)
        assert resp.status_code == 307
        assert resp.headers["location"] == "https://updated-url.com/"

    async def test_redirect_db_fallback_no_cache(
        self, client: AsyncClient, auth_headers, created_link
    ):
        """When cache is flushed, redirect should fall back to DB lookup."""
        import fakeredis.aioredis

        code = created_link["short_code"]
        # Flush Redis so the cache is empty
        fake_r = fakeredis.aioredis.FakeRedis(decode_responses=True)
        await fake_r.flushall()

        import app.redis as redis_module
        await redis_module.redis_client.flushall()

        # Redirect should still work via DB fallback
        resp = await client.get(f"/{code}", follow_redirects=False)
        assert resp.status_code == 307
        assert resp.headers["location"] == created_link["original_url"]

    async def test_redirect_inactive_from_cache(
        self, client: AsyncClient, auth_headers, created_link
    ):
        """Redirect should return 404 when cached link is marked inactive."""
        import app.redis as redis_module
        r = redis_module.redis_client

        code = created_link["short_code"]
        # Manually set a cached entry with is_active=False
        payload = json.dumps({
            "original_url": created_link["original_url"],
            "expires_at": None,
            "is_active": False,
        })
        await r.setex(f"link:{code}", 3600, payload)

        resp = await client.get(f"/{code}", follow_redirects=False)
        assert resp.status_code == 404

    async def test_redirect_expired_from_db_no_cache(
        self, client: AsyncClient
    ):
        """Expired link should return 410 when reached via DB fallback path."""
        import app.redis as redis_module

        past = (datetime.now(timezone.utc) - timedelta(hours=1)).isoformat()
        create_resp = await client.post(
            "/links/shorten",
            json={"original_url": "https://expired-nocache.com", "expires_at": past},
        )
        code = create_resp.json()["short_code"]

        # Flush cache so redirect goes through DB fallback
        await redis_module.redis_client.flushall()

        resp = await client.get(f"/{code}", follow_redirects=False)
        assert resp.status_code in (404, 410)


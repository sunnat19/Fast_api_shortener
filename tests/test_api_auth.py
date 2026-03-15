"""Functional tests for /auth endpoints."""

import pytest
from httpx import AsyncClient


class TestRegister:
    async def test_register_success(self, client: AsyncClient):
        resp = await client.post(
            "/auth/register",
            json={"username": "alice", "password": "secret123"},
        )
        assert resp.status_code == 201
        data = resp.json()
        assert data["username"] == "alice"
        assert "id" in data
        assert "created_at" in data

    async def test_register_duplicate_username(self, client: AsyncClient):
        await client.post(
            "/auth/register",
            json={"username": "sunnat", "password": "pass123456"},
        )
        resp = await client.post(
            "/auth/register",
            json={"username": "sunnat", "password": "other12345"},
        )
        assert resp.status_code == 409
        assert "already taken" in resp.json()["detail"].lower()

    async def test_register_short_username(self, client: AsyncClient):
        resp = await client.post(
            "/auth/register",
            json={"username": "ab", "password": "secret123"},
        )
        assert resp.status_code == 422

    async def test_register_short_password(self, client: AsyncClient):
        resp = await client.post(
            "/auth/register",
            json={"username": "charlie", "password": "12345"},
        )
        assert resp.status_code == 422

    async def test_register_missing_fields(self, client: AsyncClient):
        resp = await client.post("/auth/register", json={})
        assert resp.status_code == 422


class TestLogin:
    async def test_login_success(self, client: AsyncClient):
        await client.post(
            "/auth/register",
            json={"username": "dave", "password": "secret123"},
        )
        resp = await client.post(
            "/auth/login",
            data={"username": "dave", "password": "secret123"},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert "access_token" in data
        assert data["token_type"] == "bearer"

    async def test_login_wrong_password(self, client: AsyncClient):
        await client.post(
            "/auth/register",
            json={"username": "eve", "password": "correct123"},
        )
        resp = await client.post(
            "/auth/login",
            data={"username": "eve", "password": "wrongwrong"},
        )
        assert resp.status_code == 401

    async def test_login_nonexistent_user(self, client: AsyncClient):
        resp = await client.post(
            "/auth/login",
            data={"username": "ghost", "password": "noexist123"},
        )
        assert resp.status_code == 401

import pytest
from httpx import AsyncClient


@pytest.mark.asyncio
async def test_register_success(client: AsyncClient):
    """User can register with email, password, full_name, and organisation_name."""
    response = await client.post(
        "/api/v1/auth/register",
        json={
            "email": "owner@acmedevelopers.com",
            "password": "SecurePassword123!",
            "full_name": "Rahul Sharma",
            "organisation_name": "Acme Developers",
        },
    )
    assert response.status_code == 201
    data = response.json()
    assert "access_token" in data
    assert "refresh_token" in data
    assert data["token_type"] == "bearer"


@pytest.mark.asyncio
async def test_register_duplicate_email_fails(client: AsyncClient):
    """Registering with an existing email returns 409 Conflict."""
    payload = {
        "email": "duplicate@example.com",
        "password": "SecurePassword123!",
        "full_name": "First User",
        "organisation_name": "Org One",
    }
    r1 = await client.post("/api/v1/auth/register", json=payload)
    assert r1.status_code == 201

    r2 = await client.post("/api/v1/auth/register", json=payload)
    assert r2.status_code == 409
    assert r2.json()["code"] == "conflict"


@pytest.mark.asyncio
async def test_login_success(client: AsyncClient):
    """Registered user can log in and receive token pair."""
    # Register first
    await client.post(
        "/api/v1/auth/register",
        json={
            "email": "loginuser@example.com",
            "password": "Password123!",
            "full_name": "Login User",
            "organisation_name": "Login Org",
        },
    )

    # Login
    response = await client.post(
        "/api/v1/auth/login",
        json={
            "email": "loginuser@example.com",
            "password": "Password123!",
        },
    )
    assert response.status_code == 200
    data = response.json()
    assert "access_token" in data
    assert "refresh_token" in data


@pytest.mark.asyncio
async def test_login_invalid_password_fails(client: AsyncClient):
    """Login with wrong password returns 401 Unauthorized."""
    await client.post(
        "/api/v1/auth/register",
        json={
            "email": "wrongpwd@example.com",
            "password": "CorrectPassword123!",
            "full_name": "User",
            "organisation_name": "Org",
        },
    )

    response = await client.post(
        "/api/v1/auth/login",
        json={
            "email": "wrongpwd@example.com",
            "password": "WrongPassword999!",
        },
    )
    assert response.status_code == 401
    assert response.json()["code"] == "unauthorized"


@pytest.mark.asyncio
async def test_refresh_token_success(client: AsyncClient):
    """Valid refresh token exchanges for a new token pair."""
    reg = await client.post(
        "/api/v1/auth/register",
        json={
            "email": "refresh@example.com",
            "password": "Password123!",
            "full_name": "Refresh User",
            "organisation_name": "Refresh Org",
        },
    )
    refresh_token = reg.json()["refresh_token"]

    response = await client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": refresh_token},
    )
    assert response.status_code == 200
    assert "access_token" in response.json()
    assert "refresh_token" in response.json()


@pytest.mark.asyncio
async def test_get_current_user_me(client: AsyncClient):
    """GET /auth/me returns current user profile and organisation context."""
    reg = await client.post(
        "/api/v1/auth/register",
        json={
            "email": "me@example.com",
            "password": "Password123!",
            "full_name": "Me User",
            "organisation_name": "My Builders",
        },
    )
    token = reg.json()["access_token"]

    response = await client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert response.status_code == 200
    data = response.json()
    assert data["user"]["email"] == "me@example.com"
    assert data["organisation_name"] == "My Builders"
    assert data["role"] == "owner"

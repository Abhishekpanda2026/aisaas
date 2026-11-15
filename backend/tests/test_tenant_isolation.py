import pytest
from httpx import AsyncClient


@pytest.mark.asyncio
async def test_tenant_isolation_member_lists(client: AsyncClient):
    """
    Critical security test:
    Organisation A's user must never see Organisation B's members or data.
    """
    # 1. Create Organisation A with User A
    reg_a = await client.post(
        "/api/v1/auth/register",
        json={
            "email": "alice@company-a.com",
            "password": "Password123!",
            "full_name": "Alice A",
            "organisation_name": "Company A",
        },
    )
    token_a = reg_a.json()["access_token"]

    # 2. Create Organisation B with User B
    reg_b = await client.post(
        "/api/v1/auth/register",
        json={
            "email": "bob@company-b.com",
            "password": "Password123!",
            "full_name": "Bob B",
            "organisation_name": "Company B",
        },
    )
    token_b = reg_b.json()["access_token"]

    # 3. User A queries current organisation -> should only see Company A
    res_a = await client.get(
        "/api/v1/organisations/current",
        headers={"Authorization": f"Bearer {token_a}"},
    )
    assert res_a.status_code == 200
    assert res_a.json()["name"] == "Company A"

    # 4. User B queries current organisation -> should only see Company B
    res_b = await client.get(
        "/api/v1/organisations/current",
        headers={"Authorization": f"Bearer {token_b}"},
    )
    assert res_b.status_code == 200
    assert res_b.json()["name"] == "Company B"

    # 5. User A lists members -> only Alice is present, Bob is NOT present
    members_a = await client.get(
        "/api/v1/organisations/members",
        headers={"Authorization": f"Bearer {token_a}"},
    )
    assert members_a.status_code == 200
    emails_in_a = [m["user"]["email"] for m in members_a.json()]
    assert "alice@company-a.com" in emails_in_a
    assert "bob@company-b.com" not in emails_in_a

    # 6. User B lists members -> only Bob is present, Alice is NOT present
    members_b = await client.get(
        "/api/v1/organisations/members",
        headers={"Authorization": f"Bearer {token_b}"},
    )
    assert members_b.status_code == 200
    emails_in_b = [m["user"]["email"] for m in members_b.json()]
    assert "bob@company-b.com" in emails_in_b
    assert "alice@company-a.com" not in emails_in_b


@pytest.mark.asyncio
async def test_unauthenticated_requests_are_rejected(client: AsyncClient):
    """Protected routes reject requests without a valid Bearer token."""
    routes = [
        ("GET", "/api/v1/auth/me"),
        ("GET", "/api/v1/organisations/current"),
        ("PATCH", "/api/v1/organisations/current"),
        ("GET", "/api/v1/organisations/members"),
        ("POST", "/api/v1/organisations/members"),
    ]

    for method, route in routes:
        if method == "GET":
            response = await client.get(route)
        elif method == "PATCH":
            response = await client.patch(route, json={"name": "Hacked"})
        elif method == "POST":
            response = await client.post(route, json={"email": "hacked@test.com"})
        assert response.status_code == 401, f"{method} {route} should return 401"

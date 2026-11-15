import pytest
from httpx import AsyncClient


@pytest.mark.asyncio
async def test_get_current_organisation(client: AsyncClient):
    """User can view their organisation details."""
    reg = await client.post(
        "/api/v1/auth/register",
        json={
            "email": "orguser@example.com",
            "password": "Password123!",
            "full_name": "Org User",
            "organisation_name": "Apex Realty",
        },
    )
    token = reg.json()["access_token"]

    response = await client.get(
        "/api/v1/organisations/current",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert response.status_code == 200
    data = response.json()
    assert data["name"] == "Apex Realty"


@pytest.mark.asyncio
async def test_update_organisation_by_owner(client: AsyncClient):
    """Owner can update organisation name, email, and phone."""
    reg = await client.post(
        "/api/v1/auth/register",
        json={
            "email": "owner2@example.com",
            "password": "Password123!",
            "full_name": "Owner Two",
            "organisation_name": "Original Name",
        },
    )
    token = reg.json()["access_token"]

    response = await client.patch(
        "/api/v1/organisations/current",
        json={
            "name": "Updated Apex Realty",
            "phone": "+919876543210",
        },
        headers={"Authorization": f"Bearer {token}"},
    )
    assert response.status_code == 200
    data = response.json()
    assert data["name"] == "Updated Apex Realty"
    assert data["phone"] == "+919876543210"


@pytest.mark.asyncio
async def test_add_and_list_members(client: AsyncClient):
    """Owner can add an existing registered user as a salesperson."""
    # Register owner
    reg_owner = await client.post(
        "/api/v1/auth/register",
        json={
            "email": "boss@builder.com",
            "password": "Password123!",
            "full_name": "Boss",
            "organisation_name": "Builder Corp",
        },
    )
    owner_token = reg_owner.json()["access_token"]

    # Register another user (who is currently in their own separate org)
    await client.post(
        "/api/v1/auth/register",
        json={
            "email": "salesperson@builder.com",
            "password": "Password123!",
            "full_name": "Sales Rep",
            "organisation_name": "Solo Org",
        },
    )

    # Add as salesperson to Builder Corp
    add_resp = await client.post(
        "/api/v1/organisations/members",
        json={
            "email": "salesperson@builder.com",
            "role": "salesperson",
        },
        headers={"Authorization": f"Bearer {owner_token}"},
    )
    assert add_resp.status_code == 201
    assert add_resp.json()["role"] == "salesperson"

    # List members
    list_resp = await client.get(
        "/api/v1/organisations/members",
        headers={"Authorization": f"Bearer {owner_token}"},
    )
    assert list_resp.status_code == 200
    members = list_resp.json()
    assert len(members) == 2
    emails = [m["user"]["email"] for m in members]
    assert "boss@builder.com" in emails
    assert "salesperson@builder.com" in emails

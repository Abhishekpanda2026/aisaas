import pytest
from httpx import AsyncClient


async def _register(
    client: AsyncClient,
    email: str,
    org_name: str,
    full_name: str = "Test Owner",
) -> str:
    resp = await client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "password": "Password123!",
            "full_name": full_name,
            "organisation_name": org_name,
        },
    )
    assert resp.status_code == 201
    return resp.json()["access_token"]


@pytest.mark.asyncio
async def test_project_create_list_get_update_archive(client: AsyncClient):
    """Owner can create, view, update, and archive projects."""
    token = await _register(client, "owner@realty1.com", "Realty One")
    headers = {"Authorization": f"Bearer {token}"}

    # Create project (also verifies case-insensitive enum normalization)
    create_resp = await client.post(
        "/api/v1/projects",
        json={
            "name": "Green Valley Residency",
            "description": "2 & 3 BHK luxury apartments",
            "property_type": "Apartment",
            "location": "Jaipur",
            "starting_price": "5500000.00",
            "maximum_price": "9500000.00",
            "status": "Active",
        },
        headers=headers,
    )
    assert create_resp.status_code == 201
    project = create_resp.json()
    assert project["name"] == "Green Valley Residency"
    assert project["property_type"] == "apartment"
    assert project["status"] == "active"
    assert project["is_archived"] is False
    project_id = project["id"]

    # Get single project
    get_resp = await client.get(f"/api/v1/projects/{project_id}", headers=headers)
    assert get_resp.status_code == 200
    assert get_resp.json()["location"] == "Jaipur"

    # Update project
    patch_resp = await client.patch(
        f"/api/v1/projects/{project_id}",
        json={
            "name": "Green Valley Phase 2",
            "status": "completed",
            "maximum_price": "10500000.00",
        },
        headers=headers,
    )
    assert patch_resp.status_code == 200
    assert patch_resp.json()["name"] == "Green Valley Phase 2"
    assert patch_resp.json()["status"] == "completed"

    # Archive project
    del_resp = await client.delete(f"/api/v1/projects/{project_id}", headers=headers)
    assert del_resp.status_code == 200
    assert del_resp.json()["is_archived"] is True
    assert del_resp.json()["status"] == "inactive"

    # Excluded from default listing, included when include_archived=true
    list_default = await client.get("/api/v1/projects", headers=headers)
    assert list_default.status_code == 200
    assert list_default.json()["total"] == 0

    list_archived = await client.get(
        "/api/v1/projects?include_archived=true", headers=headers
    )
    assert list_archived.status_code == 200
    assert list_archived.json()["total"] == 1


@pytest.mark.asyncio
async def test_project_search_and_filters(client: AsyncClient):
    """Projects can be searched and filtered by status, property_type, and location."""
    token = await _register(client, "filter@realty.com", "Filter Realty")
    headers = {"Authorization": f"Bearer {token}"}

    projects = [
        {
            "name": "Sunrise Towers",
            "property_type": "apartment",
            "location": "Pune West",
            "status": "active",
        },
        {
            "name": "Palm Villas",
            "property_type": "villa",
            "location": "Goa North",
            "status": "active",
        },
        {
            "name": "Metro Hub",
            "property_type": "commercial",
            "location": "Pune East",
            "status": "completed",
        },
    ]
    for payload in projects:
        r = await client.post("/api/v1/projects", json=payload, headers=headers)
        assert r.status_code == 201

    # Filter by property_type
    r1 = await client.get("/api/v1/projects?property_type=villa", headers=headers)
    assert r1.status_code == 200
    assert r1.json()["total"] == 1
    assert r1.json()["items"][0]["name"] == "Palm Villas"

    # Filter by status
    r2 = await client.get("/api/v1/projects?status=completed", headers=headers)
    assert r2.status_code == 200
    assert r2.json()["total"] == 1
    assert r2.json()["items"][0]["name"] == "Metro Hub"

    # Search by location / name
    r3 = await client.get("/api/v1/projects?search=Pune", headers=headers)
    assert r3.status_code == 200
    assert r3.json()["total"] == 2


@pytest.mark.asyncio
async def test_project_invalid_price_range_fails(client: AsyncClient):
    """maximum_price < starting_price returns 422 validation error."""
    token = await _register(client, "price@realty.com", "Price Realty")
    headers = {"Authorization": f"Bearer {token}"}

    resp = await client.post(
        "/api/v1/projects",
        json={
            "name": "Bad Price Project",
            "property_type": "plot",
            "location": "Jaipur",
            "starting_price": "9000000",
            "maximum_price": "5000000",
        },
        headers=headers,
    )
    assert resp.status_code == 422


@pytest.mark.asyncio
async def test_project_salesperson_permissions_and_cross_org_isolation(
    client: AsyncClient,
):
    """
    Salespeople can view org projects but cannot create/update/archive them.
    Users of Org B cannot view, update, or archive Org A's projects.
    """
    owner_a = await _register(client, "ownera@orga.com", "Org A")
    owner_b = await _register(client, "ownerb@orgb.com", "Org B")

    # Add salesperson directly into Org A
    add_sp = await client.post(
        "/api/v1/organisations/members",
        json={
            "email": "salesa@orga.com",
            "role": "salesperson",
            "full_name": "Salesperson A",
            "password": "Password123!",
        },
        headers={"Authorization": f"Bearer {owner_a}"},
    )
    assert add_sp.status_code == 201

    login_sp = await client.post(
        "/api/v1/auth/login",
        json={"email": "salesa@orga.com", "password": "Password123!"},
    )
    sp_token = login_sp.json()["access_token"]

    # Owner A creates a project
    proj_resp = await client.post(
        "/api/v1/projects",
        json={
            "name": "Org A Exclusive",
            "property_type": "apartment",
            "location": "Mumbai",
        },
        headers={"Authorization": f"Bearer {owner_a}"},
    )
    assert proj_resp.status_code == 201
    proj_id = proj_resp.json()["id"]

    # Salesperson A can read
    sp_list = await client.get(
        "/api/v1/projects", headers={"Authorization": f"Bearer {sp_token}"}
    )
    assert sp_list.status_code == 200
    assert sp_list.json()["total"] == 1

    sp_get = await client.get(
        f"/api/v1/projects/{proj_id}",
        headers={"Authorization": f"Bearer {sp_token}"},
    )
    assert sp_get.status_code == 200

    # Salesperson A cannot create, update, or delete
    assert (
        await client.post(
            "/api/v1/projects",
            json={"name": "Unauthorized", "location": "Delhi"},
            headers={"Authorization": f"Bearer {sp_token}"},
        )
    ).status_code == 403
    assert (
        await client.patch(
            f"/api/v1/projects/{proj_id}",
            json={"name": "Hacked"},
            headers={"Authorization": f"Bearer {sp_token}"},
        )
    ).status_code == 403
    assert (
        await client.delete(
            f"/api/v1/projects/{proj_id}",
            headers={"Authorization": f"Bearer {sp_token}"},
        )
    ).status_code == 403

    # Cross-org isolation: Owner B gets 404 and empty list
    b_list = await client.get(
        "/api/v1/projects", headers={"Authorization": f"Bearer {owner_b}"}
    )
    assert b_list.status_code == 200
    assert b_list.json()["total"] == 0

    assert (
        await client.get(
            f"/api/v1/projects/{proj_id}",
            headers={"Authorization": f"Bearer {owner_b}"},
        )
    ).status_code == 404
    assert (
        await client.patch(
            f"/api/v1/projects/{proj_id}",
            json={"name": "Cross Tenant Edit"},
            headers={"Authorization": f"Bearer {owner_b}"},
        )
    ).status_code == 404
    assert (
        await client.delete(
            f"/api/v1/projects/{proj_id}",
            headers={"Authorization": f"Bearer {owner_b}"},
        )
    ).status_code == 404

import asyncio

import pytest
from httpx import AsyncClient


async def _register(client: AsyncClient, email: str, org_name: str) -> str:
    resp = await client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "password": "Password123!",
            "full_name": "Org Owner",
            "organisation_name": org_name,
        },
    )
    assert resp.status_code == 201
    return resp.json()["access_token"]


@pytest.mark.asyncio
async def test_lead_create_get_update_and_soft_delete(client: AsyncClient):
    """Owner can create, read, update, and soft-delete a lead with all CRM fields."""
    token = await _register(client, "leadowner@realty.com", "Lead Realty")
    headers = {"Authorization": f"Bearer {token}"}

    # Create project to associate with the lead
    proj = await client.post(
        "/api/v1/projects",
        json={"name": "Lakeview Heights", "location": "Bengaluru"},
        headers=headers,
    )
    project_id = proj.json()["id"]

    # Create lead
    create_resp = await client.post(
        "/api/v1/leads",
        json={
            "full_name": "Rahul Verma",
            "phone": "9876543210",
            "email": "rahul@example.com",
            "project_id": project_id,
            "source": "99acres",
            "budget_min": "6000000",
            "budget_max": "8000000",
            "preferred_location": "Whitefield",
            "property_type": "Apartment",
            "preferred_configuration": "3BHK",
            "purchase_timeline": "3 months",
            "status": "New",
            "notes": "Looking for east-facing unit",
        },
        headers=headers,
    )
    assert create_resp.status_code == 201
    lead = create_resp.json()
    assert lead["phone"] == "+919876543210"
    assert lead["status"] == "new"
    assert lead["property_type"] == "apartment"
    assert lead["project_id"] == project_id
    lead_id = lead["id"]

    # Get lead
    get_resp = await client.get(f"/api/v1/leads/{lead_id}", headers=headers)
    assert get_resp.status_code == 200
    assert get_resp.json()["full_name"] == "Rahul Verma"

    # Update lead
    patch_resp = await client.patch(
        f"/api/v1/leads/{lead_id}",
        json={
            "status": "Site Visit Scheduled",
            "preferred_configuration": "3BHK + Study",
        },
        headers=headers,
    )
    assert patch_resp.status_code == 200
    assert patch_resp.json()["status"] == "site_visit_scheduled"
    assert patch_resp.json()["preferred_configuration"] == "3BHK + Study"

    # Soft delete lead
    del_resp = await client.delete(f"/api/v1/leads/{lead_id}", headers=headers)
    assert del_resp.status_code == 200

    # Deleted lead returns 404
    assert (
        await client.get(f"/api/v1/leads/{lead_id}", headers=headers)
    ).status_code == 404


@pytest.mark.asyncio
async def test_duplicate_lead_phone_prevention_and_cross_org_isolation(
    client: AsyncClient,
):
    """
    Normalized duplicate phone within same org returns 409 without overwriting.
    Same phone in a different org is allowed. Soft-deleted phone can be recreated.
    """
    token_a = await _register(client, "dupa@orga.com", "Org A")
    token_b = await _register(client, "dupb@orgb.com", "Org B")
    headers_a = {"Authorization": f"Bearer {token_a}"}
    headers_b = {"Authorization": f"Bearer {token_b}"}

    # Create lead in Org A with local 10-digit format
    r1 = await client.post(
        "/api/v1/leads",
        json={"full_name": "Original Buyer", "phone": "9876543210"},
        headers=headers_a,
    )
    assert r1.status_code == 201
    lead_id = r1.json()["id"]

    # Duplicate attempts in Org A with different formatting
    for variant in ["+91 98765-43210", "09876543210", "919876543210"]:
        dup_resp = await client.post(
            "/api/v1/leads",
            json={"full_name": "Attempt Overwrite", "phone": variant},
            headers=headers_a,
        )
        assert dup_resp.status_code == 409
        assert dup_resp.json()["code"] == "conflict"

    # Verify original lead was NOT overwritten
    orig = await client.get(f"/api/v1/leads/{lead_id}", headers=headers_a)
    assert orig.json()["full_name"] == "Original Buyer"

    # Same phone in Org B succeeds
    r_b = await client.post(
        "/api/v1/leads",
        json={"full_name": "Org B Buyer", "phone": "9876543210"},
        headers=headers_b,
    )
    assert r_b.status_code == 201

    # Soft-delete in Org A allows recreating the phone cleanly
    await client.delete(f"/api/v1/leads/{lead_id}", headers=headers_a)
    r_recreate = await client.post(
        "/api/v1/leads",
        json={"full_name": "Re-enquired Buyer", "phone": "9876543210"},
        headers=headers_a,
    )
    assert r_recreate.status_code == 201


@pytest.mark.asyncio
async def test_lead_search_filters_sorting_and_pagination(client: AsyncClient):
    """Test search (name & phone), filters (project, status, source, assignee), sort, pagination."""
    token = await _register(client, "search@realty.com", "Search Realty")
    headers = {"Authorization": f"Bearer {token}"}

    # Create project & salesperson
    proj_a = (
        await client.post(
            "/api/v1/projects",
            json={"name": "Alpha", "location": "Jaipur"},
            headers=headers,
        )
    ).json()["id"]
    proj_b = (
        await client.post(
            "/api/v1/projects",
            json={"name": "Beta", "location": "Jaipur"},
            headers=headers,
        )
    ).json()["id"]

    sp = await client.post(
        "/api/v1/organisations/members",
        json={
            "email": "sp@realty.com",
            "role": "salesperson",
            "full_name": "SP One",
            "password": "Password123!",
        },
        headers=headers,
    )
    sp_id = sp.json()["user"]["id"]

    leads_data = [
        {
            "full_name": "Amit Kumar",
            "phone": "9111111111",
            "project_id": proj_a,
            "status": "new",
            "source": "MagicBricks",
            "assigned_user_id": sp_id,
        },
        {
            "full_name": "Priya Singh",
            "phone": "9222222222",
            "project_id": proj_a,
            "status": "qualified",
            "source": "Website",
        },
        {
            "full_name": "Vikram Mehta",
            "phone": "9333333333",
            "project_id": proj_b,
            "status": "qualified",
            "source": "MagicBricks",
            "assigned_user_id": sp_id,
        },
    ]

    for item in leads_data:
        r = await client.post("/api/v1/leads", json=item, headers=headers)
        assert r.status_code == 201
        await asyncio.sleep(0.01)  # ensure distinct timestamps for sort test

    # Search by name
    r_name = await client.get("/api/v1/leads?search=Priya", headers=headers)
    assert r_name.status_code == 200
    assert r_name.json()["total"] == 1
    assert r_name.json()["items"][0]["full_name"] == "Priya Singh"

    # Search by partial phone
    r_phone = await client.get("/api/v1/leads?search=92222", headers=headers)
    assert r_phone.status_code == 200
    assert r_phone.json()["total"] == 1

    # Filter by project, status, source, assigned_user_id
    r_proj = await client.get(f"/api/v1/leads?project_id={proj_a}", headers=headers)
    assert r_proj.json()["total"] == 2

    r_status = await client.get("/api/v1/leads?status=qualified", headers=headers)
    assert r_status.json()["total"] == 2

    r_source = await client.get("/api/v1/leads?source=magicbricks", headers=headers)
    assert r_source.json()["total"] == 2

    r_assign = await client.get(
        f"/api/v1/leads?assigned_user_id={sp_id}", headers=headers
    )
    assert r_assign.json()["total"] == 2

    # Sorting asc vs desc
    r_asc = await client.get("/api/v1/leads?sort_order=asc", headers=headers)
    assert [x["full_name"] for x in r_asc.json()["items"]] == [
        "Amit Kumar",
        "Priya Singh",
        "Vikram Mehta",
    ]
    r_desc = await client.get("/api/v1/leads?sort_order=desc", headers=headers)
    assert [x["full_name"] for x in r_desc.json()["items"]] == [
        "Vikram Mehta",
        "Priya Singh",
        "Amit Kumar",
    ]

    # Pagination: page_size=2
    p1 = await client.get(
        "/api/v1/leads?sort_order=asc&page=1&page_size=2", headers=headers
    )
    assert p1.status_code == 200
    assert p1.json()["total"] == 3
    assert p1.json()["total_pages"] == 2
    assert len(p1.json()["items"]) == 2

    p2 = await client.get(
        "/api/v1/leads?sort_order=asc&page=2&page_size=2", headers=headers
    )
    assert p2.status_code == 200
    assert len(p2.json()["items"]) == 1
    assert p2.json()["items"][0]["full_name"] == "Vikram Mehta"

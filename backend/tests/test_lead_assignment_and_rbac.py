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


async def _create_salesperson(
    client: AsyncClient, owner_token: str, email: str, full_name: str
) -> tuple[str, str]:
    add_resp = await client.post(
        "/api/v1/organisations/members",
        json={
            "email": email,
            "role": "salesperson",
            "full_name": full_name,
            "password": "Password123!",
        },
        headers={"Authorization": f"Bearer {owner_token}"},
    )
    assert add_resp.status_code == 201
    user_id = add_resp.json()["user"]["id"]

    login_resp = await client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "Password123!"},
    )
    assert login_resp.status_code == 200
    return user_id, login_resp.json()["access_token"]


@pytest.mark.asyncio
async def test_lead_assignment_reassignment_and_salesperson_rbac(
    client: AsyncClient,
):
    """
    Owner assigns & reassigns leads. Salespeople can view/update only their
    assigned leads and are blocked from unassigned/other leads, reassignment, and delete.
    """
    owner_token = await _register(client, "owner@rbac.com", "RBAC Realty")
    owner_headers = {"Authorization": f"Bearer {owner_token}"}

    sp1_id, sp1_token = await _create_salesperson(
        client, owner_token, "sp1@rbac.com", "Salesperson One"
    )
    sp2_id, sp2_token = await _create_salesperson(
        client, owner_token, "sp2@rbac.com", "Salesperson Two"
    )
    sp1_headers = {"Authorization": f"Bearer {sp1_token}"}
    sp2_headers = {"Authorization": f"Bearer {sp2_token}"}

    # Owner creates two leads (Lead 1 & Lead 2)
    l1 = (
        await client.post(
            "/api/v1/leads",
            json={"full_name": "Lead One", "phone": "9000000001"},
            headers=owner_headers,
        )
    ).json()["id"]
    l2 = (
        await client.post(
            "/api/v1/leads",
            json={"full_name": "Lead Two", "phone": "9000000002"},
            headers=owner_headers,
        )
    ).json()["id"]

    # Assign Lead 1 to SP1
    assign_resp = await client.post(
        f"/api/v1/leads/{l1}/assign",
        json={"assigned_user_id": sp1_id},
        headers=owner_headers,
    )
    assert assign_resp.status_code == 200
    assert assign_resp.json()["assigned_user_id"] == sp1_id

    # SP1 sees ONLY Lead 1 in both /leads and /leads/assigned-to-me
    sp1_leads = await client.get("/api/v1/leads", headers=sp1_headers)
    assert sp1_leads.status_code == 200
    assert sp1_leads.json()["total"] == 1
    assert sp1_leads.json()["items"][0]["id"] == l1

    sp1_mine = await client.get("/api/v1/leads/assigned-to-me", headers=sp1_headers)
    assert sp1_mine.status_code == 200
    assert sp1_mine.json()["total"] == 1
    assert sp1_mine.json()["items"][0]["id"] == l1

    # SP2 sees 0 leads
    sp2_leads = await client.get("/api/v1/leads", headers=sp2_headers)
    assert sp2_leads.json()["total"] == 0

    # SP1 can update permitted fields & status on Lead 1
    sp1_patch = await client.patch(
        f"/api/v1/leads/{l1}",
        json={"status": "interested", "preferred_configuration": "2BHK"},
        headers=sp1_headers,
    )
    assert sp1_patch.status_code == 200
    assert sp1_patch.json()["status"] == "interested"

    # SP1 cannot view or update unassigned Lead 2 (403)
    assert (
        await client.get(f"/api/v1/leads/{l2}", headers=sp1_headers)
    ).status_code == 403
    assert (
        await client.patch(
            f"/api/v1/leads/{l2}",
            json={"status": "contacted"},
            headers=sp1_headers,
        )
    ).status_code == 403

    # SP1 cannot assign/reassign or delete Lead 1 (403)
    assert (
        await client.post(
            f"/api/v1/leads/{l1}/assign",
            json={"assigned_user_id": sp2_id},
            headers=sp1_headers,
        )
    ).status_code == 403
    assert (
        await client.patch(
            f"/api/v1/leads/{l1}",
            json={"assigned_user_id": sp2_id},
            headers=sp1_headers,
        )
    ).status_code == 403
    assert (
        await client.delete(f"/api/v1/leads/{l1}", headers=sp1_headers)
    ).status_code == 403

    # SP1 cannot filter /leads by another salesperson's ID
    assert (
        await client.get(
            f"/api/v1/leads?assigned_user_id={sp2_id}", headers=sp1_headers
        )
    ).status_code == 403

    # Owner reassigns Lead 1 to SP2
    reassign_resp = await client.post(
        f"/api/v1/leads/{l1}/assign",
        json={"assigned_user_id": sp2_id},
        headers=owner_headers,
    )
    assert reassign_resp.status_code == 200
    assert reassign_resp.json()["assigned_user_id"] == sp2_id

    # Now SP2 sees Lead 1, SP1 sees 0 and gets 403 on Lead 1
    assert (
        await client.get("/api/v1/leads/assigned-to-me", headers=sp2_headers)
    ).json()["total"] == 1
    assert (
        await client.get(f"/api/v1/leads/{l1}", headers=sp1_headers)
    ).status_code == 403


@pytest.mark.asyncio
async def test_cross_tenant_header_and_resource_references_rejected(
    client: AsyncClient,
):
    """
    Reject forged X-Organisation-Id header and cross-org project/assignee references.
    """
    owner_a = await _register(client, "ta@orga.com", "Tenant A")
    owner_b = await _register(client, "tb@orgb.com", "Tenant B")
    headers_a = {"Authorization": f"Bearer {owner_a}"}
    headers_b = {"Authorization": f"Bearer {owner_b}"}

    # Get Org B's ID and User B's ID
    org_b_id = (
        await client.get("/api/v1/organisations/current", headers=headers_b)
    ).json()["id"]
    user_b_id = (
        await client.get("/api/v1/auth/me", headers=headers_b)
    ).json()["user"]["id"]

    # Org B creates a project
    proj_b_id = (
        await client.post(
            "/api/v1/projects",
            json={"name": "Org B Project", "location": "Delhi"},
            headers=headers_b,
        )
    ).json()["id"]

    # User A tries to spoof X-Organisation-Id to Org B -> 403
    spoof_resp = await client.get(
        "/api/v1/leads",
        headers={
            "Authorization": f"Bearer {owner_a}",
            "X-Organisation-Id": org_b_id,
        },
    )
    assert spoof_resp.status_code == 403

    # User A tries to create a lead linked to Org B's project -> 404
    bad_proj_lead = await client.post(
        "/api/v1/leads",
        json={
            "full_name": "Bad Project Ref",
            "phone": "9888888881",
            "project_id": proj_b_id,
        },
        headers=headers_a,
    )
    assert bad_proj_lead.status_code == 404

    # User A creates valid lead, then tries to assign it to User B -> 404
    lead_a_id = (
        await client.post(
            "/api/v1/leads",
            json={"full_name": "Org A Lead", "phone": "9888888882"},
            headers=headers_a,
        )
    ).json()["id"]

    bad_assign = await client.post(
        f"/api/v1/leads/{lead_a_id}/assign",
        json={"assigned_user_id": user_b_id},
        headers=headers_a,
    )
    assert bad_assign.status_code == 404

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
async def test_lead_activity_timeline_and_notes(client: AsyncClient):
    """
    Verify automatic activity creation (created, assigned, reassigned, status changed,
    note added) as well as manual activity recording and notes history retrieval.
    """
    owner_token = await _register(client, "act@realty.com", "Activity Realty")
    headers = {"Authorization": f"Bearer {owner_token}"}

    # Add two salespeople
    sp1 = (
        await client.post(
            "/api/v1/organisations/members",
            json={
                "email": "sp1@act.com",
                "role": "salesperson",
                "full_name": "SP1",
                "password": "Password123!",
            },
            headers=headers,
        )
    ).json()["user"]["id"]
    sp2 = (
        await client.post(
            "/api/v1/organisations/members",
            json={
                "email": "sp2@act.com",
                "role": "salesperson",
                "full_name": "SP2",
                "password": "Password123!",
            },
            headers=headers,
        )
    ).json()["user"]["id"]

    # 1. Create lead
    lead_id = (
        await client.post(
            "/api/v1/leads",
            json={"full_name": "Suresh Raina", "phone": "9777777771"},
            headers=headers,
        )
    ).json()["id"]

    # 2. Assign then reassign
    await client.post(
        f"/api/v1/leads/{lead_id}/assign",
        json={"assigned_user_id": sp1},
        headers=headers,
    )
    await client.post(
        f"/api/v1/leads/{lead_id}/assign",
        json={"assigned_user_id": sp2},
        headers=headers,
    )

    # 3. Change status
    await client.patch(
        f"/api/v1/leads/{lead_id}",
        json={"status": "qualified"},
        headers=headers,
    )

    # 4. Add note
    note_resp = await client.post(
        f"/api/v1/leads/{lead_id}/notes",
        json={"content": "Buyer prefers corner plot near main park."},
        headers=headers,
    )
    assert note_resp.status_code == 201
    assert note_resp.json()["content"] == "Buyer prefers corner plot near main park."

    # 5. Record manual call activity
    act_resp = await client.post(
        f"/api/v1/leads/{lead_id}/activities",
        json={
            "activity_type": "call_activity",
            "description": "Discussed 3BHK pricing and payment plan.",
        },
        headers=headers,
    )
    assert act_resp.status_code == 201
    assert act_resp.json()["activity_type"] == "call_activity"

    # Verify notes history
    notes_list = await client.get(f"/api/v1/leads/{lead_id}/notes", headers=headers)
    assert notes_list.status_code == 200
    assert len(notes_list.json()) == 1
    assert (
        notes_list.json()[0]["content"]
        == "Buyer prefers corner plot near main park."
    )

    # Verify full activity timeline
    acts_list = await client.get(
        f"/api/v1/leads/{lead_id}/activities", headers=headers
    )
    assert acts_list.status_code == 200
    types = [a["activity_type"] for a in acts_list.json()]
    assert "lead_created" in types
    assert "lead_assigned" in types
    assert "lead_reassigned" in types
    assert "status_changed" in types
    assert "note_added" in types
    assert "call_activity" in types


@pytest.mark.asyncio
async def test_cross_organisation_isolation_for_leads_notes_activities(
    client: AsyncClient,
):
    """Org B users cannot view, edit, assign, note, or add activities to Org A's leads."""
    token_a = await _register(client, "isoa@orga.com", "Iso Org A")
    token_b = await _register(client, "isob@orgb.com", "Iso Org B")
    headers_a = {"Authorization": f"Bearer {token_a}"}
    headers_b = {"Authorization": f"Bearer {token_b}"}

    lead_a_id = (
        await client.post(
            "/api/v1/leads",
            json={"full_name": "Confidential Buyer", "phone": "9666666661"},
            headers=headers_a,
        )
    ).json()["id"]

    user_b_id = (
        await client.get("/api/v1/auth/me", headers=headers_b)
    ).json()["user"]["id"]

    # Org B lead list is empty
    assert (
        await client.get("/api/v1/leads", headers=headers_b)
    ).json()["total"] == 0

    # All direct access attempts by Org B return 404
    assert (
        await client.get(f"/api/v1/leads/{lead_a_id}", headers=headers_b)
    ).status_code == 404
    assert (
        await client.patch(
            f"/api/v1/leads/{lead_a_id}",
            json={"status": "lost"},
            headers=headers_b,
        )
    ).status_code == 404
    assert (
        await client.delete(f"/api/v1/leads/{lead_a_id}", headers=headers_b)
    ).status_code == 404
    assert (
        await client.post(
            f"/api/v1/leads/{lead_a_id}/assign",
            json={"assigned_user_id": user_b_id},
            headers=headers_b,
        )
    ).status_code == 404
    assert (
        await client.get(
            f"/api/v1/leads/{lead_a_id}/activities", headers=headers_b
        )
    ).status_code == 404
    assert (
        await client.post(
            f"/api/v1/leads/{lead_a_id}/activities",
            json={"description": "Cross-org probe"},
            headers=headers_b,
        )
    ).status_code == 404
    assert (
        await client.get(f"/api/v1/leads/{lead_a_id}/notes", headers=headers_b)
    ).status_code == 404
    assert (
        await client.post(
            f"/api/v1/leads/{lead_a_id}/notes",
            json={"content": "Cross-org note probe"},
            headers=headers_b,
        )
    ).status_code == 404

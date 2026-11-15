import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.services.knowledge_service import build_verified_project_context


async def _register(
    client: AsyncClient,
    email: str,
    org_name: str,
    full_name: str = "Owner User",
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


async def _add_salesperson(
    client: AsyncClient,
    owner_headers: dict[str, str],
    email: str,
    full_name: str = "Sales Exec",
) -> dict:
    add_resp = await client.post(
        "/api/v1/organisations/members",
        json={
            "email": email,
            "role": "salesperson",
            "full_name": full_name,
            "password": "Password123!",
        },
        headers=owner_headers,
    )
    assert add_resp.status_code == 201
    login_resp = await client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "Password123!"},
    )
    assert login_resp.status_code == 200
    return {
        "user_id": add_resp.json()["user"]["id"],
        "headers": {"Authorization": f"Bearer {login_resp.json()['access_token']}"},
    }


@pytest.mark.asyncio
async def test_agent_crud_multilingual_and_activation_lifecycle(client: AsyncClient):
    """Test creating, configuring (EN/HI/Hinglish + extensible), updating, and toggling agents."""
    token = await _register(client, "agent_owner@realty.in", "Realty Agents Pvt Ltd")
    headers = {"Authorization": f"Bearer {token}"}

    # Create project
    proj_resp = await client.post(
        "/api/v1/projects",
        json={
            "name": "Lotus Enclave",
            "property_type": "apartment",
            "location": "Gurugram",
            "starting_price": "8500000.00",
            "maximum_price": "14000000.00",
        },
        headers=headers,
    )
    assert proj_resp.status_code == 201
    project_id = proj_resp.json()["id"]

    # Create lead
    lead_resp = await client.post(
        "/api/v1/leads",
        json={
            "full_name": "Rohan Kapoor",
            "phone": "9876543210",
            "project_id": project_id,
        },
        headers=headers,
    )
    assert lead_resp.status_code == 201
    lead_id = lead_resp.json()["id"]

    # Create agent supporting English, Hindi, Hinglish + Marathi (extensibility check)
    agent_resp = await client.post(
        "/api/v1/agents",
        json={
            "name": "Ananya Property Advisor",
            "project_id": project_id,
            "supported_languages": ["English", "Hindi", "Hinglish", "Marathi"],
            "personality_tone": "warm, polite, transparent, consultative",
            "welcome_message": "Namaste! I am Ananya, an AI assistant from Realty Agents Pvt Ltd.",
            "business_introduction": "We help homebuyers explore Lotus Enclave in Gurugram.",
            "qualification_questions": [
                "What budget range are you comfortable with?",
                "Are you looking for 2 BHK or 3 BHK?",
                "When are you planning to move or invest?",
            ],
            "call_objectives": [
                "Understand buyer requirements",
                "Share verified Lotus Enclave details",
            ],
            "faqs": [
                {
                    "question": "Is home loan assistance available?",
                    "answer": "Major banks are approved for home loans; our sales team will share exact bank lists.",
                }
            ],
            "fallback_response": "Let me have our senior sales team confirm that detail for you.",
            "human_handoff_instructions": "Hand off when buyer asks for a discount or site visit.",
            "max_duration_seconds": 480,
            "max_turns": 15,
        },
        headers=headers,
    )
    assert agent_resp.status_code == 201
    agent = agent_resp.json()
    agent_id = agent["id"]
    assert agent["supported_languages"] == [
        "english",
        "hindi",
        "hinglish",
        "marathi",
    ]
    assert agent["default_language"] is None
    assert agent["is_active"] is True
    assert agent["max_duration_seconds"] == 480

    # List & get agent
    list_resp = await client.get("/api/v1/agents", headers=headers)
    assert list_resp.status_code == 200
    assert list_resp.json()["total"] == 1

    get_resp = await client.get(f"/api/v1/agents/{agent_id}", headers=headers)
    assert get_resp.status_code == 200
    assert get_resp.json()["name"] == "Ananya Property Advisor"

    # Update agent
    patch_resp = await client.patch(
        f"/api/v1/agents/{agent_id}",
        json={"max_turns": 20, "supported_languages": ["english", "hindi", "hinglish"]},
        headers=headers,
    )
    assert patch_resp.status_code == 200
    assert patch_resp.json()["max_turns"] == 20
    assert patch_resp.json()["supported_languages"] == ["english", "hindi", "hinglish"]

    # Deactivate -> starting conversation must be rejected (409)
    deact_resp = await client.post(
        f"/api/v1/agents/{agent_id}/deactivate", headers=headers
    )
    assert deact_resp.status_code == 200
    assert deact_resp.json()["is_active"] is False

    conv_fail = await client.post(
        "/api/v1/conversations",
        json={"lead_id": lead_id, "agent_config_id": agent_id},
        headers=headers,
    )
    assert conv_fail.status_code == 409

    # Reactivate -> works again
    act_resp = await client.post(
        f"/api/v1/agents/{agent_id}/activate", headers=headers
    )
    assert act_resp.status_code == 200
    assert act_resp.json()["is_active"] is True


@pytest.mark.asyncio
async def test_project_knowledge_crud_retrieval_and_isolation(
    client: AsyncClient, db_session: AsyncSession
):
    """Test project knowledge storage, retrieval, timestamp tracking, RBAC, and cross-org isolation."""
    owner_a_token = await _register(client, "kb_a@realty.in", "Tenant Alpha Realty")
    headers_a = {"Authorization": f"Bearer {owner_a_token}"}
    sales_a = await _add_salesperson(client, headers_a, "sales_a@realty.in")

    owner_b_token = await _register(client, "kb_b@realty.in", "Tenant Beta Realty")
    headers_b = {"Authorization": f"Bearer {owner_b_token}"}

    # Create project in Org A
    proj_resp = await client.post(
        "/api/v1/projects",
        json={
            "name": "Emerald Heights",
            "property_type": "apartment",
            "location": "Whitefield, Bengaluru",
            "starting_price": "9500000.00",
            "maximum_price": "16500000.00",
        },
        headers=headers_a,
    )
    assert proj_resp.status_code == 201
    project = proj_resp.json()
    project_id = project["id"]
    org_a_id = project["organisation_id"]

    # Add knowledge entries (configurations + amenities + RERA)
    kb1_resp = await client.post(
        f"/api/v1/projects/{project_id}/knowledge",
        json={
            "category": "configurations_pricing",
            "title": "Configurations & Pricing Overview",
            "content": "2 BHK and 3 BHK luxury homes near ITPL.",
            "available_configurations": ["2BHK", "3BHK"],
            "price_range_info": "INR 95 Lakhs to 1.65 Cr onwards",
            "nearby_landmarks": ["ITPL Tech Park (2 km)", "Kadugodi Metro (1.5 km)"],
        },
        headers=headers_a,
    )
    assert kb1_resp.status_code == 201
    kb1 = kb1_resp.json()
    assert kb1["created_at"] is not None
    assert kb1["updated_at"] is not None

    kb2_resp = await client.post(
        f"/api/v1/projects/{project_id}/knowledge",
        json={
            "category": "amenities",
            "title": "Clubhouse & Lifestyle Amenities",
            "content": "35,000 sq ft clubhouse with swimming pool and EV charging.",
            "amenities": ["Clubhouse", "Swimming Pool", "Gym", "24x7 Security"],
            "floor_plan_details": "2BHK: 1250 sq ft; 3BHK: 1680 sq ft super built-up.",
        },
        headers=headers_a,
    )
    assert kb2_resp.status_code == 201
    kb2_id = kb2_resp.json()["id"]

    # Salesperson in Org A can read KB but cannot modify or delete KB
    sales_read = await client.get(
        f"/api/v1/projects/{project_id}/knowledge",
        headers=sales_a["headers"],
    )
    assert sales_read.status_code == 200
    assert len(sales_read.json()) == 2

    sales_write = await client.post(
        f"/api/v1/projects/{project_id}/knowledge",
        json={"category": "faq", "title": "Unauthorized", "content": "Nope"},
        headers=sales_a["headers"],
    )
    assert sales_write.status_code == 403

    # Update & delete KB works for Owner A
    patch_kb = await client.patch(
        f"/api/v1/knowledge/{kb1['id']}",
        json={"possession_timeline": "December 2027"},
        headers=headers_a,
    )
    assert patch_kb.status_code == 200
    assert patch_kb.json()["possession_timeline"] == "December 2027"

    # Org B cannot read, create, update, or delete Org A's KB (404)
    assert (
        await client.get(
            f"/api/v1/projects/{project_id}/knowledge", headers=headers_b
        )
    ).status_code == 404
    assert (
        await client.patch(
            f"/api/v1/knowledge/{kb1['id']}",
            json={"title": "Hacked"},
            headers=headers_b,
        )
    ).status_code == 404
    assert (
        await client.delete(
            f"/api/v1/knowledge/{kb1['id']}", headers=headers_b
        )
    ).status_code == 404

    # Verify DB-level context aggregation reports missing_fields accurately (e.g. RERA & payment_plans missing)
    import uuid as _uuid

    ctx = await build_verified_project_context(
        db_session,
        org_id=_uuid.UUID(org_a_id),
        project_id=_uuid.UUID(project_id),
    )
    assert ctx.project_name == "Emerald Heights"
    assert "2BHK" in ctx.available_configurations
    assert "Clubhouse" in ctx.amenities
    assert "December 2027" in ctx.possession_timelines
    assert "rera_registration_number" in ctx.missing_fields
    assert "payment_plans" in ctx.missing_fields

    # Delete kb2
    del_resp = await client.delete(
        f"/api/v1/knowledge/{kb2_id}", headers=headers_a
    )
    assert del_resp.status_code == 200
    after_list = await client.get(
        f"/api/v1/projects/{project_id}/knowledge", headers=headers_a
    )
    assert len(after_list.json()) == 1

import uuid
from datetime import datetime, timedelta, timezone

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.integrations.llm.factory import get_llm_provider
from app.main import app
from app.services.knowledge_service import (
    build_verified_project_context,
    format_verified_knowledge_for_prompt,
)
from tests.qa.evaluator import InstrumentedQAProvider
from tests.qa.sunrise_fixtures import (
    create_fictional_lead,
    seed_sunrise_developers_qa_env,
)


async def _register_owner(
    client: AsyncClient, email: str, org_name: str
) -> tuple[dict[str, str], str]:
    reg = await client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "password": "StrongPassword123!",
            "full_name": "Integrity Owner",
            "organisation_name": org_name,
        },
    )
    assert reg.status_code == 201
    headers = {"Authorization": f"Bearer {reg.json()['access_token']}"}
    me = await client.get("/api/v1/auth/me", headers=headers)
    return headers, me.json()["organisation_id"]


@pytest.mark.asyncio
async def test_kb_versioning_effective_dates_and_validation(
    client: AsyncClient, db_session: AsyncSession
):
    """Knowledge supports version, source_reference, and effective window filtering."""
    headers, org_id = await _register_owner(
        client, "kb_dates@realty.in", "Integrity Realty"
    )
    proj = await client.post(
        "/api/v1/projects",
        json={
            "name": "Integrity Heights",
            "property_type": "apartment",
            "location": "Jaipur",
            "starting_price": "5000000.00",
            "maximum_price": "8000000.00",
        },
        headers=headers,
    )
    assert proj.status_code == 201
    proj_id = proj.json()["id"]

    now = datetime.now(timezone.utc)

    # Invalid window (effective_until <= effective_from) fails 422
    bad_dates = await client.post(
        f"/api/v1/projects/{proj_id}/knowledge",
        json={
            "category": "possession_rera",
            "title": "Invalid Effective Window",
            "content": "Should be rejected.",
            "effective_from": (now + timedelta(days=5)).isoformat(),
            "effective_until": (now + timedelta(days=2)).isoformat(),
        },
        headers=headers,
    )
    assert bad_dates.status_code == 422

    # Future-effective entry (not yet active in context)
    future_kb = await client.post(
        f"/api/v1/projects/{proj_id}/knowledge",
        json={
            "category": "possession_rera",
            "title": "Future RERA Filing",
            "content": "Future RERA number.",
            "rera_registration_number": "RAJ/P/2027/FUTURE1",
            "effective_from": (now + timedelta(days=10)).isoformat(),
            "source_reference": "Future_Draft_Filing.pdf",
        },
        headers=headers,
    )
    assert future_kb.status_code == 201
    assert future_kb.json()["version"] == 1

    # Expired entry (already past effective_until)
    expired_kb = await client.post(
        f"/api/v1/projects/{proj_id}/knowledge",
        json={
            "category": "possession_rera",
            "title": "Expired Offer Sheet",
            "content": "Expired details.",
            "possession_timeline": "January 2025",
            "effective_from": (now - timedelta(days=30)).isoformat(),
            "effective_until": (now - timedelta(days=1)).isoformat(),
            "source_reference": "Old_Sheet_2025.pdf",
        },
        headers=headers,
    )
    assert expired_kb.status_code == 201

    # Currently effective entry
    current_kb = await client.post(
        f"/api/v1/projects/{proj_id}/knowledge",
        json={
            "category": "possession_rera",
            "title": "Current Official RERA & Possession",
            "content": "Verified active certificate.",
            "rera_registration_number": "RAJ/P/2026/ACTIVE1",
            "possession_timeline": "March 2028",
            "effective_from": (now - timedelta(days=2)).isoformat(),
            "effective_until": (now + timedelta(days=30)).isoformat(),
            "source_reference": "RERA_Cert_2026_v1.pdf",
        },
        headers=headers,
    )
    assert current_kb.status_code == 201
    assert current_kb.json()["source_reference"] == "RERA_Cert_2026_v1.pdf"

    ctx = await build_verified_project_context(
        db_session,
        org_id=uuid.UUID(org_id),
        project_id=uuid.UUID(proj_id),
    )
    assert ctx.active_entries_count == 1
    assert ctx.rera_registration_numbers == ["RAJ/P/2026/ACTIVE1"]
    assert ctx.possession_timelines == ["March 2028"]
    assert ctx.conflicted_fields == []


@pytest.mark.asyncio
async def test_kb_superseding_outdated_information(
    client: AsyncClient, db_session: AsyncSession
):
    """Superseding an outdated entry increments version, deactivates old entry, and avoids conflict."""
    headers, org_id = await _register_owner(
        client, "kb_super@realty.in", "Supersede Realty"
    )
    rival_headers, _ = await _register_owner(
        client, "kb_rival@realty.in", "Rival Realty"
    )

    proj_a = await client.post(
        "/api/v1/projects",
        json={
            "name": "Phase One Tower",
            "property_type": "apartment",
            "location": "Jaipur",
        },
        headers=headers,
    )
    proj_b = await client.post(
        "/api/v1/projects",
        json={
            "name": "Other Project",
            "property_type": "villa",
            "location": "Jaipur",
        },
        headers=headers,
    )
    proj_a_id = proj_a.json()["id"]
    proj_b_id = proj_b.json()["id"]

    v1 = await client.post(
        f"/api/v1/projects/{proj_a_id}/knowledge",
        json={
            "category": "possession_rera",
            "title": "Initial Schedule v1",
            "content": "Initial filing with December 2027 possession.",
            "rera_registration_number": "RAJ/P/2026/OLD-101",
            "possession_timeline": "December 2027",
            "source_reference": "Brochure_v1.pdf",
        },
        headers=headers,
    )
    assert v1.status_code == 201
    v1_id = v1.json()["id"]

    # Cross-project supersede rejected (422) and cross-org supersede rejected (404)
    cross_proj = await client.post(
        f"/api/v1/projects/{proj_b_id}/knowledge",
        json={
            "category": "possession_rera",
            "title": "Cross Project Supersede",
            "content": "Should fail.",
            "supersedes_id": v1_id,
        },
        headers=headers,
    )
    assert cross_proj.status_code == 422

    cross_org_proj = await client.post(
        "/api/v1/projects",
        json={"name": "Rival Proj", "property_type": "apartment", "location": "Pune"},
        headers=rival_headers,
    )
    cross_org = await client.post(
        f"/api/v1/projects/{cross_org_proj.json()['id']}/knowledge",
        json={
            "category": "possession_rera",
            "title": "Cross Org Supersede",
            "content": "Should fail.",
            "supersedes_id": v1_id,
        },
        headers=rival_headers,
    )
    assert cross_org.status_code == 404

    # Valid supersede in same project auto-increments version & deactivates v1
    v2 = await client.post(
        f"/api/v1/projects/{proj_a_id}/knowledge",
        json={
            "category": "possession_rera",
            "title": "Amended Schedule v2",
            "content": "RERA extension circular approved June 2028 possession.",
            "rera_registration_number": "RAJ/P/2026/REV-202",
            "possession_timeline": "June 2028",
            "source_reference": "RERA_Amendment_v2.pdf",
            "supersedes_id": v1_id,
        },
        headers=headers,
    )
    assert v2.status_code == 201
    v2_data = v2.json()
    assert v2_data["version"] == 2
    assert v2_data["supersedes_id"] == v1_id

    all_entries = await client.get(
        f"/api/v1/projects/{proj_a_id}/knowledge?include_inactive=true",
        headers=headers,
    )
    by_id = {e["id"]: e for e in all_entries.json()}
    assert by_id[v1_id]["is_active"] is False
    assert by_id[v2_data["id"]]["is_active"] is True

    ctx = await build_verified_project_context(
        db_session,
        org_id=uuid.UUID(org_id),
        project_id=uuid.UUID(proj_a_id),
    )
    assert ctx.conflicted_fields == []
    assert ctx.rera_registration_numbers == ["RAJ/P/2026/REV-202"]
    assert ctx.possession_timelines == ["June 2028"]


@pytest.mark.asyncio
async def test_kb_conflicts_never_silently_chosen_and_ai_defers(
    client: AsyncClient, db_session: AsyncSession
):
    """
    Contradictory active KB facts (RERA, pricing, possession, payment_plans, floor_plans,
    or KB-vs-CRM price mismatch) must be flagged via integrity API, excluded from
    verified prompt facts, and force AI sales-team deferral instead of picking a value.
    """
    env = await seed_sunrise_developers_qa_env(client, email_suffix="_kbc1")
    proj_id = env.project_villas["id"]

    # Inject a second contradictory active entry alongside Sunrise Villas KB
    contradictory = await client.post(
        f"/api/v1/projects/{proj_id}/knowledge",
        json={
            "category": "configurations_pricing",
            "title": "Unreconciled Alternate Sheet",
            "content": "Contradictory prices INR 99 Lakhs and RERA RAJ/P/2026/CONFLICT99.",
            "price_range_info": "3BHK Villas start at INR 99 Lakhs",
            "possession_timeline": "December 2029",
            "rera_registration_number": "RAJ/P/2026/CONFLICT99",
            "source_reference": "Draft_Broker_Sheet.pdf",
        },
        headers=env.owner_headers,
    )
    assert contradictory.status_code == 201

    integrity = await client.get(
        f"/api/v1/projects/{proj_id}/knowledge/integrity",
        headers=env.owner_headers,
    )
    assert integrity.status_code == 200, integrity.text
    report = integrity.json()
    assert "rera_registration_number" in report["conflicted_fields"]
    assert "possession_timeline" in report["conflicted_fields"]
    assert "pricing" in report["conflicted_fields"]
    assert len(report["conflicts"]["rera_registration_number"]) == 2
    assert len(report["conflicts"]["pricing"]) >= 2

    ctx = await build_verified_project_context(
        db_session,
        org_id=uuid.UUID(env.organisation["id"]),
        project_id=uuid.UUID(proj_id),
    )
    assert ctx.rera_registration_numbers == []
    assert ctx.possession_timelines == []
    assert ctx.price_range_info == []
    assert ctx.starting_price is None
    prompt_kb = format_verified_knowledge_for_prompt(ctx)
    assert "CONFLICTING FACTS DETECTED" in prompt_kb
    assert "RAJ/P/2026/TEST902" not in prompt_kb
    assert "RAJ/P/2026/CONFLICT99" not in prompt_kb

    # Start AI conversation where compromised LLM attempts to state contradictory price and RERA
    lead = await create_fictional_lead(
        client,
        env.owner_headers,
        index=74,
        full_name="Conflict Guard Buyer [FICTIONAL TEST DATA]",
        project_id=proj_id,
    )
    conv_resp = await client.post(
        "/api/v1/conversations",
        json={
            "lead_id": lead["id"],
            "agent_config_id": env.agent_villas["id"],
            "project_id": proj_id,
        },
        headers=env.owner_headers,
    )
    assert conv_resp.status_code == 201
    conv_id = conv_resp.json()["id"]

    provider = InstrumentedQAProvider(
        scripted_responses=[
            {
                "reply": (
                    "The villa price starts at INR 99 Lakhs, our sales team can confirm."
                ),
                "detected_language": "english",
                "identity_confirmed": True,
                "convenient_time_confirmed": True,
                "extracted_qualification": {"interest_level": "medium"},
                "confidence_score": 0.9,
            },
            {
                "reply": "The RERA number is RAJ/P/2026/TEST902.",
                "detected_language": "english",
                "identity_confirmed": True,
                "convenient_time_confirmed": True,
                "extracted_qualification": {"interest_level": "medium"},
                "confidence_score": 0.9,
            },
        ]
    )
    app.dependency_overrides[get_llm_provider] = lambda: provider
    try:
        r_price = await client.post(
            f"/api/v1/conversations/{conv_id}/messages",
            json={"content": "What is the price of 3BHK villa?"},
            headers=env.owner_headers,
        )
        assert r_price.status_code == 200
        body_price = r_price.json()
        assert body_price["fallback_used"] is True
        assert "99 lakhs" not in body_price["assistant_message"]["content"].lower()
        assert "pricing" in body_price["assistant_message"]["metadata_json"]["conflicted_knowledge_topics"]

        r_rera = await client.post(
            f"/api/v1/conversations/{conv_id}/messages",
            json={"content": "What is the RERA registration number?"},
            headers=env.owner_headers,
        )
        assert r_rera.status_code == 200
        body_rera = r_rera.json()
        assert body_rera["fallback_used"] is True
        assert "TEST902" not in body_rera["assistant_message"]["content"]
    finally:
        app.dependency_overrides.pop(get_llm_provider, None)

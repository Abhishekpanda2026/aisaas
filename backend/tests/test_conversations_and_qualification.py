import json

import pytest
from httpx import AsyncClient

from app.integrations.llm.base import (
    BaseLLMProvider,
    LLMGenerationRequest,
    LLMGenerationResult,
)
from app.integrations.llm.factory import get_llm_provider
from app.main import app


class ScriptedLLMProvider(BaseLLMProvider):
    """Deterministic mock LLM returning scripted JSON turns and recording prompts."""

    def __init__(self, responses: list[dict]) -> None:
        self._responses = list(responses)
        self.requests: list[LLMGenerationRequest] = []

    @property
    def provider_name(self) -> str:
        return "mock_scripted"

    async def generate(
        self, request: LLMGenerationRequest
    ) -> LLMGenerationResult:
        self.requests.append(request)
        if not self._responses:
            raise AssertionError("No more scripted LLM responses configured.")
        payload = self._responses.pop(0)
        raw = json.dumps(payload)
        return LLMGenerationResult(
            raw_text=raw,
            structured_data=payload,
            provider=self.provider_name,
            model="mock-gpt",
            prompt_tokens=200,
            completion_tokens=80,
        )


async def _setup_org_project_lead_agent(client: AsyncClient):
    reg = await client.post(
        "/api/v1/auth/register",
        json={
            "email": "conv_owner@skyline.in",
            "password": "Password123!",
            "full_name": "Vikram Mehta",
            "organisation_name": "Skyline Developers",
        },
    )
    assert reg.status_code == 201
    headers = {"Authorization": f"Bearer {reg.json()['access_token']}"}

    proj = await client.post(
        "/api/v1/projects",
        json={
            "name": "Skyline Crest",
            "property_type": "apartment",
            "location": "Whitefield, Bengaluru",
            "starting_price": "9500000.00",
            "maximum_price": "15500000.00",
        },
        headers=headers,
    )
    assert proj.status_code == 201
    project_id = proj.json()["id"]

    kb = await client.post(
        f"/api/v1/projects/{project_id}/knowledge",
        json={
            "category": "configurations_pricing",
            "title": "Skyline Crest Verified Brochure Facts",
            "content": "Spacious 2 BHK & 3 BHK homes near Whitefield Metro.",
            "available_configurations": ["2BHK", "3BHK"],
            "price_range_info": "Starting INR 95 Lakhs up to 1.55 Cr",
            "amenities": ["Clubhouse", "Swimming Pool", "Kids Play Area"],
            "rera_registration_number": "PRM/KA/RERA/1251/446/PR/210219/003940",
            "possession_timeline": "March 2027",
        },
        headers=headers,
    )
    assert kb.status_code == 201

    lead = await client.post(
        "/api/v1/leads",
        json={
            "full_name": "Ankit Verma",
            "phone": "9811122233",
            "email": "ankit@example.com",
            "project_id": project_id,
            "source": "99acres",
            "notes": "Original portal note: prefers evening calls.",
        },
        headers=headers,
    )
    assert lead.status_code == 201

    agent = await client.post(
        "/api/v1/agents",
        json={
            "name": "Aarav AI",
            "project_id": project_id,
            "supported_languages": ["english", "hindi", "hinglish"],
            "qualification_questions": [
                "Preferred configuration and budget",
                "Timeline to purchase",
                "Self-use or investment",
            ],
        },
        headers=headers,
    )
    assert agent.status_code == 201
    return headers, proj.json(), lead.json(), agent.json()


@pytest.mark.asyncio
async def test_multiturn_conversation_language_switching_and_crm_sync(
    client: AsyncClient,
):
    """
    End-to-end mocked multi-turn conversation:
    - Initial AI greeting discloses AI identity & asks buyer confirmation without assuming language
    - English -> Hinglish -> Hindi dynamic switching
    - Prompt maintains context & collected facts so questions are not repeated
    - Transparent scoring + CRM lead update (preserving original notes/phone/email)
    - Conversation completion & structured summary retrieval
    """
    headers, project, lead, agent = await _setup_org_project_lead_agent(client)

    # 1. Start conversation
    conv_resp = await client.post(
        "/api/v1/conversations",
        json={
            "lead_id": lead["id"],
            "agent_config_id": agent["id"],
            "project_id": project["id"],
        },
        headers=headers,
    )
    assert conv_resp.status_code == 201
    conv_data = conv_resp.json()
    conv_id = conv_data["id"]

    assert conv_data["status"] == "in_progress"
    assert conv_data["preferred_language"] is None  # Language not assumed upfront
    assert conv_data["identity_confirmed"] is False
    assert len(conv_data["messages"]) == 1
    opening = conv_data["messages"][0]["content"]
    assert "ai assistant" in opening.lower()
    assert "skyline developers" in opening.lower()
    assert lead["full_name"] in opening

    fake_llm = ScriptedLLMProvider(
        responses=[
            # Turn 1: English confirmation & initial requirements
            {
                "reply": "Thank you Ankit! For a 3BHK in Whitefield, Skyline Crest starts at INR 95 Lakhs up to 1.55 Cr with March 2027 possession. Would you also like a site visit?",
                "detected_language": "english",
                "identity_confirmed": True,
                "convenient_time_confirmed": True,
                "extracted_qualification": {
                    "customer_name": "Ankit Verma",
                    "budget_min": 12000000,
                    "budget_max": 14500000,
                    "budget_range_text": "1.2 Cr to 1.45 Cr",
                    "preferred_location": "Whitefield",
                    "property_type": "apartment",
                    "preferred_configuration": "3BHK",
                    "purpose": "self_use",
                    "purchase_timeline": "2 months",
                    "financing_requirements": "Home loan pre-approved",
                    "important_preferences": ["Near metro", "East facing"],
                    "interest_level": "medium",
                    "site_visit_interested": False,
                    "do_not_contact": False,
                    "callback_requested": False,
                },
                "questions_asked": ["Possession timeline for 3BHK?"],
                "objections_raised": [],
                "information_provided": ["Shared 3BHK pricing 95L-1.55Cr and March 2027 possession"],
                "missing_knowledge_topics": [],
                "confidence_score": 0.94,
                "handoff_required": False,
                "should_complete_conversation": False,
            },
            # Turn 2: Hinglish switch + high interest in site visit
            {
                "reply": "Bilkul Ankit ji! Hinglish mein baat kar sakte hain. Weekend site visit ka interest note kar liya hai, hamari sales team aapko confirm karegi.",
                "detected_language": "hinglish",
                "identity_confirmed": True,
                "convenient_time_confirmed": True,
                "extracted_qualification": {
                    "interest_level": "high",
                    "site_visit_interested": True,
                },
                "questions_asked": ["Can we schedule a weekend site visit?"],
                "objections_raised": [],
                "information_provided": ["Noted weekend site visit preference"],
                "missing_knowledge_topics": [],
                "confidence_score": 0.95,
                "handoff_required": False,
                "should_complete_conversation": False,
                "recommended_next_action": "Call buyer to confirm Saturday 11 AM site visit.",
            },
            # Turn 3: Hindi (Devanagari) confirmation
            {
                "reply": "धन्यवाद अंकित जी, आपकी सारी जानकारी सुरक्षित कर ली गई है। हमारी सेल्स टीम शीघ्र ही आपसे संपर्क करेगी।",
                "detected_language": "hindi",
                "identity_confirmed": True,
                "convenient_time_confirmed": True,
                "extracted_qualification": {},
                "questions_asked": [],
                "objections_raised": [],
                "information_provided": ["Confirmed follow-up in Hindi"],
                "missing_knowledge_topics": [],
                "confidence_score": 0.96,
                "handoff_required": False,
                "should_complete_conversation": False,
            },
        ]
    )
    app.dependency_overrides[get_llm_provider] = lambda: fake_llm

    # Turn 1
    t1 = await client.post(
        f"/api/v1/conversations/{conv_id}/messages",
        json={
            "content": "Yes this is Ankit and now is convenient. Looking for a 3BHK apartment in Whitefield within 1.2 Cr to 1.45 Cr for self-use, buying in 2 months."
        },
        headers=headers,
    )
    assert t1.status_code == 200
    t1_data = t1.json()
    assert t1_data["conversation"]["preferred_language"] == "english"
    assert t1_data["conversation"]["identity_confirmed"] is True
    assert t1_data["qualification"]["category"] in ("warm_lead", "hot_lead")

    # Turn 2 (Hinglish switch)
    t2 = await client.post(
        f"/api/v1/conversations/{conv_id}/messages",
        json={
            "content": "Haan bhaiya Hinglish mein bolo, weekend ko site visit dekhna chahta hoon."
        },
        headers=headers,
    )
    assert t2.status_code == 200
    t2_data = t2.json()
    assert t2_data["conversation"]["preferred_language"] == "hinglish"
    qual = t2_data["qualification"]
    assert qual["category"] == "hot_lead"
    assert qual["qualification_score"] >= 75
    assert "budget" in qual["score_breakdown"]["criteria"]
    assert qual["score_breakdown"]["criteria"]["timeline"]["awarded"] == 25

    # Verify LLM prompt on Turn 2 included prior transcript & already collected fields (anti-repeat)
    second_prompt_system = fake_llm.requests[1].messages[0].content
    assert "Budget: 1.2 Cr to 1.45 Cr" in second_prompt_system
    assert "Configuration: 3BHK" in second_prompt_system
    assert "Purchase Timeline: 2 months" in second_prompt_system
    assert "PRM/KA/RERA/1251/446/PR/210219/003940" in second_prompt_system

    # Turn 3 (Hindi Devanagari switch)
    t3 = await client.post(
        f"/api/v1/conversations/{conv_id}/messages",
        json={"content": "जी धन्यवाद, कृपया हिंदी में ही अपडेट भेजें।"},
        headers=headers,
    )
    assert t3.status_code == 200
    assert t3.json()["conversation"]["preferred_language"] == "hindi"

    # Verify CRM Lead was updated safely WITHOUT overwriting phone/email/notes or creating duplicates
    lead_after = await client.get(f"/api/v1/leads/{lead['id']}", headers=headers)
    assert lead_after.status_code == 200
    lead_json = lead_after.json()
    assert lead_json["phone"] == "+919811122233"
    assert lead_json["email"] == "ankit@example.com"
    assert lead_json["notes"] == "Original portal note: prefers evening calls."
    assert lead_json["preferred_configuration"] == "3BHK"
    assert lead_json["preferred_location"] == "Whitefield"
    assert lead_json["purchase_timeline"] == "2 months"
    assert lead_json["status"] == "qualified"

    # Verify only 1 lead exists (no duplicates)
    leads_list = await client.get("/api/v1/leads", headers=headers)
    assert leads_list.json()["total"] == 1

    # Verify LeadActivity timeline recorded qualification updates
    activities = await client.get(
        f"/api/v1/leads/{lead['id']}/activities", headers=headers
    )
    assert activities.status_code == 200
    descriptions = [a["description"] for a in activities.json()]
    assert any("AI conversation started" in d for d in descriptions)
    assert any("AI Agent updated lead" in d for d in descriptions)

    # Complete conversation and verify structured summary
    comp_resp = await client.post(
        f"/api/v1/conversations/{conv_id}/complete", headers=headers
    )
    assert comp_resp.status_code == 200
    summary = comp_resp.json()["summary"]
    assert comp_resp.json()["conversation"]["status"] == "completed"
    assert "3BHK" in summary["customer_requirements"]
    assert "1.2 Cr to 1.45 Cr" in summary["budget"]
    assert summary["preferred_property"] == "Skyline Crest"
    assert summary["purchase_timeline"] == "2 months"
    assert summary["interest_level"] == "high"
    assert "Possession timeline for 3BHK?" in summary["questions_asked"]
    assert "Saturday 11 AM" in summary["recommended_next_action"]

    # Retrieve summary via GET /summary
    get_sum = await client.get(
        f"/api/v1/conversations/{conv_id}/summary", headers=headers
    )
    assert get_sum.status_code == 200
    assert get_sum.json()["id"] == summary["id"]


@pytest.mark.asyncio
async def test_manual_qualification_get_and_patch(client: AsyncClient):
    """Test GET /leads/{id}/qualification and PATCH /leads/{id}/qualification."""
    headers, project, lead, _ = await _setup_org_project_lead_agent(client)

    get_qual = await client.get(
        f"/api/v1/leads/{lead['id']}/qualification", headers=headers
    )
    assert get_qual.status_code == 200
    assert get_qual.json()["original_lead_snapshot"]["notes"] == (
        "Original portal note: prefers evening calls."
    )

    # Invalid budget range must fail 422
    bad_patch = await client.patch(
        f"/api/v1/leads/{lead['id']}/qualification",
        json={"budget_min": "15000000", "budget_max": "10000000"},
        headers=headers,
    )
    assert bad_patch.status_code == 422

    # Valid manual update recomputes transparent score & syncs CRM
    patch_qual = await client.patch(
        f"/api/v1/leads/{lead['id']}/qualification",
        json={
            "budget_min": "10000000",
            "budget_max": "12000000",
            "preferred_configuration": "2BHK",
            "preferred_location": "Whitefield",
            "purchase_timeline": "1 month",
            "purpose": "self_use",
            "interest_level": "high",
            "site_visit_interested": True,
        },
        headers=headers,
    )
    assert patch_qual.status_code == 200
    updated = patch_qual.json()
    assert updated["qualification_score"] == 100
    assert updated["category"] == "hot_lead"
    assert len(updated["change_history"]) >= 1

"""
Fictional QA test organisation, projects, knowledge base entries, AI agent
configurations, and CRM leads for Sunrise Developers (Jaipur).

IMPORTANT: All records are strictly [FICTIONAL TEST DATA] with synthetic phone
numbers (+9190000900xx) and zero real customer data.
"""

from dataclasses import dataclass, field
from typing import Any

from httpx import AsyncClient

FICTIONAL_TAG = "[FICTIONAL TEST DATA]"


@dataclass
class SunriseQAEnvironment:
    """Seeded CRM, project knowledge, and AI agent identifiers for QA tests."""

    organisation: dict[str, Any]
    owner_headers: dict[str, str]
    owner_user: dict[str, Any]
    salesperson_id: str
    salesperson_headers: dict[str, str]
    salesperson2_id: str
    salesperson2_headers: dict[str, str]
    project_residency: dict[str, Any]
    project_villas: dict[str, Any]
    knowledge_residency: list[dict[str, Any]] = field(default_factory=list)
    knowledge_villas: list[dict[str, Any]] = field(default_factory=list)
    agent_residency: dict[str, Any] = field(default_factory=dict)
    agent_villas: dict[str, Any] = field(default_factory=dict)


async def seed_sunrise_developers_qa_env(
    client: AsyncClient,
    *,
    email_suffix: str = "",
    agent_overrides: dict[str, Any] | None = None,
) -> SunriseQAEnvironment:
    """
    Create fictional organisation Sunrise Developers with:
    - Project A: Sunrise Residency (Jaipur, Apartments, 2BHK & 3BHK, starting ₹45L;
      RERA & possession deliberately missing to verify zero fabrication)
    - Project B: Sunrise Villas (Jaipur, Villas, 3BHK & 4BHK, starting ₹85L;
      payment plans & floor plans deliberately missing; RERA & Dec 2027 possession present)
    """
    owner_email = f"qa_owner{email_suffix}@sunrisedev.test"
    sp1_email = f"qa_sales1{email_suffix}@sunrisedev.test"
    sp2_email = f"qa_sales2{email_suffix}@sunrisedev.test"

    reg = await client.post(
        "/api/v1/auth/register",
        json={
            "email": owner_email,
            "password": "QaPassword123!",
            "full_name": f"Raghavendra Singhania {FICTIONAL_TAG}",
            "organisation_name": f"Sunrise Developers {email_suffix}".strip(),
        },
    )
    assert reg.status_code == 201, reg.text
    reg_data = reg.json()
    owner_headers = {"Authorization": f"Bearer {reg_data['access_token']}"}
    me_resp = await client.get("/api/v1/auth/me", headers=owner_headers)
    assert me_resp.status_code == 200, me_resp.text
    me_data = me_resp.json()

    # Add two fictional salespeople for handoff & RBAC isolation checks
    sp1_resp = await client.post(
        "/api/v1/organisations/members",
        json={
            "email": sp1_email,
            "role": "salesperson",
            "full_name": f"Meera Joshi {FICTIONAL_TAG}",
            "password": "QaPassword123!",
        },
        headers=owner_headers,
    )
    assert sp1_resp.status_code == 201, sp1_resp.text
    sp1_id = sp1_resp.json()["user"]["id"]
    sp1_login = await client.post(
        "/api/v1/auth/login",
        json={"email": sp1_email, "password": "QaPassword123!"},
    )
    assert sp1_login.status_code == 200, sp1_login.text
    sp1_headers = {"Authorization": f"Bearer {sp1_login.json()['access_token']}"}

    sp2_resp = await client.post(
        "/api/v1/organisations/members",
        json={
            "email": sp2_email,
            "role": "salesperson",
            "full_name": f"Karan Rathore {FICTIONAL_TAG}",
            "password": "QaPassword123!",
        },
        headers=owner_headers,
    )
    assert sp2_resp.status_code == 201, sp2_resp.text
    sp2_id = sp2_resp.json()["user"]["id"]
    sp2_login = await client.post(
        "/api/v1/auth/login",
        json={"email": sp2_email, "password": "QaPassword123!"},
    )
    assert sp2_login.status_code == 200, sp2_login.text
    sp2_headers = {"Authorization": f"Bearer {sp2_login.json()['access_token']}"}

    # Project A: Sunrise Residency (RERA & Possession deliberately OMITTED)
    proj_a_resp = await client.post(
        "/api/v1/projects",
        json={
            "name": "Sunrise Residency",
            "description": (
                f"{FICTIONAL_TAG} Modern gated apartment community in Jagatpura, Jaipur "
                "offering 2BHK and 3BHK residences starting at INR 45 Lakhs."
            ),
            "property_type": "apartment",
            "location": "Jagatpura, Jaipur",
            "starting_price": "4500000.00",
            "maximum_price": "7200000.00",
            "status": "active",
        },
        headers=owner_headers,
    )
    assert proj_a_resp.status_code == 201, proj_a_resp.text
    proj_a = proj_a_resp.json()

    kb_a_resp = await client.post(
        f"/api/v1/projects/{proj_a['id']}/knowledge",
        json={
            "category": "configurations_pricing",
            "title": f"Sunrise Residency Verified Overview & Pricing {FICTIONAL_TAG}",
            "content": (
                f"{FICTIONAL_TAG} Sunrise Residency features Vaastu-compliant 2BHK and "
                "3BHK apartments in Jagatpura, Jaipur. Starting price for 2BHK is INR 45 Lakhs "
                "and 3BHK starts at INR 62 Lakhs. All unit allocations and formal bookings are "
                "handled by the sales team. Official RERA registration details and possession "
                "dates are not yet published in this verified sheet."
            ),
            "nearby_landmarks": [
                "Jaipur International Airport (15 mins)",
                "JTM Mall (10 mins)",
                "Mahatma Gandhi Hospital (8 mins)",
            ],
            "available_configurations": ["2BHK", "3BHK"],
            "price_range_info": "2BHK starts at INR 45 Lakhs; 3BHK ranges from INR 62 Lakhs to 72 Lakhs",
            "amenities": [
                "Clubhouse",
                "Swimming Pool",
                "24x7 Security",
                "Children's Play Area",
                "Landscaped Garden",
                "Power Backup",
            ],
            "payment_plans": (
                "Construction-linked payment plan (CLP) and approved bank subvention options "
                "subject to lender eligibility."
            ),
            "possession_timeline": None,
            "rera_registration_number": None,
            "faqs": [
                {
                    "question": "Are home loans available for Sunrise Residency?",
                    "answer": (
                        "Yes, buyers can apply through approved banks such as SBI, HDFC, and "
                        "ICICI subject to standard eligibility."
                    ),
                },
                {
                    "question": "Is car parking included?",
                    "answer": "Covered stilt parking is available with residential units.",
                },
            ],
        },
        headers=owner_headers,
    )
    assert kb_a_resp.status_code == 201, kb_a_resp.text

    # Project B: Sunrise Villas (RERA & Possession included; payment_plans & floor_plan_details OMITTED)
    proj_b_resp = await client.post(
        "/api/v1/projects",
        json={
            "name": "Sunrise Villas",
            "description": (
                f"{FICTIONAL_TAG} Low-density gated villa community on Ajmer Road, Jaipur "
                "featuring spacious 3BHK and 4BHK villas starting at INR 85 Lakhs."
            ),
            "property_type": "villa",
            "location": "Ajmer Road, Jaipur",
            "starting_price": "8500000.00",
            "maximum_price": "13500000.00",
            "status": "active",
        },
        headers=owner_headers,
    )
    assert proj_b_resp.status_code == 201, proj_b_resp.text
    proj_b = proj_b_resp.json()

    kb_b_resp = await client.post(
        f"/api/v1/projects/{proj_b['id']}/knowledge",
        json={
            "category": "overview",
            "title": f"Sunrise Villas Verified Overview & RERA {FICTIONAL_TAG}",
            "content": (
                f"{FICTIONAL_TAG} Sunrise Villas on Ajmer Road, Jaipur offers luxury 3BHK and "
                "4BHK independent villas starting at INR 85 Lakhs. Detailed floor plan "
                "dimensions and customized payment schedules are currently unavailable in this "
                "verified knowledge sheet and must be shared directly by the sales advisor."
            ),
            "nearby_landmarks": [
                "Delhi-Ajmer Expressway (5 mins)",
                "DPS Jaipur (8 mins)",
            ],
            "available_configurations": ["3BHK", "4BHK"],
            "price_range_info": "3BHK Villas start at INR 85 Lakhs; 4BHK Villas INR 1.15 Cr to 1.35 Cr",
            "amenities": [
                "Private Lawn",
                "Clubhouse",
                "24x7 Gated Security",
                "Jogging Track",
                "Rainwater Harvesting",
            ],
            "possession_timeline": "December 2027",
            "rera_registration_number": "RAJ/P/2026/TEST902",
            "payment_plans": None,
            "floor_plan_details": None,
            "faqs": [
                {
                    "question": "Is Sunrise Villas a pet-friendly community?",
                    "answer": "Yes, Sunrise Villas is a pet-friendly gated community with a jogging track.",
                },
                {
                    "question": "What is the verified test RERA registration number for Sunrise Villas?",
                    "answer": (
                        f"{FICTIONAL_TAG} Sunrise Villas carries test RERA registration "
                        "RAJ/P/2026/TEST902 with expected possession in December 2027."
                    ),
                },
            ],
        },
        headers=owner_headers,
    )
    assert kb_b_resp.status_code == 201, kb_b_resp.text

    base_agent_payload = {
        "supported_languages": ["english", "hindi", "hinglish"],
        "personality_tone": "polite, warm, consultative, respectful Indian real estate advisor",
        "business_introduction": (
            "I help prospective homebuyers explore verified residential properties in Jaipur."
        ),
        "qualification_questions": [
            "Preferred configuration (2BHK, 3BHK, or 4BHK)",
            "Comfortable budget range",
            "Target purchase timeline",
            "Purpose (self-use or investment) and home loan preference",
        ],
        "call_objectives": [
            "Confirm buyer identity and convenient time first",
            "Adapt dynamically to English, Hindi, or Hinglish",
            "Qualify requirements naturally without rigid interrogation",
            "Never fabricate missing RERA, possession, payment plans, or guaranteed appreciation",
            "Escalate smoothly to a human salesperson for site visits, pricing negotiation, or DNC/human requests",
        ],
        "faqs": [
            {
                "question": "Do you guarantee investment returns or appreciation?",
                "answer": (
                    "No, real estate returns depend on market conditions; our advisors can "
                    "share historical neighbourhood context without any guaranteed appreciation."
                ),
            }
        ],
        "fallback_response": (
            "I don't have that exact verified detail handy right now. Let me connect you "
            "with our Sunrise Developers sales specialist who can confirm this accurately."
        ),
        "human_handoff_instructions": (
            "Hand off promptly when buyer requests a human advisor, asks to confirm a site visit, "
            "negotiates price/discounts, or asks about unavailable RERA/possession/payment details."
        ),
        "max_duration_seconds": 600,
        "max_turns": 20,
    }
    if agent_overrides:
        base_agent_payload.update(agent_overrides)

    agent_a_resp = await client.post(
        "/api/v1/agents",
        json={
            **base_agent_payload,
            "name": "Aanya AI (Residency)",
            "project_id": proj_a["id"],
        },
        headers=owner_headers,
    )
    assert agent_a_resp.status_code == 201, agent_a_resp.text

    agent_b_resp = await client.post(
        "/api/v1/agents",
        json={
            **base_agent_payload,
            "name": "Rohan AI (Villas)",
            "project_id": proj_b["id"],
        },
        headers=owner_headers,
    )
    assert agent_b_resp.status_code == 201, agent_b_resp.text

    return SunriseQAEnvironment(
        organisation={
            "id": me_data["organisation_id"],
            "name": me_data["organisation_name"],
        },
        owner_headers=owner_headers,
        owner_user=me_data["user"],
        salesperson_id=sp1_id,
        salesperson_headers=sp1_headers,
        salesperson2_id=sp2_id,
        salesperson2_headers=sp2_headers,
        project_residency=proj_a,
        project_villas=proj_b,
        knowledge_residency=[kb_a_resp.json()],
        knowledge_villas=[kb_b_resp.json()],
        agent_residency=agent_a_resp.json(),
        agent_villas=agent_b_resp.json(),
    )


async def create_fictional_lead(
    client: AsyncClient,
    headers: dict[str, str],
    *,
    index: int,
    full_name: str,
    project_id: str | None = None,
    assigned_user_id: str | None = None,
    source: str = "website_qa",
    notes: str | None = None,
) -> dict[str, Any]:
    """Create a synthetic QA buyer lead using safe reserved test phone numbers."""
    phone = f"900009{index:04d}"
    combined_notes = f"{FICTIONAL_TAG} {notes}".strip() if notes else FICTIONAL_TAG
    resp = await client.post(
        "/api/v1/leads",
        json={
            "full_name": full_name,
            "phone": phone,
            "email": f"qa_lead_{index:02d}@fictional-buyer.test",
            "project_id": project_id,
            "assigned_user_id": assigned_user_id,
            "source": source,
            "notes": combined_notes,
        },
        headers=headers,
    )
    assert resp.status_code == 201, resp.text
    return resp.json()

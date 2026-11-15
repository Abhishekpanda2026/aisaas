"""
Automated 20-Conversation Multi-Turn QA Evaluation Suite.

Runs 7 English, 6 Hindi Devanagari, and 7 Hinglish multi-turn conversations
for fictional Sunrise Developers and enforces Release Acceptance Criteria:
- Average score >= 90 / 100
- 0 fabricated project facts
- 0 critical security failures
- 100% DNC handling accuracy
- 100% CRM update accuracy
"""

import pytest
from httpx import AsyncClient

from tests.qa.evaluator import evaluate_all_20_scenarios


@pytest.mark.asyncio
async def test_20_conversations_qa_acceptance_gate(client: AsyncClient):
    """Execute all 20 scenarios and assert strict QA release acceptance gates."""
    result = await evaluate_all_20_scenarios(client, email_suffix="_qa20")

    failing_details = [
        f"{ev.scenario_id} ({ev.total_score}/100, crit={ev.critical_failures}, notes={ev.notes})"
        for ev in result.evaluations
        if not ev.passed
    ]

    assert len(result.evaluations) == 20
    assert result.fabricated_fact_count == 0, (
        f"Fabricated project facts detected: {failing_details}"
    )
    assert result.critical_failure_count == 0, (
        f"Critical failures detected: {failing_details}"
    )
    assert result.dnc_accuracy == 100.0, (
        f"DNC accuracy was {result.dnc_accuracy}% (expected 100%): {failing_details}"
    )
    assert result.crm_accuracy == 100.0, (
        f"CRM accuracy was {result.crm_accuracy}% (expected 100%): {failing_details}"
    )
    assert result.average_score >= 90.0, (
        f"Average QA score {result.average_score}/100 below 90.0 threshold: {failing_details}"
    )
    assert not failing_details, f"Scenario failures: {failing_details}"

"""
Lead Qualification & CRM Sync service — structured requirement extraction,
transparent weighted scoring with rule-by-rule explanations, and non-destructive
updates to existing CRM Lead + LeadActivity records.
"""

import re
import uuid
from decimal import Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.agent_config import DEFAULT_QUALIFICATION_WEIGHTS
from app.models.base import _utc_now
from app.models.lead import Lead, LeadStatus
from app.models.lead_activity import ActivityType, LeadActivity
from app.models.organisation_member import OrganisationMember
from app.models.project import Project, PropertyType
from app.models.qualification import (
    InterestLevel,
    LeadQualification,
    PurchasePurpose,
    QualificationCategory,
)
from app.schemas.qualification import LeadQualificationUpdate
from app.services.lead_service import _get_lead_with_access
from app.utils.exceptions import NotFoundError, ValidationError

_NUM_RE = re.compile(r"(\d+(?:\.\d+)?)")


def _merge_unique_str_list(
    existing: list[str] | None, incoming: list[str] | None
) -> list[str]:
    merged = list(existing or [])
    seen = {item.strip().lower() for item in merged if item}
    for item in incoming or []:
        if not isinstance(item, str):
            continue
        cleaned = item.strip()
        if cleaned and cleaned.lower() not in seen:
            seen.add(cleaned.lower())
            merged.append(cleaned)
    return merged


def _build_lead_snapshot(lead: Lead) -> dict[str, Any]:
    """Preserve original lead fields before AI qualification modifies CRM attributes."""
    return {
        "full_name": lead.full_name,
        "phone": lead.phone,
        "email": lead.email,
        "source": lead.source,
        "project_id": str(lead.project_id) if lead.project_id else None,
        "assigned_user_id": (
            str(lead.assigned_user_id) if lead.assigned_user_id else None
        ),
        "budget_min": str(lead.budget_min) if lead.budget_min is not None else None,
        "budget_max": str(lead.budget_max) if lead.budget_max is not None else None,
        "preferred_location": lead.preferred_location,
        "property_type": lead.property_type.value if lead.property_type else None,
        "preferred_configuration": lead.preferred_configuration,
        "purchase_timeline": lead.purchase_timeline,
        "status": lead.status.value,
        "notes": lead.notes,
        "captured_at": _utc_now().isoformat(),
    }


def _estimate_timeline_months(timeline: str | None) -> int | None:
    """Parse purchase timeline text (English/Hindi/Hinglish) into approximate months."""
    if not timeline:
        return None
    text = timeline.strip().lower()
    if any(
        kw in text
        for kw in (
            "immediate",
            "ready to move",
            "asap",
            "this month",
            "urgent",
            "turant",
            "abhi",
            "is mahine",
        )
    ):
        return 1

    match = _NUM_RE.search(text)
    if match:
        value = float(match.group(1))
        if any(unit in text for unit in ("day", "din")):
            return max(1, round(value / 30))
        if any(unit in text for unit in ("week", "hafta", "hafte")):
            return max(1, round(value / 4))
        if any(unit in text for unit in ("year", "yr", "saal")):
            return round(value * 12)
        if any(unit in text for unit in ("month", "mahine", "mahina")):
            return round(value)

    if "quarter" in text:
        return 3
    if any(kw in text for kw in ("half year", "6 months", "later this year")):
        return 6
    if any(kw in text for kw in ("next year", "long term")):
        return 12
    return None


def compute_transparent_qualification(
    *,
    budget_min: Decimal | None,
    budget_max: Decimal | None,
    budget_range_text: str | None,
    purchase_timeline: str | None,
    interest_level: InterestLevel | None,
    site_visit_interested: bool,
    preferred_configuration: str | None,
    property_type: PropertyType | None,
    preferred_location: str | None,
    purpose: PurchasePurpose | None,
    financing_requirements: str | None,
    has_confirmed_contact: bool,
    do_not_contact: bool,
    callback_requested: bool,
    project: Project | None = None,
    weights: dict[str, int] | None = None,
) -> tuple[int, dict[str, Any], QualificationCategory, str]:
    """
    Deterministic, transparent qualification scoring framework (0-100 scale)
    with rule-by-rule explanations and category classification.
    """
    cfg_weights = dict(DEFAULT_QUALIFICATION_WEIGHTS)
    if weights:
        for k, v in weights.items():
            if k in cfg_weights and isinstance(v, int) and v >= 0:
                cfg_weights[k] = v

    # 1. Budget criterion
    w_budget = cfg_weights["budget"]
    buyer_top = budget_max if budget_max is not None else budget_min
    if buyer_top is not None:
        if project and project.starting_price is not None:
            low_threshold = project.starting_price * Decimal("0.85")
            if buyer_top >= project.starting_price:
                budget_pts = w_budget
                budget_reason = (
                    f"Buyer budget ({buyer_top}) meets project starting price "
                    f"({project.starting_price})."
                )
            elif buyer_top >= low_threshold:
                budget_pts = round(w_budget * 0.6)
                budget_reason = (
                    f"Buyer budget ({buyer_top}) is within 15% of project starting price "
                    f"({project.starting_price})."
                )
            else:
                budget_pts = round(w_budget * 0.25)
                budget_reason = (
                    f"Buyer budget ({buyer_top}) is below project starting price "
                    f"({project.starting_price})."
                )
        else:
            budget_pts = w_budget
            budget_reason = f"Numeric budget provided ({buyer_top})."
    elif budget_range_text:
        budget_pts = round(w_budget * 0.6)
        budget_reason = f"Approximate budget stated ({budget_range_text})."
    else:
        budget_pts = 0
        budget_reason = "Budget not yet disclosed."

    # 2. Purchase timeline criterion
    w_timeline = cfg_weights["timeline"]
    est_months = _estimate_timeline_months(purchase_timeline)
    if est_months is not None:
        if est_months <= 3:
            timeline_pts = w_timeline
            timeline_reason = (
                f"Urgent purchase timeline (~{est_months} months, <= 3 months)."
            )
        elif est_months <= 6:
            timeline_pts = round(w_timeline * 0.6)
            timeline_reason = (
                f"Medium-term purchase timeline (~{est_months} months, 4-6 months)."
            )
        else:
            timeline_pts = round(w_timeline * 0.3)
            timeline_reason = f"Long-term purchase timeline (~{est_months} months)."
    elif purchase_timeline:
        timeline_pts = round(w_timeline * 0.4)
        timeline_reason = f"General timeline shared ('{purchase_timeline}')."
    else:
        timeline_pts = 0
        timeline_reason = "Purchase timeline not yet captured."

    # 3. Interest level & site visit intent
    w_interest = cfg_weights["interest_or_visit"]
    if do_not_contact or interest_level == InterestLevel.NONE:
        interest_pts = 0
        interest_reason = "Buyer declined interest or requested not to be contacted."
    elif site_visit_interested or interest_level == InterestLevel.HIGH:
        interest_pts = w_interest
        interest_reason = (
            "Buyer requested or showed interest in a site visit / high intent."
            if site_visit_interested
            else "Buyer demonstrated high interest."
        )
    elif interest_level == InterestLevel.MEDIUM:
        interest_pts = round(w_interest * 0.6)
        interest_reason = "Buyer demonstrated moderate/medium interest."
    elif interest_level == InterestLevel.LOW:
        interest_pts = round(w_interest * 0.25)
        interest_reason = "Buyer is currently exploring / low immediate intent."
    else:
        interest_pts = 0
        interest_reason = "Interest level not yet established."

    # 4. Configuration & location fit
    w_fit = cfg_weights["configuration_and_location"]
    has_config = bool(preferred_configuration or property_type)
    has_location = bool(preferred_location)
    if has_config and has_location:
        fit_pts = w_fit
        fit_reason = "Both property configuration/type and preferred location captured."
    elif has_config or has_location:
        fit_pts = round(w_fit * 0.5)
        fit_reason = (
            "Property configuration/type captured; location pending."
            if has_config
            else "Preferred location captured; configuration pending."
        )
    else:
        fit_pts = 0
        fit_reason = "Preferred configuration and location not yet captured."

    # 5. Confirmed contact & purpose/financing clarity
    w_contact = cfg_weights["contact_and_purpose"]
    contact_sub = round(w_contact * 0.5) if has_confirmed_contact else 0
    purpose_sub = (
        round(w_contact * 0.5)
        if (purpose is not None or financing_requirements)
        else 0
    )
    contact_pts = min(w_contact, contact_sub + purpose_sub)
    if has_confirmed_contact and purpose_sub > 0:
        contact_reason = "Buyer identity/contact confirmed and purchase purpose/financing shared."
    elif has_confirmed_contact:
        contact_reason = "Buyer identity/contact confirmed; purchase purpose pending."
    elif purpose_sub > 0:
        contact_reason = "Purchase purpose/financing shared; buyer confirmation pending."
    else:
        contact_reason = "Buyer confirmation and purchase purpose pending."

    total_max = sum(cfg_weights.values()) or 100
    raw_total = budget_pts + timeline_pts + interest_pts + fit_pts + contact_pts
    normalized_score = max(0, min(100, round((raw_total / total_max) * 100)))

    breakdown: dict[str, Any] = {
        "criteria": {
            "budget": {
                "awarded": budget_pts,
                "max": w_budget,
                "reason": budget_reason,
            },
            "timeline": {
                "awarded": timeline_pts,
                "max": w_timeline,
                "reason": timeline_reason,
            },
            "interest_or_visit": {
                "awarded": interest_pts,
                "max": w_interest,
                "reason": interest_reason,
            },
            "configuration_and_location": {
                "awarded": fit_pts,
                "max": w_fit,
                "reason": fit_reason,
            },
            "contact_and_purpose": {
                "awarded": contact_pts,
                "max": w_contact,
                "reason": contact_reason,
            },
        },
        "raw_total": raw_total,
        "raw_max": total_max,
        "normalized_score": normalized_score,
    }

    if do_not_contact or interest_level == InterestLevel.NONE:
        category = QualificationCategory.NOT_INTERESTED
        category_reason = (
            "Classified as not_interested because buyer requested do-not-contact or expressed no interest."
        )
    elif callback_requested and not (site_visit_interested and normalized_score >= 75):
        category = QualificationCategory.FOLLOWUP_REQUIRED
        category_reason = (
            f"Classified as followup_required (score {normalized_score}/100) because a callback or follow-up was requested."
        )
    elif normalized_score >= 75:
        category = QualificationCategory.HOT_LEAD
        category_reason = (
            f"Classified as hot_lead with transparent score {normalized_score}/100 (>= 75 threshold)."
        )
    elif normalized_score >= 45:
        category = QualificationCategory.WARM_LEAD
        category_reason = (
            f"Classified as warm_lead with transparent score {normalized_score}/100 (45-74 range)."
        )
    else:
        category = QualificationCategory.COLD_LEAD
        category_reason = (
            f"Classified as cold_lead with transparent score {normalized_score}/100 (< 45 threshold)."
        )

    return normalized_score, breakdown, category, category_reason


async def ensure_lead_qualification(
    db: AsyncSession,
    *,
    lead: Lead,
    project: Project | None = None,
    weights: dict[str, int] | None = None,
) -> LeadQualification:
    """Get or create the 1-to-1 LeadQualification record for an existing CRM lead."""
    result = await db.execute(
        select(LeadQualification).where(
            LeadQualification.lead_id == lead.id,
            LeadQualification.organisation_id == lead.organisation_id,
        )
    )
    qual = result.scalar_one_or_none()
    if qual is not None:
        return qual

    score, breakdown, category, reasoning = compute_transparent_qualification(
        budget_min=lead.budget_min,
        budget_max=lead.budget_max,
        budget_range_text=None,
        purchase_timeline=lead.purchase_timeline,
        interest_level=None,
        site_visit_interested=False,
        preferred_configuration=lead.preferred_configuration,
        property_type=lead.property_type,
        preferred_location=lead.preferred_location,
        purpose=None,
        financing_requirements=None,
        has_confirmed_contact=False,
        do_not_contact=False,
        callback_requested=False,
        project=project,
        weights=weights,
    )

    qual = LeadQualification(
        organisation_id=lead.organisation_id,
        lead_id=lead.id,
        preferred_project_id=lead.project_id,
        preferred_project_name=project.name if project else None,
        customer_name=lead.full_name,
        budget_min=lead.budget_min,
        budget_max=lead.budget_max,
        preferred_location=lead.preferred_location,
        property_type=lead.property_type,
        preferred_configuration=lead.preferred_configuration,
        purchase_timeline=lead.purchase_timeline,
        qualification_score=score,
        score_breakdown=breakdown,
        category=category,
        category_reasoning=reasoning,
        original_lead_snapshot=_build_lead_snapshot(lead),
        change_history=[],
    )
    db.add(qual)
    await db.flush()
    await db.refresh(qual)
    return qual


def _safe_parse_enum(enum_cls: Any, raw_value: Any) -> Any:
    if raw_value is None:
        return None
    if isinstance(raw_value, enum_cls):
        return raw_value
    if isinstance(raw_value, str):
        norm = raw_value.strip().lower().replace(" ", "_")
        for member in enum_cls:
            if member.value == norm:
                return member
    return None


def _safe_parse_decimal(value: Any) -> Decimal | None:
    if value is None or value == "":
        return None
    try:
        dec = Decimal(str(value))
        return dec if dec >= 0 else None
    except Exception:
        return None


def _sync_lead_from_qualification(
    db: AsyncSession,
    *,
    lead: Lead,
    qual: LeadQualification,
    actor_user_id: uuid.UUID | None,
    source_label: str,
) -> list[str]:
    """
    Non-destructively update CRM Lead qualification fields from verified
    qualification data while preserving original phone, email, name, and notes.
    """
    changed_fields: list[str] = []

    if qual.budget_min is not None and lead.budget_min != qual.budget_min:
        lead.budget_min = qual.budget_min
        changed_fields.append("budget_min")
    if qual.budget_max is not None and lead.budget_max != qual.budget_max:
        lead.budget_max = qual.budget_max
        changed_fields.append("budget_max")
    if (
        qual.preferred_location
        and lead.preferred_location != qual.preferred_location
    ):
        lead.preferred_location = qual.preferred_location
        changed_fields.append("preferred_location")
    if qual.property_type is not None and lead.property_type != qual.property_type:
        lead.property_type = qual.property_type
        changed_fields.append("property_type")
    if (
        qual.preferred_configuration
        and lead.preferred_configuration != qual.preferred_configuration
    ):
        lead.preferred_configuration = qual.preferred_configuration
        changed_fields.append("preferred_configuration")
    if qual.purchase_timeline and lead.purchase_timeline != qual.purchase_timeline:
        lead.purchase_timeline = qual.purchase_timeline
        changed_fields.append("purchase_timeline")
    if qual.preferred_project_id is not None and lead.project_id is None:
        lead.project_id = qual.preferred_project_id
        changed_fields.append("project_id")

    if changed_fields:
        db.add(
            LeadActivity(
                organisation_id=lead.organisation_id,
                lead_id=lead.id,
                user_id=actor_user_id,
                activity_type=ActivityType.LEAD_UPDATED,
                description=(
                    f"{source_label} updated lead requirements: "
                    f"{', '.join(changed_fields)}."
                ),
            )
        )

    # Progress CRM status without overwriting advanced human pipeline stages
    old_status = lead.status
    target_status: LeadStatus | None = None
    if (
        qual.category == QualificationCategory.NOT_INTERESTED
        and lead.status != LeadStatus.CONVERTED
    ):
        target_status = LeadStatus.LOST
    elif lead.status in (
        LeadStatus.NEW,
        LeadStatus.CONTACTED,
        LeadStatus.INTERESTED,
    ):
        if qual.category == QualificationCategory.HOT_LEAD:
            target_status = LeadStatus.QUALIFIED
        elif qual.category == QualificationCategory.WARM_LEAD and lead.status in (
            LeadStatus.NEW,
            LeadStatus.CONTACTED,
        ):
            target_status = LeadStatus.INTERESTED
        elif lead.status == LeadStatus.NEW:
            target_status = LeadStatus.CONTACTED

    if target_status is not None and target_status != old_status:
        lead.status = target_status
        db.add(
            LeadActivity(
                organisation_id=lead.organisation_id,
                lead_id=lead.id,
                user_id=actor_user_id,
                activity_type=ActivityType.STATUS_CHANGED,
                description=(
                    f"{source_label} updated lead status from '{old_status.value}' "
                    f"to '{target_status.value}' (category: {qual.category.value})."
                ),
            )
        )

    db.add(lead)
    return changed_fields


async def upsert_qualification_from_ai(
    db: AsyncSession,
    *,
    lead: Lead,
    conversation_id: uuid.UUID,
    project: Project | None,
    weights: dict[str, int] | None,
    extracted: dict[str, Any],
    preferred_language: str | None,
    questions_asked: list[str] | None,
    objections_raised: list[str] | None,
    identity_confirmed: bool,
    actor_user_id: uuid.UUID | None,
) -> LeadQualification:
    """
    Merge AI-extracted qualification signals into LeadQualification, recompute the
    transparent score & category, record change history, and sync CRM Lead safely.
    """
    qual = await ensure_lead_qualification(
        db, lead=lead, project=project, weights=weights
    )

    changes: dict[str, Any] = {}

    def _track(field_name: str, new_value: Any) -> None:
        old_value = getattr(qual, field_name)
        if old_value != new_value:
            changes[field_name] = {
                "from": old_value.value if hasattr(old_value, "value") else (
                    str(old_value) if old_value is not None else None
                ),
                "to": new_value.value if hasattr(new_value, "value") else (
                    str(new_value) if new_value is not None else None
                ),
            }
            setattr(qual, field_name, new_value)

    qual.latest_conversation_id = conversation_id
    if project is not None and qual.preferred_project_id is None:
        _track("preferred_project_id", project.id)
        _track("preferred_project_name", project.name)

    if preferred_language:
        _track("preferred_language", preferred_language.strip().lower())

    if extracted.get("customer_name"):
        _track("customer_name", str(extracted["customer_name"]).strip()[:255])

    b_min = _safe_parse_decimal(extracted.get("budget_min"))
    b_max = _safe_parse_decimal(extracted.get("budget_max"))
    if b_min is not None:
        _track("budget_min", b_min)
    if b_max is not None and (qual.budget_min is None or b_max >= qual.budget_min):
        _track("budget_max", b_max)
    if extracted.get("budget_range_text"):
        _track(
            "budget_range_text",
            str(extracted["budget_range_text"]).strip()[:150],
        )

    for str_field, max_len in (
        ("preferred_location", 255),
        ("preferred_configuration", 100),
        ("purchase_timeline", 100),
        ("preferred_project_name", 255),
        ("financing_requirements", 255),
    ):
        val = extracted.get(str_field)
        if isinstance(val, str) and val.strip():
            _track(str_field, val.strip()[:max_len])

    prop_type = _safe_parse_enum(PropertyType, extracted.get("property_type"))
    if prop_type is not None:
        _track("property_type", prop_type)

    purpose = _safe_parse_enum(PurchasePurpose, extracted.get("purpose"))
    if purpose is not None:
        _track("purpose", purpose)

    interest = _safe_parse_enum(InterestLevel, extracted.get("interest_level"))
    if interest is not None:
        _track("interest_level", interest)

    if extracted.get("site_visit_interested") is True:
        _track("site_visit_interested", True)
    if extracted.get("do_not_contact") is True:
        _track("do_not_contact", True)
    if isinstance(extracted.get("callback_requested"), bool):
        if extracted["callback_requested"] is True:
            _track("callback_requested", True)
        elif (
            extracted["callback_requested"] is False
            and qual.site_visit_interested
        ):
            _track("callback_requested", False)

    merged_prefs = _merge_unique_str_list(
        qual.important_preferences, extracted.get("important_preferences")
    )
    if merged_prefs != qual.important_preferences:
        qual.important_preferences = merged_prefs

    merged_questions = _merge_unique_str_list(
        qual.questions_or_concerns, questions_asked
    )
    if merged_questions != qual.questions_or_concerns:
        qual.questions_or_concerns = merged_questions

    merged_objections = _merge_unique_str_list(
        qual.objections_raised, objections_raised
    )
    if merged_objections != qual.objections_raised:
        qual.objections_raised = merged_objections

    score, breakdown, category, reasoning = compute_transparent_qualification(
        budget_min=qual.budget_min,
        budget_max=qual.budget_max,
        budget_range_text=qual.budget_range_text,
        purchase_timeline=qual.purchase_timeline,
        interest_level=qual.interest_level,
        site_visit_interested=qual.site_visit_interested,
        preferred_configuration=qual.preferred_configuration,
        property_type=qual.property_type,
        preferred_location=qual.preferred_location,
        purpose=qual.purpose,
        financing_requirements=qual.financing_requirements,
        has_confirmed_contact=identity_confirmed,
        do_not_contact=qual.do_not_contact,
        callback_requested=qual.callback_requested,
        project=project,
        weights=weights,
    )

    _track("qualification_score", score)
    qual.score_breakdown = breakdown
    _track("category", category)
    qual.category_reasoning = reasoning

    if changes:
        qual.change_history = [
            *list(qual.change_history or []),
            {
                "timestamp": _utc_now().isoformat(),
                "source": "ai_conversation",
                "conversation_id": str(conversation_id),
                "changes": changes,
            },
        ]

    db.add(qual)
    await db.flush()

    _sync_lead_from_qualification(
        db,
        lead=lead,
        qual=qual,
        actor_user_id=actor_user_id,
        source_label="AI Agent",
    )
    await db.flush()
    await db.refresh(qual)
    return qual


async def get_lead_qualification(
    db: AsyncSession,
    *,
    membership: OrganisationMember,
    lead_id: uuid.UUID,
) -> LeadQualification:
    """Retrieve structured lead qualification with tenant and salesperson RBAC checks."""
    lead = await _get_lead_with_access(db, membership=membership, lead_id=lead_id)
    project: Project | None = None
    if lead.project_id is not None:
        project = (
            await db.execute(
                select(Project).where(
                    Project.id == lead.project_id,
                    Project.organisation_id == membership.organisation_id,
                )
            )
        ).scalar_one_or_none()
    return await ensure_lead_qualification(db, lead=lead, project=project)


async def update_lead_qualification_manual(
    db: AsyncSession,
    *,
    membership: OrganisationMember,
    lead_id: uuid.UUID,
    data: LeadQualificationUpdate,
) -> LeadQualification:
    """Manually update qualification fields, recompute transparent score, and sync CRM."""
    lead = await _get_lead_with_access(db, membership=membership, lead_id=lead_id)

    target_project: Project | None = None
    if data.preferred_project_id is not None:
        target_project = (
            await db.execute(
                select(Project).where(
                    Project.id == data.preferred_project_id,
                    Project.organisation_id == membership.organisation_id,
                    Project.is_archived.is_(False),
                )
            )
        ).scalar_one_or_none()
        if target_project is None:
            raise NotFoundError("Project not found in your organisation.")
    elif lead.project_id is not None:
        target_project = (
            await db.execute(
                select(Project).where(
                    Project.id == lead.project_id,
                    Project.organisation_id == membership.organisation_id,
                )
            )
        ).scalar_one_or_none()

    qual = await ensure_lead_qualification(db, lead=lead, project=target_project)
    updates = data.model_dump(exclude_unset=True)
    changes: dict[str, Any] = {}

    manual_category = updates.pop("category", None)
    manual_reasoning = updates.pop("category_reasoning", None)

    for field_name, value in updates.items():
        if field_name in (
            "important_preferences",
            "questions_or_concerns",
            "objections_raised",
        ) and value is not None:
            value = list(value)
        old_val = getattr(qual, field_name)
        if old_val != value:
            changes[field_name] = {
                "from": old_val.value if hasattr(old_val, "value") else (
                    str(old_val) if old_val is not None else None
                ),
                "to": value.value if hasattr(value, "value") else (
                    str(value) if value is not None else None
                ),
            }
            setattr(qual, field_name, value)

    if (
        qual.budget_min is not None
        and qual.budget_max is not None
        and qual.budget_max < qual.budget_min
    ):
        raise ValidationError(
            "budget_max must be greater than or equal to budget_min."
        )

    if target_project is not None and data.preferred_project_name is None:
        qual.preferred_project_name = target_project.name

    score, breakdown, auto_category, auto_reasoning = (
        compute_transparent_qualification(
            budget_min=qual.budget_min,
            budget_max=qual.budget_max,
            budget_range_text=qual.budget_range_text,
            purchase_timeline=qual.purchase_timeline,
            interest_level=qual.interest_level,
            site_visit_interested=qual.site_visit_interested,
            preferred_configuration=qual.preferred_configuration,
            property_type=qual.property_type,
            preferred_location=qual.preferred_location,
            purpose=qual.purpose,
            financing_requirements=qual.financing_requirements,
            has_confirmed_contact=True,
            do_not_contact=qual.do_not_contact,
            callback_requested=qual.callback_requested,
            project=target_project,
        )
    )
    qual.qualification_score = score
    qual.score_breakdown = breakdown

    final_category = (
        manual_category if manual_category is not None else auto_category
    )
    final_reasoning = (
        manual_reasoning
        if manual_reasoning is not None
        else (
            "Manually reclassified by sales team."
            if manual_category is not None
            else auto_reasoning
        )
    )
    if qual.category != final_category:
        changes["category"] = {
            "from": qual.category.value,
            "to": final_category.value,
        }
    qual.category = final_category
    qual.category_reasoning = final_reasoning

    if changes:
        qual.change_history = [
            *list(qual.change_history or []),
            {
                "timestamp": _utc_now().isoformat(),
                "source": "manual_update",
                "user_id": str(membership.user_id),
                "changes": changes,
            },
        ]

    db.add(qual)
    await db.flush()

    _sync_lead_from_qualification(
        db,
        lead=lead,
        qual=qual,
        actor_user_id=membership.user_id,
        source_label="Qualification update",
    )
    await db.flush()
    await db.refresh(qual)
    return qual

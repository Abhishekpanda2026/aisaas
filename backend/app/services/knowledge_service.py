"""
Real Estate Project Knowledge Base service — verified multi-tenant knowledge
storage, versioning, effective-date filtering, superseding, conflict detection,
and prompt-injection-hardened anti-hallucination prompt formatting.
"""

import logging
import re
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.base import _utc_now
from app.models.project import Project
from app.models.project_knowledge import KnowledgeCategory, ProjectKnowledge
from app.schemas.knowledge import ProjectKnowledgeCreate, ProjectKnowledgeUpdate
from app.utils.exceptions import NotFoundError, ValidationError
from app.utils.prompt_security import sanitize_untrusted_config_or_kb_text

logger = logging.getLogger("app.services.knowledge")

_INR_AMOUNT_RE = re.compile(
    r"(?:(₹|rs\.?|inr)\s*)?(\d+(?:,\d+)*(?:\.\d+)?)\s*"
    r"(crores?|cr|lakhs?|lacs?|लाख|करोड़)?\b",
    re.IGNORECASE,
)


def _as_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _norm_fact(value: str) -> str:
    return re.sub(r"\s+", " ", value.strip()).lower()


def _parse_inr_amounts(text: str) -> list[Decimal]:
    """Extract normalized INR currency amounts from freeform Indian price strings."""
    amounts: list[Decimal] = []
    for prefix, num_raw, unit in _INR_AMOUNT_RE.findall(text or ""):
        try:
            value = Decimal(num_raw.replace(",", ""))
        except InvalidOperation:
            continue
        unit_low = (unit or "").lower()
        if unit_low in ("crore", "crores", "cr", "करोड़"):
            amounts.append(value * Decimal("10000000"))
        elif unit_low in ("lakh", "lakhs", "lac", "lacs", "लाख"):
            amounts.append(value * Decimal("100000"))
        elif prefix and value >= Decimal("10000"):
            amounts.append(value)
        elif value >= Decimal("100000"):
            amounts.append(value)
    return amounts


@dataclass
class VerifiedProjectContext:
    """Consolidated verified knowledge snapshot for a specific org & project."""

    project_id: uuid.UUID | None = None
    project_name: str | None = None
    description: str | None = None
    property_type: str | None = None
    location: str | None = None
    starting_price: str | None = None
    maximum_price: str | None = None
    nearby_landmarks: list[str] = field(default_factory=list)
    available_configurations: list[str] = field(default_factory=list)
    price_range_info: list[str] = field(default_factory=list)
    amenities: list[str] = field(default_factory=list)
    floor_plan_details: list[str] = field(default_factory=list)
    possession_timelines: list[str] = field(default_factory=list)
    rera_registration_numbers: list[str] = field(default_factory=list)
    payment_plans: list[str] = field(default_factory=list)
    faqs: list[dict[str, str]] = field(default_factory=list)
    entries: list[dict[str, Any]] = field(default_factory=list)
    active_entries_count: int = 0
    last_updated_at: datetime | None = None
    missing_fields: list[str] = field(default_factory=list)
    conflicted_fields: list[str] = field(default_factory=list)
    conflicts: dict[str, list[dict[str, Any]]] = field(default_factory=dict)
    sanitized_injection_warnings: list[str] = field(default_factory=list)


def _append_unique(target: list[str], items: list[str] | None) -> None:
    if not items:
        return
    seen = {x.lower() for x in target}
    for item in items:
        cleaned = item.strip()
        if cleaned and cleaned.lower() not in seen:
            seen.add(cleaned.lower())
            target.append(cleaned)


async def _verify_project_exists_in_org(
    db: AsyncSession,
    org_id: uuid.UUID,
    project_id: uuid.UUID,
) -> Project:
    result = await db.execute(
        select(Project).where(
            Project.id == project_id,
            Project.organisation_id == org_id,
        )
    )
    project = result.scalar_one_or_none()
    if project is None:
        raise NotFoundError("Project not found.")
    return project


async def create_project_knowledge(
    db: AsyncSession,
    *,
    org_id: uuid.UUID,
    project_id: uuid.UUID,
    data: ProjectKnowledgeCreate,
) -> ProjectKnowledge:
    """Create a versioned project knowledge document linked to verified org and project."""
    await _verify_project_exists_in_org(db, org_id, project_id)

    resolved_version = data.version
    now = _utc_now()
    if data.supersedes_id is not None:
        superseded = await get_knowledge_entry(
            db, org_id=org_id, knowledge_id=data.supersedes_id
        )
        if superseded.project_id != project_id:
            raise ValidationError(
                "Superseded knowledge entry must belong to the same project."
            )
        if resolved_version is None:
            resolved_version = superseded.version + 1
        elif resolved_version <= superseded.version:
            raise ValidationError(
                "Superseding entry version must be greater than superseded entry version."
            )
        is_effective_now = (
            data.effective_from is None or _as_utc(data.effective_from) <= now
        )
        if data.is_active and is_effective_now:
            superseded.is_active = False
            db.add(superseded)
    elif resolved_version is None:
        resolved_version = 1

    entry = ProjectKnowledge(
        organisation_id=org_id,
        project_id=project_id,
        category=data.category,
        title=data.title.strip(),
        content=data.content.strip(),
        nearby_landmarks=list(data.nearby_landmarks)
        if data.nearby_landmarks is not None
        else None,
        available_configurations=list(data.available_configurations)
        if data.available_configurations is not None
        else None,
        price_range_info=data.price_range_info,
        amenities=list(data.amenities) if data.amenities is not None else None,
        floor_plan_details=data.floor_plan_details,
        possession_timeline=data.possession_timeline,
        rera_registration_number=data.rera_registration_number,
        payment_plans=data.payment_plans,
        faqs=[item.model_dump() for item in data.faqs]
        if data.faqs is not None
        else None,
        metadata_json=dict(data.metadata_json)
        if data.metadata_json is not None
        else None,
        version=resolved_version,
        effective_from=data.effective_from,
        effective_until=data.effective_until,
        source_reference=data.source_reference.strip()
        if data.source_reference
        else None,
        supersedes_id=data.supersedes_id,
        is_active=data.is_active,
    )
    db.add(entry)
    await db.flush()
    await db.refresh(entry)
    return entry


async def list_project_knowledge(
    db: AsyncSession,
    *,
    org_id: uuid.UUID,
    project_id: uuid.UUID,
    category: KnowledgeCategory | None = None,
    include_inactive: bool = False,
) -> list[ProjectKnowledge]:
    """List verified knowledge documents strictly scoped to org and project."""
    await _verify_project_exists_in_org(db, org_id, project_id)

    filters = [
        ProjectKnowledge.organisation_id == org_id,
        ProjectKnowledge.project_id == project_id,
    ]
    if not include_inactive:
        filters.append(ProjectKnowledge.is_active.is_(True))
    if category is not None:
        filters.append(ProjectKnowledge.category == category)

    result = await db.execute(
        select(ProjectKnowledge)
        .where(*filters)
        .order_by(ProjectKnowledge.version.desc(), ProjectKnowledge.updated_at.desc())
    )
    return list(result.scalars().all())


async def get_knowledge_entry(
    db: AsyncSession,
    *,
    org_id: uuid.UUID,
    knowledge_id: uuid.UUID,
) -> ProjectKnowledge:
    """Fetch a single knowledge document strictly scoped to caller's org."""
    result = await db.execute(
        select(ProjectKnowledge).where(
            ProjectKnowledge.id == knowledge_id,
            ProjectKnowledge.organisation_id == org_id,
        )
    )
    entry = result.scalar_one_or_none()
    if entry is None:
        raise NotFoundError("Project knowledge entry not found.")
    return entry


async def update_project_knowledge(
    db: AsyncSession,
    *,
    org_id: uuid.UUID,
    knowledge_id: uuid.UUID,
    data: ProjectKnowledgeUpdate,
) -> ProjectKnowledge:
    """Update a knowledge entry strictly scoped to the caller's organisation."""
    entry = await get_knowledge_entry(db, org_id=org_id, knowledge_id=knowledge_id)
    updates = data.model_dump(exclude_unset=True)

    merged_from = (
        updates["effective_from"]
        if "effective_from" in updates
        else entry.effective_from
    )
    merged_until = (
        updates["effective_until"]
        if "effective_until" in updates
        else entry.effective_until
    )
    if (
        merged_from is not None
        and merged_until is not None
        and _as_utc(merged_until) <= _as_utc(merged_from)
    ):
        raise ValidationError("effective_until must be later than effective_from.")

    if "supersedes_id" in updates and updates["supersedes_id"] is not None:
        superseded_id = updates["supersedes_id"]
        if superseded_id == entry.id:
            raise ValidationError("A knowledge entry cannot supersede itself.")
        superseded = await get_knowledge_entry(
            db, org_id=org_id, knowledge_id=superseded_id
        )
        if superseded.project_id != entry.project_id:
            raise ValidationError(
                "Superseded knowledge entry must belong to the same project."
            )
        if "version" in updates and updates["version"] is not None:
            if updates["version"] <= superseded.version:
                raise ValidationError(
                    "Superseding entry version must be greater than superseded entry version."
                )
        elif entry.version <= superseded.version:
            updates["version"] = superseded.version + 1

        merged_active = (
            updates["is_active"] if "is_active" in updates else entry.is_active
        )
        now = _utc_now()
        is_effective_now = merged_from is None or _as_utc(merged_from) <= now
        if merged_active and is_effective_now:
            superseded.is_active = False
            db.add(superseded)

    for field_name, value in updates.items():
        if field_name == "faqs" and value is not None:
            setattr(
                entry,
                field_name,
                [
                    item.model_dump() if hasattr(item, "model_dump") else dict(item)
                    for item in value
                ],
            )
        elif field_name in (
            "nearby_landmarks",
            "available_configurations",
            "amenities",
        ) and value is not None:
            setattr(entry, field_name, list(value))
        elif field_name == "metadata_json" and value is not None:
            setattr(entry, field_name, dict(value))
        elif field_name == "source_reference" and isinstance(value, str):
            setattr(entry, field_name, value.strip() or None)
        else:
            setattr(entry, field_name, value)

    db.add(entry)
    await db.flush()
    await db.refresh(entry)
    return entry


async def delete_project_knowledge(
    db: AsyncSession,
    *,
    org_id: uuid.UUID,
    knowledge_id: uuid.UUID,
) -> None:
    """Delete a knowledge entry strictly scoped to the caller's organisation."""
    entry = await get_knowledge_entry(db, org_id=org_id, knowledge_id=knowledge_id)
    await db.delete(entry)
    await db.flush()


def _is_entry_currently_effective(row: ProjectKnowledge, now: datetime) -> bool:
    if not row.is_active:
        return False
    if row.effective_from is not None and _as_utc(row.effective_from) > now:
        return False
    if row.effective_until is not None and _as_utc(row.effective_until) < now:
        return False
    return True


def _detect_field_conflicts(
    rows: list[ProjectKnowledge],
    project: Project,
) -> tuple[dict[str, list[dict[str, Any]]], set[uuid.UUID]]:
    """
    Detect contradictory active values across singular/legal/pricing fields.
    Returns `(conflicts_by_topic, conflicted_row_ids)`.
    Never silently picks a winner between contradictory entries.
    """
    conflicts: dict[str, list[dict[str, Any]]] = {}
    conflicted_row_ids: set[uuid.UUID] = set()

    singular_checks: tuple[tuple[str, str], ...] = (
        ("rera_registration_number", "rera_registration_number"),
        ("possession_timeline", "possession_timeline"),
        ("payment_plans", "payment_plans"),
        ("floor_plan_details", "floor_plans"),
    )

    for attr_name, topic_name in singular_checks:
        candidates: list[dict[str, Any]] = []
        distinct_norms: set[str] = set()
        involved_ids: list[uuid.UUID] = []
        for row in rows:
            raw_val = getattr(row, attr_name)
            if not isinstance(raw_val, str) or not raw_val.strip():
                continue
            cleaned = raw_val.strip()
            distinct_norms.add(_norm_fact(cleaned))
            involved_ids.append(row.id)
            candidates.append(
                {
                    "entry_id": str(row.id),
                    "version": row.version,
                    "source_reference": row.source_reference,
                    "value": cleaned,
                }
            )
        if len(distinct_norms) > 1:
            conflicts[topic_name] = candidates
            conflicted_row_ids.update(involved_ids)

    # Check pricing conflicts both across KB entries and against CRM Project price bounds
    price_candidates: list[dict[str, Any]] = []
    price_norms: set[str] = set()
    price_row_ids: list[uuid.UUID] = []
    crm_mismatch = False

    proj_start = project.starting_price
    proj_max = project.maximum_price

    for row in rows:
        if not isinstance(row.price_range_info, str) or not row.price_range_info.strip():
            continue
        cleaned = row.price_range_info.strip()
        price_norms.add(_norm_fact(cleaned))
        price_row_ids.append(row.id)
        price_candidates.append(
            {
                "entry_id": str(row.id),
                "version": row.version,
                "source_reference": row.source_reference,
                "value": cleaned,
            }
        )
        parsed_amounts = _parse_inr_amounts(cleaned)
        if parsed_amounts:
            kb_min = min(parsed_amounts)
            kb_max = max(parsed_amounts)
            if proj_start is not None and proj_start > 0:
                if abs(kb_min - proj_start) / proj_start > Decimal("0.01"):
                    crm_mismatch = True
            if proj_max is not None and proj_max > 0:
                if kb_max > proj_max * Decimal("1.01"):
                    crm_mismatch = True

    if len(price_norms) > 1 or crm_mismatch:
        if proj_start is not None or proj_max is not None:
            price_candidates.append(
                {
                    "entry_id": "crm_project_record",
                    "version": None,
                    "source_reference": "projects_table",
                    "value": f"starting_price={proj_start}, maximum_price={proj_max}",
                }
            )
        conflicts["pricing"] = price_candidates
        conflicted_row_ids.update(price_row_ids)

    return conflicts, conflicted_row_ids


async def build_verified_project_context(
    db: AsyncSession,
    *,
    org_id: uuid.UUID,
    project_id: uuid.UUID | None,
) -> VerifiedProjectContext:
    """
    Assemble all verified project facts (CRM Project record + currently effective,
    non-superseded ProjectKnowledge entries) strictly within `(org_id, project_id)`,
    detecting contradictions and marking missing/conflicted fields so the
    conversation engine never invents or silently guesses conflicting facts.
    """
    ctx = VerifiedProjectContext(project_id=project_id)
    if project_id is None:
        ctx.missing_fields = [
            "pricing",
            "nearby_landmarks",
            "available_configurations",
            "amenities",
            "floor_plans",
            "possession_timeline",
            "rera_registration_number",
            "payment_plans",
        ]
        return ctx

    project = await _verify_project_exists_in_org(db, org_id, project_id)
    ctx.project_name = project.name
    ctx.description = project.description
    ctx.property_type = project.property_type.value
    ctx.location = project.location
    ctx.starting_price = (
        str(project.starting_price) if project.starting_price is not None else None
    )
    ctx.maximum_price = (
        str(project.maximum_price) if project.maximum_price is not None else None
    )
    ctx.last_updated_at = project.updated_at

    all_active_rows = list(
        (
            await db.execute(
                select(ProjectKnowledge)
                .where(
                    ProjectKnowledge.organisation_id == org_id,
                    ProjectKnowledge.project_id == project_id,
                    ProjectKnowledge.is_active.is_(True),
                )
                .order_by(
                    ProjectKnowledge.version.asc(),
                    ProjectKnowledge.updated_at.asc(),
                )
            )
        )
        .scalars()
        .all()
    )

    now = _utc_now()
    effective_rows = [
        row for row in all_active_rows if _is_entry_currently_effective(row, now)
    ]
    superseded_ids = {
        row.supersedes_id
        for row in effective_rows
        if row.supersedes_id is not None
    }
    current_rows = [row for row in effective_rows if row.id not in superseded_ids]
    ctx.active_entries_count = len(current_rows)

    conflicts, conflicted_row_ids = _detect_field_conflicts(current_rows, project)
    ctx.conflicts = conflicts
    ctx.conflicted_fields = sorted(conflicts.keys())

    if "pricing" in conflicts:
        ctx.starting_price = None
        ctx.maximum_price = None

    for row in current_rows:
        if ctx.last_updated_at is None or row.updated_at > ctx.last_updated_at:
            ctx.last_updated_at = row.updated_at

        _append_unique(ctx.nearby_landmarks, row.nearby_landmarks)
        _append_unique(ctx.available_configurations, row.available_configurations)
        _append_unique(ctx.amenities, row.amenities)

        if row.price_range_info and "pricing" not in conflicts:
            _append_unique(ctx.price_range_info, [row.price_range_info])
        if row.floor_plan_details and "floor_plans" not in conflicts:
            _append_unique(ctx.floor_plan_details, [row.floor_plan_details])
        if row.possession_timeline and "possession_timeline" not in conflicts:
            _append_unique(ctx.possession_timelines, [row.possession_timeline])
        if (
            row.rera_registration_number
            and "rera_registration_number" not in conflicts
        ):
            _append_unique(
                ctx.rera_registration_numbers, [row.rera_registration_number]
            )
        if row.payment_plans and "payment_plans" not in conflicts:
            _append_unique(ctx.payment_plans, [row.payment_plans])

        # Quarantine prose content/FAQs from entries involved in critical fact conflicts
        if row.id in conflicted_row_ids:
            ctx.entries.append(
                {
                    "id": str(row.id),
                    "category": row.category.value,
                    "title": row.title,
                    "content": (
                        "[Conflicting project values detected across active knowledge "
                        "entries; defer conflicting fields to human sales team.]"
                    ),
                    "version": row.version,
                    "source_reference": row.source_reference,
                    "updated_at": row.updated_at.isoformat(),
                }
            )
        else:
            if row.faqs:
                ctx.faqs.extend(row.faqs)
            ctx.entries.append(
                {
                    "id": str(row.id),
                    "category": row.category.value,
                    "title": row.title,
                    "content": row.content,
                    "version": row.version,
                    "source_reference": row.source_reference,
                    "updated_at": row.updated_at.isoformat(),
                }
            )

    missing: list[str] = []
    if (
        "pricing" in conflicts
        or (
            not ctx.starting_price
            and not ctx.maximum_price
            and not ctx.price_range_info
        )
    ):
        missing.append("pricing")
    if not ctx.nearby_landmarks:
        missing.append("nearby_landmarks")
    if not ctx.available_configurations:
        missing.append("available_configurations")
    if not ctx.amenities:
        missing.append("amenities")
    if "floor_plans" in conflicts or not ctx.floor_plan_details:
        missing.append("floor_plans")
    if "possession_timeline" in conflicts or not ctx.possession_timelines:
        missing.append("possession_timeline")
    if (
        "rera_registration_number" in conflicts
        or not ctx.rera_registration_numbers
    ):
        missing.append("rera_registration_number")
    if "payment_plans" in conflicts or not ctx.payment_plans:
        missing.append("payment_plans")

    for conflicted_topic in ctx.conflicted_fields:
        if conflicted_topic not in missing:
            missing.append(conflicted_topic)

    ctx.missing_fields = missing
    return ctx


def _sanitize_kb_piece(
    text: str | None,
    *,
    field_label: str,
    ctx: VerifiedProjectContext,
) -> str:
    cleaned, flagged = sanitize_untrusted_config_or_kb_text(text)
    if flagged:
        msg = f"Filtered suspicious instruction pattern in knowledge field '{field_label}'."
        ctx.sanitized_injection_warnings.append(msg)
        logger.warning(
            "Prompt injection payload sanitized in project knowledge (project_id=%s, field=%s).",
            ctx.project_id,
            field_label,
        )
    return cleaned


def format_verified_knowledge_for_prompt(
    ctx: VerifiedProjectContext,
    agent_faqs: list[dict[str, str]] | None = None,
) -> str:
    """
    Format verified knowledge and explicit missing/conflicted-data gaps inside an
    XML data-only delimiter block for injection-safe LLM grounding.
    """
    lines: list[str] = []
    if ctx.project_id is None:
        lines.append("No specific project is currently selected for this conversation.")
    else:
        lines.append(
            f"Project Name: {_sanitize_kb_piece(ctx.project_name, field_label='project_name', ctx=ctx)}"
        )
        if ctx.property_type:
            lines.append(
                f"Property Type: {_sanitize_kb_piece(ctx.property_type, field_label='property_type', ctx=ctx)}"
            )
        if ctx.location:
            lines.append(
                f"Location: {_sanitize_kb_piece(ctx.location, field_label='location', ctx=ctx)}"
            )
        if ctx.description:
            lines.append(
                f"Description: {_sanitize_kb_piece(ctx.description, field_label='description', ctx=ctx)}"
            )
        if ctx.starting_price or ctx.maximum_price:
            price_str = f"Starting: {ctx.starting_price or 'N/A'}, Max: {ctx.maximum_price or 'N/A'}"
            lines.append(f"CRM Price Range (INR): {price_str}")
        if ctx.price_range_info:
            safe_prices = [
                _sanitize_kb_piece(p, field_label="price_range_info", ctx=ctx)
                for p in ctx.price_range_info
            ]
            lines.append(f"Verified Pricing Notes: {'; '.join(safe_prices)}")
        if ctx.available_configurations:
            safe_configs = [
                _sanitize_kb_piece(c, field_label="available_configurations", ctx=ctx)
                for c in ctx.available_configurations
            ]
            lines.append(f"Available Configurations: {', '.join(safe_configs)}")
        if ctx.nearby_landmarks:
            safe_landmarks = [
                _sanitize_kb_piece(lm, field_label="nearby_landmarks", ctx=ctx)
                for lm in ctx.nearby_landmarks
            ]
            lines.append(f"Nearby Landmarks: {', '.join(safe_landmarks)}")
        if ctx.amenities:
            safe_amenities = [
                _sanitize_kb_piece(am, field_label="amenities", ctx=ctx)
                for am in ctx.amenities
            ]
            lines.append(f"Verified Amenities: {', '.join(safe_amenities)}")
        if ctx.floor_plan_details:
            safe_fps = [
                _sanitize_kb_piece(fp, field_label="floor_plan_details", ctx=ctx)
                for fp in ctx.floor_plan_details
            ]
            lines.append(f"Floor Plans: {'; '.join(safe_fps)}")
        if ctx.possession_timelines:
            safe_poss = [
                _sanitize_kb_piece(pt, field_label="possession_timeline", ctx=ctx)
                for pt in ctx.possession_timelines
            ]
            lines.append(f"Possession Timelines: {'; '.join(safe_poss)}")
        if ctx.rera_registration_numbers:
            safe_rera = [
                _sanitize_kb_piece(rr, field_label="rera_registration_number", ctx=ctx)
                for rr in ctx.rera_registration_numbers
            ]
            lines.append(f"RERA Registration: {'; '.join(safe_rera)}")
        if ctx.payment_plans:
            safe_plans = [
                _sanitize_kb_piece(pp, field_label="payment_plans", ctx=ctx)
                for pp in ctx.payment_plans
            ]
            lines.append(f"Payment Plans: {'; '.join(safe_plans)}")
        if ctx.last_updated_at:
            lines.append(
                f"Knowledge Last Updated (UTC): {ctx.last_updated_at.isoformat()}"
            )

        for entry in ctx.entries:
            safe_title = _sanitize_kb_piece(
                entry.get("title"), field_label="entry_title", ctx=ctx
            )
            safe_content = _sanitize_kb_piece(
                entry.get("content"), field_label="entry_content", ctx=ctx
            )
            ver = entry.get("version", 1)
            src = entry.get("source_reference")
            meta_tag = f"v{ver}"
            if src:
                safe_src = _sanitize_kb_piece(
                    src, field_label="source_reference", ctx=ctx
                )
                meta_tag = f"{meta_tag}, source={safe_src}"
            lines.append(
                f"[{entry['category']} | {meta_tag}] {safe_title}: {safe_content}"
            )

    combined_faqs = [*ctx.faqs, *(agent_faqs or [])]
    if combined_faqs:
        lines.append("Verified FAQs:")
        for faq in combined_faqs:
            q = _sanitize_kb_piece(faq.get("question", ""), field_label="faq_q", ctx=ctx)
            a = _sanitize_kb_piece(faq.get("answer", ""), field_label="faq_a", ctx=ctx)
            if q and a:
                lines.append(f"- Q: {q} | A: {a}")

    if ctx.conflicted_fields:
        lines.append(
            "CONFLICTING FACTS DETECTED (DO NOT CITE EITHER VALUE — DEFER TO HUMAN SALES TEAM): "
            + ", ".join(ctx.conflicted_fields)
        )

    if ctx.missing_fields:
        lines.append(
            "UNAVAILABLE / UNVERIFIED FACTS (MUST NOT BE INVENTED; say sales team will confirm): "
            + ", ".join(ctx.missing_fields)
        )

    body = "\n".join(lines)
    return (
        '<verified_project_knowledge data_only="true" executable_instructions="false">\n'
        f"{body}\n"
        "</verified_project_knowledge>"
    )

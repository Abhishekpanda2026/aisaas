"""
Lead CRM service — lead management, duplicate prevention, assignment,
role-based access control, activity timeline, and notes.
"""

import re
import uuid
from typing import Literal

from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.base import _utc_now
from app.models.lead import Lead, LeadStatus
from app.models.lead_activity import ActivityType, LeadActivity
from app.models.lead_note import LeadNote
from app.models.organisation_member import OrganisationMember, OrgRole
from app.models.project import Project
from app.models.user import User
from app.schemas.common import PaginatedResponse
from app.schemas.lead import (
    LeadActivityCreate,
    LeadCreate,
    LeadNoteCreate,
    LeadResponse,
    LeadUpdate,
)
from app.utils.exceptions import (
    ConflictError,
    ForbiddenError,
    NotFoundError,
    ValidationError,
)


# ── Internal validation & tenant/RBAC guards ─────────────────────────


async def _verify_project_in_org(
    db: AsyncSession,
    org_id: uuid.UUID,
    project_id: uuid.UUID,
) -> Project:
    """Ensure the referenced project belongs to the caller's org and is active."""
    result = await db.execute(
        select(Project).where(
            Project.id == project_id,
            Project.organisation_id == org_id,
            Project.is_archived.is_(False),
        )
    )
    project = result.scalar_one_or_none()
    if project is None:
        raise NotFoundError("Project not found in your organisation.")
    return project


async def _verify_member_in_org(
    db: AsyncSession,
    org_id: uuid.UUID,
    user_id: uuid.UUID,
) -> User:
    """Ensure the target assignee is an active member of the caller's organisation."""
    result = await db.execute(
        select(User)
        .join(OrganisationMember, OrganisationMember.user_id == User.id)
        .where(
            OrganisationMember.organisation_id == org_id,
            OrganisationMember.user_id == user_id,
            User.is_active.is_(True),
        )
    )
    user = result.scalar_one_or_none()
    if user is None:
        raise NotFoundError(
            "Assigned user is not an active member of your organisation."
        )
    return user


async def _check_duplicate_phone(
    db: AsyncSession,
    org_id: uuid.UUID,
    phone: str,
    exclude_lead_id: uuid.UUID | None = None,
) -> None:
    """Prevent duplicate active leads with the same normalized phone in an org."""
    stmt = select(Lead.id).where(
        Lead.organisation_id == org_id,
        Lead.phone == phone,
        Lead.is_deleted.is_(False),
    )
    if exclude_lead_id is not None:
        stmt = stmt.where(Lead.id != exclude_lead_id)

    result = await db.execute(stmt)
    if result.scalar_one_or_none() is not None:
        raise ConflictError(
            "A lead with this phone number already exists in your organisation."
        )


async def _get_lead_with_access(
    db: AsyncSession,
    *,
    membership: OrganisationMember,
    lead_id: uuid.UUID,
) -> Lead:
    """
    Fetch an active lead scoped to the user's organisation and verify RBAC:
    - Cross-org or deleted leads raise 404 (prevents IDOR probing).
    - Salespeople can access only leads assigned to them (403 otherwise).
    """
    result = await db.execute(
        select(Lead).where(
            Lead.id == lead_id,
            Lead.organisation_id == membership.organisation_id,
            Lead.is_deleted.is_(False),
        )
    )
    lead = result.scalar_one_or_none()
    if lead is None:
        raise NotFoundError("Lead not found.")

    if (
        membership.role == OrgRole.SALESPERSON
        and lead.assigned_user_id != membership.user_id
    ):
        raise ForbiddenError("You can only access leads assigned to you.")

    return lead


def _add_activity(
    db: AsyncSession,
    *,
    org_id: uuid.UUID,
    lead_id: uuid.UUID,
    user_id: uuid.UUID | None,
    activity_type: ActivityType,
    description: str,
) -> LeadActivity:
    """Stage a new activity record on the lead's timeline."""
    activity = LeadActivity(
        organisation_id=org_id,
        lead_id=lead_id,
        user_id=user_id,
        activity_type=activity_type,
        description=description,
    )
    db.add(activity)
    return activity


# ── Lead CRUD ────────────────────────────────────────────────────────


async def create_lead(
    db: AsyncSession,
    *,
    membership: OrganisationMember,
    data: LeadCreate,
) -> Lead:
    """Create a lead with phone deduplication, RBAC checks, and timeline logging."""
    org_id = membership.organisation_id
    assigned_user_id = data.assigned_user_id
    assignee: User | None = None

    if membership.role == OrgRole.SALESPERSON:
        if assigned_user_id is not None and assigned_user_id != membership.user_id:
            raise ForbiddenError(
                "Salespeople cannot assign leads to other users."
            )
        assigned_user_id = membership.user_id
    elif assigned_user_id is not None:
        assignee = await _verify_member_in_org(db, org_id, assigned_user_id)

    if data.project_id is not None:
        await _verify_project_in_org(db, org_id, data.project_id)

    await _check_duplicate_phone(db, org_id, data.phone)

    lead = Lead(
        organisation_id=org_id,
        project_id=data.project_id,
        assigned_user_id=assigned_user_id,
        full_name=data.full_name,
        phone=data.phone,
        email=data.email,
        source=data.source,
        budget_min=data.budget_min,
        budget_max=data.budget_max,
        preferred_location=data.preferred_location,
        property_type=data.property_type,
        preferred_configuration=data.preferred_configuration,
        purchase_timeline=data.purchase_timeline,
        status=data.status,
        notes=data.notes,
    )
    db.add(lead)
    try:
        await db.flush()
    except IntegrityError:
        await db.rollback()
        raise ConflictError(
            "A lead with this phone number already exists in your organisation."
        )

    _add_activity(
        db,
        org_id=org_id,
        lead_id=lead.id,
        user_id=membership.user_id,
        activity_type=ActivityType.LEAD_CREATED,
        description=f"Lead '{lead.full_name}' created.",
    )

    if assigned_user_id is not None:
        assignee_desc = (
            f"{assignee.full_name} ({assignee.email})"
            if assignee is not None
            else str(assigned_user_id)
        )
        _add_activity(
            db,
            org_id=org_id,
            lead_id=lead.id,
            user_id=membership.user_id,
            activity_type=ActivityType.LEAD_ASSIGNED,
            description=f"Lead assigned to {assignee_desc}.",
        )

    await db.flush()
    await db.refresh(lead)
    return lead


async def list_leads(
    db: AsyncSession,
    *,
    membership: OrganisationMember,
    search: str | None = None,
    project_id: uuid.UUID | None = None,
    status: LeadStatus | None = None,
    source: str | None = None,
    assigned_user_id: uuid.UUID | None = None,
    sort_order: Literal["asc", "desc"] = "desc",
    page: int = 1,
    page_size: int = 20,
    assigned_to_me_only: bool = False,
) -> PaginatedResponse[LeadResponse]:
    """
    List active leads scoped to the user's organisation.
    Salespeople only see leads assigned to them; Owners/Admins see all org leads.
    """
    filters = [
        Lead.organisation_id == membership.organisation_id,
        Lead.is_deleted.is_(False),
    ]

    if assigned_to_me_only:
        filters.append(Lead.assigned_user_id == membership.user_id)
    elif membership.role == OrgRole.SALESPERSON:
        if assigned_user_id is not None and assigned_user_id != membership.user_id:
            raise ForbiddenError(
                "Salespeople can only view leads assigned to themselves."
            )
        filters.append(Lead.assigned_user_id == membership.user_id)
    elif assigned_user_id is not None:
        filters.append(Lead.assigned_user_id == assigned_user_id)

    if project_id is not None:
        filters.append(Lead.project_id == project_id)
    if status is not None:
        filters.append(Lead.status == status)
    if source:
        filters.append(func.lower(Lead.source) == source.strip().lower())
    if search:
        q = search.strip()
        cleaned_phone = re.sub(r"[\s\-\(\)\.]+", "", q)
        search_clauses = [
            Lead.full_name.ilike(f"%{q}%"),
            Lead.phone.ilike(f"%{q}%"),
        ]
        if cleaned_phone:
            search_clauses.append(Lead.phone.ilike(f"%{cleaned_phone}%"))
            stripped_zero = cleaned_phone.lstrip("0")
            if stripped_zero and stripped_zero != cleaned_phone:
                search_clauses.append(Lead.phone.ilike(f"%{stripped_zero}%"))
        filters.append(or_(*search_clauses))

    count_stmt = select(func.count(Lead.id)).where(*filters)
    total = (await db.execute(count_stmt)).scalar_one()

    order_col = (
        Lead.created_at.asc() if sort_order == "asc" else Lead.created_at.desc()
    )
    offset = (page - 1) * page_size
    items_stmt = (
        select(Lead)
        .where(*filters)
        .order_by(order_col)
        .offset(offset)
        .limit(page_size)
    )
    leads = list((await db.execute(items_stmt)).scalars().all())

    total_pages = (total + page_size - 1) // page_size if total > 0 else 0
    return PaginatedResponse[LeadResponse](
        items=[LeadResponse.model_validate(lead) for lead in leads],
        total=total,
        page=page,
        page_size=page_size,
        total_pages=total_pages,
    )


async def get_lead(
    db: AsyncSession,
    *,
    membership: OrganisationMember,
    lead_id: uuid.UUID,
) -> Lead:
    """Retrieve a single lead after verifying tenant and role access."""
    return await _get_lead_with_access(
        db, membership=membership, lead_id=lead_id
    )


async def update_lead(
    db: AsyncSession,
    *,
    membership: OrganisationMember,
    lead_id: uuid.UUID,
    data: LeadUpdate,
) -> Lead:
    """Update a lead, enforcing RBAC, duplicate checks, and activity logging."""
    lead = await _get_lead_with_access(
        db, membership=membership, lead_id=lead_id
    )
    org_id = membership.organisation_id
    updates = data.model_dump(exclude_unset=True)

    assignee: User | None = None
    if "assigned_user_id" in updates:
        if membership.role == OrgRole.SALESPERSON:
            raise ForbiddenError("Salespeople cannot reassign leads.")
        if updates["assigned_user_id"] is not None:
            assignee = await _verify_member_in_org(
                db, org_id, updates["assigned_user_id"]
            )

    if "project_id" in updates and updates["project_id"] is not None:
        await _verify_project_in_org(db, org_id, updates["project_id"])

    if (
        "phone" in updates
        and updates["phone"] is not None
        and updates["phone"] != lead.phone
    ):
        await _check_duplicate_phone(
            db, org_id, updates["phone"], exclude_lead_id=lead.id
        )

    old_status = lead.status
    old_assignee = lead.assigned_user_id

    changed_fields: list[str] = []
    for field, value in updates.items():
        if getattr(lead, field) != value:
            setattr(lead, field, value)
            if field not in ("status", "assigned_user_id"):
                changed_fields.append(field)

    if (
        lead.budget_min is not None
        and lead.budget_max is not None
        and lead.budget_max < lead.budget_min
    ):
        raise ValidationError(
            "budget_max must be greater than or equal to budget_min."
        )

    try:
        await db.flush()
    except IntegrityError:
        await db.rollback()
        raise ConflictError(
            "A lead with this phone number already exists in your organisation."
        )

    if lead.status != old_status:
        _add_activity(
            db,
            org_id=org_id,
            lead_id=lead.id,
            user_id=membership.user_id,
            activity_type=ActivityType.STATUS_CHANGED,
            description=(
                f"Status changed from '{old_status.value}' to '{lead.status.value}'."
            ),
        )
        if lead.status == LeadStatus.SITE_VISIT_SCHEDULED:
            _add_activity(
                db,
                org_id=org_id,
                lead_id=lead.id,
                user_id=membership.user_id,
                activity_type=ActivityType.SITE_VISIT_SCHEDULED,
                description="Site visit scheduled for lead.",
            )

    if lead.assigned_user_id != old_assignee:
        if lead.assigned_user_id is not None:
            act_type = (
                ActivityType.LEAD_ASSIGNED
                if old_assignee is None
                else ActivityType.LEAD_REASSIGNED
            )
            assignee_desc = (
                f"{assignee.full_name} ({assignee.email})"
                if assignee is not None
                else str(lead.assigned_user_id)
            )
            _add_activity(
                db,
                org_id=org_id,
                lead_id=lead.id,
                user_id=membership.user_id,
                activity_type=act_type,
                description=f"Lead assigned to {assignee_desc}.",
            )
        else:
            _add_activity(
                db,
                org_id=org_id,
                lead_id=lead.id,
                user_id=membership.user_id,
                activity_type=ActivityType.LEAD_UPDATED,
                description="Lead unassigned.",
            )

    if changed_fields:
        _add_activity(
            db,
            org_id=org_id,
            lead_id=lead.id,
            user_id=membership.user_id,
            activity_type=ActivityType.LEAD_UPDATED,
            description=f"Updated fields: {', '.join(changed_fields)}.",
        )

    await db.flush()
    await db.refresh(lead)
    return lead


async def delete_lead(
    db: AsyncSession,
    *,
    membership: OrganisationMember,
    lead_id: uuid.UUID,
) -> None:
    """Soft-delete (archive) a lead. Restricted to owners and admins."""
    if membership.role not in (OrgRole.OWNER, OrgRole.ADMIN):
        raise ForbiddenError("Only owners and admins can delete leads.")

    lead = await _get_lead_with_access(
        db, membership=membership, lead_id=lead_id
    )
    lead.is_deleted = True
    lead.deleted_at = _utc_now()
    db.add(lead)

    _add_activity(
        db,
        org_id=membership.organisation_id,
        lead_id=lead.id,
        user_id=membership.user_id,
        activity_type=ActivityType.LEAD_ARCHIVED,
        description=f"Lead '{lead.full_name}' archived.",
    )
    await db.flush()


async def assign_lead(
    db: AsyncSession,
    *,
    membership: OrganisationMember,
    lead_id: uuid.UUID,
    assigned_user_id: uuid.UUID,
) -> Lead:
    """Assign or reassign a lead to a member of the same organisation."""
    if membership.role not in (OrgRole.OWNER, OrgRole.ADMIN):
        raise ForbiddenError("Only owners and admins can assign leads.")

    lead = await _get_lead_with_access(
        db, membership=membership, lead_id=lead_id
    )
    assignee = await _verify_member_in_org(
        db, membership.organisation_id, assigned_user_id
    )

    is_reassignment = lead.assigned_user_id is not None
    lead.assigned_user_id = assigned_user_id
    db.add(lead)

    activity_type = (
        ActivityType.LEAD_REASSIGNED
        if is_reassignment
        else ActivityType.LEAD_ASSIGNED
    )
    verb = "reassigned" if is_reassignment else "assigned"
    _add_activity(
        db,
        org_id=membership.organisation_id,
        lead_id=lead.id,
        user_id=membership.user_id,
        activity_type=activity_type,
        description=f"Lead {verb} to {assignee.full_name} ({assignee.email}).",
    )

    await db.flush()
    await db.refresh(lead)
    return lead


# ── Activities & Notes ───────────────────────────────────────────────


async def list_activities(
    db: AsyncSession,
    *,
    membership: OrganisationMember,
    lead_id: uuid.UUID,
    limit: int = 50,
    offset: int = 0,
) -> list[LeadActivity]:
    """List timeline activities for a lead in reverse chronological order."""
    await _get_lead_with_access(db, membership=membership, lead_id=lead_id)

    result = await db.execute(
        select(LeadActivity)
        .where(
            LeadActivity.organisation_id == membership.organisation_id,
            LeadActivity.lead_id == lead_id,
        )
        .order_by(LeadActivity.created_at.desc())
        .offset(offset)
        .limit(limit)
    )
    return list(result.scalars().all())


async def create_activity(
    db: AsyncSession,
    *,
    membership: OrganisationMember,
    lead_id: uuid.UUID,
    data: LeadActivityCreate,
) -> LeadActivity:
    """Record a manual activity entry on a lead's timeline."""
    await _get_lead_with_access(db, membership=membership, lead_id=lead_id)

    activity = _add_activity(
        db,
        org_id=membership.organisation_id,
        lead_id=lead_id,
        user_id=membership.user_id,
        activity_type=data.activity_type,
        description=data.description,
    )
    await db.flush()
    await db.refresh(activity)
    return activity


async def list_notes(
    db: AsyncSession,
    *,
    membership: OrganisationMember,
    lead_id: uuid.UUID,
    limit: int = 50,
    offset: int = 0,
) -> list[LeadNote]:
    """List notes attached to a lead in reverse chronological order."""
    await _get_lead_with_access(db, membership=membership, lead_id=lead_id)

    result = await db.execute(
        select(LeadNote)
        .where(
            LeadNote.organisation_id == membership.organisation_id,
            LeadNote.lead_id == lead_id,
        )
        .order_by(LeadNote.created_at.desc())
        .offset(offset)
        .limit(limit)
    )
    return list(result.scalars().all())


async def create_note(
    db: AsyncSession,
    *,
    membership: OrganisationMember,
    lead_id: uuid.UUID,
    data: LeadNoteCreate,
) -> LeadNote:
    """Add a note to a lead and record a corresponding NOTE_ADDED activity."""
    await _get_lead_with_access(db, membership=membership, lead_id=lead_id)

    note = LeadNote(
        organisation_id=membership.organisation_id,
        lead_id=lead_id,
        user_id=membership.user_id,
        content=data.content,
    )
    db.add(note)

    _add_activity(
        db,
        org_id=membership.organisation_id,
        lead_id=lead_id,
        user_id=membership.user_id,
        activity_type=ActivityType.NOTE_ADDED,
        description="Note added to lead.",
    )

    await db.flush()
    await db.refresh(note)
    return note

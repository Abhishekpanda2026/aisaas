"""
Model registry — import all models here so Alembic and Base.metadata
can discover them.
"""

from app.models.agent_config import AgentConfig
from app.models.base import Base
from app.models.conversation import (
    Conversation,
    ConversationMessage,
    ConversationStatus,
    MessageRole,
)
from app.models.conversation_summary import ConversationSummary
from app.models.human_handoff import (
    HandoffStatus,
    HandoffTriggerReason,
    HumanHandoff,
)
from app.models.lead import Lead, LeadStatus
from app.models.lead_activity import ActivityType, LeadActivity
from app.models.lead_note import LeadNote
from app.models.organisation import Organisation
from app.models.organisation_member import OrganisationMember, OrgRole
from app.models.project import Project, ProjectStatus, PropertyType
from app.models.project_knowledge import KnowledgeCategory, ProjectKnowledge
from app.models.qualification import (
    InterestLevel,
    LeadQualification,
    PurchasePurpose,
    QualificationCategory,
)
from app.models.refresh_token_session import RefreshTokenSession
from app.models.user import User

__all__ = [
    "ActivityType",
    "AgentConfig",
    "Base",
    "Conversation",
    "ConversationMessage",
    "ConversationStatus",
    "ConversationSummary",
    "HandoffStatus",
    "HandoffTriggerReason",
    "HumanHandoff",
    "InterestLevel",
    "KnowledgeCategory",
    "Lead",
    "LeadActivity",
    "LeadNote",
    "LeadQualification",
    "LeadStatus",
    "MessageRole",
    "Organisation",
    "OrganisationMember",
    "OrgRole",
    "Project",
    "ProjectKnowledge",
    "ProjectStatus",
    "PropertyType",
    "PurchasePurpose",
    "QualificationCategory",
    "RefreshTokenSession",
    "User",
]

from datetime import datetime
from typing import List, Literal, Optional
import uuid
from pydantic import BaseModel, ConfigDict, Field
from app.models.document import ProcessingStatus


# =============================================================================
# 1. Strict IEEE SRS / SOW Structured Output Schemas (Gemini + Validation)
# =============================================================================

class FunctionalRequirement(BaseModel):
    """Single testable functional requirement extracted from an RFP/SRS."""
    id: str = Field(..., description="Unique identifier, e.g., FR-001")
    title: str = Field(..., min_length=3, max_length=200)
    description: str = Field(..., min_length=10)
    priority: Literal["MUST", "SHOULD", "COULD"] = "MUST"
    acceptance_criteria: List[str] = Field(default_factory=list)


class NonFunctionalRequirement(BaseModel):
    """Quality attribute or operational constraint (latency, security, SLA)."""
    id: str = Field(..., description="Unique identifier, e.g., NFR-001")
    category: Literal[
        "PERFORMANCE",
        "SECURITY",
        "SCALABILITY",
        "COMPLIANCE",
        "AVAILABILITY",
        "USABILITY",
    ]
    description: str = Field(..., min_length=10)
    target_metric: Optional[str] = Field(
        default=None,
        description="Measurable target, e.g., p95 < 200ms or 99.9% uptime",
    )


class RiskFlag(BaseModel):
    """Ambiguity, missing edge case, or scope-creep trap detected by Risk Auditor."""
    id: str = Field(..., description="Unique identifier, e.g., RISK-001")
    severity: Literal["HIGH", "MEDIUM", "LOW"]
    category: Literal["AMBIGUITY", "SCOPE_CREEP", "MISSING_EDGE_CASE", "DEPENDENCY"]
    description: str = Field(..., min_length=10)
    mitigation_question: str = Field(
        ...,
        description="Clarifying question the agency should ask the client before signing SOW",
    )


class EffortLineItem(BaseModel):
    """Work-breakdown item anchored to historical agency RAG benchmarks."""
    module: str = Field(..., min_length=2)
    role: str = Field(..., description="e.g., Senior Backend Engineer, UI/UX Designer")
    estimated_hours: float = Field(..., gt=0)
    hourly_rate: float = Field(..., gt=0)
    subtotal_cost: float = Field(..., ge=0)
    rationale: str = Field(..., min_length=5)


class CompiledSpecSchema(BaseModel):
    """
    Canonical IEEE-style SRS / Statement of Work JSON contract.
    Enforced by Pydantic v2 at the end of the LangGraph pipeline.
    """
    project_title: str = Field(..., min_length=3, max_length=255)
    executive_summary: str = Field(..., min_length=20)
    functional_requirements: List[FunctionalRequirement] = Field(default_factory=list)
    non_functional_requirements: List[NonFunctionalRequirement] = Field(default_factory=list)
    risk_flags: List[RiskFlag] = Field(default_factory=list)
    effort_breakdown: List[EffortLineItem] = Field(default_factory=list)
    total_estimated_hours: float = Field(..., ge=0)
    total_estimated_cost: float = Field(..., ge=0)
    assumptions: List[str] = Field(default_factory=list)
    out_of_scope: List[str] = Field(default_factory=list)


# =============================================================================
# 2. FastAPI Request / Response Schemas
# =============================================================================

class WorkspaceCreate(BaseModel):
    name: str = Field(..., min_length=2, max_length=255)
    slug: str = Field(..., min_length=2, max_length=255, pattern=r"^[a-z0-9-]+$")
    default_hourly_rate: float = Field(default=150.0, gt=0)


class WorkspaceRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    slug: str
    default_hourly_rate: float
    created_at: datetime
    updated_at: datetime


class GeneratedSpecRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    document_id: uuid.UUID
    version: int
    title: str
    spec_json: CompiledSpecSchema
    markdown_content: str
    total_estimated_hours: Optional[float] = None
    total_estimated_cost: Optional[float] = None
    validation_passed: bool
    retry_count: int
    created_at: datetime
    updated_at: datetime


class DocumentRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    workspace_id: uuid.UUID
    filename: str
    file_size_bytes: int
    mime_type: str
    page_count: Optional[int] = None
    status: ProcessingStatus
    error_message: Optional[str] = None
    created_at: datetime
    updated_at: datetime


class DocumentDetailRead(DocumentRead):
    """Extended document response including metadata and compiled specs."""
    metadata_json: Optional[dict] = None
    generated_specs: List[GeneratedSpecRead] = Field(default_factory=list)


class DocumentStatusEvent(BaseModel):
    """Payload emitted over Server-Sent Events (SSE) as state transitions occur."""
    document_id: uuid.UUID
    status: ProcessingStatus
    error_message: Optional[str] = None
    updated_at: datetime

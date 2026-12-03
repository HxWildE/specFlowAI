from typing import TYPE_CHECKING, Optional
import uuid
from sqlalchemy import Boolean, Float, ForeignKey, Integer, String, Text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.db.base import Base, TimestampMixin

if TYPE_CHECKING:
    from app.models.document import Document


class GeneratedSpec(Base, TimestampMixin):
    """
    Stores the compiled IEEE-style SRS / SOW produced by the LangGraph pipeline.
    Persists both strict Pydantic-validated JSON and rendered Markdown.
    """
    __tablename__ = "generated_specs"

    document_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("documents.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    title: Mapped[str] = mapped_column(String(255), nullable=False)

    # Structured output from LangGraph spec_compiler (requirements, risks, estimates)
    spec_json: Mapped[dict] = mapped_column(JSONB, nullable=False)
    markdown_content: Mapped[str] = mapped_column(Text, nullable=False)

    # Roll-up summary metrics for quick list/dashboard rendering
    total_estimated_hours: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    total_estimated_cost: Mapped[Optional[float]] = mapped_column(Float, nullable=True)

    # LangGraph self-critique & validation audit metadata
    validation_passed: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    retry_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    # Relationships
    document: Mapped["Document"] = relationship("Document", back_populates="generated_specs")

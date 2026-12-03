import enum
from typing import TYPE_CHECKING, Optional
import uuid
from pgvector.sqlalchemy import Vector
from sqlalchemy import Enum, ForeignKey, Index, Integer, String, Text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.db.base import Base, TimestampMixin

if TYPE_CHECKING:
    from app.models.document import Document
    from app.models.workspace import Workspace


class ChunkSourceType(str, enum.Enum):
    """Distinguishes uploaded RFP sections from historical agency RAG benchmarks."""
    RFP_CHUNK = "RFP_CHUNK"
    HISTORICAL_BENCHMARK = "HISTORICAL_BENCHMARK"
    RATE_CARD = "RATE_CARD"


class KnowledgeChunk(Base, TimestampMixin):
    """
    Stores chunked text and its 768-dim Gemini embedding (text-embedding-004)
    in PostgreSQL via pgvector, indexed with HNSW for fast cosine similarity search.
    """
    __tablename__ = "knowledge_chunks"

    workspace_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("workspaces.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    # Nullable so standalone agency benchmarks/rate cards can exist without an RFP document
    document_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("documents.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )

    source_type: Mapped[ChunkSourceType] = mapped_column(
        Enum(ChunkSourceType, name="chunk_source_type_enum", create_type=True),
        default=ChunkSourceType.RFP_CHUNK,
        nullable=False,
        index=True,
    )

    section_title: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    chunk_index: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    metadata_json: Mapped[Optional[dict]] = mapped_column(JSONB, nullable=True)

    # 768 dimensions matching Google Gemini text-embedding-004
    embedding: Mapped[list[float]] = mapped_column(Vector(768), nullable=False)

    # Relationships
    workspace: Mapped["Workspace"] = relationship("Workspace", back_populates="knowledge_chunks")
    document: Mapped[Optional["Document"]] = relationship("Document", back_populates="knowledge_chunks")

    __table_args__ = (
        Index(
            "ix_knowledge_chunks_embedding_hnsw",
            "embedding",
            postgresql_using="hnsw",
            postgresql_with={"m": 16, "ef_construction": 64},
            postgresql_ops={"embedding": "vector_cosine_ops"},
        ),
    )

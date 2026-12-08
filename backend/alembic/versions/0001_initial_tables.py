"""Initial tables for chats, usage, and knowledge_documents.

Revision ID: 0001_initial
Revises:
Create Date: 2026-12-08
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0001_initial"
down_revision: Union[str, Sequence[str], None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "chats",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("session_id", sa.String(length=128), nullable=False),
        sa.Column("prompt", sa.Text(), nullable=False),
        sa.Column("answer", sa.Text(), nullable=False),
        sa.Column("mode", sa.String(length=32), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_chats_id", "chats", ["id"])
    op.create_index("ix_chats_session_id", "chats", ["session_id"])

    op.create_table(
        "usage",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("metric", sa.String(length=64), nullable=False),
        sa.Column("value", sa.Integer(), nullable=False),
        sa.Column("detail", sa.String(length=256), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_usage_id", "usage", ["id"])
    op.create_index("ix_usage_metric", "usage", ["metric"])

    op.create_table(
        "knowledge_documents",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("doc_key", sa.String(length=128), nullable=False, unique=True),
        sa.Column("title", sa.String(length=256), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("source", sa.String(length=256), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_knowledge_documents_id", "knowledge_documents", ["id"])
    op.create_index("ix_knowledge_documents_doc_key", "knowledge_documents", ["doc_key"], unique=True)


def downgrade() -> None:
    op.drop_index("ix_knowledge_documents_doc_key", table_name="knowledge_documents")
    op.drop_index("ix_knowledge_documents_id", table_name="knowledge_documents")
    op.drop_table("knowledge_documents")
    op.drop_index("ix_usage_metric", table_name="usage")
    op.drop_index("ix_usage_id", table_name="usage")
    op.drop_table("usage")
    op.drop_index("ix_chats_session_id", table_name="chats")
    op.drop_index("ix_chats_id", table_name="chats")
    op.drop_table("chats")

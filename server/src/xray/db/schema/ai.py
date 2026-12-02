"""AI Market Analyst (docs/directives/03). Every table is owner-scoped: rows carry `owner_id` and every query in the
analyst module filters by it, so one user's sessions, runs and results are never visible to another.

  analyst_sessions     research session: title + structured state (dataset, product, market type, region, period,
                       sellers) that follow-up questions inherit; soft-deleted
  analyst_turns        one user question or one assistant answer; assistant turns hold the validated blocks
  analysis_runs        one execution of a turn: mode, model, status, timing, token usage, cost, error category
  tool_calls           each tool execution with validated arguments and measured start/end
  analysis_results     the authoritative output of a tool: typed column schema and rows (or an object-store ref);
                       charts, key metrics and exports reference these by result_id, never by copied numbers
  chart_descriptors    versioned chart descriptors (protocol v1) referencing a result and its columns
  evidence_refs        source references attached to a run (dataset, snapshot, observation ids, method, filters)
  analyst_usage_daily  per-user daily token and cost accounting, used to enforce budgets"""

from __future__ import annotations

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    Column,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    Table,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID

from xray.core.schemas import Provenance
from xray.db.metadata import metadata
from xray.db.types import enum_check

RUN_MODES = ("standard", "deep")
RUN_STATUSES = ("queued", "running", "succeeded", "failed", "cancelled")
PROVENANCE_VALUES = tuple(p.value for p in Provenance)

ERROR_CATEGORIES = (
    "provider_unavailable",
    "provider_rate_limited",
    "provider_auth",
    "model_not_found",
    "timeout",
    "budget_exceeded",
    "tool_limit_exceeded",
    "validation_failed",
    "tool_failed",
    "cancelled",
    "refusal",  # the model declined (stop_reason refusal)
    "context_window",  # the request did not fit the model context window
    "internal",
)

analyst_sessions = Table(
    "analyst_sessions",
    metadata,
    Column("id", UUID(as_uuid=True), primary_key=True),
    Column("owner_id", UUID(as_uuid=True), ForeignKey("iam.users.id"), nullable=False),
    Column("title", Text, nullable=False),
    # SessionState (xray.contracts.analyst): dataset_id, product_keys, market_type, region_ids, period, sellers, ...
    Column("state", JSONB, nullable=False, server_default=text("'{}'::jsonb")),
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    Column("updated_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    Column("deleted_at", DateTime(timezone=True)),
    Index("ix_analyst_sessions_owner_id_updated_at", "owner_id", "updated_at"),
    schema="ai",
)

analyst_turns = Table(
    "analyst_turns",
    metadata,
    Column("id", UUID(as_uuid=True), primary_key=True),
    Column("owner_id", UUID(as_uuid=True), ForeignKey("iam.users.id"), nullable=False),
    Column(
        "session_id",
        UUID(as_uuid=True),
        ForeignKey("ai.analyst_sessions.id", ondelete="CASCADE"),
        nullable=False,
    ),
    Column("seq", Integer, nullable=False),
    Column("role", Text, nullable=False),  # user | assistant
    Column("text", Text),  # the user's question (plain text); assistant turns use blocks
    Column("blocks", JSONB, nullable=False, server_default=text("'[]'::jsonb")),  # validated Block v1 list
    Column(
        "context", JSONB, nullable=False, server_default=text("'{}'::jsonb")
    ),  # chart-point selection, filters
    Column("mode", Text),
    Column("model", Text),
    Column("run_id", UUID(as_uuid=True)),
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    UniqueConstraint("session_id", "seq"),
    CheckConstraint(enum_check("role", ("user", "assistant")), name="role"),
    Index("ix_analyst_turns_owner_id_session_id", "owner_id", "session_id"),
    schema="ai",
)

analysis_runs = Table(
    "analysis_runs",
    metadata,
    Column("id", UUID(as_uuid=True), primary_key=True),
    Column("owner_id", UUID(as_uuid=True), ForeignKey("iam.users.id"), nullable=False),
    Column(
        "session_id",
        UUID(as_uuid=True),
        ForeignKey("ai.analyst_sessions.id", ondelete="CASCADE"),
        nullable=False,
    ),
    Column(
        "turn_id", UUID(as_uuid=True), ForeignKey("ai.analyst_turns.id", ondelete="CASCADE"), nullable=False
    ),
    Column("mode", Text, nullable=False),
    Column("model", Text, nullable=False),
    Column("status", Text, nullable=False),
    Column("started_at", DateTime(timezone=True)),
    Column("first_output_at", DateTime(timezone=True)),  # first validated block pushed to the client
    Column("finished_at", DateTime(timezone=True)),
    Column("cancel_reason", Text),
    Column("tool_call_count", Integer, nullable=False, server_default=text("0")),
    Column("input_tokens", BigInteger, nullable=False, server_default=text("0")),
    Column("output_tokens", BigInteger, nullable=False, server_default=text("0")),
    Column("cache_read_tokens", BigInteger, nullable=False, server_default=text("0")),
    Column("cache_write_tokens", BigInteger, nullable=False, server_default=text("0")),
    Column("estimated_cost_usd", Numeric(12, 6), nullable=False, server_default=text("0")),
    Column("error_category", Text),
    Column("error_detail", Text),  # safe summary; never provider payloads or secrets
    Column("stages", JSONB, nullable=False, server_default=text("'{}'::jsonb")),  # deep mode stage checklist
    Column("snapshot_id", Text),
    Column("request_id", Text),
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    CheckConstraint(enum_check("mode", RUN_MODES), name="mode"),
    CheckConstraint(enum_check("status", RUN_STATUSES), name="status"),
    CheckConstraint(
        f"error_category IS NULL OR {enum_check('error_category', ERROR_CATEGORIES)}", name="error_category"
    ),
    Index("ix_analysis_runs_owner_id_created_at", "owner_id", "created_at"),
    Index("ix_analysis_runs_session_id", "session_id"),
    schema="ai",
)

tool_calls = Table(
    "tool_calls",
    metadata,
    Column("id", UUID(as_uuid=True), primary_key=True),
    Column("owner_id", UUID(as_uuid=True), ForeignKey("iam.users.id"), nullable=False),
    Column(
        "run_id", UUID(as_uuid=True), ForeignKey("ai.analysis_runs.id", ondelete="CASCADE"), nullable=False
    ),
    Column("seq", Integer, nullable=False),
    Column("tool", Text, nullable=False),
    Column("provider_tool_use_id", Text),
    Column("args", JSONB, nullable=False),  # validated arguments only
    Column("status", Text, nullable=False),  # succeeded | failed | rejected | timeout | cancelled
    Column("started_at", DateTime(timezone=True), nullable=False),
    Column("finished_at", DateTime(timezone=True)),
    Column("result_id", UUID(as_uuid=True)),
    Column("error", Text),
    UniqueConstraint("run_id", "seq"),
    CheckConstraint(
        enum_check("status", ("succeeded", "failed", "rejected", "timeout", "cancelled")), name="status"
    ),
    schema="ai",
)

analysis_results = Table(
    "analysis_results",
    metadata,
    Column("id", UUID(as_uuid=True), primary_key=True),  # result_id
    Column("owner_id", UUID(as_uuid=True), ForeignKey("iam.users.id"), nullable=False),
    Column("run_id", UUID(as_uuid=True), ForeignKey("ai.analysis_runs.id", ondelete="CASCADE")),
    Column("tool", Text, nullable=False),
    Column("dataset_id", Text, nullable=False),
    Column("snapshot_id", Text),  # dataset version
    Column("params", JSONB, nullable=False),
    Column("columns", JSONB, nullable=False),  # ResultColumn list: name, type, unit, currency, label, role
    Column("rows", JSONB),  # inline when small
    Column("storage_key", Text),  # object store ref when large
    Column("row_count", Integer, nullable=False),
    Column(
        "facts", JSONB, nullable=False, server_default=text("'{}'::jsonb")
    ),  # named scalar results with units
    Column("source_refs", JSONB, nullable=False, server_default=text("'[]'::jsonb")),
    Column("quality", JSONB, nullable=False, server_default=text("'{}'::jsonb")),
    Column("method", JSONB, nullable=False, server_default=text("'{}'::jsonb")),
    # Since migration 0005 (empty or NULL for results stored before it):
    Column("kind", Text, nullable=False, server_default=text("''")),  # AnalyticResult.kind
    Column("title", Text, nullable=False, server_default=text("''")),  # the table title, or the result title
    Column("table_name", Text),  # ResultTable.name; NULL when the result has no tables
    Column("dataset_label", Text, nullable=False, server_default=text("''")),
    Column("provenance", Text),  # one of the six data classes; the analyst always writes it
    Column("eligibility", JSONB, nullable=False, server_default=text("'{}'::jsonb")),
    Column("tool_call_id", UUID(as_uuid=True), ForeignKey("ai.tool_calls.id", ondelete="CASCADE")),
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    CheckConstraint("rows IS NOT NULL OR storage_key IS NOT NULL", name="has_rows"),
    CheckConstraint(
        f"provenance IS NULL OR {enum_check('provenance', PROVENANCE_VALUES)}", name="provenance"
    ),
    Index("ix_analysis_results_owner_id_run_id", "owner_id", "run_id"),
    schema="ai",
)

chart_descriptors = Table(
    "chart_descriptors",
    metadata,
    Column("id", UUID(as_uuid=True), primary_key=True),  # chart_id
    Column("owner_id", UUID(as_uuid=True), ForeignKey("iam.users.id"), nullable=False),
    Column(
        "run_id", UUID(as_uuid=True), ForeignKey("ai.analysis_runs.id", ondelete="CASCADE"), nullable=False
    ),
    Column("result_id", UUID(as_uuid=True), ForeignKey("ai.analysis_results.id"), nullable=False),
    Column("protocol_version", Text, nullable=False),
    Column("descriptor", JSONB, nullable=False),
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    schema="ai",
)

evidence_refs = Table(
    "evidence_refs",
    metadata,
    Column("id", UUID(as_uuid=True), primary_key=True),
    Column("owner_id", UUID(as_uuid=True), ForeignKey("iam.users.id"), nullable=False),
    Column(
        "run_id", UUID(as_uuid=True), ForeignKey("ai.analysis_runs.id", ondelete="CASCADE"), nullable=False
    ),
    Column("result_id", UUID(as_uuid=True), ForeignKey("ai.analysis_results.id")),
    Column(
        "ref", JSONB, nullable=False
    ),  # SourceRef: dataset, snapshot, observation ids, method, filters, period
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    schema="ai",
)

analyst_usage_daily = Table(
    "analyst_usage_daily",
    metadata,
    Column("owner_id", UUID(as_uuid=True), ForeignKey("iam.users.id"), primary_key=True),
    Column("day", Date, primary_key=True),
    Column("runs", Integer, nullable=False, server_default=text("0")),
    Column("input_tokens", BigInteger, nullable=False, server_default=text("0")),
    Column("output_tokens", BigInteger, nullable=False, server_default=text("0")),
    Column("cache_read_tokens", BigInteger, nullable=False, server_default=text("0")),
    Column("cache_write_tokens", BigInteger, nullable=False, server_default=text("0")),
    Column("estimated_cost_usd", Numeric(12, 6), nullable=False, server_default=text("0")),
    schema="ai",
)

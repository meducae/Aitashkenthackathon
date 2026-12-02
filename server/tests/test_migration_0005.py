"""Migration 0005: notes are append-only, a case has at most one lead, and the new columns exist."""

from __future__ import annotations

from sqlalchemy import text


def test_notes_are_append_only_and_one_lead_per_case(engine) -> None:
    with engine.connect() as conn:
        trigger = (
            conn.execute(
                text(
                    "SELECT tgname FROM pg_trigger WHERE tgrelid = 'inv.notes'::regclass AND NOT tgisinternal"
                )
            )
            .scalars()
            .all()
        )
        index = conn.execute(
            text(
                "SELECT indexdef FROM pg_indexes WHERE schemaname = 'inv' AND indexname = 'uq_case_members_one_lead'"
            )
        ).scalar_one()
    assert "inv_notes_append_only" in trigger
    assert "UNIQUE" in index and "(role = 'lead'::text)" in index


def test_new_columns_exist(engine) -> None:
    expected = {
        ("ai", "analysis_results"): {
            "kind",
            "title",
            "table_name",
            "dataset_label",
            "provenance",
            "eligibility",
            "tool_call_id",
        },
        ("ai", "analyst_usage_daily"): {"cache_write_tokens"},
        ("ana", "dna_profiles"): {"dataset_id"},
        ("ana", "explanation_factors"): {"position"},
    }
    with engine.connect() as conn:
        for (schema, table), columns in expected.items():
            present = set(
                conn.execute(
                    text(
                        "SELECT column_name FROM information_schema.columns WHERE table_schema = :s AND table_name = :t"
                    ),
                    {"s": schema, "t": table},
                ).scalars()
            )
            assert columns <= present, (schema, table, columns - present)

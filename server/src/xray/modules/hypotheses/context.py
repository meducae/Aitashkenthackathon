"""The evaluation context: the as-of view, the event, the event's own observations available by as_of, the active
analyst records and the ownership links frozen for the run."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import pandas as pd

from xray.contracts.hypotheses import MarketEvent
from xray.modules.hypotheses.asof import AsOfView
from xray.modules.hypotheses.evaluators.base import DnaSet, EvalContext, RecordIn
from xray.modules.screening.signals.ownership import build_view as ownership_units
from xray.modules.screening.stats.obs_series import EntityInfo, entities, require_dataset

ROW_COLUMNS = (
    "observation_id, obs_date, entity_id, price_value, unit, price_unit_label, currency, spec_label, data_class,"
    " _file_id AS file_id, reliability_state, promo"
)


def event_rows(view: AsOfView, event: MarketEvent, observation_ids: list[str]) -> pd.DataFrame:
    """The event's full observation set, restricted to rows the as-of view holds (available by as_of)."""
    con = view.con
    con.execute("CREATE OR REPLACE TEMP TABLE event_ids (observation_id VARCHAR PRIMARY KEY)")
    con.executemany("INSERT INTO event_ids VALUES (?)", [[i] for i in observation_ids])
    frame = con.execute(
        f"SELECT {ROW_COLUMNS} FROM obs.price_observations p JOIN event_ids USING (observation_id)"
        " WHERE p.dataset_id = ? ORDER BY obs_date, entity_id, observation_id",
        [event.source_dataset_ids[0]],
    ).df()
    frame["obs_date"] = pd.to_datetime(frame["obs_date"]).dt.date
    return frame


def linked_units(known: dict[str, EntityInfo], links: list[tuple[str, str, str]]) -> dict[str, str]:
    """Entity -> unit id for real-identity entities that the frozen verified links connect (union-find of the
    screening's ownership view, keyed by the owner's or the entity's own INN). Coded or synthetic sellers never match
    a real link, so the registry's classes are not mixed."""
    keys = {
        entity_id: info.owner_id or entity_id
        for entity_id, info in known.items()
        if info.real_identity and not info.is_aggregate
    }
    if not keys or not links:
        return {}
    view = ownership_units(set(keys.values()), links, None)
    return {entity_id: view.unit_of[key] for entity_id, key in keys.items() if key in view.unit_of}


def build_context(
    view: AsOfView,
    event: MarketEvent,
    observation_ids: list[str],
    records: list[RecordIn],
    run_key: str,
    store_explanation: Callable[[Any], str | None] | None = None,
    dna_sets: list[DnaSet] | None = None,
) -> EvalContext:
    con = view.con
    dataset_id = event.source_dataset_ids[0]
    known = entities(con, dataset_id)
    return EvalContext(
        view=view,
        event=event,
        info=require_dataset(con, dataset_id),
        known=known,
        rows=event_rows(view, event, observation_ids),
        records=records,
        as_of=view.as_of,
        run_key=run_key,
        store_explanation=store_explanation,
        linked_units=linked_units(known, list(view.context.extras.get("ownership_links", []))),
        dna_sets=dna_sets or [],
    )

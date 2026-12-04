"""Units of analysis for the exchange detectors: legal entities (INN), merged only by verified ownership.

`ref.ownership_links` (PostgreSQL) holds links created from an authoritative registry or by an analyst with documented
evidence. Sellers connected through any chain of such links (parent, subsidiary, common or beneficial owner) form one
economic unit and get one vote. Similar names, prices or addresses never merge sellers. With no verified link the
sellers' independence is *not verified*, which every result states."""

from __future__ import annotations

import logging
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import date
from typing import Any

from sqlalchemy import func, or_, select
from sqlalchemy.exc import SQLAlchemyError

from xray.db.schema import ref

log = logging.getLogger("xray.screening.ownership")

NOT_VERIFIED = "not_verified"  # no verified link among the units; independence is not established either
RELATED_MERGED = "related_merged"  # verified links found; linked sellers were counted as one unit
LOOKUP_FAILED_UZ = "Egalik aloqalari bazasini tekshirib bo‘lmadi: sotuvchilar mustaqilligi tasdiqlanmagan."


@dataclass(frozen=True)
class OwnershipView:
    links: tuple[tuple[str, str, str], ...]  # (parent_inn, child_inn, kind)
    warning: str | None = None
    unit_of: dict[str, str] = field(default_factory=dict)  # inn -> unit id, only for merged sellers

    def unit(self, inn: str) -> str:
        return self.unit_of.get(inn, inn)

    @property
    def status(self) -> str:
        return RELATED_MERGED if self.unit_of else NOT_VERIFIED

    def members(self, unit: str) -> list[str]:
        merged = sorted(inn for inn, u in self.unit_of.items() if u == unit)
        return merged or [unit]


def links_fingerprint(ctx: Any) -> tuple[Any, ...] | None:
    """What fetch_links reads that is outside the snapshot, as a cache key part: the injected links, or the state of
    ref.ownership_links (rows, the newest creation, the retractions). Links are added and retracted, never edited in
    place. None when it cannot be read; then a caller caches nothing."""
    extras = getattr(ctx, "extras", None)
    if isinstance(extras, dict) and "ownership_links" in extras:
        return ("injected", tuple(sorted(tuple(map(str, x)) for x in extras["ownership_links"])))
    links = ref.ownership_links
    try:
        from xray.core.db import get_engine

        with get_engine().connect() as conn:
            row = conn.execute(
                select(
                    func.count(),
                    func.max(links.c.created_at),
                    func.count(links.c.retracted_at),
                    func.max(links.c.retracted_at),
                )
            ).one()
    except SQLAlchemyError:
        return None
    return ("db", *row)


def fetch_links(
    ctx: Any, period_start: date | None, period_end: date | None
) -> tuple[list[tuple[str, str, str]], str | None]:
    """Verified, non-retracted links valid at any time in the period, as (parent_inn, child_inn, kind).

    Tests and offline tools may inject `ctx.extras["ownership_links"]`. A database failure never invents
    independence: the links are treated as unknown and a warning is returned."""
    extras = getattr(ctx, "extras", None)
    if isinstance(extras, dict) and "ownership_links" in extras:
        return [(str(a), str(b), str(k)) for a, b, k in extras["ownership_links"]], None
    links = ref.ownership_links
    parent = ref.legal_entities.alias("parent")
    child = ref.legal_entities.alias("child")
    query = (
        select(parent.c.tin, child.c.tin, links.c.kind)
        .select_from(
            links.join(parent, parent.c.id == links.c.parent_entity_id).join(
                child, child.c.id == links.c.child_entity_id
            )
        )
        .where(links.c.retracted_at.is_(None), parent.c.tin.is_not(None), child.c.tin.is_not(None))
    )
    if period_end is not None:
        query = query.where(or_(links.c.valid_from.is_(None), links.c.valid_from <= period_end))
    if period_start is not None:
        query = query.where(or_(links.c.valid_to.is_(None), links.c.valid_to >= period_start))
    try:
        from xray.core.db import get_engine

        with get_engine().connect() as conn:
            rows = conn.execute(query).all()
    except SQLAlchemyError:
        log.warning("ownership links lookup failed", exc_info=True)
        return [], LOOKUP_FAILED_UZ
    return [(str(a), str(b), str(k)) for a, b, k in rows], None


def build_view(
    sellers: Iterable[str], links: list[tuple[str, str, str]], warning: str | None
) -> OwnershipView:
    """Union-find over the links; sellers in one component with at least two sellers become one unit whose id is
    their sorted INNs joined by '+'. Intermediate owners that are not sellers only connect components."""
    sellers = set(sellers)
    parent: dict[str, str] = {}

    def find(x: str) -> str:
        parent.setdefault(x, x)
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for a, b, _ in links:
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[max(ra, rb)] = min(ra, rb)
    components: dict[str, list[str]] = {}
    for inn in sellers:
        if inn in parent:
            components.setdefault(find(inn), []).append(inn)
    unit_of: dict[str, str] = {}
    for members in components.values():
        if len(members) >= 2:
            unit = "+".join(sorted(members))
            for inn in members:
                unit_of[inn] = unit
    relevant = tuple(sorted(link for link in links if link[0] in sellers or link[1] in sellers))
    return OwnershipView(links=relevant, warning=warning, unit_of=unit_of)

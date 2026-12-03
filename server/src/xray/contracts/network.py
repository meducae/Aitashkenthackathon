"""Relationship graphs (wave 2). Edges of different kinds are never conflated:

  ownership        verified corporate relationship (ref.ownership_links, authoritative or documented); verified=True
  deal_flow        observed transactions seller -> buyer (count, value) in the registry; observed, not a relationship
  broker           a broker acting for a party in observed deals
  price_similarity statistically significant residual co-movement (screening residual_correlation, FDR-controlled);
                   a statistical pattern, never communication or a cartel relationship
  product          participation of a seller in a product market

Endpoints (/api/v1/network), permission signals.read:
  GET /ego?entity_type=seller|buyer&entity_id=&depth=1&edge_kinds=&date_from=&date_to=&min_weight=  -> Graph
  GET /product?product_key=&date_from=&date_to=                                               -> Graph
Graphs are capped (nodes <= 150) and say when they were truncated."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import Field

from xray.core.schemas import ApiModel, DataContext

EdgeKind = Literal["ownership", "deal_flow", "broker", "price_similarity", "product"]
NodeKind = Literal["seller", "buyer", "broker", "product"]


class GraphNode(ApiModel):
    id: str
    kind: NodeKind
    label: str
    attrs: dict[str, Any] = Field(default_factory=dict)


class GraphEdge(ApiModel):
    source: str
    target: str
    kind: EdgeKind
    weight: float
    verified: bool
    evidence: dict[str, Any] = Field(default_factory=dict)  # counts, value, result refs, method version


class Graph(ApiModel):
    context: DataContext
    nodes: list[GraphNode]
    edges: list[GraphEdge]
    truncated: bool
    legend: dict[EdgeKind, str]
    limitations: list[str]

"""Run artefacts: one immutable DuckDB file per run (baseline or scenario) in the content-addressed object store.

Inside the file:
  meta.run                  run id, role, engine version, seed, spec, parameters, mechanisms, data class
  obs.entities              the virtual agents in the obs.entities shape (V-0001, entity_type virtual_agent,
                            real_identity false, owner only where disclosed to detectors)
  obs.price_observations    simulated observations in the obs.price_observations shape (data_class simulation_output,
                            price_type simulated, market_type retail), after the observation model (missing records,
                            product mismatch, contamination). dataset_id = sim:<run id>:r<replicate>. Only the
                            observation replicates are stored at agent level.
  sim.product_day           per replicate, product and day: prices (mean, sales-weighted, percentiles), quantities,
                            expenditure, costs, inventory, price changes
  sim.region_day            per replicate, product, region and day
  sim.impact_region_day     scenario of a paired run only: fixed-basket difference with Q_reference = baseline
                            simulated quantities, expenditures, quantities and the consumer-surplus change
  sim.factor_day, sim.wholesale_day, sim.checks

The truth table is never written here: it lives in PostgreSQL behind the evaluation service."""

from __future__ import annotations

import json
import tempfile
from dataclasses import dataclass
from datetime import timedelta
from pathlib import Path
from typing import Any

import duckdb
import numpy as np
import pandas as pd

from xray.core.objectstore import LocalObjectStore, StoredObject
from xray.modules.simulation.engine import (
    ENGINE_VERSION,
    FACTOR_FIELDS,
    IMPACT_FIELDS,
    PD_FIELDS,
    RD_FIELDS,
    AgentTrace,
    ReplicateOutput,
)
from xray.modules.simulation.plan import RunPlan, contamination_factor
from xray.modules.simulation.seeds import run_stream
from xray.settings import get_settings

DATA_CLASS = "simulation_output"
PRICE_UNIT_LABEL = "so‘m/birlik (simulyatsiya)"
UNIT = "birlik"
ROW_CAP = 20_000_000  # agent-level observation rows per artefact
MAX_OBSERVATION_REPLICATES = 3


def object_store() -> LocalObjectStore:
    return LocalObjectStore(get_settings().objects_dir)


def observation_replicates(plan: RunPlan) -> int:
    cells = max(1, plan.population.n * plan.K * plan.T)
    return int(max(1, min(plan.spec.replicates, MAX_OBSERVATION_REPLICATES, ROW_CAP // cells)))


def dataset_id(run_id: str, replicate: int) -> str:
    return f"sim:{run_id}:r{replicate}"


@dataclass(frozen=True)
class ObservationModel:
    """Run-level masks (identical for every replicate and both variants)."""

    missing: np.ndarray  # (T, N, K) bool
    factor: np.ndarray  # (T, N, K) recorded price / true price (mismatch and contamination)


def observation_model(plan: RunPlan) -> ObservationModel:
    t_count, n, k_count = plan.T, plan.population.n, plan.K
    mech = plan.plan
    missing = np.zeros((t_count, n, k_count), dtype=bool)
    if mech.missing_rate > 0:
        missing |= (
            run_stream(plan.spec.seed, "missing_sparse").random((t_count, n, k_count)) < mech.missing_rate
        )
    for agent, product, start, end in mech.missing_blocks:
        missing[start : end + 1, agent, product] = True
    factor = np.ones((t_count, n, k_count))
    if mech.mismatch_agents is not None:
        factor[mech.mismatch_day :, mech.mismatch_agents, mech.mismatch_product] *= mech.mismatch_ratio
    contaminated = contamination_factor(plan.spec.seed, (t_count, n, k_count), mech.contaminated_rate)
    if (
        contaminated is not None
    ):  # the records the truth names as contaminated_records (plan.contamination_factor)
        factor = factor * contaminated
    return ObservationModel(missing=missing, factor=factor)


class ArtifactWriter:
    def __init__(self, plan: RunPlan, variant: int, run_id: str, workdir: Path) -> None:
        self.plan = plan
        self.variant = variant
        self.run_id = run_id
        self.role = plan.variants[variant]
        self.path = workdir / f"{run_id}.duckdb"
        self.con = duckdb.connect(str(self.path))
        self.rows = 0
        self.obs_model: ObservationModel | None = None
        for schema in ("meta", "obs", "sim"):
            self.con.execute(f"CREATE SCHEMA {schema}")
        spec = plan.spec
        self.dates = pd.DataFrame(
            {
                "day": np.arange(plan.T, dtype=np.int32),
                "obs_date": pd.to_datetime([spec.start_date + timedelta(days=d) for d in range(plan.T)]),
            }
        )
        pop = plan.population
        self.agents = pd.DataFrame(
            {
                "agent": np.arange(pop.n, dtype=np.int32),
                "entity_id": list(pop.agent_ids),
                "owner_id": [o if d else None for o, d in zip(pop.owner_ids, pop.disclosed, strict=True)],
                "branch_id": [b if d else None for b, d in zip(pop.branch_ids, pop.disclosed, strict=True)],
                "owner_verified": pop.disclosed.astype(bool),
                "region_id": [pop.regions[r] for r in pop.region_idx],
            }
        )
        self.products = pd.DataFrame(
            {"product": np.arange(plan.K, dtype=np.int32), "product_key": list(spec.products)}
        )
        self.con.register("dates_v", self.dates)
        self.con.register("agents_v", self.agents)
        self.con.register("products_v", self.products)
        self.con.execute("CREATE TABLE sim.dates AS SELECT * FROM dates_v")
        self.con.execute("CREATE TABLE sim.agents AS SELECT * FROM agents_v")
        self.con.execute("CREATE TABLE sim.products AS SELECT * FROM products_v")
        self.con.execute(
            """CREATE TABLE obs.entities AS SELECT ? AS dataset_id, entity_id, 'virtual_agent' AS entity_type,
               entity_id AS display_label, owner_id, owner_verified, region_id, CAST(NULL AS VARCHAR) AS district,
               false AS real_identity FROM sim.agents ORDER BY agent""",
            [f"sim:{run_id}"],
        )
        self._create_tables()

    def _create_tables(self) -> None:
        pd_cols = ", ".join(f"{f} DOUBLE" for f in PD_FIELDS)
        rd_cols = ", ".join(f"{f} DOUBLE" for f in RD_FIELDS)
        im_cols = ", ".join(f"{f} DOUBLE" for f in IMPACT_FIELDS)
        fa_cols = ", ".join(f"{f} DOUBLE" for f in FACTOR_FIELDS)
        self.con.execute(
            f"CREATE TABLE sim.product_day (replicate INTEGER, product_key VARCHAR, day INTEGER, {pd_cols})"
        )
        self.con.execute(
            "CREATE TABLE sim.region_day (replicate INTEGER, product_key VARCHAR, region_id VARCHAR, "
            f"day INTEGER, {rd_cols})"
        )
        self.con.execute(
            "CREATE TABLE sim.impact_region_day (replicate INTEGER, product_key VARCHAR, region_id VARCHAR, "
            f"day INTEGER, {im_cols})"
        )
        self.con.execute(f"CREATE TABLE sim.factor_day (replicate INTEGER, day INTEGER, {fa_cols})")
        self.con.execute(
            "CREATE TABLE sim.wholesale_day (replicate INTEGER, product_key VARCHAR, day INTEGER, "
            "wholesale_index DOUBLE)"
        )
        self.con.execute("CREATE TABLE sim.checks (replicate INTEGER, name VARCHAR, value DOUBLE)")
        self.con.execute(
            """CREATE TABLE obs.price_observations (
            dataset_id VARCHAR NOT NULL, data_class VARCHAR NOT NULL, source_id VARCHAR NOT NULL,
            observation_id VARCHAR NOT NULL, obs_date DATE NOT NULL, obs_ts TIMESTAMP, freq VARCHAR NOT NULL,
            entity_id VARCHAR NOT NULL, owner_id VARCHAR, branch_id VARCHAR,
            product_id VARCHAR NOT NULL, product_key VARCHAR NOT NULL, spec_label VARCHAR NOT NULL,
            market_type VARCHAR NOT NULL, contract_type VARCHAR, auction_type VARCHAR, segment VARCHAR,
            region_id VARCHAR, district VARCHAR,
            price_type VARCHAR NOT NULL, price DECIMAL(18,4) NOT NULL, price_value DOUBLE NOT NULL,
            currency VARCHAR NOT NULL, unit VARCHAR NOT NULL, price_unit_label VARCHAR NOT NULL,
            quantity DECIMAL(24,6), quantity_unit VARCHAR, promo VARCHAR,
            reliability_state VARCHAR NOT NULL, eligible BOOLEAN NOT NULL,
            _file_id VARCHAR NOT NULL, _line BIGINT NOT NULL, replicate INTEGER NOT NULL)"""
        )

    def write_replicate(self, out: ReplicateOutput) -> None:
        s = self.variant
        plan = self.plan
        k_count, t_count, rg = plan.K, plan.T, len(plan.population.regions)
        products = np.array(plan.spec.products, dtype=object)
        regions = np.array(plan.population.regions, dtype=object)
        kk, tt = np.meshgrid(np.arange(k_count), np.arange(t_count), indexing="ij")
        frame = pd.DataFrame(
            {
                "replicate": out.replicate,
                "product_key": products[kk.ravel()],
                "day": tt.ravel().astype(np.int32),
            }
        )
        for i, f in enumerate(PD_FIELDS):
            frame[f] = out.product_day[s, :, :, i].ravel()
        self._append("sim.product_day", frame)

        k3, r3, t3 = np.meshgrid(np.arange(k_count), np.arange(rg), np.arange(t_count), indexing="ij")
        base = {
            "replicate": out.replicate,
            "product_key": products[k3.ravel()],
            "region_id": regions[r3.ravel()],
            "day": t3.ravel().astype(np.int32),
        }
        frame = pd.DataFrame(base)
        for i, f in enumerate(RD_FIELDS):
            frame[f] = out.region_day[s, :, :, :, i].ravel()
        self._append("sim.region_day", frame)
        if out.impact is not None and self.role == "scenario":
            frame = pd.DataFrame(base)
            for i, f in enumerate(IMPACT_FIELDS):
                frame[f] = out.impact[:, :, :, i].ravel()
            self._append("sim.impact_region_day", frame)

        frame = pd.DataFrame({"replicate": out.replicate, "day": np.arange(t_count, dtype=np.int32)})
        for i, f in enumerate(FACTOR_FIELDS):
            frame[f] = out.factors[s, :, i]
        self._append("sim.factor_day", frame)
        kk, tt = np.meshgrid(np.arange(k_count), np.arange(t_count), indexing="ij")
        frame = pd.DataFrame(
            {
                "replicate": out.replicate,
                "product_key": products[kk.ravel()],
                "day": tt.ravel().astype(np.int32),
                "wholesale_index": out.wholesale[s].ravel(),
            }
        )
        self._append("sim.wholesale_day", frame)
        checks = pd.DataFrame(
            {
                "replicate": out.replicate,
                "name": list(out.checks),
                "value": [float(v) for v in out.checks.values()],
            }
        )
        self._append("sim.checks", checks)
        if out.trace is not None:
            self.write_observations(out.trace, out.replicate)

    def write_observations(self, trace: AgentTrace, replicate: int) -> None:
        if self.obs_model is None:
            self.obs_model = observation_model(self.plan)
        s = self.variant
        keep = trace.active[:, s, :, None] & ~self.obs_model.missing  # (T, N, K)
        tt, nn, kk = np.nonzero(keep)
        price = trace.price[:, s][tt, nn, kk].astype(np.float64) * self.obs_model.factor[tt, nn, kk]
        frame = pd.DataFrame(
            {
                "day": tt.astype(np.int32),
                "agent": nn.astype(np.int32),
                "product": kk.astype(np.int32),
                "price": np.round(price, 2),
                "qty": np.round(trace.sales[:, s][tt, nn, kk].astype(np.float64), 6),
                "promo": trace.promo[tt, nn],
            }
        )
        self.con.register("obs_v", frame)
        self.con.execute(
            """INSERT INTO obs.price_observations
            SELECT ? AS dataset_id, ? AS data_class, 'simulation' AS source_id,
                   ? || ':' || a.entity_id || ':' || p.product_key || ':' || CAST(d.obs_date AS DATE) AS observation_id,
                   CAST(d.obs_date AS DATE), NULL, 'day', a.entity_id, a.owner_id, a.branch_id,
                   p.product_key, p.product_key, p.product_key || ' (simulyatsiya)', 'retail', NULL, NULL, NULL,
                   a.region_id, NULL, 'simulated', CAST(o.price AS DECIMAL(18,4)), o.price, 'UZS', ?, ?,
                   CAST(o.qty AS DECIMAL(24,6)), ?, CASE WHEN o.promo THEN 'yes' ELSE 'no' END,
                   'accepted', true, ?, ? + row_number() OVER (ORDER BY o.day, o.agent, o.product), ?
            FROM obs_v o JOIN sim.dates d ON d.day = o.day JOIN sim.agents a ON a.agent = o.agent
            JOIN sim.products p ON p.product = o.product""",
            [
                dataset_id(self.run_id, replicate),
                DATA_CLASS,
                f"r{replicate}",
                UNIT,
                PRICE_UNIT_LABEL,
                UNIT,
                f"sim:{self.run_id}",
                self.rows,
                replicate,
            ],
        )
        self.con.unregister("obs_v")
        self.rows += len(frame)

    def _append(self, table: str, frame: pd.DataFrame) -> None:
        self.con.register("frame_v", frame)
        self.con.execute(f"INSERT INTO {table} SELECT * FROM frame_v")
        self.con.unregister("frame_v")

    def finalize(self, meta: dict[str, Any]) -> Path:
        plan = self.plan
        self.con.execute(
            """CREATE TABLE meta.run AS SELECT ? AS run_id, ? AS role, ? AS engine_version, ? AS seed,
               ? AS data_class, ? AS horizon_days, ? AS start_date, ? AS replicates, ? AS observation_replicates,
               ? AS spec, ? AS parameters, ? AS mechanisms, ? AS extra""",
            [
                self.run_id,
                self.role,
                ENGINE_VERSION,
                str(plan.spec.seed),
                DATA_CLASS,
                plan.T,
                plan.spec.start_date.isoformat(),
                plan.spec.replicates,
                observation_replicates(plan),
                plan.spec.model_dump_json(),
                json.dumps(list(plan.params.records), default=str),
                plan.mechanisms.model_dump_json() if plan.mechanisms is not None else "null",
                json.dumps(meta, default=str),
            ],
        )
        self.con.execute("CHECKPOINT")
        self.con.close()
        return self.path


def store_artifact(path: Path) -> StoredObject:
    return object_store().put_file(path)


def open_artifact(key: str) -> duckdb.DuckDBPyConnection:
    """Read-only connection to a stored artefact (the caller closes it)."""
    path = object_store().path(key)
    return duckdb.connect(str(path), read_only=True)


def temp_workdir() -> tempfile.TemporaryDirectory[str]:
    root = get_settings().var_dir / "tmp"
    root.mkdir(parents=True, exist_ok=True)
    return tempfile.TemporaryDirectory(dir=root, prefix="sim-")

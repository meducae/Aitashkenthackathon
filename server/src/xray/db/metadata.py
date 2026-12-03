"""Single SQLAlchemy MetaData for the operational PostgreSQL database.

Schemas group tables by module so grants can follow module boundaries:
  iam     identity, roles, sessions              audit   append-only, hash-chained audit trail
  ops     background jobs                         src     source registry, files, ingestion runs, mappings
  ref     entity resolution (products, firms)     fiscal  fiscal receipt canonical model and integrity
  ana     snapshots, screening runs, signals      inv     investigations, evidence, reports
  ai      AI analyst conversations              retail  retail runs, source products, observations, identity

The table definitions are the shared contract (docs/architecture/DATA_MODEL.md). Only the lead edits them; module
owners propose changes. Migrations are generated from this metadata (server/src/xray/db/migrations)."""

from __future__ import annotations

from sqlalchemy import MetaData

SCHEMAS = (
    "iam",
    "audit",
    "ops",
    "src",
    "ref",
    "reg",
    "fiscal",
    "retail",
    "ana",
    "sim",
    "inv",
    "ai",
    "hyp",
    "intl",
)

NAMING = {
    "ix": "ix_%(table_name)s_%(column_0_N_name)s",
    "uq": "uq_%(table_name)s_%(column_0_N_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}

metadata = MetaData(naming_convention=NAMING)

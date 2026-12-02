"""`xray regulatory ...` commands.

fetch    download the lex.uz pages and the CBU base-rate workbook (XRAY_ALLOW_NETWORK_SOURCES=true) and write the
         offline copies with manifest.json to data/reference/regulatory/
load     load the offline copies into reg.* (no network): documents, versions, entries, requirement, rates, mappings
show     print the registries and the requirement as loaded
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from xray.settings import get_settings


def reference_dir() -> Path:
    return get_settings().reference_dir / "regulatory"


def _fetch(args: argparse.Namespace) -> int:
    from xray.modules.regulatory.reference import fetch_all, write_reference
    from xray.modules.sources.net import PoliteClient

    manifest = write_reference(fetch_all(PoliteClient()), reference_dir())
    for page in manifest["pages"]:
        print(
            f"{page['key']}: {page['bytes']} bytes, edition {page['edition_date']}, sha256 {page['sha256'][:16]}"
        )
    print(f"wrote {reference_dir()}")
    return 0


def load_reference() -> dict[str, object]:
    from xray.core.db import transaction
    from xray.core.objectstore import LocalObjectStore
    from xray.modules.regulatory import service
    from xray.modules.regulatory.reference import read_reference

    pages, rates = service.pages_from_reference(read_reference(reference_dir()))
    with transaction() as conn:
        return service.load(conn, LocalObjectStore(get_settings().objects_dir), pages, rates)


def _load(_: argparse.Namespace) -> int:
    print(json.dumps(load_reference(), ensure_ascii=False, indent=1, default=str))
    return 0


def _show(_: argparse.Namespace) -> int:
    from xray.core.db import transaction
    from xray.modules.regulatory import service

    with transaction() as conn:
        for registry in service.list_registries(conn):
            print(f"{registry.id}: {registry.entries_in_force} in force ({registry.document_slug})")
        for entry in service.list_entries(conn):
            print(
                f"  {entry.registry_id} {entry.position:>2} {entry.status:<20} {entry.official_name} {entry.product_ids}"
            )
        for req in service.list_requirements(conn):
            print(f"{req.code}: {req.clause} {req.parameters.get('window_days')} days")
    return 0


def register(sub: argparse._SubParsersAction) -> None:
    p = sub.add_parser("regulatory", help="regulatory registries (lex.uz) and CBU reference rates")
    rs = p.add_subparsers(dest="regulatory_command", required=True)
    rs.add_parser("fetch", help="download pages and write data/reference/regulatory").set_defaults(fn=_fetch)
    rs.add_parser("load", help="load the stored copies into the database").set_defaults(fn=_load)
    rs.add_parser("show", help="print the loaded registries").set_defaults(fn=_show)

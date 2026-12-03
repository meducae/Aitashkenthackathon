"""Command line: `uv run xray <command>`.

  migrate                 apply database migrations (alembic upgrade head)
  create-user             create a user; the password is read from --password-env or prompted, never an argument
  serve                   run the API (uvicorn)
  worker                  run the background worker
  audit-verify            verify the audit hash chain
  openapi                 write the OpenAPI document and contract JSON Schemas (for web type generation)

Module owners add their commands in their own module (`xray.modules.<m>.cli:register(subparsers)`)."""

from __future__ import annotations

import argparse
import getpass
import importlib
import importlib.util
import json
import os
import sys
from pathlib import Path
from typing import Any

from xray.settings import REPO_ROOT, get_settings


def _migrate(_: argparse.Namespace) -> int:
    from alembic import command
    from alembic.config import Config

    cfg = Config(str(REPO_ROOT / "server" / "alembic.ini"))
    cfg.set_main_option("script_location", str(REPO_ROOT / "server" / "src" / "xray" / "db" / "migrations"))
    command.upgrade(cfg, "head")
    print("migrations applied")
    return 0


def _create_user(args: argparse.Namespace) -> int:
    from xray.core.db import get_engine
    from xray.modules.iam.service import create_user, sync_roles

    if args.password_env:
        password = os.environ.get(args.password_env, "")
        if not password:
            print(f"environment variable {args.password_env} is empty", file=sys.stderr)
            return 2
    else:
        password = getpass.getpass("Password: ")
        if password != getpass.getpass("Repeat: "):
            print("passwords differ", file=sys.stderr)
            return 2
    from xray.core.errors import ApiError

    try:
        with get_engine().begin() as conn:
            sync_roles(conn)
            user_id = create_user(
                conn,
                username=args.username,
                display_name=args.display_name or args.username,
                password=password,
                roles=args.roles,
                must_change_password=not args.no_force_change,
            )
    except ApiError as exc:  # weak password, taken username, unknown role: one line, no traceback
        print(f"create-user: {exc.detail}", file=sys.stderr)
        return 1
    print(f"created user {args.username} ({user_id}) roles={','.join(args.roles)}")
    return 0


def _serve(args: argparse.Namespace) -> int:
    import uvicorn

    uvicorn.run(
        "xray.app:create_app",
        factory=True,
        host=args.host,
        port=args.port,
        proxy_headers=True,
        forwarded_allow_ips=args.forwarded_allow_ips,
        workers=args.workers,
        log_config=None,
    )
    return 0


def _worker(args: argparse.Namespace) -> int:
    from xray.core.logging import configure_logging
    from xray.modules.ops.worker import run_worker

    settings = get_settings()
    configure_logging(settings.log_level, settings.log_format)
    run_worker(once=args.once)
    return 0


def _audit_verify(_: argparse.Namespace) -> int:
    from xray.core.db import get_engine
    from xray.modules.audit.service import verify

    with get_engine().connect() as conn:
        result = verify(conn)
    print(json.dumps(result))
    return 0 if result["ok"] else 1


def _openapi(args: argparse.Namespace) -> int:
    from pydantic import TypeAdapter

    from xray.app import create_app
    from xray.contracts import (
        analyst,
        blocks,
        charts,
        dna,
        hypotheses,
        intl,
        observations,
        regulatory,
        results,
        simulation,
        surveillance,
    )

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    app = create_app()
    (out / "openapi.json").write_text(
        json.dumps(app.openapi(), ensure_ascii=False, indent=1), encoding="utf-8"
    )
    schemas: dict[str, Any] = {
        "BlockEnvelope": blocks.BlockEnvelope,
        "ChartDescriptor": charts.ChartDescriptor,
        "AnalyticResult": results.AnalyticResult,
        "RunEvent": analyst.RunEvent,
        "SessionDetail": analyst.SessionDetail,
        "StoredResult": analyst.StoredResult,
        "MatrixResponse": surveillance.MatrixResponse,
        "Episode": surveillance.Episode,
        "SurveillanceSignal": surveillance.SurveillanceSignal,
        "UploadVerification": surveillance.UploadVerification,
        "SurveillanceDataset": surveillance.SurveillanceDataset,
        "SurveillanceRunOut": surveillance.SurveillanceRunOut,
        "EnterpriseSeries": surveillance.EnterpriseSeries,
        "MatrixRequest": surveillance.MatrixRequest,
        "EpisodeQuery": surveillance.EpisodeQuery,
        "SignalQuery": surveillance.SignalQuery,
        "ScenarioSpecV1": simulation.ScenarioSpecV1,
        "ValidationReport": simulation.ValidationReport,
        "RunOut": simulation.RunOut,
        "DnaProfileOut": dna.DnaProfileOut,
        "ExplanationOut": dna.ExplanationOut,
        "EntryOut": regulatory.EntryOut,
        "RegistryOut": regulatory.RegistryOut,
        "DocumentOut": regulatory.DocumentOut,
        "DocumentVersionOut": regulatory.DocumentVersionOut,
        "RequirementOut": regulatory.RequirementOut,
        "ReferenceRateOut": regulatory.ReferenceRateOut,
        "ObservationSeriesRequest": observations.ObservationSeriesRequest,
        "FactorSeriesRequest": observations.FactorSeriesRequest,
        "ObservationDatasetOut": observations.ObservationDatasetOut,
        "MarketEvent": hypotheses.MarketEvent,
        "HypothesisMatrix": hypotheses.HypothesisMatrix,
        "HypothesisEvaluation": hypotheses.HypothesisEvaluation,
        "EvidenceGraph": hypotheses.EvidenceGraph,
        "EvidenceRequest": hypotheses.EvidenceRequest,
        "RecommendedActions": hypotheses.RecommendedActions,
        "ObservedExpected": hypotheses.ObservedExpected,
        "CounterfactualSpec": hypotheses.CounterfactualSpec,
        "CounterfactualComparison": hypotheses.CounterfactualComparison,
        "HypothesisRunOut": hypotheses.HypothesisRunOut,
        "HypothesisRunSummary": hypotheses.HypothesisRunSummary,
        "AnalystEvidenceOut": hypotheses.AnalystEvidenceOut,
        "HypothesisReport": hypotheses.HypothesisReport,
        "HypothesisDefinitionOut": hypotheses.HypothesisDefinitionOut,
        "IntlBenchmarkOut": intl.IntlBenchmarkOut,
        "ProductMatchOut": intl.ProductMatchOut,
        "MatchDecisionOut": intl.MatchDecisionOut,
        "IntlOverviewOut": intl.IntlOverviewOut,
        "IntlSeriesOut": intl.IntlSeriesOut,
    }
    # Request bodies: exported in validation mode (what the client may send, defaults optional).
    requests: dict[str, Any] = {
        "MarketEventSource": hypotheses.MarketEventSource,
        "EvaluateRequest": hypotheses.EvaluateRequest,
        "RecalculateRequest": hypotheses.RecalculateRequest,
        "EvidenceRequestReview": hypotheses.EvidenceRequestReview,
        "EvaluationReview": hypotheses.EvaluationReview,
        "AnalystEvidenceCreate": hypotheses.AnalystEvidenceCreate,
        "AnalystEvidenceWithdraw": hypotheses.AnalystEvidenceWithdraw,
        "CounterfactualCompareRequest": hypotheses.CounterfactualCompareRequest,
        "IntlBenchmarkRequest": intl.IntlBenchmarkRequest,
        "MatchDecisionIn": intl.MatchDecisionIn,
        "IntlOverviewRequest": intl.IntlOverviewRequest,
        "IntlSeriesRequest": intl.IntlSeriesRequest,
    }
    for mode, models in (("serialization", schemas), ("validation", requests)):
        for name, model in models.items():
            schema = TypeAdapter(model).json_schema(mode=mode)  # type: ignore[arg-type]
            (out / f"{name}.schema.json").write_text(
                json.dumps(schema, ensure_ascii=False, indent=1), encoding="utf-8"
            )
    print(f"wrote {out}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="xray")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("migrate").set_defaults(fn=_migrate)
    p = sub.add_parser("create-user")
    p.add_argument("username")
    p.add_argument("--display-name")
    p.add_argument("--roles", nargs="+", required=True)
    p.add_argument("--password-env", help="read the password from this environment variable")
    p.add_argument(
        "--no-force-change", action="store_true", help="do not require a password change at first login"
    )
    p.set_defaults(fn=_create_user)
    p = sub.add_parser("serve")
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--port", type=int, default=8740)
    p.add_argument("--workers", type=int, default=1)
    p.add_argument("--forwarded-allow-ips", default="127.0.0.1")
    p.set_defaults(fn=_serve)
    p = sub.add_parser("worker")
    p.add_argument("--once", action="store_true", help="drain the queue and exit")
    p.set_defaults(fn=_worker)
    sub.add_parser("audit-verify").set_defaults(fn=_audit_verify)
    p = sub.add_parser("openapi")
    p.add_argument("--out", default=str(REPO_ROOT / "web" / "src" / "api" / "generated"))
    p.set_defaults(fn=_openapi)
    # Module commands.
    for name in (
        "regulatory",
        "sources",
        "surveillance",
        "market",
        "screening",
        "market_dna",
        "explanation",
        "simulation",
        "analyst",
        "fiscal",
        "iam",  # xray judges reset (decision 51)
        "intl",  # xray intl seed
        "investigations",
        "network",
        "public",  # xray verify <number-id>
        "auctions",
    ):
        dotted = f"xray.modules.{name}.cli"
        try:
            found = importlib.util.find_spec(dotted) is not None
        except ModuleNotFoundError:
            found = False
        if found:
            importlib.import_module(dotted).register(sub)
    args = parser.parse_args(argv)
    return int(args.fn(args) or 0)


if __name__ == "__main__":
    raise SystemExit(main())

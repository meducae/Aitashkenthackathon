"""`uv run xray investigations seed-demo --user <username> [--count 1|2]`.

Decision 53: one or two sample cases ("Namuna ma'lumot") on the latest surveillance run of the organizer's synthetic
registry sample, so the case pages show a worked example. They are marked inv.cases.demo, which nothing else sets,
and carry the class synthetic_evaluation. Idempotent: while the dataset has demo cases, nothing is created.
Exit status: 0 created or already there; 2 unknown user, no cases.create permission or no surveillance run."""

from __future__ import annotations

import argparse
import sys
from typing import Any


def _seed_demo(args: argparse.Namespace) -> int:
    from sqlalchemy import select

    from xray.core.db import get_engine
    from xray.core.errors import ApiError
    from xray.db.schema import iam
    from xray.modules.iam.permissions import permissions_for
    from xray.modules.iam.service import user_roles
    from xray.modules.investigations import api

    try:  # outside the transaction: a refusal after the first case rolls every case back (no partial seed)
        with get_engine().begin() as conn:
            uid = conn.execute(select(iam.users.c.id).where(iam.users.c.username == args.user)).scalar()
            if uid is None:
                print(f"no user {args.user!r}", file=sys.stderr)
                return 2
            roles = user_roles(conn, uid)
            actor = api.Actor(user_id=uid, username=args.user, permissions=permissions_for(roles))
            made = api.seed_demo_cases(conn, actor, count=args.count)
    except ApiError as e:
        print(f"{e.code}: {e.detail}", file=sys.stderr)
        return 2
    if not made:
        print("demo cases already exist: nothing created")
    for c in made:
        print(f"{c.number}  {c.title}  ({len(c.signals)} signals, demo)")
    return 0


def register(sub: Any) -> None:
    p = sub.add_parser("investigations", help="investigation cases")
    s = p.add_subparsers(dest="investigations_command", required=True)
    d = s.add_parser("seed-demo", help="sample cases on the synthetic registry sample (decision 53)")
    d.add_argument("--user", required=True, help="username of the case lead (needs cases.create)")
    d.add_argument("--count", type=int, choices=(1, 2), default=2, help="how many sample cases (default 2)")
    d.set_defaults(fn=_seed_demo)

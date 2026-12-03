"""Job handlers of the screening module (lead-owned glue): each sub-package registers its own in jobs.py."""

import importlib
import importlib.util

for _sub in ("stats", "signals"):
    _name = f"xray.modules.screening.{_sub}.jobs"
    if importlib.util.find_spec(_name) is not None:
        importlib.import_module(_name)

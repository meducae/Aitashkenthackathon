"""AI Market Analyst backend (docs/directives/03). Until Stage G it stops at its core (docs/directives/README.md,
decision 8): SDK client, run lifecycle and SSE, budgets, owner-scoped sessions and a registry of implemented tools.

  config.py       analyst settings from the environment (ANTHROPIC_* names of directive 03, XRAY_ANALYST_* knobs)
  provider.py     Anthropic Messages API client: request parameters, streaming accumulation, bounded retries, model
                  verification, cost estimation. Its docstring records the API facts verified in the official docs.
  tool_schema.py  JSON schemas for tool definitions and the strict-mode allocation within the documented limits
"""

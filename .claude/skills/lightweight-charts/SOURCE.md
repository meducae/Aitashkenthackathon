# Source

The TradingView Lightweight Charts agent skill, copied unchanged. README decision 70: xray-review audited it in full and
the user approved this install on 2026-12-03 through the supervisor session.

- Upstream: https://github.com/tradingview/lightweight-charts/blob/d9878ed0a60c5f145d87e2e040358bc58084b8f8/.github/skills/lightweight-charts/SKILL.md
- Pinned commit: d9878ed0a60c5f145d87e2e040358bc58084b8f8
- sha256 of SKILL.md: 47d36bf245e21c878d6cfe3d3a5addf29b11bc69c2cf0d1c8a36023e821c2228
- Licence: Apache-2.0; LICENSE and NOTICE here come from the same commit.

Not installed: the plugin-authoring skill and `npx skills add`. Project rules win over the skill: no CDN script
recipe (our CSP), no candlesticks without authentic OHLC and no realtime recipes (directive 11 section 10, README
decisions 66-67).

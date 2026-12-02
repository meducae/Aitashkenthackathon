# Real-stack replay script

A recorded model side for the no-key end-to-end check against the current real snapshot (uzex.uz sugar, dataset
`uzex_monitoring`). It is not loaded by the tests (they read only `fixtures/*.json`). To use it:

    XRAY_ANALYST_REPLAY_DIR=tests/analyst/fixtures/real_stack uv run xray serve

Tools, services, the snapshot, validation, persistence and SSE run for real; only the model's turns are scripted.
Replay is refused when XRAY_ENV=prod.

# Real-stack replay script

A recorded model side for the no-key end-to-end check against the current real snapshot: the uzex.uz weekly
exchange quote of sugar TS-2 (dataset `uzex_weekly_quotes`, observed_public, inside the open 4-week window of
decision 13). It is not loaded by the tests (they read only `fixtures/*.json`). To use it:

    XRAY_ANALYST_REPLAY_DIR=tests/analyst/fixtures/real_stack uv run xray serve

Tools, services, the snapshot, validation, persistence and SSE run for real; only the model's turns are scripted.
The product key is read at run time from the catalogue result the script was shown
(`{{lookup:product_key:uzex_weekly_quotes:TS-2}}`), so the script survives a rebuilt snapshot with new keys.
The web fixtures `web/src/features/analyst/fixtures/real_stack.*` are recorded from it. Replay is refused when
XRAY_ENV=prod.

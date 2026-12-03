# Recorded provider fixtures

Messages API responses in the documented wire shapes (content blocks, stop reasons, usage), replayed by
`xray.modules.analyst.replay.ReplayClient`. They script the model side only; every tool call runs the real services on
the test snapshot, and every block goes through server validation.

These were written by hand in the API's wire format, not captured from a live run: no API key is available to the
project yet. Once `ANTHROPIC_API_KEY` is set, `XRAY_LIVE_TESTS=1 uv run pytest tests/analyst/test_analyst_live.py`
checks the live API.

Placeholders `{{result:N}}`, `{{history:N}}` and `{{selection}}` are replaced at replay time with the result ids the
server returned (see the replay module docstring). Response `i` answers the request with `i` assistant messages. A turn of accepted blocks in a run that has shown its evidence block closes the answer: no
response is requested after it (in deep mode, open stages are asked about with that turn's results instead).

"""Job failures stored for the jobs API never carry raw exception text (paths, data); ApiError details do."""

from __future__ import annotations

from xray.core.errors import UnprocessableData
from xray.modules.ops.jobs import public_error_message


def test_api_errors_keep_their_user_facing_detail() -> None:
    assert public_error_message(UnprocessableData("Fayl formati noto‘g‘ri.")) == "Fayl formati noto‘g‘ri."


def test_other_exceptions_hide_their_text() -> None:
    message = public_error_message(FileNotFoundError("/var/lib/xray/objects/ab/cd: no such file"))
    assert "/var/lib" not in message and "objects" not in message
    assert message.startswith("Ichki xato")

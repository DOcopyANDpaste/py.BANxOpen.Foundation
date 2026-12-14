"""nx_environment_variable: NX's session environment, with "[verify]" traces until NX 2606 confirms the assumptions."""

from __future__ import annotations

import logging
from unittest.mock import MagicMock

import pytest

from banxopen.foundation.testing import fake_nxopen


class FakeNxError(Exception):
    ErrorCode = 1

    def GetMessage(self) -> str:  # noqa: N802
        return "no such variable"


def _read(name: str, session: MagicMock) -> str | None:
    with fake_nxopen():
        import NXOpen

        NXOpen.NXException = FakeNxError
        from banxopen.foundation.nx import nx_environment_variable

        return nx_environment_variable(name, session)


def test_the_value_nx_returns_trimmed_and_traced(caplog: pytest.LogCaptureFixture):
    session = MagicMock()
    session.GetEnvironmentVariableValue.return_value = " C:\\std "
    with caplog.at_level(logging.INFO):
        assert _read("STANDARDS_DIR", session) == "C:\\std"
    session.GetEnvironmentVariableValue.assert_called_once_with("STANDARDS_DIR")
    assert "[verify] GetEnvironmentVariableValue('STANDARDS_DIR') returned ' C:\\\\std '" in caplog.text


@pytest.mark.parametrize("value", ["", "  ", None])
def test_an_empty_value_is_not_set(value: str | None):
    session = MagicMock()
    session.GetEnvironmentVariableValue.return_value = value
    assert _read("STANDARDS_DIR", session) is None


def test_an_nx_error_is_not_set_with_a_warning_carrying_nx_message(caplog: pytest.LogCaptureFixture):
    session = MagicMock()
    session.GetEnvironmentVariableValue.side_effect = FakeNxError()
    with caplog.at_level(logging.WARNING):
        assert _read("STANDARDS_DIR", session) is None
    assert "[verify]" in caplog.text and "no such variable" in caplog.text

from __future__ import annotations

import logging
from pathlib import Path

import pytest

from banxopen.foundation.ui import existing_bitmap


def test_an_existing_file_is_passed_through(tmp_path: Path):
    bmp = tmp_path / "Steel.bmp"
    bmp.write_bytes(b"")
    assert existing_bitmap(str(bmp)) == str(bmp)


@pytest.mark.parametrize("path", [None, "", "   "])
def test_no_path_means_no_bitmap(path: str | None):
    assert existing_bitmap(path) == ""


def test_a_missing_file_means_no_bitmap_and_a_warning_naming_it(tmp_path: Path, caplog: pytest.LogCaptureFixture):
    missing = str(tmp_path / "BMPs" / "default.bmp")
    with caplog.at_level(logging.WARNING):
        assert existing_bitmap(missing) == ""
    assert missing in caplog.text

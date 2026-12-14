"""Standards folders: one root variable, one folder per module under it, both named in standards.json; no fallback."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from banxopen.foundation import (
    STANDARDS_FILE,
    StandardsFolderError,
    find_standards_folder,
    read_standards_settings,
)

SETTINGS = {"variable": "STANDARDS_DIR", "folders": {"MATERIAL": "MATERIAL", "SHEETMETAL": "SHEETMETAL"}}


def _config(tmp_path: Path, content: object = SETTINGS) -> Path:
    path = tmp_path / "standards.json"
    path.write_text(content if isinstance(content, str) else json.dumps(content), encoding="utf-8")
    return path


def test_the_deployed_file_names_standards_dir_and_the_module_folders():
    settings = read_standards_settings()
    assert STANDARDS_FILE.is_file()
    assert settings.variable == "STANDARDS_DIR"
    assert settings.folder_of("MATERIAL") == "MATERIAL"
    assert settings.folder_of("SheetMetal") == "SHEETMETAL"


def test_keys_and_module_names_match_case_insensitively(tmp_path: Path):
    settings = read_standards_settings(_config(tmp_path, {"Variable": " SITE_STD ", "Folders": {"material": "Mat"}}))
    assert settings.variable == "SITE_STD"
    assert settings.folder_of("MATERIAL") == "Mat"


def test_the_folder_is_the_module_folder_under_the_root(tmp_path: Path):
    config = _config(tmp_path)
    (tmp_path / "std" / "MATERIAL").mkdir(parents=True)
    found = find_standards_folder(
        "MATERIAL", Path.is_dir, "a folder", {"STANDARDS_DIR": f" {tmp_path / 'std'} "}.get, config
    )
    assert found == tmp_path / "std" / "MATERIAL"


@pytest.mark.parametrize("value", [None, "", "  "])
def test_an_unset_root_is_an_error_naming_the_variable(tmp_path: Path, value: str | None):
    with pytest.raises(StandardsFolderError, match="STANDARDS_DIR is not set"):
        find_standards_folder("MATERIAL", Path.is_dir, "a folder", lambda _: value, _config(tmp_path))


def test_a_folder_the_module_rejects_names_the_variable_root_and_folder(tmp_path: Path):
    with pytest.raises(StandardsFolderError) as raised:
        find_standards_folder(
            "MATERIAL", lambda _: False, "a library folder", {"STANDARDS_DIR": "X:\\std"}.get, _config(tmp_path)
        )
    assert str(raised.value) == "STANDARDS_DIR is set to X:\\std, but X:\\std\\MATERIAL is not a library folder."


def test_a_module_missing_from_the_file_is_an_error(tmp_path: Path):
    with pytest.raises(StandardsFolderError, match="no standards folder for 'BEAD'"):
        find_standards_folder("BEAD", Path.is_dir, "a folder", {"STANDARDS_DIR": "X:\\std"}.get, _config(tmp_path))


@pytest.mark.parametrize(
    "content",
    [
        "{not json",
        "[]",
        {"folders": {"MATERIAL": "MATERIAL"}},
        {"variable": " ", "folders": {}},
        {"variable": "STANDARDS_DIR"},
        {"variable": "STANDARDS_DIR", "folders": {"MATERIAL": ""}},
    ],
)
def test_an_unusable_file_is_an_error(tmp_path: Path, content: object):
    with pytest.raises(StandardsFolderError, match="cannot be used"):
        read_standards_settings(_config(tmp_path, content))


def test_a_missing_file_is_an_error(tmp_path: Path):
    with pytest.raises(StandardsFolderError, match="does not exist"):
        read_standards_settings(tmp_path / "absent.json")

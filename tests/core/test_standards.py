"""Two locations from standards.json: config files under %UGII_SITE_DIR%\\Settings, standard files under
%STANDARDS_DIR%; each a root variable with a folder per module, the folder names set per location. No fallback."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from banxopen.foundation import (
    STANDARDS_FILE,
    StandardsFolderError,
    find_settings_folder,
    find_standards_folder,
    read_standards_settings,
)

SETTINGS = {
    "settings": {"variable": "UGII_SITE_DIR", "folder": "Settings", "folders": {"MATERIAL": "Mat-Settings"}},
    "standards": {"variable": "STANDARDS_DIR", "folders": {"MATERIAL": "MATERIAL", "SHEETMETAL": "SHEETMETAL"}},
}


def _config(tmp_path: Path, content: object = SETTINGS) -> Path:
    path = tmp_path / "standards.json"
    path.write_text(content if isinstance(content, str) else json.dumps(content), encoding="utf-8")
    return path


def _env(tmp_path: Path) -> dict[str, str]:
    return {"UGII_SITE_DIR": str(tmp_path / "site"), "STANDARDS_DIR": f" {tmp_path / 'std'} "}


def test_the_deployed_file_names_both_locations():
    settings = read_standards_settings()
    assert STANDARDS_FILE.is_file()
    assert (settings.settings.variable, settings.settings.subfolder) == ("UGII_SITE_DIR", "Settings")
    assert settings.standards.variable == "STANDARDS_DIR"
    assert settings.standards.subfolder == ""
    for location in (settings.settings, settings.standards):
        assert location.folder_of("MATERIAL") == "MATERIAL"
        assert location.folder_of("SheetMetal") == "SHEETMETAL"


def test_keys_and_module_names_match_case_insensitively(tmp_path: Path):
    content = {
        "Settings": {"Variable": "SITE", "Folder": "Cfg", "Folders": {"material": "M"}},
        "STANDARDS": {"variable": " STD ", "folders": {"Material": "Mat"}},
    }
    settings = read_standards_settings(_config(tmp_path, content))
    assert (settings.settings.variable, settings.settings.subfolder) == ("SITE", "Cfg")
    assert settings.settings.folder_of("MATERIAL") == "M"
    assert (settings.standards.variable, settings.standards.folder_of("MATERIAL")) == ("STD", "Mat")


def test_each_location_uses_its_own_folder_name_for_the_module(tmp_path: Path):
    config, env = _config(tmp_path), _env(tmp_path)
    (tmp_path / "site" / "Settings" / "Mat-Settings").mkdir(parents=True)
    (tmp_path / "std" / "MATERIAL").mkdir(parents=True)
    assert find_settings_folder("MATERIAL", Path.is_dir, "a folder", env.get, config) == (
        tmp_path / "site" / "Settings" / "Mat-Settings"
    )
    assert find_standards_folder("MATERIAL", Path.is_dir, "a folder", env.get, config) == tmp_path / "std" / "MATERIAL"


@pytest.mark.parametrize(
    ("find", "variable"), [(find_settings_folder, "UGII_SITE_DIR"), (find_standards_folder, "STANDARDS_DIR")]
)
@pytest.mark.parametrize("value", [None, "", "  "])
def test_an_unset_root_is_an_error_naming_its_variable(tmp_path: Path, find, variable: str, value: str | None):
    with pytest.raises(StandardsFolderError, match=f"{variable} is not set"):
        find("MATERIAL", Path.is_dir, "a folder", lambda _: value, _config(tmp_path))


def test_a_rejected_settings_folder_names_the_variable_root_and_folder(tmp_path: Path):
    with pytest.raises(StandardsFolderError) as raised:
        find_settings_folder(
            "MATERIAL", lambda _: False, "a rules folder", {"UGII_SITE_DIR": "X:\\site"}.get, _config(tmp_path)
        )
    assert str(raised.value) == (
        "UGII_SITE_DIR is set to X:\\site, but X:\\site\\Settings\\Mat-Settings is not a rules folder."
    )


def test_a_module_in_one_section_only_works_there_and_fails_in_the_other(tmp_path: Path):
    config, env = _config(tmp_path), _env(tmp_path)
    (tmp_path / "std" / "SHEETMETAL").mkdir(parents=True)
    assert (
        find_standards_folder("SHEETMETAL", Path.is_dir, "a folder", env.get, config) == tmp_path / "std" / "SHEETMETAL"
    )
    with pytest.raises(StandardsFolderError, match="no settings folder for 'SHEETMETAL'"):
        find_settings_folder("SHEETMETAL", Path.is_dir, "a folder", env.get, config)


def test_a_missing_module_is_reported_even_when_the_variable_is_unset(tmp_path: Path):
    with pytest.raises(StandardsFolderError, match="no standards folder for 'BEAD'"):
        find_standards_folder("BEAD", Path.is_dir, "a folder", {}.get, _config(tmp_path))


@pytest.mark.parametrize(
    "content",
    [
        "{not json",
        "[]",
        {"standards": SETTINGS["standards"]},
        {"settings": SETTINGS["settings"]},
        {**SETTINGS, "settings": {"variable": "UGII_SITE_DIR", "folders": {}}},
        {**SETTINGS, "settings": {"variable": " ", "folder": "Settings", "folders": {}}},
        {**SETTINGS, "standards": {"variable": "STANDARDS_DIR"}},
        {**SETTINGS, "standards": {"variable": "STANDARDS_DIR", "folders": {"MATERIAL": ""}}},
    ],
)
def test_an_unusable_file_is_an_error(tmp_path: Path, content: object):
    with pytest.raises(StandardsFolderError, match="cannot be used"):
        read_standards_settings(_config(tmp_path, content))


def test_a_missing_file_is_an_error(tmp_path: Path):
    with pytest.raises(StandardsFolderError, match="does not exist"):
        read_standards_settings(tmp_path / "absent.json")

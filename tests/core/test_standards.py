"""Standards folders: one environment variable per module, the names read from standards.json; no fallback."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from banxopen.foundation import STANDARDS_FILE, StandardsFolderError, find_standards_folder, standards_variable


def _config(tmp_path: Path, content: object) -> Path:
    path = tmp_path / "standards.json"
    path.write_text(content if isinstance(content, str) else json.dumps(content), encoding="utf-8")
    return path


def test_the_deployed_file_names_the_material_and_sheet_metal_variables():
    assert standards_variable("MATERIAL") == "NX_ENV_MATERIAL"
    assert standards_variable("SHEETMETAL") == "NX_ENV_SHEETMETAL"
    assert STANDARDS_FILE.is_file()


def test_module_names_match_case_insensitively(tmp_path: Path):
    config = _config(tmp_path, {"Material": " SITE_MATERIALS "})
    assert standards_variable("MATERIAL", config) == "SITE_MATERIALS"


def test_the_folder_is_the_variables_value_itself(tmp_path: Path):
    config = _config(tmp_path, {"MATERIAL": "NX_ENV_MATERIAL"})
    folder = tmp_path / "MATERIALS"
    folder.mkdir()
    found = find_standards_folder("MATERIAL", Path.is_dir, "a folder", {"NX_ENV_MATERIAL": f" {folder} "}, config)
    assert found == folder


@pytest.mark.parametrize("environ", [{}, {"NX_ENV_MATERIAL": "  "}])
def test_an_unset_variable_is_an_error_naming_it(tmp_path: Path, environ: dict[str, str]):
    config = _config(tmp_path, {"MATERIAL": "NX_ENV_MATERIAL"})
    with pytest.raises(StandardsFolderError, match="NX_ENV_MATERIAL is not set"):
        find_standards_folder("MATERIAL", Path.is_dir, "a folder", environ, config)


def test_a_folder_the_module_rejects_is_an_error_naming_variable_value_and_expectation(tmp_path: Path):
    config = _config(tmp_path, {"MATERIAL": "NX_ENV_MATERIAL"})
    with pytest.raises(StandardsFolderError) as raised:
        find_standards_folder(
            "MATERIAL", lambda _: False, "a library folder", {"NX_ENV_MATERIAL": "X:\\nowhere"}, config
        )
    assert str(raised.value) == "NX_ENV_MATERIAL is set to X:\\nowhere, which is not a library folder."


def test_a_module_missing_from_the_file_is_an_error(tmp_path: Path):
    config = _config(tmp_path, {"MATERIAL": "NX_ENV_MATERIAL"})
    with pytest.raises(StandardsFolderError, match="no environment variable for 'SHEETMETAL'"):
        standards_variable("SHEETMETAL", config)


@pytest.mark.parametrize("content", ["{not json", "[]"])
def test_an_unusable_file_is_an_error(tmp_path: Path, content: str):
    with pytest.raises(StandardsFolderError, match="cannot be used"):
        standards_variable("MATERIAL", _config(tmp_path, content))


def test_a_missing_file_is_an_error(tmp_path: Path):
    with pytest.raises(StandardsFolderError, match="does not exist"):
        standards_variable("MATERIAL", tmp_path / "absent.json")

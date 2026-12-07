"""The configuration search: user directory, then group, then site; the first folder the caller accepts wins."""

from __future__ import annotations

from pathlib import Path

from banxopen.foundation import CONFIG_SEARCH_VARIABLES, find_config_root


def _env(tmp_path: Path, *with_folder: str) -> dict[str, str]:
    """A directory per variable; the named ones hold a MATERIALS folder."""
    env: dict[str, str] = {}
    for variable in CONFIG_SEARCH_VARIABLES:
        directory = tmp_path / variable
        directory.mkdir()
        if variable in with_folder:
            (directory / "MATERIALS").mkdir()
        env[variable] = str(directory)
    return env


def test_the_user_directory_wins_over_group_and_site(tmp_path: Path):
    env = _env(tmp_path, "UGII_USER_DIR", "UGII_GROUP_DIR", "UGII_SITE_DIR")
    found = find_config_root("MATERIALS", Path.is_dir, env)
    assert found.root == tmp_path / "UGII_USER_DIR" / "MATERIALS"
    assert found.attempted == (str(found.root),)


def test_group_then_site_when_the_user_directory_has_none(tmp_path: Path):
    env = _env(tmp_path, "UGII_SITE_DIR")
    found = find_config_root("MATERIALS", Path.is_dir, env)
    assert found.root == tmp_path / "UGII_SITE_DIR" / "MATERIALS"
    assert len(found.attempted) == 3


def test_the_caller_decides_what_makes_a_folder_real(tmp_path: Path):
    env = _env(tmp_path, "UGII_USER_DIR", "UGII_GROUP_DIR")
    (tmp_path / "UGII_GROUP_DIR" / "MATERIALS" / "lib.xml").write_text("<x/>")
    found = find_config_root("MATERIALS", lambda p: any(p.glob("*.xml")), env)
    assert found.root == tmp_path / "UGII_GROUP_DIR" / "MATERIALS"  # the user's folder has no library


def test_nothing_found_says_where_it_looked_including_unset_variables(tmp_path: Path):
    env = {"UGII_USER_DIR": str(tmp_path), "UGII_GROUP_DIR": "  "}
    found = find_config_root("MATERIALS", Path.is_dir, env)
    assert found.root is None
    assert found.attempted == (str(tmp_path / "MATERIALS"), "UGII_GROUP_DIR (not set)", "UGII_SITE_DIR (not set)")

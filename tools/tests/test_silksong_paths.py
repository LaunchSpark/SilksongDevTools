"""Finding the profile and the game folder."""
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from silksong_paths import PathError, game_dir, profile_dir, steam_libraries


def make_profile(root, name, plugin=False):
    d = root / name / "BepInEx"
    (d / "plugins" / ("SilksongDevTools" if plugin else "Other")).mkdir(parents=True)
    return root / name


@pytest.fixture(autouse=True)
def no_env(monkeypatch):
    monkeypatch.delenv("SILKSONG_PROFILE", raising=False)
    monkeypatch.delenv("SILKSONG_DIR", raising=False)


def test_the_one_profile_with_the_plugin(tmp_path):
    make_profile(tmp_path, "Default")
    want = make_profile(tmp_path, "Dev", plugin=True)
    assert Path(profile_dir(roots=[str(tmp_path)])) == want


def test_a_name_or_a_folder(tmp_path):
    want = make_profile(tmp_path, "Default")
    assert Path(profile_dir("Default", roots=[str(tmp_path)])) == want
    assert Path(profile_dir(str(want), roots=[])) == want


def test_the_environment_names_the_profile(tmp_path, monkeypatch):
    want = make_profile(tmp_path, "Default")
    monkeypatch.setenv("SILKSONG_PROFILE", "Default")
    assert Path(profile_dir(roots=[str(tmp_path)])) == want


@pytest.mark.parametrize("names, message", [([], "no profile has"), (["A", "B"], "several profiles")])
def test_none_or_several_profiles_with_the_plugin(tmp_path, names, message):
    for n in names:
        make_profile(tmp_path, n, plugin=True)
    with pytest.raises(PathError, match=message):
        profile_dir(roots=[str(tmp_path)])


def test_an_unknown_profile_name(tmp_path):
    with pytest.raises(PathError, match="no mod manager profile 'Nope'"):
        profile_dir("Nope", roots=[str(tmp_path)])


def test_steam_libraries_from_libraryfolders(tmp_path):
    (tmp_path / "steamapps").mkdir()
    (tmp_path / "steamapps" / "libraryfolders.vdf").write_text(
        '"libraryfolders"\n{\n "0"\n {\n  "path"  "C:\\\\Program Files (x86)\\\\Steam"\n }\n'
        ' "1"\n {\n  "path"  "D:\\\\SteamLibrary"\n }\n}\n')
    assert steam_libraries([str(tmp_path)]) == [r"C:\Program Files (x86)\Steam", r"D:\SteamLibrary", str(tmp_path)]


def test_the_environment_names_the_game(monkeypatch):
    monkeypatch.setenv("SILKSONG_DIR", r"X:\Games\Silksong")
    assert game_dir() == r"X:\Games\Silksong"

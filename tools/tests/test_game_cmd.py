"""Map macros in game_cmd.py: view/mark/unmark become the channel's mapview/mapmark/mapunmark lines."""
from pathlib import Path
import json
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from game_cmd import MacroError, expand, expand_all

TABLE = {"Peak_01": {"size": [100, 300], "zone": 24}, "Room_Pinstress": {"size": [50, 26], "zone": None}}


def test_view_with_a_point():
    assert expand("view Peak_01 84.44 192.71", TABLE) == "mapview 24 Peak_01 84.44 192.71 100 300"


def test_view_without_a_point_centres_on_the_room():
    assert expand("view peak_01", TABLE) == "mapview 24 Peak_01 50 150 100 300"


def test_mark_defaults_to_marker_type_0():
    assert expand("mark PEAK_01 84.44 192.71", TABLE) == "mapmark 24 Peak_01 84.44 192.71 100 300 0"
    assert expand("mark Peak_01 1 2 3", TABLE) == "mapmark 24 Peak_01 1 2 100 300 3"


def test_unmark():
    assert expand("unmark Peak_01 84.44 192.71", TABLE) == "mapunmark 24 Peak_01 84.44 192.71 100 300"


def test_a_scene_without_a_zone_leaves_the_zone_to_the_game():
    assert expand("view Room_Pinstress", TABLE) == "mapview NONE Room_Pinstress 25 13 50 26"


def test_other_commands_pass_through():
    assert expand("key Z 5", TABLE) == "key Z 5"
    assert expand("mapmark 24 Peak_01 1 2 100 300 0", TABLE) == "mapmark 24 Peak_01 1 2 100 300 0"


def test_an_unknown_scene_suggests_close_names():
    with pytest.raises(MacroError, match="Peak_01"):
        expand("view Peak_1", TABLE)


@pytest.mark.parametrize("cmd", ["view", "view Peak_01 1", "mark Peak_01 1", "mark Peak_01 a b", "unmark Peak_01 1 2 0"])
def test_bad_arguments(cmd):
    with pytest.raises(MacroError):
        expand(cmd, TABLE)


def test_without_macros_no_table_is_needed(tmp_path):
    assert expand_all(["state", "key M"], str(tmp_path / "missing.json")) == ["state", "key M"]
    with pytest.raises(MacroError, match="scene_table.py"):
        expand_all(["view Peak_01"], str(tmp_path / "missing.json"))
    (tmp_path / "t.json").write_text(json.dumps(TABLE))
    assert expand_all(["state", "view Peak_01"], str(tmp_path / "t.json"))[1].startswith("mapview 24 Peak_01")

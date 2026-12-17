"""Send commands to the running game through the Silksong Dev Tools channel.

Commands are read from the arguments or from stdin, one per line (see the README for the list). Prints the
batch's results and returns when the game reports END, or after --timeout seconds.

    python tools/game_cmd.py "state" "key M" "wait 2" "shot map"

Map macros, expanded here with the scene table from tools/scene_table.py (scene names in any case;
x y are the scene's own world coordinates, as in the scene bundle or a Transform):

    view <scene> [x y]              open the zoomed map centred there (default: the room's centre)
    mark <scene> <x> <y> [type]     place a map marker there (type 0-4, default 0). Writes the save.
    unmark <scene> <x> <y>          remove the placed map marker there. Writes the save.

    python tools/game_cmd.py "view Peak_01 84.4 192.7" "shot peak"
    python tools/game_cmd.py --scenes "^Peak_0"     # list matching scenes, size and zone
"""
import argparse
import difflib
import json
import os
import re
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from silksong_paths import PathError, channel_dir, profile_dir  # noqa: E402

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCENE_TABLE = os.path.join(REPO, "cache", "scene_table.json")
MACROS = ("view", "mark", "unmark")


class MacroError(ValueError):
    pass


def load_scene_table(path=SCENE_TABLE):
    if not os.path.exists(path):
        raise MacroError(f"no scene table at {path}: run tools/scene_table.py first")
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def find_scene(table, name):
    """(real name, entry) for a scene name in any case."""
    by_lower = {k.lower(): k for k in table}
    real = by_lower.get(name.lower())
    if real is None:
        close = difflib.get_close_matches(name.lower(), list(by_lower), n=5)
        hint = f"; did you mean {', '.join(by_lower[c] for c in close)}?" if close else ""
        raise MacroError(f"unknown scene {name!r}{hint}")
    return real, table[real]


def expand(cmd, table):
    """A view/mark/unmark macro as the channel's mapview/mapmark/mapunmark line; other commands unchanged."""
    parts = cmd.split()
    if not parts or parts[0].lower() not in MACROS:
        return cmd
    verb, args = parts[0].lower(), parts[1:]
    counts = {"view": (1, 3), "mark": (3, 4), "unmark": (3,)}
    if len(args) not in counts[verb]:
        raise MacroError(f"usage: view <scene> [x y] | mark <scene> <x> <y> [type] | unmark <scene> <x> <y>; got {cmd!r}")
    scene, entry = find_scene(table, args[0])
    w, h = entry["size"]
    try:
        x, y = (float(args[1]), float(args[2])) if len(args) >= 3 else (w / 2, h / 2)
        mtype = int(args[3]) if len(args) == 4 else 0
    except ValueError:
        raise MacroError(f"x, y and type must be numbers; got {cmd!r}") from None
    zone = entry["zone"] if entry["zone"] is not None else "NONE"
    head = "map" + verb
    line = f"{head} {zone} {scene} {x:g} {y:g} {w} {h}"
    return line + (f" {mtype}" if verb == "mark" else "")


def expand_all(cmds, path=SCENE_TABLE):
    if not any(c.split()[:1] and c.split()[0].lower() in MACROS for c in cmds):
        return list(cmds)
    table = load_scene_table(path)
    return [expand(c, table) for c in cmds]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("commands", nargs="*", help="commands; read from stdin when none are given")
    ap.add_argument("--profile", help="mod manager profile name or folder (default: the one with the plugin)")
    ap.add_argument("--timeout", type=float, default=60)
    ap.add_argument("--scenes", metavar="REGEX", help="list scenes in the scene table matching REGEX, then exit")
    args = ap.parse_args()
    try:
        if args.scenes is not None:
            for name, e in load_scene_table().items():
                if re.search(args.scenes, name, re.I):
                    print(f"{name} size={e['size'][0]}x{e['size'][1]} zone={e['zone']}")
            return 0
        cmds = expand_all(args.commands or [line.rstrip("\n") for line in sys.stdin])
        folder = channel_dir(profile_dir(args.profile))
    except (MacroError, PathError) as e:
        print(f"ERROR {e}")
        return 2
    os.makedirs(folder, exist_ok=True)
    out = os.path.join(folder, "out.txt")
    start = os.path.getsize(out) if os.path.exists(out) else 0
    tmp = os.path.join(folder, "cmd.tmp")
    with open(tmp, "w", encoding="ascii") as f:
        f.write("\n".join(cmds) + "\n")
    os.replace(tmp, os.path.join(folder, "cmd.txt"))
    deadline = time.time() + args.timeout
    pos = start
    while time.time() < deadline:
        if os.path.exists(out) and os.path.getsize(out) > pos:
            with open(out, encoding="utf-8", errors="replace") as f:
                f.seek(pos)
                chunk = f.read()
                pos = f.tell()
            sys.stdout.write(chunk.encode("ascii", "replace").decode("ascii"))
            sys.stdout.flush()
            if any(line.split(" ", 2)[1:2] == ["END"] for line in chunk.splitlines()):
                return 0
        time.sleep(0.2)
    print("TIMEOUT: no END from the game (is it running with Silksong Dev Tools enabled?)")
    return 1


if __name__ == "__main__":
    sys.exit(main())

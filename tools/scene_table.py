"""Write every scene's real name, tilemap size and map zone, for game_cmd.py's map macros.

game_cmd.py expands `view <scene> [x y]` and `mark <scene> <x> <y> [type]` with this table (the game
needs a room's size to place a point in it). Re-run after a game patch.

Usage: python -I tools/scene_table.py [--game-dir DIR] [--out cache/scene_table.json]
"""
import argparse
import glob
import json
import os
import sys
import warnings
from multiprocessing import Pool

warnings.filterwarnings("ignore")
import UnityPy  # noqa: E402

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from game_cmd import SCENE_TABLE  # noqa: E402
from silksong_paths import PathError, game_dir  # noqa: E402

UnityPy.config.FALLBACK_UNITY_VERSION = "6000.0.61f1"
SCENES = os.path.join("Hollow Knight Silksong_Data", "StreamingAssets", "aa", "StandaloneWindows64",
                      "scenes_scenes_scenes")
TILEMAP_TAG = 20000  # first custom tag; GameManager.RefreshTilemapInfo looks for a root GameObject tagged "TileMap"


def go_info(objs, go_pid):
    go = objs[go_pid].read_typetree()
    comps = [c["component"]["m_PathID"] for c in go["m_Component"]]
    return go, comps


def scene_info(objs_by_file, fallback):
    """Real-case scene name from the bundle's AssetBundle container, and the scene tilemap size
    (the tk2dTileMap the game picks: root GameObject tagged TileMap, else any tagged, else any)."""
    name, candidates = fallback, []
    for objs in objs_by_file:
        for obj in objs.values():
            if obj.type.name == "AssetBundle":
                for path, _ in obj.read_typetree().get("m_Container", []):
                    if path.endswith(".unity"):
                        name = os.path.splitext(os.path.basename(path))[0]
            elif obj.type.name == "MonoBehaviour":
                try:
                    tt = obj.read_typetree()
                except Exception:  # noqa: BLE001
                    continue
                if "partitionSizeX" in tt and "width" in tt and "height" in tt:
                    go, comps = go_info(objs, tt["m_GameObject"]["m_PathID"])
                    root = any(objs[c].type.name == "Transform" and objs[c].read_typetree()["m_Father"]["m_PathID"] == 0
                               for c in comps if c in objs)
                    rank = 0 if (root and go["m_Tag"] == TILEMAP_TAG) else 1 if go["m_Tag"] == TILEMAP_TAG else 2
                    candidates.append((rank, tt["width"], tt["height"]))
    candidates.sort(key=lambda c: c[0])
    return name, ([candidates[0][1], candidates[0][2]] if candidates else None)


def read_scene(path):
    """(name, size, zone) of one scene bundle; size None when it has no tilemap."""
    fallback = os.path.splitext(os.path.basename(path))[0]
    try:
        env = UnityPy.load(path)
    except Exception:  # noqa: BLE001
        return fallback, None, None
    objs_by_file = [getattr(sf, "objects", None) or {} for f in env.files.values()
                    for sf in getattr(f, "files", {f.name: f}).values()]
    name, size = scene_info(objs_by_file, fallback)
    zone = None
    for objs in objs_by_file:
        for obj in objs.values():
            if obj.type.name != "MonoBehaviour":
                continue
            try:
                tt = obj.read_typetree()
            except Exception:  # noqa: BLE001
                continue
            if "mapZone" in tt and "sceneType" in tt:  # CustomSceneManager
                zone = tt["mapZone"]
    return name, size, zone


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--game-dir", help="game folder (default: SILKSONG_DIR or the Steam library)")
    ap.add_argument("--out", default=SCENE_TABLE)
    args = ap.parse_args()
    try:
        game = args.game_dir or game_dir()
    except PathError as e:
        print(f"ERROR {e}")
        return 2
    paths = sorted(glob.glob(os.path.join(game, SCENES, "*.bundle")))
    if not paths:
        print(f"No scene bundles under {os.path.join(game, SCENES)}")
        return 1
    table = {}
    with Pool(max(1, os.cpu_count() - 1)) as pool:
        for name, size, zone in pool.imap_unordered(read_scene, paths, chunksize=4):
            if size:
                table[name] = {"size": size, "zone": zone}
    os.makedirs(os.path.dirname(args.out), exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(dict(sorted(table.items())), f, indent=1)
    print(f"{len(table)} scenes with a tilemap (of {len(paths)}) -> {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

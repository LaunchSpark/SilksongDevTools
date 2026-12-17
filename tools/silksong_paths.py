"""Where the game and the mod manager profile are.

Game folder: SILKSONG_DIR, else the Steam library that has Hollow Knight Silksong installed.
Profile: a --profile argument (a profile name or a folder), else SILKSONG_PROFILE (same), else the one
Thunderstore Mod Manager or r2modman profile that has Silksong Dev Tools installed.
"""
import glob
import os
import re

GAME_FOLDER = "Hollow Knight Silksong"
EXE = "Hollow Knight Silksong.exe"
PLUGIN_FOLDER = "SilksongDevTools"
CHANNEL_FOLDER = "devtools"

_APPDATA = os.environ.get("APPDATA", "")
PROFILE_ROOTS = [
    os.path.join(_APPDATA, "Thunderstore Mod Manager", "DataFolder", "HollowKnightSilksong", "profiles"),
    os.path.join(_APPDATA, "r2modmanPlus-local", "HollowKnightSilksong", "profiles"),
]
STEAM_ROOTS = [r"C:\Program Files (x86)\Steam", r"C:\Program Files\Steam"]


class PathError(RuntimeError):
    pass


def steam_libraries(roots=STEAM_ROOTS):
    """Every Steam library folder listed in libraryfolders.vdf, plus the Steam folders themselves."""
    libs = []
    for root in roots:
        vdf = os.path.join(root, "steamapps", "libraryfolders.vdf")
        if os.path.exists(vdf):
            with open(vdf, encoding="utf-8", errors="replace") as f:
                libs += [p.replace("\\\\", "\\") for p in re.findall(r'"path"\s+"([^"]+)"', f.read())]
        libs.append(root)
    return list(dict.fromkeys(libs))


def game_dir():
    env = os.environ.get("SILKSONG_DIR")
    if env:
        return env
    for lib in steam_libraries():
        d = os.path.join(lib, "steamapps", "common", GAME_FOLDER)
        if os.path.exists(os.path.join(d, EXE)):
            return d
    raise PathError("Hollow Knight Silksong not found in any Steam library: set SILKSONG_DIR to the game folder")


def profile_dir(name=None, roots=PROFILE_ROOTS):
    """The profile folder (the one holding BepInEx) for a name or folder, or the one with the plugin."""
    name = name or os.environ.get("SILKSONG_PROFILE")
    if name:
        if os.path.isdir(os.path.join(name, "BepInEx")):
            return os.path.abspath(name)
        for root in roots:
            d = os.path.join(root, name)
            if os.path.isdir(os.path.join(d, "BepInEx")):
                return d
        raise PathError(f"no mod manager profile {name!r} under {' or '.join(roots)}")
    found = [os.path.dirname(os.path.dirname(os.path.dirname(p)))
             for root in roots for p in glob.glob(os.path.join(root, "*", "BepInEx", "plugins", PLUGIN_FOLDER))]
    if len(found) == 1:
        return found[0]
    if not found:
        raise PathError("no profile has Silksong Dev Tools installed: build the plugin into one, or pass --profile")
    raise PathError(f"several profiles have Silksong Dev Tools ({', '.join(map(os.path.basename, found))}): pass --profile")


def channel_dir(profile):
    return os.path.join(profile, "BepInEx", CHANNEL_FOLDER)

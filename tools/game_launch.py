"""Launch Silksong with a mod manager profile and wait for the Silksong Dev Tools channel.

Starts the game exe with the Doorstop arguments the mod manager uses, so BepInEx loads from the profile,
then waits until the channel writes READY. With --restart, running game processes are stopped first.
With --build, each named project or solution is built (and so deployed, if its build copies into the
profile) after the game has stopped, while the plugin DLLs are not locked.

    python tools/game_launch.py --restart
    python tools/game_launch.py --restart --build plugin/SilksongDevTools/SilksongDevTools.csproj --build ../MyMod/MyMod.sln
"""
import argparse
import os
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from silksong_paths import EXE, PathError, channel_dir, game_dir, profile_dir  # noqa: E402


def running():
    out = subprocess.run(["tasklist", "/FI", f"IMAGENAME eq {EXE}", "/FO", "CSV", "/NH"],
                         capture_output=True, text=True).stdout
    return [line.split('","')[1] for line in out.splitlines() if line.startswith(f'"{EXE}"')]


def build(project):
    r = subprocess.run(["dotnet", "build", project], capture_output=True, text=True)
    lines = [line for line in r.stdout.splitlines() if " error " in line or "MSB30" in line or "Deployed" in line]
    print(f"{os.path.basename(project)}: " + ("\n".join(lines) or "built, no deploy needed"))
    return r.returncode == 0


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--restart", action="store_true", help="stop running game processes first")
    ap.add_argument("--build", action="append", default=[], metavar="PROJECT",
                    help="dotnet build this project or solution before launching (repeatable)")
    ap.add_argument("--game-dir", help="game folder (default: SILKSONG_DIR or the Steam library)")
    ap.add_argument("--profile", help="mod manager profile name or folder (default: the one with the plugin)")
    ap.add_argument("--timeout", type=float, default=90)
    args = ap.parse_args()
    try:
        game = args.game_dir or game_dir()
        profile = profile_dir(args.profile)
    except PathError as e:
        print(f"ERROR {e}")
        return 2

    pids = running()
    if pids and not args.restart:
        print(f"Game already running (pids {', '.join(pids)}); use --restart to stop it first.")
        return 1
    for pid in pids:
        subprocess.run(["taskkill", "/PID", pid, "/F"], capture_output=True)
    deadline = time.time() + 15
    while running() and time.time() < deadline:
        time.sleep(0.5)
    if running():
        print("Could not stop the old game process.")
        return 1

    for project in args.build:
        if not build(project):
            print("Build failed; game not started.")
            return 1

    out = os.path.join(channel_dir(profile), "out.txt")
    start = os.path.getsize(out) if os.path.exists(out) else 0
    preloader = os.path.join(profile, "BepInEx", "core", "BepInEx.Preloader.dll")
    subprocess.Popen([os.path.join(game, EXE), "--doorstop-enabled", "true",
                      "--doorstop-target-assembly", preloader], cwd=game)
    deadline = time.time() + args.timeout
    while time.time() < deadline:
        if os.path.exists(out) and os.path.getsize(out) > start:
            with open(out, encoding="utf-8", errors="replace") as f:
                f.seek(start)
                if "READY" in f.read():
                    print(f"Game started with profile {os.path.basename(profile)}; channel READY.")
                    return 0
        time.sleep(0.5)
    print("Game started, but no READY from the channel (is Silksong Dev Tools installed and enabled?).")
    return 1


if __name__ == "__main__":
    sys.exit(main())

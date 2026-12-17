# SilksongDevTools: notes for agents

A BepInEx test-driver plugin for Hollow Knight: Silksong, the scripts that drive it, and research scripts
over the game's asset bundles. Commands, macros and the extension API: `README.md`.

## Rules

- Never commit game code or assets (DLLs, decompiled source, bundles, dumped typetrees, screenshots).
  `cache/` is git-ignored for generated files.
- Commands that write the save (`mapmark`/`mark`, `mapunmark`/`unmark`) only when the player asks, and a
  test that marks must unmark the same spot before it ends. Tests that change the save in any other way
  (buying, picking up) must be undone in the same session, or not done.
- Python: print ASCII only (the console is cp1252). Run scripts with `-I`.
- No AI attribution: commit messages and PR descriptions carry no `Co-Authored-By` trailer and no
  "Generated with" line.

## Build and test

```bash
dotnet build plugin/SilksongDevTools/SilksongDevTools.csproj   # also copies the DLL into the profile
python -m pytest tools/tests -q
```

`plugin/Local.props` (git-ignored) holds this machine's game folder and profile name. While the game runs,
the DLL is locked: the copy warns and the running game keeps the old version.

## Driving the game

1. **Start or restart the game** and wait for the channel:
   `python -I tools/game_launch.py --restart [--build <project>]`
   `--restart` stops running game processes first; ask the player before stopping a game they are playing.
   `--build` builds projects after the game has stopped, while their DLLs are not locked.
2. **Send commands**, one per argument: `python -I tools/game_cmd.py "key M" "wait 2" "state" "shot map"`

Take a `shot` whenever the result is visual, and open the PNG (`<profile>\BepInEx\devtools\<name>.png`)
with the Read tool before you report success. Check `<profile>\BepInEx\LogOutput.log` for exceptions after
a batch.

### The player's keyboard bindings

From `HKCU\Software\Team Cherry\Hollow Knight Silksong` (the `Key*` values): jump/confirm `Z`, attack `X`,
dash `C`, Silk skill `A`, Clawline `S`, Needolin `D`, Quick Cast `F`, Quick Map `Tab`, inventory `I`,
map `M`, tools `Q`, journal `J`, quests `T`, arrows to move. In menus, Confirm is `Z` and Back is
`Escape` (attack and Silk skill also count as Back). The map's pin-cycle button ("Super") is the
Needolin key, `D`, not `S`.

### Launch to gameplay

About 35 s in all, 20 s of it intro screens. Wait for the menu with `until`: `game=MAIN_MENU` is already
true during the intro screens, and presses made before the menu has faded in are lost. The profile screen
does not always highlight the slot you want: test on **save slot 1** (the player's main save; slot 2 is a
fresh file). Stop at `/SAVE_PROFILES`, take a `shot`, and press `LeftArrow`/`RightArrow` until slot 1 is
highlighted (the selected card has the arrows beside it) before the second `key Z`.

```
until ui=MAIN_MENU_HOME/MAIN_MENU 90 / wait 3 / key Z / until /SAVE_PROFILES 10 / wait 2 / key Z / until game=PLAYING 60 / wait 2 / state
```

Zoomed map: `key M / wait 2 / key Z / wait 1.5 / state` gives `fsm=Zoomed In`. The `view <scene> [x y]`
macro gets there from gameplay on its own.

Separate the commands as separate arguments to `game_cmd.py`; the `/` above is only for reading.

### When you finish

- Leave the game where the player can pick it up, or say what state it is in.
- If you switched the language with `lang`, switch it back.
- The plugin can stay installed during development; tell the player it makes the game run in the
  background.

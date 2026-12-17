# Silksong Dev Tools

Developer tools for modding Hollow Knight: Silksong:

- **A test-driver plugin** (BepInEx 5). It reads commands from a file, runs them inside the game and writes
  the results back: key presses, waits, screenshots, state dumps, sprite and object inspection, and map
  commands. A script or an AI agent can then check a change in the running game without anyone at the
  keyboard. Other mods can add their own commands.
- **Python scripts** to launch the game with a mod manager profile and send it commands.
- **Research scripts** that read the game's scene bundles: find and decode PlayMaker FSMs, find what
  references an object, and find what could switch objects on or off with game state.

This is for mod developers, not players. While the plugin is enabled, the game keeps running and reading
input with its window in the background.

It was split out of [ReelbugPathing](https://github.com/LaunchSpark/ReelbugPathing), the Reelbug Fishing
mod, which uses it for its in-game tests.

## Install the plugin

You need .NET SDK 8 or later and a Thunderstore Mod Manager (or r2modman) profile for Silksong with
`silksong_modding-BepInExPack_Silksong` installed. Start the game modded once, so BepInEx creates its folders.

Tell the build where your game and profile are. Create `plugin/Local.props` (git-ignored):

```xml
<Project>
  <PropertyGroup>
    <SilksongDir>D:\SteamLibrary\steamapps\common\Hollow Knight Silksong</SilksongDir>
    <ProfileName>MyDevProfile</ProfileName>
  </PropertyGroup>
</Project>
```

The defaults are the standard Steam folder and the profile `Default`. `ProfileDir` takes a full path
instead of a profile name. Then build:

```bash
dotnet build plugin/SilksongDevTools/SilksongDevTools.csproj
```

The build copies `SilksongDevTools.dll` into `<profile>\BepInEx\plugins\SilksongDevTools\`. While the game
runs it locks the DLL, so the copy warns and the game keeps the old version until it restarts.

Config, `<profile>\BepInEx\config\launchspark.silksongdevtools.cfg`: `[General] Enabled` (default true).

## Drive the game

The scripts need Python 3.10 or later. `game_launch.py` and `game_cmd.py` use only the standard library.
The scene table and the research scripts need UnityPy: `pip install -r requirements.txt`.

```bash
python tools/game_launch.py --restart                   # start the game with the profile, wait for READY
python tools/game_cmd.py "key M" "wait 2" "state" "shot map"
```

Both find the profile with the plugin installed. With several such profiles, pass `--profile <name or
folder>` or set `SILKSONG_PROFILE`. The game folder comes from Steam's library list, or from `SILKSONG_DIR`.

`game_launch.py --build <project>` builds projects after the old game has stopped and before the new one
starts, while their DLLs are not locked. `--restart` stops a running game first.

`game_cmd.py` writes the commands to `<profile>\BepInEx\devtools\cmd.txt`, prints what the game appends to
`out.txt`, and returns at the batch's `END` line. Screenshots and sheets go to the same folder. Every line also
goes to the BepInEx log as `[devtools] ...`.

### Commands

One command per argument (or per line of stdin):

| Command | Effect |
|---|---|
| `key <Key> [frames]` | Press and release a key (Unity Input System `Key` name: `Z`, `M`, `Escape`, `UpArrow` ...). Held for 3 frames by default. |
| `hold <Key> <seconds>` | Hold a key down. |
| `wait <seconds>` | Wait, in real time. |
| `until <text> [seconds]` | Wait until the `state` line contains the text (default timeout 30 s); writes `UNTIL ok` or `UNTIL TIMEOUT`. |
| `shot <name>` | Screenshot to `devtools\<name>.png`. |
| `state` | One line: game state, UI state (`ui=<UIState>/<MainMenuState>`), scene, map pane (zoomed, zooming, map FSM state), pin state (0 PinsAndKey, 1 Pins, 2 None), pins shown, and what other mods add. |
| `mapview <zone> <scene> <x> <y> <sceneW> <sceneH>` | Open the zoomed map (from gameplay too: presses `M`, then `Z`) and centre it on that scene position, as far as the map's bounds allow. Use the `view` macro. |
| `mapmark <zone> <scene> <x> <y> <sceneW> <sceneH> <type>` | Open the zoomed map and the marker menu as needed, put the placement cursor on that scene position and run the game's own place-marker action with marker type `type` (0-4, 9 each). A marker menu it opened is closed again. Refuses if a marker is already there (Submit on a marker removes it). **Writes the save.** Use the `mark` macro. |
| `mapunmark <zone> <scene> <x> <y> <sceneW> <sceneH>` | Remove the placed marker at that scene position with the game's own remove action. **Writes the save.** Use the `unmark` macro. |
| `mapmarks` | List the placed map markers per type, in GameMap local positions. |
| `text <name> [n]` | TextMeshPro objects with that name (`_` for spaces): text, size, colour, bounds, renderer state. |
| `items <regex>` | Loaded CollectableItems, ToolItems and Journal records: asset name, localised name, icon. |
| `glyphs <name> [chars]` | Which characters the named text objects' fonts can draw. |
| `pd <field> ...` | Read PlayerData fields (read only). |
| `sprites <regex\|tex=regex> [max]` | List loaded sprites by name (or texture name). |
| `sheet <regex> <name> [max]` | Contact sheet of matching sprites to `<name>.png`, with `CELL` lines naming each cell. |
| `tree <name> [depth]` | Dump a loaded GameObject's children: layer, position, components, sprite and sorting. |
| `cams` | List cameras with culling masks and render targets. |
| `used <ComponentType>` | Count the sprites used by loaded components of that type. |
| `lang [code]` | Print the game language and the available codes; with a code (`DE`, `JA` ...) switch to it. The game remembers the switch: switch back (`lang EN`) when done. |
| `echo <text>` | Write a marker line to the output. |

Lines starting with `#` are skipped. An unknown command or a failing one writes an `ERROR` line and the
batch goes on.

### Map macros

`game_cmd.py` expands these before sending, with a scene table of every scene's real name, tilemap size
and map zone. Build the table once, and again after a game patch:
`python tools/scene_table.py` (writes the git-ignored `cache/scene_table.json`). Scene names are matched
in any case. `x y` are the scene's own world coordinates, such as a Transform's position.

| Macro | Becomes |
|---|---|
| `view <scene> [x y]` | `mapview`; without `x y`, the room's centre. |
| `mark <scene> <x> <y> [type]` | `mapmark`, type 0 by default. Writes the save. |
| `unmark <scene> <x> <y>` | `mapunmark`. Writes the save. |

`python tools/game_cmd.py --scenes "^Peak_0"` lists matching scenes with size and zone, without the game.

## Add commands from your mod

Reference `SilksongDevTools.dll` from the profile, make the dependency soft, and register from a separate
class, so your mod still loads (and its release build needs nothing) without the dev tools:

```csharp
[BepInPlugin("you.mymod", "My Mod", "1.0.0")]
[BepInDependency(SilksongDevTools.Plugin.Guid, BepInDependency.DependencyFlags.SoftDependency)]
public class MyPlugin : BaseUnityPlugin
{
    private void Awake()
    {
        if (BepInEx.Bootstrap.Chainloader.PluginInfos.ContainsKey(SilksongDevTools.Plugin.Guid))
            MyDevCommands.Register();
    }
}

internal static class MyDevCommands
{
    public static void Register()
    {
        DevCommands.AddState(() => $"mymode={MyMode.IsOn}");     // appended to the state line
        DevCommands.Register("mything", (args, line) =>
        {
            DevCommands.Write($"MYTHING {args[1]}");
            return null;                                          // or a coroutine, to run over frames
        });
    }
}
```

Reelbug Fishing does this in Debug builds only: its project file adds the reference and a `DEVTOOLS`
symbol when the DLL is in the profile.

`SceneToMap.TryGetMapPosition` is public too: a scene point in GameMap local space, by the game's own
conversion.

## Research scripts

`tools/research/` reads the game's asset bundles with UnityPy. Run each with `--help` or see its docstring.

| Script | What it does |
|---|---|
| `fsm_dump.py` | Render a PlayMakerFSM typetree (data version 1 and 2) as readable text: states, transitions, actions and their parameters. |
| `find_fsms.py` | Find PlayMakerFSMs in bundles whose actions match a pattern, and dump their typetrees. |
| `find_refs.py` | List every MonoBehaviour in a scene that references a GameObject or one of its parents, to find what switches an inactive object on. `--dump-fsms` writes each referencing FSM decoded. |
| `find_state_gates.py` | For every object carrying a component with a given serialized field (`--field`): condition components on it and its parents, parent FSMs, and references from outside its subtree. |

## Tests

```bash
python -m pytest tools/tests -q
```

## Licence

MIT. See [LICENSE](LICENSE). Game code and assets are Team Cherry's. This repo contains none of them, and
the scripts read them only from your own install.

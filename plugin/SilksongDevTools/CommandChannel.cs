using System;
using System.Collections;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Linq;
using BepInEx;
using HarmonyLib;
using UnityEngine;
using UnityEngine.InputSystem;
using UnityEngine.InputSystem.LowLevel;

namespace SilksongDevTools
{
    /// <summary>Reads commands from BepInEx/devtools/cmd.txt (one per line; the file is deleted when read),
    /// runs them in order and appends results to out.txt. Key presses are injected into Unity's Input System,
    /// which the game's InControl keyboard provider reads. Each batch ends with "END &lt;n&gt;". The command
    /// list is in the README.</summary>
    internal partial class CommandChannel : MonoBehaviour
    {
        internal static readonly string Dir = Path.Combine(Paths.BepInExRootPath, "devtools");
        private static readonly string CmdFile = Path.Combine(Dir, "cmd.txt");
        private static readonly string OutFile = Path.Combine(Dir, "out.txt");
        private static readonly CultureInfo Inv = CultureInfo.InvariantCulture;

        private static readonly HashSet<string> BuiltIns = new HashSet<string>(StringComparer.OrdinalIgnoreCase)
        {
            "key", "hold", "wait", "until", "shot", "state", "echo", "pd", "lang",
            "sprites", "sheet", "tree", "used", "cams", "text", "glyphs", "items",
            "mapview", "mapmark", "mapunmark", "mapmarks",
        };

        internal static bool IsBuiltIn(string name) => BuiltIns.Contains(name);

        private static readonly AccessTools.FieldRef<InventoryMapManager, bool> IsZoomed =
            AccessTools.FieldRefAccess<InventoryMapManager, bool>("isZoomed");
        private static readonly AccessTools.FieldRef<InventoryMapManager, Coroutine> ZoomRoutine =
            AccessTools.FieldRefAccess<InventoryMapManager, Coroutine>("zoomRoutine");
        private static readonly AccessTools.FieldRef<InventoryMapManager, PlayMakerFSM> ControlFsm =
            AccessTools.FieldRefAccess<InventoryMapManager, PlayMakerFSM>("controlFSM");
        private static readonly List<MapPin> ActivePins =
            (List<MapPin>)AccessTools.Field(typeof(MapPin), "_activePins").GetValue(null);

        private float _nextPoll;
        private bool _running;
        private int _batch;
        private readonly HashSet<Key> _held = new HashSet<Key>();

        private void Start()
        {
            Directory.CreateDirectory(Dir);
            Application.runInBackground = true;
            InControl.InputManager.SuspendInBackground = false;
            InputSystem.settings.backgroundBehavior = InputSettings.BackgroundBehavior.IgnoreFocus;
            Write($"READY {DateTime.Now:HH:mm:ss}");
            Plugin.Log.LogWarning($"Silksong Dev Tools is on: reading {CmdFile}");
        }

        private void Update()
        {
            if (_running || Time.unscaledTime < _nextPoll) return;
            _nextPoll = Time.unscaledTime + 0.2f;
            if (!File.Exists(CmdFile)) return;
            string[] lines;
            try
            {
                lines = File.ReadAllLines(CmdFile);
                File.Delete(CmdFile);
            }
            catch (IOException) { return; }  // still being written
            StartCoroutine(Run(lines));
        }

        private IEnumerator Run(string[] lines)
        {
            _running = true;
            int n = ++_batch;
            foreach (var raw in lines)
            {
                var line = raw.Trim();
                if (line.Length == 0 || line.StartsWith("#")) continue;
                var parts = line.Split(new[] { ' ' }, StringSplitOptions.RemoveEmptyEntries);
                IEnumerator step = null;
                try
                {
                    step = Dispatch(parts, line, n);
                }
                catch (Exception e)
                {
                    Write($"ERROR {line}: {e.Message}");
                }
                if (step != null) yield return step;
            }
            ReleaseAll();
            Write($"END {n}");
            _running = false;
        }

        private IEnumerator Dispatch(string[] parts, string line, int batch)
        {
            switch (parts[0].ToLowerInvariant())
            {
                case "key": return Press(ParseKey(parts[1]), parts.Length > 2 ? int.Parse(parts[2]) : 3);
                case "hold": return Hold(ParseKey(parts[1]), float.Parse(parts[2], Inv));
                case "wait": return Wait(float.Parse(parts[1], Inv));
                case "until": return Until(parts[1], parts.Length > 2 ? float.Parse(parts[2], Inv) : 30f);
                case "shot": return Shot(parts.Length > 1 ? parts[1] : $"shot{batch}");
                case "state": Write("STATE " + State()); return null;
                case "echo": Write(line.Substring(4).Trim()); return null;
                case "pd": ReadPlayerData(parts.Skip(1)); return null;
                case "lang": Lang(parts.Length > 1 ? parts[1] : null); return null;
                case "sprites": ListSprites(parts[1], parts.Length > 2 ? int.Parse(parts[2]) : 200); return null;
                case "sheet": return Sheet(parts[1], parts[2], parts.Length > 3 ? int.Parse(parts[3]) : 64);
                case "tree": Tree(line.Substring(4).Trim()); return null;
                case "used": Used(parts[1]); return null;
                case "cams": Cams(); return null;
                case "text": Text(parts[1], parts.Length > 2 ? int.Parse(parts[2]) : 5); return null;
                case "glyphs": Glyphs(parts[1], parts.Length > 2 ? parts[2] : "∞×%?!~0123456789."); return null;
                case "items": Items(parts[1]); return null;
                case "mapview": return MapView(parts);
                case "mapmark": return MapMark(parts);
                case "mapunmark": return MapUnmark(parts);
                case "mapmarks": MapMarks(); return null;
            }
            if (DevCommands.Commands.TryGetValue(parts[0], out var handler)) return handler(parts, line);
            Write($"ERROR unknown command: {line}");
            return null;
        }

        private static Key ParseKey(string name) => (Key)Enum.Parse(typeof(Key), name, true);

        internal IEnumerator Press(Key key, int frames)
        {
            SetKey(key, true);
            for (int i = 0; i < Math.Max(frames, 1); i++) yield return null;
            SetKey(key, false);
            yield return null;
            yield return null;
        }

        private IEnumerator Hold(Key key, float seconds)
        {
            SetKey(key, true);
            yield return Wait(seconds);
            SetKey(key, false);
            yield return null;
        }

        /// <summary>Waits until the state line contains the text (e.g. game=PLAYING, or fsm=Zoomed for
        /// fsm=Zoomed In), or the timeout passes.</summary>
        private static IEnumerator Until(string text, float timeout)
        {
            float end = Time.unscaledTime + timeout;
            while (Time.unscaledTime < end)
            {
                if (State().Contains(text))
                {
                    Write($"UNTIL ok {text}");
                    yield break;
                }
                yield return null;
            }
            Write($"UNTIL TIMEOUT {text}: {State()}");
        }

        internal static IEnumerator Wait(float seconds)
        {
            float end = Time.unscaledTime + seconds;
            while (Time.unscaledTime < end) yield return null;
        }

        private void SetKey(Key key, bool down)
        {
            if (down) _held.Add(key); else _held.Remove(key);
            var kb = Keyboard.current;
            if (kb == null) { Write("ERROR no keyboard device"); return; }
            InputSystem.QueueStateEvent(kb, new KeyboardState(_held.ToArray()));
        }

        private void ReleaseAll()
        {
            if (_held.Count == 0) return;
            _held.Clear();
            if (Keyboard.current != null) InputSystem.QueueStateEvent(Keyboard.current, new KeyboardState());
        }

        private IEnumerator Shot(string name)
        {
            string path = Path.Combine(Dir, name + ".png");
            yield return new WaitForEndOfFrame();
            var tex = ScreenCapture.CaptureScreenshotAsTexture();
            try { File.WriteAllBytes(path, tex.EncodeToPNG()); }
            finally { Destroy(tex); }
            Write($"SHOT {path}");
        }

        /// <summary>One line: game state, UI state, scene, map pane, pin state and pins shown, then the parts
        /// other plugins added with <see cref="DevCommands.AddState"/>.</summary>
        internal static string State()
        {
            var gm = GameManager.UnsafeInstance;
            var map = FindAnyObjectByType<InventoryMapManager>();
            string mapState = "map pane closed";
            if (map != null)
            {
                var fsm = ControlFsm(map);
                mapState = $"map zoomed={IsZoomed(map)} zooming={ZoomRoutine(map) != null} fsm={(fsm != null ? fsm.ActiveStateName : "?")}";
            }
            int shown = ActivePins.Count(p => p != null && p.gameObject.activeSelf);
            var ui = UIManager.instance;
            string uiState = ui != null ? $"ui={ui.uiState}/{ui.menuState}" : "ui=none";
            var line = $"game={(gm != null ? gm.GameState.ToString() : "none")} {uiState} scene={(gm != null ? gm.sceneName : "-")} {mapState} "
                       + $"pinState={(int)MapPin.CurrentState} pinsShown={shown}/{ActivePins.Count}";
            foreach (var part in DevCommands.StateParts)
            {
                string s;
                try { s = part(); }
                catch (Exception e) { s = "stateError=" + e.GetType().Name; }
                if (!string.IsNullOrEmpty(s)) line += " " + s;
            }
            return line;
        }

        private static void ReadPlayerData(IEnumerable<string> fields)
        {
            foreach (var f in fields)
            {
                var fi = typeof(PlayerData).GetField(f, System.Reflection.BindingFlags.Public | System.Reflection.BindingFlags.Instance);
                Write($"PD {f}={(fi == null ? "(no field)" : fi.GetValue(PlayerData.instance)?.ToString() ?? "null")}");
            }
        }

        /// <summary>Print the language; with a code, switch to it. The game remembers the switch
        /// (M2H_lastLanguage): switch back when done.</summary>
        private static void Lang(string code)
        {
            if (code != null)
            {
                var ok = TeamCherry.Localization.Language.SwitchLanguage(code);
                GameManager.instance.RefreshLocalization();
                Write($"LANG switch {code} {(ok ? "ok" : "FAILED")}");
            }
            Write($"LANG current={TeamCherry.Localization.Language.CurrentLanguage()} available={string.Join(",", TeamCherry.Localization.Language.GetLanguages())}");
        }

        internal static void Write(string line)
        {
            try { File.AppendAllText(OutFile, $"{DateTime.Now:HH:mm:ss.fff} {line}{Environment.NewLine}"); }
            catch (IOException) { }
            Plugin.Log?.LogInfo("[devtools] " + line);
        }
    }
}

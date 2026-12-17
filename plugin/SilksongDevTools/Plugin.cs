using BepInEx;
using BepInEx.Logging;

namespace SilksongDevTools
{
    /// <summary>Developer-only test driver for Hollow Knight: Silksong. Reads commands from a file, runs them
    /// inside the game and writes results, so a change can be checked without a person at the keyboard.
    /// While it is enabled the game keeps running and reading input with its window in the background.</summary>
    [BepInPlugin(Guid, Name, Version)]
    public class Plugin : BaseUnityPlugin
    {
        public const string Guid = "launchspark.silksongdevtools";
        public const string Name = "Silksong Dev Tools";
        public const string Version = "0.1.0";

        internal static ManualLogSource Log;

        private void Awake()
        {
            Log = Logger;
            var enabled = Config.Bind("General", "Enabled", true,
                "Run commands from BepInEx/devtools/cmd.txt (key presses, waits, screenshots, state dumps). "
                + "While on, the game keeps running and reading input in the background.");
            if (!enabled.Value)
            {
                Log.LogInfo("Silksong Dev Tools disabled in config");
                return;
            }
            gameObject.AddComponent<CommandChannel>();
        }
    }
}

using System;
using System.Collections;
using System.Collections.Generic;

namespace SilksongDevTools
{
    /// <summary>Lets another plugin add its own commands and state to the channel.
    ///
    /// Make the dependency soft so your mod still loads without the dev tools:
    /// <c>[BepInDependency(SilksongDevTools.Plugin.Guid, BepInDependency.DependencyFlags.SoftDependency)]</c>, and
    /// call this API from a separate class that runs only when
    /// <c>Chainloader.PluginInfos.ContainsKey(SilksongDevTools.Plugin.Guid)</c>.</summary>
    public static class DevCommands
    {
        /// <summary>A command handler. <paramref name="args"/> is the line split on spaces, with the command
        /// name first; <paramref name="line"/> is the whole trimmed line. Return a coroutine to run it over
        /// several frames (the next command waits for it), or null when it is done. An exception is written to
        /// the output as an ERROR line.</summary>
        public delegate IEnumerator Handler(string[] args, string line);

        internal static readonly Dictionary<string, Handler> Commands = new Dictionary<string, Handler>(StringComparer.OrdinalIgnoreCase);
        internal static readonly List<Func<string>> StateParts = new List<Func<string>>();

        /// <summary>Add a command. Built-in commands keep their names: registering one of those is refused
        /// with a log warning. Registering a name again replaces the earlier handler.</summary>
        public static void Register(string name, Handler handler)
        {
            if (CommandChannel.IsBuiltIn(name))
            {
                Plugin.Log?.LogWarning($"Not registering '{name}': it is a built-in command");
                return;
            }
            Commands[name] = handler;
        }

        /// <summary>Add a part to the end of the <c>state</c> line, such as <c>"mymode=on"</c>. <c>until</c>
        /// matches against the whole line, so a test can wait for it. Return null or an empty string to add
        /// nothing.</summary>
        public static void AddState(Func<string> part) => StateParts.Add(part);

        /// <summary>Write a line to the output (out.txt and the BepInEx log).</summary>
        public static void Write(string line) => CommandChannel.Write(line);

        /// <summary>The channel's folder: BepInEx/devtools. Screenshots and sheets are written here.</summary>
        public static string Folder => CommandChannel.Dir;
    }
}

using System;
using System.Collections;
using System.Collections.Generic;
using System.Linq;
using HarmonyLib;
using UnityEngine;
using UnityEngine.InputSystem;

namespace SilksongDevTools
{
    /// <summary>Map commands: mapview, mapmark, mapunmark, mapmarks. They drive the game's own map and marker
    /// menu with the player's keys (M opens the map, Z zooms in and opens the marker menu).</summary>
    internal partial class CommandChannel
    {
        private static readonly AccessTools.FieldRef<MapMarkerMenu, bool> InPlacementMode =
            AccessTools.FieldRefAccess<MapMarkerMenu, bool>("inPlacementMode");
        private static readonly AccessTools.FieldRef<MapMarkerMenu, int> SelectedMarker =
            AccessTools.FieldRefAccess<MapMarkerMenu, int>("selectedIndex");
        private static readonly System.Reflection.MethodInfo PlaceMarkerMethod =
            AccessTools.Method(typeof(MapMarkerMenu), "PlaceMarker");

        /// <summary>A scene position from the arguments &lt;zone&gt; &lt;scene&gt; &lt;x&gt; &lt;y&gt; &lt;sceneW&gt; &lt;sceneH&gt;
        /// (from index 1), in GameMap local space. The zone may be a MapZone name or number; the game's own
        /// scene-to-zone lookup is tried first.</summary>
        private static bool TryMapTarget(string[] p, string label, out Vector2 local)
        {
            var pos = new Vector2(float.Parse(p[3], Inv), float.Parse(p[4], Inv));
            var size = new Vector2(float.Parse(p[5], Inv), float.Parse(p[6], Inv));
            if (SceneToMap.TryGetMapPosition(GameManager.instance.gameMap, p[1], p[2], pos, size, out local)) return true;
            Write($"{label} {p[2]}: no map room for this scene");
            return false;
        }

        private static InventoryMapManager OpenMap() => FindAnyObjectByType<InventoryMapManager>();

        private static bool MapZoomedIn(InventoryMapManager m) =>
            m != null && IsZoomed(m) && ZoomRoutine(m) == null && ControlFsm(m)?.ActiveStateName == "Zoomed In";

        private static MapMarkerMenu OpenMarkerMenu()
        {
            var menu = FindAnyObjectByType<MapMarkerMenu>();
            return menu != null && InPlacementMode(menu) ? menu : null;
        }

        /// <summary>Waits up to the timeout for the condition; ok[0] says whether it held.</summary>
        private static IEnumerator WaitFor(Func<bool> condition, float timeout, bool[] ok)
        {
            float end = Time.unscaledTime + timeout;
            while (Time.unscaledTime < end && !condition()) yield return null;
            ok[0] = condition();
        }

        /// <summary>Gets to the zoomed-in map from gameplay, the map pane or the wide map, with the player's own
        /// keys (M opens the map, Z zooms in). ok[0] says whether it got there.</summary>
        private IEnumerator ToZoomedMap(string label, bool[] ok)
        {
            ok[0] = MapZoomedIn(OpenMap());
            if (ok[0] || OpenMarkerMenu() != null) { ok[0] = true; yield break; }
            if (OpenMap() == null)
            {
                yield return Press(Key.M, 3);
                yield return WaitFor(() => OpenMap() != null && ControlFsm(OpenMap())?.ActiveStateName == "Wide Map"
                                           || MapZoomedIn(OpenMap()), 3f, ok);
                if (!ok[0]) { Write($"{label} could not open the map: {State()}"); yield break; }
                yield return Wait(0.5f);  // presses made while the pane fades in are lost
            }
            if (!MapZoomedIn(OpenMap()))
            {
                yield return Press(Key.Z, 3);
                yield return WaitFor(() => MapZoomedIn(OpenMap()), 3f, ok);
                if (!ok[0]) Write($"{label} could not zoom the map in: {State()}");
            }
        }

        /// <summary>Pans the map so a GameMap-local point sits where the marker-placement cursor starts (the
        /// view's centre), as far as the map's bounds allow.</summary>
        private static void CentreMapOn(Vector2 local)
        {
            var map = GameManager.instance.gameMap;
            var menu = Resources.FindObjectsOfTypeAll<MapMarkerMenu>().FirstOrDefault(m => m.gameObject.scene.IsValid());
            Vector3 centre = menu != null
                ? menu.placementCursor.transform.parent.TransformPoint(menu.placementCursorOrigin) + map.transform.parent.position
                : map.transform.parent.position;
            Vector3 shift = centre - map.transform.TransformPoint(new Vector3(local.x, local.y, 0f));
            map.transform.position += new Vector3(shift.x, shift.y, 0f);
            map.KeepWithinBounds(map.transform.localScale);
        }

        /// <summary>mapview &lt;zone&gt; &lt;scene&gt; &lt;x&gt; &lt;y&gt; &lt;sceneW&gt; &lt;sceneH&gt;: open the zoomed map (from gameplay
        /// too) and centre it on that scene position.</summary>
        private IEnumerator MapView(string[] p)
        {
            var ok = new bool[1];
            yield return ToZoomedMap("MAPVIEW", ok);
            if (!ok[0] || !TryMapTarget(p, "MAPVIEW", out var local)) yield break;
            CentreMapOn(local);
            yield return null;
            Write($"MAPVIEW {p[2]} ({p[3]},{p[4]}) at map {local}");
        }

        /// <summary>mapmark &lt;zone&gt; &lt;scene&gt; &lt;x&gt; &lt;y&gt; &lt;sceneW&gt; &lt;sceneH&gt; &lt;markerType&gt;: open the zoomed map
        /// and the marker menu as needed, put the placement box on that scene position and run the game's own
        /// PlaceMarker, as if Submit was pressed there. Refuses when a placed marker is already that close,
        /// since Submit on a marker would remove it. A marker menu this command opened is closed again.</summary>
        private IEnumerator MapMark(string[] p)
        {
            int type = int.Parse(p[7]);
            var ok = new bool[1];
            yield return ToZoomedMap("MAPMARK", ok);
            if (!ok[0] || !TryMapTarget(p, "MAPMARK", out var local)) yield break;
            var placed = PlayerData.instance.GetPlacedMarkers(null);
            foreach (var list in placed)
                foreach (var v in list.List)
                    if ((v - local).magnitude < 0.25f) { Write($"MAPMARK {p[2]}: a marker is already at {v} (target {local})"); yield break; }
            if (type < 0 || type >= placed.Length || placed[type].List.Count >= 9) { Write($"MAPMARK {p[2]}: marker type {type} is used up or does not exist"); yield break; }

            bool opened = false;
            if (OpenMarkerMenu() == null)
            {
                yield return Press(Key.Z, 3);
                yield return WaitFor(() => OpenMarkerMenu() != null && ZoomRoutine(OpenMap()) == null, 3f, ok);
                if (!ok[0]) { Write($"MAPMARK could not open the marker menu (are markers bought?): {State()}"); yield break; }
                opened = true;
            }
            var menu = OpenMarkerMenu();
            var map = GameManager.instance.gameMap;
            // Pan the map so the target sits under the cursor, then move the cursor the rest of the way.
            CentreMapOn(local);
            Vector3 target = map.transform.TransformPoint(new Vector3(local.x, local.y, 0f));
            Vector3 off = target - menu.placementBox.transform.position;
            menu.placementCursor.transform.position += new Vector3(off.x, off.y, 0f);

            SelectedMarker(menu) = type;
            int before = placed[type].List.Count;
            PlaceMarkerMethod.Invoke(menu, null);
            var after = PlayerData.instance.GetPlacedMarkers(null)[type].List;
            Write(after.Count > before
                ? $"MAPMARK {p[2]} type={type} at {after[after.Count - 1]} (target {local})"
                : $"MAPMARK {p[2]}: the game did not place it");
            if (opened)
            {
                yield return Wait(0.4f);
                yield return Press(Key.Escape, 3);
                yield return WaitFor(() => MapZoomedIn(OpenMap()), 3f, ok);
                CentreMapOn(local);
            }
        }

        private static readonly AccessTools.FieldRef<MapMarkerMenu, List<GameObject>> CollidingMarkers =
            AccessTools.FieldRefAccess<MapMarkerMenu, List<GameObject>>("collidingMarkers");
        private static readonly System.Reflection.MethodInfo RemoveMarkerMethod =
            AccessTools.Method(typeof(MapMarkerMenu), "RemoveMarker");

        /// <summary>mapunmark &lt;zone&gt; &lt;scene&gt; &lt;x&gt; &lt;y&gt; &lt;sceneW&gt; &lt;sceneH&gt;: remove the placed marker at that
        /// scene position with the game's own RemoveMarker, as if Submit was pressed on it. Only a marker within
        /// the same distance mapmark refuses to place at.</summary>
        private IEnumerator MapUnmark(string[] p)
        {
            var ok = new bool[1];
            yield return ToZoomedMap("MAPUNMARK", ok);
            if (!ok[0] || !TryMapTarget(p, "MAPUNMARK", out var local)) yield break;
            var lists = PlayerData.instance.GetPlacedMarkers(null);
            var hit = lists.SelectMany(l => l.List).Where(v => (v - local).magnitude < 0.25f).ToList();
            if (hit.Count == 0) { Write($"MAPUNMARK {p[2]}: no marker at {local}"); yield break; }
            int before = lists.Sum(l => l.List.Count);

            bool opened = false;
            if (OpenMarkerMenu() == null)
            {
                yield return Press(Key.Z, 3);
                yield return WaitFor(() => OpenMarkerMenu() != null && ZoomRoutine(OpenMap()) == null, 3f, ok);
                if (!ok[0]) { Write($"MAPUNMARK could not open the marker menu: {State()}"); yield break; }
                opened = true;
            }
            var menu = OpenMarkerMenu();
            var map = GameManager.instance.gameMap;
            CentreMapOn(local);
            Vector3 target = map.transform.TransformPoint(new Vector3(local.x, local.y, 0f));
            Vector3 off = target - menu.placementBox.transform.position;
            menu.placementCursor.transform.position += new Vector3(off.x, off.y, 0f);
            // The placement box finds the marker through its trigger: give physics a moment.
            yield return WaitFor(() => CollidingMarkers(menu).Count > 0, 1f, ok);
            if (ok[0]) RemoveMarkerMethod.Invoke(menu, null);
            int after = PlayerData.instance.GetPlacedMarkers(null).Sum(l => l.List.Count);
            Write(after < before ? $"MAPUNMARK {p[2]} removed {hit[0]}" : $"MAPUNMARK {p[2]}: the cursor did not reach the marker");
            if (opened)
            {
                yield return Wait(0.4f);
                yield return Press(Key.Escape, 3);
                yield return WaitFor(() => MapZoomedIn(OpenMap()), 3f, ok);
            }
        }

        private static void MapMarks()
        {
            var placed = PlayerData.instance.GetPlacedMarkers(null);
            for (int i = 0; i < placed.Length; i++)
                Write($"MAPMARKS type {i}: {string.Join(" ", placed[i].List.Select(v => $"({v.x:0.00},{v.y:0.00})"))}");
        }
    }
}

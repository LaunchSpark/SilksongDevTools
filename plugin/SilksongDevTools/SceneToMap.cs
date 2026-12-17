using System;
using GlobalEnums;
using HarmonyLib;
using UnityEngine;

namespace SilksongDevTools
{
    /// <summary>A point in a scene, in GameMap local space, with the game's own corpse-marker conversion
    /// (GameMap.GetMapZoneFromSceneName, GetSceneInfo and GetMapPosition, all private).</summary>
    public static class SceneToMap
    {
        private delegate void GetSceneInfoFn(GameMap map, string sceneName, MapZone zone,
            out GameMapScene scene, out GameObject sceneObj, out Vector2 scenePos);

        private delegate Vector2 GetMapPositionFn(GameMap map, Vector2 positionInScene, GameMapScene scene,
            GameObject sceneObj, Vector2 scenePos, Vector2 sceneSize);

        private delegate MapZone GetMapZoneFromSceneNameFn(GameMap map, string sceneName);

        private static readonly GetSceneInfoFn GetSceneInfo =
            AccessTools.MethodDelegate<GetSceneInfoFn>(AccessTools.Method(typeof(GameMap), "GetSceneInfo"));

        private static readonly GetMapPositionFn GetMapPosition =
            AccessTools.MethodDelegate<GetMapPositionFn>(AccessTools.Method(typeof(GameMap), "GetMapPosition"));

        private static readonly GetMapZoneFromSceneNameFn GetMapZoneFromSceneName =
            AccessTools.MethodDelegate<GetMapZoneFromSceneNameFn>(AccessTools.Method(typeof(GameMap), "GetMapZoneFromSceneName"));

        /// <summary>The position of <paramref name="pos"/> (the scene's own world coordinates) in a scene whose
        /// tilemap is <paramref name="sceneSize"/>. The map files a room under the zone the game finds for the
        /// scene name; <paramref name="zone"/> (a MapZone name or number) is the fallback. False when the map
        /// has no room for the scene.</summary>
        public static bool TryGetMapPosition(GameMap map, string zone, string scene, Vector2 pos, Vector2 sceneSize, out Vector2 local)
        {
            local = default;
            var z = GetMapZoneFromSceneName(map, scene);
            if (z == MapZone.NONE && !Enum.TryParse(zone, out z)) return false;
            GetSceneInfo(map, scene, z, out var gs, out var obj, out var scenePos);
            if (obj == null) return false;
            local = GetMapPosition(map, pos, gs, obj, scenePos, sceneSize);
            return local != new Vector2(-1000f, -1000f);
        }
    }
}

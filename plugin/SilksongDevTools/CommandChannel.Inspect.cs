using System;
using System.Collections;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using UnityEngine;

namespace SilksongDevTools
{
    /// <summary>Commands that look at loaded objects: sprites, sheet, tree, used, cams, text, glyphs, items.</summary>
    internal partial class CommandChannel
    {
        private static IEnumerable<Sprite> MatchingSprites(string pattern, int max)
        {
            // "tex=<regex>" matches the sprite's texture (atlas) name instead of the sprite name.
            bool byTex = pattern.StartsWith("tex=", StringComparison.OrdinalIgnoreCase);
            var re = new System.Text.RegularExpressions.Regex(byTex ? pattern.Substring(4) : pattern, System.Text.RegularExpressions.RegexOptions.IgnoreCase);
            return Resources.FindObjectsOfTypeAll<Sprite>().Where(sp => sp != null
                    && re.IsMatch(byTex ? (sp.texture != null ? sp.texture.name : "") : sp.name))
                .GroupBy(sp => sp.name + "|" + sp.textureRect).Select(g => g.First())
                .OrderBy(sp => sp.name, StringComparer.Ordinal).Take(max);
        }

        private static void ListSprites(string pattern, int max)
        {
            int n = 0;
            foreach (var sp in MatchingSprites(pattern, max))
            {
                Write($"SPRITE {sp.name} rect={sp.rect.width}x{sp.rect.height} ppu={sp.pixelsPerUnit} tex={(sp.texture != null ? sp.texture.name : "-")}");
                n++;
            }
            Write($"SPRITES {n} matching '{pattern}'");
        }

        /// <summary>Copies a (usually unreadable) texture into a readable one via a render texture.</summary>
        private static Texture2D Readable(Texture2D src, Dictionary<Texture2D, Texture2D> cache)
        {
            if (cache.TryGetValue(src, out var r)) return r;
            var rt = RenderTexture.GetTemporary(src.width, src.height, 0, RenderTextureFormat.ARGB32);
            var prev = RenderTexture.active;
            Graphics.Blit(src, rt);
            RenderTexture.active = rt;
            r = new Texture2D(src.width, src.height, TextureFormat.RGBA32, false);
            r.ReadPixels(new Rect(0, 0, src.width, src.height), 0, 0);
            r.Apply();
            RenderTexture.active = prev;
            RenderTexture.ReleaseTemporary(rt);
            cache[src] = r;
            return r;
        }

        private IEnumerator Sheet(string pattern, string name, int max)
        {
            yield return new WaitForEndOfFrame();
            const int cell = 128, cols = 8;
            var sprites = MatchingSprites(pattern, max).Where(sp => sp.texture != null).ToList();
            int rows = Math.Max(1, (sprites.Count + cols - 1) / cols);
            var sheet = new Texture2D(cols * cell, rows * cell, TextureFormat.RGBA32, false);
            var bg = Enumerable.Repeat(new Color(0.15f, 0.15f, 0.2f, 1f), sheet.width * sheet.height).ToArray();
            sheet.SetPixels(bg);
            var cache = new Dictionary<Texture2D, Texture2D>();
            try
            {
                for (int i = 0; i < sprites.Count; i++)
                {
                    var sp = sprites[i];
                    var tex = Readable(sp.texture, cache);
                    var tr = sp.textureRect;
                    float scale = Math.Min((cell - 8) / tr.width, (cell - 8) / tr.height);
                    int w = Math.Max(1, (int)(tr.width * scale)), h = Math.Max(1, (int)(tr.height * scale));
                    int cx = (i % cols) * cell + (cell - w) / 2, cy = (rows - 1 - i / cols) * cell + (cell - h) / 2;
                    for (int y = 0; y < h; y++)
                        for (int x = 0; x < w; x++)
                        {
                            var c = tex.GetPixel((int)(tr.x + x / scale), (int)(tr.y + y / scale));
                            if (c.a <= 0.02f) continue;
                            var under = sheet.GetPixel(cx + x, cy + y);
                            sheet.SetPixel(cx + x, cy + y, Color.Lerp(under, new Color(c.r, c.g, c.b, 1f), c.a));
                        }
                    Write($"CELL {i} (row {i / cols}, col {i % cols}) {sp.name} {tr.width}x{tr.height}");
                }
                sheet.Apply();
                string path = Path.Combine(Dir, name + ".png");
                File.WriteAllBytes(path, sheet.EncodeToPNG());
                Write($"SHEET {path} ({sprites.Count} sprites, {cols} per row)");
            }
            finally
            {
                Destroy(sheet);
                foreach (var t in cache.Values) Destroy(t);
            }
        }


        private static void Tree(string args)
        {
            var parts = args.Split(new[] { ' ' }, StringSplitOptions.RemoveEmptyEntries);
            int depth = 2;
            string name = args;
            if (parts.Length > 1 && int.TryParse(parts[parts.Length - 1], out var d))
            {
                depth = d;
                name = string.Join(" ", parts.Take(parts.Length - 1));
            }
            var roots = Resources.FindObjectsOfTypeAll<Transform>().Where(t => t != null && t.name == name && t.gameObject.scene.IsValid()).Take(5).ToList();
            if (roots.Count == 0) Write($"TREE no loaded object named '{name}'");
            foreach (var r in roots) Dump(r, 0, depth, PathOf(r));
        }

        private static string PathOf(Transform t) => t.parent == null ? t.name : PathOf(t.parent) + "/" + t.name;

        private static void Dump(Transform t, int level, int depth, string label)
        {
            var comps = t.GetComponents<Component>().Where(c => c != null && !(c is Transform)).Select(c => c.GetType().Name);
            var sr = t.GetComponent<SpriteRenderer>();
            string extra = sr != null ? $" sprite={(sr.sprite != null ? sr.sprite.name : "-")} sort={sr.sortingLayerName}/{sr.sortingOrder} color={sr.color}" : "";
            Write($"TREE {new string(' ', level * 2)}{label} [layer {t.gameObject.layer} {LayerMask.LayerToName(t.gameObject.layer)}] "
                  + $"{(t.gameObject.activeInHierarchy ? "on" : "off")} lpos={t.localPosition} lscale={t.localScale} {{{string.Join(",", comps)}}}{extra}");
            if (level >= depth) return;
            for (int i = 0; i < t.childCount && i < 40; i++) Dump(t.GetChild(i), level + 1, depth, t.GetChild(i).name);
            if (t.childCount > 40) Write($"TREE {new string(' ', (level + 1) * 2)}... {t.childCount - 40} more children");
        }

        private static void Used(string typeName)
        {
            var counts = new Dictionary<string, int>();
            foreach (var c in Resources.FindObjectsOfTypeAll<Component>())
            {
                if (c == null || c.GetType().Name != typeName || !c.gameObject.scene.IsValid()) continue;
                foreach (var sr in c.GetComponentsInChildren<SpriteRenderer>(true))
                {
                    if (sr.sprite == null) continue;
                    counts.TryGetValue(sr.sprite.name, out var n);
                    counts[sr.sprite.name] = n + 1;
                }
            }
            foreach (var kv in counts.OrderBy(kv => kv.Key, StringComparer.Ordinal))
                Write($"USED {kv.Key} x{kv.Value}");
            Write($"USED {counts.Count} distinct sprites under {typeName}");
        }

        private static void Cams()
        {
            foreach (var c in Resources.FindObjectsOfTypeAll<Camera>().Where(c => c != null && c.gameObject.scene.IsValid()))
            {
                var layers = Enumerable.Range(0, 32).Where(i => (c.cullingMask & (1 << i)) != 0).Select(i => $"{i}:{LayerMask.LayerToName(i)}");
                Write($"CAM {PathOf(c.transform)} {(c.isActiveAndEnabled ? "on" : "off")} depth={c.depth} ortho={c.orthographic} size={c.orthographicSize} "
                      + $"target={(c.targetTexture != null ? c.targetTexture.name : "screen")} mask=[{string.Join(" ", layers)}]");
            }
        }

        /// <summary>For the TextMeshPro objects with this name: their font, size, and which of the characters
        /// the font (with fallbacks) can draw.</summary>
        private static void Glyphs(string objectName, string chars)
        {
            foreach (var t in Resources.FindObjectsOfTypeAll<TMProOld.TMP_Text>().Where(t => t != null && t.name == objectName.Replace('_', ' ')).Take(3))
            {
                var f = t.font;
                string missing = f == null ? chars : new string(chars.Where(c => !f.HasCharacter(c, true)).ToArray());
                Write($"GLYPHS {PathOf(t.transform)} font={(f != null ? f.name : "-")} size={t.fontSize} color={t.color} missing='{missing}'");
            }
            Write("GLYPHS done");
        }

        /// <summary>Loaded CollectableItems and ToolItems whose asset name or display name matches a regex:
        /// asset name, localised display name, icon sprite.</summary>
        private static void Items(string pattern)
        {
            var rx = new System.Text.RegularExpressions.Regex(pattern, System.Text.RegularExpressions.RegexOptions.IgnoreCase);
            foreach (var it in Resources.FindObjectsOfTypeAll<CollectableItem>())
            {
                string dn = null;
                Sprite icon = null;
                try { dn = it.GetDisplayName(CollectableItem.ReadSource.Inventory); icon = it.GetIcon(CollectableItem.ReadSource.Inventory); } catch { }
                if (!rx.IsMatch(it.name) && !(dn != null && rx.IsMatch(dn))) continue;
                Write($"ITEM collectable {it.name} [{it.GetType().Name}] name='{dn}' icon={(icon != null ? icon.name : "-")}");
            }
            foreach (var t in Resources.FindObjectsOfTypeAll<ToolItem>())
            {
                string dn = null;
                Sprite icon = null;
                try { dn = t.DisplayName; icon = t.InventorySpriteBase; } catch { }
                if (!rx.IsMatch(t.name) && !(dn != null && rx.IsMatch(dn))) continue;
                Write($"ITEM tool {t.name} [{t.GetType().Name}] name='{dn}' icon={(icon != null ? icon.name : "-")}");
            }
            foreach (var r in Resources.FindObjectsOfTypeAll<EnemyJournalRecord>())
            {
                string dn = null;
                try { dn = r.DisplayName; } catch { }
                if (!rx.IsMatch(r.name) && !(dn != null && rx.IsMatch(dn))) continue;
                Write($"ITEM journal {r.name} name='{dn}' icon={(r.IconSprite != null ? r.IconSprite.name : "-")}");
            }
            Write("ITEMS done");
        }

        private static void Text(string objectName, int max)
        {
            foreach (var t in Resources.FindObjectsOfTypeAll<TMProOld.TMP_Text>().Where(t => t != null && t.name == objectName.Replace('_', ' ') && t.gameObject.scene.IsValid()).Take(max))
            {
                var r = t.GetComponent<Renderer>();
                Write($"TEXT {PathOf(t.transform)} '{t.text}' size={t.fontSize} color={t.color} bounds={t.textBounds.size} "
                      + $"renderer={(r != null ? (r.enabled ? "on" : "off") + " " + r.sortingLayerName + "/" + r.sortingOrder + " mat=" + (r.sharedMaterial != null ? r.sharedMaterial.name : "-") : "-")}");
            }
        }
    }
}

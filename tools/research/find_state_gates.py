"""Find what could switch objects on or off with game state, across scene bundles.

Usage: python -I find_state_gates.py <scenes_dir> <out.json> --field <name> [--glob <scene_glob>]

The objects to check are the GameObjects carrying a MonoBehaviour with the serialized field <name> (the
script's class lives in another file, so a field identifies it: reelbugGroupPersistent finds reelbug water and
lava). For each one it reports:
  - gates: components on the object or any parent with condition fields (DeactivateIfPlayerdataTrue and
    friends: boolName, a PlayerDataTest, a scene bool ...), with those fields;
  - parentFsms: PlayMaker FSMs on parent GameObjects (they may switch their children);
  - refs: components outside the object's own subtree that reference it or a parent (find_refs.py).
An object that is active in the saved scene can still be gated: a DeactivateIfPlayerdata* component switches
it off at runtime.
"""
import argparse
import fnmatch
import json
import os
import warnings
from functools import partial
from multiprocessing import Pool

warnings.filterwarnings("ignore")
import UnityPy  # noqa: E402

UnityPy.config.FALLBACK_UNITY_VERSION = "6000.0.61f1"

# Field names that mark a condition. Matched case-insensitively as substrings, on top-level fields only.
CONDITION_WORDS = ("boolname", "intname", "playerdata", "test", "condition", "pdbool", "pdint", "fieldname",
                   "persistent", "scenebool", "variablename", "questname", "requiredstate")


def condition_fields(tt):
    out = {}
    for k, v in tt.items():
        if k.startswith("m_"):
            continue
        if any(w in k.lower() for w in CONDITION_WORDS):
            out[k] = v
    return out


def walk_refs(v, targets, hits):
    if isinstance(v, dict):
        if "m_PathID" in v and v.get("m_FileID", 0) == 0 and v["m_PathID"] in targets:
            hits.add(v["m_PathID"])
        for x in v.values():
            walk_refs(x, targets, hits)
    elif isinstance(v, list):
        for x in v:
            walk_refs(x, targets, hits)


def scan_bundle(path, field):
    scene = os.path.splitext(os.path.basename(path))[0]
    try:
        env = UnityPy.load(path)
    except Exception as e:  # noqa: BLE001
        return scene, [], f"load error: {e}"
    found = []
    for f in env.files.values():
        for sf in getattr(f, "files", {f.name: f}).values():
            objs = getattr(sf, "objects", None)
            if not objs:
                continue
            tts = {}
            for pid, o in objs.items():
                if o.type.name in ("GameObject", "Transform", "MonoBehaviour"):
                    try:
                        tts[pid] = o.read_typetree()
                    except Exception:  # noqa: BLE001
                        pass
            go_of = {pid: t["m_GameObject"]["m_PathID"] for pid, t in tts.items() if "m_GameObject" in t}
            tr_of = {go: pid for pid, go in go_of.items() if objs[pid].type.name == "Transform"}
            comps_of = {}
            for pid, go in go_of.items():
                comps_of.setdefault(go, []).append(pid)

            def parent_go(go_pid):
                tr = tr_of.get(go_pid)
                fa = tts[tr]["m_Father"]["m_PathID"] if tr is not None else 0
                return go_of.get(fa) if fa else None

            def path_of(go_pid):
                names = []
                while go_pid is not None:
                    names.append(tts[go_pid]["m_Name"])
                    go_pid = parent_go(go_pid)
                return "/".join(reversed(names))

            def subtree(go_pid):
                out, stack = set(), [go_pid]
                while stack:
                    g = stack.pop()
                    out.add(g)
                    tr = tr_of.get(g)
                    if tr is not None:
                        stack.extend(go_of[c["m_PathID"]] for c in tts[tr]["m_Children"] if c["m_PathID"] in go_of)
                return out

            for pid, tt in tts.items():
                if objs[pid].type.name != "MonoBehaviour" or field not in tt:
                    continue
                src_go = tt["m_GameObject"]["m_PathID"]
                chain, g = [], src_go
                while g is not None:
                    chain.append(g)
                    g = parent_go(g)
                gates, parent_fsms = [], []
                for g in chain:
                    for c in comps_of.get(g, []):
                        if objs[c].type.name != "MonoBehaviour" or field in tts.get(c, {}):
                            continue
                        ct = tts[c]
                        if "fsm" in ct and isinstance(ct["fsm"], dict):
                            if g != src_go:
                                parent_fsms.append({"go": path_of(g), "fsm": ct["fsm"].get("name")})
                            continue
                        cond = condition_fields(ct)
                        if cond:
                            # The script's class lives in another file; its field names identify it
                            # (DeactivateIfPlayerdataTrue has waitForStart, ...False does not).
                            keys = sorted(k for k in ct if not k.startswith("m_"))
                            gates.append({"go": path_of(g), "fields": cond, "keys": keys})
                own = subtree(src_go)
                targets = {}
                for g in chain:
                    targets[g] = path_of(g)
                    tr = tr_of.get(g)
                    if tr is not None:
                        targets[tr] = path_of(g)
                refs = []
                for cpid, ct in tts.items():
                    if objs[cpid].type.name != "MonoBehaviour" or go_of.get(cpid) in own:
                        continue
                    hits = set()
                    walk_refs({k: v for k, v in ct.items() if k != "m_GameObject"}, targets, hits)
                    if hits:
                        fsm = ct["fsm"].get("name") if isinstance(ct.get("fsm"), dict) else None
                        refs.append({"from": path_of(go_of[cpid]) if cpid in go_of else "?", "fsm": fsm,
                                     "to": sorted({targets[h] for h in hits})})
                found.append({"scene": scene, "go": tts[src_go]["m_Name"], "path": path_of(src_go),
                              "active": bool(tts[src_go].get("m_IsActive", 1)),
                              "gates": gates, "parentFsms": parent_fsms, "refs": refs})
    return scene, found, None


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("scenes_dir")
    ap.add_argument("out")
    ap.add_argument("--field", required=True, help="serialized field that identifies the component to check")
    ap.add_argument("--glob", default="*.bundle", help="scene bundle file pattern")
    args = ap.parse_args()
    paths = sorted(os.path.join(args.scenes_dir, n) for n in os.listdir(args.scenes_dir) if fnmatch.fnmatch(n, args.glob))
    results, errors = [], {}
    with Pool(4) as pool:
        for i, (scene, found, err) in enumerate(pool.imap_unordered(partial(scan_bundle, field=args.field), paths), 1):
            results.extend(found)
            if err:
                errors[scene] = err
            if i % 50 == 0:
                print(f"{i}/{len(paths)} bundles, {len(results)} objects", flush=True)
    results.sort(key=lambda r: (r["scene"], r["path"]))
    with open(args.out, "w", encoding="utf-8") as fh:
        json.dump({"field": args.field, "objects": results, "errors": errors}, fh, indent=1)
    flagged = [r for r in results if r["gates"] or r["parentFsms"] or r["refs"]]
    print(f"done: {len(paths)} bundles, {len(results)} objects, {len(flagged)} with gates, parent FSMs or refs, "
          f"{len(errors)} errors")


if __name__ == "__main__":
    main()

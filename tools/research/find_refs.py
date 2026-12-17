"""List every MonoBehaviour in a scene bundle that references a GameObject (or one of its parents),
to find what switches an inactive object on.

Usage: python -I find_refs.py <scene.bundle> <GameObject name> [--dump-fsms <out_dir>]

For each referencing component prints its GameObject path, the field paths that hold the reference and,
for PlayMakerFSMs, the FSM name. With --dump-fsms, also writes each referencing FSM decoded by fsm_dump.
"""
import os
import sys
import warnings

warnings.filterwarnings("ignore")
import UnityPy  # noqa: E402

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fsm_dump  # noqa: E402

UnityPy.config.FALLBACK_UNITY_VERSION = "6000.0.61f1"


def walk(v, path, hits, targets):
    if isinstance(v, dict):
        if "m_PathID" in v and v.get("m_FileID", 0) == 0 and v["m_PathID"] in targets:
            hits.append((path, targets[v["m_PathID"]]))
        for k, x in v.items():
            walk(x, f"{path}.{k}", hits, targets)
    elif isinstance(v, list):
        for i, x in enumerate(v):
            walk(x, f"{path}[{i}]", hits, targets)


def main():
    bundle, go_name = sys.argv[1], sys.argv[2]
    dump_dir = sys.argv[sys.argv.index("--dump-fsms") + 1] if "--dump-fsms" in sys.argv else None
    env = UnityPy.load(bundle)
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

            def path_of(go_pid):
                names, t = [], tr_of.get(go_pid)
                while t:
                    names.append(tts[go_of[t]]["m_Name"])
                    t = tts[t]["m_Father"]["m_PathID"]
                return "/".join(reversed(names))

            for go_pid, t in list(tts.items()):
                if objs[go_pid].type.name != "GameObject" or t["m_Name"] != go_name:
                    continue
                targets, tr = {}, tr_of.get(go_pid)
                while tr:  # the object, its Transform and every ancestor (and their Transforms)
                    g = go_of[tr]
                    label = "self" if g == go_pid else f"ancestor {tts[g]['m_Name']}"
                    targets[g], targets[tr] = label, label + " (Transform)"
                    tr = tts[tr]["m_Father"]["m_PathID"]
                print(f"== {path_of(go_pid)} (active={t.get('m_IsActive')})")
                for pid, mt in tts.items():
                    if objs[pid].type.name != "MonoBehaviour":
                        continue
                    hits = []
                    walk({k: v for k, v in mt.items() if k != "m_GameObject"}, "", hits, targets)
                    if not hits:
                        continue
                    fsm = mt["fsm"].get("name") if isinstance(mt.get("fsm"), dict) else None
                    fields = sorted(k for k in mt if not k.startswith("m_"))[:8]
                    print(f"  {path_of(go_of[pid])}  fsm={fsm!r}  fields={fields}")
                    for p, label in hits[:6]:
                        print(f"      {p} -> {label}")
                    if fsm and dump_dir:
                        os.makedirs(dump_dir, exist_ok=True)
                        safe = "".join(ch if ch.isalnum() else "_" for ch in f"{go_name}__{path_of(go_of[pid])}__{fsm}")
                        with open(os.path.join(dump_dir, safe + ".txt"), "w", encoding="utf-8") as fh:
                            fh.write(fsm_dump.dump(mt["fsm"]))


if __name__ == "__main__":
    main()

"""Find PlayMakerFSMs in bundles whose actions match a pattern and dump their typetrees.

Usage: python -I find_fsms.py <out_dir> <regex over action type names> <bundle>...
"""
import json
import os
import re
import sys
import warnings

warnings.filterwarnings("ignore")
import UnityPy  # noqa: E402

UnityPy.config.FALLBACK_UNITY_VERSION = "6000.0.61f1"


def main():
    out_dir, pattern, *bundles = sys.argv[1:]
    rx = re.compile(pattern)
    os.makedirs(out_dir, exist_ok=True)
    for path in bundles:
        env = UnityPy.load(path)
        hits = 0
        for obj in env.objects:
            if obj.type.name != "MonoBehaviour":
                continue
            try:
                tt = obj.read_typetree()
            except Exception:  # noqa: BLE001
                continue
            fsm = tt.get("fsm")
            if not isinstance(fsm, dict):
                continue
            actions = {a for s in fsm.get("states", []) for a in s["actionData"]["actionNames"]}
            matched = sorted(a.split(".")[-1] for a in actions if rx.search(a))
            if not matched:
                continue
            go = "?"
            try:
                go = obj.assets_file.objects[tt["m_GameObject"]["m_PathID"]].read_typetree()["m_Name"]
            except Exception:  # noqa: BLE001
                pass
            hits += 1
            safe = "".join(ch if ch.isalnum() or ch in " -_" else "_" for ch in f"{go}__{fsm['name']}")
            with open(os.path.join(out_dir, f"{safe}.json"), "w", encoding="utf-8") as fh:
                json.dump({"bundle": os.path.basename(path), "go": go, "typetree": tt}, fh, default=str, indent=1)
            print(f"{os.path.basename(path)}: GO '{go}' FSM '{fsm['name']}' -> {matched}")
        print(f"{os.path.basename(path)}: {hits} matching FSMs", flush=True)


if __name__ == "__main__":
    main()

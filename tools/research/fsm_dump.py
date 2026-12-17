"""Render a PlayMakerFSM typetree as readable text: variables, global transitions, and each state's actions
(with their parameters) and transitions. Reads a JSON file from find_fsms.py, or any dumped PlayMakerFSM typetree.

Usage: python -I fsm_dump.py <fsm_sample.json> [state name filter]
"""
import json
import struct
import sys

# HutongGames.PlayMaker.ParamDataType (from PlayMaker.dll)
PDT = ["Integer", "Boolean", "Float", "String", "Color", "ObjectReference", "LayerMask", "Enum",
       "Vector2", "Vector3", "Vector4", "Rect", "Array", "Character", "AnimationCurve", "FsmFloat",
       "FsmInt", "FsmBool", "FsmString", "FsmGameObject", "FsmOwnerDefault", "FunctionCall",
       "FsmAnimationCurve", "FsmEvent", "FsmObject", "FsmColor", "Unsupported", "GameObject",
       "FsmVector3", "LayoutOption", "FsmRect", "FsmEventTarget", "FsmMaterial", "FsmTexture",
       "Quaternion", "FsmQuaternion", "FsmProperty", "FsmVector2", "FsmTemplateControl", "FsmVar",
       "CustomClass", "FsmArray", "FsmEnum"]

LISTS = {
    "FsmFloat": "fsmFloatParams", "FsmInt": "fsmIntParams", "FsmBool": "fsmBoolParams",
    "FsmString": "fsmStringParams", "FsmGameObject": "fsmGameObjectParams",
    "FsmOwnerDefault": "fsmOwnerDefaultParams", "FsmObject": "fsmObjectParams",
    "FsmVar": "fsmVarParams", "FsmEnum": "fsmEnumParams", "FsmVector2": "fsmVector2Params",
    "FsmVector3": "fsmVector3Params", "FsmColor": "fsmColorParams", "FsmArray": "fsmArrayParams",
    "FsmProperty": "fsmPropertyParams", "FsmEventTarget": "fsmEventTargetParams",
    "LayerMask": "layerMaskParams", "FunctionCall": "functionCallParams",
    "FsmAnimationCurve": "animationCurveParams", "ObjectReference": "unityObjectParams",
    "String": "stringParams", "FsmRect": "fsmRectParams", "FsmQuaternion": "fsmQuaternionParams",
    "FsmTemplateControl": "fsmTemplateControlParams",
}


def short(v):
    if isinstance(v, dict):
        if v.get("useVariable"):
            return f"${v.get('name')}"
        if "value" in v:
            return short(v["value"])
        if "m_PathID" in v:
            return f"<obj {v['m_PathID']}>" if v["m_PathID"] else "null"
        if "ownerOption" in v:
            return "Owner" if v["ownerOption"] == 0 else short(v.get("gameObject"))
        if "variableName" in v:  # FsmVar
            return f"${v['variableName']}" if v.get("useVariable") else short({k: v[k] for k in v if k.endswith("Value") and v[k] not in (0, 0.0, "", None)})
        return "{" + ", ".join(f"{k}={short(x)}" for k, x in v.items() if x not in ("", None)) + "}"
    if isinstance(v, float):
        return f"{v:g}"
    return str(v)


# Fsm dataVersion 1 packs these into byteData as <value bytes><useVariable:1><variable name>
# (HutongGames.PlayMaker.FsmUtility.ByteArrayToFsm*).
V1_PACKED = {"FsmFloat": (4, "<f"), "FsmInt": (4, "<i"), "FsmBool": (1, "<?"),
             "FsmVector2": (8, "<2f"), "FsmVector3": (12, "<3f"), "FsmColor": (16, "<4f")}


def param_value(ad, ptype, pos, size, data_version=2):
    raw = bytes(ad["byteData"])
    if data_version <= 1 and ptype in V1_PACKED:
        n, fmt = V1_PACKED[ptype]
        name = raw[pos + n + 1:pos + size].decode("utf-8", "replace")
        if name:
            return f"${name}"
        val = struct.unpack_from(fmt, raw, pos)
        val = val[0] if len(val) == 1 else tuple(round(x, 4) for x in val)
        return f"{val:g}" if isinstance(val, float) else val
    if ptype in ("Integer", "Enum", "Character"):
        return struct.unpack_from("<i", raw, pos)[0]
    if ptype == "Boolean":
        return bool(raw[pos])
    if ptype == "Float":
        return f"{struct.unpack_from('<f', raw, pos)[0]:g}"
    if ptype == "FsmEvent":
        if data_version > 1:  # ActionData.GetStringParam
            sp = ad.get("stringParams", [])
            return "event:" + (sp[pos] if pos < len(sp) else "")
        return "event:" + raw[pos:pos + size].decode("utf-8", "replace")
    key = LISTS.get(ptype)
    if key and key in ad and pos < len(ad[key]):
        return short(ad[key][pos])
    if ptype in ("Vector2", "Vector3", "Vector4", "Color", "Rect", "Quaternion"):
        n = {"Vector2": 2, "Vector3": 3}.get(ptype, 4)
        return tuple(round(x, 4) for x in struct.unpack_from(f"<{n}f", raw, pos))
    return f"<{ptype}@{pos}>"


def dump(fsm, state_filter=None):
    lines = [f"FSM '{fsm['name']}'  start={fsm['startState']}"]
    for kind, vals in fsm["variables"].items():
        if isinstance(vals, list) and vals:
            lines.append(f"  {kind}: " + ", ".join(f"{x.get('name')}={short(x.get('value'))}" for x in vals if isinstance(x, dict)))
    for gt in fsm.get("globalTransitions", []):
        lines.append(f"  GLOBAL {gt['fsmEvent']['name']} -> {gt['toState']}")
    for s in fsm["states"]:
        if state_filter and state_filter.lower() not in s["name"].lower():
            continue
        ad = s["actionData"]
        lines.append(f"\n[{s['name']}]")
        starts = ad["actionStartIndex"] + [len(ad["paramName"])]
        for i, aname in enumerate(ad["actionNames"]):
            enabled = ad["actionEnabled"][i] if i < len(ad["actionEnabled"]) else True
            parts = []
            for p in range(starts[i], starts[i + 1]):
                ptype = PDT[ad["paramDataType"][p]]
                try:
                    val = param_value(ad, ptype, ad["paramDataPos"][p], ad["paramByteDataSize"][p],
                                      fsm.get("dataVersion", 2))
                except Exception as e:  # noqa: BLE001
                    val = f"<err {e}>"
                parts.append(f"{ad['paramName'][p]}={val}")
            flag = "" if enabled else " (DISABLED)"
            lines.append(f"  - {aname.split('.')[-1]}{flag}: " + "; ".join(parts))
        for t in s["transitions"]:
            lines.append(f"    on {t['fsmEvent']['name']} -> {t['toState']}")
    return "\n".join(lines)


if __name__ == "__main__":
    data = json.load(open(sys.argv[1], encoding="utf-8"))
    tt = data.get("typetree", data)
    print(dump(tt["fsm"] if "fsm" in tt else tt, sys.argv[2] if len(sys.argv) > 2 else None))

"""Round 37 Phase 5: official CBDT ITR JSON schemas (AY 2026-27) - skeleton builder, value overlay and validation in plain words."""
import json
import os
from functools import lru_cache

from jsonschema import Draft4Validator

DIR = os.path.join(os.path.dirname(__file__), "assets", "itr_schemas")
FILES = {"ITR-3": "ITR-3_2026_Main_V1.1.json", "ITR-4": "ITR-4_2026_Main_V1.1.json", "ITR-5": "ITR-5_2026_Main_V1.1.json", "ITR-6": "ITR-6_2026_Main_V1.0.json", "ITR-7": "ITR-7_2026_Main_V0.1.json"}
VERSION = {k: v.rsplit("_", 1)[1].replace(".json", "") for k, v in FILES.items()}
DRAFT = {"ITR-7"}
ROOT = {"ITR-3": "ITR3", "ITR-4": "ITR4", "ITR-5": "ITR5", "ITR-6": "ITR6", "ITR-7": "ITR7"}


@lru_cache(maxsize=5)
def schema(form: str) -> dict:
    with open(os.path.join(DIR, FILES[form]), encoding="utf-8") as fh:
        return json.load(fh)


def _resolve(sch: dict, node: dict) -> dict:
    while "$ref" in node:
        node = sch["definitions"][node["$ref"].split("/")[-1]]
    return node


def skeleton(sch: dict, node: dict, depth: int = 0):
    """Smallest instance that has every required field: zeros for amounts, first allowed code for lists."""
    node = _resolve(sch, node)
    for k in ("oneOf", "anyOf"):
        if k in node:
            return skeleton(sch, node[k][0], depth + 1)
    if "allOf" in node:
        merged = {k: v for k, v in node.items() if k != "allOf"}
        for sub in node["allOf"]:
            sub = _resolve(sch, sub)
            for k, v in sub.items():
                if k == "properties":
                    merged["properties"] = {**merged.get("properties", {}), **v}
                elif k == "required":
                    merged["required"] = list(dict.fromkeys(merged.get("required", []) + v))
                else:
                    merged.setdefault(k, v)
        return skeleton(sch, merged, depth + 1)
    t = node.get("type")
    if isinstance(t, list):
        t = t[0]
    if "enum" in node:
        return node["enum"][0]
    if t == "object" or "properties" in node:
        props = node.get("properties", {})
        return {k: skeleton(sch, props[k], depth + 1) for k in node.get("required", []) if k in props and depth < 40}
    if t == "array":
        n = node.get("minItems", 0)
        return [skeleton(sch, node.get("items", {}), depth + 1) for _ in range(n)]
    if t in ("integer", "number"):
        return max(0, node.get("minimum", 0)) if node.get("exclusiveMinimum") is not True else node.get("minimum", 0) + 1
    if t == "boolean":
        return False
    return ""


def node_at(sch: dict, path: list) -> dict:
    node = _resolve(sch, sch)
    for p in path:
        node = _resolve(sch, node)
        if isinstance(p, int):
            node = node.get("items", {})
        else:
            for k in ("allOf", "oneOf", "anyOf"):
                if k in node and p not in node.get("properties", {}):
                    for sub in node[k]:
                        sub = _resolve(sch, sub)
                        if p in sub.get("properties", {}):
                            node = sub
                            break
            node = node.get("properties", {}).get(p, {})
    return _resolve(sch, node)


def put(sch: dict, doc: dict, path: str, value):
    """Set a dotted path, creating any missing parent object with its required skeleton. Unknown paths are ignored."""
    parts = [int(p) if p.isdigit() else p for p in path.split(".")]
    cur, trail = doc, []
    for i, p in enumerate(parts[:-1]):
        trail.append(p)
        nxt = parts[i + 1]
        if isinstance(p, int):
            while len(cur) <= p:
                cur.append(skeleton(sch, node_at(sch, trail)))
            cur = cur[p]
            continue
        if not node_at(sch, trail):
            return False
        if p not in cur or not isinstance(cur[p], (dict, list)):
            cur[p] = [] if isinstance(nxt, int) else skeleton(sch, node_at(sch, trail))
            if not isinstance(cur[p], (dict, list)):
                cur[p] = {}
        cur = cur[p]
    last = parts[-1]
    if not node_at(sch, parts):
        return False
    cur[last] = value
    return True


FRIENDLY = {"CityOrTownOrDistrict": "City", "PinCode": "PIN code", "DOB": "Date of birth", "DateOFFormOrIncorp": "Date of formation / incorporation", "PAN": "PAN",
            "AssesseeVerPAN": "PAN of the person signing", "FatherName": "Father's name of the person signing", "Place": "Place of signing", "EmailAddress": "Email",
            "MobileNo": "Mobile number", "SurNameOrOrgName": "Name", "AssesseeVerName": "Name of the person signing", "ResidenceNo": "Flat / door no.",
            "LocalityOrArea": "Area / locality", "StateCode": "State"}


def validate(form: str, doc: dict) -> list:
    sch = schema(form)
    out = []
    for e in sorted(Draft4Validator(sch).iter_errors(doc), key=lambda x: list(x.absolute_path)):
        path = list(e.absolute_path)
        where = " › ".join(str(p) for p in path[1:]) or "Return"
        last = str(path[-1]) if path else ""
        if last in FRIENDLY and e.instance in ("", 0, None):
            out.append({"field": where, "message": f"Fill in {FRIENDLY[last]} in the ITR profile", "profile": True})
            continue
        if e.validator == "required":
            msg = f"{e.message.split(' is a required')[0].strip(chr(39))} is missing"
        elif e.validator == "pattern":
            msg = f"value '{e.instance}' is not in the format the portal expects"
        elif e.validator in ("maxLength", "minLength"):
            msg = f"'{e.instance}' is too {'long' if e.validator == 'maxLength' else 'short'}"
        elif e.validator == "enum":
            msg = f"'{e.instance}' is not one of the codes the portal allows"
        elif e.validator in ("minimum", "maximum"):
            msg = f"{e.instance} is {'below' if e.validator == 'minimum' else 'above'} the allowed limit"
        else:
            msg = e.message[:160]
        out.append({"field": where, "message": msg})
        if len(out) >= 60:
            break
    return out

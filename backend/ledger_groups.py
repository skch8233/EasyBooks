"""Round 28 Phase 2: user-defined ledger subgroups (under the fixed primary groups) and cost categories / cost centres."""
from collections import defaultdict
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from accounting import GROUP_MAP, GROUPS
from auth import ANY, WRITE
from db import NO_ID, audit, clean, db, new_id, now_iso

router = APIRouter(prefix="/api")


class SubgroupIn(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    parent_group: str
    parent_id: Optional[str] = None


async def _subs(bid):
    return {s["id"]: s for s in await db.ledger_subgroups.find({"business_id": bid}, NO_ID).to_list(2000)}


async def paths(bid) -> dict:
    """subgroup id -> 'Parent › Child' path."""
    subs = await _subs(bid)

    def p(s, depth=0):
        par = subs.get(s.get("parent_id"))
        return f"{p(par, depth + 1)} › {s['name']}" if par and depth < 10 else s["name"]
    return {sid: p(s) for sid, s in subs.items()}


async def check_subgroup(bid: str, subgroup_id: Optional[str], group: str):
    if not subgroup_id:
        return None
    s = await db.ledger_subgroups.find_one({"id": subgroup_id, "business_id": bid}, NO_ID)
    if not s:
        raise HTTPException(400, "Subgroup not found")
    if s["parent_group"] != group:
        raise HTTPException(400, f"Subgroup '{s['name']}' belongs to {GROUP_MAP[s['parent_group']]['name']}, not {GROUP_MAP[group]['name']}")
    return subgroup_id


async def _valid(bid, body: SubgroupIn, sid=None):
    if body.parent_group not in GROUP_MAP:
        raise HTTPException(400, "Choose a valid primary group")
    if body.parent_id:
        subs = await _subs(bid)
        par = subs.get(body.parent_id)
        if not par or par["parent_group"] != body.parent_group:
            raise HTTPException(400, "The parent subgroup must be under the same primary group")
        cur, seen = par, 0
        while cur and seen < 12:
            if cur["id"] == sid:
                raise HTTPException(400, "A subgroup cannot be placed under itself")
            cur, seen = subs.get(cur.get("parent_id")), seen + 1
    q = {"business_id": bid, "name_lower": body.name.strip().lower(), **({"id": {"$ne": sid}} if sid else {})}
    if await db.ledger_subgroups.find_one(q) or body.name.strip().lower() in {g["name"].lower() for g in GROUPS}:
        raise HTTPException(400, "A group with this name already exists")


@router.get("/subgroups")
async def list_subgroups(user=Depends(ANY)):
    bid = user["business_id"]
    subs, pth = await _subs(bid), await paths(bid)
    counts = {r["_id"]: r["n"] for r in await db.ledgers.aggregate([{"$match": {"business_id": bid, "active": True, "subgroup_id": {"$ne": None}}},
                                                                      {"$group": {"_id": "$subgroup_id", "n": {"$sum": 1}}}]).to_list(None)}
    return sorted([{**clean(s), "path": pth[s["id"]], "group_name": GROUP_MAP[s["parent_group"]]["name"], "ledgers": counts.get(s["id"], 0)} for s in subs.values()],
                  key=lambda x: (x["group_name"], x["path"]))


@router.post("/subgroups")
async def add_subgroup(body: SubgroupIn, user=Depends(WRITE)):
    await _valid(user["business_id"], body)
    doc = {"id": new_id(), "business_id": user["business_id"], "name": body.name.strip(), "name_lower": body.name.strip().lower(),
           "parent_group": body.parent_group, "parent_id": body.parent_id or None, "created_at": now_iso(), "created_by": user["name"]}
    await db.ledger_subgroups.insert_one({**doc})
    await audit("ledger_subgroup", doc["id"], "create", user, after=clean(doc))
    return clean(doc)


@router.put("/subgroups/{sid}")
async def edit_subgroup(sid: str, body: SubgroupIn, user=Depends(WRITE)):
    bid = user["business_id"]
    old = await db.ledger_subgroups.find_one({"id": sid, "business_id": bid}, NO_ID)
    if not old:
        raise HTTPException(404, "Subgroup not found")
    if body.parent_group != old["parent_group"] and (await db.ledgers.count_documents({"business_id": bid, "subgroup_id": sid})
                                                    or await db.ledger_subgroups.count_documents({"business_id": bid, "parent_id": sid})):
        raise HTTPException(400, "Move its ledgers and subgroups first - the primary group of a used subgroup cannot change")
    await _valid(bid, body, sid)
    upd = {"name": body.name.strip(), "name_lower": body.name.strip().lower(), "parent_group": body.parent_group, "parent_id": body.parent_id or None}
    await db.ledger_subgroups.update_one({"id": sid}, {"$set": upd})
    await audit("ledger_subgroup", sid, "update", user, before=old, after=upd)
    return {**clean(old), **upd}


@router.delete("/subgroups/{sid}")
async def del_subgroup(sid: str, user=Depends(WRITE)):
    bid = user["business_id"]
    if await db.ledgers.count_documents({"business_id": bid, "subgroup_id": sid, "active": True}):
        raise HTTPException(400, "This subgroup still has ledgers. Move them to another group first.")
    if await db.ledger_subgroups.count_documents({"business_id": bid, "parent_id": sid}):
        raise HTTPException(400, "This subgroup has subgroups under it. Delete or move them first.")
    r = await db.ledger_subgroups.delete_one({"id": sid, "business_id": bid})
    if not r.deleted_count:
        raise HTTPException(404, "Subgroup not found")
    await audit("ledger_subgroup", sid, "delete", user)
    return {"ok": True}


@router.get("/reports/group-summary")
async def group_summary(to_date: Optional[str] = None, user=Depends(ANY)):
    from routes_reports import closing_signed
    bid = user["business_id"]
    ledgers, bal = await closing_signed(bid, to_date)
    subs, pth = await _subs(bid), await paths(bid)
    rows = []
    for g in GROUPS:
        ls = [l for l in ledgers.values() if l["group"] == g["key"] and abs(bal[l["id"]]) >= 0.005]
        if not ls:
            continue
        tot = round(sum(bal[l["id"]] for l in ls), 2)
        rows.append({"level": 0, "name": g["name"], "debit": max(tot, 0), "credit": max(-tot, 0)})
        by = defaultdict(list)
        for l in ls:
            by[l.get("subgroup_id") if l.get("subgroup_id") in subs else None].append(l)

        def sub_total(sid):
            kids = [k for k, s in subs.items() if s.get("parent_id") == sid]
            return round(sum(bal[l["id"]] for l in by.get(sid, [])) + sum(sub_total(k) for k in kids), 2)

        def emit(sid, level):
            for k in sorted([k for k, s in subs.items() if s.get("parent_id") == sid and s["parent_group"] == g["key"]], key=lambda k: subs[k]["name"]):
                t = sub_total(k)
                if abs(t) >= 0.005:
                    rows.append({"level": level, "name": subs[k]["name"], "path": pth[k], "debit": max(t, 0), "credit": max(-t, 0), "subgroup_id": k})
                    emit(k, level + 1)
            for l in sorted(by.get(sid, []), key=lambda x: x["name"]):
                b = bal[l["id"]]
                rows.append({"level": level, "name": l["name"], "ledger_id": l["id"], "debit": max(b, 0), "credit": max(-b, 0)})
        emit(None, 1)
    return {"rows": rows}


class CatIn(BaseModel):
    name: str = Field(min_length=1, max_length=80)


class CentreIn(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    category_id: str
    parent_id: Optional[str] = None


@router.get("/cost-centres")
async def list_cc(user=Depends(ANY)):
    bid = user["business_id"]
    cats = await db.cost_categories.find({"business_id": bid}, NO_ID).sort("name", 1).to_list(500)
    ccs = await db.cost_centres.find({"business_id": bid}, NO_ID).sort("name", 1).to_list(2000)
    cn = {c["id"]: c["name"] for c in cats}
    return {"categories": clean(cats), "centres": [{**clean(c), "category": cn.get(c["category_id"], "")} for c in ccs]}


@router.post("/cost-categories")
async def add_cat(body: CatIn, user=Depends(WRITE)):
    bid = user["business_id"]
    if await db.cost_categories.find_one({"business_id": bid, "name_lower": body.name.strip().lower()}):
        raise HTTPException(400, "This cost category already exists")
    doc = {"id": new_id(), "business_id": bid, "name": body.name.strip(), "name_lower": body.name.strip().lower(), "created_at": now_iso()}
    await db.cost_categories.insert_one({**doc})
    await audit("cost_category", doc["id"], "create", user, after=clean(doc))
    return clean(doc)


@router.delete("/cost-categories/{cid}")
async def del_cat(cid: str, user=Depends(WRITE)):
    if await db.cost_centres.count_documents({"business_id": user["business_id"], "category_id": cid}):
        raise HTTPException(400, "Delete or move the cost centres in this category first")
    await db.cost_categories.delete_one({"id": cid, "business_id": user["business_id"]})
    await audit("cost_category", cid, "delete", user)
    return {"ok": True}


async def _cc_valid(bid, body: CentreIn, cid=None):
    if not await db.cost_categories.find_one({"id": body.category_id, "business_id": bid}):
        raise HTTPException(400, "Choose a cost category")
    if body.parent_id:
        par = await db.cost_centres.find_one({"id": body.parent_id, "business_id": bid}, NO_ID)
        if not par or par["id"] == cid or par["category_id"] != body.category_id:
            raise HTTPException(400, "The parent cost centre must be another centre in the same category")
    q = {"business_id": bid, "name_lower": body.name.strip().lower(), **({"id": {"$ne": cid}} if cid else {})}
    if await db.cost_centres.find_one(q):
        raise HTTPException(400, "A cost centre with this name already exists")


@router.post("/cost-centres")
async def add_cc(body: CentreIn, user=Depends(WRITE)):
    bid = user["business_id"]
    await _cc_valid(bid, body)
    doc = {"id": new_id(), "business_id": bid, "name": body.name.strip(), "name_lower": body.name.strip().lower(), "category_id": body.category_id,
           "parent_id": body.parent_id or None, "active": True, "created_at": now_iso()}
    await db.cost_centres.insert_one({**doc})
    await audit("cost_centre", doc["id"], "create", user, after=clean(doc))
    return clean(doc)


@router.put("/cost-centres/{cid}")
async def edit_cc(cid: str, body: CentreIn, user=Depends(WRITE)):
    bid = user["business_id"]
    old = await db.cost_centres.find_one({"id": cid, "business_id": bid}, NO_ID)
    if not old:
        raise HTTPException(404, "Cost centre not found")
    await _cc_valid(bid, body, cid)
    upd = {"name": body.name.strip(), "name_lower": body.name.strip().lower(), "category_id": body.category_id, "parent_id": body.parent_id or None}
    await db.cost_centres.update_one({"id": cid}, {"$set": upd})
    await audit("cost_centre", cid, "update", user, before=old, after=upd)
    return {**clean(old), **upd}


@router.delete("/cost-centres/{cid}")
async def del_cc(cid: str, user=Depends(WRITE)):
    bid = user["business_id"]
    if await db.vouchers.count_documents({"business_id": bid, "entries.cost_centre_id": cid}, limit=1):
        raise HTTPException(400, "This cost centre is used in vouchers and cannot be deleted")
    if await db.cost_centres.count_documents({"business_id": bid, "parent_id": cid}):
        raise HTTPException(400, "Move the cost centres under it first")
    await db.cost_centres.delete_one({"id": cid, "business_id": bid})
    await audit("cost_centre", cid, "delete", user)
    return {"ok": True}


async def check_centres(bid: str, entries: list, ledgers: dict):
    ids = {e.cost_centre_id for e in entries if e.cost_centre_id}
    if not ids:
        return
    found = {c["id"] for c in await db.cost_centres.find({"business_id": bid, "id": {"$in": list(ids)}}, {"id": 1}).to_list(500)}
    if ids - found:
        raise HTTPException(400, "Cost centre not found")
    for e in entries:
        if e.cost_centre_id and GROUP_MAP.get(ledgers[e.ledger_id]["group"], {}).get("nature") not in ("income", "expense"):
            raise HTTPException(400, f"Cost centres apply to income and expense ledgers only - remove it from '{ledgers[e.ledger_id]['name']}'")


@router.get("/reports/cost-centres")
async def cc_report(from_date: str, to_date: str, category_id: Optional[str] = None, user=Depends(ANY)):
    bid = user["business_id"]
    leds = {l["id"]: l for l in await db.ledgers.find({"business_id": bid}, {"_id": 0, "id": 1, "name": 1, "group": 1}).to_list(10000)}
    ccs = {c["id"]: c for c in await db.cost_centres.find({"business_id": bid}, NO_ID).to_list(2000)}
    agg = await db.vouchers.aggregate([
        {"$match": {"business_id": bid, "status": "active", "closing": {"$ne": True}, "date": {"$gte": from_date, "$lte": to_date}}}, {"$unwind": "$entries"},
        {"$group": {"_id": {"cc": "$entries.cost_centre_id", "l": "$entries.ledger_id"}, "dr": {"$sum": "$entries.debit"}, "cr": {"$sum": "$entries.credit"}}}]).to_list(None)
    out = defaultdict(lambda: {"income": 0.0, "expense": 0.0, "ledgers": []})
    for r in agg:
        l = leds.get(r["_id"]["l"])
        nat = GROUP_MAP.get((l or {}).get("group"), {}).get("nature")
        if nat not in ("income", "expense"):
            continue
        cc = r["_id"].get("cc")
        if category_id and ccs.get(cc, {}).get("category_id") != category_id:
            continue
        amt = round(r["cr"] - r["dr"] if nat == "income" else r["dr"] - r["cr"], 2)
        if abs(amt) < 0.005:
            continue
        o = out[cc if cc in ccs else None]
        o[nat] += amt
        o["ledgers"].append({"ledger_id": l["id"], "ledger": l["name"], "nature": nat, "amount": amt})
    rows = []
    for cc, o in sorted(out.items(), key=lambda kv: (kv[0] is None, ccs.get(kv[0], {}).get("name", ""))):
        rows.append({"cost_centre_id": cc, "cost_centre": ccs[cc]["name"] if cc else "Not allocated", "income": round(o["income"], 2), "expense": round(o["expense"], 2),
                     "net": round(o["income"] - o["expense"], 2), "ledgers": sorted(o["ledgers"], key=lambda x: (x["nature"], x["ledger"]))})
    return {"rows": rows}

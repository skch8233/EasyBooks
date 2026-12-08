"""Round 32 Phase C: data migration from Tally (official XML), BUSY / Marg (Excel/XML exports) and any Excel/CSV/XML/JSON with column mapping.
Free rule-based mapping. Steps: analyse -> map -> import (backup first, never overwrite without approval, duplicate-safe) -> report -> rollback."""
from collections import defaultdict
from typing import Dict, List, Literal, Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from pydantic import BaseModel

import migration_parse as mp
from accounting import GROUP_MAP
from auth import ADMIN
from business import fy_doc
from db import NO_ID, audit, clean, db, new_id, now_iso

router = APIRouter(prefix="/api/migration")
VTYPES = ("sales", "purchase", "payment", "receipt", "journal", "contra", "credit_note", "debit_note", "skip")
TALLY_GROUPS = {"sundry debtors": "sundry_debtors", "sundry creditors": "sundry_creditors", "cash-in-hand": "cash", "cash in hand": "cash", "bank accounts": "bank",
                "bank od a/c": "loans", "bank occ a/c": "loans", "sales accounts": "sales", "purchase accounts": "purchase", "direct incomes": "direct_income",
                "income (direct)": "direct_income", "indirect incomes": "indirect_income", "income (indirect)": "indirect_income", "direct expenses": "direct_expense",
                "expenses (direct)": "direct_expense", "indirect expenses": "indirect_expense", "expenses (indirect)": "indirect_expense", "duties & taxes": "duties_taxes",
                "capital account": "capital", "reserves & surplus": "capital", "retained earnings": "capital", "loans (liability)": "loans", "secured loans": "loans",
                "unsecured loans": "loans", "current liabilities": "current_liabilities", "provisions": "current_liabilities", "suspense a/c": "current_liabilities",
                "branch / divisions": "current_liabilities", "fixed assets": "fixed_assets", "current assets": "current_assets", "loans & advances (asset)": "current_assets",
                "deposits (asset)": "current_assets", "stock-in-hand": "current_assets", "investments": "fixed_assets", "misc. expenses (asset)": "current_assets",
                "debtors": "sundry_debtors", "creditors": "sundry_creditors", "customers": "sundry_debtors", "suppliers": "sundry_creditors", "bank": "bank", "cash": "cash",
                "sales": "sales", "purchase": "purchase", "capital": "capital", "duties and taxes": "duties_taxes", "gst": "duties_taxes"}
KEYWORDS = [("debtor", "sundry_debtors"), ("customer", "sundry_debtors"), ("creditor", "sundry_creditors"), ("supplier", "sundry_creditors"), ("bank", "bank"),
            ("cash", "cash"), ("sale", "sales"), ("purchase", "purchase"), ("tax", "duties_taxes"), ("gst", "duties_taxes"), ("capital", "capital"),
            ("loan", "loans"), ("fixed", "fixed_assets"), ("asset", "current_assets"), ("liabilit", "current_liabilities"), ("expense", "indirect_expense"),
            ("income", "indirect_income")]
VT_WORDS = [("memorandum", "skip"), ("optional", "skip"), ("delivery", "skip"), ("order", "skip"), ("physical stock", "skip"), ("stock journal", "skip"),
            ("rejection", "skip"), ("receipt note", "skip"), ("credit note", "credit_note"), ("debit note", "debit_note"), ("sale", "sales"), ("invoice", "sales"),
            ("purchase", "purchase"), ("payment", "payment"), ("receipt", "receipt"), ("contra", "contra"), ("journal", "journal")]
GUIDES = {"tally": "Open the company in Tally Prime > Alt+E Export > Masters > All Masters, format XML (Data Interchange) > Export. Then Alt+E Export > Transactions > Day Book, "
                   "set the full date range, format XML > Export. Upload both XML files (or one zip with both).",
          "busy": "In BUSY: Administration > Utilities > Data Export > Masters (Accounts, Items) and Vouchers (Day Book) to Excel or XML. Upload the exported files.",
          "marg": "In Marg ERP: Reports > Account Books > Ledger List and Day Book > Export to Excel; Masters > Item list > Export to Excel. Upload the exported files.",
          "generic": "Export ledgers (name, group, opening balance, Dr/Cr), vouchers (date, type, number, ledger, debit, credit, narration) and items as Excel, CSV, XML or JSON."}


def _group_key(name: str, parents: dict, overrides: dict, seen=None) -> Optional[str]:
    n = (name or "").strip()
    if n in overrides:
        return overrides[n] or None
    low = n.lower()
    if low in TALLY_GROUPS:
        return TALLY_GROUPS[low]
    if low in {k.lower() for k in GROUP_MAP} or low.replace(" ", "_") in GROUP_MAP:
        return low.replace(" ", "_")
    seen = seen or set()
    if parents.get(n) and n not in seen:
        seen.add(n)
        return _group_key(parents[n], parents, overrides, seen)
    for w, k in KEYWORDS:
        if w in low:
            return k
    return None


def _vtype(name: str, parents: dict, overrides: dict) -> str:
    if name in overrides:
        return overrides[name]
    chain, n = [name], name
    while parents.get(n) and parents[n] not in chain and len(chain) < 6:
        n = parents[n]
        chain.append(n)
    for c in chain:
        low = (c or "").lower()
        for w, k in VT_WORDS:
            if w in low:
                return k
    return "journal"


async def _load(mid: str, bid: str) -> dict:
    m = await db.migrations.find_one({"id": mid, "business_id": bid}, NO_ID)
    if not m:
        raise HTTPException(404, "Migration not found")
    return clean(m)


async def _model(mid: str) -> dict:
    model = mp.empty()
    async for c in db.migration_data.find({"migration_id": mid}, NO_ID).sort("part", 1):
        if c["kind"] == "company_":
            model["company"] = (c["rows"] or [{}])[0]
        else:
            model[c["kind"]] += c["rows"]
    return model


async def _store(mid: str, model: dict):
    await db.migration_data.delete_many({"migration_id": mid})
    docs = [{"migration_id": mid, "kind": "company_", "part": 0, "rows": [model.get("company") or {}]}]
    for k in ("groups", "ledgers", "items", "godowns", "vtypes", "vouchers"):
        rows = model[k]
        for i in range(0, len(rows), 2000):
            docs.append({"migration_id": mid, "kind": k, "part": i, "rows": rows[i:i + 2000]})
    await db.migration_data.insert_many(docs)


def _parse(files: list, source: str, cols: dict) -> tuple:
    """-> (model, tables info for column mapping)"""
    model, info = mp.empty(), []
    for name, raw in files:
        if name.lower().endswith(".xml"):
            tm = mp.parse_tally(mp.decode(raw))
            if tm is not None:
                mp.merge(model, tm)
                info.append({"file": name, "format": "tally_xml"})
                continue
        for sheet, head, rows in mp.tables(name, raw):
            key = sheet
            c = cols.get(key) or {}
            kind = c.get("kind") or mp.guess_kind(head)
            mapping = {k: v for k, v in (c.get("map") or mp.suggest(head, kind)).items() if v is not None}
            mp.merge(model, mp.from_table(kind, head, rows, mapping))
            info.append({"file": sheet, "format": "table", "kind": kind, "header": head, "map": mapping, "rows": len(rows), "sample": [[str(x)[:40] if x is not None else "" for x in r] for r in rows[:3]]})
    return model, info


async def _validate(bid: str, model: dict, maps: dict) -> dict:
    parents = {g["name"]: g["parent"] for g in model["groups"]}
    vparents = {v["name"]: v["parent"] for v in model["vtypes"]}
    gov, vov, lov = maps.get("groups", {}), maps.get("vtypes", {}), maps.get("ledgers", {})
    existing = {l["name_lower"]: l for l in await db.ledgers.find({"business_id": bid}, {"_id": 0, "id": 1, "name": 1, "name_lower": 1, "group": 1, "opening_balance": 1, "opening_type": 1}).to_list(50000)}
    errors, warnings = [], []
    gmap = {}
    for g in sorted({l["group"] for l in model["ledgers"]} | {g["name"] for g in model["groups"]}):
        gmap[g] = _group_key(g, parents, gov)
    ledgers, seen = {}, set()
    for l in model["ledgers"]:
        k = l["name"].strip().lower()
        if k in seen:
            warnings.append(f"Ledger '{l['name']}' appears twice - the first one is used")
            continue
        seen.add(k)
        grp = lov.get(l["name"]) or gmap.get(l["group"])
        if l["name"].lower() in ("profit & loss a/c", "profit and loss a/c") and not grp:
            grp = "capital"
        ex = existing.get(k)
        conflict = None
        if ex:
            exo = (ex.get("opening_balance") or 0) * (1 if ex.get("opening_type", "Dr") == "Dr" else -1)
            if abs(exo - l["opening"]) > 0.009 and abs(exo) > 0.009:
                conflict = {"ledger": l["name"], "books": round(exo, 2), "source": l["opening"]}
        elif not grp:
            errors.append(f"Ledger '{l['name']}' (group '{l['group'] or 'none'}'): choose a group")
        ledgers[k] = {**l, "key": grp, "exists": bool(ex), "conflict": conflict}
    vt = {}
    for name in sorted({v["type"] for v in model["vouchers"]}):
        vt[name] = _vtype(name, vparents, vov)
    missing, dupes, bad, sig = defaultdict(int), 0, 0, set()
    total_dr = total_cr = 0.0
    for v in model["vouchers"]:
        if vt.get(v["type"]) == "skip":
            continue
        s = (v["type"], v["number"], v["date"], round(sum(abs(x["amount"]) for x in v["lines"]), 2))
        if s in sig:
            dupes += 1
            continue
        sig.add(s)
        diff = round(sum(x["amount"] for x in v["lines"]), 2)
        if not v["date"] or not v["lines"] or abs(diff) > 0.05:
            bad += 1
            if bad <= 50:
                warnings.append(f"Will be skipped - {v['type']} {v['number'] or '(no number)'} on {v['date'] or '?'}: " + ("no date" if not v["date"] else "no ledger lines" if not v["lines"] else f"debit and credit differ by {abs(diff):,.2f}"))
            continue
        for x in v["lines"]:
            total_dr += max(x["amount"], 0)
            total_cr += max(-x["amount"], 0)
            if x["ledger"].lower() not in ledgers and x["ledger"].lower() not in existing:
                missing[x["ledger"]] += 1
    for nm, n in missing.items():
        grp = lov.get(nm) or next((k for w, k in KEYWORDS if w in nm.lower()), None)
        ledgers[nm.lower()] = {"name": nm, "group": "", "opening": 0.0, "gstin": "", "state": "", "address": "", "phone": "", "email": "", "key": grp, "exists": False, "conflict": None, "auto": True}
        (warnings if grp else errors).append(f"Ledger '{nm}' is used in {n} voucher(s) but is not in the masters - " + (f"it will be created under {GROUP_MAP[grp]['name']}" if grp else "choose a group"))
    if dupes:
        warnings.append(f"{dupes} voucher(s) appear twice in the files - only one copy is imported")
    if bad > 50:
        warnings.append(f"... and {bad - 50} more vouchers will be skipped")
    op_dr = round(sum(max(l["opening"], 0) for l in ledgers.values()), 2)
    op_cr = round(sum(max(-l["opening"], 0) for l in ledgers.values()), 2)
    if abs(op_dr - op_cr) > 0.5:
        warnings.append(f"Opening balances differ by {abs(op_dr - op_cr):,.2f} (Dr {op_dr:,.2f} / Cr {op_cr:,.2f}). The difference goes to 'Opening Balance Difference'.")
    conflicts = [l["conflict"] for l in ledgers.values() if l["conflict"]]
    counts = {"ledgers": len(ledgers), "new_ledgers": sum(not l["exists"] for l in ledgers.values()), "existing_ledgers": sum(l["exists"] for l in ledgers.values()),
              "vouchers": len(model["vouchers"]), "skipped_types": sum(1 for v in model["vouchers"] if vt.get(v["type"]) == "skip"), "duplicates_in_file": dupes,
              "invalid_vouchers": bad, "items": len(model["items"]), "godowns": len(set(model["godowns"])), "groups": len(gmap)}
    return {"group_map": [{"source": g, "key": k} for g, k in gmap.items()], "vtype_map": [{"source": n, "type": t, "count": sum(1 for v in model["vouchers"] if v["type"] == n)} for n, t in vt.items()],
            "missing_ledgers": [{"name": n, "uses": c, "key": ledgers[n.lower()]["key"]} for n, c in missing.items()], "conflicts": conflicts[:200], "errors": errors[:300],
            "warnings": warnings[:300], "counts": counts, "opening_tb": {"dr": op_dr, "cr": op_cr, "difference": round(op_dr - op_cr, 2)},
            "voucher_totals": {"dr": round(total_dr, 2), "cr": round(total_cr, 2)}, "ready": not errors}


@router.get("/guides")
async def guides(user=Depends(ADMIN)):
    return {"guides": GUIDES, "groups": [{"key": k, "name": g["name"]} for k, g in GROUP_MAP.items()], "vtypes": list(VTYPES)}


@router.post("/analyse")
async def analyse(source: Literal["tally", "busy", "marg", "generic"] = Form(...), files: List[UploadFile] = File(...), user=Depends(ADMIN)):
    bid = user["business_id"]
    got, size = [], 0
    for f in files[:20]:
        raw = await f.read()
        size += len(raw)
        if size > 60 * 1024 * 1024:
            raise HTTPException(400, "Files are larger than 60 MB in total")
        got += mp.unzip(f.filename or "file", raw)
    if not got:
        raise HTTPException(400, "Upload XML, Excel (.xlsx), CSV or JSON files exported from your old software")
    saved = {x["key"]: x["cols"] for x in await db.migration_mappings.find({"business_id": bid, "source": source}, NO_ID).to_list(200)}
    model, info = _parse(got, source, {})
    for t in info:
        sig = "|".join(t.get("header") or [])
        if t["format"] == "table" and sig in saved:
            t["saved"] = True
    if any(t.get("saved") for t in info):
        model, info = _parse(got, source, {t["file"]: saved["|".join(t["header"])] for t in info if t.get("saved")})
        for t in info:
            t["saved"] = t["format"] == "table" and "|".join(t["header"]) in saved
    if source == "tally" and not any(t["format"] == "tally_xml" for t in info):
        raise HTTPException(400, "No Tally XML found. " + GUIDES["tally"])
    if not (model["ledgers"] or model["vouchers"] or model["items"]):
        raise HTTPException(400, "Nothing to import was found in these files. Check the export guide for your software.")
    mid = new_id()
    await _store(mid, model)
    await db.migration_files.insert_many([{"migration_id": mid, "name": n, "data": r} for n, r in got if len(r) < 14 * 1024 * 1024])
    rep = await _validate(bid, model, {})
    m = {"id": mid, "business_id": bid, "source": source, "files": [n for n, _ in got], "tables": info, "maps": {"groups": {}, "vtypes": {}, "ledgers": {}},
         "company": model["company"], "status": "analysed", "report": rep, "created_by": user["name"], "created_at": now_iso()}
    await db.migrations.insert_one({**m})
    await audit("migration", mid, "analyse", user, note=f"{source}: {rep['counts']}")
    return clean(m)


class MapIn(BaseModel):
    groups: Dict[str, Optional[str]] = {}
    vtypes: Dict[str, str] = {}
    ledgers: Dict[str, str] = {}
    tables: Dict[str, dict] = {}


@router.post("/{mid}/mapping")
async def mapping(mid: str, body: MapIn, user=Depends(ADMIN)):
    m = await _load(mid, user["business_id"])
    if m["status"] != "analysed":
        raise HTTPException(400, "This migration was already imported")
    for k in list(body.groups.values()) + list(body.ledgers.values()):
        if k and k not in GROUP_MAP:
            raise HTTPException(400, f"Unknown group {k}")
    if any(v not in VTYPES for v in body.vtypes.values()):
        raise HTTPException(400, "Unknown voucher type")
    maps = {"groups": {**m["maps"]["groups"], **body.groups}, "vtypes": {**m["maps"]["vtypes"], **body.vtypes}, "ledgers": {**m["maps"]["ledgers"], **body.ledgers}}
    info = m["tables"]
    if body.tables:
        files = [(f["name"], f["data"]) for f in await db.migration_files.find({"migration_id": mid}, NO_ID).to_list(100)]
        cols = {t["file"]: {"kind": t.get("kind"), "map": t.get("map")} for t in info if t["format"] == "table"}
        for k, v in body.tables.items():
            cols[k] = {"kind": v.get("kind"), "map": {f: int(i) for f, i in (v.get("map") or {}).items() if i not in (None, "")}}
        model, info = _parse(files, m["source"], cols)
        await _store(mid, model)
        for t in info:
            if t["format"] == "table" and t["file"] in body.tables:
                await db.migration_mappings.update_one({"business_id": user["business_id"], "source": m["source"], "key": "|".join(t["header"])},
                                                       {"$set": {"cols": {"kind": t["kind"], "map": t["map"]}, "at": now_iso()}}, upsert=True)
    rep = await _validate(user["business_id"], await _model(mid), maps)
    await db.migrations.update_one({"id": mid}, {"$set": {"maps": maps, "tables": info, "report": rep}})
    return {**m, "maps": maps, "tables": info, "report": rep}


class ImportIn(BaseModel):
    confirm: bool
    overwrite_openings: bool = False


async def _fy_map(bid, dates, mid) -> dict:
    fys = await db.financial_years.find({"business_id": bid}, NO_ID).to_list(100)
    out = {}
    for d in sorted(dates):
        f = next((f for f in fys if f["start_date"] <= d <= f["end_date"]), None)
        if not f:
            y = int(d[:4]) if d[5:7] >= "04" else int(d[:4]) - 1
            f = {**fy_doc(y, bid), "migration_id": mid}
            await db.financial_years.insert_one({**f})
            fys.append(f)
        out[d] = f
    return out


@router.post("/{mid}/import")
async def do_import(mid: str, body: ImportIn, user=Depends(ADMIN)):
    bid = user["business_id"]
    m = await _load(mid, bid)
    if not body.confirm:
        raise HTTPException(400, "Tick the confirmation to import")
    if m["status"] != "analysed":
        raise HTTPException(400, f"This migration is already {m['status']}")
    model = await _model(mid)
    rep = await _validate(bid, model, m["maps"])
    if not rep["ready"]:
        raise HTTPException(400, f"Fix the {len(rep['errors'])} problem(s) shown before importing")
    lock = await db.migrations.update_one({"id": mid, "status": "analysed"}, {"$set": {"status": "importing"}})
    if not lock.modified_count:
        raise HTTPException(409, "Import already running")
    from routes_admin import BACKUP_COLLECTIONS
    backup_id = new_id()
    for c in BACKUP_COLLECTIONS:
        docs = await db[c].find({"business_id": bid}, NO_ID).to_list(None)
        for i in range(0, len(docs), 5000):
            await db.migration_backups.insert_one({"id": backup_id, "migration_id": mid, "business_id": bid, "collection": c, "part": i, "docs": docs[i:i + 5000]})
    try:
        result = await _apply(bid, mid, model, m["maps"], body.overwrite_openings, user)
    except Exception as e:
        await rollback_data(bid, mid)
        await db.migrations.update_one({"id": mid}, {"$set": {"status": "analysed"}})
        raise HTTPException(500, f"Import failed and was undone: {e}")
    await db.migrations.update_one({"id": mid}, {"$set": {"status": "imported", "result": result, "backup_id": backup_id, "imported_at": now_iso(), "imported_by": user["name"]}})
    await db.migration_files.delete_many({"migration_id": mid})
    await audit("migration", mid, "import", user, note=f"{result['created']}")
    return {**m, "status": "imported", "result": result}


async def _apply(bid, mid, model, maps, overwrite, user) -> dict:
    rep = await _validate(bid, model, maps)
    vt = {x["source"]: x["type"] for x in rep["vtype_map"]}
    parents = {g["name"]: g["parent"] for g in model["groups"]}
    led = {l["name_lower"]: l for l in await db.ledgers.find({"business_id": bid}, NO_ID).to_list(50000)}
    created = defaultdict(int)
    changed = []
    src = {l["name"].strip().lower(): l for l in model["ledgers"]}
    names = set(src) | {x["ledger"].lower() for v in model["vouchers"] for x in v["lines"]}
    for k in names:
        l = src.get(k) or {"name": next(x["ledger"] for v in model["vouchers"] for x in v["lines"] if x["ledger"].lower() == k), "group": "", "opening": 0.0}
        op = l.get("opening", 0.0)
        if k in led:
            ex = led[k]
            exo = (ex.get("opening_balance") or 0) * (1 if ex.get("opening_type", "Dr") == "Dr" else -1)
            if abs(op) > 0.009 and (abs(exo) < 0.009 or overwrite) and abs(exo - op) > 0.009:
                changed.append({"id": ex["id"], "opening_balance": ex.get("opening_balance", 0), "opening_type": ex.get("opening_type", "Dr")})
                await db.ledgers.update_one({"id": ex["id"]}, {"$set": {"opening_balance": abs(op), "opening_type": "Dr" if op >= 0 else "Cr"}})
            continue
        grp = maps["ledgers"].get(l["name"]) or _group_key(l.get("group", ""), parents, maps["groups"]) or next((g for w, g in KEYWORDS if w in k), "current_liabilities")
        if l["name"].lower() in ("profit & loss a/c", "profit and loss a/c") and grp not in GROUP_MAP:
            grp = "capital"
        doc = {"id": new_id(), "business_id": bid, "name": l["name"].strip()[:120], "name_lower": k, "group": grp, "opening_balance": abs(op), "opening_type": "Dr" if op >= 0 else "Cr",
               "system_key": None, "gstin": l.get("gstin", ""), "state": l.get("state", ""), "phone": l.get("phone", ""), "email": l.get("email", ""), "address": l.get("address", ""),
               "active": True, "source_group": l.get("group", ""), "migration_id": mid, "created_at": now_iso()}
        await db.ledgers.insert_one({**doc})
        led[k] = doc
        created["ledgers"] += 1
    diff = rep["opening_tb"]["difference"]
    if abs(diff) > 0.5 and src:
        k = "opening balance difference"
        if k not in led:
            doc = {"id": new_id(), "business_id": bid, "name": "Opening Balance Difference", "name_lower": k, "group": "capital", "opening_balance": abs(diff),
                   "opening_type": "Cr" if diff > 0 else "Dr", "system_key": None, "gstin": "", "state": "", "phone": "", "email": "", "address": "", "active": True,
                   "migration_id": mid, "created_at": now_iso()}
            await db.ledgers.insert_one({**doc})
            led[k] = doc
            created["ledgers"] += 1
    import stock_locations
    locs = {l["name"].lower(): l for l in await stock_locations.locations(bid)}
    for g in sorted(set(x for x in model["godowns"] if x) | {i.get("godown") for i in model["items"] if i.get("godown")}):
        if g.lower() in ("main location", "primary") or g.lower() in locs:
            continue
        doc = {"id": new_id(), "business_id": bid, "name": g[:80], "name_lower": g.lower()[:80], "kind": "godown", "address": "", "is_main": False, "active": True,
               "migration_id": mid, "created_at": now_iso()}
        await db.stock_locations.insert_one({**doc})
        locs[g.lower()] = doc
        created["locations"] += 1
    loc_id = lambda g: (locs.get((g or "").lower()) or {}).get("id") if g and not (locs.get(g.lower()) or {}).get("is_main") else None
    items = {s["name"].lower(): s for s in await db.stock_items.find({"business_id": bid, "active": True}, NO_ID).to_list(20000)}
    for it in model["items"]:
        k = it["name"].strip().lower()
        if k in items:
            continue
        rate = it["opening_rate"] or (it.get("opening_value", 0) / it["opening_qty"] if it["opening_qty"] else 0)
        doc = {"id": new_id(), "business_id": bid, "name": it["name"].strip()[:120], "hsn": it.get("hsn", "")[:12], "unit": (it.get("unit") or "Nos")[:20],
               "gst_rate": it.get("gst_rate") or 0, "sale_rate": 0, "purchase_rate": round(rate, 2), "opening_qty": it["opening_qty"], "opening_rate": round(rate, 2),
               "reorder_level": 0, "barcode": "", "mrp": 0, "item_type": "goods", "expiry_date": "", "active": True, "migration_id": mid, "created_at": now_iso(),
               **({"opening_location_id": loc_id(it.get("godown"))} if loc_id(it.get("godown")) else {})}
        await db.stock_items.insert_one({**doc})
        items[k] = doc
        created["items"] += 1
    existing = {(v["voucher_type"], v["voucher_no"], v["date"]) for v in await db.vouchers.find({"business_id": bid}, {"_id": 0, "voucher_type": 1, "voucher_no": 1, "date": 1}).to_list(None)}
    fys = await _fy_map(bid, {v["date"] for v in model["vouchers"] if v["date"]}, mid)
    locked = [d for d, f in fys.items() if f.get("locked")]
    sig, skipped, docs, moves, n = set(), defaultdict(int), [], [], 0
    for v in model["vouchers"]:
        t = vt.get(v["type"], "journal")
        if t == "skip":
            skipped["non_accounting"] += 1
            continue
        tot = round(sum(abs(x["amount"]) for x in v["lines"]), 2)
        s = (v["type"], v["number"], v["date"], tot)
        if s in sig:
            skipped["duplicate_in_file"] += 1
            continue
        sig.add(s)
        if not v["date"] or not v["lines"] or abs(sum(x["amount"] for x in v["lines"])) > 0.05:
            skipped["invalid"] += 1
            continue
        if v["date"] in locked:
            skipped["locked_year"] += 1
            continue
        n += 1
        no = (v["number"] or f"MIG-{n:05d}")[:40]
        if (t, no, v["date"]) in existing:
            skipped["already_in_books"] += 1
            continue
        existing.add((t, no, v["date"]))
        ents = [{"ledger_id": led[x["ledger"].lower()]["id"], "ledger_name": led[x["ledger"].lower()]["name"], "debit": round(max(x["amount"], 0), 2), "credit": round(max(-x["amount"], 0), 2)}
                for x in v["lines"] if abs(x["amount"]) > 0.0049]
        party = led.get((v.get("party") or "").lower()) or next((led[x["ledger"].lower()] for x in v["lines"] if led[x["ledger"].lower()]["group"] not in ("cash", "bank")),
                                                                led[v["lines"][0]["ledger"].lower()])
        fy = fys[v["date"]]
        vid = new_id()
        docs.append({"id": vid, "business_id": bid, "fy_id": fy["id"], "seq": 0, "voucher_no": no, "voucher_type": t, "date": v["date"], "narration": v.get("narration", ""),
                     "reference_no": v.get("reference", "")[:60], "gst_type": "none", "party_ledger_id": party["id"], "party_name": party["name"], "account_ledger_id": None,
                     "items": [], "totals": {}, "amount": round(sum(e["debit"] for e in ents), 2), "entries": ents, "project_id": None, "invoice_format": "goods", "gst_meta": {},
                     "status": "active", "migration_id": mid, "source_ref": f"{v['type']}|{v['number']}", "created_by": f"{user['name']} (migration)",
                     "created_at": now_iso(), "updated_at": now_iso()})
        sign = {"sales": -1, "debit_note": -1, "purchase": 1, "credit_note": 1}.get(t, 0)
        for st in v.get("stock") or []:
            it = items.get(st["item"].lower())
            if not it or not sign or not st["qty"]:
                continue
            moves.append({"id": new_id(), "business_id": bid, "item_id": it["id"], "item_name": it["name"], "unit": it.get("unit", ""), "qty": round(sign * st["qty"], 3),
                          "value": round(st["amount"] if sign > 0 else 0, 2), "rate": st["rate"], "kind": "migration", "date": v["date"], "ref": no, "wip": 0, "costing": sign > 0 and t == "purchase",
                          "order_id": None, "jobwork_id": None, "location_id": loc_id(st.get("godown")), "note": v["type"], "status": "active", "migration_id": mid, "created_at": now_iso()})
    for i in range(0, len(docs), 1000):
        await db.vouchers.insert_many(docs[i:i + 1000])
    for i in range(0, len(moves), 2000):
        await db.stock_moves.insert_many(moves[i:i + 2000])
    created["vouchers"], created["stock_moves"] = len(docs), len(moves)
    created["financial_years"] = await db.financial_years.count_documents({"business_id": bid, "migration_id": mid})
    await db.migrations.update_one({"id": mid}, {"$set": {"changed_openings": changed}})
    return {"created": dict(created), "skipped": dict(skipped), "openings_updated": len(changed), "tb": await _tb_check(bid, mid, model, led)}


async def _tb_check(bid, mid, model, led) -> dict:
    """Source closing (opening + vouchers) per ledger vs the books after import."""
    src = defaultdict(float)
    for l in model["ledgers"]:
        src[l["name"].strip().lower()] += l["opening"]
    for d in await db.vouchers.find({"business_id": bid, "migration_id": mid}, {"_id": 0, "entries": 1}).to_list(None):
        for e in d["entries"]:
            src[e["ledger_name"].lower()] += e["debit"] - e["credit"]
    books = defaultdict(float)
    for r in await db.vouchers.aggregate([{"$match": {"business_id": bid, "status": "active"}}, {"$unwind": "$entries"},
                                          {"$group": {"_id": "$entries.ledger_id", "v": {"$sum": {"$subtract": ["$entries.debit", "$entries.credit"]}}}}]).to_list(None):
        books[r["_id"]] = r["v"]
    rows = []
    for k, exp in src.items():
        l = led.get(k)
        if not l:
            continue
        cur = await db.ledgers.find_one({"id": l["id"]}, {"_id": 0, "opening_balance": 1, "opening_type": 1})
        act = (cur["opening_balance"] or 0) * (1 if cur.get("opening_type", "Dr") == "Dr" else -1) + books[l["id"]]
        if abs(act - exp) > 0.5:
            rows.append({"ledger": l["name"], "source": round(exp, 2), "books": round(act, 2), "difference": round(act - exp, 2)})
    return {"ledgers_checked": len(src), "differences": rows[:300], "matched": not rows}


async def rollback_data(bid, mid):
    m = await db.migrations.find_one({"id": mid}, NO_ID) or {}
    for c in ("vouchers", "stock_moves", "stock_items", "ledgers", "stock_locations", "financial_years"):
        await db[c].delete_many({"business_id": bid, "migration_id": mid})
    for ch in m.get("changed_openings") or []:
        await db.ledgers.update_one({"id": ch["id"]}, {"$set": {"opening_balance": ch["opening_balance"], "opening_type": ch["opening_type"]}})


@router.post("/{mid}/rollback")
async def rollback(mid: str, user=Depends(ADMIN)):
    bid = user["business_id"]
    m = await _load(mid, bid)
    if m["status"] != "imported":
        raise HTTPException(400, "Only an imported migration can be rolled back")
    ids = [l["id"] for l in await db.ledgers.find({"business_id": bid, "migration_id": mid}, {"_id": 0, "id": 1}).to_list(None)]
    used = await db.vouchers.count_documents({"business_id": bid, "migration_id": {"$ne": mid}, "status": "active", "entries.ledger_id": {"$in": ids}}) if ids else 0
    if used:
        raise HTTPException(400, f"{used} newer entries use ledgers created by this import. Cancel or change those entries first, or restore the backup taken before the import.")
    await rollback_data(bid, mid)
    await db.migrations.update_one({"id": mid}, {"$set": {"status": "rolled_back", "rolled_back_at": now_iso(), "rolled_back_by": user["name"]}})
    await audit("migration", mid, "rollback", user)
    return {"ok": True}


@router.get("")
async def history(user=Depends(ADMIN)):
    return clean(await db.migrations.find({"business_id": user["business_id"]}, {"_id": 0, "tables": 0}).sort("created_at", -1).to_list(200))


@router.get("/{mid}")
async def get_one(mid: str, user=Depends(ADMIN)):
    return await _load(mid, user["business_id"])

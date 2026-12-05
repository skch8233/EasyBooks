import re
from typing import List, Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from auth import ANY, WRITE
from db import NO_ID, audit, clean, db, new_id, now_iso

router = APIRouter(prefix="/api/gstin")
CODES = {"01": "Jammu and Kashmir", "02": "Himachal Pradesh", "03": "Punjab", "04": "Chandigarh", "05": "Uttarakhand", "06": "Haryana", "07": "Delhi", "08": "Rajasthan",
         "09": "Uttar Pradesh", "10": "Bihar", "11": "Sikkim", "12": "Arunachal Pradesh", "13": "Nagaland", "14": "Manipur", "15": "Mizoram", "16": "Tripura", "17": "Meghalaya",
         "18": "Assam", "19": "West Bengal", "20": "Jharkhand", "21": "Odisha", "22": "Chhattisgarh", "23": "Madhya Pradesh", "24": "Gujarat", "26": "Dadra and Nagar Haveli and Daman and Diu",
         "27": "Maharashtra", "29": "Karnataka", "30": "Goa", "31": "Lakshadweep", "32": "Kerala", "33": "Tamil Nadu", "34": "Puducherry", "35": "Andaman and Nicobar Islands",
         "36": "Telangana", "37": "Andhra Pradesh", "38": "Ladakh", "97": "Other Territory"}
CH = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"


def check_digit(g14: str) -> str:
    total = 0
    for i, c in enumerate(g14):
        p = CH.index(c) * (2 if i % 2 else 1)
        total += p // 36 + p % 36
    return CH[(36 - total % 36) % 36]


def parse(g: str) -> dict:
    g = (g or "").strip().upper()
    if not re.match(r"^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][1-9A-Z]Z[0-9A-Z]$", g):
        return {"gstin": g, "valid": False, "error": "GSTIN must be 15 characters like 27AAPFU0939F1ZV"}
    if g[:2] not in CODES:
        return {"gstin": g, "valid": False, "error": "First two digits are not a valid state code"}
    if check_digit(g[:14]) != g[14]:
        return {"gstin": g, "valid": False, "error": "Check digit does not match - please re-check the GSTIN"}
    return {"gstin": g, "valid": True, "state_code": g[:2], "state_name": CODES[g[:2]], "pan": g[2:12]}


@router.get("/{g}")
async def lookup(g: str, user=Depends(ANY)):
    r = parse(g)
    if not r["valid"]:
        return r
    bid = user["business_id"]
    saved = None
    led = await db.ledgers.find({"business_id": bid, "gstin": r["gstin"]}, NO_ID).sort("updated_at", -1).to_list(1)
    party = await db.erp_parties.find({"business_id": bid, "gstin": r["gstin"]}, NO_ID).sort("updated_at", -1).to_list(1)
    if party:
        p = party[0]
        saved = {"name": p["company_name"], "address": p.get("address", ""), "state": p.get("state", ""), "phone": p.get("mobile", ""), "email": p.get("email", ""),
                 "contact_person": p.get("contact_person", ""), "source": "party", "id": p["id"]}
    if led:
        l = led[0]
        saved = {**(saved or {}), **{k: v for k, v in {"name": l["name"], "address": l.get("address", ""), "state": l.get("state", ""), "phone": l.get("phone", ""),
                                                       "email": l.get("email", "")}.items() if v or not saved}, "ledger_id": l["id"], "source": (saved or {}).get("source", "ledger")}
    return {**r, "saved": saved}


# ---------- Round 27: bulk GSTIN ----------
class BulkIn(BaseModel):
    text: str = Field(min_length=1, max_length=50000)


async def _known(bid: str, g: str) -> dict:
    leds = await db.ledgers.find({"business_id": bid, "gstin": g, "active": True}, NO_ID).to_list(10)
    party = await db.erp_parties.find_one({"business_id": bid, "gstin": g, "active": True}, NO_ID)
    return {"ledgers": [{"id": l["id"], "name": l["name"], "group": l["group"]} for l in leds], "name": (party or {}).get("company_name") or (leds[0]["name"] if leds else ""),
            "address": (party or {}).get("address") or (leds[0].get("address", "") if leds else "")}


@router.post("/bulk-preview")
async def bulk_preview(body: BulkIn, user=Depends(ANY)):
    seen, rows = set(), []
    for tok in re.findall(r"[0-9A-Za-z]{15}", body.text.upper())[:500]:
        r = parse(tok)
        if r["gstin"] in seen:
            rows.append({**r, "valid": False, "status": "repeat", "error": "Repeated in the pasted list"})
            continue
        seen.add(r["gstin"])
        if not r["valid"]:
            rows.append({**r, "status": "invalid"})
            continue
        k = await _known(user["business_id"], r["gstin"])
        groups = {l["group"] for l in k["ledgers"]}
        rows.append({**r, "name": k["name"], "address": k["address"], "existing": k["ledgers"], "has_client": "sundry_debtors" in groups, "has_vendor": "sundry_creditors" in groups,
                     "status": "exists" if k["ledgers"] else "new"})
    if not rows:
        raise HTTPException(400, "No 15-character GSTINs found in the pasted text")
    return {"rows": rows, "valid": sum(1 for r in rows if r["valid"]), "invalid": sum(1 for r in rows if not r["valid"] and r["status"] != "repeat"), "repeated": sum(1 for r in rows if r["status"] == "repeat")}


class BulkRow(BaseModel):
    gstin: str
    name: str = Field(min_length=1, max_length=120)
    kind: Literal["client", "vendor", "both"]
    address: str = ""


class BulkSave(BaseModel):
    rows: List[BulkRow] = Field(min_length=1, max_length=500)


@router.post("/bulk-save")
async def bulk_save(body: BulkSave, user=Depends(WRITE)):
    bid, out = user["business_id"], []
    for row in body.rows:
        r = parse(row.gstin)
        if not r["valid"]:
            out.append({"gstin": row.gstin, "status": "failed", "error": r["error"]})
            continue
        made, skipped = [], []
        for grp in (["sundry_debtors"] if row.kind == "client" else ["sundry_creditors"] if row.kind == "vendor" else ["sundry_debtors", "sundry_creditors"]):
            if await db.ledgers.find_one({"business_id": bid, "gstin": r["gstin"], "group": grp, "active": True}):
                skipped.append("client" if grp == "sundry_debtors" else "vendor")
                continue
            name = row.name.strip()
            if await db.ledgers.find_one({"business_id": bid, "name_lower": name.lower(), "active": True}):
                name = f"{name} ({'Customer' if grp == 'sundry_debtors' else 'Supplier'})"
            if await db.ledgers.find_one({"business_id": bid, "name_lower": name.lower(), "active": True}):
                skipped.append(f"name '{name}' already used")
                continue
            doc = {"id": new_id(), "business_id": bid, "name": name, "name_lower": name.lower(), "group": grp, "gstin": r["gstin"], "pan": r["pan"], "state": r["state_name"],
                   "address": row.address.strip(), "phone": "", "email": "", "opening_balance": 0, "opening_type": "Dr", "active": True, "system_key": None,
                   "created_at": now_iso(), "source": "bulk_gstin"}
            await db.ledgers.insert_one({**doc})
            await audit("ledger", doc["id"], "create", user, after=clean(doc), note="Bulk GSTIN")
            made.append(name)
        out.append({"gstin": r["gstin"], "status": "saved" if made else "skipped", "created": made, "skipped": skipped})
    return {"results": out, "saved": sum(1 for x in out if x["status"] == "saved"), "skipped": sum(1 for x in out if x["status"] == "skipped"),
            "failed": sum(1 for x in out if x["status"] == "failed")}

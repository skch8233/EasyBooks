"""Round 28 Phase 2: global search and per-user saved filters / column choices."""
import re
from typing import Any, Dict, List

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from accounting import GROUP_MAP
from auth import ANY
from db import NO_ID, db, now_iso

router = APIRouter(prefix="/api")


@router.get("/search")
async def search(q: str, user=Depends(ANY)):
    q = q.strip()
    if len(q) < 2:
        return {"ledgers": [], "vouchers": [], "items": []}
    bid = user["business_id"]
    rx = {"$regex": re.escape(q), "$options": "i"}
    leds = await db.ledgers.find({"business_id": bid, "active": True, "$or": [{"name": rx}, {"gstin": rx}, {"phone": rx}, {"pan": rx}]},
                                 {"_id": 0, "id": 1, "name": 1, "group": 1, "gstin": 1}).limit(8).to_list(8)
    vq = [{"voucher_no": rx}, {"party_name": rx}, {"narration": rx}, {"reference_no": rx}]
    try:
        n = float(q.replace(",", ""))
        vq.append({"amount": n})
    except ValueError:
        pass
    vs = await db.vouchers.find({"business_id": bid, "$or": vq}, {"_id": 0, "id": 1, "voucher_no": 1, "voucher_type": 1, "date": 1, "party_name": 1, "amount": 1,
                                                                   "status": 1}).sort("date", -1).limit(10).to_list(10)
    items = await db.stock_items.find({"business_id": bid, "active": True, "$or": [{"name": rx}, {"sku": rx}, {"barcode": rx}, {"hsn": rx}]},
                                      {"_id": 0, "id": 1, "name": 1, "unit": 1, "sku": 1}).limit(6).to_list(6)
    return {"ledgers": [{**l, "group_name": GROUP_MAP.get(l["group"], {}).get("name", "")} for l in leds], "vouchers": vs, "items": items}


class PrefsIn(BaseModel):
    hidden_columns: List[str] = Field([], max_length=50)
    filters: List[Dict[str, Any]] = Field([], max_length=30)


def _key(k: str) -> str:
    if not re.fullmatch(r"[a-z0-9:_-]{2,60}", k):
        raise HTTPException(400, "Invalid preference key")
    return k


@router.get("/prefs/{key}")
async def get_prefs(key: str, user=Depends(ANY)):
    p = await db.user_prefs.find_one({"user_id": user["id"], "business_id": user["business_id"], "key": _key(key)}, NO_ID) or {}
    return {"hidden_columns": p.get("hidden_columns", []), "filters": p.get("filters", [])}


@router.put("/prefs/{key}")
async def put_prefs(key: str, body: PrefsIn, user=Depends(ANY)):
    for f in body.filters:
        if not isinstance(f.get("name"), str) or not 1 <= len(f["name"].strip()) <= 60 or not isinstance(f.get("params"), dict) or len(str(f["params"])) > 2000:
            raise HTTPException(400, "Each saved filter needs a name and its filter values")
    await db.user_prefs.update_one({"user_id": user["id"], "business_id": user["business_id"], "key": _key(key)},
                                   {"$set": {**body.model_dump(), "updated_at": now_iso()}}, upsert=True)
    return body.model_dump()

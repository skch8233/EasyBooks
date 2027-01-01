"""E-way bill JSON (NIC bulk 'billLists' format) built and validated against the official schema in ewb_schema.json."""
import json
import re
from datetime import date
from decimal import Decimal
from pathlib import Path

from jsonschema import Draft4Validator, validators

SCHEMA = json.loads((Path(__file__).parent / "assets" / "ewb_schema.json").read_text(encoding="utf-8"))
VERSION = "1.0.0621"

SUPPLY = {"O": "Outward", "I": "Inward"}
SUB = {1: "Supply", 2: "Import", 3: "Export", 4: "Job Work", 5: "For Own Use", 6: "Job work Returns", 7: "Sales Return", 8: "Others",
       9: "SKD/CKD", 10: "Line Sales", 11: "Recipient Not Known", 12: "Exhibition or Fairs"}
SUB_FOR = {"O": [1, 3, 4, 5, 8, 9, 10, 11, 12], "I": [1, 2, 4, 5, 6, 7, 8, 9, 12]}
DOC = {"INV": "Tax Invoice", "BIL": "Bill of Supply", "BOE": "Bill of Entry", "CHL": "Delivery Challan", "CNT": "Credit Note", "OTH": "Others"}
MODE = {1: "Road", 2: "Rail", 3: "Air", 4: "Ship"}
VEHICLE = {"R": "Regular", "O": "Over Dimensional Cargo"}
STATE_CODES = {35, 37, 12, 18, 10, 4, 22, 26, 25, 7, 30, 24, 6, 2, 1, 20, 29, 32, 31, 23, 27, 14, 17, 15, 13, 21, 99, 97, 34, 3, 8, 11, 33, 36, 16, 9, 5, 19, 38}
UNITS = {"BAG": "BAGS", "BAL": "BALE", "BDL": "BUNDLES", "BKL": "BUCKLES", "BOU": "BILLION OF UNITS", "BOX": "BOX", "BTL": "BOTTLES", "BUN": "BUNCHES",
         "CAN": "CANS", "CBM": "CUBIC METERS", "CCM": "CUBIC CENTIMETERS", "CMS": "CENTIMETERS", "CTN": "CARTONS", "DOZ": "DOZENS", "DRM": "DRUMS",
         "GGK": "GREAT GROSS", "GMS": "GRAMMES", "GRS": "GROSS", "GYD": "GROSS YARDS", "KGS": "KILOGRAMS", "KLR": "KILOLITRE", "KME": "KILOMETRE",
         "LTR": "LITRES", "MLT": "MILILITRE", "MTR": "METERS", "MTS": "METRIC TON", "NOS": "NUMBERS", "OTH": "OTHERS", "PAC": "PACKS", "PCS": "PIECES",
         "PRS": "PAIRS", "QTL": "QUINTAL", "ROL": "ROLLS", "SET": "SETS", "SQF": "SQUARE FEET", "SQM": "SQUARE METERS", "SQY": "SQUARE YARDS",
         "TBS": "TABLETS", "TGM": "TEN GROSS", "THD": "THOUSANDS", "TON": "TONNES", "TUB": "TUBES", "UGS": "US GALLONS", "UNT": "UNITS", "YDS": "YARDS"}
ALIAS = {"NO": "NOS", "NOS.": "NOS", "NUMBER": "NOS", "PC": "PCS", "PIECE": "PCS", "KG": "KGS", "KGS.": "KGS", "KILO": "KGS", "M": "MTR", "MT": "MTS",
         "RMT": "MTR", "METER": "MTR", "METRE": "MTR", "L": "LTR", "LITRE": "LTR", "LITER": "LTR", "ML": "MLT", "G": "GMS", "GM": "GMS", "GRAM": "GMS",
         "BAGS": "BAG", "SQFT": "SQF", "SQ.FT": "SQF", "SQMT": "SQM", "CUM": "CBM", "TONNE": "TON", "TONS": "TON", "QUINTAL": "QTL", "DOZEN": "DOZ",
         "PACK": "PAC", "PKT": "PAC", "SETS": "SET", "PAIR": "PRS", "ROLL": "ROL", "BOTTLE": "BTL", "TAB": "TBS", "STRIP": "PAC", "UNIT": "UNT", "BUNDLE": "BDL",
         "CARTON": "CTN", "DRUM": "DRM", "TUBE": "TUB", "YARD": "YDS", "KM": "KME", "HRS": "OTH", "DAYS": "OTH", "JOB": "OTH", "LS": "OTH", "LOT": "OTH"}
GSTIN_RE = re.compile(r"^[0-9]{2}[0-9A-Z]{13}$")
DOCNO_RE = re.compile(r"^[1-9A-Za-z][0-9A-Za-z/-]{0,15}$")
VEHICLE_RE = re.compile(r"^([A-Z]{2}[0-9]{1,2}[A-Z]{0,3}[0-9]{4}|[0-9]{2}BH[0-9]{4}[A-Z]{1,2}|TM[0-9]{6}|TR[0-9A-Z]{6,13}|DF[0-9A-Z]{1,13}|CD[0-9A-Z]{1,13})$")
FIELD = {"userGstin": "Your GSTIN", "supplyType": "Supply type", "subSupplyType": "Sub type", "docType": "Document type", "docNo": "Document number",
         "docDate": "Document date", "fromGstin": "From GSTIN", "fromTrdName": "From name", "fromAddr1": "From address", "fromPlace": "From place",
         "fromPincode": "From pincode", "fromStateCode": "From state", "actualFromStateCode": "Dispatch-from state", "toGstin": "To GSTIN",
         "toTrdName": "To name", "toAddr1": "To address", "toPlace": "To place", "toPincode": "To pincode", "toStateCode": "To state",
         "actualToStateCode": "Ship-to state", "totInvValue": "Invoice value", "transMode": "Transport mode", "transDistance": "Distance",
         "transporterName": "Transporter name", "transDocNo": "Transport doc / LR no.", "vehicleNo": "Vehicle number", "itemList": "Items",
         "hsnCode": "HSN code", "productName": "Item name", "productDesc": "Item description", "qtyUnit": "Unit", "taxableAmount": "Taxable value"}


def _multiple_of(validator, m, instance, schema):
    if isinstance(instance, (int, float)) and not isinstance(instance, bool) and Decimal(str(instance)) % Decimal(str(m)) != 0:
        yield validators.ValidationError(f"{instance!r} is not a multiple of {m}")


Validator = validators.extend(Draft4Validator, {"multipleOf": _multiple_of})


def unit_code(u: str) -> str:
    k = str(u or "").strip().upper()
    return k if k in UNITS else ALIAS.get(k, ALIAS.get(k.rstrip("S"), "OTH") if k else "NOS")


STATE_NAMES = {"ANDAMAN AND NICOBAR": 35, "ANDHRA PRADESH": 37, "ARUNACHAL PRADESH": 12, "ASSAM": 18, "BIHAR": 10, "CHANDIGARH": 4, "CHHATTISGARH": 22,
               "DADRA AND NAGAR HAVELI": 26, "DAMAN AND DIU": 25, "DELHI": 7, "GOA": 30, "GUJARAT": 24, "HARYANA": 6, "HIMACHAL PRADESH": 2,
               "JAMMU AND KASHMIR": 1, "JHARKHAND": 20, "KARNATAKA": 29, "KERALA": 32, "LAKSHADWEEP": 31, "MADHYA PRADESH": 23, "MAHARASHTRA": 27,
               "MANIPUR": 14, "MEGHALAYA": 17, "MIZORAM": 15, "NAGALAND": 13, "ODISHA": 21, "OTHER COUNTRIES": 99, "OTHER TERRITORY": 97,
               "PUDUCHERRY": 34, "PUNJAB": 3, "RAJASTHAN": 8, "SIKKIM": 11, "TAMIL NADU": 33, "TELANGANA": 36, "TRIPURA": 16, "UTTAR PRADESH": 9,
               "UTTARAKHAND": 5, "WEST BENGAL": 19, "LADAKH": 38}


def _st(s) -> int:
    m = re.match(r"^(\d{1,2})", str(s or "").strip())
    if m:
        return int(m.group(1))
    return STATE_NAMES.get(str(s or "").strip().upper().replace("&", "AND"), 0)


def _dmy(iso: str) -> str:
    return f"{iso[8:10]}/{iso[5:7]}/{iso[0:4]}" if re.match(r"^\d{4}-\d{2}-\d{2}", iso or "") else ""


def _r(x) -> float:
    return round(float(x or 0), 2)


def _int(x) -> int:
    d = re.sub(r"\D", "", str(x or ""))
    return int(d) if d else 0


def build(f: dict, s: dict) -> dict:
    out = f.get("supplyType", "O") != "I"
    gstin = (s.get("gstin") or "").upper()
    me_st, party_st = _st(s.get("state")), _st(f.get("toState"))
    act_party = _st(f.get("shipState")) or party_st
    party_g = (f.get("toGstin") or "").strip().upper() or "URP"
    me = {"Gstin": gstin, "TrdName": (s.get("company_name") or "")[:100], "Addr1": (s.get("address") or "")[:120], "Addr2": "",
          "Place": (f.get("fromPlace") or "")[:50], "Pincode": _int(f.get("fromPincode")), "StateCode": me_st, "act": me_st}
    pt = {"Gstin": party_g, "TrdName": (f.get("toName") or "")[:100], "Addr1": (f.get("toAddr") or "")[:120], "Addr2": "",
          "Place": (f.get("toPlace") or "")[:50], "Pincode": _int(f.get("toPincode")), "StateCode": party_st, "act": act_party}
    fr, to = (me, pt) if out else (pt, me)
    items = f.get("items") or []
    intra = fr["StateCode"] and fr["StateCode"] == to["StateCode"]
    t = f.get("totals") or {}
    by = {}
    for i in items:
        by[_int(i.get("hsn"))] = by.get(_int(i.get("hsn")), 0) + float(i.get("taxable") or 0)
    bill = {
        "userGstin": gstin, "supplyType": "O" if out else "I", "subSupplyType": int(f.get("subSupplyType") or 1), "subSupplyDesc": (f.get("subSupplyDesc") or "")[:20],
        "docType": f.get("docType") or "INV", "docNo": (f.get("docNo") or "").strip(), "docDate": _dmy(f.get("docDate") or ""),
        **{f"from{k}": v for k, v in fr.items() if k != "act"}, "actualFromStateCode": fr["act"],
        **{f"to{k}": v for k, v in to.items() if k != "act"}, "actualToStateCode": to["act"],
        "totalValue": _r(t.get("taxable")), "cgstValue": _r(t.get("cgst")), "sgstValue": _r(t.get("sgst")), "igstValue": _r(t.get("igst")), "cessValue": 0,
        "totInvValue": _r(t.get("total")), "transMode": int(f.get("transMode") or 1), "transDistance": _int(f.get("transDistance")),
        "transporterName": (f.get("transporterName") or "")[:100], "transporterId": (f.get("transporterId") or "").strip().upper(),
        "transDocNo": (f.get("transDocNo") or "").strip()[:15], "transDocDate": _dmy(f.get("transDocDate") or ""),
        "vehicleNo": re.sub(r"[\s-]", "", f.get("vehicleNo") or "").upper(), "vehicleType": f.get("vehicleType") or "R",
        "mainHsnCode": max(by, key=by.get) if by else 0,
        "itemList": [{"itemNo": n + 1, "productName": (i.get("description") or "").split("\n")[0][:100], "productDesc": (i.get("description") or "")[:100],
                      "hsnCode": _int(i.get("hsn")), "quantity": round(float(i.get("qty") or 0), 3), "qtyUnit": unit_code(i.get("unit")),
                      "taxableAmount": _r(i.get("taxable")),
                      "sgstRate": round(float(i.get("gst_rate") or 0) / 2, 3) if intra else 0, "cgstRate": round(float(i.get("gst_rate") or 0) / 2, 3) if intra else 0,
                      "igstRate": 0 if intra else round(float(i.get("gst_rate") or 0), 3), "cessRate": 0} for n, i in enumerate(items)],
    }
    return {"version": VERSION, "billLists": [bill]}


def _schema_errors(doc: dict) -> list:
    msgs, seen = [], set()
    for e in sorted(Validator(SCHEMA).iter_errors(doc), key=lambda e: [str(p) for p in e.path]):
        if e.path and e.path[-1] in ("fromPincode", "toPincode") and e.validator in ("minimum", "maximum"):
            continue  # the rule check below gives one clear "must be 6 digits" message
        if e.instance == "URP" and e.path and e.path[-1] in ("fromGstin", "toGstin"):
            continue  # Validations sheet rule 8: unregistered party is passed as URP
        path = [p for p in e.path if p != "billLists" and not isinstance(p, int)]
        idx = [p for p in e.path if isinstance(p, int)]
        name = FIELD.get(path[-1] if path else "", path[-1] if path else "E-way bill")
        where = f"Item {idx[1] + 1}: " if len(idx) > 1 else ""
        if (where, name) in seen:
            continue
        seen.add((where, name))
        if e.validator == "required":
            miss = re.findall(r"'(\w+)'", e.message)[:1]
            msgs.append(f"{where}{FIELD.get(miss[0], miss[0]) if miss else name} is required")
        elif e.validator == "pattern":
            msgs.append(f"{where}{name} is not in the right format")
        elif e.validator in ("maxLength", "minLength"):
            msgs.append(f"{where}{name} must be {'at most' if e.validator == 'maxLength' else 'at least'} {e.validator_value} characters")
        elif e.validator in ("maximum", "minimum"):
            msgs.append(f"{where}{name} is out of range")
        elif e.validator == "enum":
            msgs.append(f"{where}{name} must be one of {', '.join(map(str, e.validator_value))}")
        else:
            msgs.append(f"{where}{name}: {e.message}")
    return msgs


def validate(doc: dict, today: str = "") -> list:
    """Official schema first, then the rules on the 'Validations' sheet, as plain messages."""
    e = _schema_errors(doc)
    b = (doc.get("billLists") or [{}])[0]
    today = today or date.today().isoformat()
    out = b.get("supplyType") == "O"
    me, party = ("from", "to") if out else ("to", "from")
    if not GSTIN_RE.match(b.get("userGstin") or ""):
        mine = (FIELD["userGstin"], FIELD[f"{me}Gstin"])
        e = [x for x in e if not x.startswith(mine)] + ["Add a valid company GSTIN in Settings"]
    elif b.get(f"{me}Gstin") != b.get("userGstin"):
        e.append("Your GSTIN must be the " + ("supplier (from)" if out else "recipient (to)") + " GSTIN")
    pg = b.get(f"{party}Gstin") or ""
    if pg != "URP" and not GSTIN_RE.match(pg):
        e.append(f"{'Recipient' if out else 'Supplier'} GSTIN is not valid (leave blank for unregistered)")
    if b.get("subSupplyType") not in SUB_FOR.get(b.get("supplyType"), []):
        e.append(f"Sub type '{SUB.get(b.get('subSupplyType'), b.get('subSupplyType'))}' is not allowed for {SUPPLY.get(b.get('supplyType'), '')} supply")
    if b.get("subSupplyType") == 8 and not (b.get("subSupplyDesc") or "").strip():
        e.append("Describe the sub type when it is 'Others'")
    if b.get("docNo") and not DOCNO_RE.match(b["docNo"]):
        e.append("Document number can have only letters, digits, / and - (max 16), and cannot start with 0, / or -")
    dd = b.get("docDate") or ""
    iso = f"{dd[6:10]}-{dd[3:5]}-{dd[0:2]}" if len(dd) == 10 else ""
    if iso and iso > today:
        e.append("Document date cannot be in the future")
    for k in ("fromPincode", "toPincode"):
        if not (100000 <= int(b.get(k) or 0) <= 999999):
            e.append(f"{FIELD[k]} must be 6 digits")
    for k in ("fromStateCode", "toStateCode", "actualFromStateCode", "actualToStateCode"):
        if b.get(k) not in STATE_CODES:
            e.append(f"Select the {FIELD[k].lower()}")
    if b.get("subSupplyType") == 3 and b.get("toStateCode") != 99:
        e.append("For export, the bill-to state must be 'Other Country' (99)")
    if b.get("subSupplyType") == 2 and b.get("fromStateCode") != 99:
        e.append("For import, the bill-from state must be 'Other Country' (99)")
    if not b.get("fromTrdName") or not b.get("toTrdName"):
        e.append(f"{'Recipient' if out else 'Supplier'} name is required")
    if not (0 <= int(b.get("transDistance") or 0) <= 4000):
        e.append("Approximate distance must be 0 to 4000 km (0 lets the portal work it out from the pincodes)")
    mode = b.get("transMode")
    if mode not in MODE:
        e.append("Choose a transport mode")
    elif mode == 1:
        if b.get("vehicleNo") and not VEHICLE_RE.match(b["vehicleNo"]):
            e.append("Vehicle number is not valid (e.g. MH12AB1234)")
        if not b.get("vehicleNo") and not b.get("transporterId"):
            e.append("Enter a vehicle number (e.g. MH12AB1234) or a transporter ID")
        if b.get("vehicleType") not in VEHICLE:
            e.append("Vehicle type must be Regular or Over Dimensional Cargo")
    elif not (b.get("transDocNo") and b.get("transDocDate")):
        e.append(f"For {MODE[mode]} transport, the transport document number and date are required")
    if b.get("transDocDate") and iso:
        td = b["transDocDate"]
        if f"{td[6:10]}-{td[3:5]}-{td[0:2]}" < iso:
            e.append("Transport document date cannot be before the document date")
    if b.get("transporterId") and not GSTIN_RE.match(b["transporterId"]):
        e.append("Transporter ID must be a 15-character GSTIN or TRANSIN")
    items = b.get("itemList") or []
    if not items:
        e.append("Add at least one item")
    intra = b.get("fromStateCode") == b.get("toStateCode")
    for n, i in enumerate(items, 1):
        if not i.get("hsnCode") or len(str(i["hsnCode"])) < 4:
            e.append(f"Item {n}: HSN code must have at least 4 digits")
        if i.get("qtyUnit") not in UNITS:
            e.append(f"Item {n}: unit must be one of the official unit codes")
        if intra and i.get("igstRate"):
            e.append(f"Item {n}: same-state supply must use CGST + SGST, not IGST")
        if not intra and (i.get("cgstRate") or i.get("sgstRate")):
            e.append(f"Item {n}: inter-state supply must use IGST, not CGST + SGST")
    if intra and b.get("igstValue"):
        e.append("Both parties are in the same state, so the document must have CGST + SGST, not IGST")
    if not intra and (b.get("cgstValue") or b.get("sgstValue")):
        e.append("The parties are in different states, so the document must have IGST, not CGST + SGST")
    return list(dict.fromkeys(e))


def masters() -> dict:
    return {"supply": SUPPLY, "sub": SUB, "sub_for": SUB_FOR, "doc": DOC, "mode": MODE, "vehicle": VEHICLE, "units": UNITS}

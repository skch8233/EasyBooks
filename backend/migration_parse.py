"""Round 32 Phase C: free rule-based parsers for migration. Output is one neutral model:
{company, groups:[{name,parent}], ledgers:[{name,group,opening(+Dr/-Cr),gstin,state,address,phone,email}], items:[{name,unit,hsn,gst_rate,opening_qty,opening_rate,godown}],
 godowns:[name], vtypes:[{name,parent}], vouchers:[{type,number,date,party,narration,reference,lines:[{ledger,amount(+Dr)}],stock:[{item,qty,rate,amount,godown}]}]}"""
import csv
import io
import json
import re
import zipfile
import xml.etree.ElementTree as ET
from datetime import date, datetime

from fastapi import HTTPException

TALLY_RAW = re.compile(r"(\.900$|\.1800$|\.tsf$|company\.\d+$|tranmgr|linkmgr|manager\.\d+)", re.I)
BAD_XML = re.compile(r"&#(?:x0*[0-8bcef]|x0*1[0-9a-f]|0*(?:[0-8]|1[1-2]|1[4-9]|2[0-9]|3[01]));", re.I)
CTRL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")


def num(x) -> float:
    if x is None or x == "":
        return 0.0
    if isinstance(x, (int, float)):
        return float(x)
    s = str(x).strip()
    neg = s.startswith("(") and s.endswith(")")
    m = re.search(r"-?[\d,]*\.?\d+", s.replace(" ", ""))
    v = float(m.group(0).replace(",", "")) if m else 0.0
    return -v if neg else v


def dt(x) -> str:
    if isinstance(x, datetime):
        return x.date().isoformat()
    if isinstance(x, date):
        return x.isoformat()
    s = str(x or "").strip()
    for f in ("%Y%m%d", "%d-%m-%Y", "%d/%m/%Y", "%Y-%m-%d", "%d-%b-%Y", "%d-%b-%y", "%d.%m.%Y", "%d/%m/%y", "%Y-%m-%d %H:%M:%S"):
        try:
            return datetime.strptime(s, f).date().isoformat()
        except ValueError:
            pass
    return ""


def decode(raw: bytes) -> str:
    if raw[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return raw.decode("utf-16")
    if len(raw) > 3 and raw[1:2] == b"\x00":
        return raw.decode("utf-16-le", errors="ignore")
    return raw.decode("utf-8-sig", errors="ignore")


def empty() -> dict:
    return {"company": {}, "groups": [], "ledgers": [], "items": [], "godowns": [], "vtypes": [], "vouchers": []}


def merge(a: dict, b: dict) -> dict:
    for k in ("groups", "ledgers", "items", "godowns", "vtypes", "vouchers"):
        a[k] += b.get(k, [])
    a["company"] = a["company"] or b.get("company", {})
    return a


def unzip(name: str, raw: bytes) -> list:
    if not name.lower().endswith(".zip"):
        return [(name, raw)]
    try:
        z = zipfile.ZipFile(io.BytesIO(raw))
    except zipfile.BadZipFile:
        raise HTTPException(400, f"{name} is not a valid zip file")
    names = [n for n in z.namelist() if not n.endswith("/")]
    if any(TALLY_RAW.search(n.split("/")[-1]) for n in names) and not any(n.lower().endswith((".xml", ".xlsx", ".csv", ".json")) for n in names):
        raise HTTPException(400, "This looks like a raw Tally data folder. That is Tally's private format and can't be read. In Tally Prime use Alt+E Export > Masters > All Masters (XML), "
                                 "and Alt+E Export > Transactions > Day Book (XML, full date range), then upload those XML files.")
    return [(n.split("/")[-1], z.read(n)) for n in names if n.lower().endswith((".xml", ".xlsx", ".xls", ".csv", ".json"))]


# ---------------- Tally XML ----------------
t = lambda e, tag: (e.findtext(tag) or "").strip()


def _gstin(e) -> str:
    for p in ("PARTYGSTIN", "GSTIN", "LEDGSTREGDETAILS.LIST/GSTIN", "LEDMAILINGDETAILS.LIST/GSTIN"):
        v = (e.findtext(p) or "").strip().upper()
        if v:
            return v
    return ""


def parse_tally(text: str) -> dict:
    text = CTRL.sub("", BAD_XML.sub("", text))
    try:
        root = ET.fromstring(text)
    except ET.ParseError as ex:
        raise HTTPException(400, f"This XML file could not be read ({ex}). Export it again from Tally as XML (Data Interchange).")
    if root.tag.upper() != "ENVELOPE" and root.find(".//TALLYMESSAGE") is None:
        return None
    out = empty()
    for e in root.iter("COMPANY"):
        out["company"] = {"name": e.get("NAME") or t(e, "NAME"), "gstin": _gstin(e), "state": t(e, "STATENAME")}
    for e in root.iter("GROUP"):
        out["groups"].append({"name": e.get("NAME") or t(e, "NAME"), "parent": t(e, "PARENT")})
    for e in root.iter("LEDGER"):
        nm = e.get("NAME") or t(e, "NAME") or t(e, "LANGUAGENAME.LIST/NAME.LIST/NAME")
        if not nm:
            continue
        addr = ", ".join(x.text.strip() for x in e.findall("ADDRESS.LIST/ADDRESS") if x.text) or ", ".join(x.text.strip() for x in e.findall(".//ADDRESS") if x.text)
        out["ledgers"].append({"name": nm, "group": t(e, "PARENT"), "opening": -num(t(e, "OPENINGBALANCE")), "gstin": _gstin(e),
                               "state": t(e, "LEDSTATENAME") or t(e, "STATENAME"), "address": addr[:300], "phone": t(e, "LEDGERPHONE") or t(e, "LEDGERMOBILE"),
                               "email": t(e, "EMAIL")})
    for e in root.iter("STOCKITEM"):
        nm = e.get("NAME") or t(e, "NAME")
        if not nm:
            continue
        rate = num(t(e, "GSTDETAILS.LIST/STATEWISEDETAILS.LIST/RATEDETAILS.LIST/GSTRATE") or t(e, ".//GSTRATE"))
        out["items"].append({"name": nm, "unit": t(e, "BASEUNITS") or "Nos", "hsn": t(e, ".//HSNCODE"), "gst_rate": rate if rate <= 40 else 0,
                             "opening_qty": abs(num(t(e, "OPENINGBALANCE"))), "opening_rate": abs(num(t(e, "OPENINGRATE"))), "opening_value": abs(num(t(e, "OPENINGVALUE"))),
                             "godown": t(e, "BATCHALLOCATIONS.LIST/GODOWNNAME")})
    for e in root.iter("GODOWN"):
        if e.get("NAME"):
            out["godowns"].append(e.get("NAME"))
    for e in root.iter("VOUCHERTYPE"):
        if e.get("NAME"):
            out["vtypes"].append({"name": e.get("NAME"), "parent": t(e, "PARENT")})
    for e in root.iter("VOUCHER"):
        lines = []
        for le in list(e.iter("ALLLEDGERENTRIES.LIST")) + list(e.iter("LEDGERENTRIES.LIST")):
            nm = t(le, "LEDGERNAME")
            if nm:
                lines.append({"ledger": nm, "amount": round(-num(t(le, "AMOUNT")), 2)})
        stock = []
        for ie in list(e.iter("ALLINVENTORYENTRIES.LIST")) + list(e.iter("INVENTORYENTRIES.LIST")):
            nm = t(ie, "STOCKITEMNAME")
            if nm:
                stock.append({"item": nm, "qty": abs(num(t(ie, "ACTUALQTY") or t(ie, "BILLEDQTY"))), "rate": abs(num(t(ie, "RATE"))), "amount": abs(num(t(ie, "AMOUNT"))),
                              "godown": t(ie, "BATCHALLOCATIONS.LIST/GODOWNNAME")})
        if t(e, "ISCANCELLED") == "Yes" or t(e, "ISDELETED") == "Yes":
            continue
        out["vouchers"].append({"type": e.get("VCHTYPE") or t(e, "VOUCHERTYPENAME"), "number": t(e, "VOUCHERNUMBER"), "date": dt(t(e, "DATE")),
                                "party": t(e, "PARTYLEDGERNAME"), "narration": t(e, "NARRATION")[:500], "reference": t(e, "REFERENCE"), "lines": lines, "stock": stock})
    return out


# ---------------- tables (BUSY / Marg / any Excel, CSV, XML, JSON) ----------------
SYN = {
    "ledger": ["ledger name", "account name", "ledger", "account", "party name", "name", "particulars", "a/c name"],
    "group": ["group name", "under group", "group", "under", "parent", "account group"],
    "opening": ["opening balance", "op. bal", "op bal", "opening", "op.balance", "balance"],
    "drcr": ["dr/cr", "dr / cr", "type", "balance type", "d/c"],
    "debit": ["debit", "dr amount", "dr", "debit amount", "withdrawal"],
    "credit": ["credit", "cr amount", "cr", "credit amount", "deposit"],
    "gstin": ["gstin", "gst no", "gstin/uin", "gst number"],
    "state": ["state"], "address": ["address"], "phone": ["mobile", "phone", "contact"], "email": ["email", "e-mail"],
    "date": ["voucher date", "date", "vch date", "bill date", "doc date"],
    "vtype": ["voucher type", "vch type", "type of voucher", "vouchertype", "voucher"],
    "number": ["voucher no", "vch no", "voucher number", "bill no", "doc no", "invoice no", "number"],
    "amount": ["amount", "value"], "narration": ["narration", "remarks", "description"],
    "item": ["item name", "stock item", "product name", "item", "product"], "unit": ["unit", "uom"], "hsn": ["hsn", "hsn/sac", "hsn code"],
    "gst_rate": ["gst %", "gst rate", "tax rate", "gst"], "qty": ["opening qty", "op. qty", "quantity", "qty", "closing qty", "stock qty"],
    "rate": ["opening rate", "rate", "purchase rate", "cost"], "godown": ["godown", "location", "warehouse"],
}
KIND_COLS = {"ledgers": ["ledger", "group", "opening", "drcr", "debit", "credit", "gstin", "state", "address", "phone", "email"],
             "vouchers": ["date", "vtype", "number", "ledger", "debit", "credit", "amount", "drcr", "narration"],
             "items": ["item", "group", "unit", "hsn", "gst_rate", "qty", "rate", "godown"]}


def tables(name: str, raw: bytes) -> list:
    """[(sheet, header, rows)] from xlsx / csv / json / generic xml."""
    low = name.lower()
    if low.endswith(".csv"):
        rows = list(csv.reader(io.StringIO(decode(raw))))
        return [(name, *_head(rows))] if rows else []
    if low.endswith((".xlsx", ".xlsm")):
        import openpyxl
        try:
            wb = openpyxl.load_workbook(io.BytesIO(raw), read_only=True, data_only=True)
        except Exception:
            raise HTTPException(400, f"Could not open {name}. Save it as .xlsx or CSV and try again.")
        out = []
        for ws in wb.worksheets:
            rows = [list(r) for r in ws.iter_rows(values_only=True) if any(c not in (None, "") for c in r)]
            if len(rows) > 1:
                out.append((f"{name}:{ws.title}", *_head(rows)))
        return out
    if low.endswith(".xls"):
        raise HTTPException(400, f"{name} is an old .xls file. Open it in Excel and save as .xlsx, then upload again.")
    if low.endswith(".json"):
        try:
            j = json.loads(decode(raw))
        except ValueError:
            raise HTTPException(400, f"{name} is not valid JSON")
        recs = j if isinstance(j, list) else next((v for v in j.values() if isinstance(v, list)), []) if isinstance(j, dict) else []
        recs = [r for r in recs if isinstance(r, dict)]
        if not recs:
            return []
        head = list(dict.fromkeys(k for r in recs for k in r))
        return [(name, head, [[r.get(h) for h in head] for r in recs])]
    if low.endswith(".xml"):
        root = ET.fromstring(CTRL.sub("", BAD_XML.sub("", decode(raw))))
        groups = {}
        for e in root.iter():
            kids = list(e)
            if kids and all(len(list(k)) == 0 for k in kids):
                groups.setdefault(e.tag, []).append({k.tag: (k.text or "").strip() for k in kids} | {f"@{a}": v for a, v in e.attrib.items()})
        best = max(groups.values(), key=len) if groups else []
        if len(best) < 1:
            return []
        head = list(dict.fromkeys(k for r in best for k in r))
        return [(name, head, [[r.get(h) for h in head] for r in best])]
    return []


def _head(rows):
    for i, r in enumerate(rows[:15]):
        cells = [str(c or "").strip().lower() for c in r]
        hits = sum(1 for c in cells if c and any(c == s or c.startswith(s) for v in SYN.values() for s in v))
        if hits >= 2:
            return [str(c or "").strip() for c in r], rows[i + 1:]
    return [str(c or "").strip() for c in rows[0]], rows[1:]


def guess_kind(head) -> str:
    h = " ".join(x.lower() for x in head)
    if any(w in h for w in ("voucher", "vch", "debit", "credit")) and "date" in h:
        return "vouchers"
    if any(w in h for w in ("item", "product", "hsn", "qty")):
        return "items"
    return "ledgers"


def suggest(head, kind) -> dict:
    """{field: column index} using exact, then prefix, then contains matches."""
    m, low = {}, [h.lower().strip() for h in head]
    for f in KIND_COLS[kind]:
        for mode in ("eq", "pre", "in"):
            for s in SYN[f]:
                for i, h in enumerate(low):
                    if i in m.values():
                        continue
                    if (mode == "eq" and h == s) or (mode == "pre" and h.startswith(s)) or (mode == "in" and len(s) > 3 and s in h):
                        m[f] = i
                        break
                if f in m:
                    break
            if f in m:
                break
    return m


def from_table(kind: str, head, rows, cols: dict) -> dict:
    out = empty()
    g = lambda r, f: (r[cols[f]] if f in cols and cols[f] is not None and cols[f] < len(r) else None)
    signed = lambda r: (num(g(r, "debit")) - num(g(r, "credit"))) if ("debit" in cols or "credit" in cols) else \
        num(g(r, "opening" if kind == "ledgers" else "amount")) * (-1 if str(g(r, "drcr") or "").strip().lower().startswith("c") else 1)
    if kind == "ledgers":
        for r in rows:
            nm = str(g(r, "ledger") or "").strip()
            if nm:
                out["ledgers"].append({"name": nm, "group": str(g(r, "group") or "").strip(), "opening": round(signed(r), 2), "gstin": str(g(r, "gstin") or "").strip().upper(),
                                       "state": str(g(r, "state") or ""), "address": str(g(r, "address") or "")[:300], "phone": str(g(r, "phone") or ""), "email": str(g(r, "email") or "")})
    elif kind == "items":
        for r in rows:
            nm = str(g(r, "item") or "").strip()
            if nm:
                out["items"].append({"name": nm, "unit": str(g(r, "unit") or "Nos"), "hsn": str(g(r, "hsn") or ""), "gst_rate": num(g(r, "gst_rate")),
                                     "opening_qty": num(g(r, "qty")), "opening_rate": num(g(r, "rate")), "godown": str(g(r, "godown") or "").strip()})
                if out["items"][-1]["godown"]:
                    out["godowns"].append(out["items"][-1]["godown"])
    else:
        cur, last = None, ("", "", "")
        for r in rows:
            d, vt, no = dt(g(r, "date")), str(g(r, "vtype") or "").strip(), str(g(r, "number") or "").strip()
            led = str(g(r, "ledger") or "").strip()
            if not led:
                continue
            key = (d or last[0], vt or last[1], no or last[2])
            if cur is None or key != last:
                cur = {"type": key[1], "number": key[2], "date": key[0], "party": "", "narration": str(g(r, "narration") or "")[:500], "reference": "", "lines": [], "stock": []}
                out["vouchers"].append(cur)
                last = key
            cur["lines"].append({"ledger": led, "amount": round(signed(r), 2)})
    return out

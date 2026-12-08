"""Round 32 Phase C: data migration - Tally XML (masters + day book, UTF-16), raw Tally folder refused, Marg/BUSY-style Excel ledgers,
generic CSV day book with column mapping (saved for reuse), validation, duplicate safety, opening conflicts, TB check, rollback, history."""
import io
import os
import uuid
import zipfile

import pytest
import requests
from pymongo import MongoClient

_env = dict(l.strip().split("=", 1) for l in open("/app/backend/.env") if "=" in l)
DB = MongoClient(_env["MONGO_URL"].strip('"'))[_env["DB_NAME"].strip('"')]
API = os.environ["REACT_APP_BACKEND_URL"].rstrip("/") + "/api"
U = uuid.uuid4().hex[:6]
CREATED = {"bids": [], "emails": []}


@pytest.fixture(scope="module", autouse=True)
def cleanup():
    yield
    mids = [m["id"] for m in DB.migrations.find({"business_id": {"$in": CREATED["bids"]}})]
    for c in ("migration_data", "migration_files", "migration_backups"):
        DB[c].delete_many({"migration_id": {"$in": mids}})
    for col in DB.list_collection_names():
        DB[col].delete_many({"business_id": {"$in": CREATED["bids"]}})
    DB.businesses.delete_many({"id": {"$in": CREATED["bids"]}})
    DB.users.delete_many({"email": {"$in": CREATED["emails"]}})


def signup(tag):
    em = f"t32c{tag}{U}@test.in"
    r = requests.post(f"{API}/auth/signup", json={"business_name": f"TEST_32C {tag}", "name": "Owner", "email": em, "password": "Test@1234",
                                                  "state": "27-Maharashtra", "industry_type": "services"}).json()
    CREATED["bids"].append(r["user"]["business_id"]); CREATED["emails"].append(em)
    s = requests.Session()
    s.headers.update({"Authorization": f"Bearer {r['token']}"})
    fy = [f for f in s.get(f"{API}/financial-years").json() if f.get("is_active")][0]
    return s, r["user"]["business_id"], fy


def masters_xml(y):
    led = lambda n, p, ob="", g="": f'<TALLYMESSAGE><LEDGER NAME="{n}"><PARENT>{p}</PARENT><OPENINGBALANCE>{ob}</OPENINGBALANCE>{f"<PARTYGSTIN>{g}</PARTYGSTIN>" if g else ""}</LEDGER></TALLYMESSAGE>'
    return f'''<ENVELOPE><HEADER><TALLYREQUEST>Import Data</TALLYREQUEST></HEADER><BODY><IMPORTDATA><REQUESTDATA>
<TALLYMESSAGE><GROUP NAME="North Debtors"><PARENT>Sundry Debtors</PARENT></GROUP></TALLYMESSAGE>
<TALLYMESSAGE><GROUP NAME="Mystery Group"><PARENT></PARENT></GROUP></TALLYMESSAGE>
{led("HDFC Bank", "Bank Accounts", "-50000.00")}{led("Ravi Traders", "North Debtors", "-12000.00", "27AAACR1234A1Z5")}
{led("Kumar Supplies", "Sundry Creditors", "8000.00")}{led("Capital A/c", "Capital Account", "54000.00")}
{led("Sales GST 18%", "Sales Accounts")}{led("Purchase GST 18%", "Purchase Accounts")}{led("Output CGST", "Duties &amp; Taxes")}{led("Output SGST", "Duties &amp; Taxes")}
{led("Rent", "Indirect Expenses")}{led("Odd Ledger", "Mystery Group")}
<TALLYMESSAGE><GODOWN NAME="Bhiwandi Godown"><PARENT></PARENT></GODOWN></TALLYMESSAGE>
<TALLYMESSAGE><STOCKITEM NAME="Steel Pipe"><BASEUNITS>Nos</BASEUNITS><OPENINGBALANCE> 10 Nos</OPENINGBALANCE><OPENINGRATE>500.00/Nos</OPENINGRATE><OPENINGVALUE>-5000.00</OPENINGVALUE></STOCKITEM></TALLYMESSAGE>
<TALLYMESSAGE><VOUCHERTYPE NAME="GST Sales"><PARENT>Sales</PARENT></VOUCHERTYPE></TALLYMESSAGE>
</REQUESTDATA></IMPORTDATA></BODY></ENVELOPE>'''


def daybook_xml(y):
    le = lambda n, a: f"<ALLLEDGERENTRIES.LIST><LEDGERNAME>{n}</LEDGERNAME><AMOUNT>{a}</AMOUNT></ALLLEDGERENTRIES.LIST>"
    v = lambda typ, no, d, body, extra="": f'<TALLYMESSAGE><VOUCHER VCHTYPE="{typ}"><DATE>{d}</DATE><VOUCHERTYPENAME>{typ}</VOUCHERTYPENAME><VOUCHERNUMBER>{no}</VOUCHERNUMBER><NARRATION>Imported &#4;test</NARRATION>{body}{extra}</VOUCHER></TALLYMESSAGE>'
    inv = "<ALLINVENTORYENTRIES.LIST><STOCKITEMNAME>Steel Pipe</STOCKITEMNAME><ACTUALQTY> 4 Nos</ACTUALQTY><RATE>2500.00/Nos</RATE><AMOUNT>10000.00</AMOUNT><BATCHALLOCATIONS.LIST><GODOWNNAME>Bhiwandi Godown</GODOWNNAME></BATCHALLOCATIONS.LIST></ALLINVENTORYENTRIES.LIST>"
    d1, d2 = f"{y}0410", f"{y}0415"
    return f'''<ENVELOPE><BODY><IMPORTDATA><REQUESTDATA>
{v("GST Sales", "S/1", d1, le("Ravi Traders", "-11800.00") + le("Sales GST 18%", "10000.00") + le("Output CGST", "900.00") + le("Output SGST", "900.00"), inv)}
{v("GST Sales", "S/1", d1, le("Ravi Traders", "-11800.00") + le("Sales GST 18%", "10000.00") + le("Output CGST", "900.00") + le("Output SGST", "900.00"))}
{v("Receipt", "R/1", d2, le("HDFC Bank", "-11800.00") + le("Ravi Traders", "11800.00"))}
{v("Payment", "P/1", d2, le("Rent", "-5000.00") + le("HDFC Bank", "5000.00") + le("Electricity", "-100.00") + le("HDFC Bank", "100.00"))}
{v("Journal", "J/1", d2, le("Rent", "-100.00") + le("HDFC Bank", "90.00"))}
{v("Sales Order", "SO/1", d2, le("Ravi Traders", "-5.00") + le("Sales GST 18%", "5.00"))}
</REQUESTDATA></IMPORTDATA></BODY></ENVELOPE>'''


def up(s, source, files):
    return s.post(f"{API}/migration/analyse", data={"source": source}, files=[("files", f) for f in files])


@pytest.fixture(scope="module")
def T():
    s, bid, fy = signup("tally")
    y = fy["start_date"][:4]
    r = up(s, "tally", [("Master.xml", masters_xml(y).encode("utf-16")), ("DayBook.xml", daybook_xml(y).encode("utf-8"))])
    assert r.status_code == 200, r.text
    return {"s": s, "bid": bid, "m": r.json(), "y": y}


def test_analyse_tally(T):
    m = T["m"]
    rep = m["report"]
    gm = {g["source"]: g["key"] for g in rep["group_map"]}
    assert gm["North Debtors"] == "sundry_debtors" and gm["Mystery Group"] is None
    vt = {v["source"]: v["type"] for v in rep["vtype_map"]}
    assert vt["GST Sales"] == "sales" and vt["Sales Order"] == "skip" and vt["Receipt"] == "receipt"
    assert rep["counts"]["duplicates_in_file"] == 1 and rep["counts"]["invalid_vouchers"] == 1 and rep["counts"]["items"] == 1
    assert any("Odd Ledger" in e for e in rep["errors"]) and any("J/1" in e for e in rep["warnings"])
    assert any(x["name"] == "Electricity" for x in rep["missing_ledgers"])
    assert rep["opening_tb"] == {"dr": 62000.0, "cr": 62000.0, "difference": 0.0}
    assert not rep["ready"]
    assert T["s"].post(f"{API}/migration/{m['id']}/import", json={"confirm": True}).status_code == 400


def test_map_import_report(T):
    s, m = T["s"], T["m"]
    r = s.post(f"{API}/migration/{m['id']}/mapping", json={"groups": {"Mystery Group": "indirect_expense"}, "ledgers": {"Electricity": "indirect_expense"}, "vtypes": {"Journal": "skip"}})
    assert r.status_code == 200, r.text
    assert r.json()["report"]["ready"] is True, r.json()["report"]["errors"]
    assert s.post(f"{API}/migration/{m['id']}/import", json={"confirm": False}).status_code == 400
    r = s.post(f"{API}/migration/{m['id']}/import", json={"confirm": True})
    assert r.status_code == 200, r.text
    res = r.json()["result"]
    assert res["created"]["vouchers"] == 3 and res["created"]["items"] == 1 and res["created"]["locations"] == 1 and res["created"]["stock_moves"] == 1
    assert res["skipped"]["duplicate_in_file"] == 1 and res["skipped"]["non_accounting"] == 2
    assert res["tb"]["matched"] is True, res["tb"]
    bid = T["bid"]
    v = DB.vouchers.find_one({"business_id": bid, "voucher_no": "S/1"})
    assert v["voucher_type"] == "sales" and v["amount"] == 11800 and v["narration"] == "Imported test"
    assert DB.ledgers.find_one({"business_id": bid, "name": "Ravi Traders"})["gstin"] == "27AAACR1234A1Z5"
    assert DB.ledgers.find_one({"business_id": bid, "name": "HDFC Bank"})["opening_type"] == "Dr"
    it = next(x for x in s.get(f"{API}/stock-items").json()["items"] if x["name"] == "Steel Pipe")
    assert it["on_hand"] == 6
    assert DB.migration_backups.count_documents({"migration_id": m["id"]}) > 0
    again = up(s, "tally", [("DayBook.xml", daybook_xml(T["y"]).encode())]).json()
    r2 = s.post(f"{API}/migration/{again['id']}/mapping", json={"vtypes": {"Journal": "skip"}, "ledgers": {"Electricity": "indirect_expense"}}).json()
    res2 = s.post(f"{API}/migration/{again['id']}/import", json={"confirm": True}).json()["result"]
    assert res2["created"].get("vouchers", 0) == 0 and res2["skipped"]["already_in_books"] == 3
    T["mid"] = m["id"]


def test_rollback_and_history(T):
    s, bid = T["s"], T["bid"]
    hist = s.get(f"{API}/migration").json()
    assert [h["status"] for h in hist][:2] == ["imported", "imported"]
    r = s.post(f"{API}/migration/{T['mid']}/rollback")
    assert r.status_code == 200, r.text
    assert DB.vouchers.count_documents({"business_id": bid, "migration_id": T["mid"]}) == 0
    assert not DB.ledgers.find_one({"business_id": bid, "name": "Ravi Traders"})
    assert s.post(f"{API}/migration/{T['mid']}/rollback").status_code == 400


def test_raw_tally_folder_refused():
    s, _, _ = signup("raw")
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("010005/Company.900", b"\x00\x01")
        z.writestr("010005/Master.1800", b"\x00\x01")
    r = up(s, "tally", [("010005.zip", buf.getvalue())])
    assert r.status_code == 400 and "Alt+E" in r.text


def test_excel_ledgers_and_csv_daybook_mapping():
    import openpyxl
    s, bid, fy = signup("xls")
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(["Ledger List"]); ws.append([])
    ws.append(["Account Name", "Group", "Op. Bal", "Dr/Cr", "GSTIN"])
    ws.append(["Mehta & Sons", "Sundry Debtors", 5000, "Dr", ""]); ws.append(["Cash", "Cash-in-Hand", 2000, "Dr", ""]); ws.append(["Owner Capital", "Capital Account", 7000, "Cr", ""])
    b = io.BytesIO(); wb.save(b)
    d = fy["start_date"]
    csv = f"Dt,Kind,Ref,Account,Dr Amt,Cr Amt,Remarks\n{d},Receipt,1,Cash,5000,,from mehta\n{d},Receipt,1,Mehta & Sons,,5000,\n".encode()
    r = up(s, "marg", [("ledgers.xlsx", b.getvalue()), ("daybook.csv", csv)])
    assert r.status_code == 200, r.text
    m = r.json()
    t = {x["file"]: x for x in m["tables"]}
    assert t["ledgers.xlsx:Sheet"]["kind"] == "ledgers" and t["ledgers.xlsx:Sheet"]["map"]["opening"] == 2
    cash = DB.ledgers.find_one({"business_id": bid, "system_key": "cash"})
    assert m["report"]["counts"]["existing_ledgers"] >= 1
    if abs((cash.get("opening_balance") or 0) - 2000) > 0.01 and (cash.get("opening_balance") or 0):
        assert any(c["ledger"] == "Cash" for c in m["report"]["conflicts"])
    r = s.post(f"{API}/migration/{m['id']}/mapping", json={"tables": {"daybook.csv": {"kind": "vouchers", "map": {"date": 0, "vtype": 1, "number": 2, "ledger": 3, "debit": 4, "credit": 5, "narration": 6}}}})
    assert r.status_code == 200, r.text
    assert r.json()["report"]["counts"]["vouchers"] == 1 and r.json()["report"]["ready"], r.json()["report"]
    assert DB.migration_mappings.find_one({"business_id": bid, "source": "marg", "key": "Dt|Kind|Ref|Account|Dr Amt|Cr Amt|Remarks"})
    res = s.post(f"{API}/migration/{m['id']}/import", json={"confirm": True}).json()["result"]
    assert res["created"]["vouchers"] == 1 and res["created"]["ledgers"] == 2
    again = up(s, "marg", [("daybook.csv", csv)]).json()
    assert again["tables"][0]["kind"] == "vouchers" and again["tables"][0].get("saved")

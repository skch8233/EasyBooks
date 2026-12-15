"""Round 37 Phase 4 part 2: HR - employees, attendance, leave, PF/ESI payroll, ECR/ESI files, challan, employee self-service."""
import calendar
import os
import uuid
from datetime import date

import pytest
import requests
from pymongo import MongoClient

_env = {k: v.strip().strip('"') for k, v in (l.strip().split("=", 1) for l in open("/app/backend/.env") if "=" in l)}
DB = MongoClient(_env["MONGO_URL"])[_env["DB_NAME"]]
API = os.environ["REACT_APP_BACKEND_URL"].rstrip("/") + "/api/"
U = uuid.uuid4().hex[:6]
C = {"emails": [], "bids": []}
TODAY = date.today()
PREV = date(TODAY.year - (TODAY.month == 1), (TODAY.month - 2) % 12 + 1, 1)
M = PREV.strftime("%Y-%m")
DIM = calendar.monthrange(PREV.year, PREV.month)[1]
d = lambda n: f"{M}-{n:02d}"


@pytest.fixture(scope="module", autouse=True)
def cleanup():
    yield
    for c in DB.list_collection_names():
        DB[c].delete_many({"business_id": {"$in": C["bids"]}})
    DB.businesses.delete_many({"id": {"$in": C["bids"]}})
    DB.users.delete_many({"email": {"$in": C["emails"]}})


def login(em, pw="Test@1234"):
    x = requests.Session()
    r = requests.post(f"{API}auth/login", json={"email": em, "password": pw})
    assert r.status_code == 200, r.text
    x.headers.update({"Authorization": f"Bearer {r.json()['token']}"})
    return x


@pytest.fixture(scope="module")
def s():
    em = f"r37hr{U}@test.in"
    r = requests.post(f"{API}auth/signup", json={"business_name": f"TEST_HR {U}", "name": "Owner", "email": em, "password": "Test@1234", "state": "27-Maharashtra", "industry_type": "wholesale"})
    assert r.status_code == 200, r.text
    C["emails"].append(em); C["bids"].append(r.json()["user"]["business_id"])
    return login(em)


def money(s):
    return next(l["id"] for l in s.get(f"{API}ledgers").json() if l["group"] in ("cash", "bank"))


def test_flow(s):
    assert s.get(f"{API}hr/employees").status_code == 403
    s.put(f"{API}modules", json={"modules": {"hr": True}})
    assert s.post(f"{API}hr/employees", json={"name": "X", "pf": True}).status_code == 400
    a = s.post(f"{API}hr/employees", json={"name": "Anil", "emp_code": "E1", "basic": 18000, "allowances": 2000, "pf": True, "uan": "100200300400", "esi": True, "esic_no": "1234567890", "deductions": 200}).json()
    b = s.post(f"{API}hr/employees", json={"name": "Bina", "basic": 30000, "allowances": 10000, "esi": True, "esic_no": "1234567891"}).json()
    # attendance: Anil 2 absent + 1 half day; Bina approved LOP 3 days, CL 1 day
    assert s.post(f"{API}hr/attendance", json={"date": d(3), "rows": [{"staff_id": a["id"], "mark": "A"}, {"staff_id": b["id"], "mark": "P"}]}).status_code == 200
    s.post(f"{API}hr/attendance", json={"date": d(4), "rows": [{"staff_id": a["id"], "mark": "A"}]})
    s.post(f"{API}hr/attendance", json={"date": d(5), "rows": [{"staff_id": a["id"], "mark": "H"}]})
    assert s.get(f"{API}hr/attendance", params={"month": M}).json()[a["id"]][d(3)] == "A"
    l1 = s.post(f"{API}hr/leaves", json={"staff_id": b["id"], "leave_type": "LOP", "from_date": d(10), "to_date": d(12)}).json()
    l2 = s.post(f"{API}hr/leaves", json={"staff_id": b["id"], "leave_type": "CL", "from_date": d(14), "to_date": d(14)}).json()
    assert s.post(f"{API}hr/leaves", json={"staff_id": b["id"], "leave_type": "CL", "from_date": d(14), "to_date": d(15)}).status_code == 400
    assert s.post(f"{API}hr/leaves", json={"staff_id": b["id"], "leave_type": "CL", "from_date": d(20), "to_date": d(19)}).status_code == 400
    for l in (l1, l2):
        assert s.post(f"{API}hr/leaves/{l['id']}/decide", json={"decision": "approved"}).status_code == 200
    assert s.post(f"{API}hr/leaves/{l1['id']}/decide", json={"decision": "rejected"}).status_code == 400
    p = {x["name"]: x for x in s.get(f"{API}hr/payroll/preview", params={"month": M}).json()["slips"]}
    an, bi = p["Anil"], p["Bina"]
    assert an["lop_days"] == 2.5 and bi["lop_days"] == 3 and bi["paid_days"] == DIM - 3
    f = (DIM - 2.5) / DIM
    assert an["basic"] == round(18000 * f, 2) and an["pf_wages"] == 15000 and an["pf_employee"] == 1800 and an["eps_employer"] == 1250 and an["epf_employer"] == 550
    assert an["esi_employee"] > 0 and bi["esi_employee"] == 0  # Bina above 21,000 ceiling
    assert an["net"] == round(an["gross"] - 1800 - an["esi_employee"] - 200, 2)
    r = s.post(f"{API}hr/payroll/run", json={"month": M, "date": TODAY.isoformat(), "ledger_id": money(s)})
    assert r.status_code == 200, r.text
    run = r.json()
    assert s.post(f"{API}hr/payroll/run", json={"month": M, "date": TODAY.isoformat(), "ledger_id": money(s)}).status_code == 400
    assert s.post(f"{API}hr/attendance", json={"date": d(6), "rows": [{"staff_id": a["id"], "mark": "A"}]}).status_code == 400
    e = s.get(f"{API}hr/payroll/runs/{run['id']}/ecr")
    assert e.status_code == 200 and e.text.startswith("100200300400#~#ANIL#~#") and "#~#1800#~#1250#~#550#~#2#~#0" in e.text
    x = s.get(f"{API}hr/payroll/runs/{run['id']}/esi")
    assert x.status_code == 200 and x.content[:2] == b"PK"
    ch = s.get(f"{API}hr/payroll/challan", params={"rid": run["id"]}).json()
    assert ch["pf"]["ac1_epf"] == 2350 and ch["pf"]["ac10_eps"] == 1250 and ch["pf"]["ac2_admin"] == 500
    v = DB.vouchers.find_one({"id": run["voucher_id"]})
    assert round(sum(x.get("debit", 0) for x in v["entries"]), 2) == round(sum(x.get("credit", 0) for x in v["entries"]), 2)
    # employee self-service
    em = f"r37hress{U}@test.in"
    C["emails"].append(em)
    assert s.post(f"{API}hr/employees/{a['id']}/login", json={"email": em, "password": "Test@1234"}).status_code == 200
    me = login(em)
    assert me.get(f"{API}vouchers").status_code == 403 and me.get(f"{API}ledgers").status_code == 403 and me.get(f"{API}hr/employees").status_code == 403
    info = me.get(f"{API}hr/me").json()
    assert info["employee"]["name"] == "Anil" and len(info["slips"]) == 1 and info["slips"][0]["net"] == an["net"]
    assert me.post(f"{API}hr/me/leave", json={"leave_type": "SL", "from_date": TODAY.isoformat(), "to_date": TODAY.isoformat(), "reason": "fever"}).status_code == 200
    assert me.post(f"{API}hr/me/leave", json={"staff_id": b["id"], "leave_type": "CL", "from_date": "2030-01-01", "to_date": "2030-01-01"}).json()["staff_id"] == a["id"]
    assert len(me.get(f"{API}hr/me").json()["leaves"]) == 2
    assert s.get(f"{API}hr/me").status_code == 403


def test_round_fixes(s):
    st = s.get(f"{API}settings").json()
    assert "company_name" in st
    e = s.post(f"{API}hr/employees", json={"name": "Chetan", "basic": 1000, "deductions": 5000}).json()
    cur = date.today().strftime("%Y-%m")
    r = s.post(f"{API}hr/payroll/run", json={"month": cur, "date": TODAY.isoformat(), "ledger_id": money(s)})
    assert r.status_code == 400 and "below zero" in r.text and "Chetan" in r.text
    em = f"r37hrc{U}@test.in"
    C["emails"].append(em)
    assert s.post(f"{API}hr/employees/{e['id']}/login", json={"email": em, "password": "Test@1234"}).status_code == 200
    me = login(em)
    st = me.get(f"{API}settings").json()
    assert set(st) <= {"business_id", "company_name", "logo_url"}
    body = {k: e[k] for k in ("name", "emp_code", "designation", "department", "phone", "email", "join_date", "pan", "uan", "esic_no", "basic", "allowances", "pf", "esi")}
    assert s.put(f"{API}hr/employees/{e['id']}", json={**body, "deductions": 0, "name": "Chetan R"}).status_code == 200
    assert DB.users.find_one({"email": em})["name"] == "Chetan R"
    assert s.put(f"{API}hr/employees/{e['id']}", json={**body, "deductions": 0, "name": "Chetan R", "active": False}).status_code == 200
    assert me.get(f"{API}hr/me").status_code == 401
    r = requests.post(f"{API}auth/login", json={"email": em, "password": "Test@1234"})
    assert r.status_code == 403 and "switched off" in r.text
    assert s.post(f"{API}hr/employees/{e['id']}/login", json={"email": em, "password": "Test@1234"}).status_code == 400
    assert s.put(f"{API}hr/employees/{e['id']}", json={**body, "deductions": 0, "name": "Chetan R", "active": True}).status_code == 200
    assert DB.users.find_one({"email": em})["active"] is False
    assert requests.post(f"{API}auth/login", json={"email": em, "password": "Test@1234"}).status_code == 403
    # leave across 31 March is split per financial year
    y = TODAY.year + 1
    f = s.post(f"{API}hr/employees", json={"name": "Deepa", "basic": 10000}).json()
    r = s.post(f"{API}hr/leaves", json={"staff_id": f["id"], "leave_type": "CL", "from_date": f"{y}-03-30", "to_date": f"{y}-04-02"})
    assert r.status_code == 200, r.text
    parts = r.json()["split"]
    assert [(p["from_date"], p["to_date"], p["days"]) for p in parts] == [(f"{y}-03-30", f"{y}-03-31", 2), (f"{y}-04-01", f"{y}-04-02", 2)]
    # all-or-nothing: second half overlaps an existing leave -> neither half saved
    s.post(f"{API}hr/leaves", json={"staff_id": f["id"], "leave_type": "SL", "from_date": f"{y + 1}-04-02", "to_date": f"{y + 1}-04-02"})
    n = DB.hr_leaves.count_documents({"staff_id": f["id"]})
    assert s.post(f"{API}hr/leaves", json={"staff_id": f["id"], "leave_type": "LOP", "from_date": f"{y + 1}-03-31", "to_date": f"{y + 1}-04-03"}).status_code == 400
    assert DB.hr_leaves.count_documents({"staff_id": f["id"]}) == n
    # LOP taken includes absent days
    g = s.post(f"{API}hr/employees", json={"name": "Esha", "basic": 10000}).json()
    s.post(f"{API}hr/attendance", json={"date": TODAY.isoformat(), "rows": [{"staff_id": g["id"], "mark": "A"}]})
    em2 = f"r37hre{U}@test.in"
    C["emails"].append(em2)
    s.post(f"{API}hr/employees/{g['id']}/login", json={"email": em2, "password": "Test@1234"})
    assert login(em2).get(f"{API}hr/me").json()["balance"]["LOP"]["used"] == 1

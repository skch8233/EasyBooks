"""Round 37 Phase 4 probes: ESS isolation, plan user limit, HR module gate, college payroll coexistence, PF/ESI ceilings, leave rules, locks."""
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
d = lambda n: f"{M}-{n:02d}"
CUR = TODAY.strftime("%Y-%m")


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


def signup(tag, ind="wholesale"):
    em = f"r37p{tag}{U}@test.in"
    r = requests.post(f"{API}auth/signup", json={"business_name": f"TEST_HRP {tag} {U}", "name": "Owner", "email": em, "password": "Test@1234",
                                                 "state": "27-Maharashtra", "industry_type": ind, "phone": f"9{abs(hash(tag + U)) % 10**9:09d}"})
    assert r.status_code == 200, r.text
    C["emails"].append(em); C["bids"].append(r.json()["user"]["business_id"])
    return login(em)


def money(s):
    return next(l["id"] for l in s.get(f"{API}ledgers").json() if l["group"] in ("cash", "bank"))


@pytest.fixture(scope="module")
def biz():
    s = signup("w")
    assert s.put(f"{API}modules", json={"modules": {"hr": True}}).status_code == 200
    a = s.post(f"{API}hr/employees", json={"name": "TEST_A", "basic": 20000, "allowances": 1000, "pf": True, "uan": "100200300401", "esi": True, "esic_no": "1234567890"}).json()
    b = s.post(f"{API}hr/employees", json={"name": "TEST_B", "basic": 10000, "allowances": 11000, "pf": True, "uan": "100200300402", "esi": True, "esic_no": "1234567891"}).json()
    c = s.post(f"{API}hr/employees", json={"name": "TEST_C", "basic": 10000, "allowances": 11001, "esi": True, "esic_no": "1234567892"}).json()
    ea, eb = f"r37pea{U}@test.in", f"r37peb{U}@test.in"
    C["emails"] += [ea, eb]
    assert s.post(f"{API}hr/employees/{a['id']}/login", json={"email": ea, "password": "Test@1234"}).status_code == 200
    assert s.post(f"{API}hr/employees/{b['id']}/login", json={"email": eb, "password": "Test@1234"}).status_code == 200
    return {"s": s, "a": a, "b": b, "c": c, "ea": ea, "eb": eb}


# PF ceiling 15000 / ESI 21000 limit
def test_pf_esi_ceilings(biz):
    p = {x["name"]: x for x in biz["s"].get(f"{API}hr/payroll/preview", params={"month": CUR}).json()["slips"]}
    a, b, c = p["TEST_A"], p["TEST_B"], p["TEST_C"]
    assert a["pf_wages"] == 15000 and a["pf_employee"] == 1800 and a["eps_employer"] == 1250
    assert b["pf_wages"] == 10000 and b["pf_employee"] == 1200
    assert b["esi_wages"] == 21000 and b["esi_employee"] == 158 and b["esi_employer"] == 683, b  # exactly 21000 -> covered
    assert c["esi_employee"] == 0 and c["esi_wages"] == 0  # 21001 -> not covered
    assert a["esi_employee"] == 158  # A gross 21000 -> covered


# Employee login: 403 on all non-ESS APIs
@pytest.mark.parametrize("m,path", [("get", "vouchers"), ("get", "ledgers"), ("get", "reports/trial-balance"), ("get", "users"), ("get", "hr/employees"),
                                    ("get", "hr/payroll/runs"), ("get", "hr/leaves"), ("get", "practice/tasks"), ("get", "payroll/runs"), ("get", "payroll/staff"),
                                    ("put", "modules"), ("put", "settings"), ("put", "industry"), ("get", "audit-logs")])
def test_ess_blocked(biz, m, path):
    e = login(biz["ea"])
    r = getattr(e, m)(f"{API}{path}", json={} if m != "get" else None)
    assert r.status_code == 403, (path, r.status_code, r.text[:200])


def test_ess_me_own_only(biz):
    e = login(biz["ea"])
    r = e.get(f"{API}hr/me")
    assert r.status_code == 200, r.text
    j = r.json()
    assert j["employee"]["name"] == "TEST_A" and "basic" not in j["employee"]
    assert "CL" in j["balance"] and j["balance"]["CL"]["quota"] == 12
    # staff_id in body is ignored - leave is filed for self
    r = e.post(f"{API}hr/me/leave", json={"staff_id": biz["b"]["id"], "leave_type": "CL", "from_date": TODAY.isoformat(), "to_date": TODAY.isoformat()})
    assert r.status_code == 200, r.text
    assert r.json()["staff_id"] == biz["a"]["id"]
    jb = login(biz["eb"]).get(f"{API}hr/me").json()
    assert jb["employee"]["name"] == "TEST_B" and jb["leaves"] == []
    # settings is readable by ESS - check what leaks
    st = e.get(f"{API}settings").json()
    print("ESS settings keys:", sorted(st.keys()) if isinstance(st, dict) else st)


def test_admin_cannot_use_ess(biz):
    assert biz["s"].get(f"{API}hr/me").status_code == 403


def test_user_limit_excludes_employees(biz):
    s = biz["s"]
    st = s.get(f"{API}billing/status").json()
    mx = st.get("max_users")
    active = [u for u in s.get(f"{API}users").json() if u.get("active", True) and u["role"] != "employee"]
    made = []
    for i in range(int(mx) - len(active)):
        em = f"r37pu{i}{U}@test.in"; C["emails"].append(em)
        r = s.post(f"{API}users", json={"name": f"TEST_U{i}", "email": em, "password": "Test@1234", "role": "accountant"})
        assert r.status_code == 200, (mx, i, r.text)
    em = f"r37pux{U}@test.in"; C["emails"].append(em)
    assert s.post(f"{API}users", json={"name": "TEST_UX", "email": em, "password": "Test@1234", "role": "accountant"}).status_code == 400
    # ESS login still possible at limit
    eem = f"r37pec{U}@test.in"; C["emails"].append(eem)
    assert s.post(f"{API}hr/employees/{biz['c']['id']}/login", json={"email": eem, "password": "Test@1234"}).status_code == 200


def test_duplicate_ess_email_refused(biz):
    s = biz["s"]
    r = s.post(f"{API}hr/employees/{biz['c']['id']}/login", json={"email": biz["ea"], "password": "Test@1234"})
    assert r.status_code == 400


def test_leave_rules(biz):
    s, b = biz["s"], biz["b"]
    y = TODAY.year if TODAY.month >= 4 else TODAY.year - 1
    # 13 days CL > quota 12
    r = s.post(f"{API}hr/leaves", json={"staff_id": b["id"], "leave_type": "CL", "from_date": f"{y+1}-01-01", "to_date": f"{y+1}-01-13"})
    assert r.status_code == 400 and "Not enough CL" in r.text, r.text
    l = s.post(f"{API}hr/leaves", json={"staff_id": b["id"], "leave_type": "SL", "from_date": f"{y+1}-01-05", "to_date": f"{y+1}-01-06"}).json()
    assert s.post(f"{API}hr/leaves", json={"staff_id": b["id"], "leave_type": "LOP", "from_date": f"{y+1}-01-06", "to_date": f"{y+1}-01-07"}).status_code == 400
    assert s.post(f"{API}hr/leaves/{l['id']}/decide", json={"decision": "rejected"}).status_code == 200
    # rejected no longer blocks
    assert s.post(f"{API}hr/leaves", json={"staff_id": b["id"], "leave_type": "LOP", "from_date": f"{y+1}-01-06", "to_date": f"{y+1}-01-07"}).status_code == 200
    assert s.post(f"{API}hr/leaves", json={"staff_id": b["id"], "leave_type": "LOP", "from_date": f"{y+1}-02-01", "to_date": f"{y+1}-04-15"}).status_code == 400  # >60 days


def test_locks_after_posting(biz):
    s, a, b = biz["s"], biz["a"], biz["b"]
    pend = s.post(f"{API}hr/leaves", json={"staff_id": b["id"], "leave_type": "CL", "from_date": d(20), "to_date": d(20)}).json()
    r = s.post(f"{API}hr/payroll/run", json={"month": M, "date": TODAY.isoformat(), "ledger_id": money(s)})
    assert r.status_code == 200, r.text
    assert s.post(f"{API}hr/payroll/run", json={"month": M, "date": TODAY.isoformat(), "ledger_id": money(s)}).status_code == 400
    r = s.post(f"{API}hr/attendance", json={"date": d(2), "rows": [{"staff_id": a["id"], "mark": "A"}]})
    assert r.status_code == 400 and "locked" in r.text
    r = s.post(f"{API}hr/leaves/{pend['id']}/decide", json={"decision": "approved"})
    assert r.status_code == 400 and "locked" in r.text
    # employee sees slip
    j = login(biz["ea"]).get(f"{API}hr/me").json()
    assert any(x["month"] == M for x in j["slips"]) and all(x["staff_id"] == a["id"] for x in j["slips"])
    # ECR line format
    rid = r_id = next(x["id"] for x in s.get(f"{API}hr/payroll/runs").json() if x["month"] == M)
    ecr = s.get(f"{API}hr/payroll/runs/{rid}/ecr").text.splitlines()
    assert len(ecr) == 2 and all(len(x.split("#~#")) == 11 for x in ecr), ecr
    ch = s.get(f"{API}hr/payroll/challan", params={"rid": rid}).json()
    assert ch["pf"]["ac10_eps"] == 1250 + 833, ch
    xl = s.get(f"{API}hr/payroll/runs/{rid}/esi")
    assert xl.status_code == 200 and xl.content[:2] == b"PK"


def test_future_attendance_and_month(biz):
    s = biz["s"]
    assert s.post(f"{API}hr/attendance", json={"date": "2099-01-01", "rows": [{"staff_id": biz["a"]["id"], "mark": "P"}]}).status_code == 400
    assert s.post(f"{API}hr/payroll/run", json={"month": "2099-01", "date": TODAY.isoformat(), "ledger_id": money(s)}).status_code == 400


def test_deactivated_employee_login(biz):
    s, c = biz["s"], biz["c"]
    body = {k: c[k] for k in ("name", "basic", "allowances", "esi", "esic_no")}
    assert s.put(f"{API}hr/employees/{c['id']}", json={**body, "active": False}).status_code == 200
    r = requests.post(f"{API}auth/login", json={"email": f"r37pec{U}@test.in", "password": "Test@1234"})
    print("deactivated employee ESS login status:", r.status_code)


def test_negative_net(biz):
    s = biz["s"]
    s.put(f"{API}hr/employees/{biz['c']['id']}", json={"name": "TEST_C", "basic": 0, "allowances": 0, "active": False})
    e = s.post(f"{API}hr/employees", json={"name": "TEST_NEG", "basic": 1000, "allowances": 0, "deductions": 5000}).json()
    p = {x["name"]: x for x in s.get(f"{API}hr/payroll/preview", params={"month": CUR}).json()["slips"]}
    print("NEG slip net:", p["TEST_NEG"]["net"])


# HR module off -> 403 (incl. ESS)
def test_hr_off(biz):
    s = biz["s"]
    assert s.put(f"{API}modules", json={"modules": {"hr": False}}).status_code == 200
    try:
        assert s.get(f"{API}hr/employees").status_code == 403
        assert login(biz["ea"]).get(f"{API}hr/me").status_code == 403
    finally:
        s.put(f"{API}modules", json={"modules": {"hr": True}})


# College payroll still works, HR run for same month refused
def test_college_coexist():
    s = signup("c", "college")
    st = s.post(f"{API}payroll/staff", json={"name": "TEST_Prof", "basic": 30000, "allowances": 0, "deductions": 0})
    assert st.status_code == 200, st.text
    r = s.post(f"{API}payroll/runs", json={"month": M, "date": TODAY.isoformat(), "ledger_id": money(s)})
    assert r.status_code == 200, r.text
    assert s.get(f"{API}payroll/runs").status_code == 200
    mr = s.put(f"{API}modules", json={"modules": {"hr": True}})
    assert mr.status_code == 200, mr.text
    emps = s.get(f"{API}hr/employees").json()
    assert any(x["name"] == "TEST_Prof" for x in emps)  # same staff list, no duplicate
    r = s.post(f"{API}hr/payroll/run", json={"month": M, "date": TODAY.isoformat(), "ledger_id": money(s)})
    assert r.status_code == 400 and "already posted" in r.text
    # college run for a month already posted by HR refused
    assert s.post(f"{API}hr/payroll/run", json={"month": CUR, "date": TODAY.isoformat(), "ledger_id": money(s)}).status_code == 200
    assert s.post(f"{API}payroll/runs", json={"month": CUR, "date": TODAY.isoformat(), "ledger_id": money(s)}).status_code == 400
    runs = s.get(f"{API}payroll/runs").json()
    assert len(runs) == 2
    # ECR/ESI on a college run (no PF data) -> 400 not 500
    rid = next(x["id"] for x in runs if x["month"] == M)
    assert s.get(f"{API}hr/payroll/runs/{rid}/ecr").status_code == 400
    ch = s.get(f"{API}hr/payroll/challan", params={"rid": rid})
    assert ch.status_code == 200, ch.text

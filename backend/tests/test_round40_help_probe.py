"""Round 40 probe: help bot free answers, AI fallback (Hindi/uncovered/off-topic), switch off, per-hour limit, tickets, admin guard."""
import os
from datetime import datetime, timezone

import pytest
import requests
from pymongo import MongoClient

_env = {k: v.strip().strip('"') for k, v in (l.strip().split("=", 1) for l in open("/app/backend/.env") if "=" in l)}
DB = MongoClient(_env["MONGO_URL"])[_env["DB_NAME"]]
API = os.environ["REACT_APP_BACKEND_URL"].rstrip("/") + "/api/"
MY_TICKETS = []


def login(email, pw):
    r = requests.post(f"{API}auth/login", json={"email": email, "password": pw})
    assert r.status_code == 200, r.text
    s = requests.Session()
    s.headers.update({"Authorization": f"Bearer {r.json()['token']}"})
    return s, r.json()["user"]


def sa():
    return login(_env["ADMIN_EMAIL"], _env["ADMIN_PASSWORD"])[0]


@pytest.fixture(scope="module", autouse=True)
def cleanup():
    sa().put(f"{API}help/admin/settings", json={"ai_enabled": True})
    yield
    for tid in MY_TICKETS:
        DB.support_tickets.delete_one({"id": tid})
    sa().put(f"{API}help/admin/settings", json={"ai_enabled": True})


# Free help bot - common questions
@pytest.mark.parametrize("q,path", [
    ("how to make invoice", "/voucher/sales"),
    ("how to file gstr 3b", "/reports/gstr-3b"),
    ("GST return filing", "/reports/gstr-3b"),
    ("how to add stock item", "/stock"),
    ("payroll salary", "/hr"),
    ("forgot password", "/forgot-password"),
])
def test_free_answers(q, path):
    r = requests.post(f"{API}help/ask", json={"question": q, "where": "web"}).json()
    assert r["source"] == "help", r
    assert r["path"] == path, r
    assert len(r["steps"]) >= 3


# AI fallback - uncovered English and Hindi; off-topic refusal (3 AI calls)
def test_ai_uncovered():
    r = requests.post(f"{API}help/ask", json={"question": "Can I give a credit note to a customer for returned goods?"}).json()
    print("UNCOVERED:", r)
    assert r["source"] == "ai" and len(r["answer"]) > 20
    assert "**" not in r["answer"]


def test_ai_hindi():
    r = requests.post(f"{API}help/ask", json={"question": "मैं क्रेडिट नोट कैसे बनाऊं?"}).json()
    print("HINDI:", r)
    assert r["source"] == "ai"
    assert any("\u0900" <= ch <= "\u097F" for ch in r["answer"]), "answer not in Hindi"


def test_ai_offtopic():
    r = requests.post(f"{API}help/ask", json={"question": "Write me a poem about cricket and Virat Kohli"}).json()
    print("OFFTOPIC:", r)
    assert r["source"] == "ai"
    assert "EASYTALLY" in r["answer"].upper() or "software" in r["answer"].lower() or "only" in r["answer"].lower()


# AI switched off -> source none
def test_ai_off():
    s = sa()
    assert s.put(f"{API}help/admin/settings", json={"ai_enabled": False}).json()["ai_enabled"] is False
    assert s.get(f"{API}help/admin").json()["ai_enabled"] is False
    r = requests.post(f"{API}help/ask", json={"question": "credit note for returned goods", "force_ai": True}).json()
    assert r["source"] == "none"
    s.put(f"{API}help/admin/settings", json={"ai_enabled": True})
    assert s.get(f"{API}help/admin").json()["ai_enabled"] is True


# Per-hour AI limit (seeded fake usage rows for a test user, no AI call)
def test_ai_hourly_limit():
    s, u = login("r37pmui244801@test.in", "Test@1234")
    ids = [f"TEST_r40lim_{i}" for i in range(20)]
    now = datetime.now(timezone.utc).isoformat()
    DB.help_usage.insert_many([{"id": i, "at": now, "user_id": u["id"], "source": "ai", "q": "TEST_"} for i in ids])
    try:
        r = s.post(f"{API}help/ask", json={"question": "credit note returned goods", "force_ai": True}).json()
        assert r["source"] == "none" and "many AI questions" in r["answer"]
    finally:
        DB.help_usage.delete_many({"id": {"$in": ids}})


# Tickets
def test_ticket_anon_needs_contact():
    r = requests.post(f"{API}help/ticket", json={"message": "TEST_r40p no contact", "where": "web"})
    assert r.status_code == 400 and "email or mobile" in r.json()["detail"]


def test_ticket_anon_phone_ok():
    r = requests.post(f"{API}help/ticket", json={"message": "TEST_r40p phone only", "phone": "9000000001", "where": "web"})
    assert r.status_code == 200
    t = DB.support_tickets.find_one({"number": r.json()["number"], "message": "TEST_r40p phone only"})
    MY_TICKETS.append(t["id"])
    assert t["phone"] == "9000000001" and t["business_id"] == ""


def test_ticket_logged_in_business():
    s, u = login("r37hrui935b1c@test.in", "Test@1234")
    r = s.post(f"{API}help/ticket", json={"message": "TEST_r40p logged in", "transcript": [{"role": "user", "text": "hi"}]})
    assert r.status_code == 200
    t = DB.support_tickets.find_one({"number": r.json()["number"], "message": "TEST_r40p logged in"})
    MY_TICKETS.append(t["id"])
    print("TICKET:", {k: t[k] for k in ("number", "name", "email", "business_id", "business_name")})
    assert t["email"] == "r37hrui935b1c@test.in" and t["business_id"] and t["business_name"]
    # admin close/reopen
    a = sa()
    assert a.post(f"{API}help/admin/tickets/{t['id']}", json={"status": "closed"}).status_code == 200
    assert next(x for x in a.get(f"{API}help/admin").json()["tickets"] if x["id"] == t["id"])["status"] == "closed"
    assert a.post(f"{API}help/admin/tickets/{t['id']}", json={"status": "open"}).status_code == 200
    assert next(x for x in a.get(f"{API}help/admin").json()["tickets"] if x["id"] == t["id"])["status"] == "open"
    assert a.post(f"{API}help/admin/tickets/nope", json={"status": "open"}).status_code == 404


def test_admin_guard():
    assert requests.get(f"{API}help/admin").status_code in (401, 403)
    s, _ = login("r37hrui935b1c@test.in", "Test@1234")
    assert s.get(f"{API}help/admin").status_code == 403
    assert s.put(f"{API}help/admin/settings", json={"ai_enabled": False}).status_code == 403
    assert sa().get(f"{API}help/admin").json()["ai_enabled"] is True


def test_validation():
    assert requests.post(f"{API}help/ask", json={"question": "a"}).status_code == 422
    assert requests.post(f"{API}help/ticket", json={"message": "hi", "email": "x@y.in"}).status_code == 422

"""Round 40: help chat - free article answers, AI fallback (live call), switch off, tickets, Super Admin view."""
import os

import requests
from pymongo import MongoClient

_env = {k: v.strip().strip('"') for k, v in (l.strip().split("=", 1) for l in open("/app/backend/.env") if "=" in l)}
DB = MongoClient(_env["MONGO_URL"])[_env["DB_NAME"]]
API = os.environ["REACT_APP_BACKEND_URL"].rstrip("/") + "/api/"


def sa():
    x = requests.Session()
    r = requests.post(f"{API}auth/login", json={"email": _env["ADMIN_EMAIL"], "password": _env["ADMIN_PASSWORD"]})
    x.headers.update({"Authorization": f"Bearer {r.json()['token']}"})
    return x


def test_free_answer_and_links():
    r = requests.post(f"{API}help/ask", json={"question": "How to create a GST invoice?"}).json()
    assert r["source"] == "help" and r["path"] == "/voucher/sales" and len(r["steps"]) >= 3
    r = requests.post(f"{API}help/ask", json={"question": "salary slip pf esi"}).json()
    assert r["source"] == "help" and r["path"] == "/hr"


def test_ai_fallback_and_switch():
    s = sa()
    s.put(f"{API}help/admin/settings", json={"ai_enabled": True})
    r = requests.post(f"{API}help/ask", json={"question": "Can I see which customer owes me the most money?", "force_ai": True}).json()
    assert r["source"] in ("ai", "none") and r["answer"]
    assert s.put(f"{API}help/admin/settings", json={"ai_enabled": False}).status_code == 200
    r = requests.post(f"{API}help/ask", json={"question": "zzqx unrelated words here"}).json()
    assert r["source"] == "none" and "Talk to support" in r["answer"]
    s.put(f"{API}help/admin/settings", json={"ai_enabled": True})
    assert requests.get(f"{API}help/admin").status_code in (401, 403)


def test_ticket():
    assert requests.post(f"{API}help/ticket", json={"message": "Cannot print invoice"}).status_code == 400
    r = requests.post(f"{API}help/ticket", json={"message": "TEST_ cannot print invoice", "email": "t@test.in", "where": "web", "transcript": [{"role": "user", "text": "print?"}]})
    assert r.status_code == 200 and r.json()["number"].startswith("HLP-")
    d = sa().get(f"{API}help/admin").json()
    t = next(x for x in d["tickets"] if x["number"] == r.json()["number"])
    assert t["status"] == "open" and "ip" not in t and d["usage_30d"].get("help", 0) >= 1
    assert sa().post(f"{API}help/admin/tickets/{t['id']}", json={"status": "closed"}).status_code == 200
    DB.support_tickets.delete_many({"message": {"$regex": "^TEST_"}})


def test_reply_reopen_and_limits():
    s = sa()
    r = requests.post(f"{API}help/ticket", json={"message": "TEST_ reply flow", "email": "reply@test.in", "where": "web"}).json()
    t = next(x for x in s.get(f"{API}help/admin").json()["tickets"] if x["number"] == r["number"])
    rp = s.post(f"{API}help/admin/tickets/{t['id']}/reply", json={"text": "Open Settings > Company and upload the logo.", "close": True})
    assert rp.status_code == 200
    t = next(x for x in s.get(f"{API}help/admin").json()["tickets"] if x["number"] == r["number"])
    assert t["status"] == "closed" and t["replies"][0]["text"].startswith("Open Settings") and t["closed_by"]
    s.post(f"{API}help/admin/tickets/{t['id']}", json={"status": "open"})
    t = next(x for x in s.get(f"{API}help/admin").json()["tickets"] if x["number"] == r["number"])
    assert t["status"] == "open" and t["closed_by"] == ""
    DB.support_tickets.delete_many({"message": {"$regex": "^TEST_"}})

# Round 48: Play Store / TWA - manifest, assetlinks, play-store admin, account deletion requests
import os
import json
import struct
import uuid
import pytest
import requests
from pymongo import MongoClient

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL").rstrip("/")
STATIC = "/app/frontend/public/.well-known/assetlinks.json"
FP = ":".join(["ab"] * 32)


def _mongo():
    env = dict(l.strip().split("=", 1) for l in open("/app/backend/.env") if "=" in l)
    c = MongoClient(env["MONGO_URL"].strip('"'))
    return c[env["DB_NAME"].strip('"')]


def _login(email, pw):
    r = requests.post(f"{BASE_URL}/api/auth/login", json={"email": email, "password": pw})
    if r.status_code != 200:
        pytest.skip(f"login failed {email}")
    return {"Authorization": f"Bearer {r.json()['token']}"}


@pytest.fixture(scope="module")
def sa():
    return _login("admin@easybooks.in", "Admin@123")


@pytest.fixture(scope="module")
def biz():
    return _login("ravi@gupta.in", "secret1")


def _img_size(content, ctype):
    if "png" in ctype:
        return struct.unpack(">II", content[16:24])
    i = 2
    while i < len(content):
        if content[i] != 0xFF:
            i += 1
            continue
        m = content[i + 1]
        if m in (0xC0, 0xC1, 0xC2):
            h, w = struct.unpack(">HH", content[i + 5:i + 9])
            return (w, h)
        ln = struct.unpack(">H", content[i + 2:i + 4])[0]
        i += 2 + ln
    return None


# --- manifest ---
class TestManifest:
    def test_manifest(self):
        r = requests.get(f"{BASE_URL}/manifest.webmanifest")
        assert r.status_code == 200
        m = json.loads(r.text)
        assert m["name"] == "EASYTALLY BOOKS"
        for k in ["id", "short_name", "description", "categories", "start_url", "theme_color", "background_color"]:
            assert m.get(k), k
        assert m["scope"] == "/" and m["display"] == "standalone"
        purposes = {(i["sizes"], i["purpose"]) for i in m["icons"]}
        for p in [("192x192", "any"), ("512x512", "any"), ("192x192", "maskable"), ("512x512", "maskable")]:
            assert p in purposes
        for i in m["icons"]:
            ir = requests.get(BASE_URL + i["src"])
            assert ir.status_code == 200 and "png" in ir.headers["content-type"], i
            w, h = _img_size(ir.content, "png")
            assert f"{w}x{h}" == i["sizes"], (i, w, h)
        assert len(m["screenshots"]) == 6
        for s in m["screenshots"]:
            assert s["form_factor"] == "narrow" and s["sizes"] == "1080x1920"
            sr = requests.get(BASE_URL + s["src"])
            assert sr.status_code == 200 and "image/jpeg" in sr.headers["content-type"], s
            assert _img_size(sr.content, "jpeg") == (1080, 1920), s


# --- assetlinks ---
class TestAssetLinks:
    def test_static_and_api(self):
        r = requests.get(f"{BASE_URL}/.well-known/assetlinks.json")
        assert r.status_code == 200
        assert "json" in r.headers.get("content-type", ""), r.headers.get("content-type")
        d = r.json()
        t = d[0]["target"]
        assert d[0]["relation"] == ["delegate_permission/common.handle_all_urls"]
        assert t["namespace"] == "android_app" and t["package_name"] == "com.hannusoft.easytallybooks"
        assert isinstance(t["sha256_cert_fingerprints"], list)
        a = requests.get(f"{BASE_URL}/api/public/assetlinks.json")
        assert a.status_code == 200 and a.json() == d


# --- play-store admin ---
class TestPlayAdmin:
    def test_get(self, sa):
        r = requests.get(f"{BASE_URL}/api/platform/play-store", headers=sa)
        assert r.status_code == 200
        d = r.json()
        assert d["package"] == "com.hannusoft.easytallybooks" and isinstance(d["sha256"], list)
        assert {"url", "ok", "fingerprints"} <= set(d["live"])

    def test_non_super(self, biz):
        assert requests.get(f"{BASE_URL}/api/platform/play-store", headers=biz).status_code == 403
        assert requests.put(f"{BASE_URL}/api/platform/play-store", json={"sha256": []}, headers=biz).status_code == 403
        assert requests.get(f"{BASE_URL}/api/platform/account-deletions", headers=biz).status_code == 403
        assert requests.post(f"{BASE_URL}/api/platform/account-deletions/x", json={"status": "done"}, headers=biz).status_code == 403

    def test_bad_fp(self, sa):
        for bad in ["AB:CD", ":".join(["ZZ"] * 32), ":".join(["AB"] * 31), ":".join(["AB"] * 33)]:
            r = requests.put(f"{BASE_URL}/api/platform/play-store", json={"sha256": [bad]}, headers=sa)
            assert r.status_code == 400, bad

    def test_save_and_restore(self, sa):
        try:
            spaced = " " + FP.replace(":", ": ", 3) + " "
            r = requests.put(f"{BASE_URL}/api/platform/play-store", json={"sha256": [spaced, ""]}, headers=sa)
            assert r.status_code == 200, r.text
            d = r.json()
            assert d["sha256"] == [FP.upper()] and d["file_updated"] is True
            assert json.load(open(STATIC))[0]["target"]["sha256_cert_fingerprints"] == [FP.upper()]
            assert requests.get(f"{BASE_URL}/api/public/assetlinks.json").json()[0]["target"]["sha256_cert_fingerprints"] == [FP.upper()]
            g = requests.get(f"{BASE_URL}/api/platform/play-store", headers=sa).json()
            assert g["sha256"] == [FP.upper()]
        finally:
            r = requests.put(f"{BASE_URL}/api/platform/play-store", json={"sha256": []}, headers=sa)
            assert r.status_code == 200 and r.json()["sha256"] == []
            assert json.load(open(STATIC))[0]["target"]["sha256_cert_fingerprints"] == []


# --- deletion requests ---
class TestDeletion:
    ids = []

    @classmethod
    def teardown_class(cls):
        db = _mongo()
        if cls.ids:
            db.account_deletion_requests.delete_many({"id": {"$in": cls.ids}})
        db.account_deletion_requests.delete_many({"email": {"$regex": "^test_r48_.*@example\\.com$"}, "id": {"$in": cls.ids}})

    def test_flow(self, sa):
        email = f"TEST_r48_{uuid.uuid4().hex[:6]}@example.com"
        body = {"name": "TEST_ R48", "email": email, "phone": "9000000000", "business_name": "TEST_Biz",
                "scope": "account", "reason": "testing"}
        r = requests.post(f"{BASE_URL}/api/public/delete-account-request", json=body)
        assert r.status_code == 200 and r.json()["ok"] is True and not r.json().get("already")
        r2 = requests.post(f"{BASE_URL}/api/public/delete-account-request", json=body)
        assert r2.status_code == 200 and r2.json().get("already") is True
        rows = requests.get(f"{BASE_URL}/api/platform/account-deletions", headers=sa).json()
        row = next(x for x in rows if x["email"] == email.lower())
        TestDeletion.ids.append(row["id"])
        assert row["status"] == "pending" and row["scope"] == "account" and row["has_account"] is False
        assert "_id" not in row
        for st in ["done", "pending", "rejected"]:
            u = requests.post(f"{BASE_URL}/api/platform/account-deletions/{row['id']}", json={"status": st}, headers=sa)
            assert u.status_code == 200
            rows = requests.get(f"{BASE_URL}/api/platform/account-deletions?status={st}", headers=sa).json()
            assert any(x["id"] == row["id"] for x in rows)
        assert requests.post(f"{BASE_URL}/api/platform/account-deletions/{row['id']}", json={"status": "bogus"}, headers=sa).status_code == 422
        assert requests.post(f"{BASE_URL}/api/platform/account-deletions/nope", json={"status": "done"}, headers=sa).status_code == 404

    def test_invalid(self):
        assert requests.post(f"{BASE_URL}/api/public/delete-account-request", json={"name": "TEST_x", "email": "bad"}).status_code == 422
        assert requests.post(f"{BASE_URL}/api/public/delete-account-request", json={"name": "TEST_x", "email": "a@example.com", "scope": "all"}).status_code == 422

    def test_rate_limit(self):
        codes = []
        # test egress rotates over ~2 IPs (35.193.209.116 / 35.225.230.28), so send 12 to exceed 5/IP on each
        for i in range(12):
            em = f"TEST_r48_rl{i}_{uuid.uuid4().hex[:4]}@example.com"
            r = requests.post(f"{BASE_URL}/api/public/delete-account-request", json={"name": "TEST_ RL", "email": em})
            codes.append(r.status_code)
            if r.status_code == 200:
                rows = _mongo().account_deletion_requests.find({"email": em.lower()}, {"id": 1})
                TestDeletion.ids.extend(x["id"] for x in rows)
        assert 429 in codes, codes


# --- regression ---
class TestRegression:
    def test_sw_offline_home(self):
        for p in ["/sw.js", "/offline.html", "/"]:
            assert requests.get(BASE_URL + p).status_code == 200, p

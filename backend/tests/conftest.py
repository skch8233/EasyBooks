"""Every pytest run gets a unique tag; all its API calls send X-Test-Run, the backend stamps new businesses with it,
and only businesses carrying this run's tag are removed at the end. Nothing is deleted by name."""
import os
import uuid

import requests

TAG_ENV = "PYTEST_RUN_TAG"


def _controller(config):
    return not hasattr(config, "workerinput")


def pytest_configure(config):
    if _controller(config) and not os.environ.get(TAG_ENV):
        os.environ[TAG_ENV] = uuid.uuid4().hex
    tag = os.environ[TAG_ENV]
    if getattr(requests.Session.request, "_tagged", False):
        return
    orig = requests.Session.request

    def request(self, method, url, **kw):
        kw["headers"] = {**(kw.get("headers") or {}), "X-Test-Run": tag}
        return orig(self, method, url, **kw)

    request._tagged = True
    requests.Session.request = request


def drop_run(tag: str) -> int:
    from pymongo import MongoClient
    db = MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
    ids = [b["id"] for b in db.businesses.find({"test_run": tag}, {"_id": 0, "id": 1})]
    if not ids:
        return 0
    for c in db.list_collection_names():
        if c not in ("businesses", "users"):
            db[c].delete_many({"business_id": {"$in": ids}})
    db.users.delete_many({"business_id": {"$in": ids}, "role": {"$ne": "superadmin"}})
    db.businesses.delete_many({"id": {"$in": ids}})
    return len(ids)


def pytest_sessionfinish(session, exitstatus):
    if _controller(session.config) and os.environ.get("MONGO_URL"):
        n = drop_run(os.environ[TAG_ENV])
        if n:
            print(f"\n[cleanup] removed {n} businesses created by test run {os.environ[TAG_ENV][:8]}")

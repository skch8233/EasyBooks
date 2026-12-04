import json
import os
from datetime import datetime, timezone

_REG = os.path.join(os.path.dirname(__file__), ".pytest_sessions.json")
_ME = str(os.getpid())


def _controller(session):
    return not hasattr(session.config, "workerinput") and os.environ.get("MONGO_URL")


def _alive(pid):
    try:
        os.kill(int(pid), 0)
        return True
    except (OSError, ValueError):
        return False


def _read():
    try:
        return {k: v for k, v in json.load(open(_REG)).items() if k == "_since" or _alive(k)}
    except Exception:
        return {}


def pytest_sessionstart(session):
    if _controller(session):
        reg = _read()
        now = datetime.now(timezone.utc).isoformat()
        reg[_ME] = now
        reg["_since"] = min(reg.get("_since") or now, now) if len(reg) > 2 else now
        json.dump(reg, open(_REG, "w"))


def _drop_test_businesses(since):
    from pymongo import MongoClient
    db = MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
    q = {"created_at": {"$gte": since}, "$or": [{"name": {"$regex": r"^(TEST|DT Co)", "$options": "i"}}, {"demo": True}]}
    ids = [b["id"] for b in db.businesses.find(q, {"_id": 0, "id": 1})]
    if not ids:
        return
    for c in db.list_collection_names():
        if c not in ("businesses", "users"):
            db[c].delete_many({"business_id": {"$in": ids}})
    db.users.delete_many({"business_id": {"$in": ids}, "role": {"$ne": "superadmin"}})
    db.businesses.delete_many({"id": {"$in": ids}})
    print(f"\n[cleanup] removed {len(ids)} test businesses")


def pytest_sessionfinish(session, exitstatus):
    # Runs once in the controller after ALL workers finish. If another pytest session is still running,
    # leave cleanup to the last one so its data is not deleted mid-run.
    if not _controller(session):
        return
    from bank_cleanup import cleanup
    cleanup()
    reg = _read()
    reg.pop(_ME, None)
    since = reg.pop("_since", None)
    if reg:
        json.dump({**reg, "_since": since}, open(_REG, "w"))
        return
    if os.path.exists(_REG):
        os.remove(_REG)
    if since:
        _drop_test_businesses(since)

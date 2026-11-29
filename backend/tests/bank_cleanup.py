"""Removes bank-statement test client businesses (name starts with TEST_Bank) and everything stored under them."""
import os

from pymongo import MongoClient

PREFIX = "TEST_Bank"


def cleanup(prefix: str = PREFIX, ids=None) -> int:
    db = MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
    q = {"id": {"$in": list(ids)}} if ids else {"name": {"$regex": f"^({prefix}|TEST_R21V|TEST_R21UIV)"}}
    bids = [b["id"] for b in db.businesses.find(q, {"id": 1})]
    if not bids:
        return 0
    for name in db.list_collection_names():
        if name != "businesses":
            db[name].delete_many({"business_id": {"$in": bids}})
    db.memberships.delete_many({"business_id": {"$in": bids}})
    db.users.delete_many({"$or": [{"business_id": {"$in": bids}}, {"email": {"$regex": "^test_r21"}}]})
    db.businesses.delete_many({"id": {"$in": bids}})
    return len(bids)


if __name__ == "__main__":
    print("removed", cleanup(), "test client businesses")

"""Removes the given bank-statement test client businesses (by id only) and everything stored under them."""
import os

from pymongo import MongoClient


def cleanup(ids) -> int:
    db = MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
    bids = [b["id"] for b in db.businesses.find({"id": {"$in": list(ids)}}, {"id": 1})]
    if not bids:
        return 0
    for name in db.list_collection_names():
        if name != "businesses":
            db[name].delete_many({"business_id": {"$in": bids}})
    db.businesses.delete_many({"id": {"$in": bids}})
    return len(bids)

"""Cleanup for Round 32B UI test data (iteration 51) - deletes only the ids created by that run."""
import os
from pymongo import MongoClient

db = MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
mids = ["e91c5396-212c-4f43-bb19-c31ad39b182d", "46ea0464-5b91-4e47-a4c3-632f2022626e"]
off = db.ca_memberships.find_one({"number": "CAM-000048", "firm_name": {"$regex": "^TEST_32B Offline"}})
if off:
    mids.append(off["id"])
bids = [b["id"] for b in db.businesses.find({"membership_id": {"$in": mids}}, {"id": 1})]
emails = ["t32buib302e6@test.in", "t32buie2ba0d@test.in"]
uids = [u["id"] for u in db.users.find({"email": {"$in": emails}}, {"id": 1})]
for c in db.list_collection_names():
    if bids:
        r = db[c].delete_many({"business_id": {"$in": bids}})
        if r.deleted_count:
            print(c, r.deleted_count)
db.businesses.delete_many({"id": {"$in": bids}})
for c, q in [("ca_memberships", {"id": {"$in": mids}}), ("ca_trial_history", {"membership_id": {"$in": mids}}), ("ca_free_claims", {"membership_id": {"$in": mids}}),
             ("offline_licences", {"ca_membership_id": {"$in": mids}}), ("audit_logs", {"entity_id": {"$in": mids}}), ("users", {"id": {"$in": uids}}),
             ("memberships", {"user_id": {"$in": uids}}), ("sessions", {"user_id": {"$in": uids}})]:
    print(c, db[c].delete_many(q).deleted_count)
print("bids", len(bids))

"""Cleanup for UI seed of Round 30 (by explicit bid + email only)."""
import os
import sys

sys.path.insert(0, os.path.dirname(__file__))
import test_round30_locations as t  # noqa: E402

bid, email = sys.argv[1], sys.argv[2]
for col in t.DB.list_collection_names():
    t.DB[col].delete_many({"business_id": bid})
t.DB.businesses.delete_many({"id": bid})
t.DB.users.delete_many({"email": email})
print("left", t.DB.businesses.count_documents({"id": bid}), t.DB.users.count_documents({"email": email}))

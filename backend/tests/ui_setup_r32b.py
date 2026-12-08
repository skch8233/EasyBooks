"""UI seed for Round 32B: a CA with 3 clients (one membership, one trial). Prints JSON."""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(__file__))
import test_round32b_membership as t  # noqa: E402

s, u = t.signup("ui")
cl = [t.client(s, n) for n in ("Alpha", "Beta", "Gamma")]
m = s.get(f"{t.API}/ca/membership").json()["membership"]
print(json.dumps({"email": u["email"], "password": "Test@1234", "membership": m["number"], "membership_id": m["id"], "bids": t.CREATED["bids"],
                  "cleanup": "delete docs with business_id in bids; ca_memberships/ca_trial_history/ca_free_claims/offline_licences(ca_membership_id) by membership id; user by email"}))

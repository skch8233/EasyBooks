"""UI seed for Round 32A: a CA with three client businesses. Prints JSON (email/password/bids)."""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(__file__))
import test_round32a_client_deletion as t  # noqa: E402

s, u = t.signup("ui")
cl = [t.client(s, n) for n in ("Alpha", "Beta", "Gamma")]
print(json.dumps({"email": t.CREATED["emails"][0], "password": "Test@1234", "clients": cl, "bids": t.CREATED["bids"],
                  "cleanup": "delete by business_id in all collections + archive_records/deleted_clients/client_deletion_requests by client_id"}))

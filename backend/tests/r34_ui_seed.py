"""Helper (testing agent): insert a known OTP (123456) for a TEST_ email so the UI signup flow can be driven."""
import hashlib, hmac, sys
from datetime import datetime, timedelta, timezone
from pymongo import MongoClient

_env = {k: v.strip().strip('"') for k, v in (l.strip().split("=", 1) for l in open("/app/backend/.env") if "=" in l)}
DB = MongoClient(_env["MONGO_URL"])[_env["DB_NAME"]]
email = sys.argv[1]
now = datetime.now(timezone.utc)
DB.email_otps.delete_many({"email": email})
DB.email_otps.insert_one({"email": email, "otp_hash": hmac.new(_env["JWT_SECRET"].encode(), f"otp:{email}:123456".encode(), hashlib.sha256).hexdigest(),
                          "attempts": 0, "created_at": now - timedelta(minutes=2), "expires_at": now + timedelta(minutes=10)})
print("ok", email)

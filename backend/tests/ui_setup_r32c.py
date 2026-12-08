"""UI seed for Round 32C: a business + sample Tally XML files in /tmp/r32c (Master.xml UTF-16, DayBook.xml) and a CSV day book. Prints JSON."""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(__file__))
import test_round32c_migration as t  # noqa: E402

s, bid, fy = t.signup("ui")
y = fy["start_date"][:4]
os.makedirs("/tmp/r32c", exist_ok=True)
open("/tmp/r32c/Master.xml", "wb").write(t.masters_xml(y).encode("utf-16"))
open("/tmp/r32c/DayBook.xml", "wb").write(t.daybook_xml(y).encode())
open("/tmp/r32c/daybook.csv", "w").write(f"Dt,Kind,Ref,Account,Dr Amt,Cr Amt,Remarks\n{fy['start_date']},Receipt,9,Cash,700,,x\n{fy['start_date']},Receipt,9,Walk-in Debtor,,700,\n")
print(json.dumps({"email": t.CREATED["emails"][0], "password": "Test@1234", "bid": bid, "files": ["/tmp/r32c/Master.xml", "/tmp/r32c/DayBook.xml", "/tmp/r32c/daybook.csv"],
                  "expected": "Tally: error for Odd Ledger (Mystery Group) and missing Electricity, warning J/1 skipped; map Mystery Group + Electricity to Indirect Expenses -> ready; import -> 3 vouchers"}))
